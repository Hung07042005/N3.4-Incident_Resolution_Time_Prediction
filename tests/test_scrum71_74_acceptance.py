"""SCRUM-66: Acceptance tests for SCRUM-71, SCRUM-72, and SCRUM-74.

Covers:
1. Two backlog sorting modes (ttr_desc vs priority_first) in Demo & Real SQLite modes,
   position card consistency, multi-filter preservation, and CSV/Excel exports.
2. SLA warning badge thresholds (P1: 12h, P2: 24h, P3: 36h, P4: 48h) including
   strictly above, exact boundary, below, and missing TTR.
3. Ticket resolution flow with resolved_at visibility, negative-duration/format
   validation guards, Demo isolation, and SQLite persistence (status, resolved_at,
   actual_ttr_hours).
"""
import csv
import gc
from hashlib import sha256
from io import BytesIO, StringIO
import os
from pathlib import Path
import re
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

from dashboard import backlog, status_view
from dashboard.incident_form import CATEGORIES
from src import db_manager
from src.db_setup import init_db
from src.prediction_service import get_ranked_backlog, rank_backlog

ROOT = Path(__file__).resolve().parents[1]
APP_PATH = str(ROOT / "app.py")
REAL_DB_PATH = ROOT / "data" / "itsm_backlog.db"
REAL_MODE = "Mô hình thật · Lưu SQLite"
DEMO_MODE = "Demo · Chỉ lưu trong phiên"


def make_incident_row(
    ticket_id: str,
    priority: str,
    ttr: float | None,
    open_time: str = "2026-12-10 08:00:00",
    region: str = "Bắc",
    status: str = "Open",
) -> dict:
    return {
        "ticket_id": ticket_id,
        "open_time": open_time,
        "priority": priority,
        "incident_type": "Mạng lõi",
        "region": region,
        "network_layer": "Lõi",
        "affected_customers_est_at_open": 100,
        "team_backlog_at_open": 3,
        "status": status,
        "predicted_ttr_hours": ttr,
    }


def make_form_features(**overrides) -> dict:
    data = {k: opts[0] for k, opts in CATEGORIES.items()}
    data.update(
        affected_customers_est_at_open=120,
        complexity_est_at_open=2,
        team_backlog_at_open=3,
        distance_to_site_km_est_at_open=5.0,
        vendor_support_expected_at_open=0,
        is_off_hours_at_open=0,
    )
    data.update(overrides)
    return data


def fill_form(app: AppTest, features: dict) -> None:
    for key, val in features.items():
        widget = f"input_{key}"
        if key in CATEGORIES:
            app.selectbox(key=widget).select(val)
        elif key in ("vendor_support_expected_at_open", "is_off_hours_at_open"):
            app.checkbox(key=widget).set_value(bool(val))
        else:
            app.number_input(key=widget).set_value(val)


