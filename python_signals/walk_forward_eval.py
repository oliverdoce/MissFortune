# C:\ProjectsCaronia\MissFortune\python_signals\walk_forward_eval.py

"""
Calendar & rolling walk-forward evaluation for MissFortune
----------------------------------------------------------

• Single split (tail 3 m out-of-sample):
      $ python walk_forward_eval.py --months-oos 3 --visual

• Rolling W-F, re-train every 4 w on a 6 m window:
      $ python walk_forward_eval.py --rolling --train-window 6 --step-weeks 4
"""
from __future__ import annotations
import argparse, sys
from collections import deque
from xgboost import XGBClassifier  

import joblib, numpy as np, pandas as pd, matplotlib.pyplot as plt
from sqlalchemy import create_engine

# ─── strategy knobs (copy from last back-test) ───────────────────────────────
DB_PATH    = "sqlite:///data/trading_data.db"
MODEL_PATH = "models/trade_model.pkl"

SHIFT   = 60            # label look-ahead in *bars*
TP_PCT  = 0.006
SL_PCT  = 0.006

KELLY_DAMP = 0.05
KELLY_FMAX = 0.02
EDGE_FLOOR = 1e-3
MIN_CONF   = 0.85
MAX_RISK_FRACTION = 1    # never lock >20 % of equity

TAKER_FEE = 0.0004
MAKER_FEE = 0.0002

FEATURES = ["price","price_change","rsi","ema_slow","ema_fast",
            "volume_ma","imbalance","vwap","vol_5"]

# ────────────────────────── helpers ─────────────────────────────────────────
def kelly_fraction(p: float, R: float,
                   *, damp=KELLY_DAMP, f_max=KELLY_FMAX,
                   floor=EDGE_FLOOR) -> float:
    edge = p*R - (1-p)
    if edge < floor:
        return 0.0
    return max(0.0, min(edge/R * damp, f_max))


def attach_signals(df: pd.DataFrame, model) -> pd.DataFrame:
    X      = df[FEATURES].astype(np.float32)
    proba  = model.predict_proba(X)          # shape (n, 2)
    p_long = proba[:, 1]                     # P(class 1 = LONG)

    # simple decision rule:  ≥0.5 → long,  <0.5 → short
    side   = np.where(p_long >= 0.5,  1, -1)
    p_edge = np.where(side == 1, p_long, 1.0 - p_long)

    out = df.copy()
    out["side"]   = side
    out["p_edge"] = p_edge
    return out


# ─── simulator that also logs each trade for plotting ───────────────────────
def simulate_and_log(df: pd.DataFrame) -> tuple[pd.Series, list[dict]]:
    """
    Run the one-trade-at-a-time simulator and return:

        • equity  –  Series aligned bar-for-bar with `df`
        • trades  –  list of dictionaries (for plotting later)

    The Series now has **exactly the same length** as `df`
    so `pd.Series(..., index=df.index)` no longer errors.
    """
    equity  : list[float] = []
    trades  : list[dict]  = []

    bal_free = bal_tot = 1_000.0
    open_trades: deque[
        tuple[int, float, float, int, float, int]
    ] = deque()                       # (release_i, stake, qty, side, entry_px, open_i)

    R    = TP_PCT / SL_PCT
    LOT_SIZE   = 0.0001          # 0.0001 BTC
    SLIPPAGE   = 0.0002          # 2 bp each side
    rows = df.reset_index(drop=True)

    # ──────────────────────────────────────────────────────────────────────
    for i, r in rows.iterrows():

        # 1) release trades whose exit-bar is 'i' --------------------------
        while open_trades and open_trades[0][0] == i:
            _, stake, qty, s, entry_px, open_i = open_trades.popleft()

            exit_raw = r.price
            exit_px  = exit_raw * (1 - SLIPPAGE if s==1 else 1 + SLIPPAGE)
            pnl     = (exit_px - entry_px) * qty * s
            fees    = entry_px * qty * TAKER_FEE + exit_px * qty * MAKER_FEE
            bal_free += stake + pnl - fees

            trades.append(dict(
                open_i=open_i, close_i=i, side=s,
                entry=entry_px, exit=exit_px,
                tp_hit=(s ==  1 and exit_px >= entry_px * (1 + TP_PCT)) or
                       (s == -1 and exit_px <= entry_px * (1 - SL_PCT))
            ))

        bal_tot = bal_free

        # 2) risk gate -----------------------------------------------------
        if bal_tot == 0 or (
            sum(stk for _, stk, *_ in open_trades) > MAX_RISK_FRACTION * bal_tot
        ):
            equity.append(bal_tot)
            continue

        # 3) new trade decision -------------------------------------------
        s, entry_raw, fut, p = r.side, r.price, r.future_price, r.p_edge
        entry = entry_raw * (1 + SLIPPAGE if s==-1 else 1 - SLIPPAGE)
        if s == 0 or p < MIN_CONF:
            equity.append(bal_tot)
            continue

        f = kelly_fraction(p, R)
        stake = bal_free * f
        if stake < 1:
            equity.append(bal_tot)
            continue
        bal_free -= stake

        qty = stake / entry
        qty  = np.floor(qty / LOT_SIZE) * LOT_SIZE
        if qty == 0:                      # after rounding nothing left
            bal_free += stake
            equity.append(bal_tot)
            continue
        open_trades.append((i + SHIFT, stake, qty, s, entry, i))
        equity.append(bal_tot)

    # ──────────────────────────────────────────────────────────────────────
    # 4) flush still-open trades and append ONE extra equity point
    while open_trades:
        _, stake, *_ = open_trades.popleft()
        bal_free += stake            # reclaim locked capital
    bal_tot = bal_free               # final realised balance

    # --- new: timestamp (or integer) for the extra bar --------------------
    if isinstance(df.index, pd.DatetimeIndex):
        extra_idx = df.index[-1] + (df.index[-1] - df.index[-2])
    else:                               # RangeIndex / Int64Index fallback
        extra_idx = df.index[-1] + 1

    equity.append(bal_tot)              # one extra value

    # build the Series first …
    equity_series = pd.Series(
        equity,
        index=df.index.append(pd.Index([extra_idx]))
    )

    # … and return the *pair*  (equity, trades)
    return equity_series, trades


