import { useState, useMemo } from "react";
import { OCCASIONS, RETAILER_INFO, getOccasionUrls } from "../lib/occasions";
import "../styles/OccasionPicker.css";

// Retailer link
function RetailerLink({ retailer, url }) {
  const info = RETAILER_INFO[retailer];
  if (!info || !url) return null;
  return (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      className="op-retailer-btn"
      title={`Shop ${info.label}`}
    >
      <span className="op-retailer-dot" style={{ background: info.color }} aria-hidden="true" />
      <span className="op-retailer-label">{info.label}</span>
      <span className="op-retailer-arrow" aria-hidden="true">→</span>
    </a>
  );
}

// Occasion row
function OccasionCard({ occasion, index, isSelected, onSelect, onClose }) {
  const urls = useMemo(() => getOccasionUrls(occasion.id), [occasion.id]);
  const retailers = Object.keys(urls);

  return (
    <article className={`op-card ${isSelected ? 'op-card--open' : ''}`}>
      <button
        type="button"
        className="op-card-header"
        onClick={() => isSelected ? onClose() : onSelect(occasion.id)}
        aria-expanded={isSelected}
      >
        <span className="op-card-index" aria-hidden="true">{String(index + 1).padStart(2, "0")}</span>
        <span className="op-card-label">{occasion.label}</span>
        <span className="op-card-chevron" aria-hidden="true">
          {isSelected ? '−' : '+'}
        </span>
      </button>

      {isSelected && (
        <div className="op-card-content" role="region" aria-label={`${occasion.label} shopping links`}>
          <p className="op-card-hint">Shop {occasion.label.toLowerCase()} looks at</p>
          <div className="op-retailer-grid">
            {retailers.map(retailer => (
              <RetailerLink key={retailer} retailer={retailer} url={urls[retailer]} />
            ))}
          </div>
          <button type="button" className="op-close-btn" onClick={onClose}>
            Done
          </button>
        </div>
      )}
    </article>
  );
}

// Occasion picker
export default function OccasionPicker() {
  const [selectedId, setSelectedId] = useState(null);

  const handleSelect = (id) => setSelectedId(id);
  const handleClose = () => setSelectedId(null);

  return (
    <section className="op-root" aria-label="Shop by occasion">
      <p className="op-eyebrow">Shop by occasion</p>
      <h3 className="op-title">Choose the <em>occasion</em></h3>
      <p className="op-subtitle">Eight ways to dress, five stores each — direct links, pre-filled with the right search.</p>

      <div className="op-grid" role="list">
        {OCCASIONS.map((occasion, i) => (
          <OccasionCard
            key={occasion.id}
            occasion={occasion}
            index={i}
            isSelected={selectedId === occasion.id}
            onSelect={handleSelect}
            onClose={handleClose}
          />
        ))}
      </div>

      {selectedId && (
        <p className="op-note">
          Links open in a new tab. Prices and availability are live on each store.
        </p>
      )}
    </section>
  );
}
