"""Prices from Yahoo Finance, earnings releases from the SEC."""
import datetime as dt
from zoneinfo import ZoneInfo

import pandas as pd
import requests

import config as C

ZURICH = ZoneInfo("Europe/Zurich")
UNSCHEDULED = {"2023-01-12", "2025-04-11"}      # sales warning, outlook withdrawn: nobody could plan for these
# Three results releases carry other item codes in the SEC index
EXTRA = {"2010-10-28": "0001032975-10-000032", "2011-01-27": "0001032975-11-000003",
         "2019-10-22": "0001032975-19-000071"}


def fetch_prices(symbol, end):
    p = {"period1": int(pd.Timestamp(C.START, tz="UTC").timestamp()),
         "period2": int(pd.Timestamp(end, tz="UTC").timestamp()), "interval": "1d", "events": "div,split"}
    r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}", params=p, timeout=30,
                     headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    x = r.json()["chart"]["result"][0]
    tz = ZoneInfo(x["meta"]["exchangeTimezoneName"])
    idx = pd.to_datetime([dt.datetime.fromtimestamp(t, tz).date() for t in x["timestamp"]])
    q = x["indicators"]
    return pd.DataFrame({"close": q["quote"][0]["close"], "adj": q["adjclose"][0]["adjclose"]}, index=idx)


def fetch_earnings(trading_days, contact):
    """First Zurich session that could react to each quarterly release."""
    head = {"User-Agent": contact}
    main = requests.get(f"https://data.sec.gov/submissions/CIK{C.CIK}.json", headers=head, timeout=30).json()
    parts = [pd.DataFrame(main["filings"]["recent"])]
    for f in main["filings"]["files"]:
        parts.append(pd.DataFrame(requests.get(f"https://data.sec.gov/submissions/{f['name']}", headers=head, timeout=30).json()))
    a = pd.concat(parts)
    a = a[(a.form == "8-K") & a["items"].str.contains("2.02") & (a.filingDate >= "2010-01-01")]
    rows = {}
    for f in a.itertuples():
        t = pd.Timestamp(f.acceptanceDateTime).tz_convert(ZURICH).tz_localize(None)
        # SIX closes at 17:30, so an evening release moves the next session
        i = trading_days.searchsorted(t.normalize(), side="left" if t.hour < 17 else "right")
        if i < len(trading_days):
            rows[trading_days[i]] = f.accessionNumber
    for d, acc in EXTRA.items():
        rows[pd.Timestamp(d)] = acc
    out = pd.DataFrame({"date": list(rows), "accession": list(rows.values())}).sort_values("date")
    out["scheduled"] = ~out.date.dt.strftime("%Y-%m-%d").isin(UNSCHEDULED)
    out["source"] = [f"https://www.sec.gov/Archives/edgar/data/1032975/{a.replace('-', '')}/{a}-index.htm" for a in out.accession]
    return out


def update(contact, end=None):
    """Refresh data/. `contact` is the name and email the SEC asks for."""
    end = end or str(dt.date.today())
    px = fetch_prices(C.TICKERS["LOGN"], end)
    df = pd.DataFrame({"LOGN": px["adj"], "LOGN_close": px["close"]})
    df["SMI"] = fetch_prices(C.TICKERS["SMI"], end)["close"]
    df = df[df.index < end].dropna(subset=["LOGN"])
    df.index.name = "date"
    df.round(6).to_csv(C.DATA / "prices.csv")
    fetch_earnings(df.index, contact).drop(columns="accession").to_csv(C.DATA / "earnings.csv", index=False)


def load():
    px = pd.read_csv(C.DATA / "prices.csv", index_col="date", parse_dates=True)
    r = px["LOGN"].pct_change().dropna()
    e = pd.read_csv(C.DATA / "earnings.csv", parse_dates=["date"])
    planned = pd.Series(r.index.isin(e.date[e.scheduled]), index=r.index)
    return px, r, planned


def events(r, planned):
    """Days worth visiting: hand-checked surprises plus the largest earnings moves."""
    ev = pd.read_csv(C.DATA / "events.csv", parse_dates=["date"])
    e = pd.read_csv(C.DATA / "earnings.csv", parse_dates=["date"]).query("scheduled")
    big = r[planned].abs().nlargest(12).index
    e = e[e.date.isin(big)].assign(label="Quarterly results")
    out = pd.concat([ev, e[["date", "label", "source"]]])
    out["return"] = r.reindex(out.date).to_numpy()
    return out.sort_values("date").reset_index(drop=True)