# ─── candlestick + indicators + trade markers plot --------------------------
def plot_visual(df: pd.DataFrame, equity: pd.Series, trades):
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots
    import numpy as np

    MAIN_H, RSI_H, EQ_H = 0.85, 0.08, 0.07     # 85 % for candles
    FIG_H_PX            = 3_000                # ↑ more vertical pixels

    # ── work out a sensible candle-body width ────────────────────────────
    if len(df) > 1:
        # median distance between consecutive bars → seconds → ms
        bar_spacing_ms = (
            df["timestamp"].diff()
              .dropna()
              .dt.total_seconds()
              .median() * 1000.0
        )
    else:                                               # fallback for 1-row df
        bar_spacing_ms = 60_000.0                       # 1 minute
    bar_width = int(bar_spacing_ms * 0.80)                 # 80 % of gap

    # ── 1) canvas: candles │ RSI │ equity
    fig = make_subplots(
        rows=3, cols=1, shared_xaxes=True,
        row_heights=[MAIN_H, RSI_H, EQ_H], vertical_spacing=0.02
    )

    lo, hi = df["low"].min(), df["high"].max()
    pad    = (hi - lo) * 0.05                  # 5 % head-/foot-room
    fig.update_yaxes(range=[lo - pad, hi + pad], row=1, col=1)
    
    # ---- OHLC candles ------------------------------------------------------
    fig.add_trace(
        go.Candlestick(
            x=df["timestamp"],
            open =df["open"],
            high =df["high"],
            low  =df["low"],
            close=df["price"],
            increasing_line_width=2,           # ← back to 2 px
            decreasing_line_width=2,
            whiskerwidth=0.9,                  # ← max wick thickness
            name="OHLC"
        ),
        row=1, col=1
    )
    
    fig.update_traces(
        selector=dict(type="candlestick"),
        increasing=dict(line=dict(width=4)),   #  ← outline thickness (px)
        decreasing=dict(line=dict(width=4)),                        #  ← wick thickness (0–1, default = 0.2)
    )


    # ---- EMA fast / slow + VWAP -------------------------------------------
    for col, lbl, clr in [("ema_fast","EMA fast","cyan"),
                          ("ema_slow","EMA slow","orange"),
                          ("vwap"    ,"VWAP"    ,"purple")]:
        fig.add_trace(go.Scatter(x=df["timestamp"], y=df[col],
                                 mode="lines", name=lbl,
                                 line=dict(color=clr)),
                      row=1,col=1)

    # ── 2) trades: entry ○, exit △/▽, connecting dashed segment -------------
    entry_x, entry_y, entry_col = [], [], []
    exit_x , exit_y , exit_symb , exit_col = [], [], [], []
    seg_x  , seg_y  , seg_col  = [], [], []

    for t in trades:
        open_idx , close_idx = t["open_i"], t["close_i"]
        side      = t["side"]
        win       = t["tp_hit"]

        # --- colours & glyphs
        c = "green" if win else "red"
        exit_shape = "triangle-up"  if (side==-1) else "triangle-down"

        # --- coordinates
        ts_entry = df.at[open_idx , "timestamp"]
        ts_exit  = df.at[close_idx, "timestamp"]
        px_entry = t["entry"]
        px_exit  = t["exit"]

        # markers ------------------------------------------------------------
        entry_x.append(ts_entry); entry_y.append(px_entry); entry_col.append(c)
        exit_x .append(ts_exit ); exit_y .append(px_exit ); exit_col .append(c)
        exit_symb.append(exit_shape)

        # connecting segment (use NaN separators so one trace is enough) -----
        seg_x += [ts_entry, ts_exit , None]
        seg_y += [px_entry, px_exit , None]
        seg_col.append(c)            # keep colours parallel list (same length*)

    # One scatter for *all* entry circles
    fig.add_trace(go.Scatter(
        x=entry_x, y=entry_y,
        mode="markers", marker=dict(color=entry_col,size=8,symbol="circle-open"),
        name="Entry"), row=1,col=1)

    # One scatter for *all* exits (mixed glyphs)
    fig.add_trace(go.Scatter(
        x=exit_x, y=exit_y,
        mode="markers", marker=dict(color=exit_col,size=10,symbol=exit_symb),
        name="Exit"), row=1,col=1)

    # One scatter for the dashed “holding-time” segments
    fig.add_trace(go.Scatter(
        x=seg_x, y=seg_y,
        mode="lines", line=dict(color="rgba(255,255,255,0.3)", dash="dot"),
        hoverinfo="skip", showlegend=False),  # keeps legend clean
        row=1,col=1)

    # ── 3) RSI panel --------------------------------------------------------
    fig.add_trace(go.Scatter(
        x=df["timestamp"], y=df["rsi"], mode="lines", name="RSI",
        line=dict(color="white")), row=2,col=1)
    fig.update_yaxes(range=[0,100], row=2,col=1)

    # ── 4) Equity panel -----------------------------------------------------
    fig.add_trace(go.Scatter(
        x=df["timestamp"], y=equity, mode="lines", name="Equity",
        line=dict(color="lime")), row=3,col=1)

    # ── 5) layout & interaction --------------------------------------------
    fig.update_layout(
        template  ="plotly_dark",
        height    =FIG_H_PX,         # ← taller figure
        hovermode ="x unified",
        margin    =dict(l=40, r=20, t=40, b=40),
        legend    =dict(orientation="h", y=-0.12),
    )
    fig.show()


