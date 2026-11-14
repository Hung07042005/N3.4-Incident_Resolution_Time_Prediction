"""Các hàm hỗ trợ đánh giá những artifact Baseline N3.4 đã lưu."""

from collections.abc import Mapping
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.dummy import DummyRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

TARGET = "target_ttr_hours"
EXCLUDED_COLUMNS = ("ticket_id", "open_time", "resolved_at", TARGET)
EXPECTED_FEATURES = (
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
)
NUMERIC_FEATURES = (
    "affected_customers_est_at_open",
    "complexity_est_at_open",
    "distance_to_site_km_est_at_open",
    "team_backlog_at_open",
    "vendor_support_expected_at_open",
    "is_off_hours_at_open",
)
CATEGORICAL_FEATURES = tuple(
    feature for feature in EXPECTED_FEATURES if feature not in NUMERIC_FEATURES
)
MODEL_NAMES = (
    "Linear Regression",
    "Mean Predictor",
    "Dummy Regressor (mean)",
)
SPLITS = ("Train", "Validation", "Test")
TTR_LABELS = (
    "<= Tứ phân vị 1 (Train)",
    "(Tứ phân vị 1, Tứ phân vị 2] (Train)",
    "(Tứ phân vị 2, Tứ phân vị 3] (Train)",
    "> Tứ phân vị 3 (Train)",
)

_MODEL_FILES = {
    MODEL_NAMES[0]: "N34_Baseline_Linear_Regression_v1.joblib",
    MODEL_NAMES[1]: "N34_Baseline_Mean_Predictor_v1.joblib",
    MODEL_NAMES[2]: "N34_Baseline_Dummy_Regressor_v1.joblib",
}
_TRAINING_REFERENCE = {
    ("Linear Regression", "Train"): (7.3774, 11.9184, 0.4153),
    ("Linear Regression", "Validation"): (6.1422, 7.7959, 0.5841),
    ("Linear Regression", "Test"): (7.5463, 13.7063, 0.2242),
    ("Mean Predictor", "Train"): (11.0788, 15.5869, 0.0000),
    ("Mean Predictor", "Validation"): (9.9911, 12.1961, -0.0178),
    ("Mean Predictor", "Test"): (10.2774, 15.5610, None),
    ("Dummy Regressor (mean)", "Train"): (11.0788, 15.5869, 0.0000),
    ("Dummy Regressor (mean)", "Validation"): (9.9911, 12.1961, -0.0178),
    ("Dummy Regressor (mean)", "Test"): (10.2774, 15.5610, None),
}


def find_project_root(start: Path | str | None = None) -> Path:
    """Tìm thư mục gốc dự án chứa dữ liệu và các mô hình Baseline."""
    candidate = Path(start).expanduser().resolve() if start is not None else Path(__file__).resolve()
    if candidate.is_file():
        candidate = candidate.parent

    for path in (candidate, *candidate.parents):
        if (
            all((path / "data" / f"N34_{split}_Set.csv").is_file() for split in SPLITS)
            and (path / "models").is_dir()
        ):
            return path
    raise FileNotFoundError("Không tìm thấy thư mục gốc dự án N3.4 từ đường dẫn đã cho.")


def linear_feature_columns(model: object) -> tuple[str, ...]:
    """Trả về thứ tự feature đầu vào được lưu trong pipeline tuyến tính đã fit."""
    feature_names = getattr(model, "feature_names_in_", None)
    if feature_names is None:
        raise ValueError("Artifact Linear Regression không lưu tên các feature đầu vào.")
    return tuple(str(name) for name in feature_names)


