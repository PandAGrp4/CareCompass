import { useCallback, useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import Measurements from "./Measurements.jsx";
import BrandStamp from "./BrandStamp.jsx";

const INTAKE_DRAFT_KEY = "carecompass_intake_draft";
const US_STATES = [
  "Alabama", "Alaska", "Arizona", "Arkansas", "California", "Colorado",
  "Connecticut", "Delaware", "District of Columbia", "Florida", "Georgia",
  "Hawaii", "Idaho", "Illinois", "Indiana", "Iowa", "Kansas", "Kentucky",
  "Louisiana", "Maine", "Maryland", "Massachusetts", "Michigan", "Minnesota",
  "Mississippi", "Missouri", "Montana", "Nebraska", "Nevada", "New Hampshire",
  "New Jersey", "New Mexico", "New York", "North Carolina", "North Dakota",
  "Ohio", "Oklahoma", "Oregon", "Pennsylvania", "Rhode Island",
  "South Carolina", "South Dakota", "Tennessee", "Texas", "Utah", "Vermont",
  "Virginia", "Washington", "West Virginia", "Wisconsin", "Wyoming",
];

function readIntakeDraft() {
  try {
    return JSON.parse(sessionStorage.getItem(INTAKE_DRAFT_KEY) || "null");
  } catch {
    return null;
  }
}

function writeIntakeDraft(draft) {
  sessionStorage.setItem(INTAKE_DRAFT_KEY, JSON.stringify(draft));
}

function keepPhoneCharacters(value) {
  return value.replace(/[^0-9-]/g, "");
}

function collectFormFields(form) {
  const fields = {};

  for (const element of form.elements) {
    if (!element.name || element.type === "submit" || element.type === "button") continue;

    if (element.type === "checkbox") {
      if (!Array.isArray(fields[element.name])) fields[element.name] = [];
      if (element.checked) fields[element.name].push(element.value);
      continue;
    }

    fields[element.name] = element.value;
  }

  return fields;
}

function applyFormFields(form, fields) {
  if (!fields) return;

  for (const element of form.elements) {
    if (!element.name || !(element.name in fields) || element.type === "hidden") continue;

    if (element.type === "checkbox") {
      element.checked = Array.isArray(fields[element.name]) && fields[element.name].includes(element.value);
      continue;
    }

    element.value = fields[element.name] ?? "";
  }
}

const monthLabels = [
  "Jan", "Feb", "Mar", "Apr", "May", "Jun",
  "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
];

function range(first, last) {
  return Array.from({ length: last - first + 1 }, (_, i) => first + i);
}

const FALLBACK_CONDITIONS = [
  "Diabetes",
  "Diabetic kidney disease",
  "Type 1 diabetes",
  "Type 2 diabetes",
];

function isoDate(date) {
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${date.getFullYear()}-${month}-${day}`;
}

function localBirthBounds() {
  const today = new Date();

  function yearsAgo(years) {
    const year = today.getFullYear() - years;
    const month = today.getMonth();
    const lastDay = new Date(year, month + 1, 0).getDate();
    return new Date(year, month, Math.min(today.getDate(), lastDay));
  }

  const earliest = yearsAgo(80);
  earliest.setDate(earliest.getDate() + 1);

  return {
    min: isoDate(earliest),
    max: isoDate(yearsAgo(20)),
    today: isoDate(today),
  };
}

function splitStreetAddress(value) {
  const trimmed = value.trim().replace(/\s+/g, " ");
  if (!trimmed) return { number: "", name: "" };

  const [first, ...rest] = trimmed.split(" ");
  if (rest.length > 0 && /\d/.test(first)) {
    return { number: first.slice(0, 20), name: rest.join(" ") };
  }

  return { number: trimmed.slice(0, 20), name: trimmed };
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

function BirthDate({ bounds, onBirthChange, initialDate = "" }) {
  const [year, setYear] = useState(initialDate ? String(Number(initialDate.slice(0, 4))) : "");
  const [month, setMonth] = useState(initialDate ? String(Number(initialDate.slice(5, 7))) : "");
  const [day, setDay] = useState(initialDate ? String(Number(initialDate.slice(8, 10))) : "");
  const [firstYear, firstMonth, firstDay] = bounds.min.split("-").map(Number);
  const [lastYear, lastMonth, lastDay] = bounds.max.split("-").map(Number);
  const monthMin = Number(year) === firstYear ? firstMonth : 1;
  const monthMax = Number(year) === lastYear ? lastMonth : 12;
  const dayMin = Number(year) === firstYear && Number(month) === firstMonth ? firstDay : 1;
  const dayMax = Number(year) === lastYear && Number(month) === lastMonth
    ? lastDay
    : new Date(Date.UTC(Number(year), Number(month), 0)).getUTCDate();
  const isoDate = year && month && day
    ? [year, String(month).padStart(2, "0"), String(day).padStart(2, "0")].join("-")
    : "";

  useEffect(() => {
    onBirthChange(isoDate);
  }, [isoDate, onBirthChange]);

  return (
    <div role="group" aria-labelledby="birth-label">
      <div id="birth-label">Date of Birth *</div>
      <div className="birth-selects">
        <select aria-label="Birth year" required value={year} onChange={(event) => {
          setYear(event.target.value);
          setMonth("");
          setDay("");
        }}>
          <option value="" disabled>Year</option>
          {range(firstYear, lastYear).reverse().map(y => <option key={y}>{y}</option>)}
        </select>
        <select aria-label="Birth month" required disabled={!year} value={month} onChange={(event) => {
          setMonth(event.target.value);
          setDay("");
        }}>
          <option value="" disabled>Month</option>
          {year && range(monthMin, monthMax).map(m => (
            <option key={m} value={m}>{monthLabels[m - 1]}</option>
          ))}
        </select>
        <select aria-label="Birth day" required disabled={!month} value={day}
          onChange={(event) => setDay(event.target.value)}>
          <option value="" disabled>Day</option>
          {month && range(dayMin, dayMax).map(d => <option key={d}>{d}</option>)}
        </select>
      </div>
      <input type="hidden" name="date_of_birth" value={isoDate} />
      <span className="field-help">CareCompass supports ages 20–79.</span>
    </div>
  );
}

export default function IntakePage({ reviewExisting = false }) {
  const navigate = useNavigate();
  const location = useLocation();
  const [draft, setDraft] = useState(() => (!reviewExisting && location.state?.resumeIntake ? readIntakeDraft() : null));
  const [reviewLoaded, setReviewLoaded] = useState(!reviewExisting);
  const formRef = useRef(null);
  const measurementsRef = useRef(draft?.measurements || null);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [birthDate, setBirthDate] = useState(draft?.birthDate || "");
  const [pregnancy, setPregnancy] = useState(draft?.pregnancy || "");
  const [birthBounds, setBirthBounds] = useState(null);
  const [conditions, setConditions] = useState([]);
  const [conditionStatus, setConditionStatus] = useState("loading");
  const [conditionRequest, setConditionRequest] = useState(0);
  const [step, setStep] = useState(reviewExisting ? 1 : (Number.isInteger(draft?.step) ? draft.step : 0));
  const [streetAddress, setStreetAddress] = useState(draft?.streetAddress || "");
  const streetParts = splitStreetAddress(streetAddress);
  const rememberMeasurements = useCallback((snapshot) => {
    measurementsRef.current = snapshot;
  }, []);

  const today = birthBounds?.today;
  const age = birthDate && today
    ? Number(today.slice(0, 4)) - Number(birthDate.slice(0, 4)) -
      Number(today.slice(5) < birthDate.slice(5))
    : null;

  useEffect(() => {
    const controller = new AbortController();

    async function loadConditions() {
      try {
        const response = await fetch("/api/medical-conditions", { signal: controller.signal });
        const payload = await response.json().catch(() => ({}));
        const bounds = payload.birth_date_bounds?.min
          ? payload.birth_date_bounds
          : localBirthBounds();
        const available = Array.isArray(payload.conditions) && payload.conditions.length
          ? payload.conditions
          : FALLBACK_CONDITIONS;
        if (!response.ok && !payload.birth_date_bounds && !payload.conditions) {
          throw new Error("Medical conditions unavailable");
        }
        if (!controller.signal.aborted) {
          setBirthBounds(bounds);
          setConditions(available);
          setConditionStatus("ready");
        }
      } catch {
        if (!controller.signal.aborted) {
          setBirthBounds(localBirthBounds());
          setConditions(FALLBACK_CONDITIONS);
          setConditionStatus("ready");
        }
      }
    }

    loadConditions();
    return () => controller.abort();
  }, [conditionRequest]);

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "auto" });
  }, [step]);

  useEffect(() => {
    if (!draft || conditionStatus !== "ready" || !birthBounds || !formRef.current) return;
    applyFormFields(formRef.current, draft.fields);
  }, [draft, conditionStatus, birthBounds]);

  useEffect(() => {
    if (!reviewExisting) return;
    const controller = new AbortController();
    fetch("/api/my/intake", {
      credentials: "same-origin", cache: "no-store", signal: controller.signal,
    }).then(async response => {
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw Error(data.message || "Could not restore your intake.");
      const restored = {
        patientId: sessionStorage.getItem("carecompass_patient_id") || "saved",
        step: 1,
        fields: {
          ...data, age_at_diagnosis: String(data.age_at_diagnosis),
          location_geocoding_consent: data.location_geocoding_consent ? ["yes"] : [],
        },
        streetAddress: [data.street_number, data.street_name].filter(Boolean).join(" "),
        birthDate: data.date_of_birth,
        pregnancy: data.currently_pregnant,
        measurements: {
          units: "metric", height: { cm: String(data.height) },
          weight: { value: String(data.weight), units: "imperial" },
        },
      };
      setDraft(restored);
      setBirthDate(restored.birthDate);
      setPregnancy(restored.pregnancy);
      setStreetAddress(restored.streetAddress);
      setStep(1);
      setReviewLoaded(true);
    }).catch(error => {
      if (error.name !== "AbortError") {
        setError(error.message);
        setReviewLoaded(false);
      }
    });
    return () => controller.abort();
  }, [reviewExisting]);

  function saveDraft(nextStep = step) {
    if (reviewExisting) return;
    const form = formRef.current;
    if (!form) return;

    writeIntakeDraft({
      step: nextStep,
      streetAddress,
      birthDate,
      pregnancy,
      measurements: measurementsRef.current,
      fields: collectFormFields(form),
    });
  }

  function goBack() {
    if (step === 0 || (reviewExisting && step === 1)) {
      navigate(reviewExisting ? "/results" : "/");
      return;
    }

    setError("");
    setStep((current) => current - 1);
  }

  function goNext() {
    const form = document.querySelector(".intake-form");
    const section = form?.querySelectorAll(".form-section")[step];

    if (!section || !sectionIsValid(section)) return;

    if (step === 1) {
      const selectedRaceEthnicity = new FormData(form).getAll("race_ethnicity");

      if (selectedRaceEthnicity.length === 0) {
        setError("Please select at least one Race / Ethnic Background option.");
        return;
      }
    }

    if (step === 2 && conditionStatus !== "ready") {
      setError("The medical condition list needs to load before you continue.");
      return;
    }

    setError("");
    saveDraft(step + 1);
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
    const formData = new FormData(form);
    const selectedRaceEthnicity = formData.getAll("race_ethnicity");

    if (selectedRaceEthnicity.length === 0) {
      setError("Please select at least one Race / Ethnic Background option.");
      return;
    }

    const payload = Object.fromEntries(formData.entries());
    payload.race_ethnicity = selectedRaceEthnicity;
    payload.location_geocoding_consent = formData.has("location_geocoding_consent");
    setError("");
    setSaving(true);

    try {
      const response = await fetch(reviewExisting ? "/api/my/intake" : "/api/patients", {
        method: reviewExisting ? "PUT" : "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) {
        const detail = result.errors && Object.values(result.errors)[0];
        throw new Error(detail || result.message || "The intake could not be saved.");
      }

      sessionStorage.setItem("carecompass_patient_id", String(result.patient_id));
      saveDraft(6);
      navigate(reviewExisting ? "/survey?review=1" : "/survey", { state: { patientId: result.patient_id } });
    } catch (requestError) {
      setError(requestError.message || "The intake could not be saved. Please try again.");
      setSaving(false);
    }
  }

  return (
    <main className="intake-page">
      {/* HEADER */}

      <header className="page-header">
        <div className="brand">
          <BrandStamp className="brand-stamp" />
          CareCompass
        </div>

        <span className="version-label">
          PATIENT INTAKE
        </span>
      </header>

      {/* INTRO */}

      <section className="intake-intro">
        <p className="eyebrow">
          PATIENT INTAKE
        </p>

        <h1>{reviewExisting ? "Review your saved intake" : "Tell us about yourself"}</h1>

        <p className="intro-copy">{reviewExisting
          ? "Start at page 2 and review the saved details through page 7. Next, review and resubmit your saved health survey."
          : "Please provide the information below so CareCompass can prepare your health survey and future care recommendations."}</p>

        <p className="required-note">
          Fields marked with * are required.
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

      {reviewExisting && !reviewLoaded && <p className="notice" role="status">{error || "Loading saved intake…"}</p>}
      {(!reviewExisting || reviewLoaded) && <form
        ref={formRef}
        className="intake-form"
        noValidate
        onSubmit={handleSubmit}
      >
        {error && <p className="notice error" role="alert">{error}</p>}
        {/* =================================================
            PERSONAL INFORMATION
        ================================================= */}

        <section className={step === 0 ? "form-section" : "form-section section-hidden"}>
          <div className="form-section-heading">
            <h2>1. Personal Information</h2>

            <p>
              Your basic contact information.
            </p>
          </div>

          <div className="form-grid">
            <label>
              First Name *
              <input
                type="text"
                name="first_name"
                required
              />
            </label>

            <label>
              Middle Name
              <input
                type="text"
                name="middle_name"
              />
            </label>

            <label>
              Last Name *
              <input
                type="text"
                name="last_name"
                required
              />
            </label>

            <label>
              Phone Number *
              <input
                type="tel"
                name="phone_number"
                inputMode="tel"
                autoComplete="tel"
                pattern="(?=.*[0-9])[0-9-]+"
                title="Use numbers and dashes only"
                placeholder="Example: 555-123-4567"
                required
                onInput={(event) => {
                  event.currentTarget.value = keepPhoneCharacters(event.currentTarget.value);
                }}
              />
            </label>

            <label>
              Email Address *
              <input
                type="email"
                name="email_address"
                required
              />
            </label>
          </div>
        </section>

        {/* =================================================
            DEMOGRAPHIC INFORMATION
        ================================================= */}

        <section className={step === 1 ? "form-section" : "form-section section-hidden"}>
          <div className="form-section-heading">
            <h2>2. Demographic Information</h2>

            <p>
              This information may help
              CareCompass compare your health
              profile with relevant research.
            </p>
          </div>

          <div className="form-grid">
            {birthBounds && (
              <BirthDate
                bounds={birthBounds}
                onBirthChange={setBirthDate}
                initialDate={draft?.birthDate || ""}
              />
            )}

            <label>
              Sex at Birth *
              <select name="sex_at_birth" defaultValue="" required>
                <option value="" disabled>Select an option</option>
                <option value="Female">Female</option>
                <option value="Male">Male</option>
              </select>
            </label>

            <fieldset className="full-width checkbox-group">
              <legend>
                Race / Ethnic Background *
              </legend>

              <p className="field-help">
                Select all that apply. At least one
                selection is required.
              </p>

              <div className="checkbox-grid">
                <label className="checkbox-option">
                  <input
                    type="checkbox"
                    name="race_ethnicity"
                    value="American Indian or Alaska Native"
                  />

                  <span>
                    American Indian or Alaska
                    Native
                  </span>
                </label>

                <label className="checkbox-option">
                  <input
                    type="checkbox"
                    name="race_ethnicity"
                    value="Asian"
                  />

                  <span>
                    Asian
                  </span>
                </label>

                <label className="checkbox-option">
                  <input
                    type="checkbox"
                    name="race_ethnicity"
                    value="Black or African American"
                  />

                  <span>
                    Black or African American
                  </span>
                </label>

                <label className="checkbox-option">
                  <input
                    type="checkbox"
                    name="race_ethnicity"
                    value="Hispanic or Latino"
                  />

                  <span>
                    Hispanic or Latino
                  </span>
                </label>

                <label className="checkbox-option">
                  <input
                    type="checkbox"
                    name="race_ethnicity"
                    value="Middle Eastern or North African"
                  />

                  <span>
                    Middle Eastern or North African
                  </span>
                </label>

                <label className="checkbox-option">
                  <input
                    type="checkbox"
                    name="race_ethnicity"
                    value="Native Hawaiian or Other Pacific Islander"
                  />

                  <span>
                    Native Hawaiian or Other Pacific
                    Islander
                  </span>
                </label>

                <label className="checkbox-option">
                  <input
                    type="checkbox"
                    name="race_ethnicity"
                    value="White"
                  />

                  <span>
                    White
                  </span>
                </label>

                <label className="checkbox-option">
                  <input
                    type="checkbox"
                    name="race_ethnicity"
                    value="Other"
                  />

                  <span>
                    Other
                  </span>
                </label>
              </div>
            </fieldset>
          </div>
        </section>

        {/* =================================================
            HEALTH INFORMATION
        ================================================= */}

        <section className={step === 2 ? "form-section" : "form-section section-hidden"}>
          <div className="form-section-heading">
            <h2>3. Health Information</h2>

            <p>
              Tell us about your diagnosed
              condition and general health.
            </p>
          </div>

          <div className="intake-question">
            <label htmlFor="pregnancy">Are you currently pregnant? *</label>
            <select id="pregnancy" name="currently_pregnant" required value={pregnancy}
              onChange={event => setPregnancy(event.target.value)}>
              <option value="" disabled>Select an option</option>
              <option value="No">No</option>
              <option value="Yes">Yes</option>
            </select>
          </div>
          <Measurements
            key={reviewExisting ? `saved-${draft?.patientId || "loading"}` : "new"}
            pregnant={pregnancy === "Yes"}
            initial={draft?.measurements}
            onSnapshot={rememberMeasurements}
          />

          <div className="form-grid health-fields">
            <div>
              <label>
                Known Medical Condition *
                <select
                  name="medical_condition"
                  defaultValue=""
                  disabled={conditionStatus !== "ready"}
                  required
                >
                  <option value="">
                    {conditionStatus === "loading" ? "Loading conditions…" : "Select Condition"}
                  </option>
                  {conditions.map((condition) => (
                    <option key={condition} value={condition}>{condition}</option>
                  ))}
                </select>
                <span className="field-help">Choose your diagnosis from the conditions CareCompass supports.</span>
              </label>
              {conditionStatus === "empty" && (
                <p className="field-help" role="status">No medical conditions are currently available.</p>
              )}
              {conditionStatus === "error" && (
                <>
                  <p className="field-help" role="alert">The medical condition list could not be loaded.</p>
                  <button type="button" onClick={() => {
                    setConditionStatus("loading");
                    setConditionRequest((attempt) => attempt + 1);
                  }}>Try again</button>
                </>
              )}
            </div>

            <div className="intake-question">
              <label htmlFor="diagnosis-age">How old were you when first diagnosed with diabetes? *</label>
              <select id="diagnosis-age" name="age_at_diagnosis" required key={birthDate}
                disabled={age === null} defaultValue="" aria-describedby="diagnosis-help">
                <option value="">{age === null ? "Select your birth date first" : "Select age"}</option>
                {age !== null && range(0, age).map(value => (
                  <option key={value} value={value}>{value === 0 ? "Under 1 year" : value}</option>
                ))}
              </select>
              <span id="diagnosis-help">Choose your age in whole years. No exact date is needed.</span>
            </div>

            <label>
              Disease Stage *
              <select
                name="disease_stage"
                defaultValue=""
                required
              >
                <option value="">
                  Select stage
                </option>

                <option value="Early">
                  Early
                </option>

                <option value="Intermediate">
                  Intermediate
                </option>

                <option value="Advanced">
                  Advanced
                </option>

                <option value="Unknown">
                  Unknown
                </option>

                <option value="Not Applicable">
                  Not Applicable
                </option>
              </select>

              <span className="field-help">
                Select the current stage or
                progression of the diagnosed
                condition. Choose Unknown or Not
                Applicable when appropriate.
              </span>
            </label>

            <label className="full-width">
              Other Medical Conditions /
              Comorbidities
              <textarea
                name="comorbidities"
                rows="3"
              />
            </label>

            <label className="full-width">
              Father's Medical Conditions
              <textarea
                name="father_medical_conditions"
                rows="3"
              />
            </label>

            <label className="full-width">
              Mother's Medical Conditions
              <textarea
                name="mother_medical_conditions"
                rows="3"
              />
            </label>
          </div>
        </section>

        {/* =================================================
            ADDRESS
        ================================================= */}

        <section className={step === 3 ? "form-section" : "form-section section-hidden"}>
          <div className="form-section-heading">
            <h2>4. Address</h2>

            <p>
              Your current address information.
            </p>
          </div>

          <div className="form-grid">
            <label>
              Street address *
              <input
                type="text"
                required
                value={streetAddress}
                placeholder="Example: 10 Main Street"
                onChange={(event) => setStreetAddress(event.target.value)}
              />
              <input type="hidden" name="street_number" value={streetParts.number} />
              <input type="hidden" name="street_name" value={streetParts.name} />
            </label>

            <label>
              Apartment Number
              <input
                type="text"
                name="apartment_number"
              />
            </label>

            <label>
              City *
              <input
                type="text"
                name="city"
                placeholder="Example: New York City"
                required
              />
            </label>

            <label>
              State *
              <select name="state" defaultValue="" required>
                <option value="" disabled>Select state</option>
                {US_STATES.map((stateName) => (
                  <option key={stateName} value={stateName}>{stateName}</option>
                ))}
              </select>
            </label>

            <label>
              ZIP Code *
              <input
                type="text"
                name="zip_code"
                inputMode="numeric"
                pattern="[0-9]+"
                title="Use numbers only"
                placeholder="Example: 10001"
                required
                onInput={(event) => {
                  event.currentTarget.value = event.currentTarget.value.replace(/[^0-9]/g, "");
                }}
              />
            </label>
          </div>
        </section>

        {/* =================================================
            INSURANCE
        ================================================= */}

        <section className={step === 4 ? "form-section" : "form-section section-hidden"}>
          <div className="form-section-heading">
            <h2>5. Insurance</h2>

            <p>
              Optional. This information may
              eventually help CareCompass improve
              provider matching.
            </p>
          </div>

          <div className="form-grid">
            <label>
              Insurance Company
              <input
                type="text"
                name="insurance_company"
              />
            </label>

            <label>
              Plan Type
              <input
                type="text"
                name="plan_type"
              />
            </label>

            <label>
              Group Number
              <input
                type="text"
                name="group_number"
              />
            </label>
          </div>
        </section>

        {/* =================================================
            EMERGENCY CONTACT
        ================================================= */}

        <section className={step === 5 ? "form-section" : "form-section section-hidden"}>
          <div className="form-section-heading">
            <h2>6. Emergency Contact</h2>

            <p>
              Optional.
            </p>
          </div>

          <div className="form-grid">
            <label>
              Contact Name
              <input
                type="text"
                name="emergency_contact"
              />
            </label>

            <label>
              Relationship
              <input
                type="text"
                name="emergency_relationship"
              />
            </label>

            <label>
              Phone Number
              <input
                type="tel"
                name="emergency_phone_number"
                inputMode="tel"
                pattern="(?=.*[0-9])[0-9-]+"
                title="Use numbers and dashes only"
                placeholder="Example: 555-987-6543"
                onInput={(event) => {
                  event.currentTarget.value = keepPhoneCharacters(event.currentTarget.value);
                }}
              />
            </label>
          </div>
        </section>

        {/* =================================================
            PROVIDER SEARCH
        ================================================= */}

        <section className={step === 6 ? "form-section" : "form-section section-hidden"}>
          <div className="form-section-heading">
            <h2>7. Provider Search</h2>

            <p>
              Optional. Enter the area where you
              would prefer CareCompass to look for
              providers.
            </p>
          </div>

          <div className="form-grid">
            <label className="full-width">
              Preferred Search Location
              <input
                type="text"
                name="preferred_search_location"
                placeholder="Example: New York, NY or 10962"
              />
            </label>
            <label className="full-width checkbox-option">
              <input type="checkbox" name="location_geocoding_consent" value="yes" />
              <span>
                Use my entered address to look for nearby specialists.
                CareCompass will send only the address (not my health answers)
                to a mapping service such as Mapbox, Google, or the U.S. Census.
                This is optional; my care recommendations work without it.
              </span>
            </label>
          </div>
        </section>

        {/* =================================================
            BUTTONS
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
            disabled={(step === 2 && conditionStatus !== "ready") || (step === 6 && saving)}
            onClick={() => {
              if (step < 6) {
                goNext();
                return;
              }
              formRef.current?.requestSubmit();
            }}
          >
            {step < 6 ? "Next" : saving ? "Saving…" : "Continue to Health Survey"}
          </button>
        </div>
      </form>}

    </main>
  );
}
