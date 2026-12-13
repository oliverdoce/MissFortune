# C:\ProjectsCaronia\MissFortune\python_signals\train_model_gridSL.py

import os
import pandas as pd
import numpy as np
import joblib
from collections import Counter
from sqlalchemy import create_engine
from sklearn.model_selection import train_test_split, RandomizedSearchCV
from sklearn.preprocessing import LabelEncoder
from sklearn.metrics import f1_score, classification_report
from sklearn.utils.class_weight import compute_sample_weight
from xgboost import XGBClassifier
from imblearn.over_sampling import SMOTE
from features import add_indicators   # you’ll need to make this accept dynamic windows

# --- ultra-light TP/SL simulator ------------------------------------
def simulate_bracket(df, tp_pct, sl_pct,
                     taker=0.0005, maker=0.0002):
    bal   = 1_000.0                       # start equity
    inPos = False
    entry = side = qty = 0.0

    for _, r in df.iterrows():
        if not inPos:
            if r["side"] == 0:            # only trade when model says ±1
                continue
            side  = r["side"]             # +1 long, –1 short
            entry = r["price"]
            risk_frac = 0.05               # risk 5 % of equity
            qty = bal * risk_frac / entry          # full-notional sizing (simple)
            bal  -= entry*qty*taker       # entry fee
            inPos = True
            continue

        # --- manage open position -----------------------------------
        hit_tp = (side== 1 and r["high_future"]>=entry*(1+tp_pct)) or \
                 (side==-1 and r["low_future"] <=entry*(1-tp_pct))
        hit_sl = (side== 1 and r["low_future"] <=entry*(1-sl_pct)) or \
                 (side==-1 and r["high_future"]>=entry*(1+sl_pct))

        if hit_tp or hit_sl:               # position closed inside horizon
            if hit_tp:                     # take-profit first
                exit_price = entry * (1 + tp_pct if side == 1 else 1 - tp_pct)
            else:                          # stop-loss first
                exit_price = entry * (1 - sl_pct if side == 1 else 1 + sl_pct)

            bal += (exit_price - entry) * qty * side   # realise PnL
            bal -= exit_price * qty * maker            # exit fee
            inPos = False
    return bal



# ───────── 0) fixed paths ──────────────────────────────────────────────
DB_PATH = 'data/trading_data.db'
RAW_INTERVAL      = "1D"            # can be "1T", "5T", "15T", "30T", etc.
GRID_BAR_INTERVAL = RAW_INTERVAL     # what you feed into add_indicators/grid
# (if you want to try multiple, you could make this a list instead)

# ───────── 1) Define your grid ─────────────────────────────────────────

SHIFT_LIST      = [3, 5, 7]             # bars ahead
THRESH_DICT = {  
    3:  [0.004, 0.005, 0.007],   
    5:  [0.004, 0.005, 0.007], 
    7:  [0.004, 0.005, 0.007],    
}

SL_LIST         = [0.003, 0.005, 0.007]
RSI_WINDOWS     = [21, 30, 34]
EMA_FAST_LIST   = [30, 40, 50]
EMA_SLOW_LIST   = [80, 100, 150]
VMA_WINDOWS     = [40, 50, 70]


# ─────────  Model hyper‐param grid ───────────────────────────────────
MODEL_PARAM_GRID = {
    'max_depth': [3,5,7],
    'learning_rate': [0.01, 0.05, 0.1],
    'n_estimators': [100, 200, 500]
}

# ───────── 3) Load the raw OHLCV table once ───────────────────────────
engine    = create_engine(f"sqlite:///{DB_PATH}")
raw       = pd.read_sql_table('ohlcv', engine, parse_dates=['timestamp'])

# infer your raw bar size by looking at the first two timestamps:
delta_mins = (raw.timestamp.iloc[1] - raw.timestamp.iloc[0]).total_seconds() / 60

if f"{int(delta_mins)}T" == RAW_INTERVAL:
    # our raw data _is_ already exactly RAW_INTERVAL bars, so we use it as-is:
    df_base = raw.copy()
else:
    # otherwise resample raw into your desired RAW_INTERVAL
    df_base = (
      raw.set_index("timestamp")
         .resample(RAW_INTERVAL)
         .agg({
           'open':   'first',
           'high':   'max',
           'low':    'min',
           'close':  'last',
           'volume': 'sum'
         })
         .dropna()
         .reset_index()
    )

best = {'bar_interval': None, 'shift': None, 'thresh': None,
        'rsi_w': None, 'ema_f': None, 'vma_w': None,
        'model_params': None, 'f1': -np.inf}


