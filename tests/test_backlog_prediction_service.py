
"""TASK-1: Unit tests for automatic backlog TTR prediction."""
from contextlib import closing
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from src import db_manager, prediction_service
from src.db_setup import init_db
from src.backlog_prediction_service import predict_missing_backlog


class BacklogPredictionServiceTests(unittest.TestCase):

    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tempdir.name)

        self.db = self.root / "backlog.db"
        self.csv = self.root / "source.csv"

        init_db(self.db)

    def tearDown(self):
        self.tempdir.cleanup()

    def features(self, **overrides):
        values = {
            "incident_type": "Mạng lõi",
            "priority": "P2",
            "region": "Bắc",
            "network_layer": "Lõi",
            "service_type": "MPLS/VPN",
            "incident_source": "Giám sát NMS",
            "impact_scope": "Cục bộ",
            "affected_customers_est_at_open": 100,
            "complexity_est_at_open": 2,
            "weather_at_open": "Bình thường",
            "site_access_at_open": "Dễ",
            "distance_to_site_km_est_at_open": 3.5,
            "team_backlog_at_open": 4,
            "vendor_support_expected_at_open": 0,
            "is_off_hours_at_open": 0,
        }

        values.update(overrides)
        return values

    def source_row(self, ticket_id="INC100", **overrides):
        row = {
            "ticket_id": ticket_id,
            "open_time": "2026-10-20 10:00:00",
            **self.features(),
            "target_ttr_hours": 999.0,
            "resolved_at": "2026-10-21 10:00:00",
        }

        row.update(overrides)
        return row

    def insert_ticket(
        self,
        ticket_id="INC100",
        status="Open",
        prediction=None,
        **overrides,
    ):
        incident = {
            **self.source_row(ticket_id),
            "status": status,
            "predicted_ttr_hours": prediction,
        }

        incident.update(overrides)

        db_manager.insert_new_incident(
            incident,
            self.db,
        )

    def write_csv(self, rows):
        pd.DataFrame(rows).to_csv(
            self.csv,
            index=False,
            encoding="utf-8-sig",
        )

    def stored_prediction(self, ticket_id):
        with closing(sqlite3.connect(self.db)) as conn, conn:
            row = conn.execute(
                """
                SELECT predicted_ttr_hours
                FROM incidents
                WHERE ticket_id = ?
                """,
                (ticket_id,),
            ).fetchone()

        return row[0] if row else None

    def test_predict_missing_active_tickets(self):
        self.insert_ticket("INC100")
        self.insert_ticket(
            "INC200",
            status="In Progress",
        )

        self.write_csv([
            self.source_row("INC100"),
            self.source_row("INC200"),
        ])

        with patch.object(
            prediction_service,
            "predict_incident_ttr",
            side_effect=[24.5, 36.0],
        ) as model:
            result = predict_missing_backlog(
                self.db, self.csv
            )

        self.assertEqual(result["total_active"], 2)
        self.assertEqual(result["already_predicted"], 0)
        self.assertEqual(result["predicted_count"], 2)
        self.assertEqual(result["failed_count"], 0)
        self.assertEqual(result["errors"], [])
        self.assertEqual(model.call_count, 2)

        self.assertEqual(
            self.stored_prediction("INC100"), 24.5
        )
        self.assertEqual(
            self.stored_prediction("INC200"), 36.0
        )

    def test_existing_prediction_preserved(self):
        self.insert_ticket(prediction=12.5)

        with patch.object(
            prediction_service,
            "predict_incident_ttr",
        ) as model:
            result = predict_missing_backlog(
                self.db, self.csv
            )

        model.assert_not_called()

        self.assertEqual(result["already_predicted"], 1)
        self.assertEqual(result["predicted_count"], 0)
        self.assertEqual(result["failed_count"], 0)

        self.assertEqual(
            self.stored_prediction("INC100"), 12.5
        )

    def test_resolved_ticket_excluded(self):
        self.insert_ticket(status="Resolved")

        with patch.object(
            prediction_service,
            "predict_incident_ttr",
        ) as model:
            result = predict_missing_backlog(
                self.db, self.csv
            )

        model.assert_not_called()

        self.assertEqual(result["total_active"], 0)
        self.assertEqual(result["predicted_count"], 0)
        self.assertIsNone(
            self.stored_prediction("INC100")
        )

    def test_empty_backlog(self):
        with patch.object(
            prediction_service,
            "predict_incident_ttr",
        ) as model:
            result = predict_missing_backlog(
                self.db, self.csv
            )

        model.assert_not_called()

        self.assertEqual(result, {
            "total_active": 0,
            "already_predicted": 0,
            "predicted_count": 0,
            "failed_count": 0,
            "errors": [],
        })

    def test_second_call_does_not_predict_again(self):
        self.insert_ticket()
        self.write_csv([self.source_row()])

        with patch.object(
            prediction_service,
            "predict_incident_ttr",
            return_value=24.5,
        ) as model:
            first = predict_missing_backlog(
                self.db, self.csv
            )

            # The second call must not need the CSV.
            self.csv.unlink()

            second = predict_missing_backlog(
                self.db, self.csv
            )

        self.assertEqual(model.call_count, 1)
        self.assertEqual(first["predicted_count"], 1)
        self.assertEqual(second["already_predicted"], 1)
        self.assertEqual(second["predicted_count"], 0)
        self.assertEqual(second["failed_count"], 0)

    def test_missing_source_ticket(self):
        self.insert_ticket("INC100")
        self.write_csv([
            self.source_row("INC999")
        ])

        with patch.object(
            prediction_service,
            "predict_incident_ttr",
        ) as model:
            result = predict_missing_backlog(
                self.db, self.csv
            )

        model.assert_not_called()

        self.assertEqual(result["failed_count"], 1)
        self.assertEqual(result["predicted_count"], 0)
        self.assertEqual(
            result["errors"][0]["ticket_id"], "INC100"
        )
        self.assertIsNone(
            self.stored_prediction("INC100")
        )

    def test_duplicate_source_ticket_rejected(self):
        self.insert_ticket()

        self.write_csv([
            self.source_row(),
            self.source_row(),
        ])

        with patch.object(
            prediction_service,
            "predict_incident_ttr",
        ) as model:
            result = predict_missing_backlog(
                self.db, self.csv
            )

        model.assert_not_called()

        self.assertEqual(result["failed_count"], 1)
        self.assertIn(
            "duplicate",
            result["errors"][0]["error"],
        )

    def test_missing_feature_column(self):
        self.insert_ticket()

        row = self.source_row()
        del row["weather_at_open"]

        self.write_csv([row])

        with patch.object(
            prediction_service,
            "predict_incident_ttr",
        ) as model:
            result = predict_missing_backlog(
                self.db, self.csv
            )

        model.assert_not_called()

        self.assertEqual(result["failed_count"], 1)
        self.assertEqual(result["predicted_count"], 0)

    def test_missing_feature_value(self):
        self.insert_ticket()

        self.write_csv([
            self.source_row(weather_at_open=None)
        ])

        with patch.object(
            prediction_service,
            "predict_incident_ttr",
        ) as model:
            result = predict_missing_backlog(
                self.db, self.csv
            )

        model.assert_not_called()

        self.assertEqual(result["failed_count"], 1)
        self.assertIn(
            "weather_at_open",
            result["errors"][0]["error"],
        )

    def test_invalid_feature_value(self):
        self.insert_ticket()

        self.write_csv([
            self.source_row(complexity_est_at_open=6)
        ])

        with patch.object(
            prediction_service,
            "predict_incident_ttr",
        ) as model:
            result = predict_missing_backlog(
                self.db, self.csv
            )

        model.assert_not_called()

        self.assertEqual(result["failed_count"], 1)
        self.assertIsNone(
            self.stored_prediction("INC100")
        )

    def test_shared_feature_mismatch(self):
        self.insert_ticket(priority="P1")

        self.write_csv([
            self.source_row(priority="P2")
        ])

        with patch.object(
            prediction_service,
            "predict_incident_ttr",
        ) as model:
            result = predict_missing_backlog(
                self.db, self.csv
            )

        model.assert_not_called()

        self.assertEqual(result["failed_count"], 1)
        self.assertIn(
            "priority",
            result["errors"][0]["error"],
        )

    def test_open_time_mismatch(self):
        self.insert_ticket()

        self.write_csv([
            self.source_row(
                open_time="2026-10-22 10:00:00"
            )
        ])

        with patch.object(
            prediction_service,
            "predict_incident_ttr",
        ) as model:
            result = predict_missing_backlog(
                self.db, self.csv
            )

        model.assert_not_called()

        self.assertEqual(result["failed_count"], 1)
        self.assertIn(
            "open_time",
            result["errors"][0]["error"],
        )

    def test_missing_csv_file(self):
        self.insert_ticket()

        with patch.object(
            prediction_service,
            "predict_incident_ttr",
        ) as model:
            result = predict_missing_backlog(
                self.db, self.csv
            )

        model.assert_not_called()

        self.assertEqual(result["failed_count"], 1)
        self.assertEqual(result["predicted_count"], 0)

    def test_missing_database_not_created(self):
        missing_db = self.root / "missing.db"

        with self.assertRaises(FileNotFoundError):
            predict_missing_backlog(
                missing_db, self.csv
            )

        self.assertFalse(missing_db.exists())

    def test_model_error_does_not_stop_other_tickets(self):
        self.insert_ticket("INC100")
        self.insert_ticket("INC200")

        self.write_csv([
            self.source_row("INC100"),
            self.source_row("INC200"),
        ])

        with patch.object(
            prediction_service,
            "predict_incident_ttr",
            side_effect=[
                RuntimeError("Model failure"),
                36.0,
            ],
        ):
            result = predict_missing_backlog(
                self.db, self.csv
            )

        self.assertEqual(result["failed_count"], 1)
        self.assertEqual(result["predicted_count"], 1)

        self.assertIsNone(
            self.stored_prediction("INC100")
        )
        self.assertEqual(
            self.stored_prediction("INC200"), 36.0
        )

    def test_invalid_model_prediction_rejected(self):
        self.insert_ticket()
        self.write_csv([self.source_row()])

        for value in [
            -1.0,
            float("nan"),
            float("inf"),
            float("-inf"),
            None,
            True,
            "24.5",
        ]:
            with self.subTest(value=value):
                with patch.object(
                    prediction_service,
                    "predict_incident_ttr",
                    return_value=value,
                ):
                    result = predict_missing_backlog(
                        self.db, self.csv
                    )

                self.assertEqual(
                    result["failed_count"], 1
                )
                self.assertEqual(
                    result["predicted_count"], 0
                )
                self.assertIsNone(
                    self.stored_prediction("INC100")
                )

    def test_no_target_leakage(self):
        self.insert_ticket()
        self.write_csv([self.source_row()])

        with patch.object(
            prediction_service,
            "predict_incident_ttr",
            return_value=24.5,
        ) as model:
            result = predict_missing_backlog(
                self.db, self.csv
            )

        self.assertEqual(result["predicted_count"], 1)

        features = model.call_args.args[0]

        self.assertEqual(
            set(features),
            set(prediction_service.FEATURE_COLUMNS),
        )
        self.assertEqual(len(features), 15)

        self.assertNotIn("target_ttr_hours", features)
        self.assertNotIn("resolved_at", features)
        self.assertNotIn("ticket_id", features)
        self.assertNotIn("open_time", features)

        self.assertEqual(
            self.stored_prediction("INC100"), 24.5
        )

    def test_zero_prediction_is_valid(self):
        self.insert_ticket()
        self.write_csv([self.source_row()])

        with patch.object(
            prediction_service,
            "predict_incident_ttr",
            return_value=0.0,
        ) as model:
            first = predict_missing_backlog(
                self.db, self.csv
            )
            second = predict_missing_backlog(
                self.db, self.csv
            )

        self.assertEqual(first["predicted_count"], 1)
        self.assertEqual(second["already_predicted"], 1)
        self.assertEqual(second["predicted_count"], 0)
        self.assertEqual(model.call_count, 1)

        self.assertEqual(
            self.stored_prediction("INC100"), 0.0
        )

    def test_ticket_changed_before_save(self):
        self.insert_ticket()
        self.write_csv([self.source_row()])

        def concurrent_prediction(features):
            db_manager.update_incident_prediction(
                "INC100", 12.0, self.db
            )
            return 24.5

        with patch.object(
            prediction_service,
            "predict_incident_ttr",
            side_effect=concurrent_prediction,
        ):
            result = predict_missing_backlog(
                self.db, self.csv
            )

        self.assertEqual(result["predicted_count"], 0)
        self.assertEqual(result["failed_count"], 1)

        self.assertEqual(
            self.stored_prediction("INC100"), 12.0
        )

    
    def test_invalid_stored_prediction_reported(self):
        self.insert_ticket()

        # Simulate invalid data returned by a legacy database
        # without violating the current SQLite constraints.
        incidents = db_manager.get_active_incidents(self.db)

        incidents[0]["predicted_ttr_hours"] = -1.0

        with patch.object(
            db_manager,
            "get_active_incidents",
            return_value=incidents,
        ), patch.object(
            prediction_service,
            "predict_incident_ttr",
        ) as model, patch.object(
            db_manager,
            "update_incident_prediction",
        ) as update:

            result = predict_missing_backlog(
                self.db, self.csv
            )

        model.assert_not_called()
        update.assert_not_called()

        self.assertEqual(result["total_active"], 1)
        self.assertEqual(result["failed_count"], 1)
        self.assertEqual(result["already_predicted"], 0)
        self.assertEqual(result["predicted_count"], 0)

        self.assertEqual(
            result["errors"][0]["ticket_id"],
            "INC100",
        )

        self.assertIn(
            "Existing TTR prediction is invalid",
            result["errors"][0]["error"],
        )

        self.assertIsNone(
            self.stored_prediction("INC100")
        )
    
    def test_database_constraint_rejects_negative_ttr(self):
        self.insert_ticket()

        with closing(sqlite3.connect(self.db)) as conn:
            with self.assertRaises(sqlite3.IntegrityError):
                with conn:
                    conn.execute(
                        """
                        UPDATE incidents
                        SET predicted_ttr_hours = ?
                        WHERE ticket_id = ?
                        """,
                        (-1.0, "INC100"),
                    )

        self.assertIsNone(
            self.stored_prediction("INC100")
        )




if __name__ == "__main__":
    unittest.main()
