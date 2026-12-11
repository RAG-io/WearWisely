import React, { useState } from "react";
import ReactDOM from "react-dom";
import axios from "axios";
import BodyTypeCard from "./BodyTypeCard";
import OccasionPicker from "./OccasionPicker";
import { reasonLabels } from "../lib/reasons";
import { API_URL } from "../lib/api";

/* Confidence gauge */
function ConfidenceGauge({ value }) {
    const pct = value * 100;
    const color = pct < 85 ? "var(--accent)" : "var(--secondary-color)";
    const cls = pct < 60 ? "gauge-low" : pct < 85 ? "gauge-mid" : "gauge-high";

    // Half-circle geometry
    const r = 38, cx = 45, cy = 48;
    const circumference = Math.PI * r;           // half-circle
    const offset = circumference * (1 - value);  // remaining arc

    return (
        <div className="confidence-gauge-wrap">
            <div className="gauge-svg-wrap" style={{ width: 90, height: 58 }}>
                <svg width="90" height="58" viewBox="0 0 90 58">
                    {/* Track */}
                    <path
                        d={`M 7 ${cy} A ${r} ${r} 0 0 1 83 ${cy}`}
                        fill="none"
                        style={{ stroke: "var(--glass-border)" }}
                        strokeWidth="7"
                        strokeLinecap="round"
                    />
                    {/* Fill arc */}
                    <path
                        d={`M 7 ${cy} A ${r} ${r} 0 0 1 83 ${cy}`}
                        fill="none"
                        style={{ stroke: color, transition: "stroke-dashoffset 0.8s ease" }}
                        strokeWidth="7"
                        strokeLinecap="round"
                        strokeDasharray={`${circumference}`}
                        strokeDashoffset={`${offset}`}
                    />
                </svg>
                <div style={{ position: "absolute", bottom: 0, width: "100%", textAlign: "center" }}>
                    <span className={`gauge-value-text ${cls}`}>{pct.toFixed(0)}%</span>
                </div>
            </div>
            <span className="gauge-label">Confidence</span>
        </div>
    );
}

/* Product image with fallback */
function ProductImage({ src, alt }) {
    const [errored, setErrored] = useState(false);
    return (
        <div className="product-img-wrap">
            {errored ? (
                <div className="img-fallback">
                    <span>👔</span>
                    <span>{alt}</span>
                </div>
            ) : (
                <img
                    src={src}
                    alt={alt}
                    onError={() => setErrored(true)}
                    loading="lazy"
                    referrerPolicy="no-referrer"
                />
            )}
        </div>
    );
}

/* Low-confidence banner */
function LowConfidenceBanner() {
    return (
        <div className="low-confidence-banner">
            <span className="lc-icon" aria-hidden="true">!</span>
            <div>
                <strong>Low confidence result.</strong> For best accuracy, use a clear full-body photo with
                good lighting and a plain background — standing straight, facing the camera.
            </div>
        </div>
    );
}

