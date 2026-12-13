# C:\ProjectsCaronia\MissFortune\python_signals\train_model.py
"""
train_model.py   – one model per timeframe
──────────────────────────────────────────
• trains 5 independent XGBoost+calibration models
• handles class-imbalance with SMOTE
• saves them to models/trade_model_<tf>.pkl
"""

import os, pathlib, pickle, numpy as np, pandas as pd
from collections import Counter
from sqlalchemy import create_engine
from config import DB_PATH, TF_CFG

import matplotlib
matplotlib.use("TkAgg")

from sklearn.model_selection     import train_test_split, RandomizedSearchCV
from sklearn.preprocessing        import LabelEncoder
from sklearn.calibration          import CalibratedClassifierCV
from sklearn.utils.class_weight   import compute_sample_weight
from sklearn.metrics              import (
    classification_report, accuracy_score,
    precision_score, recall_score, confusion_matrix,
    ConfusionMatrixDisplay
)
from imblearn.over_sampling       import SMOTE
from xgboost                      import XGBClassifier
import joblib , matplotlib.pyplot as plt

# ───────────────────────── constants ──────────────────────────
TABLE      = "trade_features"
MODELS_DIR = pathlib.Path("models")
MODELS_DIR.mkdir(exist_ok=True)

FEATURE_COLS = [
    "price", "price_change", "rsi",
    "ema_slow", "ema_fast", "volume_ma",
    "imbalance", "vwap", "vol_5",
]

# ───────────────────────── load data once ─────────────────────
engine = create_engine(DB_PATH)  
df      = pd.read_sql_table(TABLE,          con=engine, parse_dates=["timestamp"])
df.columns = df.columns.astype(str) 

df_ob   = pd.read_sql_table("orderbook_data", con=engine, parse_dates=["timestamp"])
df_ob.columns = df_ob.columns.astype(str)

# ensure imbalance column exists and is filled
if "imbalance" not in df.columns:
    df["imbalance"] = 0.0
df["imbalance"] = df["imbalance"].fillna(0.0)

if not df_ob.empty:
    df = pd.merge_asof(
        df.sort_values("timestamp"),
        df_ob.sort_values("timestamp")[["timestamp", "imbalance"]],
        on="timestamp", direction="backward", suffixes=("", "_ob")
    )
    df["imbalance"] = df["imbalance_ob"].fillna(df["imbalance"])
    df.drop(columns="imbalance_ob", inplace=True)

# ───────────────────────── helpers ────────────────────────────
def make_labeller(thresh: float):
    def _lbl(row):
        if row.future_price > row.price * (1 + thresh):  return  1
        if row.future_price < row.price * (1 - thresh):  return -1
        return 0
    return _lbl                                                # HOLD

def train_one_tf(df_tf: pd.DataFrame, tf: str) -> None:
    """train + save a model for a single timeframe."""
    print(f"\n💼  training model for {tf}  (rows = {len(df_tf)})")

    
    cfg   = TF_CFG[tf]
    shift = cfg["shift"]
    th    = cfg["thresh"]

    # ▸ feature engineering / target ---------------------------------
    df_tf = df_tf.sort_values("timestamp").copy()
    df_tf["future_price"] = df_tf["price"].shift(-shift)
    df_tf.dropna(subset=["future_price", *FEATURE_COLS], inplace=True)

    df_tf["signal"] = df_tf.apply(make_labeller(th), axis=1)

    # ----- build feature matrix + target -----------------------------
    X = df_tf[FEATURE_COLS].astype(float).copy()
    X.columns = X.columns.map(str)      # make sure *all* names are plain str
    y = df_tf["signal"]

    # ▸ balance classes with SMOTE ------------------------------------
    counts = Counter(y)
    maj    = max(counts.values())
    min_class_count = min(v for k,v in counts.items() if k != 0)
    k = min(5, min_class_count - 1)  # SMOTE requires k < n_samples
    if k < 1:
        k = 1  # fallback to at least 1 neighbor
    sm     = SMOTE(
        sampling_strategy={cls: maj for cls in counts if cls != 0},
        k_neighbors=k,
        random_state=42
    )
    X, y = sm.fit_resample(X, y)        # <-- only ONE call, after sm exists

    # ▸ encode labels --------------------------------------------------
    le    = LabelEncoder()
    y_enc = le.fit_transform(y)

    # ▸ train/val split -----------------------------------------------
    X_tr, X_te, y_tr, y_te = train_test_split(
        X, y_enc, test_size=0.2, stratify=y_enc, random_state=42, shuffle=True
    )

    # ▸ hyper-parameter search
    search = RandomizedSearchCV(
        XGBClassifier(objective="multi:softprob", num_class=3,
                      eval_metric="mlogloss", random_state=42),
        param_distributions={
            "max_depth":     [3,5,7,9],
            "learning_rate": [0.01, 0.05, 0.1, 0.2],
            "n_estimators":  [100, 200, 500],
        },
        n_iter=10, cv=3, scoring="f1_macro", n_jobs=4, random_state=42
    )
    sw = compute_sample_weight("balanced", y_tr)
    search.fit(X_tr, y_tr, sample_weight=sw)

    print("   best params →", search.best_params_)

    # ▸ calibration layer
    base       = search.best_estimator_
    calibrated = CalibratedClassifierCV(base, method="sigmoid", cv=3)
    calibrated.fit(X_tr.astype(np.float32), y_tr, sample_weight=sw.astype(np.float32))

    # ▸ metrics
    y_pred = calibrated.predict(X_te.astype(np.float32))
    y_te_r = le.inverse_transform(y_te)
    y_pr_r = le.inverse_transform(y_pred)

    print(classification_report(
        y_te_r, y_pr_r, labels=le.classes_,
        target_names=[str(c) for c in le.classes_],
        zero_division=0
    ))

    acc  = accuracy_score (y_te_r, y_pr_r)
    prec = precision_score(y_te_r, y_pr_r, average="macro", zero_division=0)
    rec  = recall_score  (y_te_r, y_pr_r, average="macro", zero_division=0)
    print(f"→ accuracy {acc:.3f}  |  precision {prec:.3f}  |  recall {rec:.3f}")

    # ▸ save model + small test-split for diagnostics
    joblib.dump(calibrated, MODELS_DIR / f"trade_model_{tf}.pkl")
    with open(MODELS_DIR / f"diagnostics_{tf}.pkl", "wb") as fh:
        pickle.dump((X_te.astype(np.float32), y_te), fh)

    # ▸ optional confusion-matrix plot
    cm = confusion_matrix(y_te, y_pred, labels=[0,1,2])
    disp = ConfusionMatrixDisplay(cm, display_labels=le.inverse_transform([0,1,2]))
    disp.plot(cmap="Blues", colorbar=False, values_format="d")
    plt.title(f"{tf} confusion")
    plt.tight_layout(); 
    #plt.show(block=True)   
    plt.close()


# ───────────────────────── main loop ───────────────────────────
for tf in ("1h", "4h", "1d", "1w", "1M"):
    subset = df[df.tf == tf].copy()
    if len(subset) < 500:
        print(f"⚠️  skipping {tf}: not enough rows ({len(subset)})")
        continue
    train_one_tf(subset, tf)

print("\n✅  all finished – models saved to", MODELS_DIR)
