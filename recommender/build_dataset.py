"""Build the men's interaction dataset from the Amazon ratings-only file (no TensorFlow needed).

Run from the project root after explore_amazon.py and filter_garments.py:
    python3 recommender/build_dataset.py --stats-only        # compare k-core choices
    python3 recommender/build_dataset.py --min-count 3

Keeps men's ratings, drops repeated (user, item) pairs, applies the k-core, optionally caps the
most-interacted items. Writes data/rec_interactions.csv and data/rec_items.jsonl.
"""
import argparse
import csv
import json
import os
from collections import Counter

import numpy as np


GRID = [(2, 2), (3, 2), (3, 3), (4, 2), (4, 3), (5, 2), (5, 3), (6, 2), (8, 2)]


def read_items(path):
    items = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            rec = json.loads(line)
            items[rec["asin"]] = rec
    return items


def read_ratings(path, items):
    """Stream the CSV (user,item,rating,timestamp; no header); keep only men's items."""
    seen, total, kept = {}, 0, 0
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            total += 1
            parts = line.rstrip("\n").split(",")
            if len(parts) < 4 or parts[1] not in items:
                continue
            kept += 1
            try:
                ts = int(float(parts[3]))
            except ValueError:
                continue
            key = (parts[0], parts[1])
            if key not in seen or ts < seen[key]:                 # keep the earliest of repeated pairs
                seen[key] = ts
    print(f"Ratings read: {total:,}   of men's items: {kept:,}   unique (user, item) pairs: {len(seen):,}")
    users = [k[0] for k in seen]
    asins = [k[1] for k in seen]
    return users, asins, np.array(list(seen.values()), dtype=np.int64)


def encode(values):
    ids = {}
    idx = np.array([ids.setdefault(v, len(ids)) for v in values], dtype=np.int64)
    return idx, list(ids)


def kcore(u, i, ku, ki=None):
    """Mask of interactions that survive repeatedly removing users with < ku and items with < ki interactions."""
    ki = ku if ki is None else ki
    keep = np.ones(len(u), dtype=bool)
    n_u, n_i = u.max() + 1, i.max() + 1
    while True:
        uc = np.bincount(u[keep], minlength=n_u)
        ic = np.bincount(i[keep], minlength=n_i)
        new = keep & (uc[u] >= ku) & (ic[i] >= ki)
        if new.sum() == keep.sum():
            return new
        keep = new


def restrict_top_items(u, i, mask, n_items, max_items, ku, ki):
    """Keep only the max_items most-interacted items, re-apply the k-core, and repeat until stable."""
    while True:
        counts = np.bincount(i[mask], minlength=n_items)
        top = np.argsort(-counts)[:max_items]
        allowed = np.zeros(n_items, dtype=bool)
        allowed[top[counts[top] > 0]] = True
        idx = np.where(mask & allowed[i])[0]
        new = np.zeros_like(mask)
        if len(idx):
            new[idx[kcore(u[idx], i[idx], ku, ki)]] = True
        if new.sum() == mask.sum():
            return new
        mask = new


def summarize(u, i, mask):
    uu, ii = u[mask], i[mask]
    per_user = np.bincount(uu)
    per_user = per_user[per_user > 0]
    return (int(mask.sum()), len(np.unique(uu)), len(np.unique(ii)),
            int((per_user >= 3).sum()), float(per_user.mean()) if len(per_user) else 0.0)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--ratings", default="data/amazon_raw/ratings_Clothing_Shoes_and_Jewelry.csv")
    ap.add_argument("--items", default=None,
                    help="default: data/men_garments.jsonl if it exists (from filter_garments.py), else data/men_items.jsonl")
    ap.add_argument("--out-dir", default="data")
    ap.add_argument("--min-count", type=int, default=3, help="minimum interactions for users AND items")
    ap.add_argument("--user-min", type=int, default=None, help="override the minimum for users")
    ap.add_argument("--item-min", type=int, default=None, help="override the minimum for items")
    ap.add_argument("--max-items", type=int, default=None, help="keep only the N most-interacted items")
    ap.add_argument("--stats-only", action="store_true")
    args = ap.parse_args(argv)

    items_path = args.items or ("data/men_garments.jsonl" if os.path.exists("data/men_garments.jsonl")
                                else "data/men_items.jsonl")
    if args.items is None and items_path.endswith("men_items.jsonl"):
        print("NOTE: using ALL men's items (underwear, accessories ...). Run filter_garments.py first to keep "
              "only upper/lower garments.")
    print(f"Items file: {items_path}")
    items = read_items(items_path)
    print(f"Men's items with an image URL: {len(items):,}")
    users, asins, ts = read_ratings(args.ratings, items)
    u, user_names = encode(users)
    i, item_names = encode(asins)

    print("\nWhat each choice leaves (users need >= user_min interactions, items >= item_min; men's items only):")
    print("user_min item_min | interactions |   users |   items | users with >= 3 | per user | per item")
    for ku, ki in GRID:
        n, nu, ni, n3, avg = summarize(u, i, kcore(u, i, ku, ki))
        per_item = n / ni if ni else 0.0
        print(f"{ku:>8} {ki:>8} | {n:>12,} | {nu:>7,} | {ni:>7,} | {n3:>16,} | {avg:>8.1f} | {per_item:>8.1f}")
    print("(evaluation needs users with >= 3 interactions: 1 for training, 1 validation, 1 test; users with 2 only train)")
    if args.stats_only:
        return

    ku = args.user_min if args.user_min is not None else args.min_count
    ki = args.item_min if args.item_min is not None else args.min_count
    print(f"\nBuilding with user_min={ku}, item_min={ki}" + (f", at most {args.max_items} items" if args.max_items else ""))
    mask = kcore(u, i, ku, ki)
    if args.max_items is not None:
        mask = restrict_top_items(u, i, mask, len(item_names), args.max_items, ku, ki)
    n, nu, ni, n3, avg = summarize(u, i, mask)
    print(f"\nKept: {n:,} interactions, {nu:,} users, {ni:,} items "
          f"({n3:,} users with >= 3 interactions, {avg:.1f} per user on average)")
    density = n / (nu * ni) if nu and ni else 0
    print(f"Density: {density:.4%}   interactions per item: {n / max(ni, 1):.1f}")

    os.makedirs(args.out_dir, exist_ok=True)
    with open(os.path.join(args.out_dir, "rec_interactions.csv"), "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["user", "item", "ts"])
        for a, b, t in zip(u[mask], i[mask], ts[mask]):
            w.writerow([user_names[a], item_names[b], int(t)])
    kept_items = sorted({item_names[b] for b in i[mask]})
    with open(os.path.join(args.out_dir, "rec_items.jsonl"), "w", encoding="utf-8") as f:
        for a in kept_items:
            f.write(json.dumps(items[a]) + "\n")
    with open(os.path.join(args.out_dir, "rec_build.json"), "w") as f:
        json.dump({"user_min": ku, "item_min": ki, "max_items": args.max_items, "items_file": items_path}, f)
    mix = Counter(items[a].get("garment", "?") for a in kept_items)
    if "upper" in mix or "lower" in mix:
        print(f"Kept items by garment type: upper {mix['upper']:,}, lower {mix['lower']:,}")
    print(f"Saved {args.out_dir}/rec_interactions.csv and {args.out_dir}/rec_items.jsonl ({len(kept_items):,} items)")


if __name__ == "__main__":
    main()
