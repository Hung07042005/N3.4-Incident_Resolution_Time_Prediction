"""SCRUM-61: Vietnamese ticket-local TreeSHAP summary.

This module only describes an already validated prepare_explanation() view.
It never predicts, recomputes SHAP, writes SQLite, or changes additivity.
"""

from collections.abc import Mapping
from math import isfinite
from numbers import Real


def _hours(value: float, *, signed: bool = False) -> str:
    """Format hours using Vietnamese decimal separators."""
    if signed:
        sign = "+" if value > 0 else "−" if value < 0 else ""
    else:
        sign = "−" if value < 0 else ""

    return sign + f"{abs(value):.2f}".replace(".", ",")


def _factor_text(row: Mapping) -> str:
    """Describe one normalized TreeSHAP contribution."""
    label = str(row["label"])
    value = row["value"]
    contribution = float(row["contribution_hours"])

    if isinstance(value, bool):
        value_text = "Có" if value else "Không"
    elif value in (0, 1) and row.get("feature") in (
        "vendor_support_expected_at_open",
        "is_off_hours_at_open",
    ):
        value_text = "Có" if value == 1 else "Không"
    else:
        value_text = str(value)

    return (
        f"{label} ({value_text}, "
        f"{_hours(contribution, signed=True)} giờ)"
    )


def build_xai_summary(view: Mapping) -> str:
    """Build a concise Vietnamese summary from validated local XAI data.

    Args:
        view: The result of dashboard.explanation_view.prepare_explanation().

    Returns:
        A 2-3 sentence Vietnamese explanation.

    Raises:
        ValueError: If the normalized view has invalid required fields.
    """
    if not isinstance(view, Mapping):
        raise ValueError("Dữ liệu giải thích không hợp lệ.")

    base = view.get("base_hours")
    ttr = view.get("ttr_hours")
    rows = view.get("rows")

    for name, value in (("base_hours", base), ("ttr_hours", ttr)):
        if (
            isinstance(value, bool)
            or not isinstance(value, Real)
            or not isfinite(value)
        ):
            raise ValueError(f"{name} phải là số hữu hạn.")

    if ttr < 0:
        raise ValueError("TTR không được âm.")

    if not isinstance(rows, list) or not rows:
        raise ValueError("Danh sách đóng góp XAI không hợp lệ.")

    factors = []

    for row in rows:
        if not isinstance(row, Mapping):
            raise ValueError("Yếu tố XAI không hợp lệ.")

        if not isinstance(row.get("label"), str):
            raise ValueError("Nhãn yếu tố XAI không hợp lệ.")

        contribution = row.get("contribution_hours")

        if (
            isinstance(contribution, bool)
            or not isinstance(contribution, Real)
            or not isfinite(contribution)
        ):
            raise ValueError("Đóng góp XAI phải là số hữu hạn.")

        factors.append(row)

    # Selection only. No contribution is changed or rounded.
    ranked = sorted(
        (row for row in factors if row["contribution_hours"] != 0),
        key=lambda row: (
            -abs(row["contribution_hours"]),
            str(row.get("feature", "")),
        ),
    )

    # Always preserve the actual top three absolute contributions.
    # Do not replace a stronger factor merely to represent both directions.
    selected = ranked[:3]

    positive_factors = [
        row for row in selected
        if row["contribution_hours"] > 0
    ]
    negative_factors = [
        row for row in selected
        if row["contribution_hours"] < 0
    ]

    difference = ttr - base

    if difference > 0:
        comparison = f"cao hơn mức nền {_hours(difference, signed=True)} giờ"
    elif difference < 0:
        comparison = f"thấp hơn mức nền {_hours(abs(difference))} giờ"
    else:
        comparison = "bằng mức nền"

    sentences = [
        f"TTR dự báo {_hours(ttr)} giờ, {comparison}."
    ]

    if positive_factors:
        factors_text = " và ".join(
            _factor_text(row) for row in positive_factors
        )
        sentences.append(
            "Các yếu tố góp phần làm tăng thời gian xử lý dự báo "
            f"nổi bật nhất gồm {factors_text}."
        )

    if negative_factors:
        factors_text = " và ".join(
            _factor_text(row) for row in negative_factors
        )
        sentences.append(
            "Các yếu tố góp phần rút ngắn thời gian xử lý dự báo "
            f"nổi bật nhất gồm {factors_text}."
        )

    if not positive_factors and not negative_factors:
        sentences.append(
            "Không có yếu tố riêng lẻ nào làm thay đổi "
            "TTR dự báo so với mức nền."
        )

    return " ".join(sentences)