class Scrum71SortingModesTests(unittest.TestCase):
    def test_priority_first_vs_ttr_desc_including_same_priority_and_missing_ttr(self):
        rows = [
            make_incident_row("INC-P4-HIGH", "P4", 40.0, "2026-12-10 08:00:00"),
            make_incident_row("INC-P1-LOW", "P1", 8.0, "2026-12-10 09:00:00"),
            make_incident_row("INC-P1-HIGH", "P1", 22.0, "2026-12-10 10:00:00"),
            make_incident_row("INC-P1-NONE", "P1", None, "2026-12-10 07:00:00"),
            make_incident_row("INC-P3-NONE", "P3", None, "2026-12-10 06:00:00"),
            make_incident_row("INC-P3-MED", "P3", 30.0, "2026-12-10 11:00:00"),
        ]

        # priority_first: P1 group (22h -> 8h -> None) > P3 group (30h -> None) > P4 group (40h)
        prio_ranked = rank_backlog(rows, mode="priority_first")
        self.assertEqual(
            [r["ticket_id"] for r in prio_ranked],
            [
                "INC-P1-HIGH",
                "INC-P1-LOW",
                "INC-P1-NONE",
                "INC-P3-MED",
                "INC-P3-NONE",
                "INC-P4-HIGH",
            ],
        )
        self.assertEqual([r["position"] for r in prio_ranked], [1, 2, 3, 4, 5, 6])

        # ttr_desc: largest TTR first, missing TTR always last regardless of priority
        ttr_ranked = rank_backlog(rows, mode="ttr_desc")
        self.assertEqual(
            [r["ticket_id"] for r in ttr_ranked],
            [
                "INC-P4-HIGH",
                "INC-P3-MED",
                "INC-P1-HIGH",
                "INC-P1-LOW",
                "INC-P1-NONE",
                "INC-P3-NONE",
            ],
        )
        self.assertEqual([r["position"] for r in ttr_ranked], [1, 2, 3, 4, 5, 6])

    def test_live_submission_position_card_filter_and_export_consistency(self):
        """Submit a P1 low-TTR ticket into SQLite with an existing P4 high-TTR ticket and verify both sort modes."""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
            tmp_db = Path(tmp_dir) / "scrum71_72.db"
            init_db(tmp_db)
            db_manager.insert_new_incident(
                make_incident_row("INC-P4-45H", "P4", 45.0, "2026-12-10 08:00:00", region="Nam"),
                tmp_db,
            )
            db_manager.insert_new_incident(
                make_incident_row("INC-P3-30H", "P3", 30.0, "2026-12-10 09:00:00", region="Bắc"),
                tmp_db,
            )

            stub_pred = {
                "ttr_hours": 8.0,
                "lower_hours": 2.0,
                "upper_hours": 14.0,
                "interval_method": "Dynamic empirical absolute residual quantile (Validation)",
                "coverage": 0.9,
                "explanation": None,
                "explanation_error": None,
                "timings": {"prediction_ms": 2.0, "xai_ms": 0.0},
            }

            with patch.dict(os.environ, {"N34_DB_PATH": str(tmp_db)}), \
                 patch("dashboard.prediction_adapter.prepare_prediction", return_value=10.0), \
                 patch("dashboard.prediction_adapter.predict_incident_with_explanation", return_value=stub_pred):
                app = AppTest.from_file(APP_PATH, default_timeout=45).run()
                app.radio(key="task4_mode").set_value(REAL_MODE).run()
                fill_form(app, make_form_features(priority="P1", region="Bắc"))
                app.button[0].click().run()
                self.assertFalse(app.exception)

                new_tid = app.session_state["task4_live"]["current"]["submission"]["ticket_id"]

                # Default ttr_desc: P4(45h)=1, P3(30h)=2, new P1(8h)=3
                strip_ttr = next(m.value for m in app.markdown if 'class="position-strip"' in m.value)
                self.assertIn("3 / 3", strip_ttr)

                # Switch to priority_first: new P1(8h) jumps to 1 / 3
                app.radio(key="backlog_sort_live").set_value("priority_first").run()
                self.assertFalse(app.exception)
                strip_prio = next(m.value for m in app.markdown if 'class="position-strip"' in m.value)
                self.assertIn("1 / 3", strip_prio)

                # Filter Bắc + check global position preserved & CSV/Excel export order matches
                app.multiselect(key="backlog_region_live").set_value(["Bắc"]).run()
                ranked_prio = get_ranked_backlog(db_path=tmp_db, mode="priority_first")
                visible_prio = backlog.search_backlog(ranked_prio, "", regions=["Bắc"])
                self.assertEqual([r["ticket_id"] for r in visible_prio], [new_tid, "INC-P3-30H"])
                self.assertEqual([r["position"] for r in visible_prio], [1, 2])

                csv_rows = list(csv.reader(StringIO(backlog.backlog_csv(visible_prio).decode("utf-8-sig"))))
                self.assertEqual([(int(r[0]), r[1]) for r in csv_rows[1:]], [(1, new_tid), (2, "INC-P3-30H")])

                wb = load_workbook(BytesIO(backlog.backlog_excel(visible_prio)), read_only=True, data_only=True)
                try:
                    xlsx_rows = list(wb.active.values)[1:]
                    self.assertEqual([(int(r[0]), r[1]) for r in xlsx_rows], [(1, new_tid), (2, "INC-P3-30H")])
                finally:
                    wb.close()

            gc.collect()


