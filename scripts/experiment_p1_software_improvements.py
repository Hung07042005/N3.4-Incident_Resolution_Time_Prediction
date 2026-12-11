"""Thử cải thiện P1 bằng Train/Validation; không chấm candidate trên Test."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from xgboost import XGBRegressor


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DATA_DIR = ROOT / "data"
REPORT_DIR = ROOT / "reports" / "evaluation"
TRAIN_FILE = DATA_DIR / "N34_Train_Set.csv"
VALIDATION_FILE = DATA_DIR / "N34_Validation_Set.csv"
TEST_FILE = DATA_DIR / "N34_Test_Set.csv"
BASELINE_ARTIFACT = ROOT / "models" / "best_ttr_model.joblib"
TARGET = "target_ttr_hours"
FEATURES = [
    "incident_type",
    "priority",
    "region",
    "network_layer",
    "service_type",
    "incident_source",
    "impact_scope",
    "affected_customers_est_at_open",
    "complexity_est_at_open",
    "weather_at_open",
    "site_access_at_open",
    "distance_to_site_km_est_at_open",
    "team_backlog_at_open",
    "vendor_support_expected_at_open",
    "is_off_hours_at_open",
]
RANDOM_SEED = 42
ACTIVE_PARAMS = {
    "n_estimators": 300,
    "max_depth": 4,
    "learning_rate": 0.1,
    "reg_alpha": 1.0,
    "reg_lambda": 10.0,
    "min_child_weight": 5,
    "gamma": 0.5,
    "subsample": 0.8,
    "colsample_bytree": 0.8,
    "random_state": RANDOM_SEED,
    "n_jobs": -1,
    "verbosity": 0,
}
# Số fold CV dùng để kiểm tra độ ổn định trên Train, không thay thế Validation theo thời gian.
CV_SPLITS = 5
MIN_P1_MAE_REDUCTION_HOURS = 1.0
MAX_PROTECTED_METRIC_REGRESSION_HOURS = 0.25


# Mỗi cấu hình chỉ thay một yếu tố hoặc một nhóm tương tác để dễ so sánh với baseline.
EXPERIMENTS = [
    {"name": "active_log1p_baseline", "description": "Active model baseline"},
    {"name": "p1_weight_2", "p1_weight": 2.0},
    {"name": "p1_weight_4", "p1_weight": 4.0},
    {"name": "long_tail_weight_2", "tail_weight": 2.0},
    {"name": "long_tail_weight_4", "tail_weight": 4.0},
    {"name": "p1_and_tail_weight_2", "p1_weight": 2.0, "tail_weight": 2.0},
    {"name": "priority_x_complexity", "interactions": ("priority_complexity",)},
    {"name": "incident_x_network_layer", "interactions": ("incident_network_layer",)},
    {
        "name": "both_interactions",
        "interactions": ("priority_complexity", "incident_network_layer"),
    },
    {
        "name": "pseudo_huber_log1p_slope_5",
        "objective": "reg:pseudohubererror",
        "huber_slope": 5.0,
    },
    {
        "name": "pseudo_huber_log1p_slope_10",
        "objective": "reg:pseudohubererror",
        "huber_slope": 10.0,
    },
    {
        "name": "pseudo_huber_log1p_slope_20",
        "objective": "reg:pseudohubererror",
        "huber_slope": 20.0,
    },
]


def _validate_data(train: pd.DataFrame, validation: pd.DataFrame) -> None:
    """Báo lỗi sớm nếu thiếu feature hoặc target không hợp lệ."""
    expected = set(FEATURES) | {TARGET, "priority", "incident_type"}
    for split_name, frame in (("Train", train), ("Validation", validation)):
        missing = sorted(expected - set(frame.columns))
        if missing:
            raise ValueError(f"{split_name} data is missing columns: {missing}")
        values = frame[TARGET].to_numpy(dtype=float)
        if not np.isfinite(values).all() or (values < 0).any():
            raise ValueError(f"{split_name} target must be finite and non-negative")


def _add_interactions(
    frame: pd.DataFrame,
    interaction_names: tuple[str, ...],
) -> pd.DataFrame:
    """Tạo biến ghép dạng category để model học hiệu ứng kết hợp."""
    features = frame.loc[:, FEATURES].copy()
    if "priority_complexity" in interaction_names:
        features["priority_x_complexity"] = (
            features["priority"].astype(str)
            + "__C"
            + features["complexity_est_at_open"].astype(str)
        )
    if "incident_network_layer" in interaction_names:
        features["incident_x_network_layer"] = (
            features["incident_type"].astype(str)
            + "__"
            + features["network_layer"].astype(str)
        )
    return features


def _make_pipeline(
    features: pd.DataFrame,
    objective: str,
    huber_slope: float | None = None,
) -> Pipeline:
    """Fit preprocessing riêng trên dữ liệu train của lần chạy/fold hiện tại."""
    numeric = features.select_dtypes(include=["number"]).columns.tolist()
    categorical = [column for column in features.columns if column not in numeric]
    preprocessor = ColumnTransformer(
        [
            (
                "numeric",
                Pipeline(
                    [
                        ("imputer", SimpleImputer(strategy="median")),
                        ("scaler", StandardScaler()),
                    ]
                ),
                numeric,
            ),
            (
                "categorical",
                Pipeline(
                    [
                        ("imputer", SimpleImputer(strategy="most_frequent")),
                        ("onehot", OneHotEncoder(handle_unknown="ignore")),
                    ]
                ),
                categorical,
            ),
        ],
        remainder="drop",
    )
    model_params = dict(ACTIVE_PARAMS)
    if objective == "reg:pseudohubererror":
        model_params["huber_slope"] = huber_slope if huber_slope is not None else 10.0
    model = XGBRegressor(objective=objective, **model_params)
    return Pipeline([("preprocessor", preprocessor), ("model", model)])


def _training_weights(
    frame: pd.DataFrame,
    target: pd.Series,
    experiment: dict[str, Any],
) -> np.ndarray | None:
    """Tạo trọng số; ngưỡng long-tail chỉ được tính từ target đang dùng để fit."""
    p1_weight = float(experiment.get("p1_weight", 1.0))
    tail_weight = float(experiment.get("tail_weight", 1.0))
    if p1_weight == 1.0 and tail_weight == 1.0:
        return None

    weights = np.ones(len(frame), dtype=float)
    if p1_weight != 1.0:
        weights[frame["priority"].eq("P1").to_numpy()] *= p1_weight

    if tail_weight != 1.0:
        # Tukey fence phát hiện đuôi dài; không xóa outlier mà tăng ảnh hưởng khi fit.
        q1, q3 = target.quantile([0.25, 0.75]).to_numpy(dtype=float)
        train_only_fence = q3 + 1.5 * (q3 - q1)
        weights[target.to_numpy(dtype=float) > train_only_fence] *= tail_weight
    return weights


def _fit_predict(
    fit_frame: pd.DataFrame,
    fit_target: pd.Series,
    predict_frame: pd.DataFrame,
    experiment: dict[str, Any],
) -> np.ndarray:
    """Huấn luyện trên log1p(TTR), sau đó đổi dự báo về đơn vị giờ."""
    interactions = tuple(experiment.get("interactions", ()))
    fit_features = _add_interactions(fit_frame, interactions)
    predict_features = _add_interactions(predict_frame, interactions)
    objective = experiment.get("objective", "reg:squarederror")

    pipeline = _make_pipeline(
        fit_features,
        objective,
        experiment.get("huber_slope"),
    )
    weights = _training_weights(fit_frame, fit_target, experiment)
    fit_kwargs: dict[str, Any] = {}
    if weights is not None:
        fit_kwargs["model__sample_weight"] = weights
    pipeline.fit(fit_features, np.log1p(fit_target.to_numpy(dtype=float)), **fit_kwargs)
    log_prediction = np.asarray(pipeline.predict(predict_features), dtype=float)
    # Tránh expm1 gây overflow nếu cấu hình loss sinh dự báo số học bất thường.
    max_log_prediction = np.log(np.finfo(float).max)
    if not np.isfinite(log_prediction).all() or (log_prediction > max_log_prediction).any():
        raise ValueError(f"Non-finite or overflowing predictions for {experiment['name']}")
    return np.maximum(np.expm1(log_prediction), 0.0)


def _predict_baseline_artifact(frame: pd.DataFrame) -> np.ndarray:
    """Score the frozen baseline artifact instead of silently refitting a proxy."""
    artifact = joblib.load(BASELINE_ARTIFACT)
    if not isinstance(artifact, dict) or "pipeline" not in artifact:
        raise ValueError(f"Unexpected baseline artifact format: {BASELINE_ARTIFACT}")
    if artifact.get("features") != FEATURES:
        raise ValueError("Baseline artifact feature list does not match the experiment")
    prediction = np.asarray(artifact["pipeline"].predict(frame.loc[:, FEATURES]), dtype=float)
    if not np.isfinite(prediction).all() or (prediction < 0).any():
        raise ValueError("Baseline artifact returned invalid predictions")
    return prediction


def _score(
    split: str,
    experiment_name: str,
    frame: pd.DataFrame,
    prediction: np.ndarray,
) -> dict[str, Any]:
    """Tính metric tổng và riêng cho P1/Phần mềm."""
    actual = frame[TARGET].to_numpy(dtype=float)
    residual = prediction - actual
    p1 = frame["priority"].eq("P1").to_numpy()
    software = frame["incident_type"].astype(str).str.strip().eq("Phần mềm").to_numpy()
    groups = {
        "P2": frame["priority"].eq("P2").to_numpy(),
        "P3": frame["priority"].eq("P3").to_numpy(),
        "P4": frame["priority"].eq("P4").to_numpy(),
        "P3_P4": frame["priority"].isin(["P3", "P4"]).to_numpy(),
    }
    result = {
        "split": split,
        "experiment": experiment_name,
        "n": len(frame),
        "MAE": mean_absolute_error(actual, prediction),
        "RMSE": mean_squared_error(actual, prediction) ** 0.5,
        "R2": r2_score(actual, prediction),
        "P1_n": int(p1.sum()),
        "P1_MAE": mean_absolute_error(actual[p1], prediction[p1]),
        "P1_RMSE": mean_squared_error(actual[p1], prediction[p1]) ** 0.5,
        "Software_n": int(software.sum()),
        "Software_MAE": mean_absolute_error(actual[software], prediction[software]),
        "Software_RMSE": mean_squared_error(actual[software], prediction[software]) ** 0.5,
    }
    for group_name, mask in groups.items():
        result[f"{group_name}_n"] = int(mask.sum())
        result[f"{group_name}_MAE"] = mean_absolute_error(actual[mask], prediction[mask])
        result[f"{group_name}_RMSE"] = mean_squared_error(actual[mask], prediction[mask]) ** 0.5
    return result


def _cross_validate(
    train: pd.DataFrame,
    experiment: dict[str, Any],
) -> dict[str, Any]:
    """Tạo dự báo out-of-fold để mỗi dòng Train được chấm bởi model chưa fit dòng đó."""
    target = train[TARGET].reset_index(drop=True)
    priority = train["priority"].reset_index(drop=True)
    frame = train.reset_index(drop=True)
    splitter = StratifiedKFold(
        n_splits=CV_SPLITS,
        shuffle=True,
        random_state=RANDOM_SEED,
    )
    predictions = np.full(len(frame), np.nan, dtype=float)

    for fit_indices, valid_indices in splitter.split(frame, priority):
        fold_train = frame.iloc[fit_indices]
        fold_valid = frame.iloc[valid_indices]
        fold_predictions = _fit_predict(
            fold_train,
            target.iloc[fit_indices],
            fold_valid,
            experiment,
        )
        predictions[valid_indices] = fold_predictions

    if not np.isfinite(predictions).all():
        raise RuntimeError(f"Cross-validation left predictions missing for {experiment['name']}")
    return _score("Train 5-fold OOF", experiment["name"], frame, predictions)


def main() -> None:
    # So sánh baseline/candidate trên cùng một tập Validation và cùng cấu hình model.
    train = pd.read_csv(TRAIN_FILE)
    validation = pd.read_csv(VALIDATION_FILE)
    _validate_data(train, validation)
    y_train = train[TARGET]

    result_rows: list[dict[str, Any]] = []
    for experiment in EXPERIMENTS:
        if experiment["name"] == "active_log1p_baseline":
            validation_prediction = _predict_baseline_artifact(validation)
        else:
            validation_prediction = _fit_predict(train, y_train, validation, experiment)
        validation_row = _score(
            "Validation",
            experiment["name"],
            validation,
            validation_prediction,
        )
        cv_row = _cross_validate(train, experiment)
        result_rows.append({**validation_row, **{f"CV_{k}": v for k, v in cv_row.items() if k not in {"split", "experiment", "n"}}})

    results = pd.DataFrame(result_rows)
    # Delta âm nghĩa là candidate có MAE thấp hơn baseline.
    baseline = results.loc[results["experiment"].eq("active_log1p_baseline")].iloc[0]
    comparison_metrics = [
        "MAE",
        "RMSE",
        "P1_MAE",
        "P1_RMSE",
        "Software_MAE",
        "Software_RMSE",
        "P2_MAE",
        "P2_RMSE",
        "P3_MAE",
        "P3_RMSE",
        "P4_MAE",
        "P4_RMSE",
        "P3_P4_MAE",
        "P3_P4_RMSE",
    ]
    for metric in comparison_metrics:
        results[f"Validation_{metric}_delta_vs_baseline"] = (
            results[metric] - baseline[metric]
        )
        results[f"CV_{metric}_delta_vs_baseline"] = (
            results[f"CV_{metric}"] - baseline[f"CV_{metric}"]
        )
    protected_metrics = [
        "MAE",
        "RMSE",
        "Software_MAE",
        "Software_RMSE",
        "P2_MAE",
        "P2_RMSE",
        "P3_P4_MAE",
        "P3_P4_RMSE",
    ]

    def failed_acceptance_criteria(row: pd.Series) -> str:
        failures = []
        if row["Validation_P1_MAE_delta_vs_baseline"] > -MIN_P1_MAE_REDUCTION_HOURS:
            failures.append("Validation P1 MAE reduction < 1.0 hour")
        for metric in protected_metrics:
            if row[f"Validation_{metric}_delta_vs_baseline"] > MAX_PROTECTED_METRIC_REGRESSION_HOURS:
                failures.append(f"Validation {metric} regression > 0.25 hour")
        if row["CV_P1_MAE_delta_vs_baseline"] >= 0:
            failures.append("Train OOF-CV P1 MAE did not improve")
        return "; ".join(failures)

    results["acceptance_failures"] = results.apply(failed_acceptance_criteria, axis=1)
    results["meets_acceptance"] = results["acceptance_failures"].eq("")
    results.sort_values(
        ["P1_MAE", "MAE"],
        ascending=[True, True],
        inplace=True,
        kind="stable",
    )
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    results.to_csv(
        REPORT_DIR / "p1_software_improvement_experiments.csv",
        index=False,
        encoding="utf-8-sig",
    )
    # Regenerate the full report from the saved experiment and audit outputs.
    _write_report(results, baseline)
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "generate_p1_software_error_report.py")],
        cwd=ROOT,
        check=True,
    )
    print(results.round(3).to_string(index=False))
    print(f"\nReport: {REPORT_DIR / 'P1_Software_Error_Analysis.md'}")


def _write_report(results: pd.DataFrame, baseline: pd.Series) -> None:
    """Write the reproducible Validation decision without evaluating Test."""
    best = results.iloc[0]
    candidates = results[~results["experiment"].eq("active_log1p_baseline")]
    accepted = candidates[candidates["meets_acceptance"]]
    best = candidates.sort_values(
        ["P1_MAE", "MAE"], ascending=[True, True], kind="stable"
    ).iloc[0]
    lines = [
        "# SCRUM-60: Phân tích sai số P1 và Phần mềm",
        "",
        "## 1. Phạm vi và nguồn dữ liệu",
        "",
        "- Chọn mô hình chỉ bằng Train và Validation; candidate không được chấm trên Test trong bước này.",
        "- Baseline Validation là artifact đóng băng `models/best_ttr_model.joblib`; candidate được fit trên Train.",
        "- Dữ liệu và artifact được giữ cố định trong lần chạy này; cần ghi lại hash và môi trường cùng kết quả khi đóng gói nghiệm thu.",
        "- P1 có n=28/7/15 trên Train/Validation/Test; Software có n=166/35/38. Validation chỉ có 7 ticket P1.",
        "",
        "## 2. Phương pháp và ngưỡng quyết định",
        "",
        "- Đã thử sample weight P1/outlier, interaction Priority×Complexity và Incident Type×Network Layer, cùng Pseudo-Huber trên log1p(TTR).",
        "- Dự báo candidate được so với baseline trên cùng các dòng Validation. Train dùng 5-fold StratifiedKFold OOF để kiểm tra độ ổn định; đây không thay thế đánh giá thời gian độc lập.",
        "- Ngưỡng được cố định trước khi chạy: giảm P1 Validation MAE ít nhất 1.0 giờ; overall, Software, P2, P3/P4 MAE/RMSE không suy giảm quá 0.25 giờ; P1 OOF-CV MAE phải giảm.",
        "- Improvement có dấu dương nghĩa là baseline metric trừ candidate metric; các delta lưu trong CSV dùng candidate trừ baseline.",
        "",
        "## 3. Kết quả Validation",
        "",
        "| Candidate | P1 MAE | Δ P1 MAE | Overall MAE | Δ overall MAE | Overall RMSE | Δ overall RMSE | Software MAE | Δ Software MAE | P3/P4 MAE | Δ P3/P4 MAE | CV P1 MAE delta | Đạt ngưỡng? |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for _, row in candidates.sort_values(
        ["P1_MAE", "MAE"], ascending=[True, True], kind="stable"
    ).iterrows():
        lines.append(
            f"| {row['experiment']} | {row['P1_MAE']:.3f} | "
            f"{-row['Validation_P1_MAE_delta_vs_baseline']:+.3f} | "
            f"{row['MAE']:.3f} | {-row['Validation_MAE_delta_vs_baseline']:+.3f} | "
            f"{row['RMSE']:.3f} | {-row['Validation_RMSE_delta_vs_baseline']:+.3f} | "
            f"{row['Software_MAE']:.3f} | {-row['Validation_Software_MAE_delta_vs_baseline']:+.3f} | "
            f"{row['P3_P4_MAE']:.3f} | {-row['Validation_P3_P4_MAE_delta_vs_baseline']:+.3f} | "
            f"{row['CV_P1_MAE_delta_vs_baseline']:+.3f} | "
            f"{'Có' if row['meets_acceptance'] else 'Không'} |"
        )
    lines += [
        "",
        f"Baseline artifact Validation: overall MAE **{baseline['MAE']:.3f}**, "
        f"RMSE **{baseline['RMSE']:.3f}**, P1 MAE **{baseline['P1_MAE']:.3f}** "
        f"(P1 n={int(baseline['P1_n'])}).",
        f"Candidate đứng đầu theo Validation P1 MAE là **{best['experiment']}**: "
        f"P1 MAE **{best['P1_MAE']:.3f}**; mức giảm so với baseline "
        f"{-best['Validation_P1_MAE_delta_vs_baseline']:+.3f} giờ.",
        "",
        "## 4. Quyết định",
        "",
    ]
    if accepted.empty:
        lines += [
            "- **Chưa có candidate đủ bằng chứng để thay baseline.** Không candidate nào đạt đồng thời toàn bộ ngưỡng đã định trước.",
            "- Giữ nguyên baseline artifact. Không chọn candidate chỉ vì đứng đầu trong các kết quả Validation.",
            "- Không chạy Test để phân xử giữa các candidate; Test không được dùng cho tuning.",
        ]
    else:
        lines += [
            f"- Có {len(accepted)} candidate đạt ngưỡng sàng lọc Validation; đây chưa phải quyết định triển khai.",
            "- Candidate cần được khóa trước khi thực hiện đánh giá cuối trên Test một lần.",
        ]
    lines += [
        "",
        "## 5. RCA đã có và giới hạn",
        "",
        "- Audit baseline trước đó xác định `INC001065` (P1, Phần mềm, TTR 153.5 giờ) là outlier đuôi dài, dự báo baseline 19.84 giờ. Audit này được dùng làm bằng chứng RCA có sẵn; không dùng để chọn candidate.",
        "- Các split không thiếu giá trị ở 15 feature đầu vào. Tuy nhiên, schema không có root cause, diễn biến xử lý, escalation hoặc thời gian chờ thực tế sau khi mở ticket; đây là giới hạn giải thích, không phải bằng chứng nhân quả.",
        "- P1 Validation n=7 nên các chênh lệch nhỏ có độ bất định cao. Dữ liệu synthetic và số mẫu P1-Phần mềm nhỏ cũng hạn chế khả năng khái quát.",
        "- Chi tiết metric và delta, gồm P2/P3/P4, Software và CV, nằm trong `p1_software_improvement_experiments.csv`.",
        "",
        "## 6. Tái lập và bước kế tiếp",
        "",
        "- Script: `scripts/experiment_p1_software_improvements.py`.",
        "- Kết quả thí nghiệm cũ không tái lập hoàn toàn: baseline CSV trùng metric Validation của artifact, trong khi script trước đây refit baseline. Script hiện tại dùng artifact cho baseline Validation; mọi kết quả cũ không thể xác minh cần được xem là lịch sử.",
        "- Candidate chưa được đánh giá trên Test. Chỉ sau khi quyết định mô hình được khóa mới chấm baseline và candidate trên cùng Test; ghi nguyên kết quả, không tuning tiếp.",
        "- Hash và môi trường từ lần đối soát trước cần được ghi lại trong hồ sơ nghiệm thu; manifest riêng hiện không có trong worktree.",
        "",
    ]
    report_path = REPORT_DIR / "P1_Software_Error_Analysis.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
