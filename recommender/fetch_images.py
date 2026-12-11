"""Download the product photos for the kept items (needs internet).

    python3 recommender/fetch_images.py --limit 50      # sample first
    python3 recommender/fetch_images.py                 # all items in data/rec_items.jsonl

Saves 224x224 JPEGs in data/images/ and lists failures in data/images_failed.txt.
"""
import argparse
import io
import json
import os
import random
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import requests
from PIL import Image

HEADERS = {"User-Agent": "Mozilla/5.0 (student research project)"}


def fetch_one(rec, out_dir, timeout, retries):
    path = os.path.join(out_dir, f"{rec['asin']}.jpg")
    if os.path.exists(path):
        return rec["asin"], "cached"
    reason = "unknown"
    for attempt in range(retries + 1):
        try:
            r = requests.get(rec["imUrl"], timeout=timeout, headers=HEADERS)
            if r.status_code != 200:
                reason = f"HTTP {r.status_code}"
                if r.status_code in (403, 404, 410):
                    break                                   # retrying will not help
                continue
            img = Image.open(io.BytesIO(r.content)).convert("RGB")
            if min(img.size) < 40:
                return rec["asin"], "failed: placeholder or tiny image"
            img.resize((224, 224), Image.LANCZOS).save(path, "JPEG", quality=92)
            return rec["asin"], "ok"
        except requests.RequestException as e:
            reason = type(e).__name__
        except Exception as e:                              # corrupt or unreadable image
            return rec["asin"], f"failed: unreadable image ({type(e).__name__})"
        time.sleep(1.0 * (attempt + 1))
    return rec["asin"], f"failed: {reason}"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", default="data/rec_items.jsonl")
    ap.add_argument("--out-dir", default="data/images")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--timeout", type=float, default=15.0)
    ap.add_argument("--retries", type=int, default=2)
    args = ap.parse_args(argv)

    with open(args.items, encoding="utf-8") as f:
        items = [json.loads(line) for line in f]
    if args.limit:                                   # a random sample, so the success rate is representative
        items = random.Random(0).sample(items, min(args.limit, len(items)))
    os.makedirs(args.out_dir, exist_ok=True)
    print(f"{len(items)} photos to fetch with {args.threads} threads")

    results, start = [], time.time()
    with ThreadPoolExecutor(args.threads) as pool:
        futures = [pool.submit(fetch_one, rec, args.out_dir, args.timeout, args.retries) for rec in items]
        for n, fut in enumerate(futures, 1):
            results.append(fut.result())
            if n % 200 == 0 or n == len(futures):
                ok = sum(1 for _, s in results if s in ("ok", "cached"))
                print(f"  {n}/{len(futures)} done, {ok} usable so far ({time.time() - start:.0f}s)", flush=True)

    usable = sum(1 for _, s in results if s in ("ok", "cached"))
    failed = [(a, s) for a, s in results if s.startswith("failed")]
    out_failed = os.path.join(os.path.dirname(args.out_dir.rstrip("/")) or ".", "images_failed.txt")
    with open(out_failed, "w") as f:
        for a, s in failed:
            f.write(f"{a}\t{s}\n")
    print(f"\nUsable photos: {usable} of {len(items)} ({usable / max(len(items), 1):.0%}); failed: {len(failed)}")
    for reason, c in Counter(s for _, s in failed).most_common(6):
        print(f"   {c:>5}  {reason}")
    print(f"Failures listed in {out_failed}")


if __name__ == "__main__":
    main()
