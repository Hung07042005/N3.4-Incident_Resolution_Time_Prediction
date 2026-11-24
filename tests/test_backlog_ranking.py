
import hashlib
import tempfile
import unittest

from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from src import db_manager, prediction_service
from src.db_setup import init_db


class BacklogRankingTests(unittest.TestCase):

    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.db = Path(self.tempdir.name) / "backlog.db"
        init_db(self.db)

    def tearDown(self):
        self.tempdir.cleanup()

    def ticket(
        self,
        ticket_id,
        priority="P2",
        ttr=20.0,
        opened="2026-11-24 08:00:00",
        customers=100,
        status="Open",
    ):
        return {
            "ticket_id": ticket_id,
            "priority": priority,
            "predicted_ttr_hours": ttr,
            "open_time": opened,
            "affected_customers_est_at_open": customers,
            "status": status,
        }

    def ids(self, rows):
        return [row["ticket_id"] for row in rows]

    def test_ttr_descending_overrides_priority(self):
        rows = [
            self.ticket("INC-A", "P1", 5),
            self.ticket("INC-B", "P4", 60),
            self.ticket("INC-C", "P2", 30),
        ]

        ranked = prediction_service.rank_backlog(rows)

        self.assertEqual(
            self.ids(ranked),
            ["INC-B", "INC-C", "INC-A"],
        )

    def test_priority_breaks_equal_ttr(self):
        rows = [
            self.ticket("INC-P4", "P4", 20),
            self.ticket("INC-P2", "P2", 20),
            self.ticket("INC-P1", "P1", 20),
            self.ticket("INC-P3", "P3", 20),
        ]

        ranked = prediction_service.rank_backlog(rows)

        self.assertEqual(
            self.ids(ranked),
            ["INC-P1", "INC-P2", "INC-P3", "INC-P4"],
        )

    def test_earlier_open_time_breaks_tie(self):
        rows = [
            self.ticket(
                "INC-LATE",
                opened="2026-11-24 10:00:00",
            ),
            self.ticket(
                "INC-EARLY",
                opened="2026-11-24 08:00:00",
            ),
        ]

        ranked = prediction_service.rank_backlog(rows)

        self.assertEqual(
            self.ids(ranked),
            ["INC-EARLY", "INC-LATE"],
        )

    def test_ticket_id_breaks_final_tie(self):
        rows = [
            self.ticket("INC-C"),
            self.ticket("INC-A"),
            self.ticket("INC-B"),
        ]

        ranked = prediction_service.rank_backlog(rows)

        self.assertEqual(
            self.ids(ranked),
            ["INC-A", "INC-B", "INC-C"],
        )

    def test_customers_not_used_as_direct_tie_breaker(self):
        rows = [
            self.ticket(
                "INC-LARGE",
                customers=99999,
                opened="2026-11-24 10:00:00",
            ),
            self.ticket(
                "INC-SMALL",
                customers=1,
                opened="2026-11-24 08:00:00",
            ),
        ]

        ranked = prediction_service.rank_backlog(rows)

        self.assertEqual(
            self.ids(ranked),
            ["INC-SMALL", "INC-LARGE"],
        )

    def test_missing_ttr_ranked_last(self):
        rows = [
            self.ticket("INC-MISSING", "P1", None),
            self.ticket("INC-VALID", "P4", 1),
        ]

        ranked = prediction_service.rank_backlog(rows)

        self.assertEqual(
            self.ids(ranked),
            ["INC-VALID", "INC-MISSING"],
        )

    def test_all_missing_ttr_use_tie_breakers(self):
        rows = [
            self.ticket("INC-P4", "P4", None),
            self.ticket("INC-P2-B", "P2", None),
            self.ticket("INC-P2-A", "P2", None),
            self.ticket("INC-P1", "P1", None),
        ]

        ranked = prediction_service.rank_backlog(rows)

        self.assertEqual(
            self.ids(ranked),
            ["INC-P1", "INC-P2-A", "INC-P2-B", "INC-P4"],
        )

    def test_zero_ttr_is_valid(self):
        rows = [
            self.ticket("INC-MISSING", "P1", None),
            self.ticket("INC-ZERO", "P4", 0),
            self.ticket("INC-POSITIVE", "P4", 1),
        ]

        ranked = prediction_service.rank_backlog(rows)

        self.assertEqual(
            self.ids(ranked),
            ["INC-POSITIVE", "INC-ZERO", "INC-MISSING"],
        )

    def test_invalid_ttr_rejected(self):
        values = [
            -1,
            float("nan"),
            float("inf"),
            float("-inf"),
            True,
            False,
            "20.0",
            [],
            {},
        ]

        for value in values:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    prediction_service.rank_backlog([
                        self.ticket("INC-A", ttr=value)
                    ])

    def test_invalid_priority_rejected(self):
        for priority in ["P0", "P5", "", None, 1, []]:
            with self.subTest(priority=priority):
                with self.assertRaises(ValueError):
                    prediction_service.rank_backlog([
                        self.ticket("INC-A", priority=priority)
                    ])

    def test_invalid_open_time_rejected(self):
        values = [
            None,
            "",
            "invalid-date",
            "2026-13-24 08:00:00",
            123,
        ]

        for value in values:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    prediction_service.rank_backlog([
                        self.ticket("INC-A", opened=value)
                    ])

    def test_invalid_ticket_id_rejected(self):
        for ticket_id in ["", " ", " INC-A ", None, 123]:
            with self.subTest(ticket_id=ticket_id):
                with self.assertRaises(ValueError):
                    prediction_service.rank_backlog([
                        self.ticket(ticket_id)
                    ])

    def test_duplicate_ticket_id_rejected(self):
        rows = [
            self.ticket("INC-DUP", ttr=10),
            self.ticket("INC-DUP", ttr=20),
        ]

        with self.assertRaisesRegex(ValueError, "Duplicate"):
            prediction_service.rank_backlog(rows)

    def test_invalid_input_container_rejected(self):
        for value in [None, {}, "invalid", (), 123]:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    prediction_service.rank_backlog(value)

    def test_invalid_incident_row_rejected(self):
        for value in [None, 123, "invalid", []]:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    prediction_service.rank_backlog([value])

    def test_empty_backlog(self):
        self.assertEqual(
            prediction_service.rank_backlog([]),
            [],
        )

        self.assertEqual(
            prediction_service.get_ranked_backlog(self.db),
            [],
        )

    def test_input_not_mutated(self):
        rows = [
            self.ticket("INC-A", ttr=10),
            self.ticket("INC-B", ttr=30),
        ]

        before = deepcopy(rows)

        ranked = prediction_service.rank_backlog(rows)

        self.assertEqual(rows, before)
        self.assertIsNot(ranked[0], rows[1])

        ranked[0]["priority"] = "P4"

        self.assertEqual(rows, before)

    def test_ranking_stable_when_input_reversed(self):
        rows = [
            self.ticket("INC-C", ttr=20),
            self.ticket("INC-A", ttr=20),
            self.ticket("INC-B", ttr=30),
            self.ticket("INC-D", ttr=None),
        ]

        normal = prediction_service.rank_backlog(rows)

        reversed_result = prediction_service.rank_backlog(
            list(reversed(rows))
        )

        self.assertEqual(normal, reversed_result)

    def test_timezone_normalization(self):
        rows = [
            self.ticket(
                "INC-LATE",
                opened="2026-11-24T02:00:00Z",
            ),
            self.ticket(
                "INC-EARLY",
                opened="2026-11-24 08:00:00",
            ),
        ]

        ranked = prediction_service.rank_backlog(rows)

        self.assertEqual(
            self.ids(ranked),
            ["INC-EARLY", "INC-LATE"],
        )

    def test_equal_instant_different_timezones(self):
        rows = [
            self.ticket(
                "INC-B",
                opened="2026-11-24T08:00:00+07:00",
            ),
            self.ticket(
                "INC-A",
                opened="2026-11-24T01:00:00Z",
            ),
        ]

        ranked = prediction_service.rank_backlog(rows)

        self.assertEqual(
            self.ids(ranked),
            ["INC-A", "INC-B"],
        )

    def test_rank_metadata_and_legacy_cleanup(self):
        row = self.ticket("INC-A")

        row.update(
            rank=99,
            position=99,
            priority_score=4.2,
            ranking_basis="priority_impact",
            position_label="Old label",
            is_new_incident=True,
        )

        ranked = prediction_service.rank_backlog([row])

        result = ranked[0]

        self.assertEqual(result["rank"], 1)
        self.assertEqual(result["position"], 1)
        self.assertEqual(result["ranking_basis"], "ttr_desc")

        self.assertNotIn("priority_score", result)
        self.assertNotIn("position_label", result)
        self.assertNotIn("is_new_incident", result)

        self.assertEqual(row["rank"], 99)

    def test_resolved_excluded_from_database_ranking(self):
        rows = [
            self.ticket("INC-OPEN", ttr=10),
            self.ticket(
                "INC-PROGRESS",
                ttr=30,
                status="In Progress",
            ),
            self.ticket(
                "INC-RESOLVED",
                ttr=100,
                status="Resolved",
            ),
        ]

        for row in rows:
            db_manager.insert_new_incident(row, self.db)

        ranked = prediction_service.get_ranked_backlog(
            self.db
        )

        self.assertEqual(
            self.ids(ranked),
            ["INC-PROGRESS", "INC-OPEN"],
        )

    def test_missing_database_not_created(self):
        missing = Path(self.tempdir.name) / "missing.db"

        with self.assertRaises(FileNotFoundError):
            prediction_service.get_ranked_backlog(missing)

        self.assertFalse(missing.exists())

    def test_unknown_selected_ticket_rejected(self):
        db_manager.insert_new_incident(
            self.ticket("INC-A"),
            self.db,
        )

        with self.assertRaisesRegex(ValueError, "not found"):
            prediction_service.rank_in_backlog(
                "INC-UNKNOWN",
                self.db,
            )

    def test_invalid_selected_ticket_rejected(self):
        for ticket_id in ["", " ", None, 123]:
            with self.subTest(ticket_id=ticket_id):
                with self.assertRaises(ValueError):
                    prediction_service.rank_in_backlog(
                        ticket_id,
                        self.db,
                    )

    def test_selected_ticket_in_empty_backlog_rejected(self):
        with self.assertRaisesRegex(ValueError, "empty"):
            prediction_service.rank_in_backlog(
                "INC-A",
                self.db,
            )

    def test_all_ranking_apis_agree(self):
        rows = [
            self.ticket("INC-A", "P1", 10),
            self.ticket("INC-B", "P4", 60),
            self.ticket("INC-C", "P2", None),
        ]

        for row in rows:
            db_manager.insert_new_incident(row, self.db)

        active = db_manager.get_active_incidents(self.db)

        pure = prediction_service.rank_backlog(active)

        from_db = prediction_service.get_ranked_backlog(
            self.db
        )

        selected = prediction_service.rank_in_backlog(
            "INC-A",
            self.db,
        )

        self.assertEqual(pure, from_db)

        self.assertEqual(
            self.ids(pure),
            self.ids(selected),
        )

        self.assertEqual(
            [row["rank"] for row in selected],
            [1, 2, 3],
        )

        self.assertEqual(
            [row["position"] for row in selected],
            [1, 2, 3],
        )

        highlighted = [
            row["ticket_id"]
            for row in selected
            if row["is_new_incident"]
        ]

        self.assertEqual(highlighted, ["INC-A"])

        self.assertEqual(
            selected[1]["position_label"],
            "Vị trí 2 / 3 sự cố tồn đọng",
        )

    def test_ranking_does_not_predict_or_write_database(self):
        db_manager.insert_new_incident(
            self.ticket("INC-A", ttr=None),
            self.db,
        )

        before = hashlib.sha256(
            self.db.read_bytes()
        ).hexdigest()

        with patch.object(
            prediction_service,
            "predict_incident_ttr",
        ) as predict:

            ranked = prediction_service.get_ranked_backlog(
                self.db
            )

            predict.assert_not_called()

        after = hashlib.sha256(
            self.db.read_bytes()
        ).hexdigest()

        self.assertEqual(before, after)
        self.assertIsNone(
            ranked[0]["predicted_ttr_hours"]
        )


if __name__ == "__main__":
    unittest.main()
