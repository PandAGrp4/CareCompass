import { useState } from "react";
import { useNavigate, Link } from "react-router-dom";

export default function RecoverResultsPage({ onRecovered }) {
  const navigate = useNavigate();
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setSaving(true);
    try {
      const payload = Object.fromEntries(new FormData(event.currentTarget));
      const response = await fetch("/api/results/recover", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "same-origin",
        body: JSON.stringify(payload),
      });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.message || "Unable to recover results.");
      sessionStorage.setItem("carecompass_patient_id", String(result.patient_id));
      sessionStorage.setItem("carecompass_completed_survey", String(result.patient_id));
      onRecovered({
        patientId: String(result.patient_id),
        answers: result.answers,
        recommendations: result.recommendations,
      });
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
        <p className="eyebrow">SAVED RESULTS</p>
        <h1>Return to your CareCompass results</h1>
        <p className="intro-copy">
          Enter the contact details from your first intake page and the private
          recovery code you received when you finished your survey.
          A name or email address alone cannot unlock medical results.
        </p>
      </section>
      <form className="intake-form" onSubmit={handleSubmit}>
        <section className="form-section">
          <div className="form-grid">
            <label>First name <input name="first_name" required autoComplete="given-name" /></label>
            <label>Last name <input name="last_name" required autoComplete="family-name" /></label>
            <label>Email address <input type="email" name="email_address" required autoComplete="email" /></label>
            <label>Phone number <input type="tel" name="phone_number" required autoComplete="tel" /></label>
            <label className="full-width">Recovery code
              <input name="recovery_code" required autoComplete="off" />
            </label>
          </div>
          <p className="field-help">
            Codes expire after 30 days. If you lost the code and this browser
            no longer has an active session, the pilot cannot safely recover
            the results by personal information alone.
          </p>
          {error && <p role="alert" className="notice error">{error}</p>}
          <button type="submit" className="primary-form-button" disabled={saving}>
            {saving ? "Checking…" : "Open saved results"}
          </button>
        </section>
      </form>
      <Link to="/">Return home</Link>
    </main>
  );
}
