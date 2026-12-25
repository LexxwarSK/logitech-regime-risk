# Two Clocks of Risk: Logitech

A daily risk limit for **Logitech International** (SIX: LOGN) that reads two clocks at once: the market regime and the results calendar.

**Live dashboard:** https://logitech-regime-risk.streamlit.app

> **Question:** Which part of a stock's risk can you know the evening before?

![Time machine](docs/time-machine.png)

## The idea

Detecting market regimes with a hidden Markov model is a common theme on GitHub, for example [market-regime-detection](https://github.com/Sakeeb91/market-regime-detection) and [hidden-regime](https://pypi.org/project/hidden-regime/). Many of these projects turn regimes into an investment strategy. I use them for something else: a risk limit that can be tested.

Logitech adds a twist. Its largest moves are mostly scheduled.

- Quarterly results reach 1.6% of trading days and carry **23% of all variance** since 2010.
- **13 of the 20 largest moves** came on those days.
- A typical results day moves 8.3%. A typical ordinary day moves 2.0%.

So the model has two clocks:

1. **Regime.** A two-state Markov model estimates whether the share is calm or in a storm.
2. **Calendar.** Results days get their own distribution and are kept out of the regime estimate, so they are not mistaken for a storm.

## Does it work?

Each clock is tested alone and together. 99% limit, 3,267 days from December 2013 to December 2026, 33 breaches expected.

| | Calendar ignored | Calendar used |
| --- | --- | --- |
| **Regime ignored** | Baseline: 45 breaches, 11 on results days. Count test failed | 47 breaches, 0 on results days. Failed |
| **Regime used** | 32 breaches, 10 on results days. Passed | **Two clocks: 35 breaches, 0 on results days. Passed** |

- **Only the combination does both jobs:** the right number of breaches and no surprise on a day that was in the calendar.
- **It also has the best score.** The Fissler-Ziegel loss grades VaR and Expected Shortfall together. The gain over the baseline is significant at 95% (p = 0.02) and 97.5% confidence (p = 0.04), but **not at 99%** (p = 0.07).

### What does not work

- **The lead was built before 2022.** Since then the two clocks have lost ground to the baseline.
- **Surprises still hurt.** The worst breach was an unplanned sales warning on 12 January 2023: a 16.9% loss, 3.5 times the limit. For the baseline the worst was 2.9 times.
- **2020 was hard.** The model had 9 breaches that year.
- **A better limit is not a better investment.** Sizing the position by the limit cut the days beyond a 3% loss from 58 to 32, compared with a constant position of the same average size. Return fell from 13.0% to 7.4% a year, partly because the average results day was +2.4%. The largest fall was no smaller.

**Takeaway:** use it as a thermometer, not as a trading signal.

![Model duel](docs/duel.png)
![Results days](docs/results.png)

## Excel model

[`excel/Logitech_Two_Clocks.xlsx`](excel/Logitech_Two_Clocks.xlsx) runs the regime model in plain Excel formulas. Type a date on the first sheet and see the evening before, the four limits and what happened next.

![Excel cockpit](docs/excel.png)

- About 227,000 live formulas: the Markov filter, a Newton solver for the VaR, the backtest and the position rule.
- Only the quarterly Markov parameters come from Python.
- The `Checks` sheet compares 31 figures with Python. All match.

## Method

- **Regime model:** two-state Gaussian hidden Markov model, refitted every 63 sessions on past data only. Two states were chosen by BIC on the first 1,000 days, before the test starts.
- **Forecast:** each evening the filter gives the chance of a storm tomorrow. VaR and Expected Shortfall come from the mixture of the calm and storm distributions.
- **Results days:** a normal distribution whose size comes from earlier results days. No model update on that day.
- **Baseline:** historical simulation over 250 days.
- **Tests:** Kupiec, Christoffersen, quantile loss, Fissler-Ziegel loss, Diebold-Mariano with Newey-West errors.

## Run it

```bash
pip install -r requirements.txt
streamlit run app.py
```

Rebuild everything:

```bash
pip install -r requirements-dev.txt
python run_analysis.py --update "Your Name your@email"   # the SEC asks for a contact
python excel/build_excel.py
pytest
```

A rebuilt workbook shows its numbers after Excel opens and recalculates it. The workbook test needs those saved values.

## Structure

```
app.py              dashboard, five pages
config.py           settings
run_analysis.py     refits the model, writes outputs/
src/data.py         prices, SEC filing dates
src/model.py        Markov filter, mixture VaR, four forecasts
src/score.py        tests, scoring rules, position rule
src/charts.py       charts
excel/              workbook and its builder
data/               prices, 68 results dates with SEC links, events
tests/              eight checks, including look-ahead and Excel against Python
```

## Data and limits

- **Sources:** Yahoo Finance prices to 23 December 2026, SEC EDGAR filing times.
- **Results dates:** SEC acceptance time decides which Zurich session could react first. Three releases filed under other codes were added by hand.
- **Assumption:** results dates are treated as known the day before. Logitech announces them in advance.
- **Not scheduled, so treated as surprises:** the sales warning of January 2023 and the withdrawn outlook of April 2025.
- **Small sample:** 52 results days in the test. At 99% that is half an expected breach, so zero breaches there is weak evidence that the limit is right. It may be too wide.
- One stock, no liquidity cost, cash earns nothing.

Educational project, not investment advice.

**Author:** Viacheslav Kosianchuk
