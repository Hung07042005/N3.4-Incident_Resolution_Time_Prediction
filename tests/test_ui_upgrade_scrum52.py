"""SCRUM-52 (SCRUM-37): Acceptance & unit tests for upgraded Streamlit UI, KPIs, multi-filters, and CSV/Excel exports."""
import csv
import gc
from io import BytesIO
from pathlib import Path
import re
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

from dashboard import backlog, incident_form, status_view
from src.db_manager import insert_new_incident
from src.db_setup import init_db, seed_active_tickets
from src.backlog_prediction_service import predict_missing_backlog

ROOT = Path(__file__).resolve().parents[1]
APP_PATH = ROOT / "app.py"
REAL_DB_PATH = ROOT / "data" / "itsm_backlog.db"


class UIUpgradeScrum52Tests(unittest.TestCase):
    def test_visual_form_styles_and_status_editor_direct_visibility(self):
        """Form has clear borders/backgrounds/group headings, and status editor is NOT hidden in an expander."""
        form_css = (ROOT / "dashboard" / "form_styles.css").read_text(encoding="utf-8")
        app_css = (ROOT / "dashboard" / "styles.css").read_text(encoding="utf-8")
        app_src = (ROOT / "src" / "app.py").read_text(encoding="utf-8")

        # Form inputs & group headings styling rules
        self.assertIn(".form-group-label", form_css)
        self.assertIn("border-left: 4px solid #2563eb", form_css)
        self.assertIn('[data-testid="stSelectbox"]', form_css)
        self.assertIn('[data-testid="stNumberInput"]', form_css)
        self.assertIn('[data-testid="stCheckbox"]', form_css)

        # Distinct badge colors for Open ('Chờ xử lý') and In Progress ('Đang xử lý')
        self.assertIn(".queue-table .status-open", app_css)
        self.assertIn(".queue-table .status-in-progress", app_css)
        self.assertNotEqual(
            backlog.STATUS_BADGES["Open"],
            backlog.STATUS_BADGES["In Progress"],
        )

        # Status editor rendered directly in queue_panel (not wrapped in st.expander)
        self.assertIn("render_status_editor(", app_src)
        self.assertNotIn("st.expander(\"Cập nhật trạng thái", app_src)

        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / "styles.db"
            init_db(db)
            seed_active_tickets(db_path=db)
            with patch.dict("os.environ", {"N34_DB_PATH": str(db)}):
                app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
        self.assertFalse(app.exception)
        html_blocks = "\n".join(m.value for m in app.markdown)
        self.assertIn("form-group-label", html_blocks)
        self.assertIn("Phân loại sự cố", html_blocks)
        self.assertIn("Điều kiện xử lý", html_blocks)
        self.assertIn("status-panel-heading", html_blocks)
        self.assertIn("Cập nhật trạng thái sự cố", html_blocks)
        self.assertIn("status-open", html_blocks)
        self.assertIn("status-in-progress", html_blocks)
        self.assertIn("Chờ xử lý", html_blocks)
        self.assertIn("Đang xử lý", html_blocks)

    def test_kpi_cards_match_sqlite_database_exactly(self):
        """Compare 4 KPI cards rendered in Live mode against direct SQLite queries on an isolated DB."""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
            tmp_db = Path(tmp_dir) / "kpi_check.db"
            init_db(tmp_db)
            seed_active_tickets(db_path=tmp_db)
            predict_missing_backlog(db_path=tmp_db)

            with sqlite3.connect(tmp_db) as conn:
                active_rows = conn.execute(
                    "SELECT ticket_id, priority, predicted_ttr_hours "
                    "FROM incidents WHERE status IN ('Open', 'In Progress')"
                ).fetchall()

            expected_total = len(active_rows)
            expected_p1 = sum(1 for _, prio, _ in active_rows if prio == "P1")
            ttrs = [ttr for _, _, ttr in active_rows if ttr is not None]
            expected_avg = sum(ttrs) / len(ttrs)
            highest_tid, _, highest_ttr = max(active_rows, key=lambda r: r[2])

            with patch.dict("os.environ", {"N34_DB_PATH": str(tmp_db)}):
                app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
                self.assertFalse(app.exception)

            kpi_html = next(
                (m.value for m in app.markdown if 'class="backlog-kpis"' in m.value),
                "",
            )
            self.assertTrue(kpi_html, "KPI overview HTML not found")
            self.assertIn(f"<dd>{expected_total}</dd>", kpi_html)
            self.assertIn(f"<dd>{expected_p1}</dd>", kpi_html)
            expected_avg_text = f"{backlog.hours(expected_avg)} giờ"
            self.assertIn(f"<dd>{expected_avg_text}</dd>", kpi_html)
            self.assertIn(f"<dd>{highest_tid}</dd>", kpi_html)
            expected_max_text = f"{backlog.hours(highest_ttr)} giờ"
            self.assertIn(expected_max_text, kpi_html)

    def test_kpi_cards_handle_empty_and_partial_ttr_rows(self):
        """Verify KPI calculation handles empty rows and missing TTR gracefully."""
        captured = []
        with patch("dashboard.backlog.st") as mock_st:
            mock_st.markdown.side_effect = lambda val, **kw: captured.append(val)
            backlog.render_backlog_overview([])
            backlog.render_backlog_overview([
                {"ticket_id": "T-1", "priority": "P1", "predicted_ttr_hours": None},
                {"ticket_id": "T-2", "priority": "P2", "predicted_ttr_hours": 15.5},
            ])
        self.assertEqual(len(captured), 2)
        self.assertIn("<dd>0</dd>", captured[0])
        self.assertIn("Chưa có dự báo", captured[0])
        self.assertIn("<dd>2</dd>", captured[1])
        self.assertIn("<dd>1</dd>", captured[1])
        self.assertIn("15,5 giờ", captured[1])
        self.assertIn("<dd>T-2</dd>", captured[1])

    def test_multi_criteria_filter_preserves_global_rank(self):
        """Filtering by Priority + Region + Status + ticket query must keep global backlog positions."""
        rows = [
            {"ticket_id": "INC-101", "priority": "P1", "region": "Bắc", "status": "Open",
             "predicted_ttr_hours": 40.0, "open_time": "2026-12-01 08:00:00"},
            {"ticket_id": "INC-102", "priority": "P2", "region": "Nam", "status": "In Progress",
             "predicted_ttr_hours": 35.0, "open_time": "2026-12-01 09:00:00"},
            {"ticket_id": "INC-103", "priority": "P1", "region": "Bắc", "status": "In Progress",
             "predicted_ttr_hours": 30.0, "open_time": "2026-12-01 10:00:00"},
            {"ticket_id": "INC-204", "priority": "P1", "region": "Bắc", "status": "In Progress",
             "predicted_ttr_hours": 25.0, "open_time": "2026-12-01 11:00:00"},
            {"ticket_id": "INC-105", "priority": "P1", "region": "Trung", "status": "In Progress",
             "predicted_ttr_hours": 20.0, "open_time": "2026-12-01 12:00:00"},
        ]
        ranked = backlog.sort_backlog(rows)
        self.assertEqual([r["position"] for r in ranked], [1, 2, 3, 4, 5])

        # Filter combined: Priority=P1, Region=Bắc, Status=In Progress, Query='inc-10'
        filtered = backlog.search_backlog(
            ranked,
            " inc-10 ",
            priorities=["P1"],
            regions=["Bắc"],
            statuses=["In Progress"],
        )
        self.assertEqual(len(filtered), 1)
        self.assertEqual(filtered[0]["ticket_id"], "INC-103")
        # Global position must remain 3 (not reset to 1)
        self.assertEqual(filtered[0]["position"], 3)

        # Multi-select P1 + Bắc without status restriction matches positions 1, 3, 4
        filtered_multi = backlog.search_backlog(
            ranked,
            "",
            priorities=["P1"],
            regions=["Bắc"],
        )
        self.assertEqual([r["ticket_id"] for r in filtered_multi], ["INC-101", "INC-103", "INC-204"])
        self.assertEqual([r["position"] for r in filtered_multi], [1, 3, 4])

    def test_multi_filter_in_app_preserves_position_column(self):
        """Interactive AppTest multi-filter displays filtered rows with original global position."""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
            tmp_db = Path(tmp_dir) / "filter_ui.db"
            init_db(tmp_db)
            rows = [
                ("INC-A1", "2026-12-01 08:00:00", "P1", "Bắc", "Open", 50.0),
                ("INC-B2", "2026-12-01 09:00:00", "P2", "Nam", "In Progress", 40.0),
                ("INC-A3", "2026-12-01 10:00:00", "P2", "Nam", "In Progress", 30.0),
            ]
            for tid, ot, prio, reg, st_val, ttr in rows:
                insert_new_incident(
                    {
                        "ticket_id": tid,
                        "open_time": ot,
                        "priority": prio,
                        "incident_type": "Mạng lõi",
                        "region": reg,
                        "network_layer": "Lõi",
                        "affected_customers_est_at_open": 100,
                        "team_backlog_at_open": 2,
                        "status": st_val,
                        "predicted_ttr_hours": ttr,
                    },
                    tmp_db,
                )

            with patch.dict("os.environ", {"N34_DB_PATH": str(tmp_db)}):
                app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
                app.multiselect(key="backlog_priority_live").select("P2")
                app.multiselect(key="backlog_region_live").select("Nam")
                app.multiselect(key="backlog_status_live").select("In Progress")
                app.text_input(key="backlog_search_live").set_value("A3").run()

            self.assertFalse(app.exception)
            table_html = next(
                (m.value for m in app.markdown if 'class="queue-table"' in m.value),
                "",
            )
            self.assertIn("INC-A3", table_html)
            self.assertNotIn("INC-B2", table_html)
            self.assertNotIn("INC-A1", table_html)
            # INC-A3 is globally rank 3, must display <td>3</td> even when 1 row visible
            self.assertIn('<tr class=""><td>3</td><td class="ticket-cell">INC-A3', table_html)
            gc.collect()

    def test_export_csv_and_excel_filtered_rows_vietnamese_utf8(self):
        """Verify CSV (UTF-8 BOM) & Excel exports match filtered rows, columns, and Vietnamese fonts."""
        rows = [
            {
                "ticket_id": "INC-VN-01",
                "priority": "P1",
                "region": "Bắc",
                "status": "Open",
                "predicted_ttr_hours": 32.5,
                "lower_hours": 18.88,
                "upper_hours": 46.12,
                "open_time": "2026-12-01 08:15:00",
            },
            {
                "ticket_id": "INC-VN-02",
                "priority": "P2",
                "region": "Đà Nẵng · Miền Trung",
                "status": "In Progress",
                "predicted_ttr_hours": 18.25,
                "lower_hours": 4.63,
                "upper_hours": 31.87,
                "open_time": "2026-12-01 09:30:00",
            },
        ]
        ranked = backlog.sort_backlog(rows)
        filtered = backlog.search_backlog(ranked, "02", priorities=["P2"], statuses=["In Progress"])
        self.assertEqual(len(filtered), 1)
        self.assertEqual(filtered[0]["position"], 2)

        # 1. Verify CSV with UTF-8-SIG BOM for Vietnamese Excel compatibility
        csv_bytes = backlog.backlog_csv(filtered)
        self.assertTrue(csv_bytes.startswith(b"\xef\xbb\xbf"), "CSV must start with UTF-8 BOM for Excel")
        csv_rows = list(csv.reader(csv_bytes.decode("utf-8-sig").splitlines()))
        self.assertEqual(len(csv_rows), 2)  # 1 header + 1 filtered row
        self.assertEqual(tuple(csv_rows[0]), backlog.EXPORT_HEADERS)
        self.assertEqual(csv_rows[1][0], "2")  # Global position preserved
        self.assertEqual(csv_rows[1][1], "INC-VN-02")
        self.assertEqual(csv_rows[1][3], "Đà Nẵng · Miền Trung")
        self.assertEqual(csv_rows[1][4], "Đang xử lý")

        # 2. Verify Excel (.xlsx)
        xlsx_bytes = backlog.backlog_excel(filtered)
        wb = load_workbook(BytesIO(xlsx_bytes))
        self.assertIn("Hàng đợi sự cố", wb.sheetnames)
        ws = wb["Hàng đợi sự cố"]
        excel_rows = list(ws.iter_rows(values_only=True))
        self.assertEqual(len(excel_rows), 2)
        self.assertEqual(tuple(excel_rows[0]), backlog.EXPORT_HEADERS)
        self.assertEqual(excel_rows[1][0], 2)
        self.assertEqual(excel_rows[1][1], "INC-VN-02")
        self.assertEqual(excel_rows[1][2], "P2")
        self.assertEqual(excel_rows[1][3], "Đà Nẵng · Miền Trung")
        self.assertEqual(excel_rows[1][4], "Đang xử lý")
        self.assertEqual(excel_rows[1][5], 18.25)
        self.assertEqual(excel_rows[1][6], 4.63)
        self.assertEqual(excel_rows[1][7], 31.87)
        self.assertEqual(excel_rows[1][8], "01/12/2026 09:30:00")


if __name__ == "__main__":
    unittest.main()
