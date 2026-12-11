"""Models and metrics for the recommender (numpy; scipy only for ranking ties).

Baselines: Random, Popularity, ItemKNN (co-occurrence), ContentCosine (visual similarity).
MeanPoolRec is FISM-style: a user is the average of the embeddings of the items they like, so a
new visitor who picks three items can be served without retraining. Every model exposes
score(history) -> one score per item.
"""
import numpy as np


# ---------------------------------------------------------------- splitting
def leave_last_out(user_idx, item_idx, ts, n_users, seed=0, min_items=3):
    """Per user, ordered by time: last item = test, second last = validation, rest = train.

    Ties (Amazon timestamps are per day) are broken randomly but reproducibly. Users with fewer
    than min_items are returned separately as training-only history, never evaluated."""
    rng = np.random.default_rng(seed)
    order = np.lexsort((rng.random(len(user_idx)), ts, user_idx))   # user, then time, then random
    u, i, t_sorted = user_idx[order], item_idx[order], ts[order]
    starts = np.searchsorted(u, np.arange(n_users))
    ends = np.searchsorted(u, np.arange(n_users), side="right")
    users, train, val, test, extra = [], [], [], [], []
    val_ts, test_ts = [], []
    for uid in range(n_users):
        items = i[starts[uid]:ends[uid]]
        if len(items) < min_items:
            if len(items) >= 2:
                extra.append(items)          # too short to evaluate on, but still useful for training
            continue
        users.append(uid)
        train.append(items[:-2])
        val.append(items[-2])
        test.append(items[-1])
        tt = t_sorted[starts[uid]:ends[uid]]
        val_ts.append(tt[-2])
        test_ts.append(tt[-1])
    info = {"val_ts": np.array(val_ts), "test_ts": np.array(test_ts)}
    return np.array(users), train, np.array(val), np.array(test), extra, info


# ---------------------------------------------------------------- baselines
class Random:
    def __init__(self, n_items, seed=0):
        self.n, self.rng = n_items, np.random.default_rng(seed)

    def score(self, hist):
        return self.rng.random(self.n)


class Popularity:
    def __init__(self, train_hist, n_items):
        self.c = np.bincount(np.concatenate(train_hist), minlength=n_items).astype(float)

    def score(self, hist):
        return self.c


class ItemKNN:
    """Items that are liked by the same users are similar (cosine on co-occurrence)."""
    def __init__(self, train_hist, n_items, shrink=10.0):
        R = np.zeros((len(train_hist), n_items), dtype=np.float32)
        for u, h in enumerate(train_hist):
            R[u, h] = 1.0
        C = R.T @ R
        norm = np.sqrt(np.diag(C))
        self.S = C / (np.outer(norm, norm) + shrink)
        np.fill_diagonal(self.S, 0.0)

    def score(self, hist):
        return self.S[hist].sum(0) if len(hist) else np.zeros(self.S.shape[0])


class ContentCosine:
    """Recommend items that LOOK like what the user liked (no learning)."""
    def __init__(self, feats):
        F = feats - feats.mean(0)
        self.F = F / (np.linalg.norm(F, axis=1, keepdims=True) + 1e-9)

    def score(self, hist):
        if len(hist) == 0:
            return np.zeros(len(self.F))
        return self.F @ self.F[hist].mean(0)


# ---------------------------------------------------------------- main model
class Adam:
    def __init__(self, shape, lr, b1=0.9, b2=0.999, eps=1e-8):
        self.m, self.v, self.t = np.zeros(shape), np.zeros(shape), 0
        self.lr, self.b1, self.b2, self.eps = lr, b1, b2, eps

    def step(self, param, grad):
        self.t += 1
        self.m = self.b1 * self.m + (1 - self.b1) * grad
        self.v = self.b2 * self.v + (1 - self.b2) * grad ** 2
        mhat, vhat = self.m / (1 - self.b1 ** self.t), self.v / (1 - self.b2 ** self.t)
        param -= self.lr * mhat / (np.sqrt(vhat) + self.eps)


