"""Keep only men's upper- and lower-body garments (no underwear, socks, accessories...).

Run after explore_amazon.py: python3 recommender/filter_garments.py
Reads data/men_items.jsonl, writes data/men_garments.jsonl and prints every decision.

First matching rule wins: category path -> EXCLUDE word -> UPPER/LOWER word -> title fallback.
"""
import argparse
import json
import re
from collections import Counter

EXCLUDE = re.compile(
    r"\b(underwear|undershirts?|boxers?|briefs?|thongs?|jockstraps?|g-strings?|trunks?|swim\w*|"
    r"socks?|hosiery|sleep\w*|lounge\w*|pajamas?|pyjamas?|robes?|bathrobes?|base ?layers?|thermals?|"
    r"long johns?|costumes?|uniforms?|scrubs|"
    r"belts?|ties?(?![- ]dye)|bow ?ties?|neckties?|cufflinks?|wallets?|gloves?|scarf|scarves|suspenders?|"
    r"sunglasses|watch(es)?|jewelry|bracelets?|necklaces?|rings?(?![- ]?spun)|bags?|backpacks?|"
    r"shoes?|boots?|sandals?|slippers?|sneakers?|cleats?|balaclavas?|masks?|handkerchiefs?|"
    r"pocket squares?|keychains?|umbrellas?|hats?|beanies?|fedoras?|caps?(?! sleeves?)|"
    r"accessor(y|ies)|collar stays?)\b", re.I)
SUIT = re.compile(r"\bsuits?\b", re.I)
UPPER = re.compile(
    r"\b(shirts?|t-shirts?|tees?|polos?|henleys?|tanks?|tank tops?|sweaters?|pullovers?|cardigans?|"
    r"sweatshirts?|hoodies?|hooded|fleece|jackets?|coats?|parkas?|vests?|blazers?|windbreakers?|"
    r"bombers?|anoraks?|tops?|jerseys?)\b", re.I)
LOWER = re.compile(
    r"\b(pants?|jeans?|trousers?|slacks|shorts|chinos?|khakis?|cargos?|sweatpants|joggers?|leggings?|"
    r"capris?|bermudas?|overalls)\b", re.I)


def classify(text, suit_scope=None):
    """Returns (bucket, reason) where bucket is 'upper', 'lower' or None.
    Suits (jacket + trousers) are judged on suit_scope: the deepest category level for paths, so that
    'Suits & Sport Coats' (mixed) is dropped but its child 'Sport Coats & Blazers' is kept."""
    m = EXCLUDE.search(text)
    if m:
        return None, f"excluded: {m.group(0).lower()}"
    if SUIT.search(suit_scope if suit_scope is not None else text):
        return None, "excluded: suits"
    up, low = UPPER.search(text), LOWER.search(text)
    if up and low:
        return None, "excluded: ambiguous (upper and lower words)"
    if up:
        return "upper", up.group(0).lower()
    if low:
        return "lower", low.group(0).lower()
    return None, "no match"


def classify_item(rec, use_title):
    path = [str(p) for p in (rec.get("path") or [])]
    sub = path[2:]                                         # what comes after "Clothing, Shoes & Jewelry > Men"
    if sub and sub[0].lower().startswith("accessor"):
        return None, "excluded: accessories (category path)", "path"
    if sub:
        bucket, why = classify(" > ".join(sub), suit_scope=sub[-1])
        if bucket or why.startswith("excluded"):
            return bucket, why, "path"
    title = (rec.get("title") or "").strip()
    if use_title and title:
        bucket, why = classify(title)
        if bucket or why.startswith("excluded"):
            return bucket, why, "title"
        return None, "unclassified (title has no garment word)", "title"
    return None, ("unclassified (no usable subcategory and no title)" if not sub else
                  "unclassified (subcategory has no garment word)"), "path"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", default="data/men_items.jsonl")
    ap.add_argument("--out", default="data/men_garments.jsonl")
    ap.add_argument("--no-title-fallback", action="store_true")
    args = ap.parse_args(argv)

    n = with_title = no_sub = 0
    kept, reasons = [], Counter()
    by_path_decision = {}
    unclassified_examples = Counter()
    with open(args.items, encoding="utf-8") as f:
        for line in f:
            rec = json.loads(line)
            n += 1
            with_title += bool((rec.get("title") or "").strip())
            sub = [str(p) for p in (rec.get("path") or [])][2:]
            no_sub += not sub
            bucket, why, by = classify_item(rec, not args.no_title_fallback)
            key = " > ".join(sub[:2]) or "(only 'Men', no subcategory)"
            by_path_decision.setdefault(key, Counter())[bucket or "dropped"] += 1
            if bucket:
                rec["garment"], rec["subcat"], rec["classified_by"] = bucket, " > ".join(sub), by
                kept.append(rec)
                reasons[f"{bucket} (by {by})"] += 1
            else:
                reasons[why if why.startswith("excluded") else why] += 1
                if why.startswith("unclassified"):
                    unclassified_examples[key if sub else (rec.get("title") or "(no title)")[:60]] += 1

    with open(args.out, "w", encoding="utf-8") as f:
        for rec in kept:
            f.write(json.dumps(rec) + "\n")

    up = sum(1 for r in kept if r["garment"] == "upper")
    print(f"Items read: {n:,}   with a title: {with_title / max(n, 1):.0%}   "
          f"with no subcategory in the path: {no_sub:,}")
    print(f"KEPT: {len(kept):,}  (upper {up:,}, lower {len(kept) - up:,})   -> {args.out}")
    print(f"      classified by path {sum(1 for r in kept if r['classified_by'] == 'path'):,}, "
          f"by title {sum(1 for r in kept if r['classified_by'] == 'title'):,}")
    print("\nWhy items were kept or dropped:")
    for why, c in reasons.most_common(25):
        print(f"  {c:>8,}  {why}")
    print("\nLargest category paths (first two levels after 'Men') and what happened to them:")
    for key, c in sorted(by_path_decision.items(), key=lambda kv: -sum(kv[1].values()))[:30]:
        parts = ", ".join(f"{k} {v:,}" for k, v in c.most_common())
        print(f"  {sum(c.values()):>8,}  {key:<55} {parts}")
    if unclassified_examples:
        print("\nLargest UNCLASSIFIED groups (paths, or title starts when there was no path); "
              "paste these if garments are being missed:")
        for k, c in unclassified_examples.most_common(12):
            print(f"  {c:>8,}  {k}")


if __name__ == "__main__":
    main()
