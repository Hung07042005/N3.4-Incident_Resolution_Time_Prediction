"""Train and benchmark a regularized XGBoost candidate with log1p(TTR)."""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.modeling import Log1pXGBRegressor

DATA = ROOT / "data"
REPORT = ROOT / "reports" / "task2_log_xgb"
REPORT.mkdir(parents=True, exist_ok=True)

FEATURES = (
    "incident_type", "priority", "region", "network_layer", "service_type",
    "incident_source", "impact_scope", "affected_customers_est_at_open",
    "complexity_est_at_open", "weather_at_open", "site_access_at_open",
    "distance_to_site_km_est_at_open", "team_backlog_at_open",
    "vendor_support_expected_at_open", "is_off_hours_at_open",
)
NUMERIC = (
    "affected_customers_est_at_open", "complexity_est_at_open",
    "distance_to_site_km_est_at_open", "team_backlog_at_open",
    "vendor_support_expected_at_open", "is_off_hours_at_open",
)
CATEGORICAL = tuple(feature for feature in FEATURES if feature not in NUMERIC)


def preprocessor(train_frame):
    numeric = [column for column in NUMERIC if column in train_frame]
    categorical = [column for column in CATEGORICAL if column in train_frame]
    return ColumnTransformer([
        ("numeric", Pipeline([("imputer", SimpleImputer(strategy="median")), ("scaler", StandardScaler())]), numeric),
        ("categorical", Pipeline([("imputer", SimpleImputer(strategy="most_frequent")), ("onehot", OneHotEncoder(handle_unknown="ignore"))]), categorical),
    ])


def quantile_radius(errors, coverage=0.90):
    errors = np.asarray(errors, dtype=float)
    if len(errors) == 0:
        raise ValueError("No calibration residuals")
    rank = math.ceil((len(errors) + 1) * coverage)
    rank = min(rank, len(errors))
    return float(np.sort(np.abs(errors))[rank - 1])


def build_calibration(validation, predictions, coverage=0.90):
    frame = validation.copy()
    frame["prediction"] = predictions
    frame["abs_error"] = np.abs(frame["target_ttr_hours"] - frame["prediction"])
    global_radius = quantile_radius(frame["abs_error"], coverage)

    groups = {}
    priority = {}
    incident = {}
    exact = {}

    for value, group in frame.groupby("priority"):
        if len(group) >= 5:
            priority[str(value)] = quantile_radius(group["target_ttr_hours"] - group["prediction"], coverage)
    for value, group in frame.groupby("incident_type"):
        if len(group) >= 5:
            incident[str(value)] = quantile_radius(group["target_ttr_hours"] - group["prediction"], coverage)
    for (priority_value, incident_value), group in frame.groupby(["priority", "incident_type"]):
        if len(group) >= 5:
            exact[f"{priority_value}__{incident_value}"] = quantile_radius(group["target_ttr_hours"] - group["prediction"], coverage)

    return {
        "coverage": coverage,
        "method": "Dynamic empirical absolute residual quantile (Validation)",
        "global_radius_hours": global_radius,
        "priority_radius_hours": priority,
        "incident_type_radius_hours": incident,
        "priority_incident_radius_hours": exact,
        "minimum_group_n": 5,
    }


def subgroup_metrics(df, predictions):
    actual = df["target_ttr_hours"].to_numpy()
    rows = []
    for group_name, group_field in (("priority", "priority"), ("incident_type", "incident_type"), ("region", "region")):
        for value, indexes in df.groupby(group_field).groups.items():
            indexes = np.asarray(list(indexes), dtype=int)
            if len(indexes) < 2:
                continue
            y = actual[indexes]
            p = predictions[indexes]
            rows.append({
                "group_by": group_name,
                "group": str(value),
                "n": len(indexes),
                "MAE": mean_absolute_error(y, p),
                "RMSE": mean_squared_error(y, p) ** 0.5,
                "R2": r2_score(y, p),
            })
    p1 = df["priority"] == "P1"
    p1_indexes = np.flatnonzero(p1.to_numpy())
    if len(p1_indexes):
        rows.append({
            "group_by": "priority", "group": "P1",
            "n": len(p1_indexes),
            "MAE": mean_absolute_error(actual[p1_indexes], predictions[p1_indexes]),
            "RMSE": mean_squared_error(actual[p1_indexes], predictions[p1_indexes]) ** 0.5,
            "R2": r2_score(actual[p1_indexes], predictions[p1_indexes]) if len(p1_indexes) > 1 else np.nan,
        })
    return pd.DataFrame(rows)


