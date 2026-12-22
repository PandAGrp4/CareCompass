import {
    useEffect,
    useRef,
    useState,
  } from "react";
  
  import {
    useLocation,
    useNavigate,
  } from "react-router-dom";
  import BrandStamp from "./BrandStamp.jsx";
  
  
  function FrequencyQuestion({ name, question, note }) {
    return (
      <div className="nutrition-question" role="group" aria-labelledby={name + "_label"}>
        <p className="nutrition-question-title" id={name + "_label"}>{question}&nbsp;*</p>
        {note && <p className="nutrition-question-note">{note}</p>}
        <div className="frequency-inputs">
          <label>
            How many times?
            <input
              type="number"
              name={name + "_frequency"}
              min="0"
              step="0.1"
              placeholder="0"
              required
            />
          </label>
          <label>
            How often?
            <select name={name + "_period"} defaultValue="" required>
              <option value="" disabled>Select day, week, or month</option>
              <option value="day">Per day</option>
              <option value="week">Per week</option>
              <option value="month">Per month</option>
            </select>
          </label>
        </div>
      </div>
    );
  }

  function sectionIsValid(section) {
    const fields = section.querySelectorAll("input, select, textarea");

    for (const field of fields) {
      if (field.type === "hidden" || field.disabled) continue;

      if (!field.checkValidity()) {
        field.reportValidity();
        return false;
      }
    }

    return true;
  }

  export default function SurveyPage({ onSaved }) {
    const navigate = useNavigate();
    const location = useLocation();
    const patientId =
      location.state?.patientId ||
      sessionStorage.getItem("carecompass_patient_id");
    const [error, setError] = useState("");
    const [saving, setSaving] = useState(false);
    const [savedAnswers, setSavedAnswers] = useState(null);
    const formRef = useRef(null);
    const reviewExisting = new URLSearchParams(location.search).get("review") === "1";
  
    const [
      jointSymptoms,
      setJointSymptoms,
    ] = useState("");
    const [step, setStep] = useState(() => (
      new URLSearchParams(location.search).get("page") === "nutrition" ? 6 : 0
    ));

    useEffect(() => {
      window.scrollTo({ top: 0, behavior: "auto" });
    }, [step]);

    useEffect(() => {
      if (!reviewExisting) return;
      const controller = new AbortController();
      fetch("/api/my/survey", {
        credentials: "same-origin", cache: "no-store", signal: controller.signal,
      }).then(async response => {
        if (!response.ok) return null; // A first-time survey has no saved answers.
        return response.json();
      }).then(data => {
        if (data?.answers) {
          setSavedAnswers(data.answers);
          setJointSymptoms(data.answers.joint_symptom_screen || "");
        }
      }).catch(() => {});
      return () => controller.abort();
    }, [reviewExisting]);

    useEffect(() => {
      if (!savedAnswers || !formRef.current) return;
      // Conditional ankle/toe questions mount only after jointSymptoms is restored.
      const form = formRef.current;
      for (const [key, value] of Object.entries(savedAnswers)) {
        const input = form.elements.namedItem(key);
        if (!input || value === null || value === undefined || key === "joint_symptom_screen") continue;
        if (input.type === "checkbox") input.checked = value === "Yes";
        else input.value = String(value);
      }
    }, [savedAnswers, jointSymptoms]);

    function goBack() {
      if (step === 0) {
        navigate(reviewExisting ? "/intake/review" : "/intake", { state: { resumeIntake: !reviewExisting } });
        return;
      }

      setError("");
      setStep((current) => current - 1);
    }

    function goNext() {
      const form = document.querySelector(".intake-form");
      const section = form?.querySelectorAll(".form-section")[step];

      if (!section || !sectionIsValid(section)) return;

      setError("");
      setStep((current) => current + 1);
    }
  
    async function handleSubmit(event) {
      event.preventDefault();
      const form = event.currentTarget;
      const sections = [...form.querySelectorAll(".form-section")];

      for (let index = 0; index < sections.length; index += 1) {
        const section = sections[index];
        const invalidField = [...section.querySelectorAll("input, select, textarea")].find(
          (field) => field.type !== "hidden" && !field.disabled && !field.checkValidity(),
        );

        if (invalidField) {
          setStep(index);
          setError("");
          requestAnimationFrame(() => invalidField.reportValidity());
          return;
        }
      }

      if (!patientId) {
        setError("Patient record not found. Please return to intake and save your information first.");
        return;
      }

      const formData = new FormData(form);
      const payload = Object.fromEntries(formData.entries());
      const answers = Object.fromEntries(
        Object.entries(payload).map(([name, value]) => {
          const selected = form.elements.namedItem(name)?.selectedOptions?.[0];
          const label = value !== null && !name.endsWith("_period")
            ? selected?.textContent.trim()
            : undefined;
          return [name, label ?? value];
        }),
      );

      setError("");
      setSaving(true);
      try {
        const response = await fetch(`/api/patients/${patientId}/survey`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        const result = await response.json().catch(() => ({}));
        if (!response.ok) {
          const detail = result.errors && Object.values(result.errors)[0];
          throw new Error(detail || result.message || "The survey could not be saved.");
        }
        sessionStorage.setItem("carecompass_completed_survey", String(patientId));
        onSaved({
          patientId: String(patientId),
          answers,
          recommendations: result.recommendations,
          recoveryCode: result.recovery_code,
          clusterReport: result.cluster_report,
        });
        navigate("/results", { replace: true });
      } catch (requestError) {
        setError(requestError.message || "The survey could not be saved. Please try again.");
      } finally {
        setSaving(false);
      }
    }
  
    return (
      <main className="intake-page">
        {/* =================================================
            HEADER
        ================================================= */}
  
        <header className="page-header">
          <div className="brand">
            <BrandStamp className="brand-stamp" />
            CareCompass
          </div>
  
          <span className="version-label">
            HEALTH SURVEY
          </span>
        </header>
  
  
        {/* =================================================
            INTRO
        ================================================= */}
  
        <section className="intake-intro">
          <p className="eyebrow">
            HEALTH SURVEY
          </p>
  
          <h1>
            Tell us more about your health
          </h1>
  
          <p className="intro-copy">
            These questions provide additional
            information that CareCompass can compare
            with specialist-care research and model
            data.
          </p>
  
          <p className="required-note">
            Please answer every question. If you need to check an answer,
            do so before submitting.
          </p>
        </section>

        <div className="step-progress">
          <p className="step-count">Step {step + 1} of 7</p>
          <ol className="step-dots" aria-hidden="true">
            {Array.from({ length: 7 }, (_, index) => (
              <li key={index} className={index <= step ? "is-active" : ""} />
            ))}
          </ol>
        </div>
        <div className="step-meter" aria-hidden="true">
          <span style={{ width: `${((step + 1) / 7) * 100}%` }} />
        </div>
  
  
        <form
          ref={formRef}
          className="intake-form"
          noValidate
          onSubmit={handleSubmit}
        >
          {!patientId && (
            <p className="notice error" role="alert">
              Patient record not found. Please return to intake first.
            </p>
          )}
          {error && <p className="notice error" role="alert">{error}</p>}
          {/* =================================================
              SECTION 1
              GENERAL HEALTH
          ================================================= */}
  
          <section className={step === 0 ? "form-section" : "form-section section-hidden"}>
            <div className="form-section-heading">
              <h2>1. General Health</h2>

              <p>
                Questions about treatments,
                diagnoses, smoking, and physical
                activity.
              </p>
            </div>
  
  
            <div className="form-grid">
              {/* INSULIN */}

              <label>
                Are you currently taking insulin? *
  
                <select
                  name="insulin"
                  defaultValue=""
                  required
                >
                  <option
                    value=""
                    disabled
                  >
                    Select an option
                  </option>

                  <option value="Yes">
                    Yes
                  </option>

                  <option value="No">
                    No
                  </option>
                </select>
              </label>


              {/* HYPERTENSION */}
  
              <label>
                Have you ever been diagnosed with
                high blood pressure? *

                <span className="field-help">
                  Pregnancy-only or borderline-only
                  high blood pressure is kept separate
                  from a reported hypertension
                  diagnosis.
                </span>
  
                <select
                  name="hypertension"
                  defaultValue=""
                  required
                >
                  <option
                    value=""
                    disabled
                  >
                    Select an option
                  </option>
  
                  <option value="Yes">
                    Yes
                  </option>
  
                  <option value="No">
                    No
                  </option>
  
                  <option value="Pregnancy only">
                    Only during pregnancy
                  </option>
  
                  <option value="Borderline only">
                    Only told it was borderline
                  </option>
                </select>
              </label>
  
  
              {/* EXERCISE */}
  
              <label>
                During the past 30 days, have you
                participated in any physical activity
                or exercise outside of your regular
                job? *
  
                <select
                  name="exercise30"
                  defaultValue=""
                  required
                >
                  <option
                    value=""
                    disabled
                  >
                    Select an option
                  </option>

                  <option value="Yes">
                    Yes
                  </option>

                  <option value="No">
                    No
                  </option>
                </select>
              </label>


              {/* SERIOUS WALKING DIFFICULTY */}

              <label>
                Do you have serious difficulty
                walking or climbing stairs? *

                <select
                  name="walking_serious"
                  defaultValue=""
                  required
                >
                  <option
                    value=""
                    disabled
                  >
                    Select an option
                  </option>

                  <option value="Yes">
                    Yes
                  </option>

                  <option value="No">
                    No
                  </option>
                </select>
              </label>


              {/* SMOKING */}
  
              <label className="full-width">
                Which best describes your cigarette
                smoking history? *

                <span className="field-help">
                  This question refers specifically
                  to cigarette smoking.
                </span>
  
                <select
                  name="smoking"
                  defaultValue=""
                  required
                >
                  <option
                    value=""
                    disabled
                  >
                    Select an option
                  </option>
  
                  <option value="never">
                    I have smoked fewer than 100
                    cigarettes in my lifetime
                  </option>
  
                  <option value="former">
                    I have smoked at least 100
                    cigarettes in my lifetime, but I
                    do not currently smoke
                  </option>
  
                  <option value="current">
                    I have smoked at least 100
                    cigarettes in my lifetime and
                    currently smoke every day or some
                    days
                  </option>
                </select>
              </label>
            </div>
          </section>
  
  
          {/* =================================================
              SECTION 2
              VISION AND HEARING
          ================================================= */}
  
          <section className={step === 1 ? "form-section" : "form-section section-hidden"}>
            <div className="form-section-heading">
              <h2>2. Vision & Hearing</h2>

              <p>
                Questions used by the eye-care and
                hearing-care portions of the
                recommendation system.
              </p>
            </div>
  
  
            <div className="form-grid">
              {/* VISION */}

              <label>
                Are you blind or do you have serious
                difficulty seeing, even when wearing
                glasses? *

                <select
                  name="vision_severe"
                  defaultValue=""
                  required
                >
                  <option
                    value=""
                    disabled
                  >
                    Select an option
                  </option>

                  <option value="Yes">
                    Yes
                  </option>
  
                  <option value="No">
                    No
                  </option>
                </select>
              </label>


              {/* HEARING */}
  
              <label>
                Without using hearing aids, how would
                you describe your hearing? *
  
                <select
                  name="hearing_status"
                  defaultValue=""
                  required
                >
                  <option
                    value=""
                    disabled
                  >
                    Select an option
                  </option>
  
                  <option value="Excellent">
                    Excellent
                  </option>
  
                  <option value="Good">
                    Good
                  </option>
  
                  <option value="A little trouble">
                    A little trouble
                  </option>
  
                  <option value="Moderate trouble">
                    Moderate trouble
                  </option>
  
                  <option value="A lot of trouble">
                    A lot of trouble
                  </option>
  
                  <option value="Deaf">
                    Deaf
                  </option>
                </select>
              </label>
            </div>
          </section>
  
  
          {/* =================================================
              SECTION 3
              FOOT AND MOBILITY
          ================================================= */}
  
          <section className={step === 2 ? "form-section" : "form-section section-hidden"}>
            <div className="form-section-heading">
              <h2>3. Foot Health & Mobility</h2>

              <p>
                Questions about foot health, joint
                symptoms, and walking ability.
              </p>
            </div>
  
  
            <div className="form-grid">
              {/* SLOW HEALING FOOT SORE */}

              <label>
                Have you ever had a sore or irritation
                on your foot that took more than four
                weeks to heal? *

                <select
                  name="slow_foot_sore"
                  defaultValue=""
                  required
                >
                  <option
                    value=""
                    disabled
                  >
                    Select an option
                  </option>

                  <option value="Yes">
                    Yes
                  </option>

                  <option value="No">
                    No
                  </option>
                </select>

                <span className="field-help">
                  This asks about your lifetime
                  history, not only a current sore.
                </span>
              </label>


              {/* QUARTER MILE */}
  
              <label>
                By yourself and without special
                equipment, how difficult is it for you
                to walk a quarter mile, or about three
                city blocks? *
  
                <select
                  name="walk_quartermile"
                  defaultValue=""
                  required
                >
                  <option
                    value=""
                    disabled
                  >
                    Select an option
                  </option>
  
                  <option value="none">
                    No difficulty
                  </option>
  
                  <option value="little">
                    Only a little difficulty
                  </option>
  
                  <option value="somewhat">
                    Somewhat difficult
                  </option>
  
                  <option value="very">
                    Very difficult
                  </option>
  
                  <option value="cannot">
                    Cannot do at all
                  </option>
  
                  <option value="does_not_do">
                    Does not do this activity
                  </option>
                </select>
              </label>
  
  
              {/* JOINT SCREEN */}

              <label className="full-width">
                During the past 30 days, have you had
                joint pain, aching, or stiffness? *
  
                <select
                  name="joint_symptom_screen"
                  value={jointSymptoms}
                  onChange={(event) =>
                    setJointSymptoms(
                      event.target.value,
                    )
                  }
                  required
                >
                  <option
                    value=""
                    disabled
                  >
                    Select an option
                  </option>
  
                  <option value="Yes">
                    Yes
                  </option>
  
                  <option value="No">
                    No
                  </option>
                </select>
              </label>
  
  
              {jointSymptoms === "Yes" && (
                <>
                  <label>
                    Right ankle symptoms? *

                    <select
                      name="right_ankle_symptoms"
                      defaultValue=""
                      required
                    >
                      <option
                        value=""
                        disabled
                      >
                        Select an option
                      </option>

                      <option value="Yes">
                        Yes
                      </option>

                      <option value="No">
                        No
                      </option>
                    </select>
                  </label>


                  <label>
                    Left ankle symptoms? *

                    <select
                      name="left_ankle_symptoms"
                      defaultValue=""
                      required
                    >
                      <option
                        value=""
                        disabled
                      >
                        Select an option
                      </option>

                      <option value="Yes">
                        Yes
                      </option>

                      <option value="No">
                        No
                      </option>
                    </select>
                  </label>


                  <label>
                    Right toe symptoms? *

                    <select
                      name="right_toe_symptoms"
                      defaultValue=""
                      required
                    >
                      <option
                        value=""
                        disabled
                      >
                        Select an option
                      </option>

                      <option value="Yes">
                        Yes
                      </option>

                      <option value="No">
                        No
                      </option>
                    </select>
                  </label>


                  <label>
                    Left toe symptoms? *

                    <select
                      name="left_toe_symptoms"
                      defaultValue=""
                      required
                    >
                      <option
                        value=""
                        disabled
                      >
                        Select an option
                      </option>

                      <option value="Yes">
                        Yes
                      </option>

                      <option value="No">
                        No
                      </option>
                    </select>
                  </label>
                </>
              )}
            </div>
          </section>
  
  
          {/* =================================================
              SECTION 4
              NEUROLOGICAL
          ================================================= */}
  
          <section className={step === 3 ? "form-section" : "form-section section-hidden"}>
            <div className="form-section-heading">
              <h2>4. Balance & Neurological History</h2>

              <p>
                Questions about balance-related
                symptoms and stroke history.
              </p>
            </div>
  
  
            <div className="form-grid">
              <div className="full-width">
                <p
                  style={{
                    marginTop: 0,
                    marginBottom: "8px",
                    fontWeight: "600",
                    color: "#344d5d",
                  }}
                >
                  During the past 12 months, have you
                  experienced any of the following?
                </p>
  
                <p className="field-help">
                  Do not count episodes caused by
                  alcohol, recreational drugs, or
                  medication.
                </p>
              </div>
  
  
              <label>
                Vertigo or a spinning sensation? *
  
                <select
                  name="balance_vertigo"
                  defaultValue=""
                  required
                >
                  <option
                    value=""
                    disabled
                  >
                    Select an option
                  </option>
  
                  <option value="Yes">
                    Yes
                  </option>
  
                  <option value="No">
                    No
                  </option>
                </select>
              </label>


              <label>
                Blurred vision when moving your head?
                *

                <select
                  name="balance_blurred_vision"
                  defaultValue=""
                  required
                >
                  <option
                    value=""
                    disabled
                  >
                    Select an option
                  </option>

                  <option value="Yes">
                    Yes
                  </option>

                  <option value="No">
                    No
                  </option>
                </select>
              </label>


              <label>
                Feeling unsteady or off balance? *

                <select
                  name="balance_unsteady"
                  defaultValue=""
                  required
                >
                  <option
                    value=""
                    disabled
                  >
                    Select an option
                  </option>

                  <option value="Yes">
                    Yes
                  </option>

                  <option value="No">
                    No
                  </option>
                </select>
              </label>


              <label>
                Light-headedness or feeling faint? *

                <select
                  name="balance_lightheaded"
                  defaultValue=""
                  required
                >
                  <option
                    value=""
                    disabled
                  >
                    Select an option
                  </option>

                  <option value="Yes">
                    Yes
                  </option>

                  <option value="No">
                    No
                  </option>
                </select>
              </label>


              <label className="full-width">
                Have you ever been told by a health
                professional that you had a stroke? *

                <select
                  name="stroke_dx"
                  defaultValue=""
                  required
                >
                  <option
                    value=""
                    disabled
                  >
                    Select an option
                  </option>

                  <option value="Yes">
                    Yes
                  </option>

                  <option value="No">
                    No
                  </option>
                </select>
              </label>
            </div>
          </section>
  
  
          {/* =================================================
              SECTION 5
              KIDNEY
          ================================================= */}
  
          <section className={step === 4 ? "form-section" : "form-section section-hidden"}>
            <div className="form-section-heading">
              <h2>5. Kidney Health</h2>

              <p>
                Kidney-disease history used by the
                renal-care portion of the model.
              </p>
            </div>
  
  
            <div className="form-grid">
              <label className="full-width">
                Have you ever been told that you have
                kidney disease? *

                <select
                  name="kidney_dx"
                  defaultValue=""
                  required
                >
                  <option
                    value=""
                    disabled
                  >
                    Select an option
                  </option>

                  <option value="Yes">
                    Yes
                  </option>

                  <option value="No">
                    No
                  </option>
                </select>

                <span className="field-help">
                  Do not count kidney stones, bladder
                  infections, or urinary incontinence
                  as kidney disease for this question.
                </span>
              </label>
            </div>
          </section>
  
  
          {/* =================================================
              SECTION 6
              DENTAL
          ================================================= */}
  
          <section className={step === 5 ? "form-section" : "form-section section-hidden"}>
            <div className="form-section-heading">
              <h2>6. Dental Health</h2>

              <p>
                Questions about permanent tooth
                loss and dental-care history.
              </p>
            </div>
  
  
            <div className="form-grid">
              {/* TOOTH LOSS */}

              <label>
                How many permanent teeth have been
                removed because of tooth decay or gum
                disease? *
  
                <select
                  name="toothloss"
                  defaultValue=""
                  required
                >
                  <option
                    value=""
                    disabled
                  >
                    Select an option
                  </option>
  
                  <option value="none">
                    No teeth removed
                  </option>
  
                  <option value="1-5">
                    1 to 5 teeth
                  </option>
  
                  <option value="6+_not_all">
                    6 or more, but not all
                  </option>
  
                  <option value="all">
                    All permanent teeth
                  </option>
                </select>
  
                <span className="field-help">
                  Do not count teeth removed because
                  of injury or orthodontic treatment.
                </span>
              </label>
  
  
              {/* DENTAL RECENCY */}

              <label>
                How long has it been since you last
                visited a dentist or dental clinic for
                any reason? *
  
                <select
                  name="dental_recency"
                  defaultValue=""
                  required
                >
                  <option
                    value=""
                    disabled
                  >
                    Select an option
                  </option>
  
                  <option value="<1_year">
                    Under 1 year
                  </option>
  
                  <option value="1-<2_years">
                    1 to under 2 years
                  </option>
  
                  <option value="2-<5_years">
                    2 to under 5 years
                  </option>
  
                  <option value="5+_years">
                    5 years or more
                  </option>
  
                  <option value="never">
                    Never visited
                  </option>
                </select>
              </label>
            </div>
          </section>
  
  
          {/* =================================================
              SECTION 7
              NUTRITION
          ================================================= */}
  
          <section className={step === 6 ? "form-section" : "form-section section-hidden"}>
            <div className="form-section-heading">
              <h2>7. Nutrition</h2>

              <p>
                For each food, enter how many times you usually had it
                during the past 30 days, and whether that number is per
                day, week, or month. Enter 0 if you did not have it.
              </p>
            </div>

            <div className="nutrition-groups">
              <section className="nutrition-group" aria-labelledby="nutrition-fruit">
                <h3 id="nutrition-fruit">Fruit</h3>
                <div className="nutrition-list">
                  <FrequencyQuestion
                    name="fruit"
                    question="How often did you eat fruit, not counting fruit juice?"
                  />
                  <FrequencyQuestion
                    name="fruit_juice"
                    question="How often did you drink 100% fruit juice?"
                    note="Count only 100% fruit juice."
                  />
                </div>
              </section>

              <section className="nutrition-group" aria-labelledby="nutrition-vegetables">
                <h3 id="nutrition-vegetables">Vegetables</h3>
                <div className="nutrition-list">
                  <FrequencyQuestion
                    name="leafy_salads"
                    question="How often did you eat a leafy or green salad?"
                  />
                  <FrequencyQuestion
                    name="fried_potatoes"
                    question="How often did you eat fried potatoes?"
                    note="Include french fries and home fries."
                  />
                  <FrequencyQuestion
                    name="other_potatoes"
                    question="How often did you eat other potatoes or sweet potatoes?"
                    note="Do not count fried potatoes here."
                  />
                  <FrequencyQuestion
                    name="other_vegetables"
                    question="How often did you eat other vegetables?"
                    note="Count vegetables that are not salads or potatoes."
                  />
                </div>
              </section>
            </div>
          </section>
  
  
          {/* =================================================
              FORM ACTIONS
          ================================================= */}
  
          <div className="form-actions">
            <button
              type="button"
              onClick={goBack}
            >
              Back
            </button>

            <button
              type="button"
              className="primary-form-button"
              disabled={step === 6 && (saving || !patientId)}
              onClick={(event) => {
                if (step < 6) {
                  goNext();
                  return;
                }
                event.currentTarget.form?.requestSubmit();
              }}
            >
              {step < 6 ? "Next" : saving ? "Saving…" : "Complete Health Survey"}
            </button>
          </div>
        </form>

      </main>
    );
  }
