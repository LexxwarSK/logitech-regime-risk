"""All figures. Calm = green, storm = orange, results day = violet, everywhere."""
import math

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from scipy import stats

INK, MUTED, GRID, SOFT = "#1c2333", "#667085", "#e6e9ef", "#f3f5f8"
CALM, STORM, RESULT, GREY = "#00897b", "#e4572e", "#5a4fcf", "#a3acba"
MODEL = {"Baseline": GREY, "Calendar only": RESULT, "Regime only": STORM, "Two clocks": CALM}


def rgba(h, a):
    return f"rgba({int(h[1:3], 16)},{int(h[3:5], 16)},{int(h[5:], 16)},{a})"


def style(f, height, legend=False, **kw):
    f.update_layout(height=height, paper_bgcolor="#fff", plot_bgcolor="#fff", showlegend=legend,
                    font=dict(family="IBM Plex Sans, Arial, sans-serif", size=13, color=MUTED),
                    margin=dict(l=10, r=10, t=16, b=64 if legend else 30),
                    hoverlabel=dict(bgcolor="#fff", font_color=INK, bordercolor=GREY),
                    legend=dict(orientation="h", yref="container", y=0.01, yanchor="bottom", x=0), **kw)
    f.update_xaxes(gridcolor=GRID, zeroline=False, automargin=True, title_font_size=13)
    f.update_yaxes(gridcolor=GRID, zeroline=False, automargin=True, title_font_size=13)
    return f


# ---------- the two clocks, drawn as SVG ----------
def clocks(storm, days_to_results, is_results):
    def hand(angle, r, color):
        a = math.radians(angle)
        return f'<line x1="110" y1="110" x2="{110 + r * math.sin(a):.1f}" y2="{110 - r * math.cos(a):.1f}" stroke="{color}" stroke-width="5" stroke-linecap="round"/><circle cx="110" cy="110" r="7" fill="{color}"/>'

    def arc(a0, a1, color, r=88, w=14):
        p = [(110 + r * math.sin(math.radians(a)), 110 - r * math.cos(math.radians(a))) for a in (a0, a1)]
        return f'<path d="M{p[0][0]:.1f} {p[0][1]:.1f} A{r} {r} 0 {int(a1 - a0 > 180)} 1 {p[1][0]:.1f} {p[1][1]:.1f}" fill="none" stroke="{color}" stroke-width="{w}"/>'

    ang = -120 + 240 * storm
    word = "Storm" if storm >= .5 else "Unsettled" if storm >= .25 else "Calm"
    left = (arc(-120, -62, CALM) + arc(-58, -2, "#7fc4bd") + arc(2, 118, STORM) + hand(ang, 62, INK) +
            f'<text x="110" y="168" class="big">{storm:.0%}</text><text x="110" y="190" class="sm">storm risk: {word.lower()}</text>')
    d = 0 if is_results else min(days_to_results, 63) if days_to_results is not None else None
    ticks = "".join(f'<circle cx="{110 + 88 * math.sin(math.radians(i * 360 / 63)):.1f}" cy="{110 - 88 * math.cos(math.radians(i * 360 / 63)):.1f}" r="{7 if i == 0 else 2}" fill="{RESULT if i == 0 else GREY}"/>' for i in range(63))
    if d is None:
        right = ticks + '<text x="110" y="168" class="mid">date not</text><text x="110" y="190" class="sm">announced here</text>'
    else:
        big = "Today" if d == 0 else str(days_to_results)
        right = ticks + hand(-360 * d / 63, 62, RESULT) + f'<text x="110" y="156" class="big">{big}</text><text x="110" y="174" class="sm">{"quarterly results" if d == 0 else "sessions to results"}</text>'
    box = lambda s, t: f'<figure><svg viewBox="0 0 220 200" role="img" aria-label="{t}">{s}</svg><figcaption>{t}</figcaption></figure>'
    return f'<div class="clocks">{box(left, "Clock 1: regime")}{box(right, "Clock 2: calendar")}</div>'


