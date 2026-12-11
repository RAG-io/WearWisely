"""Final data step: drop items without a photo, re-apply thresholds, extract image features.

Run after fetch_images.py (needs TensorFlow): python3 recommender/make_rec_data.py
Writes data/rec_data.npz for rec_eval.py and data/rec_catalog.jsonl for the app.
"""
import argparse
import csv
import json
import os
from collections import Counter

import numpy as np

from build_dataset import kcore, encode


def extract_features(paths, batch=64):
    """MobileNetV2 (ImageNet, frozen) global-average-pooled features, same preprocessing as the classifier."""
    import tensorflow as tf
    from tensorflow.keras import applications

    base = applications.MobileNetV2(weights="imagenet", include_top=False, pooling="avg", input_shape=(224, 224, 3))
    out = []
    for s in range(0, len(paths), batch):
        imgs = np.stack([tf.keras.utils.img_to_array(tf.keras.utils.load_img(p, target_size=(224, 224)))
                         for p in paths[s:s + batch]]).astype("float32")
        out.append(base(applications.mobilenet_v2.preprocess_input(imgs), training=False).numpy())
        print(f"  features: {min(s + batch, len(paths))}/{len(paths)}", flush=True)
    return np.concatenate(out).astype("float32")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default="data")
    ap.add_argument("--images", default="data/images")
    ap.add_argument("--user-min", type=int, default=None)
    ap.add_argument("--item-min", type=int, default=None)
    args = ap.parse_args(argv)

    meta_path = os.path.join(args.data_dir, "rec_build.json")
    meta = json.load(open(meta_path)) if os.path.exists(meta_path) else {"user_min": 2, "item_min": 2}
    ku = args.user_min if args.user_min is not None else meta["user_min"]
    ki = args.item_min if args.item_min is not None else meta["item_min"]

    with open(os.path.join(args.data_dir, "rec_items.jsonl"), encoding="utf-8") as f:
        items = {rec["asin"]: rec for rec in map(json.loads, f)}
    have = {a for a in items if os.path.exists(os.path.join(args.images, f"{a}.jpg"))}
    print(f"Items with a downloaded photo: {len(have):,} of {len(items):,} ({len(have) / max(len(items), 1):.0%})")

    rows = []
    with open(os.path.join(args.data_dir, "rec_interactions.csv"), encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["item"] in have:
                rows.append((r["user"], r["item"], int(r["ts"])))
    print(f"Interactions on those items: {len(rows):,}")
    u, _ = encode([r[0] for r in rows])
    i, item_names = encode([r[1] for r in rows])
    ts = np.array([r[2] for r in rows], dtype=np.int64)

    mask = kcore(u, i, ku, ki)
    print(f"After re-applying user_min={ku}, item_min={ki}: {int(mask.sum()):,} interactions")
    u, i, ts = u[mask], i[mask], ts[mask]
    _, user_idx = np.unique(u, return_inverse=True)                # re-number users 0..n-1
    kept, item_idx = np.unique(i, return_inverse=True)             # re-number items 0..n-1
    asins = [item_names[k] for k in kept]
    garment = [items[a].get("garment", "") for a in asins]

    per_user = np.bincount(user_idx)
    print(f"\nFinal: {len(per_user):,} users, {len(asins):,} items, {len(user_idx):,} interactions")
    print(f"  users with >= 3 interactions (evaluated): {int((per_user >= 3).sum()):,}   "
          f"users with 2 (training only): {int((per_user == 2).sum()):,}")
    print(f"  interactions per item: {len(user_idx) / max(len(asins), 1):.1f}   "
          f"items by type: {dict(Counter(garment))}")

    print("\nExtracting image features ...")
    feats = extract_features([os.path.join(args.images, f"{a}.jpg") for a in asins])

    np.savez(os.path.join(args.data_dir, "rec_data.npz"), user_idx=user_idx, item_idx=item_idx, ts=ts,
             feats=feats, asins=np.array(asins), garment=np.array(garment))
    with open(os.path.join(args.data_dir, "rec_catalog.jsonl"), "w", encoding="utf-8") as f:
        for a in asins:
            f.write(json.dumps(items[a]) + "\n")
    print(f"\nSaved {args.data_dir}/rec_data.npz and {args.data_dir}/rec_catalog.jsonl")
    print("Next: python3 recommender/rec_eval.py")


if __name__ == "__main__":
    main()
