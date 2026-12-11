"""Request validation and response shaping for the recommendation endpoints.

Kept free of FastAPI so the helpers are easy to test.
"""
import re
import urllib.parse

CLASSES = ["ectomorph", "endomorph", "mesomorph"]            # same order as the classifier
ASIN_RE = re.compile(r"^[A-Za-z0-9]{4,20}$")
AMAZON_IMAGE_RE = re.compile(r"/images/I/([^/.]+)", re.I)
MAX_LIKED = 12
MAX_K = 12


class BadRequest(ValueError):
    """A request the browser can fix (answered with HTTP 400)."""


def clean_probs(probs):
    """Validate the body-type probabilities and scale them to sum to 1."""
    if probs is None:
        return None
    if not isinstance(probs, dict) or set(probs) != set(CLASSES):
        raise BadRequest(f"'body_probs' must have exactly the keys {CLASSES}")
    try:
        values = [float(probs[c]) for c in CLASSES]
    except (TypeError, ValueError):
        raise BadRequest("'body_probs' values must be numbers")
    if any(v < 0 or v != v for v in values) or sum(values) <= 0:           # v != v catches NaN
        raise BadRequest("'body_probs' values must be non-negative and not all zero")
    total = sum(values)
    return {c: v / total for c, v in zip(CLASSES, values)}


def probs_from_query(ectomorph, endomorph, mesomorph):
    """Read the three probabilities from the query string (all three or none)."""
    values = [ectomorph, endomorph, mesomorph]
    if all(v is None for v in values):
        return None
    if any(v is None for v in values):
        raise BadRequest("give all three of ectomorph, endomorph and mesomorph, or none of them")
    return clean_probs(dict(zip(CLASSES, values)))


def parse_request(payload):
    """Validate the POST /recommend body."""
    if not isinstance(payload, dict):
        raise BadRequest("the request body must be a JSON object")
    liked = payload.get("liked")
    if not isinstance(liked, list) or not 1 <= len(liked) <= MAX_LIKED:
        raise BadRequest(f"'liked' must be a list of 1 to {MAX_LIKED} item ids")
    clean = []
    for a in liked:
        if not isinstance(a, str) or not ASIN_RE.match(a):
            raise BadRequest("every liked item id must be a short alphanumeric string")
        if a not in clean:
            clean.append(a)
    k = payload.get("k", 6)
    if isinstance(k, bool) or not isinstance(k, int) or not 1 <= k <= MAX_K:
        raise BadRequest(f"'k' must be a whole number from 1 to {MAX_K}")
    garment = payload.get("garment")
    if garment not in (None, "upper", "lower"):
        raise BadRequest("'garment' must be 'upper', 'lower' or left out")
    probs = clean_probs(payload.get("body_probs"))
    return {"liked": clean, "k": k, "garment": garment, "body_probs": probs}


def search_links(title):
    """Amazon and Flipkart search links for an item title."""
    q = urllib.parse.quote(f"{title} for men")
    return {"amazon": f"https://www.amazon.in/s?k={q}", "flipkart": f"https://www.flipkart.com/search?q={q}"}


def high_res_image(url):
    """Return the 1000px version of an Amazon thumbnail."""
    if not url:
        return ""
    match = AMAZON_IMAGE_RE.search(url)
    if not match:
        return url
    return f"https://m.media-amazon.com/images/I/{match.group(1)}._AC_UL1000_.jpg"


def shape_item(item):
    """One catalog item in the shape the frontend expects."""
    out = {"asin": item["asin"], "title": item.get("title", ""), "image": high_res_image(item.get("imUrl", "")),
           "garment": item.get("garment", ""), **search_links(item.get("title", ""))}
    if "score" in item:
        out["score"] = round(item["score"], 4)
    if "why" in item:
        out["why"], out["avoid"] = item["why"], item["avoid"]
    return out


def top_body_type(probs):
    return max(probs, key=probs.get) if probs else None


def recommend_both(rec, req):
    """Run the recommender for the requested garments and shape the answer."""
    known = [a for a in req["liked"] if a in rec.index]
    if not known:
        raise BadRequest("none of the selected items is in the catalog")
    garments = [req["garment"]] if req["garment"] else ["upper", "lower"]
    out = {g: [shape_item(i) for i in rec.recommend(known, garment=g, k=req["k"], body_probs=req["body_probs"])]
           for g in garments}
    out["ignored"] = [a for a in req["liked"] if a not in rec.index]
    out["body_type"] = top_body_type(req["body_probs"])
    out["body_probs"] = req["body_probs"]
    return out


def popular_items(rec, garment, n, body_probs=None):
    if garment not in ("upper", "lower"):
        raise BadRequest("'garment' must be 'upper' or 'lower'")
    if not isinstance(n, int) or not 1 <= n <= 60:
        raise BadRequest("'n' must be a whole number from 1 to 60")
    return [shape_item(i) for i in rec.popular(garment, n, body_probs=body_probs)]
