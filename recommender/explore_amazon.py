"""Step 1: explore the Amazon Clothing data and extract men's items.

Run from the project root:
    python3 explore_amazon.py data/amazon_raw/meta_Clothing_Shoes_and_Jewelry.json.gz \
                              data/amazon_raw/reviews_Clothing_Shoes_and_Jewelry_5.json.gz

Prints category stats, writes data/men_items.jsonl, then reports k-core survival counts.
"""
import ast
import gzip
import json
import os
import sys
from collections import Counter, defaultdict

OUT_DIR = "data"
MEN_FILE = os.path.join(OUT_DIR, "men_items.jsonl")


def parse(path):
    """Lines are Python-style dicts, not strict JSON. literal_eval is the safe way to read them."""
    with gzip.open(path, "rt", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                yield ast.literal_eval(line)
            except (ValueError, SyntaxError):
                continue  # skip a malformed line rather than crash


def first_path(rec):
    cats = rec.get("categories") or []
    return cats[0] if cats and isinstance(cats[0], list) else []


def explore_meta(meta_path):
    path_counts = Counter()
    level2 = Counter()
    men = {}
    total = 0
    for rec in parse(meta_path):
        total += 1
        p = first_path(rec)
        path_counts[tuple(p[:3])] += 1
        if len(p) > 1:
            level2[p[1]] += 1
        if len(p) > 1 and p[1] == "Men" and rec.get("imUrl"):
            men[rec["asin"]] = {
                "asin": rec["asin"],
                "title": rec.get("title", ""),
                "price": rec.get("price"),
                "imUrl": rec["imUrl"],
                "path": p,
            }
        if total % 200000 == 0:
            print(f"  ...read {total:,} products", flush=True)
    print(f"\nProducts read: {total:,}")
    print("\nSecond-level categories (what sits under 'Clothing, Shoes & Jewelry'):")
    for k, v in level2.most_common(12):
        print(f"  {v:>9,}  {k}")
    print("\nTop 15 category paths (first 3 levels):")
    for k, v in path_counts.most_common(15):
        print(f"  {v:>9,}  {' > '.join(k)}")
    print(f"\nMen's items with an image URL: {len(men):,}")
    return men


def recore(pairs, k):
    """Iteratively drop users/items with fewer than k interactions."""
    pairs = list(pairs)
    while True:
        uc = Counter(u for u, _ in pairs)
        ic = Counter(i for _, i in pairs)
        kept = [(u, i) for u, i in pairs if uc[u] >= k and ic[i] >= k]
        if len(kept) == len(pairs):
            return kept
        pairs = kept


def explore_reviews(reviews_path, men):
    pairs = set()
    seen = 0
    for rec in parse(reviews_path):
        seen += 1
        if rec.get("asin") in men:
            pairs.add((rec["reviewerID"], rec["asin"]))
    print(f"\nReviews read: {seen:,}   men's interactions: {len(pairs):,}")
    for k in (2, 3, 5):
        kept = recore(pairs, k)
        users = len({u for u, _ in kept})
        items = len({i for _, i in kept})
        print(f"  min {k} interactions per user & item -> "
              f"{len(kept):>8,} interactions, {users:>7,} users, {items:>7,} items")
    return pairs


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    meta_path, reviews_path = sys.argv[1], sys.argv[2]
    os.makedirs(OUT_DIR, exist_ok=True)
    print("Reading metadata (this can take a few minutes)...")
    men = explore_meta(meta_path)
    with open(MEN_FILE, "w", encoding="utf-8") as f:
        for rec in men.values():
            f.write(json.dumps(rec) + "\n")
    print(f"Saved men's items to {MEN_FILE}")
    explore_reviews(reviews_path, men)


if __name__ == "__main__":
    main()
