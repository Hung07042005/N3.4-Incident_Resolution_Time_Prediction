"""SCRUM-75: Feedback Loop acceptance tests."""

import tempfile
import unittest
from pathlib import Path

from dashboard.history_view import (
    calculate_history_metrics,
    load_resolved_history,
)
from dashboard.status_view import change_status
from src import db_manager, db_setup


class Scrum75HistoryTests(unittest.TestCase):

    def test_absolute_error_and_mae(self):
        rows = [
            {
                "ticket_id": "TEST-001",
                "priority": "P1",
                "status": "Resolved",
                "predicted_ttr_hours": 5.0,
                "actual_ttr_hours": 7.0,
            },
            {
                "ticket_id": "TEST-002",
                "priority": "P2",
                "status": "Resolved",
                "predicted_ttr_hours": 10.0,
                "actual_ttr_hours": 7.0,
            },
        ]

        result = calculate_history_metrics(rows)

        self.assertEqual(result["closed_count"], 2)
        self.assertAlmostEqual(result["mae"], 2.5)

        self.assertEqual(
            result["history"][0]["Độ lệch (h)"],
            2.0,
        )

        self.assertEqual(
            result["history"][1]["Độ lệch (h)"],
            3.0,
        )

    def test_sla_reference_rate(self):
        rows = [
            {
                "ticket_id": "TEST-001",
                "priority": "P1",
                "status": "Resolved",
                "predicted_ttr_hours": 8.0,
                "actual_ttr_hours": 10.0,
            },
            {
                "ticket_id": "TEST-002",
                "priority": "P1",
                "status": "Resolved",
                "predicted_ttr_hours": 8.0,
                "actual_ttr_hours": 15.0,
            },
        ]

        result = calculate_history_metrics(rows)

        self.assertAlmostEqual(
            result["sla_rate"],
            50.0,
        )

        self.assertEqual(
            result["history"][0]["Đạt/Trễ SLA"],
            "Đạt SLA",
        )

        self.assertEqual(
            result["history"][1]["Đạt/Trễ SLA"],
            "Trễ SLA",
        )

    def test_missing_prediction_excluded_from_mae(self):
        rows = [
            {
                "ticket_id": "TEST-001",
                "priority": "P2",
                "status": "Resolved",
                "predicted_ttr_hours": None,
                "actual_ttr_hours": 5.0,
            }
        ]

        result = calculate_history_metrics(rows)

        self.assertEqual(result["closed_count"], 1)
        self.assertIsNone(result["mae"])
        self.assertEqual(result["mae_sample_count"], 0)

        self.assertIsNone(
            result["history"][0]["Độ lệch (h)"]
        )

    def test_demo_resolved_history(self):
        state = {
            "demo_tickets": [
                {
                    "ticket_id": "DEMO-001",
                    "priority": "P1",
                    "status": "Resolved",
                    "predicted_ttr_hours": 5.0,
                    "actual_ttr_hours": 6.0,
                },
                {
                    "ticket_id": "DEMO-002",
                    "priority": "P2",
                    "status": "Open",
                    "predicted_ttr_hours": 8.0,
                },
            ]
        }

        rows = load_resolved_history(
            demo=True,
            state=state,
        )

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["ticket_id"], "DEMO-001")

    def test_demo_close_ticket_feedback_loop(self):
        state = {
            "demo_tickets": [
                {
                    "ticket_id": "DEMO-001",
                    "priority": "P1",
                    "status": "Open",
                    "open_time": "2026-12-01 08:00:00",
                    "predicted_ttr_hours": 5.0,
                }
            ]
        }

        changed = change_status(
            state,
            "DEMO-001",
            "Resolved",
            demo=True,
            resolved_at="2026-12-01 14:00:00",
        )

        self.assertTrue(changed)

        rows = load_resolved_history(
            demo=True,
            state=state,
        )

        self.assertEqual(len(rows), 1)

        result = calculate_history_metrics(rows)

        self.assertEqual(result["closed_count"], 1)
        self.assertAlmostEqual(result["mae"], 1.0)

        self.assertEqual(
            result["history"][0]["Độ lệch (h)"],
            1.0,
        )

    def test_sqlite_close_ticket_feedback_loop(self):
        with tempfile.TemporaryDirectory() as directory:
            db_path = Path(directory) / "history_test.db"

            db_setup.init_db(db_path)

            db_manager.insert_new_incident(
                {
                    "ticket_id": "INC-TEST-001",
                    "open_time": "2026-12-01 08:00:00",
                    "priority": "P1",
                    "status": "Open",
                    "predicted_ttr_hours": 5.0,
                },
                db_path=db_path,
            )

            before = load_resolved_history(
                demo=False,
                db_path=db_path,
            )

            self.assertEqual(before, [])

            changed = db_manager.update_incident_status(
                "INC-TEST-001",
                "Resolved",
                db_path=db_path,
                resolved_at="2026-12-01 14:00:00",
            )

            self.assertTrue(changed)

            after = load_resolved_history(
                demo=False,
                db_path=db_path,
            )

            self.assertEqual(len(after), 1)

            self.assertEqual(
                after[0]["ticket_id"],
                "INC-TEST-001",
            )

            result = calculate_history_metrics(after)

            self.assertEqual(result["closed_count"], 1)
            self.assertAlmostEqual(result["mae"], 1.0)

            self.assertEqual(
                result["history"][0]["Độ lệch (h)"],
                1.0,
            )

            self.assertAlmostEqual(
                result["sla_rate"],
                100.0,
            )


if __name__ == "__main__":
    unittest.main()