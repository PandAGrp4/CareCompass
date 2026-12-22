import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import BrandStamp from "./BrandStamp.jsx";
import ManhattanProviders from "./ManhattanProviders.jsx";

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
  const patientId = sessionStorage.getItem("carecompass_patient_id");
  const surveySaved = Boolean(patientId) &&
    sessionStorage.getItem("carecompass_completed_survey") === patientId;
  const answers = surveyResult?.patientId === patientId ? surveyResult.answers : null;
  const recommendations = answers ? surveyResult.recommendations : null;
  const heading = useRef(null);
  const [locationStatus, setLocationStatus] = useState(null);


  useEffect(() => {
    heading.current?.focus();
    window.scrollTo(0, 0);
  }, []);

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
        {!surveySaved && (
          <Link className="results-action" to={patientId ? "/survey" : "/intake"}>
            {patientId ? "Continue to health survey" : "Start intake"}
          </Link>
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
                        <p><a href={item.source}>Learn about {item.specialist.toLowerCase()} care</a></p>
                      )}
                      <ManhattanProviders specialist={item.specialist} />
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
