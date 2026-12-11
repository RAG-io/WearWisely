"""Freeze the recommender for the app (run from the project root; no TensorFlow needed).

    python3 recommender/export_recommender.py

Finds the epochs and blend weights on validation, retrains on all interactions, writes
data/recommender.npz, and checks the saved file scores like the evaluated blend.
"""
import argparse
import json
import os
import time
from datetime import datetime

import numpy as np

from rec_models import (leave_last_out, ItemKNN, MeanPoolRec, Blend, tune_blend_multi,
                        get_scores, metrics_from_scores)
import serve


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default="data")
    ap.add_argument("--out", default=None)
    ap.add_argument("--epochs", type=int, default=40, help="upper limit for the early-stopping search")
    ap.add_argument("--dim", type=int, default=32)
    args = ap.parse_args(argv)
    out = args.out or os.path.join(args.data_dir, "recommender.npz")

    d = np.load(os.path.join(args.data_dir, "rec_data.npz"))
    user_idx, item_idx, ts, feats, asins = d["user_idx"], d["item_idx"], d["ts"], d["feats"], d["asins"]
    n_users, n_items = int(user_idx.max()) + 1, len(asins)
    garment = d["garment"] if "garment" in d.files else np.array([""] * n_items)
    cfg = dict(dim=args.dim, use_id=False, use_visual=True, l2=1e-4, lr_vis=1e-2)

    users, train_hist, val_item, test_item, extra_hist, info = leave_last_out(user_idx, item_idx, ts, n_users)
    fit_hist = train_hist + extra_hist
    val_hist = [np.asarray(h) for h in train_hist]

    def val_ndcg(model):
        return metrics_from_scores(get_scores(model, val_hist), val_item, val_hist)["ndcg"].mean()

    print(f"1/4 finding the number of epochs and the blend weights on validation data "
          f"({len(users)} validation users) ...", flush=True)
    t0 = time.time()
    probe = MeanPoolRec(n_items, feats, seed=0, **cfg)
    score = probe.fit(fit_hist, epochs=args.epochs, val_metric=val_ndcg, verbose=False)
    print(f"    visual model: best validation NDCG@10 {score:.4f} after {probe.best_epoch} epochs ({time.time() - t0:.0f}s)")
    knn_eval = ItemKNN(fit_hist, n_items)
    _, (v, k, w) = tune_blend_multi([knn_eval, probe], val_hist, val_item, val_hist)
    w_knn, w_visual = w
    print(f"    blend: {w_knn:.2f} item-kNN + {w_visual:.2f} visual, k={k} (validation NDCG@10 {v:.4f})")

    print("2/4 retraining on ALL interactions ...", flush=True)
    order = np.argsort(user_idx, kind="stable")
    all_hist = np.split(item_idx[order], np.cumsum(np.bincount(user_idx, minlength=n_users))[:-1])
    final = MeanPoolRec(n_items, feats, seed=0, **cfg)
    final.fit(all_hist, epochs=probe.best_epoch, val_metric=None, verbose=False)
    knn = ItemKNN(all_hist, n_items)

    print("3/4 saving ...", flush=True)
    S = knn.S
    rows, cols = np.nonzero(S)
    indptr = np.zeros(n_items + 1, dtype=np.int64)
    indptr[1:] = np.cumsum(np.bincount(rows, minlength=n_items))
    meta = {"w_knn": w_knn, "w_visual": w_visual, "k": int(k), "max_hist": int(final.max_hist),
            "dim": args.dim, "best_epoch": int(probe.best_epoch), "n_items": n_items,
            "n_interactions": int(len(user_idx)), "created": datetime.now().isoformat(timespec="seconds"),
            "validation_ndcg10_of_blend": round(float(v), 4),
            "note": "visual model + item-kNN, rank-fused; trained on all interactions"}
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    np.savez_compressed(out, emb=final.emb_all(), bias=final.b, knn_indptr=indptr, knn_indices=cols.astype(np.int32),
                        knn_data=S[rows, cols].astype(np.float32), asins=asins, garment=garment,
                        counts=np.bincount(item_idx, minlength=n_items), meta=json.dumps(meta))
    print(f"    saved {out} ({os.path.getsize(out) / 1e6:.1f} MB; item-kNN keeps {len(rows):,} non-zero pairs)")

    print("4/4 checking that the saved file scores exactly like the evaluated blend ...", flush=True)
    rec = serve.Recommender.load(out, None)
    reference = Blend([knn, final], [w_knn, w_visual], k=k)
    rng = np.random.default_rng(0)
    ok_scores = ok_top = 0
    sample = rng.choice(len(all_hist), size=min(150, len(all_hist)), replace=False)
    for u in sample:
        hist = np.asarray(all_hist[u])
        a, b = reference.score(hist), rec.score(hist)
        ok_scores += bool(np.allclose(a, b, atol=1e-12, rtol=0))
        a2, b2 = a.copy(), b.copy()
        a2[hist] = -np.inf
        b2[hist] = -np.inf
        ok_top += bool(np.array_equal(np.argsort(-a2, kind="stable")[:10], np.argsort(-b2, kind="stable")[:10]))
    print(f"    identical scores for {ok_scores}/{len(sample)} users, identical top-10 lists for {ok_top}/{len(sample)}")
    if ok_scores != len(sample) or ok_top != len(sample):
        raise SystemExit("MISMATCH between the saved recommender and the evaluated blend. Send me this output.")
    print("\nDone. Try it:  python3 recommender/serve.py --demo --sheet demo.png")


if __name__ == "__main__":
    main()
