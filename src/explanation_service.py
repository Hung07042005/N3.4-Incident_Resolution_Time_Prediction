"""Local TreeSHAP explanations in hours for the TASK-3 XGBoost pipeline."""
import math
import numpy as np
import pandas as pd
import xgboost as xgb
from src.prediction_service import FEATURE_COLUMNS, _load_model_artifact


def group_contributions(names, values):
    if len(names) != len(values) or not np.isfinite(values).all():
        raise ValueError('Invalid SHAP contributions')
    grouped = dict.fromkeys(FEATURE_COLUMNS, 0.0)
    seen = set()
    for name, value in zip(names, values):
        kind, _, suffix = name.partition('__')
        matches = [f for f in FEATURE_COLUMNS if
                   (kind == 'numeric' and suffix == f) or
                   (kind == 'categorical' and suffix.startswith(f + '_'))]
        if len(matches) != 1:
            raise ValueError(f'Cannot map transformed feature: {name}')
        feature = matches[0]
        grouped[feature] += float(value)
        seen.add(feature)
    if seen != set(FEATURE_COLUMNS):
        raise ValueError('Incomplete feature mapping')
    return grouped


def explain_incident(features: dict, predicted_ttr: float | None = None) -> dict:
    artifact = _load_model_artifact()
    pipeline = artifact['pipeline']
    pre = pipeline.named_steps['preprocessor']
    model = pipeline.named_steps['model']
    if model.get_xgb_params().get('objective') != 'reg:squarederror':
        raise ValueError('Unsupported objective for additive explanations in hours')
    frame = pd.DataFrame([{f: features[f] for f in FEATURE_COLUMNS}])
    matrix = xgb.DMatrix(pre.transform(frame), missing=model.missing)
    end = getattr(model, 'best_iteration', None)
    kwargs = {} if end is None else {'iteration_range': (0, end + 1)}
    vals = model.get_booster().predict(matrix, pred_contribs=True, **kwargs)[0]
    grouped = group_contributions(pre.get_feature_names_out(), vals[:-1])
    base = float(vals[-1])
    reconstructed = base + math.fsum(grouped.values())
    actual = float(pipeline.predict(frame)[0]) if predicted_ttr is None else float(predicted_ttr)
    if not math.isfinite(base) or not math.isclose(actual, reconstructed, abs_tol=0.001, rel_tol=0):
        raise ValueError('SHAP additivity check failed')
    rows = [{'feature': f, 'value': frame.iloc[0][f].item() if isinstance(frame.iloc[0][f], np.generic) else frame.iloc[0][f], 'contribution_hours': v} for f,v in grouped.items()]
    rows.sort(key=lambda r: -abs(r['contribution_hours']))
    return {'method': 'XGBoost TreeSHAP (grouped by original feature)', 'base_value_hours': base, 'contributions': rows, 'reconstructed_ttr_hours': reconstructed, 'additivity_error_hours': abs(actual-reconstructed)}
