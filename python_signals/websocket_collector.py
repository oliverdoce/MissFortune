# C:\ProjectsCaronia\MissFortune\python_signals\websocket_collector.py

"""
Real-time collector
───────────────────
• listens to futures aggTrade stream
• builds 15 m / 30 m / 1 h / 4 h / 1 d feature frames
• persists them and runs per-TF inference
"""
import os, json, threading, time
from pathlib   import Path
from typing    import Dict, Tuple
import joblib   

import pandas as pd
import websocket
from sqlalchemy import create_engine, text
from binance.client import Client

from features import add_indicators
from config   import BINANCE_INT, PRIMARY_TF, tf_to_pandas_rule
from config import TF_CFG 

# ────────────────────────── constants ────────────────────────────
API_KEY, API_SECRET = os.getenv("BINANCE_API_KEY"), os.getenv("BINANCE_API_SECRET")

COL_ORDER = [                       # <-- order used during training
    "price", "price_change", "rsi",
    "ema_slow", "ema_fast", "volume_ma",
    "imbalance", "vwap", "vol_5",
]

DB_PATH      = "sqlite:///data/trading_data.db"
SYMBOLS      = ["BTCUSDT"]                  # extend freely
MIN_TICKS    = 20                           # ticks required before first bar
PRIMARY_RULE = tf_to_pandas_rule(PRIMARY_TF)   # "15min"
ROLL_BUF_MAX = 20_000                       # memory cap

# load one model per TF (if it exists)
MODELS: Dict[str, object] = {
    tf: joblib.load(f"models/trade_model_{tf}.pkl")
    for tf in BINANCE_INT
    if Path(f"models/trade_model_{tf}.pkl").exists()
}

# ────────────────────────── setup ─────────────────────────────────
os.makedirs("data", exist_ok=True)
engine = create_engine(DB_PATH)

client_rest           = Client(API_KEY, API_SECRET, testnet=True)
client_rest.FUTURES_URL = "https://testnet.binancefuture.com"

# rolling tick buffers keyed by symbol
trade_buffer: Dict[str, pd.DataFrame] = {}

# state so we don’t spam identical prints
last_bar_ts: Dict[str, pd.Timestamp]          = {}
last_signal: Dict[Tuple[str, str], int]       = {}   # (symbol, tf) → last side

# ───────────────────── helper: warm-up buffer ────────────────────
WARMUP_BARS = 120  # one minute bars (~2 h) → enough for indicators

def preload_history(symbol: str) -> None:
    klines = client_rest.futures_klines(
        symbol=symbol,
        interval=Client.KLINE_INTERVAL_1MINUTE,
        limit=WARMUP_BARS
    )
    hist = pd.DataFrame([{
        "timestamp": pd.to_datetime(k[0], unit="ms", utc=True),
        "price":     float(k[4]),
        "quantity":  float(k[5]),
        "symbol":    symbol,
    } for k in klines])
    trade_buffer[symbol] = hist.tail(ROLL_BUF_MAX)

# ───────────────────── helper: build one frame ───────────────────
def frame_from_ticks(ticks: pd.DataFrame, rule: str, tf: str) -> pd.DataFrame:
    """
    ticks: DataFrame[timestamp, price, quantity]
    rule : pandas offset string ("15min", "30min", …)
    returns a **single-row** feature frame
    """
    ohlcv = (
        ticks
        .set_index("timestamp")
        .resample(rule)
        .agg({"price": "last", "quantity": "sum"})
        .dropna()
        .rename(columns={"price": "close", "quantity": "volume"})
    )

    # dummy O/H/L so any indicator requiring them works
    for col in ("open", "high", "low"):
        ohlcv[col] = ohlcv["close"]

    cfg = TF_CFG[tf]
    df  = add_indicators(
            ohlcv.reset_index(),
            rsi      = cfg["rsi"],
            ema_fast = cfg["ema_fast"],
            ema_slow = cfg["ema_slow"],
            vol_ma   = cfg["vol_ma"],
         )

    return df.tail(1)

