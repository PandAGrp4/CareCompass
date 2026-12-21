import directory from "../data/manhattanProviders.json";
import "./ManhattanProviders.css";

export default function ManhattanProviders({ specialist }) {
  const group = directory.specialties[specialist];
  if (!group?.providers) return null;

  return (
    <section className="manhattan-providers">
      <h4>Two {group.plural} in Manhattan <span>(beta)</span></h4>
      <div className="provider-grid">
        {group.providers.map(({ name, address, rating, reviewCount, url }) => (
          <article className="provider-card" key={url}>
            <h5>{name}</h5>
            <div className="provider-detail" title={`Zocdoc rating checked on ${directory.checkedOn}`}>
              <svg viewBox="0 0 24 24" fill="#f7b719" aria-hidden="true">
                <path d="m12 1 3.4 7 7.6 1.1-5.5 5.4 1.3 7.6-6.8-3.6-6.8 3.6 1.3-7.6L1 9.1 8.6 8z" />
              </svg>
              {rating.toFixed(2)} ({reviewCount} reviews)
            </div>
            <div className="provider-detail">
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
                <path d="M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 1 1 16 0Z" />
                <circle cx="12" cy="10" r="3" />
              </svg>
              {address}
            </div>
            <a className="provider-link" href={url} target="_blank" rel="noopener noreferrer"
              aria-label={`View on Zocdoc — ${name} (opens in a new tab)`}>
              View on Zocdoc
              <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
                <path d="M4 16 16 4M5 4h11v11" />
              </svg>
            </a>
          </article>
        ))}
      </div>
    </section>
  );
}
