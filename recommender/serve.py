"""Serving side of the recommender: numpy only, so the backend can import it directly.

    from serve import Recommender
    rec = Recommender.load("data/recommender.npz", "data/rec_catalog.jsonl")
    rec.recommend(["B00ACIF9WE", "B00AG06Z44"], garment="upper", k=10)

Scores use the same reciprocal-rank blend evaluated in rec_eval.py (item-kNN + visual).
Run python3 recommender/serve.py --demo for a sample.
"""
import argparse
import html
import json
import os
import random
import re
from collections import Counter

import numpy as np

try:                                    # imported as a package from the backend ...
    from .body_fit import CLASSES, fit_item, fit_matrix, probs_to_vector
except ImportError:                     # ... or run as a script from the recommender/ folder
    from body_fit import CLASSES, fit_item, fit_matrix, probs_to_vector


# App defaults, tuned with body_fit_check.py on the real catalog.
DEFAULT_BODY_WEIGHT = 0.25       # gentle nudge: about 2 of the top 10 change
DEFAULT_AVOID_MULTIPLIER = 4.0   # rules against an item count four times as much
DEFAULT_DIVERSITY = 0.4          # 0 = off; trims near-duplicate results
MMR_FLOOR = 0.6                  # diversity only considers items near the top score
POPULAR_BODY_WEIGHT = 0.6        # first screen has no taste signal, so body fit counts more
POPULAR_POOL = 400               # most-popular items considered for the first screen
HARD_AVOID_WEIGHT = -0.5         # hides an item for the most likely body type
POPULAR_TYPE_CAP = 2             # at most two items of one product type
POPULAR_BRAND_TYPE_CAP = 1       # at most one item per brand + type
POPULAR_BRAND_CAP = 2            # at most two items of one brand
POPULAR_SHUFFLE_RATIO = 0.3      # fraction of the list shuffled for variety
# Outerwear and jeans are visually dominant, so allow only one of each.
POPULAR_TYPE_CAP_OVERRIDES = {"hoodie": 1, "leather_jacket": 1, "denim_jacket": 1, "blazer": 1, "jeans": 1, "cargo": 1}


def _norm_title(title):
    """Title key for duplicate detection: case, punctuation, parenthesised size/colour removed."""
    text = html.unescape(title or "").lower()
    text = re.sub(r"\([^)]*\)", " ", text)
    text = re.sub(r"[^a-z0-9 ]", " ", text)
    return " ".join(text.split())


def _image_id(url):
    match = re.search(r"/images/I/([^/.]+)", url or "", re.I)
    return match.group(1) if match else ""


def _brand(title):
    """Rough brand key. "Champion Men's ..." and "Champion Eco Fleece ..." must agree."""
    text = title or ""
    match = re.search(r"\b(men'?s?|women'?s?)\b", text, re.I)
    if match:
        head = text[:match.start()]
    else:
        words = re.findall(r"[A-Za-z0-9&.'-]+", text)
        head = " ".join(words[:2] if words and words[0].lower() == "the" else words[:1])
    head = re.sub(r"[^a-zA-Z0-9 ]", " ", head).strip().lower()
    return " ".join(head.split()[:2]) or "unknown"


def _product_type(title):
    """Coarse product type so the first screen can avoid showing two hoodies or two bombers."""
    text = (title or "").lower()
    if re.search(r"hoodie|hooded|sweatshirt", text):
        return "hoodie"
    if re.search(r"bomber|flight jacket|leather jacket|biker", text):
        return "leather_jacket"
    if re.search(r"denim jacket|jean jacket|trucker|varsity", text):
        return "denim_jacket"
    if re.search(r"blazer|sport coat", text):
        return "blazer"
    if re.search(r"cardigan", text):
        return "cardigan"
    if re.search(r"\bvest\b", text):
        return "vest"
    if re.search(r"\bpolo\b|pique", text):
        return "polo"
    if re.search(r"henley", text):
        return "henley"
    if re.search(r"\btees?\b|\bt[- ]?shirts?\b|tshirts?\b", text):
        return "tshirt"
    if re.search(r"dress shirt|button[- ]?down|oxford|pinpoint", text):
        return "dress_shirt"
    if re.search(r"\bshirt\b", text):
        return "shirt"
    if re.search(r"\bjean", text):
        return "jeans"
    if re.search(r"cargo", text):
        return "cargo"
    if re.search(r"\bshorts?\b(?!\s*[- ]?\s*sleeve)", text):
        return "shorts"
    if re.search(r"chino|khaki|twill|trouser|\bpants?\b|slacks", text):
        return "trousers"
    if re.search(r"jogger|sweatpant", text):
        return "joggers"
    return "other"


