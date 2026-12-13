# C:\ProjectsCaronia\MissFortune\python_signals\backtestFixed.py

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import joblib
from sqlalchemy import create_engine
from config import RSI_WINDOW, EMA_FAST, EMA_SLOW

# ───────── 1) Load raw features & model ─────────────────────────────────
engine = create_engine("sqlite:///data/trading_data.db")
features = ["price","price_change","rsi","ema_slow","ema_fast","volume_ma","imbalance","vwap","vol_5"]
model   = joblib.load("models/trade_model.pkl")

# ───────── 2) Fixed-size backtest ────────────────────────────────────────
FIXED_USDT_PER_TRADE = 1000.0
TAKER_FEE_RATE      = 0.0005  # 0.05%
MAKER_FEE_RATE      = 0.0002  # 0.02%
TP_PCT              = 0.006    # 5.0%
SL_PCT              = 0.005   # 0.50%
MIN_CONF            = 0.50    # filter low-confidence signals

# ───────── 3) load & label forward-price ────────────────────────────
SHIFT = 60

df = (
    pd.read_sql_table("trade_features", engine, parse_dates=["timestamp"] )
      .sort_values("timestamp")
)
df["future_price"] = df["price"].shift(-SHIFT)
df = df.dropna(subset=["future_price"])

# model preds
df_features = df[features].astype(np.float32)
proba = model.predict_proba(df_features)
preds = model.predict(df_features)

# decode mapping
enc2read = np.array([-1, 0, 1])
read2enc = {r: i for i,r in enumerate(enc2read)} 

buy_enc  = read2enc[1]    # 2
sell_enc = read2enc[-1]

classes = list(model.classes_)   # e.g. [0,1,2]
col_buy  = classes.index(buy_enc)
col_sel  = classes.index(sell_enc)

side     = enc2read[preds]
p_edge = np.where(side==1, proba[:,col_buy],
         np.where(side==-1, proba[:,col_sel], 0.5))

walk = df.copy()
walk["side"]   = side
walk["p_edge"] = p_edge

# ───────── 4) simulate fixed-size trades ────────────────────────────
def simulate_fixed(df):
    bal = 10000.0
    curve = []
    for _, row in df.iterrows():
        s, entry, fut, p_edge = row["side"], row["price"], row["future_price"], row["p_edge"]
        if s==0 or p_edge<MIN_CONF:
            curve.append(bal); continue
        # determine quantity based on fixed USDT
        qty = FIXED_USDT_PER_TRADE / entry
        not1 = entry * qty
        # taker fee
        bal -= not1 * TAKER_FEE_RATE
        # check exit
        hit_tp = (s==1 and fut>entry*(1+TP_PCT)) or (s==-1 and fut<entry*(1-SL_PCT))
        exit_px = (entry*(1+TP_PCT) if hit_tp and s==1 else
                   entry*(1-SL_PCT) if hit_tp and s==-1 else
                   entry*(1-SL_PCT) if s==1 else entry*(1+SL_PCT))
        not2 = exit_px * qty
        pnl = (not2 - not1)*s
        bal += pnl
        # maker fee
        bal -= not2 * MAKER_FEE_RATE
        curve.append(bal)
    return pd.Series(curve, index=df.index)

# run and plot
curve = simulate_fixed(walk)

ax = curve.reset_index(drop=True).plot(
    figsize=(6,3), title=f"Equity · fixed $30/trade · TP={TP_PCT*100:.2f}% / SL={SL_PCT*100:.2f}%"
)
ax.set_xlabel("step"); ax.set_ylabel("USDT")
plt.tight_layout(); plt.show()

print(f"Final balance: {curve.iat[-1]:.2f}  ({curve.iat[-1]/curve.iat[0]-1:+.1%})")
