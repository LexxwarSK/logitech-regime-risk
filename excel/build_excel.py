"""Build the workbook. Python writes the layout, Excel runs the model.

The regime filter, the VaR solver, the backtest and the position rule are live
formulas. Only the quarterly Markov parameters come from Python.
Usage: python excel/build_excel.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import xlsxwriter
from xlsxwriter.utility import xl_col_to_name as L

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config as C  # noqa: E402
from src import data, model, score  # noqa: E402

INK, MUTED, LINE, SOFT = "#1C2333", "#667085", "#D9DEE7", "#F3F5F8"
CALM, STORM, RESULT, GREY = "#00897B", "#E4572E", "#5A4FCF", "#A3ACBA"
MODELS, KEY = C.MODELS, {"Baseline": "B", "Calendar only": "K", "Regime only": "R", "Two clocks": "T"}
COLOR = dict(zip(MODELS, (GREY, RESULT, STORM, CALM)))
SHEETS = ["Cockpit", "Duel", "Regimes", "Results days", "Position size", "Checks", "Python code"]
STEPS = 7
E0, W0 = 5, C.TRAIN                      # first data row (0-based), first forecast day


def build():
    px, r, planned = data.load()
    P = {k: pd.read_csv(C.OUT / f"params_{k}.csv") for k in ("aware", "blind")}
    N = len(r)
    wb = xlsxwriter.Workbook(C.BOOK)
    cache = {}

    def f(**k):
        k = {"font_name": "Arial", "font_size": 10, "font_color": INK, "valign": "vcenter", **k}
        key = tuple(sorted(k.items()))
        cache.setdefault(key, None)
        if cache[key] is None:
            cache[key] = wb.add_format(k)
        return cache[key]

    def sheet(name, title, sub, widths):
        w = wb.add_worksheet(name)
        w.hide_gridlines(2); w.set_tab_color(RESULT); w.set_column(0, 0, 2)
        for i, x in enumerate(widths):
            w.set_column(i + 1, i + 1, x)
        n = len(widths)
        w.set_row(0, 8); w.set_row(1, 34); w.set_row(2, 20); w.set_row(3, 5); w.set_row(4, 24)
        w.write(1, 1, title, f(font_size=22, bold=True)); w.write(2, 1, sub, f(font_color=MUTED, font_size=11))
        for i in range(n):
            w.write_blank(3, i + 1, None, f(bg_color=(CALM, STORM, RESULT)[min(2, i * 3 // n)]))
        w.set_landscape(); w.set_paper(9); w.fit_to_pages(1, 1)
        return w

    def head(w, row, col, names, h=30):
        w.set_row(row, h)
        for i, n in enumerate(names):
            w.write(row, col + i, n, f(bold=True, bottom=2, bottom_color=INK, text_wrap=True, align="left" if i == 0 else "center"))

    def h2(w, row, col, t):
        w.set_row(row, 24); w.write(row, col, t, f(bold=True, font_size=13))

    note = f(font_color=MUTED, font_size=9)
    inp = dict(bg_color="#FFF6C9", font_color="#0000FF", bold=True, align="center", border=1, border_color="#D8C56A")
    AX = {"num_font": {"name": "Arial", "size": 9, "color": MUTED}, "line": {"color": LINE}, "major_gridlines": {"visible": True, "line": {"color": "#E9EDF3", "width": .75}},
          "name_font": {"name": "Arial", "size": 9, "bold": False, "color": MUTED}}
    NOGRID = {**AX, "major_gridlines": {"visible": False}}

    def dress(c, title, w, h, legend=True):
        c.set_title({"name": title, "overlay": False, "layout": {"x": .01, "y": .02}, "name_font": {"name": "Arial", "size": 12, "bold": True, "color": INK}})
        c.set_size({"width": w, "height": h}); c.set_chartarea({"border": {"color": LINE}, "fill": {"color": "#FFFFFF"}}); c.set_plotarea({"fill": {"none": True}})
        c.set_legend({"position": "bottom", "font": {"name": "Arial", "size": 9, "color": MUTED}} if legend else {"none": True})

    G = 48
    ck = sheet("Cockpit", "Two Clocks of Risk", "Logitech International, SIX: LOGN. Pick any evening since December 2013 and see what the model knew.", [2.9] * G)
    du = sheet("Duel", "Does it work?", "Four models, the same days. Each clock is tested alone and together.", [37, 15, 15, 15, 15, 3] + [10] * 9)
    rg = sheet("Regimes", "Clock 1: calm or storm", "Weekly storm risk estimated by a two-state hidden Markov model that never sees the future.", [8] + [2.4] * 53)
    rs = sheet("Results days", "Clock 2: the results calendar", "Every quarterly report since 2010 and the session that reacted to it.", [15, 11, 26, 14, 14, 14, 14, 13])
    sz = sheet("Position size", "Is it worth using?", "Hold only as much as keeps the daily limit inside a risk budget.", [30, 16, 16, 16, 16, 3] + [10] * 8)
    chk = sheet("Checks", "Excel against Python", "The same model written twice. Differences should be zero at the default settings.", [30, 16, 16, 16, 16])
    code = sheet("Python code", "The model in Python", "Taken from src/model.py each time the workbook is built.", [5, 125])
    ws = dict(zip(SHEETS, (ck, du, rg, rs, sz, chk, code)))
    for n, w in ws.items():
        if n == "Cockpit":
            for i, s in enumerate(SHEETS[1:]):
                w.merge_range(4, 1 + 8 * i, 4, 7 + 8 * i, "", f())
                w.write_url(4, 1 + 8 * i, f"internal:'{s}'!A1", f(font_color=RESULT, bold=True, underline=0), s)
        else:
            w.write_url(4, 1, "internal:'Cockpit'!A1", f(font_color=RESULT, bold=True, underline=0), "< Cockpit")
    en, ol, pa, da = (wb.add_worksheet(n) for n in ("Engine", "Ordinary days", "Parameters", "Data"))
    for w in (en, ol, pa, da):
        w.set_tab_color(GREY); w.hide_gridlines(2)

    # ---------------- inputs
    h_in = [("Trading day", "PickDate", pd.Timestamp("2026-10-28"), "dd mmm yyyy", 1, 8), ("Position, CHF", "Position", C.POSITION, "#,##0", 10, 17), ("Confidence", "Confidence", C.LEVEL, "0.0%", 19, 24)]
    ck.set_row(5, 6); ck.set_row(6, 18); ck.set_row(7, 24)
    for lab, nm, v, nf, a, b in h_in:
        ck.merge_range(6, a, 6, b, lab, f(font_color=MUTED, font_size=9))
        ck.merge_range(7, a, 7, b, "", f(num_format=nf, font_size=12, **inp))
        (ck.write_datetime if nm == "PickDate" else ck.write_number)(7, a, v, f(num_format=nf, font_size=12, **inp))
        wb.define_name(nm, f"=Cockpit!${L(a)}$8")
    ck.merge_range(6, 26, 7, G, "Yellow cells are yours. Type a date: every number and chart on this sheet follows. Confidence changes the whole backtest.", f(font_color=MUTED, font_size=9, text_wrap=True))
    ck.data_validation(7, 1, 7, 1, {"validate": "date", "criteria": "between", "minimum": r.index[W0], "maximum": r.index[-1], "error_message": "Choose a day covered by the backtest."})
    ck.data_validation(7, 19, 7, 19, {"validate": "list", "source": [.95, .975, .99, .995]})

    # ---------------- data, parameters
    da.write(0, 0, "Logitech, SIX Swiss Exchange, CHF. Source: Yahoo Finance. The first price column is adjusted for dividends.", f(bold=True))
    head(da, 3, 0, ["Date", "Adjusted close", "Close"]); da.set_column(0, 2, 14); da.freeze_panes(4, 1)
    for i, (d, q) in enumerate(px.iterrows()):
        da.write_datetime(4 + i, 0, d, f(num_format="dd mmm yyyy", align="left"))
        da.write_number(4 + i, 1, q.LOGN, f(num_format="0.00", font_color="#0000FF")); da.write_number(4 + i, 2, q.LOGN_close, f(num_format="0.00", font_color="#0000FF"))
    pa.write(0, 0, "Markov model parameters, refitted every 63 sessions on earlier data only (Python, hmmlearn).", f(bold=True))
    names = ["First day no.", "Calm mean", "Storm mean", "Calm volatility", "Storm volatility", "Calm to storm", "Storm to calm", "Storm risk at start"]
    pa.write(2, 0, "Results days kept apart (two clocks)", f(bold=True, font_color=CALM)); pa.write(2, 10, "Results days mixed in (regime only)", f(bold=True, font_color=STORM))
    pa.set_column(0, 18, 12)
    for c0, k in ((0, "aware"), (10, "blind")):
        head(pa, 3, c0, names)
        for i, row in enumerate(P[k].to_numpy()):
            for j, v in enumerate(row):
                pa.write_number(4 + i, c0 + j, v, f(num_format="0" if j == 0 else "0.0000%", font_color="#0000FF", align="center"))
    NP = len(P["aware"])

    # ---------------- engine
    H = ["Date", "Day no.", "Return", "Results day", "Ordinary days so far", "Results squared so far", "Results so far", "Results volatility", "Refit no."]
    for t in "TR":
        H += [f"{t} calm mean", f"{t} storm mean", f"{t} calm vol", f"{t} storm vol", f"{t} storm risk", f"{t} after the day"] + [f"{t} step {i}" for i in range(STEPS + 1)] + [f"{t} mix ES"]
    H += ["K window quantile"]
    H += [f"VaR {m}" for m in MODELS] + [f"ES {m}" for m in MODELS] + [f"Hit {m}" for m in MODELS] + [f"Score {m}" for m in MODELS]
    H += [f"Lead {m}" for m in MODELS[1:]] + ["Size Two clocks", "P&L Two clocks", "P&L constant", "Wealth Two clocks", "Wealth constant", "Peak Two clocks", "Peak constant", "Year", "Week"]
    c_ = {h: L(i) for i, h in enumerate(H)}; ix = {h: i for i, h in enumerate(H)}
    en.set_column(0, len(H), 11.5); en.freeze_panes(5, 3)
    en.write(0, 0, "Calculation sheet. One row per session, the last row is the next session. T = two clocks, R = regime only, K = calendar only.", f(bold=True))
    en.write(1, 0, "Each row uses only the rows above it.", note)
    head(en, 4, 0, H, 42)
    F, Z = E0 + 1, E0 + N                                   # Excel rows of the first and last return
    p4, g4, it = f(num_format="0.00%", align="center"), f(num_format="0.0000", align="center"), f(num_format="0", align="center")
    a = "(1-Confidence)"; z = f"NORMSINV({a})"
    e = planned.to_numpy()
    X = 6 + W0                                              # Excel row of the first forecast
    for i in range(N + 1):
        x, last = E0 + 1 + i, i == N
        w = lambda h, s, fm=p4: en.write_formula(x - 1, ix[h], "=" + s, fm)
        q = lambda h, k=0: f"{c_[h]}{x + k}"
        if last:
            en.write(x - 1, 0, "Next session", f(bold=True))
            en.write_number(x - 1, 3, 0, f(num_format="0", **inp))
        else:
            w("Date", f"Data!A{x}", f(num_format="dd mmm yyyy", align="left"))
            w("Return", f"Data!B{x}/Data!B{x - 1}-1")
            en.write_number(x - 1, 3, int(e[i]), f(num_format="0", align="center", font_color="#0000FF"))
        en.write_number(x - 1, 1, i, it)
        if i == 0:
            for h in ("Ordinary days so far", "Results squared so far", "Results so far"):
                en.write_number(x - 1, ix[h], 0, it)
        else:
            w("Ordinary days so far", f"{q('Ordinary days so far', -1)}+1-{q('Results day', -1)}", it)
            w("Results squared so far", f"{q('Results squared so far', -1)}+{q('Results day', -1)}*{q('Return', -1)}^2", g4)
            w("Results so far", f"{q('Results so far', -1)}+{q('Results day', -1)}", it)
        if i < W0:
            continue
        w("Results volatility", f"SQRT({q('Results squared so far')}/{q('Results so far')})")
        w("Refit no.", f"INT(({q('Day no.')}-{W0})/{C.REFIT})+1", it)
        start = (i - W0) % C.REFIT == 0
        for t, c0 in (("T", 0), ("R", 10)):
            par = lambda j: f"INDEX(Parameters!${L(c0 + j)}$5:${L(c0 + j)}${4 + NP},{q('Refit no.')})"
            for j, h in enumerate(("calm mean", "storm mean", "calm vol", "storm vol")):
                w(f"{t} {h}", par(1 + j) if start else q(f"{t} {h}", -1))
            before = par(7) if start else q(f"{t} after the day", -1)
            w(f"{t} storm risk", f"{before}*(1-{par(6)})+(1-{before})*{par(5)}")
            m0, m1, s0, s1, pr = (q(f"{t} {h}") for h in ("calm mean", "storm mean", "calm vol", "storm vol", "storm risk"))
            if not last:
                y = q("Return")
                bayes = f"{pr}*NORMDIST({y},{m1},{s1},FALSE)/((1-{pr})*NORMDIST({y},{m0},{s0},FALSE)+{pr}*NORMDIST({y},{m1},{s1},FALSE))"
                w(f"{t} after the day", f"IF({q('Results day')}=1,{pr},{bayes})" if t == "T" else bayes)
            w(f"{t} step 0", f"MAX({m0}+{z}*{s0},{m1}+{z}*{s1})")
            for k in range(1, STEPS + 1):
                v = q(f"{t} step {k - 1}")
                w(f"{t} step {k}", f"{v}-((1-{pr})*NORMDIST({v},{m0},{s0},TRUE)+{pr}*NORMDIST({v},{m1},{s1},TRUE)-{a})/((1-{pr})*NORMDIST({v},{m0},{s0},FALSE)+{pr}*NORMDIST({v},{m1},{s1},FALSE))")
            v = q(f"{t} step {STEPS}")
            w(f"{t} mix ES", f"-((1-{pr})*({m0}*NORMDIST({v},{m0},{s0},TRUE)-{s0}^2*NORMDIST({v},{m0},{s0},FALSE))+{pr}*({m1}*NORMDIST({v},{m1},{s1},TRUE)-{s1}^2*NORMDIST({v},{m1},{s1},FALSE)))/{a}")
        RD, SV = q("Results day"), q("Results volatility")
        win = f"{c_['Return']}{x - C.WINDOW}:{c_['Return']}{x - 1}"
        n_ord = int((~e[:i]).sum())
        owin = f"'Ordinary days'!$B${5 + n_ord - C.WINDOW}:$B${4 + n_ord}"
        tail = lambda rng, lim: f"-SUMPRODUCT(({rng}<=-{lim}+1E-12)*{rng})/SUMPRODUCT(--({rng}<=-{lim}+1E-12))"
        res_v, res_e = f"-{z}*{SV}", f"{SV}*NORMDIST({z},0,1,FALSE)/{a}"
        w("VaR Baseline", f"-PERCENTILE({win},{a})"); w("ES Baseline", tail(win, q("VaR Baseline")))
        w("K window quantile", f"-PERCENTILE({owin},{a})")
        w("VaR Calendar only", f"IF({RD}=1,{res_v},{q('K window quantile')})"); w("ES Calendar only", f"IF({RD}=1,{res_e},{tail(owin, q('K window quantile'))})")
        w("VaR Regime only", f"-{q(f'R step {STEPS}')}"); w("ES Regime only", q("R mix ES"))
        w("VaR Two clocks", f"IF({RD}=1,{res_v},-{q(f'T step {STEPS}')})"); w("ES Two clocks", f"IF({RD}=1,{res_e},{q('T mix ES')})")
        if last:
            continue
        y = q("Return")
        for m in MODELS:
            w(f"Hit {m}", f"IF({y}<-{q('VaR ' + m)},1,0)", it)
            w(f"Score {m}", f"{q('Hit ' + m)}*(-{q('VaR ' + m)}-{y})/({a}*{q('ES ' + m)})+{q('VaR ' + m)}/{q('ES ' + m)}+LN({q('ES ' + m)})-1", g4)
        for m in MODELS[1:]:
            prev = "" if i == W0 else q("Lead " + m, -1) + "+"
            w("Lead " + m, f"{prev}{q('Score Baseline')}-{q('Score ' + m)}", f(num_format="0.0", align="center"))
        tgt = f"MIN(1,RiskBudget/{q('VaR Two clocks')})"
        w("Size Two clocks", tgt if i == W0 else f"IF(ABS({tgt}-{q('Size Two clocks', -1)})>TradeBand,{tgt},{q('Size Two clocks', -1)})")
        w("P&L Two clocks", f"{q('Size Two clocks')}*{y}-ABS({q('Size Two clocks')}-{0 if i == W0 else q('Size Two clocks', -1)})*TradeCost")
        w("P&L constant", f"'Position size'!$C$10*{y}")
        for s in ("Two clocks", "constant"):
            w("Wealth " + s, f"{'1' if i == W0 else q('Wealth ' + s, -1)}*(1+{q('P&L ' + s)})", g4)
            w("Peak " + s, q("Wealth " + s) if i == W0 else f"MAX({q('Peak ' + s, -1)},{q('Wealth ' + s)})", g4)
        w("Year", f"YEAR(A{x})", it); w("Week", f"MIN(52,INT((A{x}-DATE(YEAR(A{x}),1,1))/7)+1)", it)
    R = lambda h: f"Engine!${c_[h]}${X}:${c_[h]}${Z}"
    ol.write(0, 0, "Returns on ordinary days only, in order. Used by the calendar model.", f(bold=True)); head(ol, 3, 0, ["No.", "Return"])
    for j, i in enumerate(np.flatnonzero(~e)):
        ol.write_number(4 + j, 0, j + 1, it); ol.write_formula(4 + j, 1, f"=Engine!{c_['Return']}{F + i}", p4)

    # ---------------- cockpit
    ck.set_row(8, 8)
    # helper cells live far to the right in hidden columns
    hc = G + 4
    put = lambda row, col, s, fm=None: ck.write_formula(row, hc + col, "=" + s, fm or g4)
    K = lambda row, col: f"${L(hc + col)}${row + 1}"
    dates = f"Engine!$A${F}:$A${Z}"
    put(0, 0, f"MIN(MATCH(PickDate-1,{dates},1)+1,{N})", it); POS = K(0, 0)
    at = lambda h: f"INDEX(Engine!${c_[h]}${F}:${c_[h]}${Z},{POS})"
    for j, h in enumerate(["Date", "Return", "Results day", "T storm risk", "T calm mean", "T storm mean", "T calm vol", "T storm vol", "Results volatility"]):
        put(1, j, at(h), f(num_format="dd mmm yyyy") if h == "Date" else None)
    D_, Y_, RD_, PR_, M0, M1, S0, S1, SV_ = (K(1, j) for j in range(9))
    put(2, 0, f"IFERROR(MATCH(1,INDEX(Engine!$D${F}:$D${Z},{POS}):Engine!$D${Z},0)-1,-1)", it); NEXT = K(2, 0)
    put(2, 1, f"IF({NEXT}<0,63,MIN({NEXT},63))", it); put(2, 2, f"63-{K(2, 1)}", it)
    put(3, 0, PR_); put(3, 1, f"1-{PR_}"); put(3, 2, "1")
    ck.set_column(hc - 3, hc + 14, 11, None, {"hidden": True})

    card = lambda **k: f(bg_color=SOFT, **k)
    for rr, h in ((9, 20), (10, 34), (11, 20), (12, 8)):
        ck.set_row(rr, h)
    cards = [("The evening before", f"={D_}", "dd mmm yyyy", f'=IF({RD_}=1,"quarterly results due","an ordinary session")', RESULT),
             ("Storm risk", f"={PR_}", "0%", f'=IF({PR_}>=0.5,"storm",IF({PR_}>=0.25,"unsettled","calm"))', STORM),
             ("Two-clock limit, CHF", f"={at('VaR Two clocks')}*Position", "#,##0", f'=TEXT({at("VaR Two clocks")},"0.0%")&" of the position"', CALM),
             ("What happened, CHF", f"={Y_}*Position", "+#,##0;-#,##0", f'=TEXT({Y_},"+0.0%;-0.0%")&IF({Y_}<-{at("VaR Two clocks")},", limit broken",", inside the limit")', INK)]
    for i, (l, v, nf, s, cc) in enumerate(cards):
        a0, b0 = 1 + 12 * i, 11 + 12 * i
        side = dict(left=5, left_color=cc)
        ck.merge_range(9, a0, 9, b0, l, card(font_color=MUTED, indent=1, **side)); ck.merge_range(10, a0, 10, b0, "", card(**side)); ck.merge_range(11, a0, 11, b0, "", card(**side))
        ck.write_formula(10, a0, v, card(font_size=22, bold=True, num_format=nf, align="left", indent=1, **side)); ck.write_formula(11, a0, s, card(font_color=MUTED, font_size=9, indent=1, **side))
    for rr in range(13, 31):
        ck.set_row(rr, 16)
    # clock 1 and clock 2 as rings
    for col, title, vals, cols_, cap in ((1, "Clock 1: regime", f"=Cockpit!{K(3, 0)}:{K(3, 2)}", (STORM, "#7FC4BD", None), None), (13, "Clock 2: calendar", f"=Cockpit!{K(2, 1)}:{K(2, 2)}", ("#E4E2F7", RESULT), None)):
        c = wb.add_chart({"type": "doughnut"})
        c.add_series({"values": vals, "points": [{"fill": {"color": k}, "border": {"color": "#FFFFFF"}} if k else {"fill": {"none": True}, "border": {"none": True}} for k in cols_]})
        c.set_hole_size(68); c.set_rotation(270 if col == 1 else 0); dress(c, title, 296, 250, False); c.show_hidden_data()
        ck.insert_chart(13, col, c, {"object_position": 1})
    ck.set_row(25, 18)
    ck.merge_range(26, 1, 26, 11, "", f()); ck.write_formula(26, 1, f'="Orange share: storm risk "&TEXT({PR_},"0%")', f(align="center", bold=True))
    ck.merge_range(26, 13, 26, 23, "", f()); ck.write_formula(26, 13, f'=IF({RD_}=1,"Results are due today",IF({NEXT}<0,"Next date not in the data",{NEXT}&" sessions to results"))', f(align="center", bold=True))
    ck.merge_range(27, 1, 28, 11, "Two-state Markov model, past returns only", f(font_color=MUTED, font_size=9, align="center", text_wrap=True, valign="top"))
    ck.merge_range(27, 13, 28, 23, "The ring fills as the next report comes closer", f(font_color=MUTED, font_size=9, align="center", text_wrap=True, valign="top"))
    # expected return curve
    NG = 121
    for i in range(NG):
        gx = -.24 + .48 * i / (NG - 1)
        ck.write_number(20 + i, hc, gx, p4); g_ = f"{L(hc)}{21 + i}"
        ck.write_formula(20 + i, hc + 1, f"=IF({RD_}=1,NORMDIST({g_},0,{SV_},FALSE),(1-{PR_})*NORMDIST({g_},{M0},{S0},FALSE)+{PR_}*NORMDIST({g_},{M1},{S1},FALSE))", g4)
        ck.write_formula(20 + i, hc + 2, f"=SQRT({L(hc + 1)}{21 + i}/MAX(${L(hc + 1)}$21:${L(hc + 1)}${20 + NG}))", g4)
    c = wb.add_chart({"type": "scatter", "subtype": "straight"})
    c.add_series({"name": "Expected return", "categories": f"=Cockpit!${L(hc)}$21:${L(hc)}${20 + NG}", "values": f"=Cockpit!${L(hc + 2)}$21:${L(hc + 2)}${20 + NG}", "line": {"color": INK, "width": 2.25}})
    for i, (nm, s, cc, dash) in enumerate([(m, f"-{at('VaR ' + m)}", COLOR[m], "solid") for m in MODELS] + [("What happened", Y_, INK, "dash")]):
        top = 1.12 if nm == "What happened" else .34 + .12 * i
        # two points per line: base and top
        ck.write_formula(200 + 2 * i, hc, "=" + s, p4); ck.write_number(200 + 2 * i, hc + 1, 0)
        ck.write_formula(201 + 2 * i, hc, "=" + s, p4); ck.write_number(201 + 2 * i, hc + 1, top)
        c.add_series({"name": nm, "categories": f"=Cockpit!${L(hc)}${201 + 2 * i}:${L(hc)}${202 + 2 * i}", "values": f"=Cockpit!${L(hc + 1)}${201 + 2 * i}:${L(hc + 1)}${202 + 2 * i}",
                      "line": {"color": cc, "width": 3 if nm == "Two clocks" else 2, "dash_type": dash}})
    dress(c, "Expected return that evening, the four limits and what happened", 610, 330); c.show_hidden_data()
    c.set_x_axis({**NOGRID, "num_format": "+0%;-0%;0%", "min": -.24, "max": .24, "major_unit": .08, "label_position": "low"}); c.set_y_axis({**NOGRID, "visible": False, "min": 0, "max": 1.15})
    ck.insert_chart(13, 25, c, {"object_position": 1})
    # 120 sessions before
    for i in range(120):
        for j, (h, src) in enumerate((("d", "Data!$A$5:$A$%d"), ("p", "Data!$C$5:$C$%d"))):
            ck.write_formula(20 + i, hc + 4 + j, f"=INDEX({src % (4 + len(px))},{POS}-{119 - i})", f(num_format="dd mmm yy" if j == 0 else "0.00"))
    c = wb.add_chart({"type": "scatter", "subtype": "straight"})
    c.add_series({"name": "Close, CHF", "categories": f"=Cockpit!${L(hc + 4)}$21:${L(hc + 4)}$140", "values": f"=Cockpit!${L(hc + 5)}$21:${L(hc + 5)}$140", "line": {"color": INK, "width": 2}})
    dress(c, "Share price over the 120 sessions before, CHF", 610, 250, False); c.show_hidden_data()
    c.set_x_axis({**NOGRID, "num_format": "mmm yy"}); c.set_y_axis({**AX, "num_format": "0"})
    ck.insert_chart(31, 25, c, {"object_position": 1})
    for rr in range(31, 46):
        ck.set_row(rr, 17)
    ck.set_row(31, 24); ck.merge_range(31, 1, 31, 23, "Four limits for that day", f(bold=True, font_size=13))
    hd = f(bold=True, bottom=2, bottom_color=INK)
    for a0, b0, t in ((1, 9, "Model"), (10, 14, "Limit"), (15, 19, "CHF"), (20, 23, "Held?")):
        ck.merge_range(32, a0, 32, b0, t, hd)
    for i, m in enumerate(MODELS):
        rr = 33 + i; ck.set_row(rr, 21); b = dict(bottom=1, bottom_color=LINE, bold=m == "Two clocks")
        for a0, b0, s, nf in ((1, 9, f'="{m}"', "@"), (10, 14, "=" + at("VaR " + m), "0.0%"), (15, 19, f"={at('VaR ' + m)}*Position", "#,##0"), (20, 23, f'=IF({at("Hit " + m)}=1,"✗ broken","✓ held")', "@")):
            ck.merge_range(rr, a0, rr, b0, "", f(**b)); ck.write_formula(rr, a0, s, f(num_format=nf, align="left", **b))
    ck.conditional_format(33, 20, 36, 23, {"type": "text", "criteria": "begins with", "value": "✗", "format": wb.add_format({"font_color": "#B3261E"})})
    ck.conditional_format(33, 20, 36, 23, {"type": "text", "criteria": "begins with", "value": "✓", "format": wb.add_format({"font_color": "#0A7D33"})})
    ck.set_row(38, 24); ck.merge_range(38, 1, 38, 23, "Over the whole test", f(bold=True, font_size=13))
    says = ['="Baseline: "&Duel!C9&" breaches, "&TEXT(Duel!C8,"0")&" expected, "&Duel!C10&" of them on results days."',
            '="Two clocks: "&Duel!F9&" breaches, "&Duel!F10&" on results days."',
            '="Results days are "&TEXT(\'Results days\'!C8,"0.0%")&" of sessions and "&TEXT(\'Results days\'!C9,"0%")&" of all variance."']
    for i, s in enumerate(says):
        ck.merge_range(39 + 2 * i, 1, 40 + 2 * i, 23, "", f()); ck.write_formula(39 + 2 * i, 1, s, f(text_wrap=True, font_size=11, valign="top"))
    ck.merge_range(46, 1, 46, G, f"Prices to {r.index[-1]:%d %B %Y}. Sources: Yahoo Finance, SEC EDGAR. Educational project, not investment advice.", note)

    # ---------------- duel
    head(du, 6, 1, ["Measure", *MODELS])
    par = lambda m: (R("Hit " + m), R("VaR " + m), R("ES " + m), R("Return"))
    ll = lambda n0, n1, p: f"(IF({n0}=0,0,{n0}*LN(1-{p}))+IF({n1}=0,0,{n1}*LN({p})))"
    hx = lambda m, k0, k1: (f"Engine!${c_['Hit ' + m]}${X}:${c_['Hit ' + m]}${Z - 1}", f"Engine!${c_['Hit ' + m]}${X + 1}:${c_['Hit ' + m]}${Z}")
    rowsd = [("Breaches expected", lambda m, c: f"COUNT({par(m)[0]})*(1-Confidence)", "0.0"),
             ("Breaches", lambda m, c: f"SUM({par(m)[0]})", "0"),
             ("of them on results days", lambda m, c: f"SUMPRODUCT({par(m)[0]}*{R('Results day')})", "0"),
             ("Count test, p-value (Kupiec)", lambda m, c: f"CHIDIST(MAX(0,-2*({ll(f'(COUNT({par(m)[0]})-{c}9)', c + '9', '(1-Confidence)')}-{ll(f'(COUNT({par(m)[0]})-{c}9)', c + '9', f'({c}9/COUNT({par(m)[0]}))')})),1)", "0.000"),
             ("Right number of breaches?", lambda m, c: f'IF({c}11>=0.05,"✓ yes","✗ no")', "@"),
             ("Cluster test, p-value (Christoffersen)", lambda m, c: f"CHIDIST(MAX(0,-2*({ll(f'({c}27+{c}29)', f'({c}28+{c}30)', f'(({c}28+{c}30)/SUM({c}27:{c}30))')}-{ll(c + '27', c + '28', f'({c}28/({c}27+{c}28))')}-IF({c}29+{c}30=0,0,{ll(c + '29', c + '30', f'({c}30/({c}29+{c}30))')}))),1)", "0.000"),
             ("Breaches spread out?", lambda m, c: f'IF({c}13>=0.05,"✓ yes","✗ no")', "@"),
             ("Average limit", lambda m, c: f"AVERAGE({par(m)[1]})", "0.0%"),
             ("Largest loss / limit", lambda m, c: f"SUMPRODUCT(MAX(-{par(m)[3]}/{par(m)[1]}))", '0.0"x"'),
             ("Average breach / shortfall forecast", lambda m, c: f"-SUMPRODUCT({par(m)[0]}*{par(m)[3]})/SUMPRODUCT({par(m)[0]}*{par(m)[2]})", "0.00"),
             ("Quantile loss, basis points", lambda m, c: f"SUMPRODUCT(((1-Confidence)-{par(m)[0]})*({par(m)[3]}+{par(m)[1]}))/COUNT({par(m)[0]})*10000", "0.00"),
             ("Fissler-Ziegel loss (lower is better)", lambda m, c: f"AVERAGE({R('Score ' + m)})", "0.000")]
    for i, (n, fn, nf) in enumerate(rowsd):
        rr = 7 + i; du.set_row(rr, 22); b = dict(bottom=1, bottom_color=LINE)
        du.write(rr, 1, n, f(bold=True, **b))
        for j, m in enumerate(MODELS):
            du.write_formula(rr, 2 + j, "=" + fn(m, L(2 + j)), f(num_format=nf, align="center", bg_color="#F1FAF8" if m == "Two clocks" else "#FFFFFF", **b))
    for rr in (11, 13):
        for ch_, cc, bg in (("✓", "#0A7D33", "#DFF2E4"), ("✗", "#B3261E", "#FBE1DF")):
            du.conditional_format(rr, 2, rr, 5, {"type": "text", "criteria": "begins with", "value": ch_, "format": wb.add_format({"font_color": cc, "bg_color": bg, "bold": True})})
    du.write(19, 1, "Fissler-Ziegel loss grades VaR and Expected Shortfall together. ✓ means the test does not reject the model at 5%.", note)
    c = wb.add_chart({"type": "scatter", "subtype": "straight"})
    xl = lambda t: (pd.Timestamp(t) - pd.Timestamp("1899-12-30")).days
    XD = {**NOGRID, "num_format": "yyyy", "min": xl("2014-01-01"), "max": xl("2027-01-01"), "major_unit": 730.5, "label_position": "low"}
    for m in MODELS[1:]:
        c.add_series({"name": m, "categories": "=" + R("Date"), "values": "=" + R("Lead " + m), "line": {"color": COLOR[m], "width": 2.5 if m == "Two clocks" else 1.75}})
    dress(c, "Points ahead of the baseline (higher is better)", 640, 400); c.set_x_axis(XD); c.set_y_axis({**AX, "num_format": "0"})
    du.insert_chart(6, 7, c, {"object_position": 1})
    h2(du, 24, 1, "Pairs of neighbouring days (input for the cluster test)"); head(du, 25, 1, ["Today, then tomorrow", *MODELS], 22)
    for i, (n, a_, b_) in enumerate((("calm, calm", 0, 0), ("calm, breach", 0, 1), ("breach, calm", 1, 0), ("breach, breach", 1, 1))):
        du.write(26 + i, 1, n, f())
        for j, m in enumerate(MODELS):
            u, v = hx(m, 0, 0); du.write_formula(26 + i, 2 + j, f"=COUNTIFS({u},{a_},{v},{b_})", it)
    yrs = [y for y in sorted(set(r.index.year[W0:])) if y > 2013]
    h2(du, 32, 1, "Breaches by year"); head(du, 33, 1, ["Year", *MODELS], 22)
    for i, y in enumerate(yrs):
        du.write(34 + i, 1, str(y), f(bold=True))
        for j, m in enumerate(MODELS):
            du.write_formula(34 + i, 2 + j, f"=COUNTIFS({R('Year')},{y},{R('Hit ' + m)},1)", f(num_format="0", align="center", border=2, border_color="#FFFFFF"))
    du.conditional_format(34, 2, 33 + len(yrs), 5, {"type": "2_color_scale", "min_color": "#FFF7F4", "max_color": "#F0906F"})

    # ---------------- regimes
    rg.write(6, 1, "Week", f(font_color=MUTED, font_size=9))
    for k in range(52):
        rg.write(6, 2 + k, k + 1 if k % 4 == 0 else "", f(font_color=MUTED, font_size=8, align="center"))
    for i, y in enumerate(yrs):
        rg.set_row(7 + i, 21); rg.write(7 + i, 1, str(y), f(bold=True))
        for k in range(52):
            rg.write_formula(7 + i, 2 + k, f'=IFERROR(AVERAGEIFS({R("T storm risk")},{R("Year")},{y},{R("Week")},{k + 1}),"")', f(num_format=";;;", border=1, border_color="#FFFFFF"))
    e1 = 7 + len(yrs)
    rg.conditional_format(7, 2, e1 - 1, 53, {"type": "3_color_scale", "min_type": "num", "mid_type": "num", "max_type": "num", "min_value": 0, "mid_value": .3, "max_value": .9, "min_color": "#D9EFEC", "mid_color": "#F6D9CF", "max_color": STORM})
    rg.write(e1, 1, "Green: calm week. Orange: storm week. Weekly average of the daily storm risk.", note)
    h2(rg, e1 + 2, 1, "Latest estimate")
    lp = lambda j: f"Parameters!${L(j)}${4 + NP}"
    for i, (n, s, nf) in enumerate((("Storm risk for the next session", f"Engine!{c_['T storm risk']}{Z + 1}", "0%"), ("Daily volatility when calm", lp(3), "0.0%"), ("Daily volatility in a storm", lp(4), "0.0%"),
                                    ("Average length of a calm spell, sessions", f"1/{lp(5)}", "0"), ("Average length of a storm, sessions", f"1/{lp(6)}", "0"))):
        rr = e1 + 3 + i; rg.set_row(rr, 20)
        rg.merge_range(rr, 1, rr, 14, n, f(bottom=1, bottom_color=LINE)); rg.merge_range(rr, 15, rr, 18, "", f(bottom=1, bottom_color=LINE)); rg.write_formula(rr, 15, "=" + s, f(num_format=nf, bold=True, align="center", bottom=1, bottom_color=LINE))
    c = wb.add_chart({"type": "scatter", "subtype": "straight"})
    c.add_series({"name": "Close, CHF", "categories": f"=Data!$A${5 + W0}:$A${4 + len(px)}", "values": f"=Data!$C${5 + W0}:$C${4 + len(px)}", "line": {"color": INK, "width": 1.5}})
    dress(c, "Share price, CHF", 760, 300, False); c.set_x_axis(XD); c.set_y_axis({**AX, "num_format": "0", "min": 0}); rg.insert_chart(e1 + 2, 21, c, {"object_position": 1})

    # ---------------- results days
    er = pd.read_csv(C.DATA / "earnings.csv", parse_dates=["date"]).query("scheduled").sort_values("date", ascending=False)
    head(rs, 6, 1, ["Results days since 2010", "Value"], 22)
    AR, AD = f"Engine!$C${F}:$C${Z}", f"Engine!$D${F}:$D${Z}"
    for i, (n, s, nf) in enumerate((("Share of sessions", f"SUM({AD})/COUNT({AR})", "0.0%"), ("Share of variance", f"SUMPRODUCT({AD}*{AR}^2)/SUMSQ({AR})", "0.0%"),
                                    ("Typical move", f"SQRT(SUMPRODUCT({AD}*{AR}^2)/SUM({AD}))", "0.0%"), ("Ordinary day", f"SQRT(SUMPRODUCT((1-{AD})*{AR}^2)/SUMPRODUCT(1-{AD}))", "0.0%"))):
        rs.write(7 + i, 1, n, f(bottom=1, bottom_color=LINE)); rs.write_formula(7 + i, 2, "=" + s, f(num_format=nf, bold=True, align="center", bottom=1, bottom_color=LINE))
    head(rs, 13, 1, ["First session after results", "Move", "Size", "Baseline limit", "Two-clock limit", "Baseline", "Two clocks", "SEC filing"])
    for i, q_ in enumerate(er.itertuples()):
        rr = 14 + i; b = dict(bottom=1, bottom_color=LINE, align="center"); k = f"MATCH($B{rr + 1},{dates},0)"
        on = q_.date >= r.index[W0]
        rs.write_datetime(rr, 1, q_.date, f(num_format="dd mmm yyyy", bottom=1, bottom_color=LINE, align="left"))
        rs.write_formula(rr, 2, f"=INDEX({AR},{k})", f(num_format="+0.0%;-0.0%", bold=True, **b)); rs.write_formula(rr, 3, f"=C{rr + 1}", f(**b))
        for j, m in enumerate(("Baseline", "Two clocks")):
            if on:
                rs.write_formula(rr, 4 + j, f"=-INDEX(Engine!${c_['VaR ' + m]}${F}:${c_['VaR ' + m]}${Z},{k})", f(num_format="0.0%", **b))
                rs.write_formula(rr, 6 + j, f'=IF(C{rr + 1}<{L(4 + j)}{rr + 1},"✗ broken","✓ held")', f(**b))
            else:
                rs.write(rr, 4 + j, "", f(**b)); rs.write(rr, 6 + j, "training", f(font_color=GREY, **b))
        rs.write_url(rr, 8, q_.source, f(font_color=RESULT, **b), "Open")
    zz = 13 + len(er)
    rs.conditional_format(14, 3, zz, 3, {"type": "data_bar", "bar_only": True, "bar_color": RESULT, "bar_negative_color": STORM, "bar_solid": True, "bar_no_border": True, "bar_axis_position": "middle", "bar_axis_color": GREY, "min_type": "num", "max_type": "num", "min_value": -.2, "max_value": .2})
    for ch_, cc in (("✓", "#0A7D33"), ("✗", "#B3261E")):
        rs.conditional_format(14, 6, zz, 7, {"type": "text", "criteria": "begins with", "value": ch_, "format": wb.add_format({"font_color": cc, "bold": True})})
    rs.freeze_panes(14, 0)

    # ---------------- position size
    for i, (n, nm, v, nf) in enumerate((("Risk budget per day", "RiskBudget", C.BUDGET, "0.0%"), ("Trade only if the target moves by", "TradeBand", .10, "0%"), ("Cost per trade", "TradeCost", .001, "0.00%"))):
        sz.write(5 + i, 1, n, f()); sz.write_number(5 + i, 2, v, f(num_format=nf, **inp)); wb.define_name(nm, f"='Position size'!$C${6 + i}")
    sz.set_row(5, 20); sz.set_row(6, 20)
    sz.write(9, 1, "Average two-clock position", f(bold=True)); sz.write_formula(9, 2, f"=AVERAGE({R('Size Two clocks')})", f(num_format="0.0%", bold=True, align="center"))
    sz.write(9, 3, "The constant portfolio holds the same average, for a fair comparison.", note)
    head(sz, 11, 1, ["Measure", "Two clocks", "Constant size"])
    n_ = f"COUNT({R('Return')})"
    for i, (n, fn, nf) in enumerate((("Return a year", lambda s, k: f"INDEX({R('Wealth ' + s)},{n_})^(252/{n_})-1", "0.0%"), ("Volatility a year", lambda s, k: f"STDEV({R('P&L ' + s)})*SQRT(252)", "0.0%"), ("Worst day", lambda s, k: f"MIN({R('P&L ' + s)})", "0.0%"),
                                     ("Largest fall", lambda s, k: f"SUMPRODUCT(MIN({R('Wealth ' + s)}/{R('Peak ' + s)}-1))", "0%"), ("Days over the budget", lambda s, k: f'COUNTIF({R("P&L " + s)},"<"&-RiskBudget)', "0"))):
        sz.set_row(12 + i, 22); sz.write(12 + i, 1, n, f(bold=True, bottom=1, bottom_color=LINE))
        for j, s in enumerate(("Two clocks", "constant")):
            sz.write_formula(12 + i, 2 + j, "=" + fn(s, j), f(num_format=nf, align="center", bottom=1, bottom_color=LINE))
    sz.merge_range(18, 1, 20, 5, "", f()); sz.write_formula(18, 1, '="Two clocks lost more than the budget on "&C17&" days, the constant position on "&D17&". It earned "&TEXT(C13,"0.0%")&" a year against "&TEXT(D13,"0.0%")&". A better limit is not a better investment."', f(text_wrap=True, font_size=11, valign="top"))
    c = wb.add_chart({"type": "scatter", "subtype": "straight"})
    for s, cc in (("Two clocks", CALM), ("constant", GREY)):
        c.add_series({"name": s.capitalize() if s != "constant" else "Constant size", "categories": "=" + R("Date"), "values": "=" + R("Wealth " + s), "line": {"color": cc, "width": 2}})
    dress(c, "Growth of 1 franc", 560, 360); c.set_x_axis(XD); c.set_y_axis({**AX, "num_format": "0", "min": 0}); sz.insert_chart(5, 7, c, {"object_position": 1})

    # ---------------- checks
    fc = model.forecasts(r, planned, P); t = score.table(r, planned, fc); s = score.sizing(r, fc)[2]
    head(chk, 6, 1, ["Figure", "Excel", "Python", "Difference", "Check"])
    items = [(f"Next session VaR, {m}", f"Engine!{c_['VaR ' + m]}{Z + 1}", fc[m, "VaR"].iloc[-1], "0.0000%") for m in MODELS]
    items += [(f"Next session ES, {m}", f"Engine!{c_['ES ' + m]}{Z + 1}", fc[m, "ES"].iloc[-1], "0.0000%") for m in MODELS]
    for k, (lab, col) in {9: ("Breaches", "Breaches"), 11: ("Kupiec p", "Kupiec p"), 13: ("Cluster p", "Clusters p"), 18: ("Quantile loss", "Quantile loss, bp"), 19: ("FZ loss", "FZ loss")}.items():
        items += [(f"{lab}, {m}", f"Duel!{L(2 + j)}{k}", float(t.loc[m, col]), "0.0000") for j, m in enumerate(MODELS)]
    items += [("Sizing: return a year, two clocks", "'Position size'!C13", s.loc["Two clocks", "Annual return"], "0.0000%"), ("Sizing: return a year, constant", "'Position size'!D13", s.loc["Constant size", "Annual return"], "0.0000%"),
              ("Sizing: largest fall, two clocks", "'Position size'!C16", s.loc["Two clocks", "Largest fall"], "0.0000%")]
    dflt = f"AND(ABS(Confidence-{C.LEVEL})<0.00001,ABS(RiskBudget-{C.BUDGET})<0.00001,ABS(TradeBand-0.1)<0.00001,ABS(TradeCost-0.001)<0.00001)"
    for i, (n, s_, v, nf) in enumerate(items):
        rr = 7 + i
        chk.write(rr, 1, n, f(bottom=1, bottom_color=LINE)); b = dict(bottom=1, bottom_color=LINE, align="center")
        chk.write_formula(rr, 2, "=" + s_, f(num_format=nf, **b)); chk.write_number(rr, 3, v, f(num_format=nf, font_color="#0000FF", **b)); chk.write_formula(rr, 4, f"=C{rr + 1}-D{rr + 1}", f(num_format="0.000000", **b))
        chk.write_formula(rr, 5, f'=IF({dflt},IF(ABS(E{rr + 1})<0.000001,"✓ match","✗ differs"),"inputs changed")', f(**b))
    chk.conditional_format(7, 5, 6 + len(items), 5, {"type": "text", "criteria": "begins with", "value": "✓", "format": wb.add_format({"font_color": "#0A7D33", "bold": True})})
    chk.conditional_format(7, 5, 6 + len(items), 5, {"type": "text", "criteria": "begins with", "value": "✗", "format": wb.add_format({"font_color": "#B3261E", "bold": True})})

    # ---------------- code
    for i, line in enumerate((C.ROOT / "src" / "model.py").read_text().splitlines()):
        t_ = line.strip(); cc = MUTED if t_.startswith(("#", '"""')) else RESULT if t_.startswith(("def ", "return", "import", "from ")) else INK
        code.write_number(6 + i, 1, i + 1, f(font_name="Consolas", font_size=9, font_color=GREY, bg_color=SOFT, align="right"))
        code.write_string(6 + i, 2, "  " + line, f(font_name="Consolas", font_size=9, font_color=cc, bg_color=SOFT))

    ck.print_area(0, 0, 46, G); du.print_area(0, 0, 47, 15); rg.print_area(0, 0, e1 + 18, 54); rs.print_area(0, 0, zz, 8); sz.print_area(0, 0, 25, 14)
    ck.activate(); wb.set_properties({"title": "Two Clocks of Risk: Logitech", "author": "Viacheslav Kosianchuk"}); wb.close()
    return C.BOOK


if __name__ == "__main__":
    print(build())
