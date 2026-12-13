# C:\ProjectsCaronia\MissFortune\python_signals\server.py


"""
Multi-TF prediction API
-----------------------
• /predict_bundle   → JSON with one prediction per TF **plus** a consensus vote
• /predict?tf=15m   → legacy single-TF endpoint (defaults to 15 min)
"""
from pathlib import Path
from enum    import IntEnum
from typing  import Dict

import logging, math, joblib, numpy as np, pandas as pd
from fastapi import FastAPI, HTTPException
from sqlalchemy import create_engine
from config  import SYMBOL, DB_PATH, BINANCE_INT
from sklearn.base import BaseEstimator

# ─────────────────────────── models & helpers ────────────────────────────
MODELS: Dict[str, BaseEstimator] = {
    tf: joblib.load(f"models/trade_model_{tf}.pkl")
    for tf in BINANCE_INT
    if Path(f"models/trade_model_{tf}.pkl").exists()
}
COL_ORDER = [
    "price", "price_change", "rsi",
    "ema_slow", "ema_fast", "volume_ma",
    "imbalance", "vwap", "vol_5",
]

def vector(row: pd.Series) -> np.ndarray:
    """Return **1×9** input vector in the order used during training."""
    return np.array([[row[c] for c in COL_ORDER]], dtype=float)

def majority_vote(sig_map: Dict[str, int]) -> int:
    """Weighted vote that favours higher-time-frame signals."""
    w = {"15m": 1, "30m": 1, "1h": 2, "4h": 3, "1d": 3}
    score = sum(sig_map[tf] * w.get(tf, 1) for tf in sig_map)
    return 1 if score >= 6 else -1 if score <= -6 else 0

# ─────────────────────────── DB + FastAPI ────────────────────────────────
engine = create_engine(DB_PATH)
app    = FastAPI()

class Signal(IntEnum):
    SELL = -1
    HOLD = 0
    BUY  = 1

def _clean(x: float | None) -> float:
    """Replace NaN / ±Inf / None with 0.0 so JSON serialises cleanly."""
    return 0.0 if x is None or math.isnan(x) or math.isinf(x) else float(x)

def latest_features(symbol: str, tf: str, lookback: int = 1_000) -> pd.Series:
    qry = """
        SELECT timestamp, price, price_change, rsi,
               ema_slow, ema_fast, volume_ma,
               imbalance, vwap, vol_5
        FROM   trade_features
        WHERE  symbol = :symbol
          AND  tf     = :tf
          AND  vol_5 IS NOT NULL
        ORDER  BY timestamp DESC
        LIMIT  :limit
    """
    df = pd.read_sql(
        qry, engine,
        params={"symbol": symbol, "tf": tf, "limit": lookback},
        parse_dates=["timestamp"],
    )
    if df.empty:
        raise ValueError(f"No feature rows yet for {symbol} – {tf}")
    if df["timestamp"].dt.tz is None:
        df["timestamp"] = df["timestamp"].dt.tz_localize("UTC")
    return df.sort_values("timestamp").iloc[-1]

# ───────────────────────────── endpoints ─────────────────────────────────
@app.get("/predict_bundle")
def predict_bundle(symbol: str = SYMBOL):
    results = {}
    for tf, mdl in MODELS.items():
        row  = latest_features(symbol, tf)
        X    = vector(row)
        enc  = int(mdl.predict(X)[0])                 # 0/1/2
        prob = float(mdl.predict_proba(X)[0][enc])
        results[tf] = {"signal": (-1, 0, 1)[enc], "prob": _clean(prob)}
    results["consensus"] = majority_vote({k: v["signal"] for k, v in results.items()})
    return results

@app.get("/predict")
def predict(symbol: str = SYMBOL, tf: str = "15m"):
    """Legacy single-TF endpoint (defaults to 15 min)."""
    if tf not in MODELS:
        raise HTTPException(404, detail=f"No model for TF {tf}")
    mdl  = MODELS[tf]
    row  = latest_features(symbol, tf)
    # ── freshness guard ────────────────────────────────────────────────
    age = (pd.Timestamp.utcnow() - row["timestamp"]).total_seconds()
    if age > 31 * 60:                                   # ~31 min
        raise HTTPException(503, detail="features are stale – collector down?")
    # ── inference ─────────────────────────────────────────────────────
    X     = vector(row)
    enc   = int(mdl.predict(X)[0])
    prob  = float(mdl.predict_proba(X)[0][enc])
    decoded = (-1, 0, 1)[enc]
    text    = { -1:"sell", 0:"hold", 1:"buy" }[decoded]
    return {
        "tf":         tf,
        "prediction": decoded,
        "signal":     text,
        "prob":       _clean(prob),
        "imbalance":  _clean(row["imbalance"]),
        "vol_5":      _clean(row["vol_5"]),
    }
