"""Phân tích lỗi P1/Phần mềm bằng model có sẵn; không huấn luyện hay tuning."""
from __future__ import annotations

import unicodedata
from pathlib import Path
import sys
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Dùng đường dẫn theo thư mục dự án để script chạy được từ nhiều working directory.
DATA_DIR = ROOT / "data"
REPORT_DIR = ROOT / "reports" / "evaluation"
MODEL_PATH = ROOT / "models" / "best_ttr_model.joblib"
SPLITS = ("Train", "Validation", "Test")
TARGET = "target_ttr_hours"
SOFTWARE_LABEL = unicodedata.normalize("NFC", "Phần mềm")
BASE_COLUMNS = (
    "ticket_id",
    "open_time",
    "resolved_at",
    "priority",
    "incident_type",
    "region",
)


def _normalize_category(value: Any) -> str:
    # Chuẩn hóa Unicode để tránh cùng một nhãn tiếng Việt nhưng khác cách mã hóa.
    return unicodedata.normalize("NFC", str(value).strip())


def _metrics(frame: pd.DataFrame, subgroup: str, split: str) -> dict[str, Any]:
    actual = frame[TARGET].astype(float)
    predicted = frame["prediction"].astype(float)
    # Residual âm nghĩa là model dự báo thấp hơn thời gian thực tế.
    residual = predicted - actual
    return {
        "split": split,
        "subgroup": subgroup,
        "n": len(frame),
        "MAE_hours": mean_absolute_error(actual, predicted),
        "RMSE_hours": mean_squared_error(actual, predicted) ** 0.5,
        "R2": r2_score(actual, predicted) if len(frame) > 1 else np.nan,
        "mean_residual_hours": residual.mean(),
        "actual_min_hours": actual.min(),
        "actual_median_hours": actual.median(),
        "actual_max_hours": actual.max(),
    }


def main() -> None:
    # Nạp đúng artifact đang dùng; script chỉ đánh giá, không fit lại model.
    artifact = joblib.load(MODEL_PATH)
    if not isinstance(artifact, dict) or "pipeline" not in artifact:
        raise TypeError(f"Expected a pipeline model artifact at {MODEL_PATH}")
    features = tuple(artifact.get("features", ()))
    if not features:
        raise ValueError("The active model artifact does not declare its input features")

    p1_frames: list[pd.DataFrame] = []
    software_frames: list[pd.DataFrame] = []
    summary_rows: list[dict[str, Any]] = []
    split_quality_rows: list[dict[str, Any]] = []

    for split in SPLITS:
        # Tính lại dự báo cho từng tập để so sánh cùng một model giữa các giai đoạn.
        path = DATA_DIR / f"N34_{split}_Set.csv"
        data = pd.read_csv(path)
        required = set(BASE_COLUMNS) | {TARGET, *features}
        missing_columns = sorted(required - set(data.columns))
        if missing_columns:
            raise ValueError(f"{path.name} is missing columns: {missing_columns}")

        model_input = data.loc[:, features]
        prediction = np.asarray(artifact["pipeline"].predict(model_input), dtype=float)
        if len(prediction) != len(data):
            raise ValueError(f"Model returned the wrong number of predictions for {path.name}")
        data = data.copy()
        data["prediction"] = prediction
        data["residual_pred_minus_actual"] = data["prediction"] - data[TARGET]
        data["absolute_error"] = data["residual_pred_minus_actual"].abs()
        data["split"] = split

        # Tách P1, Phần mềm và phần giao giữa hai nhóm.
        p1 = data.loc[data["priority"].astype(str).str.strip().eq("P1")].copy()
        software_mask = data["incident_type"].map(_normalize_category).eq(SOFTWARE_LABEL)
        software = data.loc[software_mask].copy()
        p1_software = p1.loc[
            p1["incident_type"].map(_normalize_category).eq(SOFTWARE_LABEL)
        ]

        for subgroup, frame in (
            ("All", data),
            ("P1", p1),
            ("Software", software),
            ("P1 + Software", p1_software),
        ):
            if not frame.empty:
                summary_rows.append(_metrics(frame, subgroup, split))

        split_quality_rows.append(
            {
                "split": split,
                "n": len(data),
                "P1_n": len(p1),
                "Software_n": len(software),
                "P1_Software_n": len(p1_software),
                "duplicate_ticket_id_n": int(data["ticket_id"].duplicated().sum()),
                "missing_selected_feature_cells": int(data.loc[:, features].isna().sum().sum()),
            }
        )
        p1_frames.append(p1)
        software_frames.append(software)

    # Giữ các cột đầu vào cùng nhãn/dự báo để có thể rà soát từng ticket.
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    detail_columns = list(dict.fromkeys([
        *BASE_COLUMNS,
        TARGET,
        "prediction",
        "residual_pred_minus_actual",
        "absolute_error",
        *features,
        "split",
    ]))

    p1_audit = pd.concat(p1_frames, ignore_index=True)
    p1_audit["error_rank_within_split"] = p1_audit.groupby("split")["absolute_error"].rank(
        method="first", ascending=False
    ).astype(int)
    p1_audit.sort_values(
        ["split", "error_rank_within_split"], inplace=True, kind="stable"
    )
    p1_audit.loc[:, [*detail_columns, "error_rank_within_split"]].to_csv(
        REPORT_DIR / "p1_ticket_error_audit.csv", index=False, encoding="utf-8-sig"
    )

    software_audit = pd.concat(software_frames, ignore_index=True)
    software_audit["error_rank_within_split"] = software_audit.groupby("split")[
        "absolute_error"
    ].rank(method="first", ascending=False).astype(int)
    software_audit.sort_values(
        ["split", "error_rank_within_split"], inplace=True, kind="stable"
    )
    software_audit.loc[:, [*detail_columns, "error_rank_within_split"]].to_csv(
        REPORT_DIR / "software_ticket_error_audit.csv",
        index=False,
        encoding="utf-8-sig",
    )
    pd.DataFrame(summary_rows).to_csv(
        REPORT_DIR / "p1_software_split_summary.csv", index=False, encoding="utf-8-sig"
    )
    pd.DataFrame(split_quality_rows).to_csv(
        REPORT_DIR / "p1_software_split_quality.csv",
        index=False,
        encoding="utf-8-sig",
    )

    print(f"Model: {artifact.get('model_name', MODEL_PATH.name)}")
    print(f"Target transform: {artifact.get('target_transform', 'not declared')}")
    print(pd.DataFrame(summary_rows).round(3).to_string(index=False))
    print(f"\nWrote ticket-level audits and summaries to {REPORT_DIR}")


if __name__ == "__main__":
    main()
