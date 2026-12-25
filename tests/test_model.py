import numpy as np
import pandas as pd
import pytest
from scipy import stats

import config as C
from src import data, model, score


@pytest.fixture(scope="module")
def d():
    px, r, planned = data.load()
    p = {k: pd.read_csv(C.OUT / f"params_{k}.csv") for k in ("aware", "blind")}
    return px, r, planned, p


def test_solver_hits_the_exact_tail(d):
    _, r, planned, p = d
    w = model.storm_probability(r, planned, p["aware"], True).iloc[C.TRAIN:]
    v, _ = model.mixture_var(w, .99)
    F = (1 - w.storm) * stats.norm.cdf((-v - w.m0) / w.s0) + w.storm * stats.norm.cdf((-v - w.m1) / w.s1)
    assert np.allclose(F, .01, atol=1e-12)


def test_mixture_shortfall_against_simulation():
    row = pd.DataFrame({"storm": [.3], "m0": [.001], "m1": [-.002], "s0": [.01], "s1": [.04]})
    v, s = model.mixture_var(row, .99)
    rng = np.random.default_rng(0)
    storm = rng.random(2_000_000) < .3
    x = np.where(storm, rng.normal(-.002, .04, storm.size), rng.normal(.001, .01, storm.size))
    assert v[0] == pytest.approx(-np.quantile(x, .01), rel=.01)
    assert s[0] == pytest.approx(-x[x < -v[0]].mean(), rel=.01)


def test_no_look_ahead(d):
    """Changing the last return must not change any forecast made before it."""
    _, r, planned, p = d
    r2 = r.copy(); r2.iloc[-1] = -.4
    a, b = model.forecasts(r, planned, p), model.forecasts(r2, planned, p)
    pd.testing.assert_frame_equal(a.iloc[:-1], b.iloc[:-1])
    assert not np.allclose(a.iloc[-1], b.iloc[-1])


def test_shortfall_exceeds_var(d):
    _, r, planned, p = d
    fc = model.forecasts(r, planned, p)
    for m in C.MODELS:
        assert (fc[m, "ES"] >= fc[m, "VaR"]).all()


def test_true_forecast_wins_the_score():
    y = np.random.default_rng(1).normal(0, .02, 200_000)
    z = stats.norm.ppf(.99); e = stats.norm.pdf(z) / .01
    good = score.fz_loss(y, .02 * z, .02 * e, .99).mean()
    for k in (.7, .85, 1.2, 1.5):
        assert good < score.fz_loss(y, .02 * z * k, .02 * e * k, .99).mean()


def test_kupiec_known_value():
    h = np.r_[np.ones(8, bool), np.zeros(242, bool)]          # textbook case: LR = 7.73
    assert score.kupiec(h, .99) == pytest.approx(stats.chi2.sf(7.7336, 1), abs=2e-4)


def test_results_days(d):
    _, r, planned, _ = d
    assert planned.sum() == 68                                 # January 2010 to October 2026
    per_year = planned.groupby(planned.index.year).sum()
    assert (per_year == 4).all()
    assert planned[pd.Timestamp("2026-10-28")] and not planned[pd.Timestamp("2023-01-12")]


def test_workbook_matches_python():
    wb = pytest.importorskip("openpyxl").load_workbook(C.BOOK, data_only=True)
    checks = [x for x in wb["Checks"].iter_rows(min_row=8, max_row=38, min_col=6, max_col=6, values_only=True)]
    assert len(checks) == 31 and all(c[0] == "✓ match" for c in checks)
