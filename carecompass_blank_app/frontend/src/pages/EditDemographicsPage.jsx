import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

const RACES = [
  "American Indian or Alaska Native", "Asian", "Black or African American",
  "Hispanic or Latino", "Middle Eastern or North African",
  "Native Hawaiian or Other Pacific Islander", "White", "Other",
];

export default function EditDemographicsPage({ onSaved }) {
  const navigate = useNavigate();
  const [form, setForm] = useState(null);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    fetch("/api/my/demographics", {
      credentials: "same-origin", cache: "no-store", signal: controller.signal,
    }).then(async response => {
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw Error(data.message || "Could not load your information.");
      setForm(data);
    }).catch(e => { if (e.name !== "AbortError") setError(e.message); });
    return () => controller.abort();
  }, []);

  async function handleSubmit(event) {
    event.preventDefault();
    setSaving(true);
    setError("");
    try {
      const response = await fetch("/api/my/demographics", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify({
          date_of_birth: form.date_of_birth,
          sex_at_birth: form.sex_at_birth,
          race_ethnicity: form.race_ethnicity,
        }),
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw Error(Object.values(payload.errors || {})[0] || payload.message || "Update failed.");
      }
      if (payload.results) {
        const data = payload.results;
        sessionStorage.setItem("carecompass_patient_id", String(data.patient_id));
        sessionStorage.setItem("carecompass_completed_survey", String(data.patient_id));
        onSaved({ patientId: String(data.patient_id), answers: data.answers,
                  recommendations: data.recommendations });
      }
      navigate("/results", { replace: true });
    } catch (e) {
      setError(e.message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <main className="page-container">
      <section className="welcome-hero intro">
        <p className="eyebrow">REVIEW INTAKE</p>
        <h1>2. Demographic Information</h1>
        <p className="intro-copy">
          Edit the same fields from page 2 of your intake. Saving updates your
          existing patient record and recalculates your saved care recommendations.
        </p>
      </section>
      {error && <p className="notice error" role="alert">{error}</p>}
      {!form ? (
        <p>{error ? "You may need to recover your results first." : "Loading your information…"}</p>
      ) : (
        <form className="intake-form" onSubmit={handleSubmit}>
          <section className="form-section">
            <div className="form-grid">
              <label>Date of birth *
                <input type="date" required value={form.date_of_birth}
                  onChange={event => setForm({ ...form, date_of_birth: event.target.value })} />
              </label>
              <label>Sex at birth *
                <select required value={form.sex_at_birth}
                  onChange={event => setForm({ ...form, sex_at_birth: event.target.value })}>
                  <option value="Female">Female</option>
                  <option value="Male">Male</option>
                </select>
              </label>
              <fieldset className="full-width checkbox-group">
                <legend>Race / Ethnic Background *</legend>
                <p className="field-help">Select all that apply.</p>
                <div className="checkbox-grid">
                  {RACES.map(value => (
                    <label className="checkbox-option" key={value}>
                      <input type="checkbox" checked={form.race_ethnicity.includes(value)}
                        onChange={event => setForm({
                          ...form,
                          race_ethnicity: event.target.checked
                            ? [...form.race_ethnicity, value]
                            : form.race_ethnicity.filter(x => x !== value),
                        })} />
                      <span>{value}</span>
                    </label>
                  ))}
                </div>
              </fieldset>
            </div>
            <div className="form-actions">
              <Link to="/results" className="results-action">Cancel</Link>
              <button className="primary-form-button" type="submit" disabled={saving}>
                {saving ? "Saving…" : "Save changes and return to results"}
              </button>
            </div>
          </section>
        </form>
      )}
    </main>
  );
}
