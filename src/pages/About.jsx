export default function About() {
    const points = [
        { num: "01", title: "Body-type aware", text: "A frozen MobileNetV2 backbone with a trained classification head reads your build from a single photo — ectomorph, mesomorph, or endomorph." },
        { num: "02", title: "Catalogue-based", text: "Recommendations come from a real catalogue of 5,534 garments, ranked by popularity and adjusted with transparent body-fit rules." },
        { num: "03", title: "Shop ready", text: "Every suggestion links directly to Amazon or Flipkart, and the occasion picker sends you to five stores with the search already filled in." },
        { num: "04", title: "Nothing kept", text: "Your uploaded photo is processed in real time and deleted immediately afterwards. Nothing is stored." },
    ];

    return (
        <main className="container fade-in" style={{ marginTop: "90px", paddingBottom: "4rem" }}>
            <div className="page-section">
                <p className="hero-eyebrow">About</p>
                <h1>About <span className="text-gradient">WearWisely</span></h1>
                <p className="lead">
                    A body-type-aware recommendation engine for men. Upload a photo — we identify
                    the build, then point you to garments that suit it and straight to the shop.
                </p>

                <div className="info-grid">
                    {points.map((item, i) => (
                        <div className="info-card" key={i} style={{ animationDelay: `${i * 0.08}s` }}>
                            <div className="info-icon">{item.num}</div>
                            <h3>{item.title}</h3>
                            <p>{item.text}</p>
                        </div>
                    ))}
                </div>

                <div className="glass-card" style={{ marginTop: "2.5rem" }}>
                    <h2 style={{ margin: "0 0 1rem" }}>The technology</h2>
                    <p style={{ color: "var(--text-dim)", lineHeight: "1.8", margin: 0 }}>
                        The classifier is a frozen <strong style={{ color: "var(--text-light)" }}>MobileNetV2</strong> backbone
                        with a logistic-regression head, validated with 5-fold cross-validation on 126 photos.
                        Recommendations blend item-kNN with a visual model trained on catalogue interactions;
                        the body-fit layer is a set of explicit styling rules, not learned behaviour.
                        Backend: <strong style={{ color: "var(--text-light)" }}>FastAPI + TensorFlow</strong>.
                        Frontend: <strong style={{ color: "var(--text-light)" }}>React + Vite</strong>.
                    </p>
                </div>
            </div>
        </main>
    );
}
