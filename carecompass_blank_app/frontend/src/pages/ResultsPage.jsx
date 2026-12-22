import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import BrandStamp from "./BrandStamp.jsx";
import NearbyDoctors from "./NearbyDoctors.jsx";
import { cdcSpecialistUrl } from "../data/cdcSpecialistLinks.js";

const sections = [
  ["General health", {
    insulin: "Currently taking insulin",
    hypertension: "History of high blood pressure",
    exercise30: "Physical activity in the past 30 days",
    walking_serious: "Serious difficulty walking or climbing stairs",
    smoking: "Smoking status",
  }],
  ["Vision and hearing", {
    vision_severe: "Serious vision difficulty",
    hearing_status: "Hearing",
  }],
  ["Foot health and mobility", {
    slow_foot_sore: "Slow-healing foot sore",
    walk_quartermile: "Difficulty walking a quarter mile",
    joint_symptom_screen: "Joint symptoms in the past 30 days",
    right_ankle_symptoms: "Right ankle symptoms",
    left_ankle_symptoms: "Left ankle symptoms",
    right_toe_symptoms: "Right toe symptoms",
    left_toe_symptoms: "Left toe symptoms",
  }],
  ["Balance and health history", {
    balance_vertigo: "Vertigo or spinning sensation",
    balance_blurred_vision: "Blurred vision when moving your head",
    balance_unsteady: "Feeling unsteady",
    balance_lightheaded: "Light-headedness",
    stroke_dx: "History of stroke",
    kidney_dx: "History of kidney disease",
  }],
  ["Dental health", {
    toothloss: "Permanent teeth removed",
    dental_recency: "Last dental visit",
  }],
];

const nutrition = {
  fruit: "Fruit, excluding juice",
  fruit_juice: "100% fruit juice",
  leafy_salads: "Leafy or green salads",
  fried_potatoes: "Fried potatoes",
  other_potatoes: "Other potatoes or sweet potatoes",
  other_vegetables: "Other vegetables",
};

