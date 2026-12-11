"""Train and evaluate the recommender against baselines (run from the project root).

    python3 recommender/rec_eval.py --selftest     # synthetic smoke test
    python3 recommender/rec_eval.py                # real data
    python3 recommender/rec_eval.py --tune         # also tune regularization on validation

Leave-last-out split; ranks every unseen item; reports HR/NDCG/MRR/AUC with bootstrap intervals.
"""
import argparse
import csv
import os
import time

import numpy as np

from rec_models import (leave_last_out, Random, Popularity, ItemKNN, ContentCosine, MeanPoolRec,
                        tune_blend, tune_blend_multi, get_scores, metrics_from_scores, mean_ci)

KNN, POP, CONTENT = "item-kNN (co-occurrence)", "popularity", "content (visual similarity)"
FISM, VISUAL, HYBRID, BLEND = "FISM (ids only)", "visual only", "hybrid (ids + visual)", "blend (item-kNN + hybrid)"
SHORT = {POP: "pop", KNN: "kNN", CONTENT: "content", FISM: "FISM", VISUAL: "visual", HYBRID: "hybrid", BLEND: "blend"}


def make_synthetic(n_users=1500, n_items=800, n_latent=8, fdim=1280, seed=0):
    """Fake data with a planted structure: items have hidden 'style' vectors that images reflect
    (with noise); users like items whose style matches their taste. Only for checking the code."""
    rng = np.random.default_rng(seed)
    z = rng.normal(size=(n_items, n_latent))
    feats = np.abs(z @ rng.normal(size=(n_latent, fdim)) + rng.normal(0, 3.0, (n_items, fdim)))
    pop = rng.normal(size=n_items)
    taste = rng.normal(size=(n_users, n_latent))
    u_idx, i_idx = [], []
    for u in range(n_users):
        logits = 1.5 * (z @ taste[u]) / np.sqrt(n_latent) + 0.5 * pop
        p = np.exp(logits - logits.max()); p /= p.sum()
        k = 5 + rng.poisson(10)
        items = rng.choice(n_items, size=min(k, n_items), replace=False, p=p)
        u_idx += [u] * len(items); i_idx += list(items)
    u_idx, i_idx = np.array(u_idx), np.array(i_idx)
    return u_idx, i_idx, rng.integers(0, 10_000, len(u_idx)), feats


def evaluate(models, hists, targets, types):
    """Per-user metrics for every model; also within-type metrics when item types are known."""
    out, out_type = {}, {}
    for name, m in models.items():
        S = get_scores(m, hists)
        out[name] = metrics_from_scores(S, targets, hists)
        if types is not None:
            out_type[name] = metrics_from_scores(S, targets, hists, types=types)
        del S
    return out, out_type


def diff_ci(a, b, n_boot=2000, seed=0):
    """Mean difference a - b over users, with a 95% bootstrap interval (paired: same users)."""
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(a), (n_boot, len(a)))
    lo, hi = np.percentile((a[idx] - b[idx]).mean(1), [2.5, 97.5])
    return float(np.mean(a - b)), float(lo), float(hi)


def knn_has_signal(knn, hist):
    """Does item-kNN know any co-occurrence partner (other than the user's own items) for this history?"""
    s = knn.score(hist).copy()
    s[np.asarray(hist)] = 0.0                        # items the user already has are never recommended back
    return bool(s.max() > 0)


