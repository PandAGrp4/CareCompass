import "./ManhattanProviders.css";

/** One list of up to five directory entries, sorted by straight-line distance. */
export default function NearbyDoctors({ specialist, doctors, status, source }) {
  if (status === "loading") {
    return <p className="report-note">Finding nearby {specialist.toLowerCase()} providers…</p>;
  }
  if (status === "consent_required") {
    return <p className="report-note">
      Location matching is optional. To see nearby providers, opt in to address lookup
      when reviewing your intake.
    </p>;
  }
  if (status === "location_unavailable") {
    return <p className="report-note">
      We could not resolve your {source === "preferred" ? "preferred search location" : "home address"}.
      Update your search location in intake to see nearby offices.
    </p>;
  }
  if (status === "error") {
    return <p className="report-note">Nearby provider lookup is temporarily unavailable.</p>;
  }
  if (status !== "ok") return null;
  if (!doctors?.length) {
    return <p className="report-note">No matching providers are currently listed in our Manhattan directory
      for this specialty. This does not mean no providers exist nearby.</p>;
  }
  return (
    <section className="manhattan-providers">
      <h4>Up to five closest listed providers <span>(pilot directory)</span></h4>
      <p className="report-note">
        Approximate straight-line miles from {source === "temporary_zip"
          ? "the ZIP code entered for this search"
          : source === "preferred" ? "your preferred search area"
          : source === "home_zip_approximate" ? "your approximate home ZIP area"
          : "your home address"};
        not driving or transit distance. Directory coverage is limited to Manhattan.
        Verify credentials, insurance, and appointment availability directly.
      </p>
      <div className="provider-grid">
        {doctors.map((doctor) => (
          <article className="provider-card" key={doctor.doctor_id}>
            <h5>{doctor.name}{doctor.title ? `, ${doctor.title}` : ""}</h5>
            <p><strong>{doctor.distance_miles.toFixed(2)} miles away</strong></p>
            {doctor.office && <p>{doctor.office}</p>}
            <p>{doctor.address}</p>
            {doctor.website && /^https:\/\//i.test(doctor.website) && (
              <a className="provider-link" href={doctor.website} target="_blank" rel="noopener noreferrer">
                Provider website
              </a>
            )}
          </article>
        ))}
      </div>
    </section>
  );
}