class MeanPoolRec:
    def __init__(self, n_items, feats=None, dim=32, use_id=True, use_visual=True,
                 l2=1e-4, lr=1e-2, lr_vis=None, max_hist=30, seed=0):
        assert use_id or use_visual
        self.n, self.dim, self.use_id, self.use_visual = n_items, dim, use_id, use_visual
        self.l2, self.lr, self.max_hist = l2, lr, max_hist
        self.lr_vis = lr if lr_vis is None else lr_vis
        self.rng = np.random.default_rng(seed)
        self.E = self.rng.normal(0, 0.1, (n_items, dim)) if use_id else None
        self.b = np.zeros(n_items)
        if use_visual:
            F = np.asarray(feats, dtype=np.float64)
            F = F - F.mean(0)
            F = F / (np.linalg.norm(F, axis=1).mean() + 1e-9)   # average item has unit length
            self.F = F
            self.A = self.rng.normal(0, 0.1, (dim, F.shape[1]))
        else:
            self.F = self.A = None

    # ---- embeddings and scoring
    def emb_all(self):
        e = np.zeros((self.n, self.dim))
        if self.use_id:
            e += self.E
        if self.use_visual:
            e += self.F @ self.A.T
        return e

    def user_vec(self, hist, emb):
        hist = np.asarray(hist)[-self.max_hist:]
        return emb[hist].mean(0) if len(hist) else np.zeros(self.dim)

    def score(self, hist, emb=None):
        emb = self.emb_all() if emb is None else emb
        return emb @ self.user_vec(hist, emb) + self.b

    def score_many(self, hists):
        emb = self.emb_all()
        U = np.stack([self.user_vec(h, emb) for h in hists])
        return U @ emb.T + self.b

    # ---- training
    def loss_and_grads(self, H, M, pos, neg):
        """BPR loss on one batch and its exact gradients. H: (B,L) history items (padded),
        M: (B,L) 1/0 mask, pos/neg: (B,) liked item and a random item."""
        B = len(pos)
        Eall = self.emb_all()
        cnt = np.maximum(M.sum(1), 1.0)
        p = (Eall[H] * M[..., None]).sum(1) / cnt[:, None]               # user vectors (B,d)
        ei, ej = Eall[pos], Eall[neg]
        x = ((ei - ej) * p).sum(1) + self.b[pos] - self.b[neg]
        loss = np.mean(np.logaddexp(0.0, -x))
        g = -0.5 * (1.0 - np.tanh(x / 2.0)) / B                            # d loss / d x = -sigmoid(-x), overflow-safe
        G = np.zeros_like(Eall)                                           # gradient w.r.t. item embeddings
        np.add.at(G, pos, g[:, None] * p)
        np.add.at(G, neg, -g[:, None] * p)
        gh = (g[:, None] * (ei - ej) / cnt[:, None])[:, None, :] * M[..., None]
        np.add.at(G, H.reshape(-1), gh.reshape(-1, self.dim))
        gb = np.zeros_like(self.b)
        np.add.at(gb, pos, g)
        np.add.at(gb, neg, -g)
        grads, reg = {"b": gb}, 0.0
        if self.use_id:
            grads["E"] = G + self.l2 * self.E
            reg += 0.5 * self.l2 * np.sum(self.E ** 2)
        if self.use_visual:
            grads["A"] = G.T @ self.F + self.l2 * self.A
            reg += 0.5 * self.l2 * np.sum(self.A ** 2)
        return loss + reg, grads

    def _examples(self, train_hist):
        L = self.max_hist
        us, ps, hs, ms = [], [], [], []
        for u, h in enumerate(train_hist):
            h = np.asarray(h)
            if len(h) < 2:
                continue
            for t in range(len(h)):
                rest = np.delete(h, t)[-L:]
                row = np.zeros(L, dtype=np.int64)
                mask = np.zeros(L)
                row[:len(rest)], mask[:len(rest)] = rest, 1.0
                us.append(u); ps.append(h[t]); hs.append(row); ms.append(mask)
        return np.array(us), np.array(ps), np.array(hs), np.array(ms)

    def fit(self, train_hist, epochs=40, batch=512, val_metric=None, patience=5, verbose=True, seed=0):
        """val_metric(model) -> a number to maximise (e.g. validation NDCG@10); training stops when it
        stops improving and the best weights are restored."""
        rng = np.random.default_rng(seed)
        us, ps, hs, ms = self._examples(train_hist)
        keys = np.sort(np.concatenate([np.full(len(h), u) * self.n + np.asarray(h)
                                       for u, h in enumerate(train_hist)]))
        opt = {"b": Adam(self.b.shape, self.lr)}
        if self.use_id:
            opt["E"] = Adam(self.E.shape, self.lr)
        if self.use_visual:
            opt["A"] = Adam(self.A.shape, self.lr_vis)
        best, best_state, bad, best_ep = -np.inf, None, 0, epochs
        for ep in range(epochs):
            order = rng.permutation(len(us))
            tot = 0.0
            for s in range(0, len(order), batch):
                ix = order[s:s + batch]
                neg = rng.integers(0, self.n, len(ix))
                for _ in range(2):                                     # re-draw negatives the user already has
                    clash = np.isin(us[ix] * self.n + neg, keys)
                    if not clash.any():
                        break
                    neg[clash] = rng.integers(0, self.n, int(clash.sum()))
                loss, grads = self.loss_and_grads(hs[ix], ms[ix], ps[ix], neg)
                tot += loss * len(ix)
                opt["b"].step(self.b, grads["b"])
                if self.use_id:
                    opt["E"].step(self.E, grads["E"])
                if self.use_visual:
                    opt["A"].step(self.A, grads["A"])
            msg = f"  epoch {ep + 1:>2}: loss {tot / len(us):.4f}"
            if val_metric is not None:
                m = val_metric(self)
                msg += f"   validation {m:.4f}"
                if m > best:
                    best, bad, best_ep = m, 0, ep + 1
                    best_state = {k: getattr(self, k).copy() for k in ("E", "A", "b") if getattr(self, k) is not None}
                else:
                    bad += 1
            if verbose:
                print(msg, flush=True)
            if val_metric is not None and bad >= patience:
                break
        if best_state is not None:
            for k, v in best_state.items():
                setattr(self, k, v)
        self.best_epoch = best_ep
        return best