def main():
    train = pd.read_csv(DATA / "N34_Train_Set.csv")
    validation = pd.read_csv(DATA / "N34_Validation_Set.csv")
    y_train = train["target_ttr_hours"]
    y_validation = validation["target_ttr_hours"]
    X_train = train[list(FEATURES)]
    X_validation = validation[list(FEATURES)]

    grid = [
        {"n_estimators": 200, "max_depth": 3, "learning_rate": 0.05, "reg_alpha": 0.0, "reg_lambda": 1.0, "min_child_weight": 1, "gamma": 0.0, "subsample": 1.0, "colsample_bytree": 1.0},
        {"n_estimators": 400, "max_depth": 3, "learning_rate": 0.05, "reg_alpha": 0.1, "reg_lambda": 10.0, "min_child_weight": 3, "gamma": 0.0, "subsample": 0.9, "colsample_bytree": 0.9},
        {"n_estimators": 400, "max_depth": 4, "learning_rate": 0.05, "reg_alpha": 0.1, "reg_lambda": 10.0, "min_child_weight": 5, "gamma": 0.1, "subsample": 0.9, "colsample_bytree": 0.9},
        {"n_estimators": 400, "max_depth": 5, "learning_rate": 0.05, "reg_alpha": 1.0, "reg_lambda": 10.0, "min_child_weight": 5, "gamma": 0.5, "subsample": 0.8, "colsample_bytree": 0.8},
        {"n_estimators": 300, "max_depth": 3, "learning_rate": 0.10, "reg_alpha": 0.1, "reg_lambda": 5.0, "min_child_weight": 3, "gamma": 0.1, "subsample": 0.9, "colsample_bytree": 0.9},
        {"n_estimators": 300, "max_depth": 4, "learning_rate": 0.10, "reg_alpha": 1.0, "reg_lambda": 10.0, "min_child_weight": 5, "gamma": 0.5, "subsample": 0.8, "colsample_bytree": 0.8},
    ]

    rows = []
    candidates = []
    for params in grid:
        pipe = Pipeline([
            ("preprocessor", preprocessor(X_train)),
            ("model", Log1pXGBRegressor(random_state=42, n_jobs=-1, **params)),
        ])
        pipe.fit(X_train, y_train)
        pred = pipe.predict(X_validation)
        pred = np.clip(pred, 0, None)
        row = {
            "target_transform": "log1p", **params,
            "Validation_MAE": mean_absolute_error(y_validation, pred),
            "Validation_RMSE": mean_squared_error(y_validation, pred) ** 0.5,
            "Validation_R2": r2_score(y_validation, pred),
        }
        p1 = validation["priority"] == "P1"
        row["Validation_P1_MAE"] = mean_absolute_error(y_validation[p1], pred[p1])
        rows.append(row)
        candidates.append((pipe, row["Validation_MAE"], pred))

    tuning = pd.DataFrame(rows).sort_values(["Validation_MAE", "Validation_P1_MAE"])
    tuning.to_csv(REPORT / "log_target_tuning_validation.csv", index=False)
    best_pipeline, _, validation_prediction = min(candidates, key=lambda item: item[1])
    best_row = tuning.iloc[0].to_dict()

    calibration = build_calibration(validation, validation_prediction)
    subgroup = subgroup_metrics(validation, validation_prediction)
    subgroup.to_csv(REPORT / "log_target_validation_subgroups.csv", index=False)

    artifact = {
        "target": "target_ttr_hours",
        "target_transform": "log1p",
        "inverse_target_transform": "expm1",
        "features": list(FEATURES),
        "numeric_features": list(NUMERIC),
        "categorical_features": list(CATEGORICAL),
        "training_split": "Train",
        "selection_split": "Validation",
        "test_policy": "Frozen Test must run only after model selection",
        "model_name": "XGBoost_Log1p",
        "pipeline": best_pipeline,
        "hyperparameters": {key: best_row[key] for key in grid[0]},
        "validation_metrics": {
            "MAE": float(best_row["Validation_MAE"]),
            "RMSE": float(best_row["Validation_RMSE"]),
            "R2": float(best_row["Validation_R2"]),
            "P1_MAE": float(best_row["Validation_P1_MAE"]),
        },
        "interval_calibration": calibration,
        "interval_method": calibration["method"],
    }

    output = ROOT / "models" / "best_ttr_model_log1p.joblib"
    joblib.dump(artifact, output)

    report = {
        "model_path": str(output.relative_to(ROOT)),
        "validation_metrics": artifact["validation_metrics"],
        "interval_calibration": calibration,
        "current_baseline_validation_mae": 6.1195,
        "current_baseline_validation_p1_mae": 7.3884,
    }
    (REPORT / "candidate_summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(tuning.head(10).to_string(index=False))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print("Artifact:", output.relative_to(ROOT))


if __name__ == "__main__":
    main()