# ---------- time machine ----------
def evening_before(row, sv, is_results, limits, actual=None):
    g = np.linspace(-.24, .24, 700)
    if is_results:
        y, color = stats.norm.pdf(g, 0, sv), RESULT
    else:
        y = (1 - row.storm) * stats.norm.pdf(g, row.m0, row.s0) + row.storm * stats.norm.pdf(g, row.m1, row.s1)
        color = STORM if row.storm >= .5 else CALM
    y = np.sqrt(y / y.max())
    f = go.Figure()
    f.add_scatter(x=g, y=y, fill="tozeroy", mode="lines", line=dict(color=color, width=2), fillcolor=rgba(color, .16), hoverinfo="skip", name="Expected return")
    lim = limits["Two clocks"]
    m = g <= -lim
    f.add_scatter(x=g[m], y=y[m], fill="tozeroy", mode="lines", line=dict(width=0), fillcolor=rgba(color, .6), hoverinfo="skip")
    for i, (k, v) in enumerate(limits.items()):
        h = -.16 - .13 * i
        f.add_scatter(x=[-v], y=[h], mode="markers+text", marker=dict(size=13, color=MODEL[k], symbol="diamond" if k == "Two clocks" else "circle", line=dict(color="#fff", width=2)),
                      text=f"{k} {-v:.1%}", textposition="middle right", textfont=dict(color=INK, size=13), hovertemplate=k + ": %{x:.1%}<extra></extra>")
    if actual is not None:
        broke = actual < -lim
        f.add_vline(x=actual, line=dict(color=INK, width=2, dash="dot"))
        f.add_annotation(x=actual, y=1.1, text=f"<b>{actual:+.1%}</b> {'limit broken' if broke else 'what happened'}", showarrow=False, font=dict(color=INK, size=15),
                         xanchor="left" if actual < 0 else "right", xshift=8 if actual < 0 else -8)
    style(f, 430)
    f.update_yaxes(visible=False, range=[-.66, 1.22])
    f.update_xaxes(tickformat="+.0%", range=[-.24, .24])
    return f


def context(close, storm, day, planned, back=120):
    i = close.index.get_loc(day)
    a = close.iloc[max(0, i - back):i]
    s = storm.reindex(a.index)
    f = go.Figure()
    f.add_scatter(x=a.index, y=a, mode="lines", line=dict(color=INK, width=2), hovertemplate="%{x|%d %b %Y}: CHF %{y:.2f}<extra></extra>")
    f.add_scatter(x=a.index, y=a, mode="markers", marker=dict(size=6, color=s, colorscale=[[0, CALM], [.5, "#e9c46a"], [1, STORM]], cmin=0, cmax=1), hoverinfo="skip")
    q = a[planned.reindex(a.index).to_numpy()]
    f.add_scatter(x=q.index, y=q, mode="markers", marker=dict(size=14, color=RESULT, symbol="diamond", line=dict(color="#fff", width=2)), hovertemplate="Results day, %{x|%d %b}<extra></extra>")
    style(f, 260)
    f.update_yaxes(tickprefix="CHF ")
    return f


# ---------- regimes ----------
def ribbon(close, storm, planned):
    c = close.reindex(storm.index).dropna()
    f = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[.84, .16], vertical_spacing=.03)
    f.add_scatter(x=c.index, y=c, line=dict(color=INK, width=1.6), hovertemplate="%{x|%d %b %Y}: CHF %{y:.2f}<extra></extra>", row=1, col=1)
    q = c[planned.reindex(c.index).to_numpy()]
    f.add_scatter(x=q.index, y=q, mode="markers", marker=dict(size=8, color=RESULT, symbol="diamond", line=dict(color="#fff", width=1)), hovertemplate="Results day, %{x|%d %b %Y}<extra></extra>", row=1, col=1)
    f.add_heatmap(x=storm.index, y=["Storm risk"], z=[storm], zmin=0, zmax=1, colorscale=[[0, "#d9efec"], [.25, "#f6d9cf"], [1, STORM]], showscale=False,
                  hovertemplate="%{x|%d %b %Y}: %{z:.0%}<extra></extra>", row=2, col=1)
    style(f, 460)
    f.update_yaxes(type="log", tickprefix="CHF ", tickvals=[10, 20, 40, 80], row=1, col=1)
    f.update_yaxes(showgrid=False, row=2, col=1)
    return f


