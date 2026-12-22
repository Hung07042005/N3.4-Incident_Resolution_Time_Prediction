"""SCRUM-75: Operational history and prediction accuracy dashboard."""

import math
import sqlite3
from contextlib import closing
from pathlib import Path

import streamlit as st

from dashboard.backlog import SLA_THRESHOLDS_HOURS


HISTORY_COLUMNS = [
    "Mã sự cố",
    "Priority",
    "TTR Dự báo (h)",
    "TTR Thực tế (h)",
    "Độ lệch (h)",
    "Đạt/Trễ SLA",
]


def _valid_hours(value):
    """Return True for finite, non-negative numeric values."""
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and value >= 0
    )


def load_resolved_history(*, demo=False, state=None, db_path=None):
    """Read resolved tickets without modifying the database."""

    if demo:
        rows = (state or {}).get("demo_tickets", [])

        return [
            dict(row)
            for row in rows
            if row.get("status") == "Resolved"
        ]

    if db_path is None:
        raise ValueError("db_path is required in SQLite mode")

    path = Path(db_path).resolve()

    if not path.is_file():
        raise FileNotFoundError(f"Database not found: {path}")

    uri = path.as_uri() + "?mode=ro"

    with closing(sqlite3.connect(uri, uri=True)) as connection:
        connection.row_factory = sqlite3.Row

        columns = {
            row["name"]
            for row in connection.execute(
                "PRAGMA table_info(incidents)"
            )
        }

        required = {
            "ticket_id",
            "priority",
            "status",
            "predicted_ttr_hours",
            "resolved_at",
            "actual_ttr_hours",
        }

        missing = required - columns

        if missing:
            raise RuntimeError(
                "SQLite chưa có schema lịch sử: "
                + ", ".join(sorted(missing))
            )

        rows = connection.execute(
            """
            SELECT
                ticket_id,
                priority,
                predicted_ttr_hours,
                actual_ttr_hours,
                resolved_at
            FROM incidents
            WHERE status = 'Resolved'
            ORDER BY
                resolved_at IS NULL,
                resolved_at DESC,
                ticket_id ASC
            """
        ).fetchall()

        return [dict(row) for row in rows]


def calculate_history_metrics(rows):
    """Calculate operational metrics from resolved tickets."""

    history = []
    errors = []
    sla_results = []

    for row in rows:
        if row.get("status", "Resolved") != "Resolved":
            continue

        priority = row.get("priority")
        predicted = row.get("predicted_ttr_hours")
        actual = row.get("actual_ttr_hours")

        prediction_valid = _valid_hours(predicted)
        actual_valid = _valid_hours(actual)

        error = None

        if prediction_valid and actual_valid:
            error = abs(actual - predicted)
            errors.append(error)

        threshold = SLA_THRESHOLDS_HOURS.get(priority)

        sla_status = "Chưa đủ dữ liệu"

        if actual_valid and threshold is not None:
            passed = actual <= threshold
            sla_results.append(passed)

            sla_status = (
                "Đạt SLA" if passed else "Trễ SLA"
            )

        history.append(
            {
                "Mã sự cố": row.get("ticket_id"),
                "Priority": priority,
                "TTR Dự báo (h)": (
                    round(predicted, 4)
                    if prediction_valid else None
                ),
                "TTR Thực tế (h)": (
                    round(actual, 4)
                    if actual_valid else None
                ),
                "Độ lệch (h)": (
                    round(error, 4)
                    if error is not None else None
                ),
                "Đạt/Trễ SLA": sla_status,
            }
        )

    mae = (
        sum(errors) / len(errors)
        if errors else None
    )

    sla_rate = (
        100 * sum(sla_results) / len(sla_results)
        if sla_results else None
    )

    return {
        "closed_count": len(history),
        "mae": mae,
        "mae_sample_count": len(errors),
        "sla_rate": sla_rate,
        "sla_sample_count": len(sla_results),
        "history": history,
    }


def render_history_view(*, demo=False, state=None, db_path=None):
    """Render SCRUM-75 operational history dashboard."""

    st.subheader("📊 Lịch sử & Độ chính xác vận hành")

    try:
        resolved_rows = load_resolved_history(
            demo=demo,
            state=state,
            db_path=db_path,
        )

        metrics = calculate_history_metrics(resolved_rows)

    except (OSError, sqlite3.Error, RuntimeError, ValueError):
        st.error(
            "Không thể tải lịch sử sự cố. "
            "Kiểm tra database và schema Resolved."
        )
        return

    col1, col2, col3 = st.columns(3)

    with col1:
        st.metric(
            "Số ca đã đóng",
            metrics["closed_count"],
        )

    with col2:
        mae = metrics["mae"]

        st.metric(
            "MAE thực tế vận hành",
            f"{mae:.2f} giờ" if mae is not None else "N/A",
        )

    with col3:
        sla_rate = metrics["sla_rate"]

        st.metric(
            "Tỷ lệ đạt SLA",
            (
                f"{sla_rate:.1f}%"
                if sla_rate is not None else "N/A"
            ),
        )

    st.caption(
        f"MAE: {metrics['mae_sample_count']} ca đủ dữ liệu. "
        f"SLA: {metrics['sla_sample_count']} ca đủ dữ liệu."
    )

    st.caption(
        "SLA tham chiếu: "
        "P1 ≤ 12h · P2 ≤ 24h · P3 ≤ 36h · P4 ≤ 48h. "
        "Kết quả SLA chính thức cần được xác nhận theo quy định vận hành."
    )

    if not metrics["history"]:
        st.info("Chưa có sự cố nào được giải quyết.")
        return

    st.dataframe(
        metrics["history"],
        column_order=HISTORY_COLUMNS,
        hide_index=True,
        use_container_width=True,
    )