class Scrum74SlaBadgeTests(unittest.TestCase):
    def test_sla_thresholds_exact_boundary_above_below_and_missing(self):
        self.assertEqual(backlog.SLA_THRESHOLDS_HOURS, {"P1": 12, "P2": 24, "P3": 36, "P4": 48})
        cases = [
            # (ticket_id, priority, ttr, expected_badge)
            ("P1-OVER", "P1", 12.01, True),
            ("P1-EXACT", "P1", 12.0, False),
            ("P1-UNDER", "P1", 8.0, False),
            ("P1-NONE", "P1", None, False),
            ("P2-OVER", "P2", 24.5, True),
            ("P2-EXACT", "P2", 24.0, False),
            ("P3-OVER", "P3", 36.1, True),
            ("P3-EXACT", "P3", 36.0, False),
            ("P4-OVER", "P4", 49.0, True),
            ("P4-EXACT", "P4", 48.0, False),
            ("P4-NONE", "P4", None, False),
        ]
        rows = [
            {**make_incident_row(tid, prio, ttr), "position": idx}
            for idx, (tid, prio, ttr, _) in enumerate(cases, 1)
        ]
        rendered = backlog._table_rows(rows, highlight_id=None)
        for html_row, (tid, _, _, expected_badge) in zip(rendered, cases):
            with self.subTest(ticket_id=tid, expected_badge=expected_badge):
                self.assertIn(tid, html_row)
                self.assertEqual("Nguy cơ trễ SLA" in html_row, expected_badge)
                self.assertEqual('class="pill sla-risk"' in html_row, expected_badge)

    def test_sla_badge_rendered_in_app_ui(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
            tmp_db = Path(tmp_dir) / "sla_ui.db"
            init_db(tmp_db)
            db_manager.insert_new_incident(make_incident_row("INC-SLA-YES", "P1", 15.0), tmp_db)
            db_manager.insert_new_incident(make_incident_row("INC-SLA-EQ", "P1", 12.0), tmp_db)
            db_manager.insert_new_incident(make_incident_row("INC-SLA-NO", "P2", 20.0), tmp_db)

            with patch.dict(os.environ, {"N34_DB_PATH": str(tmp_db)}):
                app = AppTest.from_file(APP_PATH, default_timeout=45).run()
                app.radio(key="task4_mode").set_value(REAL_MODE).run()

            self.assertFalse(app.exception)
            table_html = next(m.value for m in app.markdown if 'class="queue-table"' in m.value and "<tbody>" in m.value)
            rows_html = re.findall(r"<tr[^>]*>.*?</tr>", table_html)
            by_id = {tid: next(r for r in rows_html if tid in r) for tid in ("INC-SLA-YES", "INC-SLA-EQ", "INC-SLA-NO")}
            self.assertIn("Nguy cơ trễ SLA", by_id["INC-SLA-YES"])
            self.assertNotIn("Nguy cơ trễ SLA", by_id["INC-SLA-EQ"])
            self.assertNotIn("Nguy cơ trễ SLA", by_id["INC-SLA-NO"])
            gc.collect()


class Scrum74ResolvedAtWorkflowTests(unittest.TestCase):
    def test_resolved_at_input_visibility_and_rejection_for_non_resolved_status(self):
        app = AppTest.from_file(APP_PATH, default_timeout=45).run()
        self.assertFalse(app.exception)

        # Initially no target selected -> resolved_at input absent
        self.assertEqual([w for w in app.text_input if w.key == "edit_task4_demo_resolved_at"], [])

        # Selecting Open or In Progress -> resolved_at input stays hidden
        app.selectbox(key="edit_task4_demo_target").select("In Progress").run()
        self.assertEqual([w for w in app.text_input if w.key == "edit_task4_demo_resolved_at"], [])

        # Selecting Resolved -> resolved_at input appears clearly
        app.selectbox(key="edit_task4_demo_target").select("Resolved").run()
        resolved_inputs = [w for w in app.text_input if w.key == "edit_task4_demo_resolved_at"]
        self.assertEqual(len(resolved_inputs), 1)
        self.assertIn("Thời điểm hoàn tất", resolved_inputs[0].label)

        # Backend/service rejects resolved_at when status != Resolved
        with self.assertRaises(ValueError):
            status_view.change_status({}, "DEMO-001", "In Progress", demo=True, resolved_at="2026-12-19 10:00:00")

    def test_close_ticket_time_boundary_before_open_time_and_invalid_format_blocked(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
            tmp_db = Path(tmp_dir) / "resolve_guard.db"
            init_db(tmp_db)
            db_manager.insert_new_incident(
                make_incident_row("INC-GUARD-1", "P1", 15.0, open_time="2026-12-15 10:00:00"),
                tmp_db,
            )

            with patch.dict(os.environ, {"N34_DB_PATH": str(tmp_db)}):
                app = AppTest.from_file(APP_PATH, default_timeout=45).run()
                app.radio(key="task4_mode").set_value(REAL_MODE).run()
                app.selectbox(key="edit_task4_live_ticket").select("INC-GUARD-1").run()
                app.selectbox(key="edit_task4_live_target").select("Resolved").run()
                app.checkbox(key="edit_task4_live_confirm").check()

                # 1. resolved_at earlier than open_time
                app.text_input(key="edit_task4_live_resolved_at").set_value("2026-12-15 09:30:00")
                app.button(key="edit_task4_live_submit").click().run()
                self.assertFalse(app.exception)
                warnings = " ".join(w.value for w in app.warning)
                self.assertIn("bằng hoặc sau thời điểm mở sự cố", warnings)

                with sqlite3.connect(tmp_db) as conn:
                    row = conn.execute(
                        "SELECT status, resolved_at, actual_ttr_hours FROM incidents WHERE ticket_id='INC-GUARD-1'"
                    ).fetchone()
                self.assertEqual(row, ("Open", None, None))

                # 2. Malformed format
                app.text_input(key="edit_task4_live_resolved_at").set_value("15/12/2026 12:00")
                app.button(key="edit_task4_live_submit").click().run()
                self.assertFalse(app.exception)
                warnings = " ".join(w.value for w in app.warning)
                self.assertIn("YYYY-MM-DD HH:MM:SS", warnings)

                with sqlite3.connect(tmp_db) as conn:
                    row = conn.execute(
                        "SELECT status, resolved_at, actual_ttr_hours FROM incidents WHERE ticket_id='INC-GUARD-1'"
                    ).fetchone()
                self.assertEqual(row, ("Open", None, None))

            gc.collect()

    def test_close_ticket_valid_in_demo_and_real_sqlite_computes_actual_ttr(self):
        before_real_hash = sha256(REAL_DB_PATH.read_bytes()).hexdigest()

        # 1. Demo mode closing
        app_demo = AppTest.from_file(APP_PATH, default_timeout=45).run()
        demo_rows = app_demo.session_state["task4_demo"]["demo_tickets"]
        target_demo = next(r for r in demo_rows if r["ticket_id"] == "DEMO-001")
        # open_time + 3.5 hours
        open_dt = db_manager._as_datetime(target_demo["open_time"], "open_time")
        from datetime import timedelta
        demo_resolved_str = (open_dt + timedelta(hours=3, minutes=30)).strftime("%Y-%m-%d %H:%M:%S")

        app_demo.selectbox(key="edit_task4_demo_ticket").select("DEMO-001").run()
        app_demo.selectbox(key="edit_task4_demo_target").select("Resolved").run()
        app_demo.checkbox(key="edit_task4_demo_confirm").check()
        app_demo.text_input(key="edit_task4_demo_resolved_at").set_value(demo_resolved_str)
        app_demo.button(key="edit_task4_demo_submit").click().run()
        self.assertFalse(app_demo.exception)

        updated_demo = next(r for r in app_demo.session_state["task4_demo"]["demo_tickets"] if r["ticket_id"] == "DEMO-001")
        self.assertEqual(updated_demo["status"], "Resolved")
        self.assertEqual(updated_demo["resolved_at"], demo_resolved_str)
        self.assertEqual(updated_demo["actual_ttr_hours"], 3.5)

        # 2. Real SQLite mode closing on isolated DB
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
            tmp_db = Path(tmp_dir) / "resolve_live.db"
            init_db(tmp_db)
            db_manager.insert_new_incident(
                make_incident_row("INC-CLOSE-1", "P2", 26.0, open_time="2026-12-10 08:00:00"),
                tmp_db,
            )

            with patch.dict(os.environ, {"N34_DB_PATH": str(tmp_db)}):
                app_live = AppTest.from_file(APP_PATH, default_timeout=45).run()
                app_live.radio(key="task4_mode").set_value(REAL_MODE).run()
                app_live.selectbox(key="edit_task4_live_ticket").select("INC-CLOSE-1").run()
                app_live.selectbox(key="edit_task4_live_target").select("Resolved").run()
                app_live.checkbox(key="edit_task4_live_confirm").check()
                app_live.text_input(key="edit_task4_live_resolved_at").set_value("2026-12-10 14:30:00")
                app_live.button(key="edit_task4_live_submit").click().run()
                self.assertFalse(app_live.exception)

            with sqlite3.connect(tmp_db) as conn:
                row = conn.execute(
                    "SELECT status, resolved_at, actual_ttr_hours FROM incidents WHERE ticket_id='INC-CLOSE-1'"
                ).fetchone()
            self.assertEqual(row, ("Resolved", "2026-12-10 14:30:00", 6.5))
            self.assertEqual(backlog.load_backlog(tmp_db), [])
            gc.collect()

        self.assertEqual(sha256(REAL_DB_PATH.read_bytes()).hexdigest(), before_real_hash)


if __name__ == "__main__":
    unittest.main()
