import Upload from "../components/Upload";

const BUILDS = [
  { num: "01", name: "Ectomorph", tag: "Lean & slender", line: "Add volume and structure — layers, horizontal stripes, textured fabrics.", avoid: "Avoid slimmer-than-slim cuts." },
  { num: "02", name: "Mesomorph", tag: "Athletic & muscular", line: "Follow the natural line — tailored cuts, polos, henleys, leather jackets.", avoid: "Avoid overly tight and overly baggy." },
  { num: "03", name: "Endomorph", tag: "Soft & full", line: "Create a lean, long line — dark solids, vertical stripes, straight fits.", avoid: "Avoid slim-fit cuts and horizontal stripes." },
];

export default function Home() {
  return (
    <main className="container fade-in" style={{ marginTop: "90px", textAlign: "left", paddingBottom: "4rem" }}>
      <div className="hero-grid">
        <div>
          <p className="hero-eyebrow">N°01 — Photo to fit</p>
          <h1 style={{ fontSize: "clamp(2.4rem, 5.5vw, 4rem)", lineHeight: 1.05, margin: "0 0 14px" }}>
            Find your perfect <span className="text-gradient">style</span>
          </h1>
          <div className="hero-rule" aria-hidden="true" />
          <p style={{ color: "var(--text-dim)", fontSize: "1.08rem", lineHeight: 1.7, maxWidth: "480px", margin: "22px 0 0" }}>
            Upload a full-body photo. We read your build — ectomorph, mesomorph or endomorph —
            and pull looks from a real catalogue that suit it.
          </p>
          <p className="hero-meta">
            <span>5,534 catalogue items</span>
            <span>3 body types</span>
            <span>Virtual fitting room</span>
          </p>
        </div>
        <Upload />
      </div>

      {/* Fitting room slot */}
      <div id="vfr-stage-slot" className="vfr-stage-anchor" />

      {/* Occasion picker slot */}
      <div id="occasion-slot" />

      <section className="home-builds" aria-label="The three body types">
        <p className="hero-eyebrow">N°02 — The three builds</p>
        <h2 className="home-section-title">One photo, <em>three readings</em></h2>
        <div className="builds-grid">
          {BUILDS.map((b) => (
            <article className="build-card" key={b.num}>
              <p className="build-num">{b.num}</p>
              <h3>{b.name}</h3>
              <p className="build-tag">{b.tag}</p>
              <p className="build-line">{b.line}</p>
              <p className="build-avoid">{b.avoid}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="home-stats" aria-label="Measured results">
        <p className="hero-eyebrow">N°03 — By the numbers</p>
        <div className="stats-row">
          <div className="stat"><span className="stat-value">5,534</span><span className="stat-label">Catalogue garments</span></div>
          <div className="stat"><span className="stat-value">32,753</span><span className="stat-label">Real interactions</span></div>
          <div className="stat"><span className="stat-value">78%</span><span className="stat-label">Classifier accuracy, 5-fold CV</span></div>
          <div className="stat"><span className="stat-value">19/23</span><span className="stat-label">Correct on held-out test photos</span></div>
        </div>
      </section>
    </main>
  );
}
