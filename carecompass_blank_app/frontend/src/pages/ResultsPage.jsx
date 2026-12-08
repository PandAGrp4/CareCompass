import {
    useLocation,
    useNavigate,
  } from "react-router-dom";
  
  
  const styles = {
    page: {
      maxWidth: "1100px",
      margin: "0 auto",
      padding: "32px 40px 60px",
    },
  
    intro: {
      maxWidth: "800px",
      margin: "48px 0 34px",
    },
  
    title: {
      margin: "0 0 14px",
      fontSize: "clamp(2rem, 5vw, 3rem)",
      lineHeight: "1.1",
      letterSpacing: "-0.045em",
    },
  
    description: {
      margin: "0",
      color: "#4a5e6e",
      fontSize: "1.05rem",
      lineHeight: "1.7",
    },
  
    notice: {
      marginBottom: "24px",
      padding: "18px 20px",
      border: "1px solid #dbe4eb",
      borderRadius: "10px",
      background: "#eaf3f5",
    },
  
    noticeTitle: {
      margin: "0 0 6px",
      fontSize: "1rem",
    },
  
    noticeText: {
      margin: "0",
      color: "#526778",
      fontSize: "0.9rem",
    },
  
    section: {
      marginBottom: "24px",
      padding: "26px",
      border: "1px solid #dbe4eb",
      borderRadius: "10px",
      background: "white",
    },
  
    sectionHeader: {
      marginBottom: "20px",
      paddingBottom: "16px",
      borderBottom: "1px solid #e5ebef",
    },
  
    sectionTitle: {
      margin: "0 0 5px",
      fontSize: "1.25rem",
    },
  
    sectionDescription: {
      margin: "0",
      color: "#647889",
      fontSize: "0.875rem",
    },
  
    emptyState: {
      padding: "28px 20px",
      border: "1px dashed #cbd7e1",
      borderRadius: "8px",
      textAlign: "center",
      color: "#5e7182",
      background: "#f9fbfc",
    },
  
    cards: {
      display: "grid",
      gap: "18px",
    },
  
    card: {
      padding: "22px",
      border: "1px solid #dbe4eb",
      borderRadius: "9px",
      background: "#ffffff",
    },
  
    cardTop: {
      display: "flex",
      justifyContent: "space-between",
      alignItems: "flex-start",
      flexWrap: "wrap",
      gap: "12px",
      marginBottom: "16px",
    },
  
    specialistName: {
      margin: "0",
      fontSize: "1.2rem",
    },
  
    relevanceBadge: {
      padding: "5px 10px",
      borderRadius: "999px",
      background: "#e4f2f0",
      color: "#226158",
      fontSize: "0.8rem",
      fontWeight: "700",
    },
  
    label: {
      margin: "18px 0 5px",
      color: "#344d5d",
      fontSize: "0.8rem",
      fontWeight: "700",
      textTransform: "uppercase",
      letterSpacing: "0.05em",
    },
  
    text: {
      margin: "0",
      color: "#526778",
      lineHeight: "1.65",
    },
  
    evidenceList: {
      margin: "8px 0 0",
      paddingLeft: "20px",
      color: "#526778",
    },
  
    scoreContainer: {
      marginTop: "18px",
    },
  
    scoreTrack: {
      height: "8px",
      overflow: "hidden",
      borderRadius: "999px",
      background: "#e4ebf0",
    },
  
    scoreFill: {
      height: "100%",
      borderRadius: "999px",
      background: "#17677b",
    },
  
    scoreText: {
      marginTop: "6px",
      color: "#647889",
      fontSize: "0.8rem",
    },
  
    providerPlaceholder: {
      padding: "22px",
      borderRadius: "8px",
      background: "#f7f9fb",
      color: "#526778",
    },
  
    actions: {
      display: "flex",
      justifyContent: "space-between",
      flexWrap: "wrap",
      gap: "12px",
      marginTop: "28px",
    },
  
    secondaryButton: {
      padding: "11px 18px",
      border: "1px solid #cbd7e1",
      borderRadius: "6px",
      background: "white",
      color: "#294454",
      cursor: "pointer",
      fontWeight: "600",
    },
  
    primaryButton: {
      padding: "11px 18px",
      border: "1px solid #173f58",
      borderRadius: "6px",
      background: "#173f58",
      color: "white",
      cursor: "pointer",
      fontWeight: "600",
    },
  };
  
  
  function RecommendationCard({
    recommendation,
  }) {
    const relevanceScore =
      typeof recommendation.relevance_score === "number"
        ? Math.max(
            0,
            Math.min(
              100,
              recommendation.relevance_score,
            ),
          )
        : null;
  
    return (
      <article style={styles.card}>
        <div style={styles.cardTop}>
          <div>
            <p className="eyebrow">
              SUGGESTED SPECIALIST
            </p>
  
            <h3 style={styles.specialistName}>
              {recommendation.specialist_name}
            </h3>
          </div>
  
          {recommendation.relevance_level && (
            <span style={styles.relevanceBadge}>
              {
                recommendation.relevance_level
              }{" "}
              relevance
            </span>
          )}
        </div>
  
        <p style={styles.label}>
          Why this may be relevant
        </p>
  
        <p style={styles.text}>
          {recommendation.rationale}
        </p>
  
        {Array.isArray(
          recommendation.evidence,
        ) &&
          recommendation.evidence.length >
            0 && (
            <>
              <p style={styles.label}>
                Supporting evidence
              </p>
  
              <ul style={styles.evidenceList}>
                {recommendation.evidence.map(
                  (item, index) => (
                    <li key={index}>
                      {item}
                    </li>
                  ),
                )}
              </ul>
            </>
          )}
  
        {relevanceScore !== null && (
          <div style={styles.scoreContainer}>
            <p style={styles.label}>
              Research relevance
            </p>
  
            <div
              style={styles.scoreTrack}
              aria-label={`Research relevance score ${relevanceScore} out of 100`}
            >
              <div
                style={{
                  ...styles.scoreFill,
                  width: `${relevanceScore}%`,
                }}
              />
            </div>
  
            <p style={styles.scoreText}>
              {relevanceScore} / 100
            </p>
          </div>
        )}
      </article>
    );
  }
  
  
  export default function ResultsPage() {
    const navigate = useNavigate();
    const location = useLocation();
  
    /*
      Later the recommendation engine can
      navigate here with:
  
      navigate("/results", {
        state: {
          patientId: 123,
          recommendations: [...]
        }
      });
  
      For now, the page intentionally defaults
      to an empty recommendation list rather
      than inventing medical recommendations.
    */
  
    const patientId =
      location.state?.patientId || null;
  
    const recommendations =
      Array.isArray(
        location.state?.recommendations,
      )
        ? location.state.recommendations
        : [];
  
    const hasRecommendations =
      recommendations.length > 0;
  
    return (
      <main style={styles.page}>
        {/* HEADER */}
  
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
            CARE RECOMMENDATIONS
          </span>
        </header>
  
  
        {/* INTRO */}
  
        <section style={styles.intro}>
          <p className="eyebrow">
            YOUR CARECOMPASS RESULTS
          </p>
  
          <h1 style={styles.title}>
            Your suggested care team
          </h1>
  
          <p style={styles.description}>
            CareCompass compares the
            information you provided with
            relevant health research to
            identify specialist categories
            that may be useful to discuss with
            your healthcare team.
          </p>
        </section>
  
  
        {/* SAFETY / EXPLANATION */}
  
        <section style={styles.notice}>
          <h2 style={styles.noticeTitle}>
            About these suggestions
          </h2>
  
          <p style={styles.noticeText}>
            These results are
            research-informed suggestions,
            not a diagnosis or medical order.
            A licensed healthcare professional
            should help determine which care
            is appropriate for you.
          </p>
        </section>
  
  
        {/* PATIENT REFERENCE */}
  
        {patientId && (
          <section style={styles.notice}>
            <h2 style={styles.noticeTitle}>
              Recommendation record
            </h2>
  
            <p style={styles.noticeText}>
              Patient reference: {patientId}
            </p>
          </section>
        )}
  
  
        {/* RECOMMENDATIONS */}
  
        <section style={styles.section}>
          <div style={styles.sectionHeader}>
            <h2 style={styles.sectionTitle}>
              Suggested Specialists
            </h2>
  
            <p
              style={
                styles.sectionDescription
              }
            >
              Specialists will be listed
              according to how closely the
              patient's characteristics match
              patterns found in the CareCompass
              research data.
            </p>
          </div>
  
          {hasRecommendations ? (
            <div style={styles.cards}>
              {recommendations.map(
                (
                  recommendation,
                  index,
                ) => (
                  <RecommendationCard
                    key={
                      recommendation.specialist_id ||
                      recommendation.specialist_name ||
                      index
                    }
                    recommendation={
                      recommendation
                    }
                  />
                ),
              )}
            </div>
          ) : (
            <div style={styles.emptyState}>
              <strong>
                Recommendations have not been
                generated yet.
              </strong>
  
              <p>
                This page is ready for the
                CareCompass recommendation
                engine. Once the research
                matching model is connected,
                suggested specialist
                categories will appear here.
              </p>
            </div>
          )}
        </section>
  
  
        {/* PRIORITIZATION */}
  
        <section style={styles.section}>
          <div style={styles.sectionHeader}>
            <h2 style={styles.sectionTitle}>
              Care Priority
            </h2>
  
            <p
              style={
                styles.sectionDescription
              }
            >
              This section will help organize
              suggested specialists after the
              prioritization model is
              completed.
            </p>
          </div>
  
          <div style={styles.emptyState}>
            Priority rankings are not
            available yet. They will be added
            after the prescriptive model is
            developed.
          </div>
        </section>
  
  
        {/* PROVIDERS */}
  
        <section style={styles.section}>
          <div style={styles.sectionHeader}>
            <h2 style={styles.sectionTitle}>
              Nearby Providers
            </h2>
  
            <p
              style={
                styles.sectionDescription
              }
            >
              CareCompass will eventually
              match suggested specialist
              categories with providers near
              the patient's preferred search
              location.
            </p>
          </div>
  
          <div
            style={
              styles.providerPlaceholder
            }
          >
            Provider matching has not been
            run yet.
          </div>
        </section>
  
  
        {/* ACTIONS */}
  
        <div style={styles.actions}>
          <button
            type="button"
            style={styles.secondaryButton}
            onClick={() =>
              navigate("/survey")
            }
          >
            Back to Health Survey
          </button>
  
          <button
            type="button"
            style={styles.primaryButton}
            onClick={() => navigate("/")}
          >
            Return Home
          </button>
        </div>
      </main>
    );
  }