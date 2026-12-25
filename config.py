"""Project settings."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA, OUT = ROOT / "data", ROOT / "outputs"
BOOK = ROOT / "excel" / "Logitech_Two_Clocks.xlsx"

TICKERS = {"LOGN": "LOGN.SW", "SMI": "^SSMI"}
CIK = "0001032975"                 # Logitech at the US SEC
START = "2010-01-01"

POSITION = 100_000                 # CHF
LEVEL = 0.99
WINDOW = 250                       # days, historical simulation
TRAIN = 1000                       # days before the first forecast
REFIT = 63                         # trading days between model refits
BUDGET = 0.03                      # position sizing: 99% VaR may cost at most 3% of capital
MODELS = ["Baseline", "Calendar only", "Regime only", "Two clocks"]
