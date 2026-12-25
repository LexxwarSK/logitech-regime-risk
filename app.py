"""Two Clocks of Risk: Logitech. Run: streamlit run app.py"""
import numpy as np
import pandas as pd
import streamlit as st

import config as C
from src import charts as ch, data, model, score

st.set_page_config("Two Clocks of Risk: Logitech", "🕰️", layout="wide")
st.markdown("""<style>
.block-container{max-width:1240px;padding-top:4.5rem}
h1{font-size:2.2rem!important;letter-spacing:-.02em}h3{font-size:1.2rem!important}
.lede{color:#667085;font-size:1.08rem;margin:-.4rem 0 1.2rem;max-width:62ch}
.clocks{display:flex;gap:12px}.clocks figure{flex:1;margin:0;text-align:center}
.clocks svg{width:100%;max-width:240px}.clocks figcaption{font-weight:600;color:#1c2333}
.clocks text{text-anchor:middle;font-family:'IBM Plex Sans',Arial;fill:#1c2333}
.clocks .big{font-size:25px;font-weight:700}.clocks .mid{font-size:18px;font-weight:600}.clocks .sm{font-size:12.5px;fill:#667085}
.grid{display:grid;grid-template-columns:110px 1fr 1fr;gap:10px;align-items:stretch}
.grid .h{color:#667085;font-size:.92rem;align-self:center}.grid .c{text-align:center}
.tile{border:1px solid #e6e9ef;border-radius:8px;padding:16px 18px}
.tile b{font-size:1.9rem;color:#1c2333}.tile .n{font-weight:600;color:#1c2333}.tile .s{color:#667085;font-size:.92rem}
.tile.win{border:2px solid #00897b;background:#f1faf8}
.ok{color:#0a7d33;font-weight:600}.no{color:#b3261e;font-weight:600}
.verdict{margin-top:14px;border-radius:8px;background:#f3f5f8;padding:14px 18px;color:#1c2333}
@media(max-width:1000px){[data-testid=stHorizontalBlock]{flex-wrap:wrap}[data-testid=stColumn]{min-width:100%}}
@media(max-width:640px){.grid{grid-template-columns:1fr}.grid .h{display:none}}
</style>""", unsafe_allow_html=True)


@st.cache_data
def base():
    px, r, planned = data.load()
    p = {k: pd.read_csv(C.OUT / f"params_{k}.csv") for k in ("aware", "blind")}
    return px, r, planned, p, model.storm_probability(r, planned, p["aware"], True), model.results_vol(r, planned), data.events(r, planned)


@st.cache_data(show_spinner="Forecasting 3,267 days")
def forecast(level):
    _, r, planned, p, *_ = base()
    return model.forecasts(r, planned, p, level)


px, r, planned, params, weather, sv, ev = base()
show = lambda f: st.plotly_chart(f, width="stretch", theme=None, config={"displayModeBar": False})
days = r.index[C.TRAIN:]
qdays = r.index[planned]


def time_machine():
    st.title("Step back to any evening")
    st.markdown("<p class=lede>See what the model knew before the market opened, then reveal what Logitech did. Every forecast uses only earlier data.</p>", unsafe_allow_html=True)
    st.session_state.setdefault("day", pd.Timestamp("2023-07-25").date())

    def go(d):
        st.session_state.day = pd.Timestamp(d).date()

    jump = ev[ev.date.isin(days)]
    names = {f"{d:%d %b %Y}: {l}": d for d, l in zip(jump.date, jump.label)}
    a, b, c, d = st.columns([1.2, 2.2, 1, 1], vertical_alignment="bottom")
    a.date_input("Trading day", min_value=days[0].date(), max_value=days[-1].date(), key="day")
    pick = b.selectbox("Famous days", list(names), index=None, placeholder="Choose a big move", key="famous",
                       on_change=lambda: st.session_state.famous and go(names[st.session_state.famous]))
    c.button("Next results day", width="stretch", on_click=lambda: go(next((q for q in qdays if q > pd.Timestamp(st.session_state.day)), qdays[qdays >= days[0]][0])))
    d.button("Random day", width="stretch", on_click=lambda: go(np.random.default_rng().choice(days)))

    day = days[min(days.searchsorted(pd.Timestamp(st.session_state.day)), len(days) - 1)]
    if day.date() != st.session_state.day:
        st.caption(f"The exchange was closed that day. Showing {day:%d %B %Y}.")
    i = r.index.get_loc(day)
    row, res = weather.loc[day], bool(planned[day])
    ahead = [k for k in range(i, len(r)) if planned.iloc[k]]
    lim = forecast(C.LEVEL).loc[day].xs("VaR", level=1)[C.MODELS]
    reveal = st.toggle("Reveal the day", value=False)
    left, right = st.columns([2, 3])
    with left:
        st.subheader(f"Evening before {day:%d %B %Y}")
        st.markdown(ch.clocks(row.storm, ahead[0] - i if ahead else None, res), unsafe_allow_html=True)
        st.markdown(f"<div class=verdict>On CHF {C.POSITION:,} the two-clock limit is <b>CHF {lim['Two clocks'] * C.POSITION:,.0f}</b>. "
                    f"The baseline says CHF {lim['Baseline'] * C.POSITION:,.0f}.</div>", unsafe_allow_html=True)
    with right:
        st.subheader("Expected return and four 99% limits")
        show(ch.evening_before(row, sv[i], res, lim.to_dict(), r[day] if reveal else None))
    st.subheader("The 120 sessions before")
    show(ch.context(px.LOGN_close, weather.storm, day, planned))
    st.caption("Line colour shows storm risk, green to orange. Violet diamonds are results days. The curve height above is on a square-root scale.")