/* Catalogue cards */
function CatalogGrid({ items, onTryOn, activeTryOn }) {
    return (
        <div className="product-grid" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(240px, 1fr))" }}>
            {items.map((item, index) => {
                const isLower = item.garment === "lower";
                const isProcessing = activeTryOn?.item?.asin === item.asin && activeTryOn.loading;
                const isOnStage = activeTryOn?.item?.asin === item.asin && !activeTryOn.loading && !!activeTryOn.image;
                const reason = reasonLabels(item, 1)[0];
                const tryOnDisabled = isLower || isProcessing || !item.image;

                return (
                    <article
                        key={item.asin || index}
                        className="product-card item-slide-in"
                        style={{ animationDelay: `${index * 0.05}s` }}
                    >
                        <span className="card-index" aria-hidden="true">{String(index + 1).padStart(2, "0")}</span>
                        <ProductImage src={item.image} alt={item.title} />
                        <div className="product-info">
                            {reason && <span className="occasion-tag">✓ {reason}</span>}
                            <h4>{item.title}</h4>
                            <div className="shop-btns" style={{ marginBottom: "8px" }}>
                                <button
                                    type="button"
                                    className="shop-btn"
                                    style={{
                                        background: isOnStage ? 'transparent' : (tryOnDisabled ? 'var(--glass-bg)' : 'var(--accent)'),
                                        color: isOnStage ? 'var(--primary-color)' : (tryOnDisabled ? 'var(--text-dim)' : '#fff'),
                                        border: isOnStage ? '1px solid var(--accent)' : (tryOnDisabled ? '1px solid var(--glass-border)' : '1px solid var(--accent)'),
                                        cursor: tryOnDisabled ? 'not-allowed' : 'pointer',
                                        width: '100%',
                                        opacity: tryOnDisabled ? 0.5 : 1,
                                        fontWeight: isOnStage ? 'bold' : 'normal'
                                    }}
                                    onClick={() => !tryOnDisabled && onTryOn(item)}
                                    disabled={tryOnDisabled}
                                    title={isLower ? "Try-on only available for tops (upper body)" : ""}
                                >
                                    {isProcessing ? "Preparing fitting room…" : isOnStage ? "In Fitting Room" : (isLower ? "Try On — Tops Only" : "Try It On")}
                                </button>
                            </div>
                            <div className="shop-btns">
                                <a href={item.amazon} target="_blank" rel="noopener noreferrer" className="shop-btn amazon">Amazon</a>
                                <a href={item.flipkart} target="_blank" rel="noopener noreferrer" className="shop-btn flipkart">Flipkart</a>
                            </div>
                        </div>
                    </article>
                );
            })}
        </div>
    );
}

/* Main result card */
const DOS_DONTS = {
    ectomorph: { dos: ["Layering to add bulk", "Horizontal stripes", "Structured jackets", "Thick fabrics"], donts: ["Oversized, baggy clothes", "Vertical stripes", "Skinny fits", "Monochromatic dark outfits"] },
    endomorph: { dos: ["Vertical stripes", "Darker colors", "V-neck shirts", "Well-tailored straight fits"], donts: ["Horizontal stripes", "Heavy, bulky fabrics", "Tight clothing", "Loud patterns"] },
    mesomorph: { dos: ["Fitted shirts", "Athletic cuts", "V-necks and crew necks", "Straight leg trousers"], donts: ["Excessively baggy clothes", "Super skinny fits", "Ill-fitting shoulders", "Overly tight shirts"] }
};

