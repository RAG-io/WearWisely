"""Sanity-check the body-fit and diversity layers on the real catalog.

Run from the project root after export: python3 recommender/body_fit_check.py
Reports coverage, body weight, avoid multiplier, diversity and example recommendations.
"""
import argparse
import random
from collections import Counter

import numpy as np

import serve
from body_fit import CLASSES, fit_item


def intra_sim(rec, results):
    ids = [rec.index[r["asin"]] for r in results]
    U = rec.unit[ids]
    S = U @ U.T
    k = len(ids)
    return (S.sum() - k) / (k * (k - 1)) if k > 1 else 0.0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="data/recommender.npz")
    ap.add_argument("--catalog", default="data/rec_catalog.jsonl")
    ap.add_argument("--samples", type=int, default=150)
    ap.add_argument("--weights", type=float, nargs="+", default=[0.1, 0.25, 0.5])
    ap.add_argument("--multipliers", type=float, nargs="+", default=[1.0, 2.0, 4.0])
    ap.add_argument("--diversities", type=float, nargs="+", default=[0.0, 0.2, 0.4, 0.6])
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args(argv)
    rec = serve.Recommender.load(args.model, args.catalog)
    if not rec.catalog:
        raise SystemExit("no catalog loaded: the rules need item titles")

    # ---- 1. coverage ----
    print("1. COVERAGE: share of items each body type's rules push up (+), push down (-) or leave alone (0)")
    print(f"{'':<12}{'garment':<9}{'items':>7}{'  fit>0':>9}{'  fit<0':>9}{'  fit=0':>9}")
    fires = {c: Counter() for c in CLASSES}
    for j, c in enumerate(CLASSES):
        for g in ("upper", "lower"):
            m = rec.garment == g
            col = rec.fit[m, j]
            print(f"{c:<12}{g:<9}{int(m.sum()):>7}{(col > 0).mean():>9.0%}{(col < 0).mean():>9.0%}{(col == 0).mean():>9.0%}")
    for i, a in enumerate(rec.asins):
        r = rec.catalog.get(a, {})
        for c, (score, why) in fit_item(r.get("title", ""), r.get("subcat", ""), str(rec.garment[i])).items():
            for label, w in why:
                fires[c][f"{'+' if w > 0 else '-'} {label}"] += 1
    print("\n   rules that fire most often (item counts):")
    for c in CLASSES:
        print(f"   {c}: " + "; ".join(f"{k} ({v})" for k, v in fires[c].most_common(6)))

    rng = random.Random(args.seed)
    pool = rec.popular("upper", 200) + rec.popular("lower", 60)
    sets = []
    for _ in range(args.samples):
        idx = [rec.index[it["asin"]] for it in rng.sample(pool, 3)]
        sets.append((idx, rec.score(idx)))
    ids_of = lambda out: {r["asin"] for r in out}
    onehot = lambda c: [1.0 if x == c else 0.0 for x in CLASSES]

    # ---- 2. body weight (symmetric: a rule against an item counts as much as one for it) ----
    print(f"\n2. BODY WEIGHT on {args.samples} random sets of 3 liked items (top 10, one-hot body type, symmetric "
          "penalty; 'changed' = items that differ from the list without body fit)")
    print(f"{'body type':<11}{'garment':<8}{'weight':>7}{'changed':>9}{'fit of top 10':>15}{'  (was)':>9}{'relevance':>11}{'  (was)':>9}")
    for c in CLASSES:
        for g in ("upper", "lower"):
            base = [rec._select(s, idx, g, 10, None, 0.0) for idx, s in sets]
            col = CLASSES.index(c)
            base_fit = np.mean([np.mean([rec.fit[rec.index[r["asin"]], col] for r in b]) for b in base])
            base_rel = np.mean([np.mean([r["relevance"] for r in b]) for b in base])
            for w in args.weights:
                outs = [rec._select(s, idx, g, 10, onehot(c), w, 1.0) for idx, s in sets]
                print(f"{c:<11}{g:<8}{w:>7.2f}{np.mean([10 - len(ids_of(o) & ids_of(b)) for o, b in zip(outs, base)]):>9.1f}"
                      f"{np.mean([np.mean([r['body_fit'] for r in o]) for o in outs]):>15.2f}{base_fit:>9.2f}"
                      f"{np.mean([np.mean([r['relevance'] for r in o]) for o in outs]):>11.2f}{base_rel:>9.2f}")

    # ---- 3. avoid multiplier ----
    print("\n3. AVOID MULTIPLIER (body weight 0.25): items with a rule AGAINST them, among the top 10")
    print(f"{'body type':<11}{'garment':<8}{'multiplier':>11}{'against in top 10':>19}{'  (none: ':>11}{'relevance':>11}{'fit of top 10':>15}")
    for c in CLASSES:
        for g in ("upper", "lower"):
            col = CLASSES.index(c)
            base = [rec._select(s, idx, g, 10, None, 0.0) for idx, s in sets]
            base_against = np.mean([sum(rec.fit[rec.index[r["asin"]], col] < 0 for r in b) for b in base])
            for m in args.multipliers:
                outs = [rec._select(s, idx, g, 10, onehot(c), 0.25, m) for idx, s in sets]
                print(f"{c:<11}{g:<8}{m:>11.1f}{np.mean([sum(r['body_fit'] < 0 for r in o) for o in outs]):>19.2f}{base_against:>10.2f})"
                      f"{np.mean([np.mean([r['relevance'] for r in o]) for o in outs]):>11.2f}"
                      f"{np.mean([np.mean([r['body_fit'] for r in o]) for o in outs]):>15.2f}")

    # ---- 4. diversity ----
    print("\n4. DIVERSITY (no body fit): similarity of the top 10 to each other (cosine, lower = more varied)")
    print(f"{'garment':<9}{'diversity':>10}{'changed':>9}{'similarity':>12}{'relevance':>11}{'lists left as they were':>25}")
    for g in ("upper", "lower"):
        base = [rec._select(s, idx, g, 10, None, 0.0, 2.0, 0.0) for idx, s in sets]
        for d in args.diversities:
            outs = [rec._select(s, idx, g, 10, None, 0.0, 2.0, d) for idx, s in sets]
            print(f"{g:<9}{d:>10.1f}{np.mean([10 - len(ids_of(o) & ids_of(b)) for o, b in zip(outs, base)]):>9.1f}"
                  f"{np.mean([intra_sim(rec, o) for o in outs]):>12.2f}{np.mean([np.mean([r['relevance'] for r in o]) for o in outs]):>11.2f}"
                  f"{np.mean([ids_of(o) == ids_of(b) for o, b in zip(outs, base)]):>25.0%}")

    # ---- 5. examples ----
    liked = rng.sample(pool, 3)
    print("\n5. EXAMPLE: liked items:")
    for it in liked:
        print(f"   - {it['title'][:75]}")
    asins = [it["asin"] for it in liked]
    for c in CLASSES:
        print(f"\n   top 5 shirts for a {c} (the app defaults: body weight 0.25, avoid x4, diversity 0.3):")
        for r in rec.recommend(asins, "upper", 5, onehot(c)):
            tags = ", ".join(w.split(": ", 1)[1] for w in r["why"]) or "-"
            against = (" | against: " + ", ".join(w.split(": ", 1)[1] for w in r["avoid"])) if r["avoid"] else ""
            print(f"     {r['body_fit']:+.2f}  {r['title'][:60]}  [{tags}{against}]")
    print("\n   and with no body fit and no diversity, for comparison:")
    for r in rec.recommend(asins, "upper", 5, None, 0.0, 1.0, 0.0):
        print(f"           {r['title'][:70]}")


if __name__ == "__main__":
    main()
