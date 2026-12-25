"""Two clocks of risk.

Clock 1, the regime: a two-state hidden Markov model says how likely a storm is.
Clock 2, the calendar: quarterly results are scheduled, so those days get their
own distribution and are kept out of the regime estimate.
"""
import numpy as np
import pandas as pd
from scipy import stats

import config as C


# ---------- estimation (needs hmmlearn, used by run_analysis.py only) ----------
def fit_hmm(y, k=2, restarts=3):
    from hmmlearn.hmm import GaussianHMM
    x = np.asarray(y).reshape(-1, 1) * 100
    best = None
    for seed in range(restarts):
        m = GaussianHMM(k, covariance_type="diag", n_iter=300, tol=1e-3, random_state=seed, min_covar=1e-7).fit(x)
        ll = m.score(x)
        if best is None or ll > best[0]:
            best = (ll, m)
    ll, m = best
    sd = np.sqrt(m.covars_.ravel()) / 100
    o = np.argsort(sd)                                  # state 0 is always the calm one
    return m.means_.ravel()[o] / 100, sd[o], m.transmat_[np.ix_(o, o)], ll


def bic(y, k):
    return -2 * fit_hmm(y, k)[3] + (k * k - 1 + 2 * k) * np.log(len(y))


def walk_forward(r, planned, aware):
    """Refit every quarter on past data only. One row of parameters per refit."""
    x, e = r.to_numpy(), planned.to_numpy() & aware
    rows = []
    for t0 in range(C.TRAIN, len(x) + 1, C.REFIT):
        mu, sd, A, _ = fit_hmm(x[:t0][~e[:t0]])
        p = np.array([.5, .5])
        for t in range(t0):
            p = p @ A if t else p
            if not e[t]:
                w = p * stats.norm.pdf(x[t], mu, sd)
                p = w / w.sum()
        rows.append((t0, mu[0], mu[1], sd[0], sd[1], A[0, 1], A[1, 0], p[1]))
    return pd.DataFrame(rows, columns=["start", "mu_calm", "mu_storm", "sd_calm", "sd_storm",
                                       "calm_to_storm", "storm_to_calm", "storm_at_start"])


# ---------- daily forecast ----------
def storm_probability(r, planned, params, aware):
    """Chance of a storm tomorrow, known the evening before. Last row: next session."""
    x, e = r.to_numpy(), planned.to_numpy() & aware
    n = len(x)
    out = np.full((n + 1, 5), np.nan)
    par = params.to_numpy()
    for i, (t0, m0, m1, s0, s1, a01, a10, p1) in enumerate(par):
        end = int(par[i + 1][0]) if i + 1 < len(par) else n + 1
        for t in range(int(t0), end):
            prior = p1 * (1 - a10) + (1 - p1) * a01
            out[t] = prior, m0, m1, s0, s1
            if t < n:
                if e[t]:
                    p1 = prior                          # results day: says nothing about the weather
                else:
                    f0 = (1 - prior) * np.exp(-.5 * ((x[t] - m0) / s0) ** 2) / s0
                    f1 = prior * np.exp(-.5 * ((x[t] - m1) / s1) ** 2) / s1
                    p1 = f1 / (f0 + f1)
    idx = r.index.append(pd.DatetimeIndex([r.index[-1] + pd.offsets.BDay()]))
    return pd.DataFrame(out, index=idx, columns=["storm", "m0", "m1", "s0", "s1"])


def mixture_var(d, level, steps=12):
    """VaR and ES of a two-normal mixture. Newton steps from the calm side."""
    a = 1 - level
    z = stats.norm.ppf(a)
    p, m0, m1, s0, s1 = (d[c].to_numpy() for c in ("storm", "m0", "m1", "s0", "s1"))
    x = np.maximum(m0 + z * s0, m1 + z * s1)
    for _ in range(steps):
        z0, z1 = (x - m0) / s0, (x - m1) / s1
        F = (1 - p) * stats.norm.cdf(z0) + p * stats.norm.cdf(z1)
        f = (1 - p) * stats.norm.pdf(z0) / s0 + p * stats.norm.pdf(z1) / s1
        x = x - (F - a) / f
    z0, z1 = (x - m0) / s0, (x - m1) / s1
    tail = (1 - p) * (m0 * stats.norm.cdf(z0) - s0 * stats.norm.pdf(z0)) + p * (m1 * stats.norm.cdf(z1) - s1 * stats.norm.pdf(z1))
    return -x, -tail / a


def results_vol(r, planned):
    """Typical size of a results-day move, from earlier quarters only."""
    sq = (r**2).where(planned)
    v = np.sqrt(sq.expanding().mean()).shift(1).ffill()
    last = np.sqrt((r[planned] ** 2).mean())
    return np.append(v.to_numpy(), last)


def history(r, planned, level, aware):
    x, e = r.to_numpy(), planned.to_numpy()
    n = len(x)
    out = np.full((n + 1, 2), np.nan)
    ordinary, count = x[~e], np.append(0, np.cumsum(~e))
    for t in range(C.TRAIN, n + 1):
        w = ordinary[count[t] - C.WINDOW:count[t]] if aware else x[t - C.WINDOW:t]
        q = np.quantile(w, 1 - level)
        out[t] = -q, -w[w <= q].mean()
    return out.T


def forecasts(r, planned, params, level=C.LEVEL, next_planned=False):
    """One-day VaR and ES for all four models. Every number was known the day before."""
    e = np.append(planned.to_numpy(), next_planned)
    z = stats.norm.ppf(1 - level)
    sv = results_vol(r, planned)
    out = {}
    for name, regime, aware in (("Baseline", 0, 0), ("Calendar only", 0, 1), ("Regime only", 1, 0), ("Two clocks", 1, 1)):
        if regime:
            d = storm_probability(r, planned, params["aware" if aware else "blind"], bool(aware))
            v, s = mixture_var(d, level)
        else:
            v, s = history(r, planned, level, aware)
        if aware:
            v, s = np.where(e, -z * sv, v), np.where(e, sv * stats.norm.pdf(z) / (1 - level), s)
        out[name, "VaR"], out[name, "ES"] = v, s
    idx = r.index.append(pd.DatetimeIndex([r.index[-1] + pd.offsets.BDay()]))
    return pd.DataFrame(out, index=idx).iloc[C.TRAIN:]
