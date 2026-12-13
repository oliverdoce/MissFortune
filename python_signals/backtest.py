# C:\ProjectsCaronia\MissFortune\python_signals\backtest.py
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import joblib
from sqlalchemy import create_engine

# ───────── 1) Load raw features & model ─────────────────────────────────
engine = create_engine("sqlite:///data/trading_data.db")
features = ["price","price_change","rsi","ema_slow","ema_fast","volume_ma","imbalance","vwap","vol_5"]
model   = joblib.load("models/trade_model.pkl")

# ───────── 2) Kelly helper ───────────────────────────────────────────────
def kelly_fraction(p, R, damp=0.10, f_max=0.01, edge_floor=2e-3):
    edge = p * R - (1 - p)
    if edge < edge_floor:
        return 0.0
    f_raw = edge / R
    return max(0.0, min(f_raw * damp, f_max))

# ───────── 3) Walk-forward simulator ────────────────────────────────────
def simulate(df, *,
             tp, sl,
             damp, f_max, edge_floor,
             min_conf,
             taker_fee, maker_fee):
    bal = 1_000.0
    curve = []
    for _, row in df.iterrows():
        s, entry, fut, p_edge = row["side"], row["price"], row["future_price"], row["p_edge"]
        if s == 0 or p_edge < min_conf:
            curve.append(bal); continue

        # net reward/risk fractions
        tf, mf = taker_fee, maker_fee
        net_tp = tp - (tf + mf)
        net_sl = sl + (tf + mf)
        if net_tp <= 0 or net_sl <= 0:
            curve.append(bal); continue

        R = net_tp / net_sl
        f = kelly_fraction(p_edge, R, damp, f_max, edge_floor)
        risk = bal * f
        if risk < 1:
            curve.append(bal); continue

        size      = risk / entry
        not1      = entry * size
        # entry fee
        bal       -= not1 * tf

        # decide exit
        hit_tp     = (s==1 and fut > entry*(1+tp)) or (s==-1 and fut < entry*(1-sl))
        exit_px    = (entry*(1+tp) if s==1 and hit_tp else
                      entry*(1-sl) if s==-1 and hit_tp else
                      entry*(1-sl) if s==1 else entry*(1+sl))
        not2       = exit_px * size

        # pnl + exit fee
        bal       += (not2 - not1) * s
        bal       -= not2 * mf

        curve.append(bal)

    return bal, pd.Series(curve, index=df.index)


# ───────── 4) Search grids ───────────────────────────────────────────────
#SHIFT_LIST    = [1, 3, 5]
#TP_LIST       = [0.002,0.0035,0.005,0.007,0.01]
#SL_LIST       = [0.001,0.002,0.003,0.005]
#DAMPS         = [0.05, 0.10, 0.20]
#F_MAXES       = [0.005, 0.01, 0.02]
#FLOORS        = [1e-3, 2e-3, 5e-3]
#MIN_CONF_LIST = [0.52, 0.55, 0.60]

#SHIFT_LIST    = [3, 5]
#TP_LIST       = [0.006]
#SL_LIST       = [0.0008]
#DAMPS         = [0.05, 0.10, 0.20]
#F_MAXES       = [0.005, 0.01, 0.02]
#FLOORS        = [1e-3, 2e-3, 5e-3]
#MIN_CONF_LIST = [0.55, 0.70, 0.80]

SHIFT_LIST    = [60]
TP_LIST       = [0.006]
SL_LIST       = [0.005]
DAMPS         = [0.05]
F_MAXES       = [0.02]
FLOORS        = [1e-3]
MIN_CONF_LIST = [0.80]

TAKER_FEE = 0.0005
MAKER_FEE = 0.0002

best = {
    "shift":None, "tp":None, "sl":None,
    "damp":None, "f_max":None, "edge_floor":None,
    "min_conf":None, "final_bal":-1e9
}

for SHIFT in SHIFT_LIST:
    # load & label forward‐price
    df = (pd.read_sql_table("trade_features", engine, parse_dates=["timestamp"])
            .sort_values("timestamp"))
    df["future_price"] = df["price"].shift(-SHIFT)
    df = df.dropna(subset=["future_price"])
    X = df[features].astype(np.float32)

    # model preds
    proba = model.predict_proba(X)
    preds = model.predict(X)
    enc2read = np.array([-1, 0, 1])
    read2enc = {r:e for e,r in enumerate(enc2read)}

    col_buy = read2enc[ 1]
    col_sel = read2enc[-1]
    side = enc2read[preds]
    p_edge = np.where(side==1, proba[:,col_buy],
              np.where(side==-1,proba[:,col_sel],0.5))

    walk = df.copy()
    walk["side"]   = side
    walk["p_edge"] = p_edge

    # now grid TP/SL, Kelly, confidence
    for tp in TP_LIST:
      for sl in SL_LIST:
        for damp in DAMPS:
          for f_max in F_MAXES:
            for floor in FLOORS:
              for min_conf in MIN_CONF_LIST:
                bal, _ = simulate(
                  walk,
                  tp=tp, sl=sl,
                  damp=damp, f_max=f_max, edge_floor=floor,
                  min_conf=min_conf,
                  taker_fee=TAKER_FEE, maker_fee=MAKER_FEE
                )
                print(f"SHIFT={SHIFT}, TP={tp:.4f}, SL={sl:.4f}, "
                      f"damp={damp:.2f}, f_max={f_max:.3f}, "
                      f"efloor={floor:.3f}, min_conf={min_conf:.2f} → "
                      f"{bal:,.2f} USDT")
                if bal > best["final_bal"]:
                    best.update(
                      shift=SHIFT, tp=tp, sl=sl,
                      damp=damp, f_max=f_max, edge_floor=floor,
                      min_conf=min_conf,
                      final_bal=bal
                    )

# ───────── 5) Report & plot ────────────────────────────────────────────
print("🏆 Best params:", best)

# rebuild and plot equity
SHIFT = best["shift"]
df = (pd.read_sql_table("trade_features", engine, parse_dates=["timestamp"])
       .sort_values("timestamp"))
df["future_price"] = df["price"].shift(-SHIFT)
df = df.dropna(subset=["future_price"])
X = df[features].astype(np.float32)
proba = model.predict_proba(X)
preds = model.predict(X)
enc2read = np.array([-1, 0, 1])
read2enc = {r:e for e,r in enumerate(enc2read)}

col_buy = read2enc[ 1]
col_sel = read2enc[-1]
side     = enc2read[preds]
p_edge   = np.where(side==1, proba[:,col_buy],
            np.where(side==-1,proba[:,col_sel],0.5))

walk = df.copy()
walk["side"]   = side
walk["p_edge"] = p_edge

_, equity = simulate(
    walk,
    tp=best["tp"], sl=best["sl"],
    damp=best["damp"], f_max=best["f_max"],
    edge_floor=best["edge_floor"],
    min_conf=best["min_conf"],
    taker_fee=TAKER_FEE, maker_fee=MAKER_FEE
)

ax = equity.reset_index(drop=True).plot(
    figsize=(6,3),
    title=(
      f"Equity · SHIFT={best['shift']}  "
      f"TP={best['tp']:.4f}  SL={best['sl']:.4f}  "
      f"damp={best['damp']}  f_max={best['f_max']}  "
      f"efloor={best['edge_floor']}  conf={best['min_conf']}"
    ),
    logy=True
)
ax.set_xlabel("step"); ax.set_ylabel("USDT")
plt.tight_layout(); plt.show()

print(f"Final balance: {equity.iat[-1]:,.2f}  "
      f"({equity.iat[-1]/equity.iat[0]-1:+.1%})")

