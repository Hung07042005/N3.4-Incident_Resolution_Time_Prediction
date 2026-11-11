"""Select leakage-safe features and create the training dataset for N3.4.

Usage:
    python N34_feature_selection.py [input.csv] [output.csv]

Only features available when an incident is opened are retained. The target
is ``target_ttr_hours`` and only rows marked ``Train`` are exported.
"""

import json
import sys
from pathlib import Path

import pandas as pd


DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DEFAULT_INPUT = DATA_DIR / "N34_Time_Feature_Dataset.csv"
DEFAULT_OUTPUT = DATA_DIR / "N34_Training_Feature_Dataset.csv"
TARGET = "target_ttr_hours"
SPLIT_COLUMN = "data_split"

SELECTED_FEATURES = [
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

EXCLUDED_COLUMNS = {
    "ticket_id": "identifier, not predictive",
    "open_time": "raw timestamp; represented by hour and weekday",
    "open_date": "raw date; not needed for training",
    "resolved_at": "available only after resolution",
    "closed_at": "available only after closure",
    "duration_hours": "direct target leakage",
    "predicted_ttr_hours": "existing prediction, not an input feature",
    "handover_count": "not reliably available at incident opening",
    "day": "not selected as an important opening-time feature",
    "month": "not selected as an important opening-time feature",
    "open_hour": "duplicate of hour",
    "open_weekday": "duplicate of weekday",
    "incident_status": "post-processing status",
    "data_split": "used only to select training rows",
}


def select_training_features(input_path: Path, output_path: Path) -> pd.DataFrame:
    """Validate the source data and write the selected training features."""
    data = pd.read_csv(input_path)
    required = set(SELECTED_FEATURES) | {TARGET, SPLIT_COLUMN}
    missing = sorted(required - set(data.columns))
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    invalid_splits = sorted(set(data[SPLIT_COLUMN].dropna()) - {"Train", "Test"})
    if invalid_splits:
        raise ValueError(f"Unexpected data_split values: {invalid_splits}")

    training = data.loc[data[SPLIT_COLUMN].eq("Train"), SELECTED_FEATURES + [TARGET]].copy()
    if training.empty:
        raise ValueError("No Train rows found in the input dataset")
    if training[TARGET].isna().any():
        raise ValueError("Training target contains missing values")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    training.to_csv(output_path, index=False, encoding="utf-8-sig")

    metadata = {
        "input_file": input_path.name,
        "output_file": output_path.name,
        "input_rows": len(data),
        "training_rows": len(training),
        "selected_features": SELECTED_FEATURES,
        "target": TARGET,
        "excluded_columns": EXCLUDED_COLUMNS,
        "note": "Features are restricted to information available when the incident is opened.",
    }
    output_path.with_name("N34_feature_selection_metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return training


if __name__ == "__main__":
    input_file = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_INPUT
    output_file = Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_OUTPUT
    result = select_training_features(input_file, output_file)
    print(f"Wrote {len(result)} training rows and {len(result.columns)} columns to {output_file}")
