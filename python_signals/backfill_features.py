# C:\ProjectsCaronia\MissFortune\python_signals\backfill_features.py


"""
Download historic candles for **all** TFs in BINANCE_INT,
compute indicators + labels, and store into trade_features.
"""

import os, time
import pandas as pd
from sqlalchemy import create_engine
from binance.client import Client
from features import add_indicators
from config   import TF_CFG, BINANCE_INT, SYMBOL, DB_PATH

# ───────────────────────── Binance client (test-net) ────────────────────
class NoPingClient(Client):
    def ping(self):            # suppress ping on __init__
        return {"msg": "skipped"}

client = NoPingClient(
    os.getenv("BINANCE_API_KEY"),
    os.getenv("BINANCE_API_SECRET"),
    testnet=True,
)
client.FUTURES_URL = "https://testnet.binancefuture.com"

# ───────────────────────── DB prep ───────────────────────────────────────
os.makedirs("data", exist_ok=True)
engine = create_engine(DB_PATH)

# ───────────────────────── helpers ───────────────────────────────────────
def fetch_klines(symbol: str, interval: str,
                 start_ms: int, end_ms: int,
                 limit: int = 1000) -> list:
    """Loop over Binance paging until we exhaust the range."""
    out = []
    while True:
        kl = client.futures_klines(
            symbol=symbol, interval=interval,
            limit=limit, startTime=start_ms, endTime=end_ms
        )
        if not kl:
            break
        out.extend(kl)
        start_ms = kl[-1][0] + 1            # next page
        if len(kl) < limit:
            break
        time.sleep(0.20)                    # be nice
    return out


# ───────────────────────── back-fill loop ───────────────────────────────
DAYS_BACK = 1885
now_ms    = int(time.time() * 1000)
start_ms  = now_ms - DAYS_BACK * 24 * 60 * 60 * 1000

for tf, intv in BINANCE_INT.items():
    print(f"⏳ back-filling {tf}")
    kl = fetch_klines(SYMBOL, intv, start_ms, now_ms)
    if not kl:
        continue

    df = (
        pd.DataFrame(kl, columns=[
            "open_time","open","high","low","close","volume",
            "close_time","qav","num_trades","tbb","tbq","ignore"
        ])
        .assign(timestamp=lambda d: pd.to_datetime(d.open_time, unit="ms"))
        [["timestamp","open","high","low","close","volume"]]
    )

    # cast numeric columns only
    for col in ["open", "high", "low", "close", "volume"]:
        df[col] = df[col].astype(float)

    # ── write raw bars (optional) ───────────────────────────────
    df.to_sql("ohlcv", engine, if_exists="append", index=False)

    cfg  = TF_CFG[tf]

    feat = add_indicators(
            df.copy(),
            rsi      = cfg["rsi"],
            ema_fast = cfg["ema_fast"],
            ema_slow = cfg["ema_slow"],
            vol_ma   = cfg["vol_ma"],
          )

    feat["price_change"] = feat["close"].diff()
    feat["future_price"] = feat["close"].shift(-cfg["shift"])

    feat.dropna(inplace=True)

    labeller       = lambda r: 1 if r.future_price > r.close*(1+cfg["thresh"]) \
                          else -1 if r.future_price < r.close*(1-cfg["thresh"]) \
                          else 0
    feat["signal"] = feat.apply(labeller, axis=1)

    feat["price"]  = feat["close"]
    feat["symbol"] = SYMBOL
    feat["tf"]     = tf

    feat[[         # columns used by trainer
        "timestamp","price","price_change","rsi",
        "ema_slow","ema_fast","volume_ma","vwap","vol_5",
        "signal","symbol","tf"
    ]].to_sql("trade_features", engine, if_exists="append", index=False)

print("✅ back-fill complete for", len(BINANCE_INT), "time-frames")