def assert_matches_training_reference(
    metrics: pd.DataFrame, tolerance: float = 0.00011
) -> pd.DataFrame:
    """Đối chiếu chỉ số artifact với kết quả đã làm tròn trong notebook huấn luyện."""
    required = {"model", "split", "MAE_hours", "RMSE_hours", "R2"}
    missing_columns = required - set(metrics.columns)
    if missing_columns:
        raise ValueError(f"Bảng chỉ số thiếu các cột: {sorted(missing_columns)}")
    if metrics.duplicated(["model", "split"]).any():
        raise ValueError("Bảng chỉ số có các dòng model/split bị trùng.")

    indexed = metrics.set_index(["model", "split"])
    missing_rows = sorted(set(_TRAINING_REFERENCE) - set(indexed.index))
    if missing_rows:
        raise ValueError(f"Bảng chỉ số thiếu các dòng tham chiếu huấn luyện: {missing_rows}")

    comparisons = []
    mismatches = []
    for key, reference_values in _TRAINING_REFERENCE.items():
        actual = indexed.loc[key]
        for metric, reference in zip(
            ("MAE_hours", "RMSE_hours", "R2"), reference_values
        ):
            if reference is None:
                continue
            value = float(actual[metric])
            difference = abs(value - reference)
            comparisons.append(
                {
                    "model": key[0],
                    "split": key[1],
                    "metric": metric,
                    "training_reference": reference,
                    "artifact_evaluation": value,
                    "absolute_difference": difference,
                }
            )
            if not np.isfinite(value) or difference > tolerance:
                mismatches.append(
                    f"{key[0]} / {key[1]} / {metric}: "
                    f"expected {reference:.4f}, observed {value:.6f}"
                )

    if mismatches:
        raise AssertionError(
            "Chỉ số artifact không khớp với kết quả trong notebook huấn luyện "
            f"trong ngưỡng {tolerance:g}: " + "; ".join(mismatches)
        )
    return pd.DataFrame(comparisons)


def load_splits(root: Path | str | None = None) -> dict[str, pd.DataFrame]:
    """Đọc và kiểm tra ba tệp CSV chia tập mà không chỉnh sửa dữ liệu."""
    project_root = find_project_root(root)
    datasets = {
        split: pd.read_csv(project_root / "data" / f"N34_{split}_Set.csv")
        for split in SPLITS
    }

    train_columns = tuple(datasets["Train"].columns)
    expected_columns = set(EXPECTED_FEATURES) | set(EXCLUDED_COLUMNS)
    if set(train_columns) != expected_columns:
        raise ValueError(
            "Các cột của Train không khớp với schema đã kiểm tra. "
            f"Thiếu: {sorted(expected_columns - set(train_columns))}; "
            f"không mong đợi: {sorted(set(train_columns) - expected_columns)}."
        )

    known_ids: set[str] = set()
    for split, frame in datasets.items():
        if tuple(frame.columns) != train_columns:
            raise ValueError(f"Các cột hoặc thứ tự cột của {split} khác với Train.")
        actual_features = tuple(
            column for column in frame.columns if column not in EXCLUDED_COLUMNS
        )
        if actual_features != EXPECTED_FEATURES:
            raise ValueError(f"Các feature hoặc thứ tự feature của {split} khác với huấn luyện.")
        if frame[list(EXPECTED_FEATURES) + [TARGET]].isna().any().any():
            raise ValueError(f"{split} có feature hoặc target bị thiếu.")
        if frame["ticket_id"].isna().any() or frame["ticket_id"].duplicated().any():
            raise ValueError(f"{split} có ticket_id bị thiếu hoặc trùng.")
        overlap = known_ids.intersection(frame["ticket_id"])
        if overlap:
            raise ValueError(f"{split} có ticket_id trùng với một tập đứng trước.")
        known_ids.update(frame["ticket_id"])

        target = pd.to_numeric(frame[TARGET], errors="raise").to_numpy(dtype=float)
        if not np.isfinite(target).all() or (target <= 0).any():
            raise ValueError(f"Target của {split} phải gồm các giá trị hữu hạn và dương.")

        opened = pd.to_datetime(frame["open_time"], errors="raise")
        resolved = pd.to_datetime(frame["resolved_at"], errors="raise")
        if not opened.is_monotonic_increasing:
            raise ValueError(f"{split} không được sắp xếp theo thời gian tăng dần của open_time.")
        if (resolved < opened).any():
            raise ValueError(f"{split} có resolved_at sớm hơn open_time.")

    return datasets


