import { Link } from "react-router-dom";
import BrandStamp from "./BrandStamp.jsx";

export default function HomePage() {
  return (
    <main className="page-container">
      <header className="page-header">
        <div className="brand">
          <BrandStamp className="brand-stamp" />
          CareCompass
        </div>

        <span className="version-label">
          PATIENT CARE NAVIGATION
        </span>
      </header>

      <section className="home-logo-banner">
  <img
    className="home-logo"
    src="/carecompass-emblem.jpeg"
    alt="CareCompass compass emblem"
  />

  <div className="home-brand-text">
    <h2 className="home-brand-name">
      CareCompass LLC.
    </h2>

    <p className="home-brand-tagline">
      Guiding you toward the right care
    </p>
  </div>
</section>

      
<section className="welcome-hero">
  <div className="welcome-hero-content">
    <p className="eyebrow">
      WELCOME TO CARECOMPASS
    </p>

    <h1>
      Find the right kind of care for your health needs.
    </h1>

    <p className="welcome-description">
      CareCompass uses information you provide,
      health research, and specialist-care data
      to help identify medical specialties that
      may be relevant to you.
    </p>

    <Link
      className="primary-link-button"
      to="/intake"
    >
      Get Started
    </Link>
    <p style={{marginTop: "16px"}}>
      Already completed a survey? <Link to="/results">Return to my results</Link>
      {" · "}<Link to="/results/recover">Recover results with my code</Link>
    </p>
  </div>

  <div className="welcome-hero-image">
    <img
      src="/carecompass-consultation.png"
      alt="Doctor having a friendly consultation with a patient"
    />
  </div>
</section>


      <section className="how-it-works">
        <p className="eyebrow">HOW IT WORKS</p>

        <h2>
          Your path to a care recommendation
        </h2>

        <div className="steps-grid">
          <article className="step-card">
            <span className="step-index" aria-hidden="true">1</span>
            <h3>1. Tell us about yourself</h3>

            <p>
              Complete an intake form with your
              demographic, health, and location
              information.
            </p>
          </article>

          <article className="step-card">
            <span className="step-index" aria-hidden="true">2</span>
            <h3>2. Complete a health survey</h3>

            <p>
              Answer questions about your health
              history, symptoms, and lifestyle.
            </p>
          </article>

          <article className="step-card">
            <span className="step-index" aria-hidden="true">3</span>
            <h3>3. Review your recommendations</h3>

            <p>
              CareCompass compares your information
              with research to identify specialist
              types that may be relevant to you.
            </p>
          </article>

          <article className="step-card">
            <span className="step-index" aria-hidden="true">4</span>
            <h3>4. Find nearby care</h3>

            <p>
              Review specialist information and find
              providers near your preferred search
              area.
            </p>
          </article>
        </div>
      </section>

      <section className="disclaimer">
        <h2>Important information</h2>

        <p>
          CareCompass provides research-informed
          health guidance for educational purposes.
          It does not provide a medical diagnosis
          and does not replace evaluation or
          treatment by a licensed healthcare
          professional.
        </p>
      </section>

    </main>
  );
}
