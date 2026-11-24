"""One-time frozen Test evaluation for the selected log-target XGBoost candidate."""
from pathlib import Path
import json
import sys
import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
MODEL = ROOT / "models" / "best_ttr_model_log1p.joblib"
DATA = ROOT / "data" / "N34_Test_Set.csv"
REPORT = ROOT / "reports" / "task2_log_xgb"

artifact = joblib.load(MODEL)
pipeline = artifact["pipeline"]
df = pd.read_csv(DATA)
features = artifact["features"]
y = df["target_ttr_hours"]
predictions = np.clip(pipeline.predict(df[list(features)]), 0, None)


def metric(y_true, y_pred):
    return {
        "n": len(y_true),
        "MAE": mean_absolute_error(y_true, y_pred),
        "RMSE": mean_squared_error(y_true, y_pred) ** 0.5,
        "R2": r2_score(y_true, y_pred) if len(y_true) > 1 else np.nan,
        "MAPE_pct": float(np.mean(np.abs((np.asarray(y_true) - np.asarray(y_pred)) / np.maximum(np.asarray(y_true), 1e-9))) * 100),
    }

overall = metric(y, predictions)
subgroups = []
for group_by in ("priority", "incident_type", "region"):
    for value, indexes in df.groupby(group_by).groups.items():
        indexes = np.asarray(list(indexes), dtype=int)
        subgroups.append({"group_by": group_by, "group": str(value), **metric(y.iloc[indexes], predictions[indexes])})

p1_indexes = np.flatnonzero((df["priority"] == "P1").to_numpy())
subgroups.append({"group_by": "priority", "group": "P1", **metric(y.iloc[p1_indexes], predictions[p1_indexes])})

pd.DataFrame(subgroups).to_csv(REPORT / "log_target_test_subgroups.csv", index=False)
report = {
    "model": str(MODEL.relative_to(ROOT)),
    "frozen_test_policy": "This script was run once after Validation model selection.",
    "overall": overall,
    "subgroups": subgroups,
    "baseline_xgb_test": {"n": 147, "MAE": 7.9668, "RMSE": 14.4435, "R2": 0.1385, "P1_MAE": 20.2659},
}
(REPORT / "candidate_test_summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(report, ensure_ascii=False, indent=2))
