"""Evaluate the selected features and write a reproducible importance ranking.

Usage:
    python N34_feature_importance.py [training.csv]

Categorical columns are one-hot encoded inside a pipeline. Permutation
importance is measured on the original feature columns, so each reported
importance corresponds to one of the selected features.
"""

import json
import sys
from pathlib import Path

import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.inspection import permutation_importance
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder


DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DEFAULT_INPUT = DATA_DIR / "N34_Training_Feature_Dataset.csv"
TARGET = "target_ttr_hours"
RANDOM_STATE = 42
TEST_SIZE = 0.2
IMPORTANCE_REPEATS = 10


def evaluate_feature_importance(input_path: Path) -> pd.DataFrame:
    """Train a baseline model and rank original input columns by importance."""
    data = pd.read_csv(input_path)
    if TARGET not in data:
        raise ValueError(f"Missing target column: {TARGET}")
    if data.empty:
        raise ValueError("Training dataset is empty")
    if data.isna().any().any():
        raise ValueError("Training dataset contains missing values")

    x = data.drop(columns=[TARGET])
    y = data[TARGET]
    categorical = [
        column
        for column in x.columns
        if x[column].dtype.kind in {"O", "U", "S"} or isinstance(x[column].dtype, pd.CategoricalDtype)
    ]
    numeric = [column for column in x.columns if column not in categorical]
    transformer = ColumnTransformer(
        [
            ("categorical", OneHotEncoder(handle_unknown="ignore"), categorical),
            ("numeric", "passthrough", numeric),
        ]
    )
    model = Pipeline(
        [
            ("preprocessor", transformer),
            (
                "regressor",
                RandomForestRegressor(
                    n_estimators=300,
                    random_state=RANDOM_STATE,
                    n_jobs=1,
                    min_samples_leaf=2,
                ),
            ),
        ]
    )
    x_train, x_test, y_train, y_test = train_test_split(
        x, y, test_size=TEST_SIZE, random_state=RANDOM_STATE
    )
    model.fit(x_train, y_train)
    permutation = permutation_importance(
        model,
        x_test,
        y_test,
        n_repeats=IMPORTANCE_REPEATS,
        random_state=RANDOM_STATE,
        scoring="neg_mean_absolute_error",
        n_jobs=1,
    )
    ranking = pd.DataFrame(
        {
            "feature": x.columns,
            "importance_mean": permutation.importances_mean,
            "importance_std": permutation.importances_std,
        }
    ).sort_values("importance_mean", ascending=False, ignore_index=True)
    ranking.insert(0, "rank", ranking.index + 1)

    output_path = input_path.with_name("N34_feature_importance.csv")
    ranking.to_csv(output_path, index=False, encoding="utf-8-sig")
    metadata = {
        "input_file": input_path.name,
        "rows": len(data),
        "features_evaluated": len(x.columns),
        "test_rows": len(x_test),
        "random_state": RANDOM_STATE,
        "test_size": TEST_SIZE,
        "importance_repeats": IMPORTANCE_REPEATS,
        "scoring": "neg_mean_absolute_error",
        "model": "RandomForestRegressor",
        "ranking_file": output_path.name,
        "top_features": ranking.head(5)["feature"].tolist(),
    }
    input_path.with_name("N34_feature_importance_metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return ranking


if __name__ == "__main__":
    input_file = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_INPUT
    result = evaluate_feature_importance(input_file)
    print(result.to_string(index=False))