def regimes():
    st.title("Clock 1: calm or storm")
    st.markdown("<p class=lede>A hidden Markov model reads daily returns and estimates which of two states the share is in. It never sees the future.</p>", unsafe_allow_html=True)
    show(ch.ribbon(px.LOGN_close, weather.storm.dropna(), planned))
    last = params["aware"].iloc[-1]
    a, b = st.columns([1, 1])
    with a:
        st.subheader("Storm risk around the year")
        show(ch.year_wheel(weather.storm))
    with b:
        st.subheader("Two states, latest estimate")
        show(ch.two_worlds(weather.iloc[-1]))
        m = st.columns(3)
        m[0].metric("A calm spell lasts", f"{1 / last.calm_to_storm:.0f} days")
        m[1].metric("A storm lasts", f"{1 / last.storm_to_calm:.0f} days")
        m[2].metric("Storm risk now", f"{weather.storm.iloc[-1]:.0%}")
        st.caption("Two states were chosen by the Bayesian information criterion on the first 1,000 days, before the test began.")


def results():
    st.title("Clock 2: the results calendar")
    st.markdown("<p class=lede>Logitech reports four times a year on dates announced in advance. The day is known. Only the direction is not.</p>", unsafe_allow_html=True)
    q, o = r[planned], r[~planned]
    top = r.abs().nlargest(20).index
    m = st.columns(4)
    m[0].metric("Typical results-day move", f"{np.sqrt((q ** 2).mean()):.1%}")
    m[1].metric("Typical ordinary day", f"{np.sqrt((o ** 2).mean()):.1%}")
    m[2].metric("Largest rise", f"{q.max():+.1%}")
    m[3].metric("Largest fall", f"{q.min():+.1%}")
    a, b = st.columns([1.15, 1])
    with a:
        st.subheader(f"{len(q)} reports, one spoke each")
        show(ch.results_clock(q))
    with b:
        st.subheader("Few days, much of the risk")
        show(ch.share_bars(planned.mean(), (q ** 2).sum() / (r ** 2).sum(), planned[top].mean()))
        e = pd.read_csv(C.DATA / "earnings.csv", parse_dates=["date"]).query("scheduled")
        e["move"] = r.reindex(e.date).to_numpy()
        st.dataframe(e.sort_values("date", ascending=False)[["date", "move", "source"]], hide_index=True, height=270, width="stretch", column_config={
            "date": st.column_config.DateColumn("First session after results", format="DD MMM YYYY"), "move": st.column_config.NumberColumn("Move", format="percent"),
            "source": st.column_config.LinkColumn("SEC filing", display_text="Open")})


