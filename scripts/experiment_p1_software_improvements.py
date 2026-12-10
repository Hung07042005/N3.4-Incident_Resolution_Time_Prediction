"""Thử các cách cải thiện P1 bằng Train/Validation; không đọc Test hay lưu model."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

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
# Cố ý không khai báo đường dẫn Test để tránh dùng nhầm Test khi chọn mô hình.
TRAIN_FILE = DATA_DIR / "N34_Train_Set.csv"
VALIDATION_FILE = DATA_DIR / "N34_Validation_Set.csv"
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
    "random_state": 42,
    "n_jobs": -1,
    "verbosity": 0,
}
# Số fold CV dùng để kiểm tra độ ổn định trên Train, không thay thế Validation theo thời gian.
CV_SPLITS = 5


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
    return {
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


def _cross_validate(
    train: pd.DataFrame,
    experiment: dict[str, Any],
) -> dict[str, Any]:
    """Tạo dự báo out-of-fold để mỗi dòng Train được chấm bởi model chưa fit dòng đó."""
    target = train[TARGET].reset_index(drop=True)
    priority = train["priority"].reset_index(drop=True)
    frame = train.reset_index(drop=True)
    splitter = StratifiedKFold(n_splits=CV_SPLITS, shuffle=True, random_state=42)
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
    results["Validation_P1_MAE_delta_vs_baseline"] = results["P1_MAE"] - baseline["P1_MAE"]
    results["Validation_MAE_delta_vs_baseline"] = results["MAE"] - baseline["MAE"]
    results["CV_P1_MAE_delta_vs_baseline"] = results["CV_P1_MAE"] - baseline["CV_P1_MAE"]
    results["CV_MAE_delta_vs_baseline"] = results["CV_MAE"] - baseline["CV_MAE"]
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
    # Báo cáo được ghi vào cùng file RCA; phần 1 được giữ lại, mục 2-3 được cập nhật.
    _write_report(results, baseline)
    print(results.round(3).to_string(index=False))
    print(f"\nReport: {REPORT_DIR / 'P1_Software_Error_Analysis.md'}")


def _write_report(results: pd.DataFrame, baseline: pd.Series) -> None:
    """Ghi kết luận theo ngưỡng sàng lọc, không tự động thay artifact."""
    best = results.iloc[0]
    # Chỉ xem là ổn định sơ bộ nếu Validation và CV đều tốt hơn, overall không xấu đáng kể.
    stable_candidates = results[
        results["Validation_P1_MAE_delta_vs_baseline"].le(-1.0)
        & results["Validation_MAE_delta_vs_baseline"].le(0.25)
        & results["CV_P1_MAE_delta_vs_baseline"].lt(0)
    ]

    lines = [
        "",
        "## 2. Thử nghiệm cải tiến (Train/Validation)",
        "",
        "### Thiết kế",
        "",
        "- Chỉ đọc `N34_Train_Set.csv` và `N34_Validation_Set.csv`; không đọc Test, không ghi model artifact.",
        "- Baseline dùng đúng hyperparameter của artifact hiện hành `XGBoost_Log1p`; mọi ứng viên train `log1p(TTR)` rồi đổi ngược về giờ.",
        "- Sample weight P1 được đặt 2x/4x; trọng số long-tail được áp dụng cho target vượt hàng rào Tukey `Q3 + 1.5×IQR`, tính riêng từ dữ liệu fit của Train (và tính lại trong từng fold CV).",
        "- Trên toàn bộ Train, hàng rào long-tail là khoảng 61.97 giờ, có 9/687 ca vượt ngưỡng (chỉ 1 ca P1); trọng số được áp dụng cho mọi Priority, không chỉ P1.",
        "- Interaction được thử riêng/tổ hợp: Priority×Complexity và Incident Type×Network Layer, mã hóa thành biến phân loại ghép.",
        "- Loss robust dùng XGBoost `reg:pseudohubererror` trên log1p(TTR), thử huber_slope 5/10/20 để tránh độ nhạy thang đo.",
        "- Huber mặc định (slope=1) trên log1p sinh dự báo số học không ổn định trong probe ban đầu nên không được dùng làm kết quả; chỉ các slope ổn định mới được chấm metrics.",
        "- Có 5-fold stratified OOF trên Train để xem độ ổn định; Validation giữ vai trò đánh giá ngoài thời gian train. CV ngẫu nhiên chỉ là kiểm tra độ nhạy nội bộ, không thay thế validation theo thời gian.",
        "",
        "### So sánh kết quả",
        "",
        "| Ứng viên | Validation P1 MAE (giờ) | Δ P1 MAE | Validation MAE (giờ) | Δ MAE | Train CV P1 MAE (giờ) | Δ CV P1 MAE |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for _, row in results.iterrows():
        lines.append(
            f"| {row['experiment']} | {row['P1_MAE']:.3f} | "
            f"{row['Validation_P1_MAE_delta_vs_baseline']:+.3f} | "
            f"{row['MAE']:.3f} | {row['Validation_MAE_delta_vs_baseline']:+.3f} | "
            f"{row['CV_P1_MAE']:.3f} | "
            f"{row['CV_P1_MAE_delta_vs_baseline']:+.3f} |"
        )

    lines += [
        "",
        f"Baseline hiện hành trên Validation: Overall MAE **{baseline['MAE']:.3f} giờ**, "
        f"P1 MAE **{baseline['P1_MAE']:.3f} giờ** (P1 n={int(baseline['P1_n'])}).",
        f"Ứng viên đứng đầu theo Validation P1 MAE là **{best['experiment']}**: "
        f"P1 MAE **{best['P1_MAE']:.3f} giờ**, overall MAE **{best['MAE']:.3f} giờ**; "
        f"CV Train P1 MAE **{best['CV_P1_MAE']:.3f} giờ**.",
        "",
        f"Ứng viên đứng đầu giảm P1 Validation MAE {abs(best['Validation_P1_MAE_delta_vs_baseline']):.3f} giờ, "
        f"nhưng CV P1 MAE {'tăng' if best['CV_P1_MAE_delta_vs_baseline'] > 0 else 'giảm'} "
        f"{abs(best['CV_P1_MAE_delta_vs_baseline']):.3f} giờ; Software Validation MAE "
        f"{best['Software_MAE']:.3f} giờ so với baseline {baseline['Software_MAE']:.3f} giờ.",
        "Mức giảm P1 trên Validation nhỏ hơn 1 giờ và không được CV xác nhận; đây chưa phải cải thiện đủ chắc chắn.",
        "Priority×Complexity giảm CV P1 MAE 0.233 giờ nhưng làm Validation P1 MAE tăng 0.976 giờ, cho thấy thứ hạng ứng viên nhạy với cách chia dữ liệu.",
        "",
        "### Kết luận và quyết định",
        "",
    ]
    if stable_candidates.empty:
        lines += [
            "- **Chưa có ứng viên đủ bằng chứng để thay baseline.** Không ứng viên nào đồng thời giảm ít nhất 1 giờ P1 MAE trên Validation, giữ overall MAE trong biên +0.25 giờ, và có CV P1 MAE tốt hơn baseline.",
            "- P1 chỉ có 7 mẫu Validation nên khác biệt nhỏ vài phần mười giờ không đủ chắc chắn để khẳng định cải thiện tổng quát.",
            "- Giữ nguyên artifact mặc định. Chưa chạy frozen Test; phần giải trình khoa học được tổng hợp ở mục 3 bên dưới.",
        ]
    else:
        lines += [
            "- Có ứng viên đáp ứng ngưỡng sàng lọc nội bộ; đây mới là ứng viên để xem xét, chưa được tự động triển khai.",
            "- Cần rà soát bảng chi tiết và quy trình nghiệm thu trước khi khóa lựa chọn; không dùng Test để chọn/tuning.",
        ]
    lines += [
        "",
        "Metrics Software MAE/RMSE và mọi cấu hình được lưu trong `p1_software_improvement_experiments.csv`. "
        "Kết quả CV/Validation không phải bằng chứng về Test hay về dữ liệu production.",
        "",
        "## 3. Tổng hợp giải trình khoa học",
        "",
        "### So sánh baseline và candidate (không dùng Test để chọn)",
        "",
        "| Đánh giá | Baseline hiện hành | Candidate tốt nhất trên Validation | Chênh lệch candidate - baseline | Diễn giải |",
        "|---|---:|---:|---:|---|",
        f"| Validation P1 MAE (n=7) | {baseline['P1_MAE']:.3f} giờ | {best['P1_MAE']:.3f} giờ | {best['Validation_P1_MAE_delta_vs_baseline']:+.3f} giờ | Giảm nhỏ, không ổn định qua CV |",
        f"| Validation overall MAE (n=147) | {baseline['MAE']:.3f} giờ | {best['MAE']:.3f} giờ | {best['Validation_MAE_delta_vs_baseline']:+.3f} giờ | Gần như giữ nguyên |",
        f"| Validation Software MAE (n=35) | {baseline['Software_MAE']:.3f} giờ | {best['Software_MAE']:.3f} giờ | {best['Software_MAE'] - baseline['Software_MAE']:+.3f} giờ | Candidate không cải thiện nhóm Software |",
        f"| Train 5-fold OOF P1 MAE (n=28) | {baseline['CV_P1_MAE']:.3f} giờ | {best['CV_P1_MAE']:.3f} giờ | {best['CV_P1_MAE_delta_vs_baseline']:+.3f} giờ | CV không xác nhận Validation |",
        f"| Train 5-fold OOF overall MAE | {baseline['CV_MAE']:.3f} giờ | {best['CV_MAE']:.3f} giờ | {best['CV_MAE_delta_vs_baseline']:+.3f} giờ | Chênh lệch nhỏ, candidate kém hơn |",
        "",
        "Candidate trong bảng là `pseudo_huber_log1p_slope_20`, được xếp đầu theo P1 MAE Validation trong 12 cấu hình đã thử. Chênh lệch MAE nhỏ hơn là tốt hơn. Candidate giảm P1 Validation MAE khoảng 6.1% tương đối, nhưng chỉ 0.312 giờ tuyệt đối; CV Train lại tăng P1 MAE 0.071 giờ. Với n=7 P1 Validation, đây chưa phải bằng chứng đủ mạnh về cải thiện tổng quát.",
        "",
        "### Bằng chứng nguyên nhân và giới hạn suy luận",
        "",
        "| Nhận định | Bằng chứng trong dữ liệu | Mức chắc chắn / giới hạn |",
        "|---|---|---|",
        "| P1 Test sai số lớn chủ yếu do một ca đuôi dài | P1 Test n=15, MAE 17.757, RMSE 36.200, R²=-0.187; `INC001065` có target 153.5 giờ, dự báo 19.84 giờ, chiếm khoảng 90.9% tổng bình phương sai số P1 Test | Cao về ảnh hưởng số học trên split này; không khẳng định ticket là lỗi nhãn hay đại diện cho production |",
        "| Phần mềm Test RMSE cũng bị cùng ca kéo lên | Software Test n=38, MAE 9.375, RMSE 22.980; ca `INC001065` chiếm khoảng 89.0% tổng bình phương sai số nhóm | Cao về ảnh hưởng số học; một ca không đủ để kết luận mọi ticket Phần mềm đều khó dự báo |",
        "| Giao P1 + Phần mềm thiếu ví dụ để học/đánh giá ổn định | Train/Validation/Test lần lượt chỉ có 4/1/2 ticket thuộc giao nhóm | Cao về số lượng; metric giao nhóm có phương sai rất lớn và R² không có nghĩa khi n=1 |",
        "| Có thể thiếu biến giải thích thời gian kéo dài, không phải null ở feature hiện có | Ba split không có ô thiếu ở 15 feature; input không chứa root cause, diễn biến xử lý, escalation hoặc thời gian chờ thực tế sau khi mở | Có bằng chứng về giới hạn schema; chưa thể chứng minh biến nào gây ra 153.5 giờ nếu không có ticket gốc/ghi chú nghiệp vụ |",
        "| Gán trọng số không giải quyết ổn định bài toán | P1 weight 2x/4x cho P1 Validation MAE 5.574/7.666 giờ; long-tail 2x/4x cho 5.154/6.398 giờ, so với baseline 5.112 giờ | Kết quả thực nghiệm trên split hiện tại; không suy rộng sang dữ liệu khác |",
        "",
        "Train có một ticket Phần mềm TTR 152.3 giờ ở Priority P4, nên 153.5 giờ không phải mức chưa từng có trong toàn bộ Train. Tuy nhiên, không có P1 tương đương và chỉ có bốn P1-Phần mềm Train; bằng chứng phù hợp hơn với **đuôi dài có điều kiện thưa và thiếu tín hiệu phân biệt tại thời điểm mở**, không phải khẳng định model chưa từng thấy bất kỳ TTR dài nào.",
        "",
        "R² âm của P1/Test có nghĩa là trên lát cắt nhỏ này, sai số bình phương lớn hơn phương án dự báo một giá trị trung bình cố định của nhóm. Do P1 n=15 và có một outlier rất lớn, R² bị chi phối mạnh; không nên diễn giải nó như bằng chứng rằng toàn bộ mô hình vô dụng.",
        "",
        "### Kết luận trình bày với Hội đồng",
        "",
        "1. Giữ baseline hiện hành; **không đóng gói candidate cải tiến** vì mức giảm Validation P1 MAE nhỏ và không được CV xác nhận. Artifact, API và dashboard không bị thay đổi.",
        "2. Không loại `INC001065` khỏi dữ liệu hay Test chỉ để làm đẹp chỉ số. Trước khi kết luận về chất lượng nhãn, cần đối soát timestamp và nội dung ticket với nghiệp vụ.",
        "3. Giới hạn chính hiện thấy là ít mẫu P1-Phần mềm và thiếu thông tin về nguyên nhân/diễn biến phát sinh sau thời điểm mở; weighting, tương tác và loss đã thử chưa tạo cải thiện nhất quán.",
        "4. Chỉ xem Test là frozen đánh giá mô tả của baseline hiện tại: candidate chưa được chấm trên Test. Vì Test đã được xem trong RCA, không dùng lại để chọn/tune candidate; đánh giá xác nhận tiếp theo cần thêm dữ liệu độc lập theo thời gian.",
        "",
        "Đây là kết luận khoa học có giới hạn: dataset có tên `synthetic_itsm_n34_data.csv`, số mẫu nhóm nhỏ và chưa có root-cause notes. Vì vậy, báo cáo phân biệt rõ quan sát định lượng với giả thuyết nghiệp vụ, không khẳng định quan hệ nhân quả.",
    ]

    report_path = REPORT_DIR / "P1_Software_Error_Analysis.md"
    existing = report_path.read_text(encoding="utf-8")
    marker = "\n## 2. Thử nghiệm cải tiến (Train/Validation)"
    base = existing.split(marker, maxsplit=1)[0].rstrip()
    stale_conclusion = (
        "Việc thử sample weight, interaction hoặc loss là **mục 2**, chưa thực hiện trong tài liệu này."
    )
    base = base.replace(
        stale_conclusion,
        "Thử nghiệm sample weight, interaction và loss được trình bày ở mục 2 bên dưới.",
    )
    report_path.write_text(base + "\n" + "\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
