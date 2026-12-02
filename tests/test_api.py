"""Integration tests for SCRUM-51 REST API (isolated temporary SQLite DB)."""
from __future__ import annotations

import hashlib
import math
import sqlite3
import statistics
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from time import perf_counter

from fastapi.testclient import TestClient

from dashboard import prediction_adapter
from src import db_manager, db_setup
from src.api import create_app
from src.api_core.config import ApiSettings

ROOT = Path(__file__).resolve().parents[1]


def sample_features(**overrides):
    payload = {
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
        "site_access_at_open": "Dễ",
        "distance_to_site_km_est_at_open": 12.5,
        "team_backlog_at_open": 4,
        "vendor_support_expected_at_open": 0,
        "is_off_hours_at_open": 0,
    }
    payload.update(overrides)
    return payload


class FastApiEndpointTests(unittest.TestCase):
    def setUp(self):
        self.protected_files = [
            ROOT / "data" / "itsm_backlog.db",
            ROOT / "models" / "best_ttr_model.joblib",
        ]
        self.before_hashes = {
            p: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in self.protected_files
            if p.exists()
        }
        self.tempdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tempdir.name) / "test_itsm.db"
        db_setup.init_db(self.db_path)

    def tearDown(self):
        self.tempdir.cleanup()
        for path, before in self.before_hashes.items():
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), before)

    def _client(self, *, strict_categories: bool = True, auto_init_db: bool = True, db_path: Path | None = None):
        app = create_app(
            ApiSettings(
                db_path=db_path or self.db_path,
                strict_categories=strict_categories,
                auto_init_db=auto_init_db,
            )
        )
        return TestClient(app)

    def test_health_and_swagger_docs(self):
        with self._client() as client:
            health = client.get("/health")
            self.assertEqual(health.status_code, 200)
            body = health.json()
            self.assertEqual(body["status"], "ok")
            self.assertTrue(body["model_loaded"])
            self.assertTrue(body["database_connected"])
            self.assertEqual(body["feature_count"], 15)
            self.assertEqual(body["active_incidents_count"], 0)

            docs = client.get("/docs")
            self.assertEqual(docs.status_code, 200)
            openapi = client.get("/openapi.json").json()
            self.assertIn("/health", openapi["paths"])
            self.assertIn("/api/v1/predict", openapi["paths"])
            self.assertIn("/api/v1/incidents", openapi["paths"])
            self.assertIn("/api/v1/backlog", openapi["paths"])
            self.assertIn("/api/v1/incidents/{ticket_id}/status", openapi["paths"])

            schema = client.get("/api/v1/schema")
            self.assertEqual(schema.status_code, 200)
            self.assertEqual(len(schema.json()["features"]), 15)

    def test_health_returns_503_when_db_missing_and_auto_init_disabled(self):
        missing_db = Path(self.tempdir.name) / "missing.db"
        with self._client(auto_init_db=False, db_path=missing_db) as client:
            res = client.get("/health")
            self.assertEqual(res.status_code, 503)
            self.assertEqual(res.json()["status"], "degraded")
            self.assertFalse(res.json()["database_connected"])

    def test_predict_valid_and_validation_errors(self):
        with self._client() as client:
            res = client.post("/api/v1/predict", json=sample_features())
            self.assertEqual(res.status_code, 200)
            data = res.json()
            self.assertGreaterEqual(data["ttr_hours"], 0.0)
            self.assertIn(data["category"], {"Nhanh", "Trung bình", "Phức tạp"})
            self.assertLessEqual(data["lower_hours"], data["ttr_hours"])
            self.assertGreaterEqual(data["upper_hours"], data["ttr_hours"])
            self.assertIsNotNone(data["explanation"])
            self.assertEqual(len(data["explanation"]["contributions"]), 15)
            self.assertLessEqual(data["explanation"]["additivity_error_hours"], 0.001)
            self.assertEqual(db_manager.get_active_incidents(self.db_path), [])

            # Missing any 1 of the 15 required features -> 422 (never 500)
            base_payload = sample_features()
            for feature_name in base_payload:
                with self.subTest(missing_feature=feature_name):
                    missing = dict(base_payload)
                    del missing[feature_name]
                    res_missing = client.post("/api/v1/predict", json=missing)
                    self.assertEqual(res_missing.status_code, 422)

            # Extra unknown field -> 422
            self.assertEqual(
                client.post("/api/v1/predict", json=sample_features(unknown_col=1)).status_code,
                422,
            )

            # Invalid bounds / booleans / categories -> 422
            for bad_complexity in (0, 6, -1):
                with self.subTest(complexity=bad_complexity):
                    self.assertEqual(
                        client.post(
                            "/api/v1/predict",
                            json=sample_features(complexity_est_at_open=bad_complexity),
                        ).status_code,
                        422,
                    )
            self.assertEqual(
                client.post("/api/v1/predict", json=sample_features(affected_customers_est_at_open=-1)).status_code,
                422,
            )
            self.assertEqual(
                client.post("/api/v1/predict", json=sample_features(team_backlog_at_open=-1)).status_code,
                422,
            )
            self.assertEqual(
                client.post("/api/v1/predict", json=sample_features(distance_to_site_km_est_at_open=-0.5)).status_code,
                422,
            )
            self.assertEqual(
                client.post("/api/v1/predict", json=sample_features(vendor_support_expected_at_open=True)).status_code,
                422,
            )
            self.assertEqual(
                client.post("/api/v1/predict", json=sample_features(priority="P9")).status_code,
                422,
            )
            self.assertEqual(
                client.post("/api/v1/predict", json=sample_features(region="Tây Nguyên")).status_code,
                422,
            )

    def test_predict_relaxed_categories_allows_unseen_dataset_values(self):
        with self._client(strict_categories=False) as client:
            res = client.post(
                "/api/v1/predict",
                json=sample_features(region="Tây Nguyên"),
            )
            self.assertEqual(res.status_code, 200)
            self.assertGreaterEqual(res.json()["ttr_hours"], 0.0)

    def test_incidents_backlog_filters_and_status_lifecycle(self):
        with self._client() as client:
            # Create first ticket (lower TTR)
            r1 = client.post(
                "/api/v1/incidents",
                json={
                    **sample_features(
                        priority="P4",
                        region="Bắc",
                        complexity_est_at_open=1,
                        affected_customers_est_at_open=5,
                        distance_to_site_km_est_at_open=1.0,
                    ),
                    "ticket_id": "INC-TEST-001",
                    "open_time": "2026-12-01 09:00:00",
                    "status": "Open",
                },
            )
            self.assertEqual(r1.status_code, 201)
            d1 = r1.json()
            self.assertEqual(d1["ticket_id"], "INC-TEST-001")
            self.assertEqual(d1["rank"], 1)
            self.assertEqual(d1["total_active_incidents"], 1)

            # Create second ticket (higher TTR)
            r2 = client.post(
                "/api/v1/incidents",
                json={
                    **sample_features(
                        priority="P1",
                        region="Nam",
                        impact_scope="Liên khu vực",
                        complexity_est_at_open=5,
                        affected_customers_est_at_open=2500,
                        distance_to_site_km_est_at_open=45.0,
                        vendor_support_expected_at_open=1,
                        is_off_hours_at_open=1,
                    ),
                    "ticket_id": "INC-TEST-002",
                    "open_time": "2026-12-01 09:05:00",
                    "status": "In Progress",
                },
            )
            self.assertEqual(r2.status_code, 201)
            d2 = r2.json()
            self.assertEqual(d2["total_active_incidents"], 2)

            # Duplicate ticket_id -> 409
            dup = client.post(
                "/api/v1/incidents",
                json={**sample_features(), "ticket_id": "INC-TEST-001"},
            )
            self.assertEqual(dup.status_code, 409)

            # Invalid status on create -> 422
            bad_create = client.post(
                "/api/v1/incidents",
                json={**sample_features(), "status": "Resolved"},
            )
            self.assertEqual(bad_create.status_code, 422)

            # Full backlog sorted by TTR descending
            backlog = client.get("/api/v1/backlog")
            self.assertEqual(backlog.status_code, 200)
            bdata = backlog.json()
            self.assertEqual(bdata["total_active"], 2)
            self.assertEqual(bdata["filtered_count"], 2)
            ttrs = [item["predicted_ttr_hours"] for item in bdata["items"]]
            self.assertEqual(ttrs, sorted(ttrs, reverse=True))
            self.assertEqual([item["rank"] for item in bdata["items"]], [1, 2])

            # Filter by priority/region/status preserves global rank
            second_item = bdata["items"][1]
            filtered = client.get(
                "/api/v1/backlog",
                params={"priority": second_item["priority"], "region": second_item["region"]},
            )
            self.assertEqual(filtered.status_code, 200)
            fdata = filtered.json()
            self.assertEqual(fdata["total_active"], 2)
            self.assertEqual(fdata["filtered_count"], 1)
            self.assertEqual(fdata["items"][0]["ticket_id"], second_item["ticket_id"])
            self.assertEqual(fdata["items"][0]["rank"], 2)

            # Invalid query filter -> 422
            self.assertEqual(client.get("/api/v1/backlog", params={"status": "Resolved"}).status_code, 422)
            self.assertEqual(client.get("/api/v1/backlog", params={"priority": "P9"}).status_code, 422)

            # Update status to Resolved removes from active backlog, preserves DB row
            patch_res = client.patch(
                "/api/v1/incidents/INC-TEST-001/status",
                json={"status": "Resolved"},
            )
            self.assertEqual(patch_res.status_code, 200)
            self.assertTrue(patch_res.json()["updated"])
            self.assertEqual(patch_res.json()["status"], "Resolved")

            after_resolve = client.get("/api/v1/backlog").json()
            self.assertEqual(after_resolve["total_active"], 1)
            self.assertEqual(after_resolve["items"][0]["ticket_id"], "INC-TEST-002")

            with closing(sqlite3.connect(self.db_path)) as conn:
                total_rows = conn.execute("SELECT COUNT(*) FROM incidents").fetchone()[0]
            self.assertEqual(total_rows, 2)

            # Non-existent ticket_id -> 404; blank ticket_id -> 400; invalid status -> 422
            self.assertEqual(
                client.patch("/api/v1/incidents/INC-DOES-NOT-EXIST/status", json={"status": "Open"}).status_code,
                404,
            )
            self.assertEqual(
                client.patch("/api/v1/incidents/%20%20/status", json={"status": "Open"}).status_code,
                400,
            )
            self.assertEqual(
                client.patch("/api/v1/incidents/INC-TEST-002/status", json={"status": "Closed"}).status_code,
                422,
            )

    def test_api_matches_streamlit_prediction_interval_and_treeshap(self):
        cases = [
            sample_features(),
            sample_features(
                priority="P1",
                incident_type="Mạng lõi",
                complexity_est_at_open=5,
                affected_customers_est_at_open=2500,
                vendor_support_expected_at_open=1,
                is_off_hours_at_open=1,
            ),
            sample_features(
                priority="P4",
                incident_type="Thiết bị đầu cuối",
                network_layer="Truy nhập",
                complexity_est_at_open=1,
                affected_customers_est_at_open=5,
                distance_to_site_km_est_at_open=1.0,
            ),
        ]

        with self._client() as client:
            for idx, payload in enumerate(cases, start=1):
                with self.subTest(case=idx, priority=payload["priority"]):
                    api_res = client.post("/api/v1/predict", json=payload)
                    self.assertEqual(api_res.status_code, 200)
                    api_body = api_res.json()

                    ui_body = prediction_adapter.predict_incident_with_explanation(payload)
                    self.assertIsNone(ui_body.get("explanation_error"))

                    self.assertAlmostEqual(api_body["ttr_hours"], ui_body["ttr_hours"], places=4)
                    self.assertAlmostEqual(api_body["lower_hours"], ui_body["lower_hours"], places=4)
                    self.assertAlmostEqual(api_body["upper_hours"], ui_body["upper_hours"], places=4)

                    api_exp = api_body["explanation"]
                    ui_exp = ui_body["explanation"]
                    self.assertAlmostEqual(
                        api_exp["base_value_hours"], ui_exp["base_value_hours"], places=4
                    )
                    self.assertAlmostEqual(
                        api_exp["reconstructed_ttr_hours"], ui_exp["reconstructed_ttr_hours"], places=4
                    )

                    api_shap = {c["feature"]: c["contribution_hours"] for c in api_exp["contributions"]}
                    ui_shap = {c["feature"]: c["contribution_hours"] for c in ui_exp["contributions"]}
                    self.assertEqual(api_shap.keys(), ui_shap.keys())
                    for feat, val in api_shap.items():
                        self.assertAlmostEqual(val, ui_shap[feat], places=4)

    def test_predict_and_backlog_latency_benchmark(self):
        def _p95(values: list[float]) -> float:
            ordered = sorted(values)
            idx = min(len(ordered) - 1, max(0, math.ceil(0.95 * len(ordered)) - 1))
            return ordered[idx]

        with self._client() as client:
            payload = sample_features()
            self.assertEqual(client.post("/api/v1/incidents", json=payload).status_code, 201)

            # Warm-up
            self.assertEqual(client.post("/api/v1/predict", json=payload).status_code, 200)
            self.assertEqual(client.get("/api/v1/backlog").status_code, 200)

            predict_ms: list[float] = []
            backlog_ms: list[float] = []
            for _ in range(15):
                t0 = perf_counter()
                r_pred = client.post("/api/v1/predict", json=payload)
                predict_ms.append((perf_counter() - t0) * 1000.0)
                self.assertEqual(r_pred.status_code, 200)

                t1 = perf_counter()
                r_back = client.get("/api/v1/backlog")
                backlog_ms.append((perf_counter() - t1) * 1000.0)
                self.assertEqual(r_back.status_code, 200)

            print("\n=== API LATENCY BENCHMARK (15 runs) ===")
            print(
                f"/api/v1/predict -> min={min(predict_ms):.2f}ms | "
                f"avg={statistics.mean(predict_ms):.2f}ms | "
                f"median={statistics.median(predict_ms):.2f}ms | "
                f"p95={_p95(predict_ms):.2f}ms | max={max(predict_ms):.2f}ms"
            )
            print(
                f"/api/v1/backlog -> min={min(backlog_ms):.2f}ms | "
                f"avg={statistics.mean(backlog_ms):.2f}ms | "
                f"median={statistics.median(backlog_ms):.2f}ms | "
                f"p95={_p95(backlog_ms):.2f}ms | max={max(backlog_ms):.2f}ms"
            )


if __name__ == "__main__":
    unittest.main()