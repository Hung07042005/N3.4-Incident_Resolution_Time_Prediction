"""Application-scoped runtime, dynamic model schema extraction, and DB readiness."""
from __future__ import annotations

import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dashboard import prediction_adapter
from src import db_manager, db_setup, explanation_service, prediction_service
from src.api_core.config import ApiSettings


@dataclass(frozen=True)
class ModelSchemaSpec:
    """Dataset-agnostic feature contract extracted from the loaded model artifact."""

    model_name: str
    features: tuple[str, ...]
    numeric_features: tuple[str, ...]
    categorical_features: tuple[str, ...]
    categories: dict[str, tuple[str, ...]]
    target_transform: str | None


def extract_schema_spec(artifact: dict[str, Any]) -> ModelSchemaSpec:
    """Extract feature names, types, and known categories from a pipeline artifact."""
    features = tuple(artifact.get("features") or prediction_service.FEATURE_COLUMNS)
    pipeline = artifact["pipeline"]

    numeric_features = tuple(artifact.get("numeric_features") or ())
    categorical_features = tuple(artifact.get("categorical_features") or ())
    categories: dict[str, tuple[str, ...]] = {}

    named_steps = getattr(pipeline, "named_steps", {})
    preprocessor = named_steps.get("preprocessor")
    if preprocessor is not None and hasattr(preprocessor, "transformers_"):
        for name, _, cols in preprocessor.transformers_:
            col_tuple = tuple(cols) if isinstance(cols, (list, tuple)) else ()
            if name == "numeric" and not numeric_features:
                numeric_features = col_tuple
            elif name == "categorical" and not categorical_features:
                categorical_features = col_tuple

        named_transformers = getattr(preprocessor, "named_transformers_", {})
        cat_transformer = named_transformers.get("categorical")
        if cat_transformer is not None:
            onehot = (
                cat_transformer.named_steps.get("onehot")
                if hasattr(cat_transformer, "named_steps")
                else cat_transformer
            )
            if onehot is not None and hasattr(onehot, "categories_"):
                for col, vals in zip(categorical_features, onehot.categories_):
                    categories[col] = tuple(str(v) for v in vals)

    if not numeric_features and not categorical_features:
        categorical_features = tuple(c for c in features if c in categories)
        numeric_features = tuple(c for c in features if c not in categorical_features)

    return ModelSchemaSpec(
        model_name=str(artifact.get("model_name") or type(pipeline).__name__),
        features=features,
        numeric_features=numeric_features,
        categorical_features=categorical_features,
        categories=categories,
        target_transform=artifact.get("target_transform"),
    )


def ensure_sqlite_ready(db_path: Path, *, auto_init: bool = True) -> None:
    """Ensure SQLite schema exists and enable WAL mode for concurrent API/Web access."""
    resolved = db_path.resolve()
    if not resolved.is_file():
        if not auto_init:
            return
        db_setup.init_db(resolved)
    else:
        with closing(sqlite3.connect(resolved, timeout=10)) as conn, conn:
            has_table = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='incidents'"
            ).fetchone()
            if not has_table and auto_init:
                db_setup.init_db(resolved)

    if resolved.is_file():
        with closing(sqlite3.connect(resolved, timeout=10)) as conn, conn:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA busy_timeout=10000;")


def check_sqlite_health(db_path: Path) -> tuple[bool, int | None, str | None]:
    """Verify SQLite file, schema table, and return active incident count."""
    resolved = db_path.resolve()
    if not resolved.is_file():
        return False, None, f"Database not found: {resolved}"
    try:
        with closing(sqlite3.connect(resolved.as_uri() + "?mode=ro", uri=True, timeout=5)) as conn:
            has_table = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='incidents'"
            ).fetchone()
            if not has_table:
                return False, None, "Table 'incidents' does not exist"
            row = conn.execute(
                "SELECT COUNT(*) FROM incidents WHERE status IN ('Open', 'In Progress')"
            ).fetchone()
            return True, int(row[0]), None
    except sqlite3.Error as exc:
        return False, None, str(exc)


class ApiRuntime:
    """Application-scoped runtime wrapping existing core services via clean adapters."""

    def __init__(self, settings: ApiSettings, *, warm_up: bool = True) -> None:
        self.settings = settings
        self.schema_spec: ModelSchemaSpec | None = None
        if warm_up:
            self.startup()

    def startup(self) -> None:
        ensure_sqlite_ready(self.settings.db_path, auto_init=self.settings.auto_init_db)
        artifact = self.load_artifact()
        self.schema_spec = extract_schema_spec(artifact)
        if prediction_adapter.VALIDATION_PATH.is_file():
            prediction_adapter.calibration_radius()

    @property
    def db_path(self) -> Path:
        return self.settings.db_path

    def load_artifact(self) -> dict[str, Any]:
        artifact = prediction_service._load_model_artifact()
        if self.schema_spec is None:
            self.schema_spec = extract_schema_spec(artifact)
        return artifact

    def get_schema_spec(self) -> ModelSchemaSpec:
        if self.schema_spec is None:
            self.schema_spec = extract_schema_spec(self.load_artifact())
        return self.schema_spec

    def predict_ttr(self, features: dict[str, Any]) -> float:
        return prediction_service.predict_incident_ttr(features)

    def classify_ttr(self, hours: float) -> str:
        return prediction_service.classify_ttr_hours(hours)

    def interval_from_ttr(
        self,
        ttr_hours: float,
        priority: str | None = None,
        incident_type: str | None = None,
    ) -> dict[str, Any]:
        return prediction_adapter.interval_from_ttr(
            ttr_hours,
            priority=priority,
            incident_type=incident_type,
        )

    def explain_incident(
        self,
        features: dict[str, Any],
        predicted_ttr: float,
    ) -> dict[str, Any]:
        return explanation_service.explain_incident(features, predicted_ttr)

    def create_incident_and_rank(self, payload: dict[str, Any]) -> dict[str, Any]:
        return prediction_service.create_incident_and_rank(payload, db_path=self.db_path)

    def get_ranked_backlog(self) -> list[dict[str, Any]]:
        return prediction_service.get_ranked_backlog(db_path=self.db_path)

    def update_incident_status(self, ticket_id: str, new_status: str) -> bool:
        return db_manager.update_incident_status(ticket_id, new_status, db_path=self.db_path)
