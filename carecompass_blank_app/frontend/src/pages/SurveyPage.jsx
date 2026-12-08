import {
    useState,
  } from "react";
  
  import {
    useLocation,
    useNavigate,
  } from "react-router-dom";
  
  
  function FrequencyQuestion({
    name,
    label,
    helpText,
  }) {
    const [answerType, setAnswerType] = useState("");
    const unknown = answerType === "not_sure";

    return (
      <div className="full-width">
        <label>
          {label} *
  
          <span className="field-help">
            {helpText}
          </span>
  
          <div
            style={{
              display: "grid",
              gridTemplateColumns:
                "minmax(0, 1fr) minmax(160px, 220px)",
              gap: "12px",
              marginTop: "6px",
            }}
          >
            <select
              name={`${name}_answer_type`}
              value={answerType}
              onChange={(event) => setAnswerType(event.target.value)}
              required
            >
              <option value="" disabled>Select an option</option>
              <option value="known">Enter a frequency</option>
              <option value="not_sure">Not sure</option>
            </select>

            <input
              type="number"
              name={`${name}_frequency`}
              min="0"
              step="0.1"
              placeholder="Number of times"
              required={!unknown && answerType === "known"}
              disabled={unknown || !answerType}
            />
  
            <select
              name={`${name}_period`}
              defaultValue=""
              required={!unknown && answerType === "known"}
              disabled={unknown || !answerType}
            >
              <option
                value=""
                disabled
              >
                Frequency period
              </option>
  
              <option value="day">
                Per day
              </option>
  
              <option value="week">
                Per week
              </option>
  
              <option value="month">
                Per month
              </option>
            </select>
          </div>
        </label>
      </div>
    );
  }
  
  
  export default function SurveyPage({ onSaved }) {
    const navigate = useNavigate();
    const location = useLocation();
    const patientId =
      location.state?.patientId ||
      sessionStorage.getItem("carecompass_patient_id");
    const [error, setError] = useState("");
    const [saving, setSaving] = useState(false);
  
    const [
      jointSymptoms,
      setJointSymptoms,
    ] = useState("");
  
    async function handleSubmit(event) {
      event.preventDefault();
      if (!patientId) {
        setError("Patient record not found. Please return to intake and save your information first.");
        return;
      }

      const form = event.currentTarget;
      const formData = new FormData(form);
      const payload = Object.fromEntries(formData.entries());
      const nutritionNames = [
        "fruit", "fruit_juice", "leafy_salads", "fried_potatoes",
        "other_potatoes", "other_vegetables",
      ];
      nutritionNames.forEach((name) => {
        if (payload[`${name}_answer_type`] === "not_sure") {
          payload[`${name}_frequency`] = null;
          payload[`${name}_period`] = null;
        }
        delete payload[`${name}_answer_type`];
      });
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
            <span
              className="brand-mark"
              aria-hidden="true"
            >
              +
            </span>
  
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
            Please answer every question. If you do
            not know an answer, choose "Not sure"
            where that option is available.
          </p>
        </section>
  
  
        <form
          className="intake-form"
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
  
          <section className="form-section">
            <div className="form-section-heading">
              <span className="form-step">
                1
              </span>
  
              <div>
                <h2>
                  General Health
                </h2>
  
                <p>
                  Questions about treatments,
                  diagnoses, smoking, and physical
                  activity.
                </p>
              </div>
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

                  <option value="Not sure">
                    Not sure
                  </option>
                </select>
              </label>


              {/* HYPERTENSION */}
  
              <label>
                Have you ever been diagnosed with
                high blood pressure? *
  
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
  
                  <option value="Not sure">
                    Not sure
                  </option>
                </select>
  
                <span className="field-help">
                  Pregnancy-only or borderline-only
                  high blood pressure is kept separate
                  from a reported hypertension
                  diagnosis.
                </span>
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
  
                  <option value="Not sure">
                    Not sure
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

                  <option value="Not sure">
                    Not sure
                  </option>
                </select>
              </label>


              {/* SMOKING */}
  
              <label className="full-width">
                Which best describes your cigarette
                smoking history? *
  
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
  
                  <option value="Not sure">
                    Not sure
                  </option>
                </select>
  
                <span className="field-help">
                  This question refers specifically
                  to cigarette smoking.
                </span>
              </label>
            </div>
          </section>
  
  
          {/* =================================================
              SECTION 2
              VISION AND HEARING
          ================================================= */}
  
          <section className="form-section">
            <div className="form-section-heading">
              <span className="form-step">
                2
              </span>
  
              <div>
                <h2>
                  Vision & Hearing
                </h2>
  
                <p>
                  Questions used by the eye-care and
                  hearing-care portions of the
                  recommendation system.
                </p>
              </div>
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

                  <option value="Not sure">
                    Not sure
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
  
                  <option value="Not sure">
                    Not sure
                  </option>
                </select>
              </label>
            </div>
          </section>
  
  
          {/* =================================================
              SECTION 3
              FOOT AND MOBILITY
          ================================================= */}
  
          <section className="form-section">
            <div className="form-section-heading">
              <span className="form-step">
                3
              </span>
  
              <div>
                <h2>
                  Foot Health & Mobility
                </h2>
  
                <p>
                  Questions about foot health, joint
                  symptoms, and walking ability.
                </p>
              </div>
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
  
                  <option value="Not sure">
                    Not sure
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
  
                  <option value="Not sure">
                    Not sure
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
  
                  <option value="Not sure">
                    Not sure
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

                      <option value="Not sure">
                        Not sure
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

                      <option value="Not sure">
                        Not sure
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

                      <option value="Not sure">
                        Not sure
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

                      <option value="Not sure">
                        Not sure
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
  
          <section className="form-section">
            <div className="form-section-heading">
              <span className="form-step">
                4
              </span>
  
              <div>
                <h2>
                  Balance & Neurological History
                </h2>
  
                <p>
                  Questions about balance-related
                  symptoms and stroke history.
                </p>
              </div>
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
  
                  <option value="Not sure">
                    Not sure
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

                  <option value="Not sure">
                    Not sure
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

                  <option value="Not sure">
                    Not sure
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

                  <option value="Not sure">
                    Not sure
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

                  <option value="Not sure">
                    Not sure
                  </option>
                </select>
              </label>
            </div>
          </section>
  
  
          {/* =================================================
              SECTION 5
              KIDNEY
          ================================================= */}
  
          <section className="form-section">
            <div className="form-section-heading">
              <span className="form-step">
                5
              </span>
  
              <div>
                <h2>
                  Kidney Health
                </h2>
  
                <p>
                  Kidney-disease history used by the
                  renal-care portion of the model.
                </p>
              </div>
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

                  <option value="Not sure">
                    Not sure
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
  
          <section className="form-section">
            <div className="form-section-heading">
              <span className="form-step">
                6
              </span>
  
              <div>
                <h2>
                  Dental Health
                </h2>
  
                <p>
                  Questions about permanent tooth
                  loss and dental-care history.
                </p>
              </div>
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
  
                  <option value="Not sure">
                    Not sure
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
  
                  <option value="Not sure">
                    Not sure
                  </option>
                </select>
              </label>
            </div>
          </section>
  
  
          {/* =================================================
              SECTION 7
              NUTRITION
          ================================================= */}
  
          <section className="form-section">
            <div className="form-section-heading">
              <span className="form-step">
                7
              </span>
  
              <div>
                <h2>
                  Nutrition
                </h2>
  
                <p>
                  Tell us how frequently you consumed
                  these foods during the past 30
                  days.
                </p>
              </div>
            </div>
  
  
            <div className="form-grid">
              <div className="full-width">
                <p
                  style={{
                    marginTop: 0,
                    marginBottom: "6px",
                    fontWeight: "600",
                    color: "#344d5d",
                  }}
                >
                  Fruit
                </p>
  
                <p className="field-help">
                  Enter how many times you usually
                  consumed each item and whether that
                  number is per day, week, or month.
                  The recommendation system will
                  convert these responses to an
                  average daily frequency.
                </p>
              </div>
  
  
              <FrequencyQuestion
                name="fruit"
                label="Fruit, excluding fruit juice"
                helpText="Think about the past 30 days."
              />
  

              <FrequencyQuestion
                name="fruit_juice"
                label="100% fruit juice"
                helpText="Include only 100% fruit juice."
              />
  
  
              <div
                className="full-width"
                style={{
                  marginTop: "12px",
                }}
              >
                <p
                  style={{
                    marginTop: 0,
                    marginBottom: "6px",
                    fontWeight: "600",
                    color: "#344d5d",
                  }}
                >
                  Vegetables
                </p>
  
                <p className="field-help">
                  Enter the usual frequency for each
                  vegetable group during the past 30
                  days.
                </p>
              </div>
  
  
              <FrequencyQuestion
                name="leafy_salads"
                label="Leafy or green salads"
                helpText="Think about the past 30 days."
              />
  

              <FrequencyQuestion
                name="fried_potatoes"
                label="Fried potatoes"
                helpText="Include foods such as french fries or home fries."
              />
  

              <FrequencyQuestion
                name="other_potatoes"
                label="Other potatoes or sweet potatoes"
                helpText="Do not include fried potatoes here."
              />
  

              <FrequencyQuestion
                name="other_vegetables"
                label="Other vegetables"
                helpText="Vegetables not counted in the categories above."
              />
            </div>
          </section>
  
  
          {/* =================================================
              FORM ACTIONS
          ================================================= */}
  
          <div className="form-actions">
            <button
              type="button"
              onClick={() =>
                navigate("/intake")
              }
            >
              Back to Intake
            </button>
  
            <button
              type="submit"
              className="primary-form-button"
              disabled={saving || !patientId}
            >
              {saving ? "Saving…" : "Complete Health Survey"}
            </button>
          </div>
        </form>
      </main>
    );
  }