def average_ranks_desc(s):
    """Rank 1 = highest score; tied scores get the average of the ranks they span (like scipy's 'average')."""
    s = np.asarray(s, dtype=float)
    order = np.argsort(-s, kind="stable")
    sorted_s = s[order]
    change = np.r_[True, sorted_s[1:] != sorted_s[:-1]]
    group = np.cumsum(change) - 1
    first = np.flatnonzero(change)
    last = np.r_[first[1:], len(s)]                       # exclusive end of each tie group
    avg = (first + 1 + last) / 2.0                        # mean of ranks first+1 .. last
    ranks = np.empty(len(s))
    ranks[order] = avg[group]
    return ranks


class Recommender:
    def __init__(self, z, catalog=None):
        self.emb, self.bias = z["emb"], z["bias"]
        self.indptr, self.indices, self.data = z["knn_indptr"], z["knn_indices"], z["knn_data"]
        self.asins = [str(a) for a in z["asins"]]
        self.garment = np.array([str(g) for g in z["garment"]])
        self.counts = z["counts"]
        meta = json.loads(str(z["meta"]))
        self.w_knn, self.w_visual, self.k, self.max_hist = meta["w_knn"], meta["w_visual"], meta["k"], meta["max_hist"]
        self.meta = meta
        self.n = len(self.asins)
        self.index = {a: i for i, a in enumerate(self.asins)}
        self.catalog = catalog or {}
        # rule-based body-type fit of every item (zeros when no catalog is loaded); see body_fit.py
        self.fit = fit_matrix([self.catalog.get(a, {}) for a in self.asins], self.garment)
        self.unit = self.emb / (np.linalg.norm(self.emb, axis=1, keepdims=True) + 1e-9)     # for the diversity step

    @classmethod
    def load(cls, path="data/recommender.npz", catalog_path="data/rec_catalog.jsonl"):
        z = np.load(path, allow_pickle=False)
        catalog = {}
        if catalog_path and os.path.exists(catalog_path):
            with open(catalog_path, encoding="utf-8") as f:
                catalog = {rec["asin"]: rec for rec in map(json.loads, f)}
        return cls(z, catalog)

    # ---- scoring ----
    def knn_scores(self, liked):
        s = np.zeros(self.n, dtype=np.float32)          # float32 on purpose: same arithmetic as evaluation,
        for l in liked:                                  # so tied scores stay tied in the same places
            lo, hi = self.indptr[l], self.indptr[l + 1]
            s[self.indices[lo:hi]] += self.data[lo:hi]
        return s

    def visual_scores(self, liked):
        u = self.emb[liked].mean(0)
        return self.emb @ u + self.bias

    def score(self, liked_idx):
        """Blended score for every item, given the indices of the items the user likes."""
        liked = np.asarray(liked_idx, dtype=int)[-self.max_hist:]
        return (self.w_knn / (self.k + average_ranks_desc(self.knn_scores(liked)))
                + self.w_visual / (self.k + average_ranks_desc(self.visual_scores(liked))))

    # ---- the function the app calls ----
    def recommend(self, liked_asins, garment=None, k=10, body_probs=None, body_weight=DEFAULT_BODY_WEIGHT,
                  avoid_multiplier=DEFAULT_AVOID_MULTIPLIER, diversity=DEFAULT_DIVERSITY):
        """Top-k items (never the liked ones), optionally only 'upper' or 'lower'.

        body_probs adds the styling-rule fit (see body_fit.py); diversity > 0 re-ranks for variety.
        Returns dicts with asin, score, relevance, garment, title, price, imUrl, subcat and, with
        body_probs, body_fit, why and avoid.
        """
        liked = [self.index[a] for a in liked_asins if a in self.index]
        if not liked:
            raise ValueError("none of the liked items is in the catalog")
        return self._select(self.score(liked), liked, garment, k, body_probs, body_weight, avoid_multiplier, diversity)

    def _mmr(self, final, k, d):
        """Greedy maximal-marginal-relevance selection, restricted to items that are good enough."""
        order = np.argsort(-final, kind="stable")
        order = order[np.isfinite(final[order])]
        if len(order) == 0:
            return []
        pool = order[:max(4 * k, 24)]
        pool = pool[final[pool] >= MMR_FLOOR * final[pool[0]]]
        if len(pool) < k:                                      # too few good items: no re-ranking
            return [int(i) for i in order[:k]]
        sim = self.unit[pool] @ self.unit[pool].T
        chosen, maxsim = [0], sim[0].copy()                    # the single most relevant item always leads
        while len(chosen) < k:
            val = (1 - d) * final[pool] - d * maxsim
            val[chosen] = -np.inf
            j = int(np.argmax(val))
            chosen.append(j)
            maxsim = np.maximum(maxsim, sim[j])
        ids = [int(pool[j]) for j in chosen]
        return sorted(ids, key=lambda i: -final[i])            # present best-first

    def _select(self, s, liked, garment, k, body_probs, body_weight, avoid_multiplier=DEFAULT_AVOID_MULTIPLIER, diversity=0.0):
        cand = np.ones(self.n, dtype=bool)
        cand[liked] = False
        if garment:
            cand &= self.garment == garment
        rel = np.zeros(self.n)
        rel[cand] = s[cand] / s[cand].max()
        p = probs_to_vector(body_probs) if body_probs is not None else None
        fit = self.fit @ p if (p is not None and body_weight > 0) else np.zeros(self.n)
        bonus = body_weight * (np.maximum(fit, 0.0) + avoid_multiplier * np.minimum(fit, 0.0))
        final = np.where(cand, rel + bonus, -np.inf)
        order = [int(i) for i in np.argsort(-final, kind="stable") if np.isfinite(final[i])]
        if diversity > 0:
            top = self._mmr(final, k, diversity)
            top_ids = set(top)
            ordered = top + [i for i in order if i not in top_ids]
        else:
            ordered = order
        # Hide items the styling rules strongly warn against for the likely body type
        # (e.g. a slim-cut shirt for an endomorph). If too few survive, keep the unfiltered order.
        if p is not None:
            body = CLASSES[int(np.argmax(p))]
            kept = []
            for i in ordered:
                rec = self.catalog.get(self.asins[i], {})
                rules = fit_item(rec.get("title", ""), rec.get("subcat", ""), str(self.garment[i]))
                if any(w <= HARD_AVOID_WEIGHT for _, w in rules[body][1]):
                    continue
                kept.append(i)
                if len(kept) >= max(6 * k, 30):
                    break
            if len(kept) >= k:
                ordered = kept
        brand_cap = 1 if garment == "lower" else POPULAR_BRAND_CAP
        top = self._cap_ids(ordered, k, strict=True, brand_cap=brand_cap)
        if len(top) < k:
            top = self._cap_ids(ordered, k, strict=False, brand_cap=brand_cap)
        if len(top) < k:
            top = self._dedup(ordered, k)
        out = []
        for i in top:
            it = self.item(i, final[i])
            it["relevance"] = float(rel[i])
            if p is not None:
                it["body_fit"] = float(fit[i])
                it["why"], it["avoid"] = self._reasons(i, p)
            out.append(it)
        return out

    def _dedup(self, ids, k):
        """Drop duplicate listings (same normalized title or Amazon image) from a ranked id list."""
        chosen, used_title, used_image = [], set(), set()
        for i in ids:
            rec = self.catalog.get(self.asins[i], {})
            title = _norm_title(rec.get("title", ""))
            image = _image_id(rec.get("imUrl", ""))
            if (title and title in used_title) or (image and image in used_image):
                continue
            chosen.append(i)
            if title:
                used_title.add(title)
            if image:
                used_image.add(image)
            if len(chosen) == k:
                break
        return chosen

    def _cap_ids(self, ids, n, strict=True, brand_cap=POPULAR_BRAND_CAP):
        """Dedup + variety caps for a ranked list of item indices (the personalised refine list)."""
        chosen, used_title, used_image = [], set(), set()
        type_count, brand_type, brand_count = Counter(), Counter(), Counter()
        for i in ids:
            rec = self.catalog.get(self.asins[i], {})
            title = rec.get("title", "")
            norm_title, image = _norm_title(title), _image_id(rec.get("imUrl", ""))
            if (norm_title and norm_title in used_title) or (image and image in used_image):
                continue
            ptype, brand = _product_type(title), _brand(title)
            cap = min(POPULAR_TYPE_CAP, POPULAR_TYPE_CAP_OVERRIDES.get(ptype, POPULAR_TYPE_CAP)) if strict else POPULAR_TYPE_CAP
            if type_count[ptype] >= cap or brand_type[(brand, ptype)] >= POPULAR_BRAND_TYPE_CAP:
                continue
            if brand_count[brand] >= brand_cap:
                continue
            chosen.append(i)
            if norm_title:
                used_title.add(norm_title)
            if image:
                used_image.add(image)
            type_count[ptype] += 1
            brand_type[(brand, ptype)] += 1
            brand_count[brand] += 1
            if len(chosen) == n:
                break
        return chosen

    def _reasons(self, i, p):
        """Rule labels for every body type the user is at least 30% likely to be (or the most likely one)."""
        rec = self.catalog.get(self.asins[i], {})
        scores = fit_item(rec.get("title", ""), rec.get("subcat", ""), str(self.garment[i]))
        bodies = [c for c, pc in zip(CLASSES, p) if pc >= 0.30] or [CLASSES[int(np.argmax(p))]]
        why, avoid = [], []
        for b in bodies:
            for label, w in scores[b][1]:
                (why if w > 0 else avoid).append(f"{b}: {label}")
        return why, avoid

    def item(self, i, score=None):
        rec = self.catalog.get(self.asins[i], {})
        out = {"asin": self.asins[i], "garment": str(self.garment[i]),
               "title": html.unescape(rec.get("title") or ""),            # the Amazon data has "Big &amp; Tall"
               "price": rec.get("price"), "imUrl": rec.get("imUrl", ""), "subcat": rec.get("subcat", "")}
        if score is not None:
            out["score"] = float(score)
        return out

    def _popular_select(self, cand, score, n, brand_cap=POPULAR_BRAND_CAP, shuffle=0.0):
        """Dedup + variety caps for the first screen.

        Duplicate listings are collapsed, then caps on product type and brand+type apply; the caps relax
        only if the catalog cannot fill n items. If shuffle > 0, the middle slice is sampled randomly
        from a wider pool while the first and last items stay stable.
        """
        order = [int(i) for i in np.argsort(-score, kind="stable")]

        def details(j):
            rec = self.catalog.get(self.asins[int(cand[j])], {})
            title = rec.get("title", "")
            return _norm_title(title), _image_id(rec.get("imUrl", "")), _product_type(title), _brand(title)

        def run(type_cap, brand_type_cap, strict_types=True, brand_cap=POPULAR_BRAND_CAP, limit=None):
            chosen, used_title, used_image = [], set(), set()
            type_count, brand_type, brand_count = Counter(), Counter(), Counter()
            target = limit if limit is not None else n
            for j in order:
                norm_title, image, ptype, brand = details(j)
                if (norm_title and norm_title in used_title) or (image and image in used_image):
                    continue
                cap = min(type_cap, POPULAR_TYPE_CAP_OVERRIDES.get(ptype, type_cap)) if strict_types else type_cap
                if type_count[ptype] >= cap or brand_type[(brand, ptype)] >= brand_type_cap:
                    continue
                if brand_count[brand] >= brand_cap:
                    continue
                chosen.append(j)
                if norm_title:
                    used_title.add(norm_title)
                if image:
                    used_image.add(image)
                type_count[ptype] += 1
                brand_type[(brand, ptype)] += 1
                brand_count[brand] += 1
                if len(chosen) == target:
                    break
            return chosen

        chosen = []
        for type_cap, brand_type_cap, strict_types, brand_cap in (
                (POPULAR_TYPE_CAP, POPULAR_BRAND_TYPE_CAP, True, brand_cap),
                (POPULAR_TYPE_CAP, 99, True, 99),
                (99, 99, False, 99)):
            chosen = run(type_cap, brand_type_cap, strict_types, brand_cap)
            if len(chosen) >= n:
                break

        # Replace the middle slice with random picks from a wider pool, so the list reads
        # "stable, different, stable" (n=6, shuffle=0.3: positions 3-4 vary).
        if shuffle > 0 and len(chosen) >= n:
            n_var = min(n - 1, max(1, round(n * shuffle)))
            start = (n - n_var) // 2
            stable = chosen[:start] + chosen[start + n_var:]
            used_title, used_image = set(), set()
            for j in stable:
                title, image, _, _ = details(j)
                if title:
                    used_title.add(title)
                if image:
                    used_image.add(image)
            wide_chosen = run(99, 99, False, 99, limit=n * 6)
            pool = []
            for j in wide_chosen:
                if j in stable:
                    continue
                title, image, _, _ = details(j)
                if (title and title in used_title) or (image and image in used_image):
                    continue
                pool.append(j)
                if title:
                    used_title.add(title)
                if image:
                    used_image.add(image)
            if len(pool) >= n_var:
                random.shuffle(pool)
                chosen = chosen[:start] + pool[:n_var] + chosen[start + n_var:]
                chosen = chosen[:n]
        return chosen

    def popular(self, garment=None, n=24, body_probs=None, pool=POPULAR_POOL):
        """Most-interacted items for the 'pick a few you like' screen.

        With body_probs the popular items are re-ranked towards the body type and items the styling
        rules warn against are dropped; only the top `pool` by popularity are considered.
        """
        c = self.counts.astype(float).copy()
        if garment:
            c[self.garment != garment] = -1
        order = np.argsort(-c, kind="stable")
        cand = order[:pool]
        cand = cand[c[cand] >= 0]
        if len(cand) == 0:
            return []
        brand_cap = 1 if garment == "lower" else POPULAR_BRAND_CAP
        if body_probs is None:
            chosen = self._popular_select(cand, c[cand].astype(float), n, brand_cap)
            return [self.item(int(cand[j])) for j in chosen]

        p = probs_to_vector(body_probs)
        fit = self.fit[cand] @ p
        body = CLASSES[int(np.argmax(p))]
        pop = np.log1p(c[cand]) / np.log1p(c[cand].max())
        score = pop + POPULAR_BODY_WEIGHT * (np.maximum(fit, 0.0) + DEFAULT_AVOID_MULTIPLIER * np.minimum(fit, 0.0))

        # Hide products the styling rules warn against for the most likely body type.
        keep = []
        for j, idx in enumerate(cand):
            rec = self.catalog.get(self.asins[int(idx)], {})
            rules = fit_item(rec.get("title", ""), rec.get("subcat", ""), str(self.garment[int(idx)]))
            if any(weight <= HARD_AVOID_WEIGHT for _, weight in rules[body][1]):
                continue
            keep.append(j)
        if keep:
            cand, fit, score = cand[keep], fit[keep], score[keep]

        chosen = self._popular_select(cand, score, n, brand_cap, shuffle=POPULAR_SHUFFLE_RATIO)
        out = []
        for j in chosen:
            it = self.item(int(cand[j]))
            it["body_fit"] = float(fit[j])
            it["why"], it["avoid"] = self._reasons(int(cand[j]), p)
            out.append(it)
        return out


