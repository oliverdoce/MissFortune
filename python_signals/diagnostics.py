# C:\ProjectsCaronia\MissFortune\python_signals\diagnostics.py

"""
Run once the model is trained & train_model.py already saved:
    ▸ models/trade_model.pkl
    ▸ numpy arrays X_test32, y_test, y_pred  (saved by trainer)
"""
import joblib, numpy as np, matplotlib.pyplot as plt, pickle
from sklearn.calibration import calibration_curve
from sklearn.metrics import ConfusionMatrixDisplay, confusion_matrix

# ---------- load artefacts ----------
model      = joblib.load("models/trade_model.pkl")
with open("models/test_split.pkl","rb") as fh:
    X_test32, y_test = pickle.load(fh)

y_pred  = model.predict(X_test32)

# ---------- reliability ----------
class_val = 1                       # which class you want the curve for
readable  = model.classes_          # whatever order the model learnt
# np.where returns a 1-element array; unwrap it with .item()
col       = np.where(readable == class_val)[0].item()

probs     = model.predict_proba(X_test32)[:, col]
true      = (y_test == class_val).astype(int)
frac, mp  = calibration_curve(true, probs, n_bins=20)

# ------------------------------------------------------------------
# 1) Reliability curve (BUY class)
# ------------------------------------------------------------------
plt.figure(figsize=(5, 5))
plt.plot(mp, frac, "o", label="Model")
plt.plot([0, 1], [0, 1], "--", lw=1, label="Perfectly calibrated")
plt.xlabel("Predicted probability")
plt.ylabel("Empirical win-rate")
plt.title("Reliability – BUY class")
plt.grid(alpha=.3)
plt.legend()
plt.tight_layout()
plt.show()

# ------------------------------------------------------------------
# 2) Confusion-matrix on readable labels (-1 / 0 / 1)
# ------------------------------------------------------------------
# model.predict() is still encoded (0,1,2); convert once with model.classes_
y_pred_readable     = readable[y_pred]

cm = confusion_matrix(
    y_test,                       # already readable from the pickle
    y_pred_readable,
    labels=readable
)

disp = ConfusionMatrixDisplay(cm, display_labels=readable)
fig, ax = plt.subplots(figsize=(4, 4))
disp.plot(ax=ax, cmap="Blues", colorbar=False, values_format="d")
ax.set_title("Confusion matrix")
plt.tight_layout()
plt.show()

# ------------------------------------------------------------------
# 3) Feature-gain bar chart (XGBoost only)
# ------------------------------------------------------------------
# in recent scikit-learn versions the inner estimator sits in
# `estimator`, not `base_estimator_`
inner = getattr(model, "estimator", None) or getattr(model, "base_estimator_", None)
if inner is None:
    raise RuntimeError("Could not locate the underlying XGBClassifier")

imp = inner.get_booster().get_score(importance_type="gain")

items = sorted(imp.items(), key=lambda kv: kv[1], reverse=True)
names = [k for k, _ in items]
gains = [v for _, v in items]

plt.figure(figsize=(6, 3))
plt.barh(names[::-1], gains[::-1])
plt.title("XGB – feature gain")
plt.xlabel("Total gain")
plt.tight_layout()
plt.show()
