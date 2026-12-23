import math
import sqlite3
import unittest
from pathlib import Path

from dashboard.prediction_adapter import interval_from_ttr, predict_incident

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "itsm_backlog.db"

BASE_FEATURES = {
    "incident_type": "Mạng lõi",
    "priority": "P2",
    "region": "Bắc",
    "network_layer": "Lõi",
    "service_type": "MPLS/VPN",
    "incident_source": "Giám sát NMS",
    "impact_scope": "Cục bộ",
    "affected_customers_est_at_open": 120,
    "complexity_est_at_open": 3,
    "weather_at_open": "Bình thường",
    "site_access_at_open": "Trung bình",
    "distance_to_site_km_est_at_open": 12.5,
    "team_backlog_at_open": 8,
    "vendor_support_expected_at_open": 1,
    "is_off_hours_at_open": 1,
}


def _snapshot_incidents(db_path: Path):
    """Đọc toàn bộ bản ghi incidents theo thứ tự lưu để kiểm tra không biến đổi."""
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT ticket_id, open_time, priority, status, predicted_ttr_hours
            FROM incidents
            ORDER BY rowid ASC
            """
        ).fetchall()
    return [tuple(r) for r in rows]


def _delta_hours(sim_ttr: float, base_ttr: float) -> float:
    return float(sim_ttr) - float(base_ttr)


class TestWhatIfIsolationAndLogic(unittest.TestCase):
    def test_db_isolation_and_queue_order_after_5_plus_runs(self):
        if not DB_PATH.is_file():
            self.skipTest(f"Không tìm thấy database: {DB_PATH}")

        before_snapshot = _snapshot_incidents(DB_PATH)
        before_count = len(before_snapshot)

        scenarios = [
            {"is_off_hours_at_open": 0},
            {"team_backlog_at_open": 2},
            {"vendor_support_expected_at_open": 0},
            {"site_access_at_open": "Dễ"},
            {"site_access_at_open": "Khó", "team_backlog_at_open": 15},
            {
                "vendor_support_expected_at_open": 0,
                "team_backlog_at_open": 1,
                "is_off_hours_at_open": 0,
                "site_access_at_open": "Dễ",
            },
        ]
        self.assertGreaterEqual(len(scenarios), 5)

        for changes in scenarios:
            features = {**BASE_FEATURES, **changes}
            result = predict_incident(features)
            self.assertIn("ttr_hours", result)
            self.assertIn("lower_hours", result)
            self.assertIn("upper_hours", result)
            self.assertTrue(math.isfinite(result["ttr_hours"]))
            self.assertGreaterEqual(result["ttr_hours"], 0.0)
            self.assertGreaterEqual(result["lower_hours"], 0.0)
            self.assertLessEqual(result["lower_hours"], result["ttr_hours"])
            self.assertLessEqual(result["ttr_hours"], result["upper_hours"])

        after_snapshot = _snapshot_incidents(DB_PATH)
        after_count = len(after_snapshot)

        self.assertEqual(
            before_count,
            after_count,
            "What-if không được ghi bản ghi nháp vào bảng incidents.",
        )
        self.assertEqual(
            before_snapshot,
            after_snapshot,
            "Thứ tự hàng đợi hoặc dữ liệu bảng incidents bị thay đổi sau What-if.",
        )

    def test_delta_sign_and_non_negative_predictions(self):
        base = predict_incident(BASE_FEATURES)
        self.assertGreaterEqual(base["ttr_hours"], 0.0)

        # Kịch bản 1: Ngoài giờ (1 -> 0)
        in_hours = predict_incident({**BASE_FEATURES, "is_off_hours_at_open": 0})
        delta_off_hours = _delta_hours(in_hours["ttr_hours"], base["ttr_hours"])
        self.assertAlmostEqual(
            delta_off_hours,
            in_hours["ttr_hours"] - base["ttr_hours"],
            places=9,
        )
        self.assertGreaterEqual(in_hours["ttr_hours"], 0.0)

        # Kịch bản 2: Giảm team_backlog_at_open (8 -> 1)
        low_backlog = predict_incident({**BASE_FEATURES, "team_backlog_at_open": 1})
        delta_backlog = _delta_hours(low_backlog["ttr_hours"], base["ttr_hours"])
        self.assertAlmostEqual(
            delta_backlog,
            low_backlog["ttr_hours"] - base["ttr_hours"],
            places=9,
        )
        self.assertGreaterEqual(low_backlog["ttr_hours"], 0.0)

        # Kiểm tra đúng dấu khi so sánh trực tiếp
        if in_hours["ttr_hours"] < base["ttr_hours"]:
            self.assertLess(delta_off_hours, 0.0)
        elif in_hours["ttr_hours"] > base["ttr_hours"]:
            self.assertGreater(delta_off_hours, 0.0)
        else:
            self.assertEqual(delta_off_hours, 0.0)

    def test_interval_from_ttr_matches_predict_incident(self):
        pred = predict_incident(BASE_FEATURES)
        rebuilt = interval_from_ttr(
            pred["ttr_hours"],
            BASE_FEATURES["priority"],
            BASE_FEATURES["incident_type"],
        )
        self.assertAlmostEqual(pred["lower_hours"], rebuilt["lower_hours"], places=9)
        self.assertAlmostEqual(pred["upper_hours"], rebuilt["upper_hours"], places=9)
        self.assertEqual(pred["interval_method"], rebuilt["interval_method"])

    def test_invalid_negative_ttr_rejected(self):
        with self.assertRaises(ValueError):
            interval_from_ttr(-1.0, "P2", "Mạng lõi")


if __name__ == "__main__":
    unittest.main()