def year_wheel(storm):
    """Each ring is a year, each slice a week. The inner ring is the oldest year."""
    s = storm.dropna()
    years = [y for y in sorted(set(s.index.year)) if (s.index.year == y).sum() > 40]
    f = go.Figure()
    for i, y in enumerate(years):
        w = s[s.index.year == y]
        w = w.groupby(np.minimum((w.index.dayofyear - 1) // 7, 51)).mean()
        f.add_barpolar(r=[1] * len(w), base=[4 + i] * len(w), theta=w.index * 360 / 52, width=[360 / 52] * len(w),
                       marker=dict(color=w, cmin=0, cmax=1, colorscale=[[0, "#d9efec"], [.25, "#f6d9cf"], [1, STORM]], line=dict(color="#fff", width=.6)),
                       customdata=[y] * len(w), hovertemplate="%{customdata}, week %{pointNumber}: storm risk %{marker.color:.0%}<extra></extra>")
    style(f, 520)
    f.update_layout(barmode="overlay", polar=dict(bgcolor="#fff", radialaxis=dict(visible=False, range=[0, 4 + len(years)]), angularaxis=dict(
        direction="clockwise", rotation=90, tickvals=[i * 30 + 15 for i in range(12)], ticktext="Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), gridcolor="#fff", linecolor="#fff")),
        margin=dict(l=40, r=40, t=30, b=30))
    f.add_annotation(text=f"{years[0]} inside<br>{years[-1]} outside", showarrow=False, x=.5, y=.5, font=dict(color=MUTED, size=12))
    return f


def two_worlds(row):
    g = np.linspace(-.1, .1, 500)
    f = go.Figure()
    for n, m, s, c in (("Calm", row.m0, row.s0, CALM), ("Storm", row.m1, row.s1, STORM)):
        f.add_scatter(x=g, y=stats.norm.pdf(g, m, s), fill="tozeroy", mode="lines", name=f"{n}: {s:.1%} a day", line=dict(color=c, width=2), fillcolor=rgba(c, .18), hoverinfo="skip")
    style(f, 330, True)
    f.update_yaxes(visible=False); f.update_xaxes(tickformat="+.0%")
    return f


# ---------- results days ----------
def results_clock(moves):
    """One spoke per quarterly report, clockwise from the oldest."""
    n = len(moves)
    th = np.arange(n) * 360 / n
    f = go.Figure()
    for up, name, col in ((True, "Rose", RESULT), (False, "Fell", "#c9c4f0")):
        m = (moves.to_numpy() >= 0) == up
        f.add_barpolar(r=np.abs(moves.to_numpy())[m], theta=th[m], width=[360 / n * .8] * m.sum(), name=name, marker=dict(color=col, line=dict(color=RESULT, width=1)),
                       customdata=np.c_[moves.index[m].strftime("%d %b %Y"), [f"{v:+.1%}" for v in moves[m]]], hovertemplate="%{customdata[0]}: %{customdata[1]}<extra></extra>")
    style(f, 540, True)
    first = {}
    for i, d in enumerate(moves.index):
        first.setdefault(d.year, i)
    f.update_layout(polar=dict(bgcolor="#fff", hole=.18, radialaxis=dict(tickformat=".0%", tickvals=[.05, .10, .15], gridcolor=GRID, linecolor="#fff", angle=90, tickfont_size=11),
                    angularaxis=dict(direction="clockwise", rotation=90, tickvals=[i * 360 / n for y, i in first.items() if y % 2 == 0], ticktext=[str(y) for y in first if y % 2 == 0], gridcolor=GRID, linecolor=GRID)),
                    margin=dict(l=40, r=40, t=30, b=70))
    return f


def share_bars(day_share, var_share, top_share):
    f = go.Figure()
    rows = ["Trading days", "All variance", "20 largest moves"]
    v = [day_share, var_share, top_share]
    f.add_bar(y=rows, x=v, orientation="h", marker_color=RESULT, name="Results days", hovertemplate="%{y}: %{x:.1%}<extra>Results days</extra>", width=.5)
    f.add_bar(y=rows, x=[1 - x for x in v], orientation="h", marker_color=SOFT, name="All other days", hoverinfo="skip", width=.5)
    for n, x in zip(rows, v):
        f.add_annotation(y=n, x=x, text=f"<b>{x:.1%}</b>" if x < .05 else f"<b>{x:.0%}</b>", showarrow=False, xanchor="left", xshift=6, font=dict(color=INK, size=14))
    style(f, 280, True, barmode="stack")
    f.update_xaxes(tickformat=".0%", range=[0, 1]); f.update_yaxes(autorange="reversed", showgrid=False)
    return f


# ---------- duel ----------
def breach_map(r, planned, fc):
    f = go.Figure()
    y = r.reindex(fc.index).dropna()
    names = list(MODEL)
    for on, label, col, sym in ((False, "Ordinary day", STORM, "circle"), (True, "Results day", RESULT, "diamond")):
        X, Y, S, T = [], [], [], []
        for m in names:
            v = fc[m, "VaR"][y.index]
            h = (y < -v) & (planned.reindex(y.index) == on)
            X += list(y.index[h]); Y += [m] * int(h.sum()); S += list(-y[h] / v[h]); T += list(y[h])
        f.add_scatter(x=X, y=Y, mode="markers", name=label, marker=dict(size=[7 + 7 * (s - 1) for s in S], color=rgba(col, .75), symbol=sym, line=dict(color="#fff", width=1)),
                      customdata=np.c_[T, S], hovertemplate="%{x|%d %b %Y}: %{customdata[0]:.1%}, %{customdata[1]:.1f}x the limit<extra></extra>")
    style(f, 340, True)
    f.update_yaxes(categoryorder="array", categoryarray=names[::-1])
    return f


def advantage(diff):
    f = go.Figure()
    f.add_hline(y=0, line=dict(color=GREY, width=2))
    for m in diff:
        f.add_scatter(x=diff.index, y=diff[m], mode="lines", name=m, line=dict(color=MODEL[m], width=2.6 if m == "Two clocks" else 1.8), hovertemplate="%{y:.0f}<extra>" + m + "</extra>")
    style(f, 380, True, hovermode="x unified")
    f.update_yaxes(title="Points ahead of the baseline")
    return f


# ---------- position size ----------
def exposure(w, planned):
    f = go.Figure()
    f.add_scatter(x=w.index, y=w, mode="lines", line=dict(color=CALM, width=1, shape="hv"), fill="tozeroy", fillcolor=rgba(CALM, .2), hovertemplate="%{x|%d %b %Y}: %{y:.0%}<extra></extra>", name="Position")
    q = w[planned.reindex(w.index).to_numpy()]
    f.add_scatter(x=q.index, y=q, mode="markers", marker=dict(color=RESULT, size=8, symbol="diamond", line=dict(color="#fff", width=1)), name="Results day", hovertemplate="%{x|%d %b %Y}: %{y:.0%}<extra></extra>")
    style(f, 330, True)
    f.update_yaxes(tickformat=".0%", range=[0, 1.05])
    return f


def trade_off(s):
    f = go.Figure()
    pos = {"Baseline": "bottom center", "Calendar only": "top center", "Regime only": "top center", "Two clocks": "bottom center", "Constant size": "top center"}
    for m, q in s.drop(index="Fully invested").iterrows():
        f.add_scatter(x=[q["Days over budget"]], y=[q["Annual return"]], mode="markers+text", text=[m], textposition=pos[m], textfont=dict(color=INK, size=13),
                      marker=dict(size=18, color=MODEL.get(m, INK), line=dict(color="#fff", width=2)), hovertemplate=m + ": %{x:.0f} days, %{y:.1%} a year<extra></extra>")
    style(f, 400)
    f.update_xaxes(title="Days that lost more than the 3% budget", range=[20, 65]); f.update_yaxes(title="Return a year", tickformat=".0%", range=[.055, .15])
    return f
