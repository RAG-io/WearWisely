"""Rule-based body-type fit for clothing items (pure Python + numpy).

Not learned: keyword rules map the styling advice to a score in [-1, 1] per body type.
Edit RULES below to change it; run python3 recommender/body_fit.py to see examples.
"""
import re

import numpy as np

CLASSES = ["ectomorph", "endomorph", "mesomorph"]          # same order as the classifier's outputs


def R(label, pattern, weight, scope="any", unless=None):
    return (label, re.compile(pattern, re.I), weight, scope, re.compile(unless, re.I) if unless else None)


DARK = r"\b(?:black|charcoal|dark|midnight|espresso|onyx|graphite)\b|(?<!old )\bnavy\b"       # "Old Navy" is a brand
VERT = r"vertical[- ]?stripe|pin[- ]?stripe|chalk[- ]?stripe"
TIGHT = r"\b(skinny|super[- ]?slim|extra[- ]?slim|muscle|compression|tight)\b"

RULES = {
    "ectomorph": [
        R("horizontal stripes", r"horizontal[- ]?stripe|\bbreton\b", +0.8, "upper"),
        R("stripes", r"\bstripe[sd]?\b", +0.4, "upper", unless=VERT + r"|horizontal"),
        R("bomber jacket", r"\bbomber\b", +0.8, "upper"),
        R("padded / quilted / puffer", r"\b(padded|quilted|puffer|down (jacket|coat|vest|parka))\b", +0.6, "upper"),      # not "button-down"
        R("denim or varsity jacket", r"\b(denim jacket|jean jacket|varsity|trucker)\b", +0.5, "upper"),
        R("layering piece", r"\b(overshirt|shacket|cardigan|vest|hoodie|hooded)\b", +0.4, "upper"),
        R("textured fabric", r"\b(textured|knit|cable|corduroy|cord|tweed|flannel|waffle|herringbone|fleece|thermal)\b", +0.5),
        R("structured blazer / sport coat", r"\b(blazer|sport coat|structured)\b", +0.5, "upper"),
        R("regular / classic / relaxed fit", r"\b(regular|classic|relaxed|boxy|comfort)[- ]?fit\b", +0.5),
        R("flat front", r"\bflat[- ]?front\b", +0.4, "lower"),
        R("cargo (adds volume)", r"\bcargo\b", +0.4, "lower"),
        R("slim fit (too slim)", r"\b(slim[- ]?fit|fitted)\b", -0.3, "upper"),
        R("skinny / extra slim", TIGHT, -0.5),
    ],
    "mesomorph": [
        R("slim / tailored / athletic fit", r"\b(slim|tailored|athletic|tapered)[- ]?fit\b|\b(tailored|tapered|fitted)\b", +0.6),
        R("polo shirt", r"\bpolos?\b(?! ralph| assn| sport| club| by ralph)", +0.7, "upper"),      # not the brands "Polo Ralph Lauren" / "U.S. Polo Assn."
        R("henley", r"\bhenleys?\b", +0.6, "upper"),
        R("leather / biker jacket", r"\b(leather|biker|moto|motorcycle)\b.*\bjacket\b|\bjacket\b.*\b(leather|biker|moto)\b", +0.5, "upper"),
        R("tailored blazer", r"\b(blazer|sport coat)\b", +0.5, "upper"),
        R("fitted tee", r"\b(fitted|slim)\b.*\b(tee|t-shirt|tshirt)\b", +0.3, "upper"),
        R("skinny / compression (over-tight)", TIGHT, -0.5),
    ],
    "endomorph": [
        R("vertical stripes", VERT, +0.7, "upper"),
        R("dark color", DARK, +0.5),
        R("solid color", r"\bsolid\b", +0.3),
        R("straight / classic / regular fit", r"\b(straight|classic|regular|comfort)[- ]?(fit|leg)\b", +0.6),
        R("single-breasted / structured", r"\b(single[- ]?breasted|structured)\b", +0.5, "upper"),
        R("blazer", r"\b(blazer|sport coat)\b", +0.3, "upper"),
        R("horizontal stripes (adds width)", r"horizontal[- ]?stripe", -0.7, "upper"),
        R("baggy / oversized", r"\b(baggy|oversized|extra loose|wide[- ]?leg)\b", -0.6),
        R("skin-tight", TIGHT, -0.6),
        # "Slim Dress Shirts", "Slim Fit", "Fitted" — catch the cut even when "fit" is not in the title.
        R("slim / fitted cut", r"\bslim\b|\bfitted\b", -0.6),
    ],
}


def fit_item(title, subcat="", garment=""):
    """{body type: (score in [-1, 1], [(rule label, weight), ...])} for one item."""
    text = f"{title or ''} {subcat or ''}".lower()
    out = {}
    for body, rules in RULES.items():
        score, why = 0.0, []
        for label, pat, w, scope, unless in rules:
            if scope != "any" and garment and scope != garment:
                continue
            if pat.search(text) and not (unless and unless.search(text)):
                score += w
                why.append((label, w))
        out[body] = (max(-1.0, min(1.0, score)), why)
    return out


def fit_matrix(records, garments=None):
    """(n_items, 3) array of fit scores, columns in CLASSES order. records: dicts with title/subcat."""
    M = np.zeros((len(records), len(CLASSES)))
    for i, rec in enumerate(records):
        g = str(garments[i]) if garments is not None else rec.get("garment", "")
        scores = fit_item(rec.get("title", ""), rec.get("subcat", ""), g)
        M[i] = [scores[c][0] for c in CLASSES]
    return M


def probs_to_vector(body_probs):
    """Accept the classifier's dict ({'ectomorph': .., ...}) or a sequence in CLASSES order."""
    if isinstance(body_probs, dict):
        p = np.array([float(body_probs[c]) for c in CLASSES])
    else:
        p = np.asarray(body_probs, dtype=float)
    return p / p.sum()


if __name__ == "__main__":
    examples = [("Men's Horizontal Stripe Crew Neck Tee", "upper"), ("Men's Vertical Stripe Dress Shirt, Navy", "upper"),
                ("Alpha Industries MA-1 Bomber Jacket", "upper"), ("Calvin Klein Men's Slim Fit Dress Shirt", "upper"),
                ("Dockers Men's Straight Fit Flat Front Khaki Pant", "lower"), ("Levi's Men's 510 Skinny Fit Jean", "lower"),
                ("Men's Black Solid Cotton T-Shirt", "upper"), ("Baggy Cargo Shorts", "lower")]
    print(f"{'title':<52}" + "".join(f"{c[:5]:>8}" for c in CLASSES))
    for t, g in examples:
        s = fit_item(t, "", g)
        print(f"{t:<52}" + "".join(f"{s[c][0]:>+8.2f}" for c in CLASSES))