# ───────────────────────── WebSocket I/O ─────────────────────────
def on_message(ws, message):
    msg = json.loads(message)
    if "data" not in msg or not msg["stream"].endswith("@aggTrade"):
        return

    t   = msg["data"]
    sym = t["s"]

    tick = pd.DataFrame([{
        "timestamp": pd.to_datetime(t["T"], unit="ms", utc=True),
        "price"    : float(t["p"]),
        "quantity" : float(t["q"]),
        "symbol"   : sym,
    }])

    # ── update buffer ────────────────────────────────────────────
    buf = trade_buffer.get(sym)
    buf = tick if buf is None or buf.empty else pd.concat([buf, tick], ignore_index=True)
    trade_buffer[sym] = buf.tail(ROLL_BUF_MAX)

    # persist raw trade
    tick.to_sql("live_trades", engine, if_exists="append", index=False)

    if len(buf) < MIN_TICKS:
        return

    ts_now  = tick.at[0, "timestamp"].floor(PRIMARY_RULE)
    if ts_now == last_bar_ts.get(sym):
        return                                   # still within same 15-min bar
    last_bar_ts[sym] = ts_now

    # ── build frames for every TF ───────────────────────────────
    frames: Dict[str, pd.DataFrame] = {"1h": frame_from_ticks(buf, PRIMARY_RULE, "1h")}
    for tf in ("1h", "4h", "1d"):
        rule = tf_to_pandas_rule(tf)
        frame = frame_from_ticks(buf, rule, tf)
        if not frame.empty:
            frames[tf] = frame

    # ── add latest order-book imbalance once ────────────────────
    with engine.connect() as conn:
        row_imbal = conn.execute(
            text("SELECT imbalance FROM orderbook_data "
                 "WHERE symbol = :sym ORDER BY timestamp DESC LIMIT 1"),
            {"sym": sym},
        ).fetchone()
    imbalance = row_imbal[0] if row_imbal else 0.0
    for f in frames.values():
        f["imbalance"] = imbalance

    # ── persist + inference per-TF ──────────────────────────────
    for tf, feat in frames.items():
        # 1) store
        row_out = feat[["timestamp", *COL_ORDER]].copy()
        row_out["symbol"] = sym
        row_out["tf"]     = tf
        row_out.to_sql("trade_features", engine, if_exists="append", index=False)

        # 2) predict
        mdl = MODELS.get(tf)
        if mdl is None:
            continue                         # model not trained yet
        X   = feat[COL_ORDER].values.astype(float)
        enc = int(mdl.predict(X)[0])         # 0/1/2
        side = (-1, 0, 1)[enc]
        tag  = {-1: "SELL", 0: "HOLD", 1: "BUY"}[side]

        # print only on change
        if last_signal.get((sym, tf)) != side:
            print(f"[{sym}  {tf:>2}] → {tag} ({side})")
            last_signal[(sym, tf)] = side

def on_error(ws, error):  print("WS error:", error)
def on_close(ws, *_):    print("WS closed")
def on_open(ws):         print("WS connection opened")

def start_ws(symbols, reconnect_delay: float = 5.0):
    stream = "/".join(f"{s.lower()}@aggTrade" for s in symbols)
    url    = f"wss://stream.binancefuture.com/stream?streams={stream}"

    def _run():
        while True:
            ws = websocket.WebSocketApp(
                url,
                on_open=on_open,
                on_message=on_message,
                on_error=on_error,
                on_close=on_close,
            )
            ws.run_forever()
            print(f"WS dropped — reconnecting in {reconnect_delay}s…")
            time.sleep(reconnect_delay)

    threading.Thread(target=_run, daemon=True).start()

# ─────────────────────────── entry-point ─────────────────────────
if __name__ == "__main__":
    for s in SYMBOLS:
        preload_history(s)
    start_ws(SYMBOLS)

    while True:      # keep main thread alive
        time.sleep(1)
