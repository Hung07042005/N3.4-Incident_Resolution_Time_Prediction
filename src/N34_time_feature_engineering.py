"""Create timestamp-derived features for the N3.4 incident dataset.

Usage:
    python N34_time_feature_engineering.py [input.csv] [output.csv]

The temporal features describe when an incident was opened. Duration is the
elapsed time between ``open_time`` and ``resolved_at`` in hours.
"""

import sys
from pathlib import Path

import pandas as pd


DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DEFAULT_INPUT = DATA_DIR / "synthetic_itsm_n34_data.csv"
DEFAULT_OUTPUT = DATA_DIR / "N34_Time_Feature_Dataset.csv"
REQUIRED_COLUMNS = {"ticket_id", "open_time", "resolved_at"}


def build_time_features(input_path: Path, output_path: Path) -> pd.DataFrame:
    """Read incidents, derive temporal features, and write the result."""
    data = pd.read_csv(input_path)
    missing_columns = REQUIRED_COLUMNS - set(data.columns)
    if missing_columns:
        raise ValueError(f"Missing required columns: {sorted(missing_columns)}")

    opened_at = pd.to_datetime(data["open_time"], errors="coerce")
    resolved_at = pd.to_datetime(data["resolved_at"], errors="coerce")
    invalid_timestamps = opened_at.isna() | resolved_at.isna()
    if invalid_timestamps.any():
        rows = (invalid_timestamps[invalid_timestamps].index + 2).tolist()
        raise ValueError(f"Invalid timestamps in CSV rows: {rows}")

    negative_duration = resolved_at < opened_at
    if negative_duration.any():
        rows = (negative_duration[negative_duration].index + 2).tolist()
        raise ValueError(f"resolved_at precedes open_time in CSV rows: {rows}")

    result = data.copy()
    result["open_time"] = opened_at.dt.strftime("%Y-%m-%d %H:%M:%S")
    result["resolved_at"] = resolved_at.dt.strftime("%Y-%m-%d %H:%M:%S")
    result["duration_hours"] = (
        (resolved_at - opened_at).dt.total_seconds().div(3600).round(4)
    )
    result["hour"] = opened_at.dt.hour
    result["day"] = opened_at.dt.day
    result["month"] = opened_at.dt.month
    result["weekday"] = opened_at.dt.weekday

    output_path.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(output_path, index=False, encoding="utf-8-sig")
    return result


if __name__ == "__main__":
    input_file = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_INPUT
    output_file = Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_OUTPUT
    result = build_time_features(input_file, output_file)
    print(f"Wrote {len(result)} rows and {len(result.columns)} columns to {output_file}")
