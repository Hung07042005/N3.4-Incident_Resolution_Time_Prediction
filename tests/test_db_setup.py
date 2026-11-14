"""Run: python -m unittest discover -s tests -p test_db_setup.py -v"""

import csv
import io
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from pathlib import Path

from src import db_setup


class DatabaseSetupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.db = self.root / "nested" / "backlog.db"
        self.csv = self.root / "tickets.csv"

    @staticmethod
    def row(ticket_id="TEST-1", status="Open", **changes):
        row = {
            "ticket_id": ticket_id,
            "open_time": "2026-10-20 19:25:06",
            "priority": "P1",
            "incident_type": "Mạng lõi",
            "region": "Bắc",
            "network_layer": "Lõi",
            "affected_customers_est_at_open": "3",
            "team_backlog_at_open": "0",
            "status": status,
            "target_ttr_hours": "46.04",
            "predicted_ttr_hours": "999",
        }
        row.update(changes)
        return row

    def write_csv(self, rows):
        with self.csv.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)

    def seed(self):
        with redirect_stdout(io.StringIO()):
            return db_setup.seed_active_tickets(self.csv, self.db)

    def query(self, sql):
        with closing(sqlite3.connect(self.db)) as connection:
            return connection.execute(sql).fetchall()

    def test_init_is_repeatable_and_schema_has_required_constraints(self):
        db_setup.init_db(self.db)
        db_setup.init_db(self.db)
        columns = {row[1]: row for row in self.query("PRAGMA table_info(incidents)")}
        self.assertEqual(len(columns), 11)
        self.assertEqual(columns["ticket_id"][3], 1)  # NOT NULL
        self.assertEqual(columns["ticket_id"][5], 1)  # PRIMARY KEY
        self.assertEqual(columns["open_time"][2], "TIMESTAMP")
        self.assertEqual(columns["created_at"][4], "CURRENT_TIMESTAMP")

    def test_only_active_rows_are_seeded_without_target_or_forecast_leakage(self):
        self.write_csv([
            self.row(), self.row("TEST-2", "In Progress"),
            self.row("TEST-3", "Resolved"), self.row("TEST-4", "Closed"),
        ])
        stats = self.seed()
        self.assertEqual((stats["read"], stats["inserted"], stats["inactive"]), (4, 2, 2))
        rows = self.query("SELECT status, predicted_ttr_hours, created_at FROM incidents ORDER BY ticket_id")
        self.assertEqual([row[:2] for row in rows], [("Open", None), ("In Progress", None)])
        self.assertTrue(all(row[2] for row in rows))

    def test_seed_preserves_existing_status_prediction_and_creation_time(self):
        self.write_csv([self.row(), self.row()])
        first = self.seed()
        self.assertEqual((first["inserted"], first["duplicates"]), (1, 1))
        with closing(sqlite3.connect(self.db)) as connection:
            with connection:
                connection.execute("UPDATE incidents SET status='Resolved', predicted_ttr_hours=2.5")
        before = self.query("SELECT * FROM incidents")
        db_setup.init_db(self.db)
        again = self.seed()
        self.assertEqual((again["inserted"], again["duplicates"]), (0, 2))
        self.assertEqual(self.query("SELECT * FROM incidents"), before)

    def test_missing_status_fails_before_any_insert(self):
        row = self.row()
        row.pop("status")
        self.write_csv([row])
        db_setup.init_db(self.db)
        with self.assertRaisesRegex(ValueError, "missing columns: status"):
            self.seed()
        self.assertEqual(self.query("SELECT COUNT(*) FROM incidents"), [(0,)])

    def test_backlog_sql_and_repeat_seed(self):
        self.write_csv([
            self.row("DEMO-001"), self.row("DEMO-002", "In Progress"),
            self.row("DEMO-003"), self.row("DEMO-004", "Resolved"),
            self.row("DEMO-005", "Closed"), self.row("DEMO-001"),
        ])
        with redirect_stdout(io.StringIO()):
            first = db_setup.seed_active_tickets(self.csv, self.db)
            second = db_setup.seed_active_tickets(self.csv, self.db)
        self.assertEqual((first["read"], first["inserted"], first["inactive"], first["duplicates"]),
                         (6, 3, 2, 1))
        self.assertEqual((second["inserted"], second["duplicates"]), (0, 4))
        sql = (db_setup.REPO_ROOT / "sql" / "verify_backlog.sql").read_text(encoding="utf-8")
        statements = [part.strip() for part in sql.split(";") if part.strip()]
        with closing(sqlite3.connect(self.db)) as connection:
            rows = connection.execute(statements[0]).fetchall()
            self.assertEqual([row[0] for row in rows], ["DEMO-001", "DEMO-002", "DEMO-003"])
            self.assertEqual(connection.execute(statements[1]).fetchall(), [])
            self.assertEqual(connection.execute(statements[2]).fetchall(), [("ok",)])

    def test_all_closed_is_reported_without_converting_status(self):
        self.write_csv([self.row(status="Closed")])
        self.assertEqual(self.seed()["inactive"], 1)
        self.assertEqual(self.query("SELECT COUNT(*) FROM incidents"), [(0,)])

    def test_snapshot_boundaries_invalid_history_and_repeat_seed(self):
        def history(ticket, opened, resolved):
            row = self.row(ticket, open_time=opened)
            row.pop("status")
            row["resolved_at"] = resolved
            return row
        self.write_csv([
            history("AT-OPEN", "2026-10-23 00:00:00", "2026-10-24 00:00:00"),
            history("AT-CLOSE", "2026-10-22 00:00:00", "2026-10-23 00:00:00"),
            history("FUTURE", "2026-10-24 00:00:00", ""),
            history("UNRESOLVED", "2026-10-22 00:00:00", ""),
            history("INVALID", "2026-10-22 00:00:00", "bad date"),
            history("REVERSED", "2026-10-22 00:00:00", "2026-10-21 00:00:00"),
        ])
        with redirect_stdout(io.StringIO()):
            first = db_setup.seed_active_tickets(self.csv, self.db, as_of="2026-10-23 00:00:00")
            second = db_setup.seed_active_tickets(self.csv, self.db, as_of="2026-10-23 00:00:00")
        self.assertEqual((first["inserted"], first["inactive"], first["future"], first["invalid"]), (2, 1, 1, 2))
        self.assertEqual((second["inserted"], second["duplicates"]), (0, 2))
        with self.assertRaisesRegex(ValueError, "separate database"):
            db_setup.seed_active_tickets(self.csv, self.db, as_of="2026-10-24 00:00:00")
        self.assertEqual(self.query("SELECT ticket_id, status FROM incidents ORDER BY ticket_id"),
                         [("AT-OPEN", "Open"), ("UNRESOLVED", "Open")])

    def test_snapshot_rejects_bad_cutoff_and_explicit_current_status(self):
        self.write_csv([self.row()])
        with self.assertRaisesRegex(ValueError, "as_of must"):
            db_setup.seed_active_tickets(self.csv, self.db, as_of="bad")
        with self.assertRaisesRegex(ValueError, "without status"):
            db_setup.seed_active_tickets(self.csv, self.db, as_of="2026-10-23 00:00:00")

    def test_invalid_required_dates_domains_and_integer_values_are_skipped(self):
        cases = [
            {"ticket_id": " "}, {"open_time": ""}, {"priority": ""}, {"status": ""},
            {"open_time": "2026-02-30 10:00:00"}, {"priority": "P5"}, {"status": "open"},
            {"affected_customers_est_at_open": "-1"}, {"team_backlog_at_open": "3.5"},
            {"team_backlog_at_open": str(2**63)},
        ]
        self.write_csv([self.row(**case) for case in cases] + [self.row("VALID")])
        stats = self.seed()
        self.assertEqual((stats["invalid"], stats["inserted"], stats["skipped"]), (10, 1, 10))
        self.assertEqual(self.query("SELECT ticket_id FROM incidents"), [("VALID",)])

    def test_missing_optional_fields_become_null(self):
        self.write_csv([{name: self.row()[name] for name in db_setup.REQUIRED_FIELDS}])
        self.assertEqual(self.seed()["inserted"], 1)
        self.assertEqual(self.query("SELECT incident_type, team_backlog_at_open FROM incidents"), [(None, None)])

    def test_parameterized_sql_preserves_literal_ticket_id(self):
        ticket = "X'); DROP TABLE incidents; --"
        self.write_csv([self.row(ticket)])
        self.assertEqual(self.seed()["inserted"], 1)
        self.assertEqual(self.query("SELECT ticket_id FROM incidents"), [(ticket,)])

    def test_database_constraints_reject_direct_invalid_inserts(self):
        db_setup.init_db(self.db)
        for changes in ({"priority": "P5"}, {"status": "Closed"}, {"ticket_id": None},
                        {"open_time": None}, {"status": None}, {"priority": None},
                        {"team_backlog_at_open": -1}):
            with self.subTest(changes=changes):
                row = {"ticket_id": "DIRECT", "open_time": "2026-10-20 19:25:06",
                       "priority": "P1", "status": "Open", "team_backlog_at_open": 0}
                row.update(changes)
                with closing(sqlite3.connect(self.db)) as connection:
                    with self.assertRaises(sqlite3.IntegrityError), connection:
                        connection.execute(
                            "INSERT INTO incidents (ticket_id, open_time, priority, status, team_backlog_at_open) "
                            "VALUES (?, ?, ?, ?, ?)", tuple(row.values()),
                        )

    def test_unexpected_database_error_rolls_back_entire_seed(self):
        db_setup.init_db(self.db)
        with closing(sqlite3.connect(self.db)) as connection:
            with connection:
                connection.execute("""
                    CREATE TRIGGER fail_second BEFORE INSERT ON incidents
                    WHEN NEW.ticket_id = 'FAIL'
                    BEGIN SELECT RAISE(ABORT, 'test failure'); END
                """)
        self.write_csv([self.row("FIRST"), self.row("FAIL")])
        with self.assertRaises(sqlite3.IntegrityError):
            self.seed()
        self.assertEqual(self.query("SELECT COUNT(*) FROM incidents"), [(0,)])

    def test_duplicate_headers_and_malformed_rows(self):
        self.csv.write_text("ticket_id,ticket_id,open_time,priority,status\nA,A,x,P1,Open\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "duplicate headers"):
            self.seed()
        self.csv.write_text("ticket_id,open_time,priority,status\nA,x,P1\nB,x,P1,Open,extra\n", encoding="utf-8")
        self.assertEqual(self.seed()["invalid_reasons"], {"malformed_row": 2})

    def test_paths_do_not_depend_on_working_directory(self):
        previous = Path.cwd()
        try:
            os.chdir(self.root)
            self.assertEqual(db_setup._repo_path(None, db_setup.DEFAULT_DB_PATH), db_setup.DEFAULT_DB_PATH)
            self.assertEqual(db_setup._repo_path("data/example.db", db_setup.DEFAULT_DB_PATH),
                             db_setup.REPO_ROOT / "data" / "example.db")
        finally:
            os.chdir(previous)


if __name__ == "__main__":
    unittest.main()