def duel():
    st.title("Does it work?")
    st.markdown("<p class=lede>Four models, the same 3,267 days. Each clock is tested alone and together, so its value is visible.</p>", unsafe_allow_html=True)
    level = st.segmented_control("Confidence", [.95, .975, .99], default=.99, format_func=lambda v: f"{v:.1%}".replace(".0%", "%")) or .99
    fc = forecast(level)
    t = score.table(r, planned, fc, level)

    def tile(m):
        q = t.loc[m]
        p = q["Kupiec p"]
        ok = f"<span class=ok>✓ count test passed (p {p:.2f})</span>" if p >= .05 else f"<span class=no>✗ count test failed (p {p:.2f})</span>"
        return (f"<div class='tile{' win' if m == 'Two clocks' else ''}'><div class=n>{m}</div><b>{q.Breaches:.0f}</b> <span class=s>breaches, {q.Expected:.0f} expected</span>"
                f"<div class=s>{q['On results days']:.0f} on results days</div>{ok}</div>")
    st.markdown(f"<div class=grid><div></div><div class='h c'>Calendar ignored</div><div class='h c'>Calendar used</div><div class=h>Regime ignored</div>{tile('Baseline')}{tile('Calendar only')}"
                f"<div class=h>Regime used</div>{tile('Regime only')}{tile('Two clocks')}</div>", unsafe_allow_html=True)
    st.subheader("Where the limits broke")
    show(ch.breach_map(r, planned, fc))
    st.caption("Larger marks are larger losses relative to the limit.")
    st.subheader("Running score against the baseline")
    y = r.reindex(fc.index).dropna()
    z = {m: score.fz_loss(y, fc[m, "VaR"][y.index], fc[m, "ES"][y.index], level) for m in C.MODELS}
    show(ch.advantage(pd.DataFrame({m: np.cumsum(z["Baseline"] - z[m]) for m in C.MODELS[1:]}, index=y.index)))
    p = t.loc["Two clocks", "DM p"]
    late = pd.Series(z["Baseline"] - z["Two clocks"], index=y.index).loc["2022":].sum()
    st.markdown(f"<div class=verdict>The score is the Fissler-Ziegel loss, which grades VaR and Expected Shortfall together. Higher lines are better. "
                f"Diebold-Mariano test for two clocks against the baseline: <b>p = {p:.2f}</b>, {'significant' if p < .05 else 'not significant'} at the 5% level. "
                f"Since 2022 the two clocks have {'gained' if late > 0 else 'lost'} {abs(late):.0f} points: the lead was built before that.</div>", unsafe_allow_html=True)
    with st.expander("Full scoreboard"):
        st.dataframe(t, width="stretch", column_config={c: st.column_config.NumberColumn(format=f) for c, f in {
            "Days": "%d", "Expected": "%.1f", "Breaches": "%d", "On results days": "%d", "Kupiec p": "%.3f", "Clusters p": "%.3f", "Average VaR": "percent", "Worst overshoot": "%.1fx",
            "Loss on breach / ES": "%.2f", "Quantile loss, bp": "%.2f", "FZ loss": "%.3f", "DM t vs baseline": "%.2f", "DM p": "%.3f"}.items()})


def sizing():
    st.title("Is it worth using?")
    st.markdown("<p class=lede>Rule: hold only as much as keeps the 99% limit within 3% of capital, and never more than 100%.</p>", unsafe_allow_html=True)
    w, _, s = score.sizing(r, forecast(.99))
    a, b = st.columns([1, 1])
    with a:
        st.subheader("Safer days cost return")
        show(ch.trade_off(s))
    with b:
        st.subheader("What happened")
        t, k = s.loc["Two clocks"], s.loc["Constant size"]
        st.markdown(f"- Two clocks lost more than the budget on **{t['Days over budget']:.0f} days**. The same average position held constant did so on **{k['Days over budget']:.0f}**.\n"
                    f"- It earned **{t['Annual return']:.1%}** a year, against **{k['Annual return']:.1%}**.\n"
                    f"- Main reason: it is small on results days, and the average results day was **{r[planned & (r.index >= days[0])].mean():+.1%}**.\n"
                    f"- Its largest fall was **{t['Largest fall']:.0%}**, no better than the constant position ({k['Largest fall']:.0%}).")
        st.markdown("<div class=verdict>The model is a better thermometer, not a money machine. It suits a risk limit. It is not a trading signal.</div>", unsafe_allow_html=True)
    st.subheader("Position under the two-clock rule")
    show(ch.exposure(w["Two clocks"], planned))
    st.dataframe(s, width="stretch", column_config={**{c: st.column_config.NumberColumn(format="percent") for c in s.columns[:5]}, **{c: st.column_config.NumberColumn(format="%d") for c in s.columns[5:]}})
    st.caption("Trades cost 0.10% and happen only when the target moves by more than 10 points. Cash earns nothing.")


with st.sidebar:
    st.markdown("**Logitech International**, SIX: LOGN")
    st.caption(f"Prices in CHF to {r.index[-1]:%d %B %Y}, adjusted for dividends. Sources: Yahoo Finance, SEC EDGAR.")
    if C.BOOK.exists():
        st.download_button("Download the Excel model", C.BOOK.read_bytes(), C.BOOK.name, width="stretch")
    st.caption("Educational project, not investment advice.")

st.navigation([st.Page(time_machine, title="Time machine", default=True), st.Page(regimes, title="Regimes"), st.Page(results, title="Results days"),
               st.Page(duel, title="Model duel"), st.Page(sizing, title="Position size")], position="top").run()
