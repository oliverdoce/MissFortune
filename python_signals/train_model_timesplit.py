# C:\ProjectsCaronia\MissFortune\python_signals\train_model_timesplit.py
import os, joblib, pickle, pathlib
import numpy as np, pandas as pd
from sqlalchemy import create_engine
from sklearn.calibration import CalibratedClassifierCV


from collections import Counter
from imblearn.pipeline   import Pipeline
from sklearn.impute import SimpleImputer 
from imblearn.over_sampling import SMOTE
from sklearn.preprocessing import LabelEncoder
from sklearn.metrics import (
    classification_report, accuracy_score,
    precision_score, recall_score,
    ConfusionMatrixDisplay, confusion_matrix
)
from sklearn.model_selection import TimeSeriesSplit, RandomizedSearchCV
from xgboost import XGBClassifier              # you keep XGB
import matplotlib.pyplot as plt
# ---------------- experiment knobs ----------------
SHIFT   = 5          # minutes ahead
THRESH  = 0.006     # 0.35 %
N_HOLDOUT = 20_000   # last N rows kept as final test
DB_PATH = "data/trading_data.db"
# --------------------------------------------------

# --------------------------------------------------
# 0) Load & prepare dataframe  (same as before)
# --------------------------------------------------
engine = create_engine(f"sqlite:///{DB_PATH}")
df  = pd.read_sql_table("trade_features", engine, parse_dates=["timestamp"])
df_ob = pd.read_sql_table("orderbook_data", engine, parse_dates=["timestamp"])

# --- merge the most recent order-book imbalance into each trade row ----------
if not df_ob.empty:
    df = pd.merge_asof(
            df.sort_values("timestamp"),
            df_ob.sort_values("timestamp")[['timestamp', 'imbalance']],
            on="timestamp",
            direction="backward",
            suffixes=('', '_ob')
        )
    df['imbalance'] = df['imbalance_ob']      # copy merged values
    df.drop(columns=['imbalance_ob'], inplace=True)


if 'imbalance' not in df.columns:             # column missing entirely
    df['imbalance'] = 0.0
else:                                         # column present – plug any holes
    df['imbalance'] = df['imbalance'].fillna(0.0)


df = df.sort_values("timestamp")
df["future_price"] = df["price"].shift(-SHIFT)
needed = ["price","price_change","rsi","ema_fast","ema_slow","volume_ma",
          "future_price"]
df = df.dropna(subset=needed)

def label(row):
    if row.future_price > row.price*(1+THRESH):  return  1
    if row.future_price < row.price*(1-THRESH):  return -1
    return 0
df["signal"] = df.apply(label, axis=1)

df.rename(columns=lambda c: str(c), inplace=True)

features = ["price","price_change","rsi","ema_fast",
            "ema_slow","volume_ma","imbalance"]
X_full = df[features].astype(float)
y_full = df["signal"]


# final chronological hold-out set (NEVER touched in CV)
X_train_all, X_hold, y_train_all, y_hold = (
    X_full.iloc[:-N_HOLDOUT], X_full.iloc[-N_HOLDOUT:],
    y_full.iloc[:-N_HOLDOUT], y_full.iloc[-N_HOLDOUT:]
)

# encode labels to 0/1/2
le = LabelEncoder()
y_train_all_enc = le.fit_transform(y_train_all)

# --------------------------------------------------
# 1) Build leakage-free Pipeline
# --------------------------------------------------
pipe = Pipeline(steps=[
    ("impute", SimpleImputer(strategy="constant", fill_value=0.0)),
    ("smote", SMOTE(sampling_strategy="not majority",
                    k_neighbors=5, random_state=42)),
    ("xgb",   XGBClassifier(
        objective="multi:softprob",
        num_class=3,
        eval_metric="mlogloss",
        random_state=42,
        # penalise mistakes on BUY/SELL (≈ majority / minority-freq)
        scale_pos_weight=3          # tune with a quick sweep later
    ))
])

param_dist = {
    "xgb__max_depth":     [3,5,7,9],
    "xgb__learning_rate": [0.01,0.05,0.1,0.2],
    "xgb__n_estimators":  [100,200,500]
}

tscv = TimeSeriesSplit(
    n_splits=5,                # 5 fold expanding-window CV
    test_size=len(X_train_all)//10
)

search = RandomizedSearchCV(
    pipe, param_dist, n_iter=10,
    scoring="f1_macro", n_jobs=4, cv=tscv,
    verbose=1, random_state=42
)
search.fit(X_train_all, y_train_all_enc) 

print("🔍 best params", search.best_params_)

# --------------------------------------------------
# 2) probability calibration on CV-out folds
# --------------------------------------------------
best_pipe = search.best_estimator_          # SMOTE+XGB
# pull the fitted XGB out of the pipeline
best_xgb  = best_pipe.named_steps["xgb"]

calib = CalibratedClassifierCV(best_xgb, cv=3, method="sigmoid")
calib.fit(X_train_all, y_train_all_enc)      # original class prior

# --------------------------------------------------
# 3) final evaluation on untouched hold-out
# --------------------------------------------------
Xh32   = X_hold.values.astype(np.float32)
yh_enc = le.transform(y_hold)
yh_pred= calib.predict(Xh32)

print(classification_report(
        le.inverse_transform(yh_enc),
        le.inverse_transform(yh_pred),
        target_names=[str(c) for c in le.classes_],
        zero_division=0))

print(f"accuracy  : {accuracy_score (yh_enc, yh_pred):.3f}")
print(f"precision : {precision_score(yh_enc, yh_pred, average='macro', zero_division=0):.3f}")
print(f"recall    : {recall_score   (yh_enc, yh_pred, average='macro', zero_division=0):.3f}")

# --------------------------------------------------
# 4) save artefacts
# --------------------------------------------------
pathlib.Path("models").mkdir(exist_ok=True)
joblib.dump(calib, "models/trade_model.pkl")
pickle.dump((Xh32, le.inverse_transform(yh_enc)),
            open("models/holdout_split.pkl", "wb"))
print("✅ model saved to models/trade_model.pkl")
