"""Rebuild outputs/. Usage: python run_analysis.py [--update "Name email"]"""
import logging
import sys

import pandas as pd

import config as C
from src import data, model, score

logging.getLogger("hmmlearn").setLevel(logging.ERROR)


def params():
    return {k: pd.read_csv(C.OUT / f"params_{k}.csv") for k in ("aware", "blind")}


def main():
    if "--update" in sys.argv:
        data.update(sys.argv[sys.argv.index("--update") + 1])
    px, r, planned = data.load()
    C.OUT.mkdir(exist_ok=True)
    first = r.iloc[:C.TRAIN][~planned.iloc[:C.TRAIN]]
    pd.Series({k: model.bic(first, k) for k in (2, 3, 4)}, name="BIC").rename_axis("states").to_csv(C.OUT / "state_choice.csv")
    for name, aware in (("aware", True), ("blind", False)):
        model.walk_forward(r, planned, aware).to_csv(C.OUT / f"params_{name}.csv", index=False)
    p = params()
    for lv in (.95, .975, .99):
        fc = model.forecasts(r, planned, p, lv)
        score.table(r, planned, fc, lv).to_csv(C.OUT / f"scoreboard_{lv * 1000:.0f}.csv", index_label="Model")
    score.sizing(r, model.forecasts(r, planned, p))[2].to_csv(C.OUT / "sizing.csv", index_label="Rule")


if __name__ == "__main__":
    main()
    pd.set_option("display.width", 250, "display.max_columns", 30)
    for f in sorted(C.OUT.glob("*.csv")):
        if "params" not in f.name:
            print("\n", f.name, "\n", pd.read_csv(f, index_col=0).round(4))
