"""TASK-4: dự báo và khoảng thực nghiệm, không ghi SQLite."""
from functools import lru_cache
from pathlib import Path
import math
from time import perf_counter
import numpy as np
import pandas as pd
from dashboard.incident_form import validate_features
from src.prediction_service import FEATURE_COLUMNS, predict_incident_ttr, _load_model_artifact

VALIDATION_PATH = Path(__file__).resolve().parents[1] / 'data' / 'N34_Validation_Set.csv'
INTERVAL_METHOD = 'Empirical absolute residual quantile (Validation, nominal 90%)'


def residual_radius(actual, predicted, coverage=0.90):
    """Phân vị sai số tuyệt đối theo thứ hạng ceil((n+1)*coverage)."""
    a, p = np.asarray(actual, dtype=float), np.asarray(predicted, dtype=float)
    if a.ndim != 1 or a.shape != p.shape or not a.size:
        raise ValueError('Dữ liệu hiệu chỉnh không hợp lệ.')
    if not np.isfinite(a).all() or not np.isfinite(p).all() or (a < 0).any() or (p < 0).any():
        raise ValueError('TTR hiệu chỉnh phải hữu hạn và không âm.')
    if not 0 < coverage < 1:
        raise ValueError('Mức bao phủ phải nằm giữa 0 và 1.')
    k = math.ceil((len(a)+1)*coverage)
    if k > len(a):
        raise ValueError('Không đủ mẫu hiệu chỉnh cho mức bao phủ này.')
    return float(np.sort(np.abs(a-p))[k-1])


@lru_cache(maxsize=1)
def calibration_radius():
    df = pd.read_csv(VALIDATION_PATH)
    rows = df.loc[:, list(FEATURE_COLUMNS)].to_dict('records')
    predictions = [predict_incident_ttr(row) for row in rows]
    return residual_radius(df['target_ttr_hours'], predictions)


@lru_cache(maxsize=256)
def dynamic_radius(priority, incident_type):
    """Chọn radius kiểm định động, ưu tiên exact → priority → incident → global."""
    artifact = _load_model_artifact()
    calibration = artifact.get('interval_calibration')
    if not isinstance(calibration, dict):
        return calibration_radius()

    exact = calibration.get('priority_incident_radius_hours', {})
    exact_key = f'{priority}__{incident_type}'
    if exact_key in exact:
        radius = exact[exact_key]
    else:
        priority_map = calibration.get('priority_radius_hours', {})
        incident_map = calibration.get('incident_type_radius_hours', {})
        if priority in priority_map:
            radius = priority_map[priority]
        elif incident_type in incident_map:
            radius = incident_map[incident_type]
        else:
            radius = calibration.get('global_radius_hours')
    if not isinstance(radius, (int, float)) or not math.isfinite(float(radius)) or radius < 0:
        return calibration_radius()
    return float(radius)


def prepare_prediction():
    """Gọi trước submit để làm nóng model và cache khoảng dự báo."""
    return calibration_radius()


def interval_from_ttr(ttr_hours: float, priority: str | None = None, incident_type: str | None = None) -> dict:
    """Build a prediction interval without predicting or writing another ticket."""
    if (
        isinstance(ttr_hours, bool)
        or not isinstance(ttr_hours, (int, float))
        or not math.isfinite(ttr_hours)
        or ttr_hours < 0
    ):
        raise ValueError("TTR dự báo không hợp lệ.")

    ttr = float(ttr_hours)
    artifact = _load_model_artifact()
    calibration = artifact.get("interval_calibration")

    if priority is not None and incident_type is not None:
        radius = dynamic_radius(str(priority), str(incident_type))
        method = str(calibration.get("method", INTERVAL_METHOD)) if isinstance(calibration, dict) else INTERVAL_METHOD
        coverage = float(calibration["coverage"]) if isinstance(calibration, dict) and "coverage" in calibration else None
    else:
        radius = calibration_radius()
        method = INTERVAL_METHOD
        coverage = None

    if (
        isinstance(radius, bool)
        or not isinstance(radius, (int, float))
        or not math.isfinite(radius)
        or radius < 0
    ):
        raise ValueError("Bán kính hiệu chỉnh không hợp lệ.")

    lower = max(0.0, ttr - radius)
    upper = ttr + radius
    if not math.isfinite(upper):
        raise ValueError("Cận trên khoảng dự báo không hợp lệ.")

    result = {
        "ttr_hours": ttr,
        "lower_hours": lower,
        "upper_hours": upper,
        "interval_method": method,
    }
    if coverage is not None:
        result["coverage"] = coverage
    return result


def predict_incident(features: dict) -> dict:
    clean = validate_features(features)
    ttr = predict_incident_ttr(clean)
    if not math.isfinite(ttr) or ttr < 0:
        raise ValueError("TTR dự báo không hợp lệ.")
    return interval_from_ttr(ttr, str(clean.get("priority", "")), str(clean.get("incident_type", "")))


def predict_incident_with_explanation(features: dict) -> dict:
    """Preserve the prediction if the optional explanation fails; no DB writes."""
    from src.explanation_service import explain_incident
    clean = validate_features(features)
    started = perf_counter()
    result = predict_incident(clean)
    prediction_ms = (perf_counter() - started) * 1000
    started = perf_counter()
    try:
        result['explanation'] = explain_incident(clean, result['ttr_hours'])
        result['explanation_error'] = None
    except Exception as exc:
        result['explanation'] = None
        result['explanation_error'] = str(exc)
    result['timings'] = {
        'prediction_ms': prediction_ms,
        'xai_ms': (perf_counter() - started) * 1000,
    }
    return result