def make_sheet(liked_items, upper, lower, images_dir, out, size=112):
    """One picture: a row of liked items, then the recommended uppers, then the recommended lowers."""
    from PIL import Image, ImageDraw
    rows = [("liked", liked_items), ("upper", upper), ("lower", lower)]
    cols = max(len(r) for _, r in rows)
    sheet = Image.new("RGB", (cols * size, len(rows) * (size + 14)), "white")
    d = ImageDraw.Draw(sheet)
    for ri, (name, items) in enumerate(rows):
        y = ri * (size + 14)
        d.text((2, y + 1), name, fill=(180, 0, 0))
        for ci, it in enumerate(items):
            p = os.path.join(images_dir, f"{it['asin']}.jpg")
            if os.path.exists(p):
                sheet.paste(Image.open(p).convert("RGB").resize((size, size)), (ci * size, y + 14))
    sheet.save(out)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="data/recommender.npz")
    ap.add_argument("--catalog", default="data/rec_catalog.jsonl")
    ap.add_argument("--images", default="data/images")
    ap.add_argument("--liked", nargs="*", default=[])
    ap.add_argument("--garment", choices=["upper", "lower"], default=None)
    ap.add_argument("--k", type=int, default=8)
    ap.add_argument("--demo", action="store_true", help="pick random popular items as the 'liked' ones")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--sheet", default=None, help="save a picture of liked + recommended items")
    ap.add_argument("--body", choices=CLASSES, default=None, help="apply the body-type fit for this body type")
    ap.add_argument("--body-probs", type=float, nargs=3, default=None, metavar=("ECTO", "ENDO", "MESO"),
                    help="or the classifier's probabilities, in the order ectomorph endomorph mesomorph")
    ap.add_argument("--body-weight", type=float, default=DEFAULT_BODY_WEIGHT, help="how strongly the body fit moves the ranking")
    ap.add_argument("--avoid-multiplier", type=float, default=DEFAULT_AVOID_MULTIPLIER, help="how much more a rule AGAINST an item counts")
    ap.add_argument("--diversity", type=float, default=DEFAULT_DIVERSITY, help="0 = off; 0.3 = moderate re-ranking for variety")
    args = ap.parse_args(argv)

    rec = Recommender.load(args.model, args.catalog)
    liked = args.liked
    if args.demo:
        rng = random.Random(args.seed)
        pool = rec.popular("upper", 150) + rec.popular("lower", 50)
        liked = [it["asin"] for it in rng.sample(pool, 3)]
    if not liked:
        raise SystemExit("give --liked ASIN ... or use --demo")
    print("Liked items:")
    for a in liked:
        it = rec.item(rec.index[a]) if a in rec.index else {"title": "(not in catalog)", "asin": a, "subcat": ""}
        print(f"  - {it['title'][:70]}  [{it['asin']}]  {it['subcat'][:40]}")
    results = {}
    for g in ([args.garment] if args.garment else ["upper", "lower"]):
        probs = args.body_probs or ([1.0 if c == args.body else 0.0 for c in CLASSES] if args.body else None)
        results[g] = rec.recommend(liked, garment=g, k=args.k, body_probs=probs, body_weight=args.body_weight,
                                   avoid_multiplier=args.avoid_multiplier, diversity=args.diversity)
        print(f"\nTop {args.k} {g}-body recommendations:")
        for r in results[g]:
            note = (f"  fits: {', '.join(r['why']) or '-'}" + (f" | against: {', '.join(r['avoid'])}" if r["avoid"] else "")) if "why" in r else ""
            print(f"  {r['score']:.4f}  {r['title'][:60]}  [{r['asin']}]{note}")
    if args.sheet:
        liked_items = [rec.item(rec.index[a]) for a in liked if a in rec.index]
        make_sheet(liked_items, results.get("upper", []), results.get("lower", []), args.images, args.sheet)
        print(f"\nSaved {args.sheet}")


if __name__ == "__main__":
    main()