# ───────── Grid Search ────────────────────────────────────────────
for SHIFT in SHIFT_LIST:
    for THRESH in THRESH_DICT[SHIFT]:
        for SL in SL_LIST:    
            for RSI_W in RSI_WINDOWS:
                for EMA_F in EMA_FAST_LIST:
                    for EMA_S in EMA_SLOW_LIST:
                        for VMA_W in VMA_WINDOWS:

                            # 1) Feature engineering
                            df_feat = add_indicators(
                                df_base.copy(),
                                rsi      = RSI_W,   # <- match the function's signature
                                ema_fast = EMA_F,
                                ema_slow = EMA_S,
                                vol_ma   = VMA_W
                            )

                            df_feat['future_price'] = df_feat['price'].shift(-SHIFT)
                            df_feat['low_future']  = (
                                df_feat['low']
                                .rolling(window=SHIFT+1, min_periods=1)
                                .min().shift(-SHIFT)
                            )
                            df_feat['high_future'] = (
                                df_feat['high']
                                .rolling(window=SHIFT+1, min_periods=1)
                                .max().shift(-SHIFT)
                            )

                            # 2) Label with TP-before-SL
                            def label_long_vs_short(r):
                                entry = r.price
                                up_tp  = entry * (1 + THRESH)
                                dn_tp  = entry * (1 - THRESH)  # short-TP
                                up_sl  = entry * (1 - SL)      # long-SL
                                dn_sl  = entry * (1 + SL)      # short-SL

                                # Long win?
                                if r.high_future >= up_tp and r.low_future > up_sl:
                                    return +1
                                # Short win?
                                if r.low_future <= dn_tp and r.high_future < dn_sl:
                                    return -1
                                return 0

                            df_feat['signal'] = df_feat.apply(label_long_vs_short, axis=1)

                            # ——— Move your dropna **after** signal creation, and only on cols you really need ———
                            needed = [
                                'price', 'price_change',
                                'rsi',
                                'ema_fast', 'ema_slow',
                                'volume_ma',
                                'vwap',
                                'signal'
                            ]
                            df_train = df_feat.dropna(subset=needed)

                            # drop only the “no-trade” cases:
                            df_train = df_train[df_train['signal'] != 0]

                            # 3) Prepare X, y
                            feats  = [
                                'price', 'price_change',
                                'rsi',
                                'ema_fast', 'ema_slow',
                                'volume_ma',
                                'vwap'
                            ]
                            X = df_train[feats]
                            y = df_train['signal']

                            # you now should always have two classes (+1 and –1) in y

                            # 4) SMOTE, train/test split, RandomizedSearchCV, etc.
                            sm = SMOTE(
                                sampling_strategy={c: max(Counter(y).values()) for c in Counter(y) if c != 0},
                                random_state=42
                            )
                            X_res, y_res = sm.fit_resample(X, y)

                            le    = LabelEncoder()
                            y_enc = le.fit_transform(y_res)
                            X_tr, X_te, y_tr, y_te = train_test_split(
                                X_res, y_enc,
                                test_size=0.2,
                                stratify=y_enc,
                                random_state=42
                            )
                            sw = compute_sample_weight("balanced", y_tr)

                            # 5) always train a 2-class (binary) model for long vs short
                            xgb = XGBClassifier(
                                objective="binary:logistic",
                                eval_metric="logloss",
                                #use_label_encoder=False
                            )

                            tuner = RandomizedSearchCV(
                                xgb,
                                MODEL_PARAM_GRID,
                                n_iter=10,
                                scoring='f1_macro',
                                cv=3,
                                n_jobs=4,
                                random_state=42,
                                verbose=1
                            )
                            tuner.fit(X_tr, y_tr, sample_weight=sw)

                            # 5) Evaluate & track best
                            # 20 % chronologically held out for walk-forward test
                            cut     = int(len(df_feat) * 0.8)
                            walk    = df_feat.iloc[cut:].dropna(subset=needed).copy()
                            train_X = df_feat.iloc[:cut][feats]
                            train_y = df_feat.iloc[:cut]["signal"]

                            # 1) keep only BUY / SELL rows (discard HOLD = 0)
                            mask    = train_y.isin([-1, 1])
                            train_X = train_X[mask]
                            train_y = train_y[mask]

                            # 2) if after the filter we have just one class, skip this grid-point
                            if train_y.nunique() < 2:
                                continue

                            train_y_bin = train_y.map({-1: 0, 1: 1}).to_numpy()
                            tuner.best_estimator_.fit(train_X, train_y_bin)

                            X_all      = walk[feats].astype(np.float32)
                            pred     = tuner.best_estimator_.predict(X_all)
                            
                            walk["side"] = np.where(pred == 1, 1, -1)         # +1 long / 0 / −1 short

                            final_bal = simulate_bracket(walk, tp_pct=THRESH, sl_pct=SL)

                            print(
                                f"SHIFT={SHIFT:>3}  TP={THRESH:.4f}  SL={SL:.4f}  "
                                f"RSI={RSI_W:<2}  EMAf={EMA_F:<2}  EMAs={EMA_S:<2}  VMA={VMA_W:<2}  "
                                f"→ final = {final_bal:,.2f} USDT"
                            )

                            # use *equity* as the optimisation metric
                            metric = final_bal
                            if metric > best['f1']:               # reuse dict slot “f1”
                                best.update({
                                    'bar_interval': RAW_INTERVAL,
                                    'shift':  SHIFT,
                                    'thresh': THRESH,
                                    'sl':     SL,
                                    'rsi_w':  RSI_W,
                                    'ema_f':  EMA_F,
                                    'ema_s':  EMA_S,
                                    'vma_w':  VMA_W,
                                    'model_params': tuner.best_params_,
                                    'f1': metric
                                })

# ───────── 5) report ───────────────────────────────────────────────────
print("\n🏆 Best configuration found:")
for k, v in best.items():
    print(f"   {k:13s} → {v}")
