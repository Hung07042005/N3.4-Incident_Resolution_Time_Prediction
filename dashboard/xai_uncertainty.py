"""Classify interval width for SCRUM-61 without changing predictions."""

from dashboard.results import validate_prediction

# P75 (linear interpolation) of the 147 interval widths from
# data/N34_Validation_Set.csv using best_ttr_model.joblib and interval_from_ttr.
# Compare at the displayed precision and include ties at the threshold.
HIGH_UNCERTAINTY_WIDTH_HOURS = 36.62


def high_uncertainty_width(prediction) -> float | None:
    """Return the width of a valid, unusually wide real interval, if present."""
    try:
        validate_prediction(prediction)
    except (ValueError, OverflowError):
        return None

    if (
        prediction.get('is_demo')
        or prediction.get('is_mock')
        or 'MOCK' in (prediction.get('interval_method') or '').upper()
    ):
        return None

    lower = prediction.get('lower_hours')
    if lower is None:
        return None

    width = float(prediction['upper_hours'] - lower)
    return width if round(width, 2) >= HIGH_UNCERTAINTY_WIDTH_HOURS else None