# ─── CLI & main loop ─────────────────────────────────────────────────────────
def cli():
    p = argparse.ArgumentParser()
    p.add_argument("--months-oos", type=int, default=3)
    p.add_argument("--rolling", action="store_true")
    p.add_argument("--train-window", type=int, default=6)
    p.add_argument("--step-weeks",  type=int, default=4)
    p.add_argument("--plot",   action="store_true",
                   help="plot equity only (old behaviour)")
    p.add_argument("--visual", action="store_true",
                   help="full visualisation: candles, indicators, trades, equity")
    return p.parse_args()


def main():
    a   = cli()
    eng = create_engine(DB_PATH)

    # ------------------------------------------------------------------
    # 1) load features table just once and sort by time
    # ------------------------------------------------------------------
    df = (pd.read_sql_table("trade_features", eng, parse_dates=["timestamp"])
            .sort_values("timestamp"))

    # -- build look-ahead price ---------------------------------------
    df["future_price"] = df["price"].shift(-SHIFT)
    df = df[df["future_price"].notna()]

    # ------------------------------------------------------------
    # add signal column if it’s missing
    # ------------------------------------------------------------
    if "signal" not in df.columns:
        up_th = 1 + TP_PCT
        dn_th = 1 - TP_PCT
        df["signal"] = np.select(
            [df["future_price"] >= df["price"] * up_th,
            df["future_price"] <= df["price"] * dn_th],
            [ 1, -1],                  # else 0 = HOLD
            default=0
        )

    # drop the last SHIFT rows to prevent leakage
    df = df.iloc[:-SHIFT]


    # ───────────── single calendar split ────────────────────────────────────
    if not a.rolling:
        split_ts = df.timestamp.max() - pd.DateOffset(months=a.months_oos)

        train = df[df.timestamp <  split_ts]
        oos   = df[df.timestamp >= split_ts]

        train = train[train["signal"].isin([-1, 1])].copy()   ### NEW
        oos   = oos[oos["signal"].isin([-1, 1])].copy()       ### optional but tidy
        
        if train.empty or oos.empty:
            print(f"❌ Not enough rows.  "
                f"Train rows: {len(train)}   OOS rows: {len(oos)}   "
                f"Try a smaller --months-oos or collect more data.")
            sys.exit(1)

        from xgboost import XGBClassifier
        train["y_bin"] = (train["signal"] == 1).astype(int) 
        X_tr = train[FEATURES].astype(np.float32)
        y_tr = train["y_bin"].values 

        mdl  = XGBClassifier(objective="binary:logistic",
                            eval_metric="logloss",
                            n_estimators=500,
                            learning_rate=0.05,
                            max_depth=7,
                            # scale_pos_weight = 1  # you can tune if class-imbalance is large
                            )
        mdl.fit(X_tr, y_tr)

        # ── bring in real candles from ohlcv table ──────────────
        begin, end = oos.timestamp.min(), oos.timestamp.max()

        # (assumes the same time-stamp granularity e.g. 1-m bars)
        ohlcv = (pd.read_sql_table("ohlcv", eng, parse_dates=["timestamp"])
           .loc[lambda d: (d.timestamp >= begin) & (d.timestamp <= end),
                ["timestamp", "open", "high", "low", "volume"]]) 

        merged = pd.merge_asof(oos.sort_values("timestamp"),
                       ohlcv.sort_values("timestamp"),
                       on="timestamp",
                       direction="nearest")      # drop if bars are perfectly aligned

        walk, trades = simulate_and_log(attach_signals(merged, mdl))
        print(f"# trades OOS : {len(trades)}")
        if trades:
            wins = sum(t["tp_hit"] for t in trades)
            print(f"Win-rate     : {wins/len(trades):.1%}")
            print("First 5 trades:", trades[:5])

        equity       = walk

        print("Single walk-forward")
        print(f"  rows   : {len(oos):,}")
        print(f"  period : {oos.timestamp.iloc[0]}  →  {oos.timestamp.iloc[-1]}")
        print(f"  Final  : {equity.iat[-1]:,.2f} USDT  "
              f"({equity.iat[-1]/equity.iat[0]-1:+.1%})")

        if a.visual:
            # Plotly needs the full timestamp index (no reset_index here!)
            plot_visual(merged, equity, trades)
        elif a.plot:
            equity.reset_index(drop=True).plot(figsize=(6,3))
            plt.ylabel("USDT"); plt.tight_layout(); plt.show()
        return

    # ───────────── rolling W-F (equity only) ────────────────────────────────
    win   = pd.DateOffset(months=a.train_window)
    step  = pd.DateOffset(weeks=a.step_weeks)
    anchor = df.timestamp.min() + win

    curves = []
    while anchor < df.timestamp.max():
        test  = df[(df.timestamp >= anchor) & (df.timestamp < anchor+step)].iloc[SHIFT:]
        train = df[(df.timestamp <  anchor)].iloc[SHIFT:]
        if train.empty or test.empty:
            anchor += step; continue

        train["y_bin"] = (train["signal"] == 1).astype(int)
        mdl = XGBClassifier(objective="binary:logistic",
                            n_estimators=200,
                            learning_rate=0.05,
                            max_depth=5,
                            eval_metric="logloss")
        mdl.fit(train[FEATURES].astype(np.float32), train["y_bin"].values)

        anchor += step
        if test.empty: break
        eq, _ = simulate_and_log(attach_signals(test, mdl))
        curves.append(eq)

    if not curves:
        print("No OOS chunks – adjust parameters."); sys.exit(1)

    equity = pd.concat(curves).sort_index()
    equity = equity.cumsum() - equity.iloc[0] + 1000

    print("Rolling walk-forward")
    print(f"  chunks : {len(curves)}")
    print(f"  Final  : {equity.iloc[-1]:,.2f} USDT  "
          f"({equity.iloc[-1]/equity.iloc[0]-1:+.1%})")

    if a.plot:
        equity.reset_index(drop=True).plot(figsize=(6,3))
        plt.ylabel("USDT"); plt.tight_layout(); plt.show()


# ─────────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    main()