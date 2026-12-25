"""Which forecast is better? Coverage tests and proper scoring rules."""
import numpy as np
import pandas as pd
from scipy import stats

import config as C


def _ll(n0, n1, p):
    return (n0 * np.log(1 - p) if n0 else 0) + (n1 * np.log(p) if n1 else 0)


def kupiec(h, level):
    n, k, p = len(h), int(h.sum()), 1 - level
    return stats.chi2.sf(-2 * (_ll(n - k, k, p) - _ll(n - k, k, k / n if k else .5) if k else n * np.log(1 - p)), 1)


def independence(h):
    a, b = h[:-1].astype(int), h[1:].astype(int)
    n00, n01 = ((a == 0) & (b == 0)).sum(), ((a == 0) & (b == 1)).sum()
    n10, n11 = ((a == 1) & (b == 0)).sum(), ((a == 1) & (b == 1)).sum()
    if n01 + n11 == 0:
        return 1.0
    lr = -2 * (_ll(n00 + n10, n01 + n11, (n01 + n11) / len(a)) - _ll(n00, n01, n01 / (n00 + n01)) - _ll(n10, n11, n11 / max(n10 + n11, 1)))
    return stats.chi2.sf(max(lr, 0), 1)


def quantile_loss(y, var, level):
    """Rewards a limit that is neither too loose nor too tight."""
    return ((1 - level) - (y < -var)) * (y + var)


def fz_loss(y, var, es, level):
    """Fissler-Ziegel loss (FZ0): scores VaR and Expected Shortfall together."""
    return np.where(y < -var, -var - y, 0) / ((1 - level) * es) + var / es + np.log(es) - 1


def diebold_mariano(better, worse, lags=10):
    """One number: is the average loss really lower? Newey-West standard error."""
    d = np.asarray(worse) - np.asarray(better)
    n, u = len(d), d - d.mean()
    v = u @ u / n + 2 * sum((1 - k / (lags + 1)) * (u[k:] @ u[:-k]) / n for k in range(1, lags + 1))
    t = d.mean() / np.sqrt(v / n)
    return t, 2 * stats.norm.sf(abs(t))


def table(r, planned, fc, level=C.LEVEL):
    y = r.reindex(fc.index).dropna()
    e = planned.reindex(y.index).to_numpy()
    base = fz_loss(y, fc["Baseline", "VaR"][y.index], fc["Baseline", "ES"][y.index], level)
    rows = {}
    for m in C.MODELS:
        v, s = fc[m, "VaR"][y.index], fc[m, "ES"][y.index]
        h = (y < -v).to_numpy()
        z = fz_loss(y, v, s, level)
        t, p = diebold_mariano(z, base) if m != "Baseline" else (np.nan, np.nan)
        rows[m] = {"Days": len(y), "Expected": len(y) * (1 - level), "Breaches": int(h.sum()),
                   "On results days": int(h[e].sum()), "Kupiec p": kupiec(h, level), "Clusters p": independence(h),
                   "Average VaR": v.mean(), "Worst overshoot": (-y / v).max(), "Loss on breach / ES": (-y[h]).mean() / s[h].mean(),
                   "Quantile loss, bp": quantile_loss(y, v, level).mean() * 1e4, "FZ loss": z.mean(), "DM t vs baseline": t, "DM p": p}
    return pd.DataFrame(rows).T


def sizing(r, fc, budget=C.BUDGET, cost=0.001, band=0.10):
    """Hold as much as the risk budget allows, never more than 100%.

    Trades only when the target moves by more than `band`. Cash earns nothing.
    """
    y = r.reindex(fc.index).dropna()
    weights, pnl = {}, {}
    for m in C.MODELS:
        target = np.minimum(1, budget / fc[m, "VaR"][y.index].to_numpy())
        w = np.empty(len(y))
        cur = 0
        for i, g in enumerate(target):
            if abs(g - cur) > band or i == 0:
                cur = g
            w[i] = cur
        trade = np.abs(np.diff(w, prepend=0))
        weights[m], pnl[m] = w, w * y.to_numpy() - trade * cost
    avg = weights["Two clocks"].mean()
    weights["Constant size"] = np.full(len(y), avg)
    pnl["Constant size"] = avg * y.to_numpy()
    weights["Fully invested"], pnl["Fully invested"] = np.ones(len(y)), y.to_numpy()
    W, P = pd.DataFrame(weights, index=y.index), pd.DataFrame(pnl, index=y.index)
    wealth = (1 + P).cumprod()
    s = pd.DataFrame({
        "Average position": W.mean(), "Annual return": wealth.iloc[-1] ** (252 / len(y)) - 1,
        "Annual volatility": P.std() * np.sqrt(252), "Worst day": P.min(),
        "Largest fall": (wealth / wealth.cummax() - 1).min(),
        "Days over budget": (P < -budget).sum(), "Trades": (W.diff().abs() > 0).sum()})
    return W, P, s