def strata_table(title, groups, test, names):
    print(f"\n{title}")
    print(f"{'group':<54}{'users':>6}" + "".join(f"{SHORT[n]:>9}" for n in names))
    for label, mask in groups:
        if mask.sum() == 0:
            continue
        print(f"{label:<54}{int(mask.sum()):>6}" + "".join(f"{test[n]['hr'][mask].mean():>9.3f}" for n in names))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/rec_data.npz")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--tune", action="store_true", help="try several regularization strengths on validation")
    ap.add_argument("--ablation", action="store_true",
                    help="also test which parts of the blend matter (adds a few minutes)")
    ap.add_argument("--dim", type=int, default=32)
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--out", default="data/rec_results.csv")
    ap.add_argument("--seed", type=int, default=0,
                    help="changes how same-day ties are split into validation/test and the models' initialisation; "
                         "use it to check that a result is not a fluke of one split")
    args = ap.parse_args(argv)

    if args.seed and args.out == "data/rec_results.csv":
        args.out = f"data/rec_results_seed{args.seed}.csv"
    types = None
    if args.selftest:
        print("SELFTEST: synthetic data with a planted structure. This only checks that the code works;\n"
              "it says nothing about real recommendations.\n")
        user_idx, item_idx, ts, feats = make_synthetic()
        args.out = os.devnull
    else:
        d = np.load(args.data)
        user_idx, item_idx, ts, feats = d["user_idx"], d["item_idx"], d["ts"], d["feats"]
        if "garment" in d.files and set(d["garment"]) <= {"upper", "lower"}:
            types = d["garment"]
    n_users, n_items = int(user_idx.max()) + 1, int(item_idx.max()) + 1
    users, train_hist, val_item, test_item, extra_hist, info = leave_last_out(user_idx, item_idx, ts, n_users, seed=args.seed)
    fit_hist = train_hist + extra_hist                  # everything the models may learn from
    val_hist = [np.asarray(h) for h in train_hist]
    test_hist = [np.append(h, v) for h, v in zip(train_hist, val_item)]
    print(f"{len(users)} users to evaluate on (3+ interactions) plus {len(extra_hist)} shorter-history users used only "
          f"for training; {n_items} items, {len(user_idx)} interactions")

    def val_ndcg(model):
        return metrics_from_scores(get_scores(model, val_hist), val_item, val_hist)["ndcg"].mean()

    models = {"random": Random(n_items, seed=args.seed), POP: Popularity(fit_hist, n_items),
              KNN: ItemKNN(fit_hist, n_items), CONTENT: ContentCosine(feats)}
    # defaults found by tuning on validation with synthetic data (the visual projection needs a bigger
    # step when it is the only source of information, a smaller one next to the id embeddings)
    variants = [(FISM, dict(use_id=True, use_visual=False), [None]),
                (VISUAL, dict(use_id=False, use_visual=True), [1e-2]),
                (HYBRID, dict(use_id=True, use_visual=True), [1e-3])]
    for name, cfg, lrv_default in variants:
        l2_grid = [1e-5, 1e-4] if args.tune else [1e-4]
        lrv_grid = ([1e-3, 1e-2] if cfg["use_visual"] else [None]) if args.tune else lrv_default
        best = (-np.inf, None, None, None)
        for l2 in l2_grid:
            for lrv in lrv_grid:
                t0 = time.time()
                m = MeanPoolRec(n_items, feats, dim=args.dim, l2=l2, lr_vis=lrv, seed=args.seed, **cfg)
                print(f"training {name}, l2={l2}, lr_vis={lrv} ...", flush=True)
                score = m.fit(fit_hist, epochs=args.epochs, val_metric=val_ndcg, verbose=False, seed=args.seed)
                print(f"   best validation NDCG@10 {score:.4f}  ({time.time() - t0:.0f}s)", flush=True)
                if score > best[0]:
                    best = (score, l2, lrv, m)
        models[name] = best[3]
        if args.tune:
            print(f"   -> chosen for {name}: l2={best[1]}, lr_vis={best[2]}")

    print("tuning the blend of item-kNN and the hybrid model on validation data ...", flush=True)
    blend, (v, k, w), _ = tune_blend(models[KNN], models[HYBRID], val_hist, val_item, val_hist)
    print(f"   chosen: weight {w:.2f} on the hybrid model (rest on item-kNN), k={k}  (validation NDCG@10 {v:.4f})")
    models[BLEND] = blend

    test, test_type = evaluate(models, test_hist, test_item, types)

    print("\nTEST set (each user's most recent item, ranked among all items they have not interacted with)")
    print(f"{'model':<30}{'HR@10':>20}{'NDCG@10':>20}{'MRR':>9}{'AUC':>8}")
    rows = []
    for name, r in test.items():
        h, hl, hh = mean_ci(r["hr"]); n, nl, nh = mean_ci(r["ndcg"])
        print(f"{name:<30}{h:>9.3f} ({hl:.3f}-{hh:.3f}){n:>9.3f} ({nl:.3f}-{nh:.3f}){r['mrr'].mean():>9.3f}{r['auc'].mean():>8.3f}")
        rows.append([name, h, hl, hh, n, nl, nh, r["mrr"].mean(), r["auc"].mean()])

    hist_len = np.array([len(h) for h in test_hist])
    print(f"\nHR@10 when the user's history is cut to the last k items (average history at test time: "
          f"{hist_len.mean():.1f} items; users with 3 interactions have only 2, so the larger k columns barely differ)")
    ks = [1, 3, 5, 10]
    print(f"{'model':<30}" + "".join(f"{'last ' + str(k):>10}" for k in ks) + f"{'all':>10}")
    for name, m in models.items():
        cells = []
        for k in ks:
            hk = [np.asarray(h)[-k:] for h in test_hist]
            cells.append(metrics_from_scores(get_scores(m, hk), test_item, test_hist)["hr"].mean())
        cells.append(test[name]["hr"].mean())
        print(f"{name:<30}" + "".join(f"{c:>10.3f}" for c in cells))

    best_base = max([POP, KNN, CONTENT], key=lambda n: test[n]["ndcg"].mean())
    print()
    for name in (FISM, VISUAL, HYBRID, BLEND):
        a, b = test[name]["ndcg"], test[best_base]["ndcg"]
        rng = np.random.default_rng(0)
        idx = rng.integers(0, len(a), (2000, len(a)))
        lo, hi = np.percentile((a[idx] - b[idx]).mean(1), [2.5, 97.5])
        verdict = "clearly better" if lo > 0 else ("clearly worse" if hi < 0 else "not clearly different")
        print(f"{name} vs best baseline ({best_base}): NDCG@10 difference {np.mean(a - b):+.4f} "
              f"(95% interval {lo:+.4f} to {hi:+.4f}) -> {verdict}")

    # ---- where does each model work? ----
    shown = [POP, KNN, CONTENT, FISM, VISUAL, HYBRID, BLEND]
    counts = np.bincount(np.concatenate(fit_hist), minlength=n_items)
    tp = counts[test_item]
    knn_signal = np.array([knn_has_signal(models[KNN], h) for h in test_hist])
    same_day = info["test_ts"] == info["val_ts"]
    groups = [("test item never seen in training", tp == 0),
              ("test item seen 1-2 times in training", (tp >= 1) & (tp <= 2)),
              ("test item seen 3-5 times in training", (tp >= 3) & (tp <= 5)),
              ("test item seen 6+ times in training", tp >= 6),
              ("item-kNN has a co-occurrence signal for the user", knn_signal),
              ("item-kNN has NO signal (every score 0)", ~knn_signal),
              ("test item reviewed the same day as the previous one", same_day),
              ("test item reviewed on a later day", ~same_day)]
    if types is not None:
        tt = types[test_item]
        groups += [("test item is an upper-body garment", tt == "upper"),
                   ("test item is a lower-body garment", tt == "lower")]
    strata_table("WHERE EACH MODEL WORKS: HR@10 within groups of test users (ranking all items)", groups, test, shown)

    if types is not None:
        tt = types[test_item]
        print("\nRANKING ONLY WITHIN THE SAME GARMENT TYPE (the app shows a list of shirts and a list of pants)")
        print(f"{'model':<30}{'all: HR@10':>11}{'NDCG@10':>9}{'upper tests':>13}{'lower tests':>13}")
        for name, r in test_type.items():
            print(f"{name:<30}{r['hr'].mean():>11.3f}{r['ndcg'].mean():>9.3f}"
                  f"{r['hr'][tt == 'upper'].mean():>13.3f}{r['hr'][tt == 'lower'].mean():>13.3f}")

    if args.ablation:
        print("\nABLATION: which parts of the blend matter? (every blend's weights are chosen on validation data only)")
        combos = [("item-kNN + content similarity (no learning)", [KNN, CONTENT]),
                  ("item-kNN + FISM (ids only)", [KNN, FISM]),
                  ("item-kNN + visual only", [KNN, VISUAL]),
                  ("item-kNN + hybrid (the blend above)", None),
                  ("item-kNN + hybrid + content similarity", [KNN, HYBRID, CONTENT])]
        print(f"{'combination':<44}{'weights':<22}{'HR@10':>8}{'NDCG@10':>9}   NDCG@10 vs item-kNN alone (95% interval)")
        res = {}
        for label, parts in combos:
            if parts is None:
                r, wtxt = test[BLEND], "(see above)"
            else:
                bl, (_, kk, ws) = tune_blend_multi([models[p] for p in parts], val_hist, val_item, val_hist)
                r = metrics_from_scores(get_scores(bl, test_hist), test_item, test_hist)
                wtxt = "/".join(f"{x:.2f}" for x in ws) + f" k={kk}"
            res[label] = r
            d, lo, hi = diff_ci(r["ndcg"], test[KNN]["ndcg"])
            print(f"{label:<44}{wtxt:<22}{r['hr'].mean():>8.3f}{r['ndcg'].mean():>9.3f}   {d:+.4f} ({lo:+.4f} to {hi:+.4f})")
        main_blend, plain = res["item-kNN + hybrid (the blend above)"], res["item-kNN + content similarity (no learning)"]
        d, lo, hi = diff_ci(main_blend["ndcg"], plain["ndcg"])
        print(f"\nDoes the LEARNED hybrid add anything beyond plain image similarity? "
              f"kNN+hybrid minus kNN+content: NDCG@10 {d:+.4f} (95% interval {lo:+.4f} to {hi:+.4f})")
        three = res["item-kNN + hybrid + content similarity"]
        d, lo, hi = diff_ci(three["ndcg"], main_blend["ndcg"])
        print(f"Does adding content similarity to kNN+hybrid help? 3-way minus kNN+hybrid: NDCG@10 {d:+.4f} "
              f"(95% interval {lo:+.4f} to {hi:+.4f})")

    if args.out != os.devnull:
        os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
        with open(args.out, "w", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["model", "hr10", "hr10_lo", "hr10_hi", "ndcg10", "ndcg10_lo", "ndcg10_hi", "mrr", "auc"])
            w.writerows(rows)
        print(f"\nSaved {args.out}")


if __name__ == "__main__":
    main()