function ResultCard({ result, userPhotoFile, previewUrl }) {
    const [activeTryOn, setActiveTryOn] = useState(null);
    const [lightboxOpen, setLightboxOpen] = useState(false);
    const [popular, setPopular] = useState({ upper: [], lower: [] });
    const [popularStatus, setPopularStatus] = useState("loading"); // loading | ready | error

    // Close lightbox on Escape key
    React.useEffect(() => {
        const onKey = (e) => { if (e.key === "Escape") setLightboxOpen(false); };
        if (lightboxOpen) window.addEventListener("keydown", onKey);
        return () => window.removeEventListener("keydown", onKey);
    }, [lightboxOpen]);

    // App.jsx renders these slot elements below the results; fill them on mount.
    const [stageSlot, setStageSlot] = useState(null);
    const [occasionSlot, setOccasionSlot] = useState(null);
    React.useEffect(() => {
        setStageSlot(document.getElementById("vfr-stage-slot"));
        setOccasionSlot(document.getElementById("occasion-slot"));
    }, []);

    // Step 1: load body-aware popular items for the first screen
    React.useEffect(() => {
        if (!result) return;
        let cancelled = false;
        const probs = result.all_probabilities || {};
        setPopularStatus("loading");
        Promise.all([
            axios.get(`${API_URL}/recommend/popular`, { params: { garment: "upper", n: 6, ...probs } }),
            axios.get(`${API_URL}/recommend/popular`, { params: { garment: "lower", n: 4, ...probs } }),
        ])
            .then(([up, low]) => {
                if (cancelled) return;
                setPopular({ upper: up.data.items, lower: low.data.items });
                setPopularStatus("ready");
            })
            .catch(() => {
                if (cancelled) return;
                setPopularStatus("error");
            });
        return () => { cancelled = true; };
    }, [result]);

    if (!result) return null;

    const handleTryOn = async (item) => {
        if (!userPhotoFile || !item.image) return;

        // Normalise the item for the fitting room
        const category = item.category || (item.garment === "lower" ? "lower_body" : "upper_body");
        const tryOnItem = {
            item: item.item || item.title || "this garment",
            image: item.image,
            category,
            asin: item.asin,
        };

        // Bring the fitting room below the catalogue into view
        setTimeout(() => {
            document.getElementById("vfr-stage-slot")?.scrollIntoView({ behavior: "smooth", block: "start" });
        }, 100);

        setActiveTryOn({ item: tryOnItem, loading: true, image: null });

        try {
            const formData = new FormData();
            formData.append("user_image", userPhotoFile);
            formData.append("garm_url", tryOnItem.image);
            formData.append("category", category);

            const res = await axios.post(`${API_URL}/try-on`, formData);
            setActiveTryOn({ item: tryOnItem, loading: false, image: res.data.image_base64 });
        } catch (e) {
            console.error(e);
            alert("Try-On failed: " + (e.response?.data?.detail || e.message));
            setActiveTryOn({ item: tryOnItem, loading: false, image: null });
        }
    };

    const lowConf = result.confidence < 0.60;

    const stageCard = (
        <div className="stage-card fade-in" style={{ animationDelay: "0.2s" }}>
            <div className="stage-aside">
                <div className="stage-header">
                    <span>Virtual Fitting Room</span>
                </div>
                {previewUrl && (
                    <>
                        <div
                            className="original-thumbnail stage-thumb"
                            title="Click to view your original photo"
                            onClick={() => setLightboxOpen(true)}
                        >
                            <img src={previewUrl} alt="Original" />
                        </div>
                        <p className="stage-thumb-label">Your photo · click to enlarge</p>
                    </>
                )}
            </div>

            <div className="stage-body">
                {!activeTryOn ? (
                    <div className="tryon-placeholder">
                        <span className="icon" aria-hidden="true">—</span>
                        <p><strong>Select a garment.</strong><br />Click "Try It On" on any top to see how it looks on you.</p>
                    </div>
                ) : activeTryOn.loading ? (
                    <div className="tryon-placeholder fitting-loading">
                        <p className="fitting-title">Fitting the <em>garment</em></p>
                        <div className="fit-bar" role="status" aria-label="Virtual try-on in progress"><span /></div>
                        <p className="fitting-note">IDM-VTON · usually 15–30 seconds</p>
                    </div>
                ) : activeTryOn.image ? (
                    <div className="fade-in">
                        <img src={activeTryOn.image} alt="Try On Result" style={{ width: "100%", maxWidth: "520px", margin: "0 auto", borderRadius: "4px", display: "block", border: "1px solid var(--glass-border)" }} />
                        <div style={{ marginTop: "1rem", textAlign: "center" }}>
                            <p style={{ margin: "0 0 0.5rem 0", fontWeight: "bold", color: "var(--text-light)" }}>Now wearing: {activeTryOn.item.item}</p>
                            <p style={{ margin: 0, fontSize: "0.85rem", color: "var(--text-dim)" }}>This is an AI-generated preview.</p>
                        </div>
                    </div>
                ) : (
                    <div className="tryon-placeholder">
                        <span className="icon" aria-hidden="true">!</span>
                        <p>Failed to load image. Please try another garment.</p>
                    </div>
                )}
            </div>
        </div>
    );

    const readingCard = (
        <div className="reading-block fade-in">
            {/* Header */}
            <div className="result-header">
                <h2 style={{ margin: 0, fontSize: "clamp(1.5rem, 2.4vw, 2.2rem)", letterSpacing: "-0.4px" }}>
                    Body Type:{" "}
                    <span className="text-gradient" style={{ textTransform: "capitalize" }}>
                        {result.body_type}
                    </span>
                </h2>
                <ConfidenceGauge value={result.confidence} />
            </div>

            {/* Low-confidence warning */}
            {lowConf && <LowConfidenceBanner />}

            {/* Body-type analysis */}
            <div style={{ marginBottom: "2rem" }}>
                <h3 style={{ color: "var(--text-light)", marginBottom: "1rem", display: "flex", alignItems: "center", gap: "10px" }}>
                    <span className="section-index">01</span> Body Type Analysis
                </h3>
                <BodyTypeCard activeType={result.body_type} />

                {/* Do's and don'ts */}
                {DOS_DONTS[result.body_type?.toLowerCase()] && (
                    <div className="dos-donts-grid fade-in">
                        <div className="list-box dos">
                            <h4>✓ What to Wear (Do's)</h4>
                            <ul>
                                {DOS_DONTS[result.body_type.toLowerCase()].dos.map((rule, i) => <li key={i}>{rule}</li>)}
                            </ul>
                        </div>
                        <div className="list-box donts">
                            <h4>✕ What to Avoid (Don'ts)</h4>
                            <ul>
                                {DOS_DONTS[result.body_type.toLowerCase()].donts.map((rule, i) => <li key={i}>{rule}</li>)}
                            </ul>
                        </div>
                    </div>
                )}
            </div>
        </div>
    );

    return (
        <>
            {/* Reading plus recommendations */}
            <div className="glass-card fade-in advanced-dashboard" style={{ width: "100%", margin: 0, textAlign: "left" }}>
                {readingCard}
                <div className="vfr-container">
                    <div className="vfr-right">
                        <div>
                            <h3 style={{ color: "var(--text-light)", margin: 0, display: "flex", alignItems: "center", gap: "10px" }}>
                                <span className="section-index">02</span> Recommended for You
                            </h3>
                            <p style={{ color: "var(--text-dim)", margin: "0.35rem 0 0", fontSize: "0.92rem" }}>
                                Real catalog items, tuned to your body type. Try any top on in the fitting room.
                            </p>
                        </div>

                        {popularStatus === "loading" ? (
                            <p style={{ color: "var(--text-dim)" }}>Loading styles…</p>
                        ) : popularStatus === "error" ? (
                            <p style={{ color: "var(--text-dim)" }}>Recommendations are not available right now.</p>
                        ) : (
                            <>
                                {popular.upper.length > 0 && (
                                    <div>
                                        <h4 style={{ color: "var(--text-light)", margin: "0 0 0.75rem" }}>Tops for you</h4>
                                        <CatalogGrid items={popular.upper} onTryOn={handleTryOn} activeTryOn={activeTryOn} />
                                    </div>
                                )}
                                {popular.lower.length > 0 && (
                                    <div>
                                        <h4 style={{ color: "var(--text-light)", margin: "0 0 0.75rem" }}>Bottoms for you</h4>
                                        <CatalogGrid items={popular.lower} onTryOn={handleTryOn} activeTryOn={activeTryOn} />
                                    </div>
                                )}
                            </>
                        )}
                    </div>
                </div>
                {!stageSlot && <div id="vfr-stage">{stageCard}</div>}
            </div>

            {stageSlot && ReactDOM.createPortal(stageCard, stageSlot)}

            {occasionSlot && ReactDOM.createPortal(<OccasionPicker />, occasionSlot)}

            {/* Lightbox */}
            {lightboxOpen && previewUrl && ReactDOM.createPortal(
                <div
                    onClick={() => setLightboxOpen(false)}
                    style={{
                        position: "fixed", inset: 0, zIndex: 99999,
                        display: "flex", alignItems: "center", justifyContent: "center",
                        background: "rgba(0, 0, 0, 0.75)",
                        backdropFilter: "blur(12px)",
                        WebkitBackdropFilter: "blur(12px)",
                    }}
                >
                    {/* Close button */}
                    <button
                        onClick={() => setLightboxOpen(false)}
                        style={{
                            position: "fixed", top: "20px", right: "24px",
                            width: "44px", height: "44px", borderRadius: "50%",
                            background: "var(--accent-gradient)",
                            border: "none", color: "#fff", fontSize: "1.5rem",
                            cursor: "pointer", display: "flex", alignItems: "center",
                            justifyContent: "center", boxShadow: "0 4px 24px rgba(0,0,0,0.7)",
                            zIndex: 100000,
                        }}
                        title="Close (Esc)"
                    >&times;</button>

                    {/* Photo */}
                    <img
                        src={previewUrl}
                        alt="Your uploaded photo"
                        onClick={(e) => e.stopPropagation()}
                        style={{
                            maxWidth: "75vw", maxHeight: "80vh",
                            borderRadius: "16px",
                            boxShadow: "0 16px 60px rgba(0,0,0,0.8)",
                            objectFit: "contain",
                            display: "block",
                        }}
                    />
                </div>,
                document.body
            )}
        </>
    );
}

export default ResultCard;