# ---------------------------------------------------------------- metrics
def get_scores(model, hists):
    """(n_users, n_items) matrix of scores."""
    if hasattr(model, "score_many"):
        return model.score_many(hists)
    return np.stack([model.score(h) for h in hists])


def metrics_from_scores(S, targets, exclude, K=10, types=None):
    """For each user rank the items they have not interacted with; see where the held-out item lands.
    With types (one label per item), only items of the SAME type as the held-out item are ranked
    (what an app does when it shows a list of shirts and a separate list of pants)."""
    hr, ndcg, mrr, auc = [], [], [], []
    for s, t, ex in zip(S, targets, exclude):
        s = np.asarray(s, dtype=float).copy()
        st = s[t]
        if types is not None:
            s[types != types[t]] = -np.inf
        s[ex] = -np.inf
        n_cand = int(np.isfinite(s).sum())
        rank = 1.0 + (s > st).sum() + 0.5 * ((s == st).sum() - 1)     # ties count half
        hr.append(rank <= K)
        ndcg.append(1.0 / np.log2(rank + 1) if rank <= K else 0.0)
        mrr.append(1.0 / rank)
        auc.append(1.0 - (rank - 1.0) / max(n_cand - 1, 1))
    return {"hr": np.array(hr, float), "ndcg": np.array(ndcg), "mrr": np.array(mrr), "auc": np.array(auc)}


def rank_metrics(model, hists, targets, exclude, K=10, types=None):
    return metrics_from_scores(get_scores(model, hists), targets, exclude, K, types)


def mean_ci(x, n_boot=2000, seed=0):
    """Mean and 95% bootstrap interval over users."""
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(x), (n_boot, len(x)))
    lo, hi = np.percentile(x[idx].mean(1), [2.5, 97.5])
    return x.mean(), lo, hi


# ---------------------------------------------------------------- blending
class Blend:
    """Reciprocal-rank fusion: every model ranks all items, each item scores sum_m w_m / (k + rank_m).
    Ties (e.g. item-kNN giving 0 to everything) share an average rank, so a model with no opinion
    simply does not influence the order."""
    def __init__(self, models, weights, k=60):
        self.models, self.weights, self.k = models, weights, k

    def score_many(self, hists):
        from scipy.stats import rankdata
        total = 0.0
        for model, w in zip(self.models, self.weights):
            if w == 0:
                continue
            total = total + w / (self.k + rankdata(-get_scores(model, hists), axis=1, method="average").astype(np.float64))
        return total

    def score(self, hist):
        return self.score_many([hist])[0]


def tune_blend(a, b, hists, targets, exclude, ks=(10, 60), ws=(0.0, 0.25, 0.5, 0.75, 1.0)):
    """Pick the weight on model b (and the rank constant k) that maximises validation NDCG@10."""
    from scipy.stats import rankdata
    Ra = rankdata(-get_scores(a, hists), axis=1, method="average").astype(np.float64)
    Rb = rankdata(-get_scores(b, hists), axis=1, method="average").astype(np.float64)
    table, best = [], None
    for k in ks:
        for w in ws:
            v = metrics_from_scores((1 - w) / (k + Ra) + w / (k + Rb), targets, exclude)["ndcg"].mean()
            table.append((k, w, v))
            if best is None or v > best[0]:
                best = (v, k, w)
    return Blend([a, b], [1 - best[2], best[2]], k=best[1]), best, table


def tune_blend_multi(models, hists, targets, exclude, ks=(10, 60), step=0.25):
    """Grid-search blend weights (non-negative, summing to 1, in steps of `step`) and the rank
    constant k on VALIDATION data. Returns (Blend, (validation NDCG@10, k, weights))."""
    import itertools
    from scipy.stats import rankdata
    R = [rankdata(-get_scores(mod, hists), axis=1, method="average").astype(np.float64) for mod in models]
    units = int(round(1 / step))
    best = None
    for k in ks:
        for combo in itertools.product(range(units + 1), repeat=len(models)):
            if sum(combo) != units:
                continue
            w = [c * step for c in combo]
            S = sum(wi / (k + Ri) for wi, Ri in zip(w, R) if wi > 0)
            v = metrics_from_scores(S, targets, exclude)["ndcg"].mean()
            if best is None or v > best[0]:
                best = (v, k, w)
    return Blend(models, best[2], k=best[1]), best
