import {
    useCallback,
    useEffect,
    useState,
  } from "react";
  
  import { Link } from "react-router-dom";
  
  const formatNumber = new Intl.NumberFormat("en-US", {
    maximumFractionDigits: 1,
  });

  function CollapsibleSection({
    id,
    label,
    open,
    onToggle,
    children,
  }) {
    return (
      <section className="collapsible-section">
        <h2 className="collapsible-heading">
          <button
            type="button"
            className="section-toggle"
            aria-expanded={open}
            aria-controls={id}
            onClick={onToggle}
          >
            <span className="eyebrow">{label}</span>
            <span
              className="section-toggle-icon"
              aria-hidden="true"
            >
              {open ? "▾" : "▸"}
            </span>
          </button>
        </h2>

        <div id={id} hidden={!open}>
          {children}
        </div>
      </section>
    );
  }
  
  export default function HomePage() {
    const [results, setResults] = useState(null);
    const [selectedGroup, setSelectedGroup] =
      useState("all");
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState("");
    const [howItWorksOpen, setHowItWorksOpen] =
      useState(false);
    const [demoOpen, setDemoOpen] = useState(false);
    const [eyeHealthOpen, setEyeHealthOpen] =
      useState(false);
  
    const loadResults = useCallback(async (signal) => {
      setLoading(true);
      setError("");
  
      try {
        const response = await fetch("/api/clusters", {
          signal,
        });
  
        if (!response.ok) {
          throw new Error(
            "The results could not be loaded.",
          );
        }
  
        const data = await response.json();
  
        if (
          !Array.isArray(data.records) ||
          !Array.isArray(data.groups)
        ) {
          throw new Error(
            "The results could not be read.",
          );
        }
  
        setResults(data);
      } catch (requestError) {
        if (requestError.name !== "AbortError") {
          setError(
            "We couldn't load the cluster results. Please try again.",
          );
        }
      } finally {
        if (!signal?.aborted) {
          setLoading(false);
        }
      }
    }, []);
  
    useEffect(() => {
      const controller = new AbortController();
  
      loadResults(controller.signal);
  
      return () => controller.abort();
    }, [loadResults]);
  
    const visibleRecords = (
      results?.records || []
    ).filter(
      (record) =>
        selectedGroup === "all" ||
        record.segment_id === selectedGroup,
    );
  
    return (
      <main className="page-container">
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
            PATIENT CARE NAVIGATION
          </span>
        </header>
  
        {/* WELCOME */}
  
        <section className="welcome-hero">
          <p className="eyebrow">
            WELCOME TO CARECOMPASS
          </p>
  
          <h1>
            Find the right kind of care for your
            health needs.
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
        </section>
  
        {/* HOW IT WORKS */}
  
        <CollapsibleSection
          id="how-it-works-panel"
          label="HOW IT WORKS"
          open={howItWorksOpen}
          onToggle={() =>
            setHowItWorksOpen((open) => !open)
          }
        >
          <h3 className="section-title">
            Your path to a care recommendation
          </h3>
  
          <div className="steps-grid">
            <article className="step-card">
              <h3>1. Tell us about yourself</h3>
  
              <p>
                Complete an intake form with your
                demographic, health, and location
                information.
              </p>
            </article>
  
            <article className="step-card">
              <h3>2. Complete a health survey</h3>
  
              <p>
                Answer questions about your health
                history, symptoms, and lifestyle.
              </p>
            </article>
  
            <article className="step-card">
              <h3>3. Review your recommendations</h3>
  
              <p>
                CareCompass compares your information
                with research to identify specialist
                types that may be relevant to you.
              </p>
            </article>
  
            <article className="step-card">
              <h3>4. Find nearby care</h3>
  
              <p>
                Review specialist information and find
                providers near your preferred search
                area.
              </p>
            </article>
          </div>
        </CollapsibleSection>
  
        {/* DISCLAIMER */}
  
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
  
        {/* DEVELOPMENT DEMO */}
  
        <CollapsibleSection
          id="development-demo-panel"
          label="DEVELOPMENT DEMO"
          open={demoOpen}
          onToggle={() =>
            setDemoOpen((open) => !open)
          }
        >
          <h3 className="section-title">
            CareCompass Model Demonstration
          </h3>
  
          <p>
            The section below demonstrates an early
            CareCompass clustering model using sample
            study records. It is included for
            development and testing and does not
            represent a patient diagnosis or final
            care recommendation.
          </p>
        </CollapsibleSection>
  
        {/* ORIGINAL CLUSTER DEMO */}
  
        <CollapsibleSection
          id="eye-health-panel"
          label="EYE HEALTH"
          open={eyeHealthOpen}
          onToggle={() =>
            setEyeHealthOpen((open) => !open)
          }
        >
        <section
          className="intro"
          aria-labelledby="page-title"
        >
          <h2 id="page-title" className="section-title">
            Explore the clusters
          </h2>
  
          <p className="intro-copy">
            See how 29 study records are grouped by
            age, recorded sex, diabetes duration,
            HbA1c, and systolic blood pressure.
          </p>
  
          <p className="method-note">
            The fitted model assigns each record to
            its nearest saved centroid.
          </p>
        </section>
  
        {loading && !results && (
          <p className="notice" role="status">
            Loading cluster results…
          </p>
        )}
  
        {error && (
          <div
            className="notice error"
            role="alert"
          >
            <p>{error}</p>
  
            <button
              type="button"
              onClick={() => loadResults()}
              disabled={loading}
            >
              Try again
            </button>
          </div>
        )}
  
        {results && (
          <>
            <section
              className="group-summary"
              aria-label="Cluster totals"
            >
              {results.groups.map((group) => (
                <article
                  className={
                    "summary-card " +
                    group.segment_id.toLowerCase()
                  }
                  key={group.segment_id}
                >
                  <div className="summary-top">
                    <span
                      className={
                        "cluster-badge " +
                        group.segment_id.toLowerCase()
                      }
                    >
                      {group.segment_id}
                    </span>
  
                    <span className="summary-label">
                      {group.relative_burden_tier}{" "}
                      relative burden
                    </span>
                  </div>
  
                  <p className="summary-count">
                    {group.count}
                    <span>records</span>
                  </p>
  
                  <p className="summary-decision">
                    {group.decision}
                  </p>
                </article>
              ))}
            </section>
  
            <section
              className="records-panel"
              aria-labelledby="records-title"
              aria-busy={loading}
            >
              <div className="records-toolbar">
                <div>
                  <h2 id="records-title">
                    Record assignments
                  </h2>
  
                  <p
                    className="record-count"
                    role="status"
                  >
                    Showing {visibleRecords.length} of{" "}
                    {results.total_records} records
                  </p>
                </div>
  
                <div className="table-controls">
                  <label htmlFor="cluster-filter">
                    Cluster
                  </label>
  
                  <select
                    id="cluster-filter"
                    value={selectedGroup}
                    onChange={(event) =>
                      setSelectedGroup(
                        event.target.value,
                      )
                    }
                  >
                    <option value="all">
                      All clusters
                    </option>
  
                    {results.groups.map(
                      (group) => (
                        <option
                          key={group.segment_id}
                          value={group.segment_id}
                        >
                          {group.segment_id} ·{" "}
                          {
                            group.relative_burden_tier
                          }{" "}
                          ({group.count})
                        </option>
                      ),
                    )}
                  </select>
  
                  <button
                    type="button"
                    onClick={() =>
                      loadResults()
                    }
                    disabled={loading}
                  >
                    {loading
                      ? "Refreshing…"
                      : "Refresh"}
                  </button>
                </div>
              </div>
  
              <div
                className="table-scroll"
                role="region"
                aria-label="Study records and their cluster assignments"
                tabIndex={0}
              >
                <table>
                  <caption className="sr-only">
                    Five model inputs and the
                    assigned cluster for each study
                    record.
                  </caption>
  
                  <thead>
                    <tr>
                      <th scope="col">
                        Study record
                      </th>
  
                      <th scope="col">
                        Age
                        <span>years</span>
                      </th>
  
                      <th scope="col">
                        Recorded
                        <span>sex</span>
                      </th>
  
                      <th scope="col">
                        Diabetes
                        <span>years</span>
                      </th>
  
                      <th scope="col">
                        HbA1c
                        <span>%</span>
                      </th>
  
                      <th scope="col">
                        Systolic BP
                        <span>mmHg</span>
                      </th>
  
                      <th scope="col">
                        Cluster
                      </th>
  
                      <th scope="col">
                        Eye-health
                        <span>information</span>
                      </th>
                    </tr>
                  </thead>
  
                  <tbody>
                    {visibleRecords.map(
                      (record) => (
                        <tr
                          key={
                            record.participant_id
                          }
                        >
                          <th
                            scope="row"
                            className="record-id"
                          >
                            {
                              record.participant_id
                            }
                          </th>
  
                          <td>
                            {formatNumber.format(
                              record.age_years,
                            )}
                          </td>
  
                          <td>
                            {
                              record.sex_recorded
                            }
                          </td>
  
                          <td>
                            {formatNumber.format(
                              record.diabetes_duration_years,
                            )}
                          </td>
  
                          <td>
                            {formatNumber.format(
                              record.hba1c_pct,
                            )}
                          </td>
  
                          <td>
                            {formatNumber.format(
                              record.systolic_bp_mmhg,
                            )}
                          </td>
  
                          <td>
                            <span
                              className={
                                "cluster-badge " +
                                record.segment_id.toLowerCase()
                              }
                              title={
                                record.profile_label
                              }
                            >
                              {
                                record.segment_id
                              }{" "}
                              ·{" "}
                              {
                                record.relative_burden_tier
                              }
                            </span>
                          </td>
  
                          <td>
                            {record.decision ===
                            "Enhanced eye-health information"
                              ? "Enhanced"
                              : "Standard"}
                          </td>
                        </tr>
                      ),
                    )}
                  </tbody>
                </table>
              </div>
            </section>
  
            <footer className="page-footer">
              <p>
                These exploratory groups describe
                relative risk-factor burden. They do
                not diagnose eye disease or predict
                its probability.
              </p>
  
              <p>
                Public-use NHANES 2007–2008 ·{" "}
                {results.total_records} sample
                records · {results.model.clusters}{" "}
                clusters
  
                <span className="footer-separator">
                  /
                </span>
  
                <a
                  href={
                    "https://github.com/" +
                    results.model.source
                      .repository +
                    "/blob/" +
                    results.model.source.commit +
                    "/" +
                    results.model.source
                      .artifact_path
                  }
                  target="_blank"
                  rel="noreferrer"
                >
                  Source model
                </a>
              </p>
            </footer>
          </>
        )}
        </CollapsibleSection>
      </main>
    );
  }