def load_baselines(root: Path | str | None = None) -> dict[str, object]:
    """Nạp các artifact Baseline đã lưu và kiểm tra giao diện đầu vào."""
    project_root = find_project_root(root)
    models = {
        name: joblib.load(project_root / "models" / filename)
        for name, filename in _MODEL_FILES.items()
    }

    linear = models[MODEL_NAMES[0]]
    if not isinstance(linear, Pipeline):
        raise TypeError("Artifact Linear Regression phải là một sklearn Pipeline đã fit.")
    if tuple(linear.named_steps) != ("preprocessor", "regressor"):
        raise ValueError("Các bước trong pipeline Linear Regression khác notebook huấn luyện.")
    if not isinstance(linear.named_steps["regressor"], LinearRegression):
        raise TypeError("Pipeline Linear Regression có bộ hồi quy không đúng dự kiến.")
    if linear_feature_columns(linear) != EXPECTED_FEATURES:
        raise ValueError("Thứ tự feature của artifact Linear Regression khác với huấn luyện.")

    preprocessor = linear.named_steps["preprocessor"]
    transformers = {
        name: (transformer, tuple(columns))
        for name, transformer, columns in preprocessor.transformers_
        if name != "remainder"
    }
    if set(transformers) != {"numeric", "categorical"}:
        raise ValueError("Các bước tiền xử lý của Linear Regression khác với huấn luyện.")
    numeric_transformer, numeric_columns = transformers["numeric"]
    categorical_transformer, categorical_columns = transformers["categorical"]
    if (
        not isinstance(numeric_transformer, StandardScaler)
        or numeric_columns != NUMERIC_FEATURES
        or not isinstance(categorical_transformer, OneHotEncoder)
        or categorical_columns != CATEGORICAL_FEATURES
    ):
        raise ValueError("Schema tiền xử lý của Linear Regression khác với huấn luyện.")

    mean_model = models[MODEL_NAMES[1]]
    if not isinstance(mean_model, dict) or set(mean_model) != {"strategy", "constant"}:
        raise TypeError("Artifact Mean Predictor phải chứa các khóa strategy và constant.")
    if mean_model["strategy"] != "mean":
        raise ValueError("Artifact Mean Predictor không sử dụng strategy mean.")
    mean_constant = float(mean_model["constant"])
    if not np.isfinite(mean_constant):
        raise ValueError("Giá trị constant của Mean Predictor phải hữu hạn.")

    dummy = models[MODEL_NAMES[2]]
    if not isinstance(dummy, DummyRegressor):
        raise TypeError("Artifact Dummy Regressor phải là một DummyRegressor đã fit.")
    if dummy.strategy != "mean" or getattr(dummy, "n_features_in_", None) != 1:
        raise ValueError(
            "Dummy Regressor phải dùng strategy mean và giao diện huấn luyện một cột."
        )
    dummy_constant = np.asarray(dummy.constant_, dtype=float).reshape(-1)
    if (
        dummy_constant.size != 1
        or not np.isfinite(dummy_constant[0])
        or not np.isclose(dummy_constant[0], mean_constant, rtol=0, atol=1e-10)
    ):
        raise ValueError("Giá trị constant của Mean Predictor và Dummy Regressor không khớp.")

    return models