function AnswerSection({ title, rows }) {
  return (
    <section className="results-panel">
      <h3>{title}</h3>
      <dl className="results-answers">
        {rows.map(([label, answer]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{answer}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

export default function ResultsPage({ surveyResult }) {
  const [restored, setRestored] = useState(null);
  const [generatedCode, setGeneratedCode] = useState(null);
  const [codeError, setCodeError] = useState("");
  const [restoreStatus, setRestoreStatus] = useState("loading");
  const result = surveyResult || restored;
  const patientId = result?.patientId || sessionStorage.getItem("carecompass_patient_id");
  const answers = result?.answers || null;
  const recommendations = result?.recommendations || null;
  const surveySaved = Boolean(answers && recommendations);
  const recoveryCode = generatedCode || surveyResult?.recoveryCode || null;
  const heading = useRef(null);
  const [locationStatus, setLocationStatus] = useState(null);
  const [nearby, setNearby] = useState({ status: "loading", specialties: {} });
  const [zipSearch, setZipSearch] = useState("");
  const [zipConsent, setZipConsent] = useState(false);
  const [zipLoading, setZipLoading] = useState(false);
  const [zipMessage, setZipMessage] = useState("");


  useEffect(() => {
    heading.current?.focus();
    window.scrollTo(0, 0);
  }, []);

  useEffect(() => {
    if (surveyResult?.answers) {
      setRestoreStatus("ready");
      return;
    }
    const controller = new AbortController();
    fetch("/api/my/results", {
      credentials: "same-origin", cache: "no-store", signal: controller.signal,
    }).then(async response => {
      if (!response.ok) throw Error("No saved results available in this browser.");
      const data = await response.json();
      const patient = String(data.patient_id);
      sessionStorage.setItem("carecompass_patient_id", patient);
      sessionStorage.setItem("carecompass_completed_survey", patient);
      setRestored({ patientId: patient, answers: data.answers,
                    recommendations: data.recommendations });
      setRestoreStatus("ready");
    }).catch(error => {
      if (error.name !== "AbortError") setRestoreStatus("unavailable");
    });
    return () => controller.abort();
  }, [surveyResult]);

  useEffect(() => {
    if (!surveySaved || !patientId) return;
    const controller = new AbortController();
    fetch(`/api/patients/${patientId}/location`, {
      signal: controller.signal, credentials: "same-origin", cache: "no-store",
    })
      .then((response) => response.ok ? response.json() : null)
      .then((data) => { if (data) setLocationStatus(data); })
      .catch(() => {});
    return () => controller.abort();
  }, [patientId, surveySaved]);

  useEffect(() => {
    if (!surveySaved || !patientId) return;
    const controller = new AbortController();
    setNearby({ status: "loading", specialties: {} });
    fetch("/api/my/nearby-doctors", {
      credentials: "same-origin", cache: "no-store", signal: controller.signal,
    }).then(async response => {
      if (!response.ok) throw new Error("Nearby doctors unavailable");
      return response.json();
    }).then((data) => setNearby(data))
      .catch(error => {
        if (error.name !== "AbortError")
          setNearby({ status: "error", specialties: {} });
      });
    return () => controller.abort();
  }, [patientId, surveySaved]);

  async function searchDoctorsByZip(event) {
    event.preventDefault();
    setZipMessage("");
    setZipLoading(true);
    try {
      const response = await fetch("/api/my/doctor-search-location", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ zip_code: zipSearch, consent: zipConsent }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw Error(data.message || "Couldn't find this ZIP code.");
      if (data.nearby) setNearby(data.nearby);
      setZipMessage(
        "Showing the nearest listed providers using the approximate center of ZIP " +
        data.location.zip_code + ". Distances are straight-line estimates."
      );
    } catch (error) {
      setZipMessage(error.message);
    } finally {
      setZipLoading(false);
    }
  }

  async function createRecoveryCode() {
    setCodeError("");
    try {
      const response = await fetch("/api/my/recovery-code", {
        method: "POST", credentials: "same-origin",
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw Error(data.message || "Could not generate a recovery code.");
      setGeneratedCode(data.recovery_code);
    } catch (error) {
      setCodeError(error.message);
    }
  }

  return (
    <main className="results-page">
      <header className="page-header">
        <div className="brand">
          <BrandStamp className="brand-stamp" />
          CareCompass
        </div>
      </header>

      <section className="welcome-hero intro" aria-labelledby="results-title">
        <p className="eyebrow">YOUR RESULTS</p>
        <h1 id="results-title" ref={heading} tabIndex={-1}>Your CareCompass results</h1>
        {surveySaved ? (
          <p className="intro-copy">Your intake and health survey were saved successfully.</p>
        ) : (
          <p className="intro-copy">
            {patientId ? "Complete your health survey to finish." : "Start with the intake form, then complete the health survey."}
          </p>
        )}
        {!surveySaved && restoreStatus === "loading" && (
          <p className="intro-copy">Checking for your saved results…</p>
        )}
        {!surveySaved && restoreStatus === "unavailable" && (
          <p className="intro-copy">
            Results are not available in this browser. You can recover them using
            your first-page contact details and private recovery code.
          </p>
        )}
        {!surveySaved && restoreStatus !== "loading" && (
          <Link className="results-action" to="/results/recover">Recover saved results</Link>
        )}
      </section>

      {surveySaved ? (
        <>
          {locationStatus && (
            <section className="results-panel" aria-labelledby="location-status-heading">
              <h2 id="location-status-heading">Address lookup for nearby care</h2>
              {!locationStatus.location_geocoding_consent ? (
                <p>Address lookup was not enabled. Care recommendations do not require it.</p>
              ) : (
                <>
                  <p>Home address: {locationStatus.geocode_home_status === "stored"
                    ? `Located using ${locationStatus.geocode_home_provider} (approximate coordinates saved).`
                    : locationStatus.geocode_home_status === "temporary"
                      ? "Located temporarily. Coordinates were not stored due to provider restrictions."
                      : "The address could not be located. Your care recommendations are unaffected."}</p>
                  {locationStatus.preferred_search_location && (
                    <p>Preferred search location: {locationStatus.preferred_geocode_status === "stored"
                      ? `Located using ${locationStatus.preferred_geocode_provider}.`
                      : locationStatus.preferred_geocode_status === "temporary"
                        ? "Located temporarily; coordinates were not saved."
                        : "Not located. Try a complete street address instead."}</p>
                  )}
                </>
              )}
            </section>
          )}
          {recoveryCode && (
            <section className="results-panel" aria-label="Private results recovery code">
              <h2>Save your results recovery code</h2>
              <p>Keep this code somewhere private. It is shown only after submission.
                 It lets you recover these results on another device together with
                 the contact information from your first intake page. It expires
                 in 30 days. Anyone who has the code and those details could
                 access your health results.</p>
              <p><strong>Recovery code:</strong> <code>{recoveryCode}</code></p>
              <button className="results-panel-action" type="button" onClick={() => navigator.clipboard?.writeText(recoveryCode)}>
                Copy recovery code
              </button>
            </section>
          )}
          {!recoveryCode && (
            <section className="results-panel">
              <h2>Keep a recovery code</h2>
              <p>Generate a private code to reopen these saved results on another
                 device using your first-page contact details. Keep it private.</p>
              {codeError && <p className="notice error" role="alert">{codeError}</p>}
              <button className="results-panel-action" type="button" onClick={createRecoveryCode}>
                Generate a recovery code
              </button>
            </section>
          )}
          <section className="results-panel">
            <h2>Review your intake information</h2>
            <p>Start at page 2, review the rest of your intake and health survey
               with your previously saved answers already filled in, then resubmit.</p>
            <Link className="results-action results-panel-action" to="/intake/review">
              Review intake from page 2
            </Link>
          </section>
          <section className="results-panel" aria-labelledby="doctor-search-heading">
            <h2 id="doctor-search-heading">Find specialists near a ZIP code</h2>
            <p>
              Enter a five-digit U.S. ZIP code to find up to five nearby listed
              doctors for each recommended specialty. This uses approximate Census
              ZIP-area coordinates, without a paid map account. Your ZIP search
              and its coordinates are not saved to your patient record.
            </p>
            <form onSubmit={searchDoctorsByZip}>
              <label>
                ZIP code
                <input type="text" inputMode="numeric" pattern="[0-9]{5}"
                  maxLength={5} required placeholder="Example: 10001"
                  value={zipSearch} onChange={e => setZipSearch(e.target.value)}
                  autoComplete="postal-code" />
              </label>
              <label className="full-width checkbox-option" style={{ marginTop: "12px" }}>
                <input type="checkbox" required checked={zipConsent}
                  onChange={e => setZipConsent(e.target.checked)} />
                <span>I agree to use this ZIP code for this search only.
                  It will not be saved to my patient record.</span>
              </label>
              <button className="primary-form-button results-panel-action" type="submit"
                disabled={zipLoading}>
                {zipLoading ? "Finding providers…" : "Find my nearest specialists"}
              </button>
              {zipMessage && <p role="status" className="report-note">{zipMessage}</p>}
            </form>
          </section>
          <section aria-labelledby="recommendations-title">
            <h2 id="recommendations-title">Recommended care team</h2>
            {recommendations?.length ? (
              <>
                <p className="intro-copy">
                  Start with primary care. The discussion topics below combine your
                  reported health concerns with diabetes preventive-care guidelines.
                  A clinician should decide whether and when referrals are appropriate.
                </p>
                <ol className="care-plan">
                  {recommendations.map((item) => (
                    <li className="results-panel" key={item.specialist}>
                      <h3>{item.specialist}</h3>
                      {item.discussion_level && (
                        <p className="eyebrow">{item.discussion_level}</p>
                      )}
                      <p><strong>Why it’s suggested</strong> {item.why}</p>
                      <p><strong>What they do</strong> {item.role}</p>
                      <p><strong>Next step</strong> {item.next_step}</p>
                      {item.source && (
                        <p><a href={item.source} target="_blank" rel="noopener noreferrer">
                          Learn about {item.specialist.toLowerCase()} care
                        </a></p>
                      )}
                      <p>
                        <a href={cdcSpecialistUrl(item.specialist)}
                           target="_blank" rel="noopener noreferrer">
                          CDC: Learn about {item.specialist.toLowerCase()} and diabetes care
                        </a>
                      </p>
                      <NearbyDoctors specialist={item.specialist}
                        doctors={nearby.specialties?.[item.specialist]}
                        status={nearby.status} source={nearby.source} />
                    </li>
                  ))}
                </ol>
              </>
            ) : (
              <p className="notice">Your care plan is available on the page that opens after a successful survey submission.</p>
            )}
          </section>
          <section aria-labelledby="survey-summary-title">
            <h2 id="survey-summary-title">Your survey answers</h2>
            {answers ? (
              <>
                {sections.map(([title, fields]) => (
                  <AnswerSection key={title} title={title} rows={Object.entries(fields)
                    .filter(([name]) => answers[name] != null)
                    .map(([name, label]) => [label, answers[name]])} />
                ))}
                <AnswerSection title="Nutrition" rows={Object.entries(nutrition).map(([name, label]) => {
                  const frequency = answers[`${name}_frequency`];
                  const period = answers[`${name}_period`];
                  return [label, `${frequency} per ${period}`];
                })} />
              </>
            ) : (
              <p className="notice">The answer summary is available immediately after submission.</p>
            )}
          </section>
          <Link className="results-action" to="/">Return home</Link>
        </>
      ) : null}

    </main>
  );
}
