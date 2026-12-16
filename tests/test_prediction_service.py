import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import db_manager, prediction_service
from src.db_setup import init_db


class ConstantPipeline:
    def predict(self, frame):
        return [4.5] * len(frame)


class PredictionServiceTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.db = Path(self.tempdir.name) / "backlog.db"
        init_db(self.db)
        self.artifact = {
            "features": list(prediction_service.FEATURE_COLUMNS),
            "pipeline": ConstantPipeline(),
            "model_name": "XGBoost",
        }

    def tearDown(self):
        self.tempdir.cleanup()

    def model_input(self, **overrides):
        value = {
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
        value.update(overrides)
        return value

    def ticket(self, ticket_id, priority, customers, predicted_ttr=None):
        return {
            "ticket_id": ticket_id,
            "open_time": "2026-10-20 10:00:00",
            "priority": priority,
            "affected_customers_est_at_open": customers,
            "predicted_ttr_hours": predicted_ttr,
        }

    def test_predict_incident_ttr_returns_model_value(self):
        with patch.object(prediction_service, "_load_model_artifact", return_value=self.artifact):
            prediction = prediction_service.predict_incident_ttr(self.model_input())
        self.assertEqual(prediction, 4.5)

    def test_predict_rejects_missing_model_features(self):
        incident = self.model_input()
        del incident["weather_at_open"]
        with patch.object(prediction_service, "_load_model_artifact", return_value=self.artifact):
            with self.assertRaisesRegex(ValueError, "weather_at_open"):
                prediction_service.predict_incident_ttr(incident)


    def test_missing_backlog_predictions_are_ranked_last(self):
        db_manager.insert_new_incident(
            self.ticket("INC-P4", "P4", 300, 40),
            self.db,
        )

        db_manager.insert_new_incident(
            self.ticket("INC-P1", "P1", 1),
            self.db,
        )

        ranked = prediction_service.rank_in_backlog(
            "INC-P1", self.db
        )

        self.assertEqual(
            ranked[0]["ticket_id"], "INC-P4"
        )

        self.assertEqual(
            ranked[1]["ticket_id"], "INC-P1"
        )

        self.assertEqual(
            {row["ranking_basis"] for row in ranked},
            {"ttr_desc"},
        )

        self.assertEqual(
            ranked[1]["position_label"],
            "Vị trí 2 / 2 sự cố tồn đọng",
        )

        self.assertIsNone(
            ranked[1]["predicted_ttr_hours"]
        )

        self.assertTrue(
            ranked[1]["is_new_incident"]
        )

        self.assertFalse(
            ranked[0]["is_new_incident"]
        )



    def test_longer_ttr_ranks_first_regardless_of_priority(self):
        db_manager.insert_new_incident(
            self.ticket("INC-SHORT", "P1", 1000, 4),
            self.db,
        )

        db_manager.insert_new_incident(
            self.ticket("INC-LONG", "P4", 1, 40),
            self.db,
        )

        ranked = prediction_service.rank_in_backlog(
            "INC-SHORT", self.db
        )

        self.assertEqual(
            ranked[0]["ticket_id"], "INC-LONG"
        )

        self.assertEqual(
            ranked[1]["ticket_id"], "INC-SHORT"
        )

        self.assertEqual(
            {row["ranking_basis"] for row in ranked},
            {"ttr_desc"},
        )

        self.assertEqual(
            [row["rank"] for row in ranked],
            [1, 2],
        )

        self.assertEqual(
            [row["position"] for row in ranked],
            [1, 2],
        )

        self.assertTrue(
            all(
                "priority_score" not in row
                for row in ranked
            )
        )

    def test_priority_first_ranks_priority_before_ttr(self):
        rows = [
            self.ticket("INC-P4-LONG", "P4", 100, 200),
            self.ticket("INC-P1-MISSING", "P1", 1),
            self.ticket("INC-P2-LONG", "P2", 100, 100),
            self.ticket("INC-P1-SHORT", "P1", 2, 20),
            self.ticket("INC-P1-LONG", "P1", 3, 60),
        ]

        ranked = prediction_service.rank_backlog(
            rows,
            mode="priority_first",
        )

        self.assertEqual(
            [row["ticket_id"] for row in ranked],
            [
                "INC-P1-LONG",
                "INC-P1-SHORT",
                "INC-P1-MISSING",
                "INC-P2-LONG",
                "INC-P4-LONG",
            ],
        )
        self.assertEqual(
            {row["ranking_basis"] for row in ranked},
            {"priority_first"},
        )
        self.assertEqual(
            [row["rank"] for row in ranked],
            [1, 2, 3, 4, 5],
        )
        self.assertEqual(
            [row["position"] for row in ranked],
            [1, 2, 3, 4, 5],
        )

    def test_priority_first_uses_open_time_then_ticket_id_for_ties(self):
        rows = [
            {
                **self.ticket("INC-Z", "P2", 200, 20),
                "open_time": "2026-10-20 10:00:00",
            },
            {
                **self.ticket("INC-B", "P2", 100, 20),
                "open_time": "2026-10-20 09:00:00",
            },
            {
                **self.ticket("INC-A", "P2", 100, 20),
                "open_time": "2026-10-20 09:00:00",
            },
        ]

        ranked = prediction_service.rank_backlog(
            rows,
            mode="priority_first",
        )

        self.assertEqual(
            [row["ticket_id"] for row in ranked],
            ["INC-A", "INC-B", "INC-Z"],
        )

    def test_rank_backlog_rejects_unknown_mode(self):
        with self.assertRaisesRegex(ValueError, "Invalid ranking mode"):
            prediction_service.rank_backlog([], mode="priority")

    def test_get_ranked_backlog_supports_mode_and_keeps_default(self):
        db_manager.insert_new_incident(
            self.ticket("INC-P1", "P1", 100, 5),
            self.db,
        )
        db_manager.insert_new_incident(
            self.ticket("INC-P4", "P4", 1, 50),
            self.db,
        )

        # Existing positional db_path calls still default to TTR-first ranking.
        default_ranked = prediction_service.get_ranked_backlog(self.db)
        priority_ranked = prediction_service.get_ranked_backlog(
            db_path=self.db,
            mode="priority_first",
        )

        self.assertEqual(
            [row["ticket_id"] for row in default_ranked],
            ["INC-P4", "INC-P1"],
        )
        self.assertEqual(
            [row["ticket_id"] for row in priority_ranked],
            ["INC-P1", "INC-P4"],
        )
        self.assertEqual(
            {row["ranking_basis"] for row in priority_ranked},
            {"priority_first"},
        )


    def test_create_incident_predicts_persists_and_returns_rank(self):
        incident = {
            **self.model_input(ticket_id="INC-NEW", open_time="2026-10-21 10:00:00"),
        }
        with patch.object(prediction_service, "_load_model_artifact", return_value=self.artifact):
            result = prediction_service.create_incident_and_rank(incident, self.db)

        self.assertEqual(result["predicted_ttr_hours"], 4.5)
        self.assertEqual(result["ttr_category"], "Nhanh")
        self.assertEqual(result["rank"], 1)
        self.assertEqual(result["total_active_incidents"], 1)
        self.assertEqual(db_manager.get_active_incidents(self.db)[0]["predicted_ttr_hours"], 4.5)

        self.assertEqual(
            result["ranking_basis"],
            "ttr_desc",
        )

        self.assertIsNone(
            result["priority_score"]
        )

        self.assertEqual(
            result["position_label"],
            "Vị trí 1 / 1 sự cố tồn đọng",
        )

        self.assertEqual(
            result["backlog"][0]["position"],
            1,
        )



if __name__ == "__main__":
    unittest.main()
