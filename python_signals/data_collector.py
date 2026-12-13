# C:\ProjectsCaronia\MissFortune\python_signals\data_collector.py
"""
Cron-style REST collector
─────────────────────────
• every cycle fetches the most-recent candles for ALL TFs in BINANCE_INT
• computes the same indicators the training script expects
• writes ONE fresh feature-row per TF into `trade_features`
"""

import os, time
from pathlib import Path

import pandas as pd
from binance.client import Client
from sqlalchemy     import create_engine, text

from features import add_indicators
from config   import SYMBOL, DB_PATH, BINANCE_INT, TF_CFG

# ───────────────────────── Binance client ─────────────────────────
API_KEY, API_SECRET = os.getenv("BINANCE_API_KEY"), os.getenv("BINANCE_API_SECRET")

client = Client(API_KEY, API_SECRET, testnet=True)         # ← test-net
client.FUTURES_URL = "https://testnet.binancefuture.com"

# ───────────────────────── DB set-up ──────────────────────────────
Path("data").mkdir(exist_ok=True)
engine = create_engine(DB_PATH)

# ───────────────────────── parameters ─────────────────────────────
LOOKBACK = 120            # candles per request (enough for diff/indicators)
SLEEP    = 15 * 60        # loop cadence — 15 m matches smallest TF

COL_KEEP = [              # columns needed by the model / trainer
    "timestamp", "price", "price_change", "rsi",
    "ema_slow", "ema_fast", "volume_ma",
    "imbalance", "vwap", "vol_5",
    "symbol", "tf",
]

# ───────────────────────── helpers ────────────────────────────────
def fetch_recent(symbol: str, interval: str, limit: int = LOOKBACK) -> pd.DataFrame:
    kl = client.futures_klines(symbol=symbol, interval=interval, limit=limit)
    df = pd.DataFrame(kl, columns=[
        "open_time","open","high","low","close","volume",
        "_1","_2","_3","_4","_5","_6"
    ])
    df["timestamp"] = pd.to_datetime(df["open_time"], unit="ms")

    NUM = ["open", "high", "low", "close", "volume"]
    df  = df[["timestamp", *NUM]]
    df[NUM] = df[NUM].astype(float)        # cast **only** numeric cols
    return df

def latest_imbalance(symbol: str) -> float:
    qry = "SELECT imbalance FROM orderbook_data WHERE symbol = :sym ORDER BY timestamp DESC LIMIT 1"
    with engine.connect() as conn:
        row = conn.execute(text(qry), {"sym": symbol}).fetchone()
    return float(row[0]) if row else 0.0

def append_feature_row(df_bars: pd.DataFrame, tf: str, symbol: str) -> None:
    cfg   = TF_CFG[tf]
    feats = add_indicators(
        df_bars,
        rsi      = cfg["rsi"],
        ema_fast = cfg["ema_fast"],
        ema_slow = cfg["ema_slow"],
        vol_ma   = cfg["vol_ma"],
    ).dropna().copy()

    last = feats.iloc[[-1]].copy()
    last["price"]  = last["close"]     # alias the col name used in training
    last["symbol"] = symbol
    last["tf"]     = tf
    last["imbalance"] = latest_imbalance(symbol)

    # keep / reorder
    out = last[COL_KEEP]
    out.to_sql("trade_features", engine, if_exists="append", index=False)
    ts = out["timestamp"].iat[0]
    print(f"[{symbol} – {tf}] wrote feature row at {ts}")

# ───────────────────────── main loop ──────────────────────────────
if __name__ == "__main__":
    while True:
        try:
            for tf, interval in BINANCE_INT.items():
                bars = fetch_recent(SYMBOL, interval)
                if not bars.empty:
                    append_feature_row(bars, tf, SYMBOL)
        except Exception as e:
            print("Collector error:", e)

        # order-book snapshot once per cycle (cheap)
        try:
            ob = client.futures_order_book(symbol=SYMBOL, limit=10)
            bids = ob["bids"]; asks = ob["asks"]
            bv = sum(float(b[1]) for b in bids)
            av = sum(float(a[1]) for a in asks)
            imb = (bv - av) / (bv + av) if bv + av else 0.0
            pd.DataFrame([{
                "timestamp": pd.Timestamp.utcnow(),
                "symbol":    SYMBOL,
                "bid_volume": bv,
                "ask_volume": av,
                "imbalance":  imb
            }]).to_sql("orderbook_data", engine, if_exists="append", index=False)
        except Exception as e:
            print("Order-book error:", e)

        time.sleep(SLEEP)