def predict_baselines(
    models: Mapping[str, object],
    datasets: Mapping[str, pd.DataFrame],
) -> dict[str, dict[str, np.ndarray]]:
    """Dự đoán trên mọi tập bằng artifact đã lưu; không fit hoặc fit lại estimator."""
    if set(models) != set(MODEL_NAMES):
        raise ValueError(f"Mô hình yêu cầu là {MODEL_NAMES}, nhưng nhận được {tuple(models)}.")
    if set(datasets) != set(SPLITS):
        raise ValueError(f"Các tập yêu cầu là {SPLITS}, nhưng nhận được {tuple(datasets)}.")

    predictions: dict[str, dict[str, np.ndarray]] = {}
    for split in SPLITS:
        frame = datasets[split]
        feature_columns = tuple(
            column for column in frame.columns if column not in EXCLUDED_COLUMNS
        )
        if feature_columns != EXPECTED_FEATURES:
            raise ValueError(f"Các feature hoặc thứ tự feature của {split} khác với huấn luyện.")
        features = frame.loc[:, EXPECTED_FEATURES]
        split_predictions = {
            MODEL_NAMES[0]: np.asarray(
                models[MODEL_NAMES[0]].predict(features), dtype=float
            ).reshape(-1),
            MODEL_NAMES[1]: np.full(
                len(frame), float(models[MODEL_NAMES[1]]["constant"]), dtype=float
            ),
            MODEL_NAMES[2]: np.asarray(
                models[MODEL_NAMES[2]].predict(features.iloc[:, [0]]), dtype=float
            ).reshape(-1),
        }
        for model_name, values in split_predictions.items():
            if values.shape != (len(frame),) or not np.isfinite(values).all():
                raise ValueError(f"{model_name} trả về dự đoán không hợp lệ cho {split}.")
        predictions[split] = split_predictions
    return predictions


def regression_metrics(y_true: object, y_pred: object) -> dict[str, float]:
    """Tính các chỉ số hồi quy theo đơn vị giờ TTR."""
    actual = np.asarray(y_true, dtype=float).reshape(-1)
    predicted = np.asarray(y_pred, dtype=float).reshape(-1)
    if actual.size == 0 or actual.shape != predicted.shape:
        raise ValueError("Số lượng giá trị thực tế và dự đoán phải bằng nhau và lớn hơn 0.")
    if not np.isfinite(actual).all() or not np.isfinite(predicted).all():
        raise ValueError("Giá trị thực tế và dự đoán phải hữu hạn.")
    return {
        "MAE_hours": float(mean_absolute_error(actual, predicted)),
        "RMSE_hours": float(np.sqrt(mean_squared_error(actual, predicted))),
        "R2": float(r2_score(actual, predicted)),
    }


def metrics_table(
    datasets: Mapping[str, pd.DataFrame],
    predictions: Mapping[str, Mapping[str, np.ndarray]],
) -> pd.DataFrame:
    """Trả về MAE, RMSE và R² cho từng mô hình và tập dữ liệu."""
    rows = []
    for split in SPLITS:
        if split not in datasets or split not in predictions:
            raise ValueError(f"Thiếu dữ liệu hoặc dự đoán cho {split}.")
        actual = datasets[split][TARGET]
        for model_name in MODEL_NAMES:
            values = predictions[split][model_name]
            rows.append(
                {
                    "model": model_name,
                    "split": split,
                    "n": len(actual),
                    **regression_metrics(actual, values),
                }
            )
    return pd.DataFrame(rows)


def generalization_table(metrics: pd.DataFrame) -> pd.DataFrame:
    """Tóm tắt chênh lệch chỉ số từ Train sang Validation/Test cho từng Baseline."""
    rows = []
    for model_name in MODEL_NAMES:
        model_metrics = metrics.loc[metrics["model"].eq(model_name)].set_index("split")
        missing_splits = set(SPLITS) - set(model_metrics.index)
        if missing_splits:
            raise ValueError(f"Chỉ số của {model_name} thiếu các tập: {sorted(missing_splits)}")
        for metric in ("MAE_hours", "RMSE_hours", "R2"):
            train = float(model_metrics.loc["Train", metric])
            validation = float(model_metrics.loc["Validation", metric])
            test = float(model_metrics.loc["Test", metric])
            rows.append(
                {
                    "model": model_name,
                    "metric": metric,
                    "Train": train,
                    "Validation": validation,
                    "Validation_minus_Train": validation - train,
                    "Test": test,
                    "Test_minus_Train": test - train,
                }
            )
    return pd.DataFrame(rows)


