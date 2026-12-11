export default function HowItWorks() {
    const steps = [
        { num: "1", title: "Upload a photo", text: "Take or choose a clear, full-body photo of yourself in good lighting. Stand straight against a plain wall for best results." },
        { num: "2", title: "We read your build", text: "The MobileNetV2 classifier returns your body type — ectomorph, mesomorph, or endomorph — with a confidence score." },
        { num: "3", title: "Get recommendations", text: "Catalogue items suited to your build, with the reason each one works shown on the card. Tops can be tried on virtually." },
        { num: "4", title: "Shop the occasion", text: "Pick an occasion — casual, formal, wedding — and go straight to Amazon, Flipkart, H&M, Myntra, or AJIO with the search filled in." },
    ];

    const tips = [
        "Use a plain, light background",
        "Stand straight, face the camera",
        "Good natural or indoor lighting",
        "Wear fitted clothing for accuracy",
    ];

    return (
        <main className="container fade-in" style={{ marginTop: "90px", paddingBottom: "4rem" }}>
            <div className="page-section">
                <p className="hero-eyebrow">How it works</p>
                <h1>How <span className="text-gradient">it works</span></h1>
                <p className="lead">
                    Four steps from photo to wardrobe.
                </p>

                <div className="steps-grid">
                    {steps.map((s, i) => (
                        <div className="step-card" key={i} style={{ animationDelay: `${i * 0.1}s` }}>
                            <div className="step-num">{s.num}</div>
                            <h3>{s.title}</h3>
                            <p>{s.text}</p>
                        </div>
                    ))}
                </div>

                <div className="glass-card">
                    <h3 style={{ margin: "0 0 1.2rem" }}>Photo tips</h3>
                    <div className="tips-grid">
                        {tips.map((t, i) => (
                            <div key={i} style={{ display: "flex", alignItems: "baseline", gap: "10px", color: "var(--text-dim)", fontSize: "0.9rem" }}>
                                <span style={{ fontFamily: "var(--font-mono)", color: "var(--accent)", fontSize: "0.8rem" }}>—</span>
                                {t}
                            </div>
                        ))}
                    </div>
                </div>
            </div>
        </main>
    );
}
