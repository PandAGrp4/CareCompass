const skipReasons = {
  pregnancy_bmi_excluded: "BMI is excluded during pregnancy. Only the Neurologist model can assign a group without BMI.",
  missing_bmi: "BMI is unavailable. Models that require it cannot assign a group.",
  incomplete_intake: "This intake is missing information needed for a cluster report.",
  unsupported_condition: "These models cover diabetes only. Your selected condition is outside that group.",
};

export default function ClusterReport({ rows }) {
  const reasons = [...new Set(rows.map(row => row.reason).filter(Boolean))];

  return (
    <section id="cluster-report" className="results-panel cluster-report"
      aria-labelledby="cluster-title" tabIndex={-1}>
      <div className="report-heading">
        <h2 id="cluster-title">Your cluster report</h2>
        <button type="button" onClick={() => window.print()}>Print report</button>
      </div>
      <p>
        Each specialist has its own groups. Cluster numbers don’t indicate risk
        or determine whom to see first.
      </p>
      {reasons.map(reason => (
        <p className="report-note" key={reason}>{skipReasons[reason] ?? "Some results are unavailable."}</p>
      ))}
      <dl className="report-list">
        {rows.map(row => (
          <div key={row.code}>
            <dt>{row.specialist}</dt>
            {row.cluster_id == null
              ? <dd className="report-skip">Unavailable</dd>
              : <dd className="report-match">Cluster {row.cluster_id}</dd>}
          </div>
        ))}
      </dl>
    </section>
  );
}