def test_comparison_table(metrics: pd.DataFrame) -> pd.DataFrame:
    """Trả về chỉ số Test theo thứ tự mô hình cố định, không xếp hạng để tinh chỉnh."""
    test_metrics = metrics.loc[metrics["split"].eq("Test")].copy()
    if set(test_metrics["model"]) != set(MODEL_NAMES):
        raise ValueError("Chỉ số Test phải có đúng ba Baseline đã lưu.")
    test_metrics["model"] = pd.Categorical(
        test_metrics["model"], categories=MODEL_NAMES, ordered=True
    )
    return test_metrics.sort_values("model").reset_index(drop=True)


def test_predictions_frame(
    datasets: Mapping[str, pd.DataFrame],
    predictions: Mapping[str, Mapping[str, np.ndarray]],
    split: str = "Test",
) -> pd.DataFrame:
    """Tạo bảng dự đoán và residual dạng dài cho một tập dữ liệu."""
    if split not in SPLITS:
        raise ValueError(f"Tập {split!r} không hợp lệ; các tập được hỗ trợ: {SPLITS}.")
    frame = datasets[split]
    rows = []
    for model_name in MODEL_NAMES:
        predicted = np.asarray(predictions[split][model_name], dtype=float)
        actual = frame[TARGET].to_numpy(dtype=float)
        residual = predicted - actual
        rows.append(
            pd.DataFrame(
                {
                    "ticket_id": frame["ticket_id"].to_numpy(),
                    "model": model_name,
                    "actual_ttr_hours": actual,
                    "predicted_ttr_hours": predicted,
                    "residual_hours": residual,
                    "absolute_error_hours": np.abs(residual),
                    "priority": frame["priority"].to_numpy(),
                    "incident_type": frame["incident_type"].to_numpy(),
                }
            )
        )
    return pd.concat(rows, ignore_index=True)


def error_analysis(
    datasets: Mapping[str, pd.DataFrame],
    predictions: Mapping[str, Mapping[str, np.ndarray]],
    split: str = "Test",
) -> tuple[pd.DataFrame, np.ndarray]:
    """Tóm tắt lỗi Test theo mức ưu tiên, loại sự cố và khoảng TTR tính từ Train."""
    if split not in SPLITS:
        raise ValueError(f"Tập {split!r} không hợp lệ; các tập được hỗ trợ: {SPLITS}.")
    train_target = datasets["Train"][TARGET].to_numpy(dtype=float)
    thresholds = np.quantile(train_target, [0.25, 0.50, 0.75])
    if not np.all(np.diff(thresholds) > 0):
        raise ValueError("Các tứ phân vị target của Train không phân biệt; không thể chia khoảng TTR.")

    frame = datasets[split]
    rows = []
    for model_name in MODEL_NAMES:
        predicted = np.asarray(predictions[split][model_name], dtype=float)
        actual = frame[TARGET].to_numpy(dtype=float)
        errors = pd.DataFrame(
            {
                "actual": actual,
                "predicted": predicted,
                "priority": frame["priority"].to_numpy(),
                "incident_type": frame["incident_type"].to_numpy(),
                "actual_ttr_range": pd.cut(
                    actual,
                    bins=[-np.inf, *thresholds, np.inf],
                    labels=TTR_LABELS,
                    right=True,
                    include_lowest=True,
                ),
            }
        )
        for group_by in ("priority", "incident_type", "actual_ttr_range"):
            for group, values in errors.groupby(group_by, observed=True, sort=False):
                summary = regression_metrics(values["actual"], values["predicted"])
                rows.append(
                    {
                        "model": model_name,
                        "group_by": group_by,
                        "group": str(group),
                        "n": len(values),
                        **summary,
                        "mean_residual_hours": float(
                            (values["predicted"] - values["actual"]).mean()
                        ),
                    }
                )
    return pd.DataFrame(rows), thresholds
