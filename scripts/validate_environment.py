"""Validate runtime versions and smoke-test the packaged model/XAI artifact."""
from __future__ import annotations

import json
import platform
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
import xgboost

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
MODEL_PATH = ROOT / "models" / "best_ttr_model.joblib"
VALIDATION_PATH = ROOT / "data" / "N34_Validation_Set.csv"

EXPECTED = {
    "python": "3.10",
    "numpy": "2.2.6",
    "pandas": "2.3.3",
    "scikit-learn": "1.7.2",
    "xgboost": "3.2.0",
    "joblib": "1.6.0",
}


def version_tuple(value: str) -> tuple[int, ...]:
    return tuple(int(part) for part in value.split(".") if part.isdigit())


def main() -> int:
    imports = {
        "python": platform.python_version(),
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "scikit-learn": sklearn.__version__,
        "xgboost": xgboost.__version__,
        "joblib": joblib.__version__,
    }

    mismatches = []
    for name, actual in imports.items():
        expected = EXPECTED[name]
        if name == "python":
            ok = actual.startswith(expected + ".")
        else:
            ok = version_tuple(actual) == version_tuple(expected)
        if not ok:
            mismatches.append({"package": name, "expected": expected, "actual": actual})

    smoke = {"model_loaded": False, "prediction_ok": False, "xai_ok": False}
    if MODEL_PATH.exists() and VALIDATION_PATH.exists():
        try:
            artifact = joblib.load(MODEL_PATH)
            smoke["model_loaded"] = True
            df = pd.read_csv(VALIDATION_PATH)
            features = artifact["features"]
            predictions = artifact["pipeline"].predict(df.loc[:, list(features)])
            smoke["prediction_ok"] = bool(len(predictions) == len(df) and np.isfinite(predictions).all())

            from src.explanation_service import explain_incident
            row = df.loc[:, list(features)].iloc[0].to_dict()
            explanation = explain_incident(row, float(predictions[0]))
            smoke["xai_ok"] = (
                len(explanation["contributions"]) == len(features)
                and explanation["additivity_error_hours"] <= 0.001
            )
        except Exception as exc:
            smoke["error"] = str(exc)

    report = {"versions": imports, "mismatches": mismatches, "smoke_test": smoke}
    print(json.dumps(report, ensure_ascii=False, indent=2))

    if mismatches:
        print("\nERROR: Runtime differs from the validated environment.")
        print("Keep scikit-learn==1.7.2 in requirements.txt or re-export and retest every artifact.")
    if not all(smoke[k] for k in ("model_loaded", "prediction_ok", "xai_ok")):
        print("\nERROR: Model/XAI smoke test failed.")
        return 1
    return 1 if mismatches else 0


if __name__ == "__main__":
    raise SystemExit(main())
