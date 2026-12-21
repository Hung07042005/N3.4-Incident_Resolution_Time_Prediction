"""Unit tests using an isolated temporary SQLite DB.

Migration cases call db_setup against temporary files only.
"""
import sqlite3
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from db_manager import (
    get_active_incidents,
    get_resolved_incidents,
    insert_new_incident,
    update_incident_prediction,
    update_incidents_batch,
    update_incident_status,
)
from db_setup import SCHEMA_VERSION, init_db
SCHEMA = '''
CREATE TABLE incidents (
 ticket_id TEXT PRIMARY KEY NOT NULL,
 open_time TIMESTAMP NOT NULL,
 priority TEXT CHECK (priority IS NULL OR priority IN ('P1','P2','P3','P4')),
 incident_type TEXT,
 region TEXT,
 network_layer TEXT,
 affected_customers_est_at_open INTEGER,
 team_backlog_at_open INTEGER,
 status TEXT NOT NULL DEFAULT 'Open' CHECK (status IN ('Open','In Progress','Resolved')),
 predicted_ttr_hours REAL,
 created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
 resolved_at TEXT,
 actual_ttr_hours REAL,
 assigned_team TEXT
);
'''
LEGACY_SCHEMA = '''
CREATE TABLE incidents (
 ticket_id TEXT PRIMARY KEY NOT NULL,
 open_time TIMESTAMP NOT NULL,
 priority TEXT CHECK (priority IS NULL OR priority IN ('P1','P2','P3','P4')),
 incident_type TEXT,
 region TEXT,
 network_layer TEXT,
 affected_customers_est_at_open INTEGER,
 team_backlog_at_open INTEGER,
 status TEXT NOT NULL DEFAULT 'Open' CHECK (status IN ('Open','In Progress','Resolved')),
 predicted_ttr_hours REAL,
 created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
'''


class DBManagerTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        self.db = Path(self.tempdir.name) / 'itsm_backlog.db'
        with sqlite3.connect(self.db) as conn:
            conn.executescript(SCHEMA)

    def tearDown(self):
        self.tempdir.cleanup()

    def ticket(self, ticket_id='INC100', **overrides):
        value = dict(ticket_id=ticket_id, open_time='2026-10-20 10:00:00',
                     priority='P2', incident_type='Mạng lõi', region='Bắc',
                     network_layer='Lõi', affected_customers_est_at_open=3,
                     team_backlog_at_open=8, predicted_ttr_hours=12.5)
        value.update(overrides)
        return value

    def read_ticket(self, ticket_id='INC100'):
        """Read a persisted ticket, including resolved incidents."""
        with closing(sqlite3.connect(self.db)) as conn:
            conn.row_factory = sqlite3.Row

            row = conn.execute(
                "SELECT * FROM incidents WHERE ticket_id = ?",
                (ticket_id,),
            ).fetchone()

            return dict(row) if row is not None else None


    def test_insert_defaults_open_and_preserves_prediction(self):
        insert_new_incident(self.ticket(), self.db)
        rows = get_active_incidents(self.db)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['status'], 'Open')
        self.assertEqual(rows[0]['predicted_ttr_hours'], 12.5)
        self.assertIsNotNone(rows[0]['created_at'])

    def test_prediction_can_be_null(self):
        insert_new_incident(self.ticket(predicted_ttr_hours=None), self.db)
        self.assertIsNone(get_active_incidents(self.db)[0]['predicted_ttr_hours'])

    def test_duplicate_ticket_id_rejected(self):
        insert_new_incident(self.ticket(), self.db)
        with self.assertRaises(sqlite3.IntegrityError):
            insert_new_incident(self.ticket(), self.db)

    def test_invalid_status_rejected(self):
        with self.assertRaises(ValueError):
            insert_new_incident(self.ticket(status='Closed'), self.db)

    def test_missing_ticket_id_rejected(self):
        with self.assertRaises(ValueError):
            insert_new_incident({'open_time': '2026-10-20 10:00:00'}, self.db)

    def test_invalid_priority_rejected(self):
        with self.assertRaises(ValueError):
            insert_new_incident(self.ticket(priority='P5'), self.db)

    def test_active_only_and_chronological(self):
        insert_new_incident(self.ticket('INC200', open_time='2026-10-22 10:00:00'), self.db)
        insert_new_incident(self.ticket('INC100', open_time='2026-10-20 10:00:00', status='In Progress'), self.db)
        insert_new_incident(self.ticket('INC300', open_time='2026-10-19 10:00:00', status='Resolved'), self.db)
        self.assertEqual([x['ticket_id'] for x in get_active_incidents(self.db)], ['INC100', 'INC200'])

    def test_negative_prediction_rejected(self):
        with self.assertRaises(ValueError):
            insert_new_incident(self.ticket(predicted_ttr_hours=-2), self.db)

    def test_negative_backlog_rejected(self):
        with self.assertRaises(ValueError):
            insert_new_incident(self.ticket(team_backlog_at_open=-1), self.db)


    def test_update_missing_prediction_open(self):
        insert_new_incident(
            self.ticket(predicted_ttr_hours=None),
            self.db,
        )

        updated = update_incident_prediction(
            'INC100', 25.5, self.db
        )

        self.assertTrue(updated)
        self.assertEqual(
            get_active_incidents(self.db)[0]['predicted_ttr_hours'],
            25.5,
        )

    def test_update_missing_prediction_in_progress(self):
        insert_new_incident(
            self.ticket(
                status='In Progress',
                predicted_ttr_hours=None,
            ),
            self.db,
        )

        self.assertTrue(
            update_incident_prediction('INC100', 18.0, self.db)
        )

        self.assertEqual(
            get_active_incidents(self.db)[0]['predicted_ttr_hours'],
            18.0,
        )

    def test_existing_prediction_not_overwritten(self):
        insert_new_incident(self.ticket(), self.db)

        self.assertFalse(
            update_incident_prediction('INC100', 99.0, self.db)
        )

        self.assertEqual(
            get_active_incidents(self.db)[0]['predicted_ttr_hours'],
            12.5,
        )

    def test_resolved_prediction_not_updated(self):
        insert_new_incident(
            self.ticket(
                status='Resolved',
                predicted_ttr_hours=None,
            ),
            self.db,
        )

        self.assertFalse(
            update_incident_prediction('INC100', 20.0, self.db)
        )

        with sqlite3.connect(self.db) as conn:
            value = conn.execute(
                "SELECT predicted_ttr_hours FROM incidents "
                "WHERE ticket_id = ?",
                ('INC100',),
            ).fetchone()[0]

        self.assertIsNone(value)

    def test_update_prediction_unknown_ticket(self):
        self.assertFalse(
            update_incident_prediction('INC-NOT-FOUND', 10.0, self.db)
        )

    def test_update_invalid_prediction_rejected(self):
        insert_new_incident(
            self.ticket(predicted_ttr_hours=None),
            self.db,
        )

        invalid_values = [
            -1,
            float('nan'),
            float('inf'),
            float('-inf'),
            True,
            None,
            '12.5',
        ]

        for value in invalid_values:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    update_incident_prediction(
                        'INC100', value, self.db
                    )

        self.assertIsNone(
            get_active_incidents(self.db)[0]['predicted_ttr_hours']
        )

    def test_update_invalid_ticket_id_rejected(self):
        for ticket_id in ('', '   ', None, 123):
            with self.subTest(ticket_id=ticket_id):
                with self.assertRaises(ValueError):
                    update_incident_prediction(
                        ticket_id, 10.0, self.db
                    )

    def test_update_prediction_missing_database(self):
        missing_db = Path(self.tempdir.name) / 'missing.db'

        with self.assertRaises(FileNotFoundError):
            update_incident_prediction(
                'INC100', 10.0, missing_db
            )

        self.assertFalse(missing_db.exists())

    def test_update_zero_prediction_allowed(self):
        insert_new_incident(
            self.ticket(predicted_ttr_hours=None),
            self.db,
        )

        self.assertTrue(
            update_incident_prediction('INC100', 0.0, self.db)
        )

        self.assertEqual(
            get_active_incidents(self.db)[0]['predicted_ttr_hours'],
            0.0,
        )

    # TASK-1: Incident status update tests.

    def test_status_open_to_in_progress(self):
        insert_new_incident(
            self.ticket(status='Open'),
            self.db,
        )

        self.assertTrue(
            update_incident_status(
                'INC100', 'In Progress', self.db
            )
        )

        self.assertEqual(
            self.read_ticket()['status'],
            'In Progress',
        )

        self.assertEqual(
            len(get_active_incidents(self.db)),
            1,
        )

    def test_status_open_to_resolved(self):
        insert_new_incident(
            self.ticket(status='Open'),
            self.db,
        )

        self.assertTrue(
            update_incident_status(
                'INC100', 'Resolved', self.db
            )
        )

        self.assertEqual(
            self.read_ticket()['status'],
            'Resolved',
        )

        self.assertEqual(
            get_active_incidents(self.db),
            [],
        )

    def test_status_in_progress_to_open(self):
        insert_new_incident(
            self.ticket(status='In Progress'),
            self.db,
        )

        self.assertTrue(
            update_incident_status(
                'INC100', 'Open', self.db
            )
        )

        self.assertEqual(
            self.read_ticket()['status'],
            'Open',
        )

        self.assertEqual(
            len(get_active_incidents(self.db)),
            1,
        )

    def test_status_in_progress_to_resolved(self):
        insert_new_incident(
            self.ticket(status='In Progress'),
            self.db,
        )

        self.assertTrue(
            update_incident_status(
                'INC100', 'Resolved', self.db
            )
        )

        self.assertEqual(
            self.read_ticket()['status'],
            'Resolved',
        )

        self.assertEqual(
            get_active_incidents(self.db),
            [],
        )

    def test_status_resolved_to_open(self):
        insert_new_incident(
            self.ticket(status='Resolved'),
            self.db,
        )

        self.assertEqual(
            get_active_incidents(self.db),
            [],
        )

        self.assertTrue(
            update_incident_status(
                'INC100', 'Open', self.db
            )
        )

        rows = get_active_incidents(self.db)

        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['ticket_id'], 'INC100')
        self.assertEqual(rows[0]['status'], 'Open')
        self.assertEqual(
            rows[0]['predicted_ttr_hours'],
            12.5,
        )

    def test_status_resolved_to_in_progress(self):
        insert_new_incident(
            self.ticket(status='Resolved'),
            self.db,
        )

        self.assertTrue(
            update_incident_status(
                'INC100', 'In Progress', self.db
            )
        )

        rows = get_active_incidents(self.db)

        self.assertEqual(len(rows), 1)
        self.assertEqual(
            rows[0]['status'],
            'In Progress',
        )

        self.assertEqual(
            rows[0]['predicted_ttr_hours'],
            12.5,
        )

    def test_status_same_value_succeeds(self):
        statuses = [
            'Open',
            'In Progress',
            'Resolved',
        ]

        for index, status in enumerate(statuses):
            with self.subTest(status=status):
                ticket_id = f'INC-SAME-{index}'

                insert_new_incident(
                    self.ticket(
                        ticket_id,
                        status=status,
                    ),
                    self.db,
                )

                before = self.read_ticket(ticket_id)

                self.assertTrue(
                    update_incident_status(
                        ticket_id,
                        status,
                        self.db,
                    )
                )

                self.assertEqual(
                    self.read_ticket(ticket_id),
                    before,
                )

    def test_status_unknown_ticket_returns_false(self):
        insert_new_incident(
            self.ticket(),
            self.db,
        )

        before = self.read_ticket()

        self.assertFalse(
            update_incident_status(
                'INC-NOT-FOUND',
                'Resolved',
                self.db,
            )
        )

        self.assertIsNone(
            self.read_ticket('INC-NOT-FOUND')
        )

        self.assertEqual(
            self.read_ticket(),
            before,
        )

    def test_status_invalid_ticket_id_rejected(self):
        insert_new_incident(
            self.ticket(),
            self.db,
        )

        before = self.read_ticket()

        invalid_ids = [
            '',
            '   ',
            None,
            123,
            True,
            [],
            {},
        ]

        for ticket_id in invalid_ids:
            with self.subTest(ticket_id=ticket_id):
                with self.assertRaises(ValueError):
                    update_incident_status(
                        ticket_id,
                        'Resolved',
                        self.db,
                    )

        self.assertEqual(
            self.read_ticket(),
            before,
        )

    def test_status_invalid_value_rejected(self):
        insert_new_incident(
            self.ticket(),
            self.db,
        )

        before = self.read_ticket()

        invalid_statuses = [
            '',
            '   ',
            'Closed',
            'resolved',
            'OPEN',
            'Open ',
            None,
            123,
            True,
            [],
            {},
        ]

        for status in invalid_statuses:
            with self.subTest(status=status):
                with self.assertRaises(ValueError):
                    update_incident_status(
                        'INC100',
                        status,
                        self.db,
                    )

        self.assertEqual(
            self.read_ticket(),
            before,
        )

    def test_status_missing_database_not_created(self):
        missing_db = (
            Path(self.tempdir.name) / 'missing_status.db'
        )

        with self.assertRaises(FileNotFoundError):
            update_incident_status(
                'INC100',
                'Resolved',
                missing_db,
            )

        self.assertFalse(missing_db.exists())

    def test_status_preserves_all_other_fields(self):
        insert_new_incident(
            self.ticket(
                status='Open',
                predicted_ttr_hours=45.75,
            ),
            self.db,
        )

        before = self.read_ticket()

        self.assertTrue(
            update_incident_status(
                'INC100',
                'Resolved',
                self.db,
            )
        )

        after = self.read_ticket()

        expected = dict(before)
        expected['status'] = 'Resolved'
        expected['resolved_at'] = after['resolved_at']
        expected['actual_ttr_hours'] = after['actual_ttr_hours']

        self.assertEqual(after, expected)
        self.assertIsNotNone(after['resolved_at'])
        self.assertIsNotNone(after['actual_ttr_hours'])

    def test_status_preserves_null_prediction(self):
        insert_new_incident(
            self.ticket(
                status='Open',
                predicted_ttr_hours=None,
            ),
            self.db,
        )

        self.assertTrue(
            update_incident_status(
                'INC100',
                'In Progress',
                self.db,
            )
        )

        self.assertIsNone(
            self.read_ticket()['predicted_ttr_hours']
        )

        self.assertTrue(
            update_incident_status(
                'INC100',
                'Resolved',
                self.db,
            )
        )

        self.assertIsNone(
            self.read_ticket()['predicted_ttr_hours']
        )

    def test_status_does_not_modify_other_tickets(self):
        insert_new_incident(
            self.ticket('INC100'),
            self.db,
        )

        insert_new_incident(
            self.ticket(
                'INC200',
                status='In Progress',
                predicted_ttr_hours=30.0,
            ),
            self.db,
        )

        other_before = self.read_ticket('INC200')

        self.assertTrue(
            update_incident_status(
                'INC100',
                'Resolved',
                self.db,
            )
        )

        self.assertEqual(
            self.read_ticket('INC200'),
            other_before,
        )

        self.assertEqual(
            self.read_ticket('INC100')['status'],
            'Resolved',
        )

    def test_status_sql_injection_ticket_id_is_safe(self):
        insert_new_incident(
            self.ticket('INC100'),
            self.db,
        )

        insert_new_incident(
            self.ticket('INC200'),
            self.db,
        )

        before = {
            ticket_id: self.read_ticket(ticket_id)
            for ticket_id in ('INC100', 'INC200')
        }

        suspicious_id = "INC100' OR '1'='1"

        self.assertFalse(
            update_incident_status(
                suspicious_id,
                'Resolved',
                self.db,
            )
        )

        for ticket_id in ('INC100', 'INC200'):
            self.assertEqual(
                self.read_ticket(ticket_id),
                before[ticket_id],
            )

        self.assertEqual(
            len(get_active_incidents(self.db)),
            2,
        )

    def test_status_sql_injection_status_rejected(self):
        insert_new_incident(
            self.ticket(),
            self.db,
        )

        before = self.read_ticket()

        suspicious_status = (
            "Resolved', predicted_ttr_hours = 0 --"
        )

        with self.assertRaises(ValueError):
            update_incident_status(
                'INC100',
                suspicious_status,
                self.db,
            )

        self.assertEqual(
            self.read_ticket(),
            before,
        )

    def test_status_ticket_id_whitespace_normalized(self):
        insert_new_incident(
            self.ticket(),
            self.db,
        )

        self.assertTrue(
            update_incident_status(
                '  INC100  ',
                'In Progress',
                self.db,
            )
        )

        self.assertEqual(
            self.read_ticket()['status'],
            'In Progress',
        )

        self.assertEqual(
            self.read_ticket()['ticket_id'],
            'INC100',
        )

    def test_status_all_resolved_backlog_empty(self):
        ticket_ids = [
            'INC100',
            'INC200',
            'INC300',
        ]

        for ticket_id in ticket_ids:
            insert_new_incident(
                self.ticket(ticket_id),
                self.db,
            )

        self.assertEqual(
            len(get_active_incidents(self.db)),
            3,
        )

        for ticket_id in ticket_ids:
            self.assertTrue(
                update_incident_status(
                    ticket_id,
                    'Resolved',
                    self.db,
                )
            )

        self.assertEqual(
            get_active_incidents(self.db),
            [],
        )

        with closing(sqlite3.connect(self.db)) as conn:
            total = conn.execute(
                "SELECT COUNT(*) FROM incidents"
            ).fetchone()[0]

            resolved = conn.execute(
                "SELECT COUNT(*) FROM incidents "
                "WHERE status = 'Resolved'"
            ).fetchone()[0]

        self.assertEqual(total, 3)
        self.assertEqual(resolved, 3)




    def _legacy_db(self, name, *, extra_sql=''):
        path = Path(self.tempdir.name) / name
        with sqlite3.connect(path) as conn:
            conn.executescript(LEGACY_SCHEMA)
            if extra_sql:
                conn.executescript(extra_sql)
            conn.execute(
                "INSERT INTO incidents ("
                "ticket_id, open_time, priority, incident_type, region, "
                "network_layer, affected_customers_est_at_open, "
                "team_backlog_at_open, status, predicted_ttr_hours"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    'INC100', '2026-10-20 10:00:00', 'P2', 'Mạng lõi', 'Bắc',
                    'Lõi', 3, 8, 'Open', 12.5,
                ),
            )
        return path

    def _versions(self, path):
        with sqlite3.connect(path) as conn:
            return conn.execute(
                "SELECT version, name FROM schema_migrations ORDER BY version"
            ).fetchall()

    def _read_path(self, path, ticket_id='INC100'):
        with closing(sqlite3.connect(path)) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                'SELECT * FROM incidents WHERE ticket_id = ?',
                (ticket_id,),
            ).fetchone()
            return dict(row) if row is not None else None

    def _count(self, path):
        with sqlite3.connect(path) as conn:
            return conn.execute('SELECT COUNT(*) FROM incidents').fetchone()[0]

    def test_migrate_legacy_preserves_rows_and_is_idempotent(self):
        legacy = self._legacy_db('legacy.db')
        self.assertEqual(init_db(legacy), legacy)
        row = self._read_path(legacy)
        self.assertEqual(row['ticket_id'], 'INC100')
        self.assertEqual(row['open_time'], '2026-10-20 10:00:00')
        self.assertEqual(row['priority'], 'P2')
        self.assertEqual(row['status'], 'Open')
        self.assertEqual(row['predicted_ttr_hours'], 12.5)
        self.assertIsNone(row['resolved_at'])
        self.assertIsNone(row['actual_ttr_hours'])
        self.assertIsNone(row['assigned_team'])
        self.assertEqual(
            self._versions(legacy),
            [(1, 'baseline_incidents'), (2, 'resolution_fields')],
        )
        self.assertEqual(self._versions(legacy)[-1][0], SCHEMA_VERSION)

        init_db(legacy)
        self.assertEqual(self._count(legacy), 1)
        self.assertEqual(len(self._versions(legacy)), 2)
        self.assertEqual(self._read_path(legacy)['predicted_ttr_hours'], 12.5)

    def test_migrate_partial_columns(self):
        legacy = self._legacy_db(
            'partial.db',
            extra_sql='ALTER TABLE incidents ADD COLUMN resolved_at TEXT',
        )
        init_db(legacy)
        row = self._read_path(legacy)
        self.assertEqual(row['status'], 'Open')
        self.assertEqual(row['predicted_ttr_hours'], 12.5)
        self.assertIsNone(row['resolved_at'])
        self.assertIsNone(row['actual_ttr_hours'])
        self.assertIsNone(row['assigned_team'])
        self.assertEqual(self._versions(legacy)[-1][0], SCHEMA_VERSION)

    def test_init_db_fresh_records_current_version(self):
        fresh = Path(self.tempdir.name) / 'fresh.db'
        init_db(fresh)
        with sqlite3.connect(fresh) as conn:
            columns = [row[1] for row in conn.execute('PRAGMA table_info(incidents)')]
            count = conn.execute('SELECT COUNT(*) FROM incidents').fetchone()[0]
        self.assertEqual(
            columns[-3:],
            ['resolved_at', 'actual_ttr_hours', 'assigned_team'],
        )
        self.assertEqual(count, 0)
        self.assertEqual(self._versions(fresh)[-1][0], SCHEMA_VERSION)

    def test_resolve_computes_actual_ttr_hours(self):
        insert_new_incident(self.ticket(), self.db)
        self.assertTrue(
            update_incident_status(
                'INC100',
                'Resolved',
                self.db,
                resolved_at='2026-10-20 11:30:00',
                assigned_team='  Core-Net  ',
            )
        )
        row = self.read_ticket()
        self.assertEqual(row['status'], 'Resolved')
        self.assertEqual(row['resolved_at'], '2026-10-20 11:30:00')
        self.assertEqual(row['actual_ttr_hours'], 1.5)
        self.assertEqual(row['assigned_team'], 'Core-Net')
        self.assertEqual(row['predicted_ttr_hours'], 12.5)
        self.assertEqual(get_active_incidents(self.db), [])
        self.assertEqual(
            [item['ticket_id'] for item in get_resolved_incidents(self.db)],
            ['INC100'],
        )

    def test_resolve_equal_timestamp_is_zero_hours(self):
        insert_new_incident(self.ticket(), self.db)
        self.assertTrue(
            update_incident_status(
                'INC100',
                'Resolved',
                self.db,
                resolved_at='2026-10-20 10:00:00',
            )
        )
        self.assertEqual(self.read_ticket()['actual_ttr_hours'], 0.0)

    def test_resolve_one_second_rounds_to_four_decimals(self):
        insert_new_incident(self.ticket(), self.db)
        self.assertTrue(
            update_incident_status(
                'INC100',
                'Resolved',
                self.db,
                resolved_at='2026-10-20 10:00:01',
            )
        )
        self.assertEqual(self.read_ticket()['actual_ttr_hours'], 0.0003)

    def test_resolve_before_open_leaves_row_unchanged(self):
        insert_new_incident(self.ticket(), self.db)
        before = self.read_ticket()
        with self.assertRaises(ValueError):
            update_incident_status(
                'INC100',
                'Resolved',
                self.db,
                resolved_at='2026-10-20 09:59:59',
            )
        self.assertEqual(self.read_ticket(), before)

    def test_resolve_without_timestamp_uses_current_time(self):
        insert_new_incident(self.ticket(), self.db)
        self.assertTrue(update_incident_status('INC100', 'Resolved', self.db))
        row = self.read_ticket()
        self.assertEqual(row['status'], 'Resolved')
        self.assertIsNotNone(row['resolved_at'])
        self.assertIsNotNone(row['actual_ttr_hours'])
        opened = datetime.fromisoformat(row['open_time'])
        resolved = datetime.fromisoformat(row['resolved_at'])
        self.assertLessEqual(abs((datetime.now() - resolved).total_seconds()), 5)
        self.assertEqual(
            row['actual_ttr_hours'],
            round((resolved - opened).total_seconds() / 3600, 4),
        )
        self.assertEqual(
            [item['ticket_id'] for item in get_resolved_incidents(self.db)],
            ['INC100'],
        )

    def test_repeated_resolve_does_not_replace_resolution_time(self):
        insert_new_incident(self.ticket(), self.db)
        update_incident_status(
            'INC100',
            'Resolved',
            self.db,
            resolved_at='2026-10-20 11:30:00',
        )
        before = self.read_ticket()
        self.assertTrue(
            update_incident_status(
                'INC100',
                'Resolved',
                self.db,
                resolved_at='2026-10-20 12:00:00',
            )
        )
        after = self.read_ticket()
        self.assertEqual(after['resolved_at'], before['resolved_at'])
        self.assertEqual(after['actual_ttr_hours'], before['actual_ttr_hours'])

    def test_resolved_at_rejected_unless_closing(self):
        insert_new_incident(self.ticket(), self.db)
        before = self.read_ticket()
        with self.assertRaises(ValueError):
            update_incident_status(
                'INC100',
                'In Progress',
                self.db,
                resolved_at='2026-10-20 11:00:00',
            )
        self.assertEqual(self.read_ticket(), before)

    def test_reopen_keeps_resolution_timestamp(self):
        insert_new_incident(self.ticket(), self.db)
        update_incident_status(
            'INC100',
            'Resolved',
            self.db,
            resolved_at='2026-10-20 12:00:00',
        )
        self.assertTrue(update_incident_status('INC100', 'Open', self.db))
        row = self.read_ticket()
        self.assertEqual(row['status'], 'Open')
        self.assertEqual(row['resolved_at'], '2026-10-20 12:00:00')
        self.assertEqual(row['actual_ttr_hours'], 2.0)
        self.assertEqual(get_resolved_incidents(self.db), [])
        self.assertEqual(
            [item['ticket_id'] for item in get_active_incidents(self.db)],
            ['INC100'],
        )

    def test_get_resolved_orders_latest_first_and_nulls_last(self):
        insert_new_incident(self.ticket('INC_EARLY', open_time='2026-10-20 08:00:00'), self.db)
        insert_new_incident(self.ticket('INC_LATE', open_time='2026-10-20 09:00:00'), self.db)
        insert_new_incident(
            self.ticket(
                'INC_NULL',
                open_time='2026-10-20 07:00:00',
                status='Resolved',
            ),
            self.db,
        )
        insert_new_incident(self.ticket('INC_OPEN', open_time='2026-10-20 06:00:00'), self.db)
        update_incident_status(
            'INC_EARLY', 'Resolved', self.db, resolved_at='2026-10-20 10:00:00',
        )
        update_incident_status(
            'INC_LATE', 'Resolved', self.db, resolved_at='2026-10-20 12:00:00',
        )
        self.assertEqual(
            [item['ticket_id'] for item in get_resolved_incidents(self.db)],
            ['INC_LATE', 'INC_EARLY', 'INC_NULL'],
        )

    def test_assigned_team_updates_without_closing(self):
        insert_new_incident(self.ticket(), self.db)
        self.assertTrue(
            update_incident_status(
                'INC100',
                'In Progress',
                self.db,
                assigned_team='  Access  ',
            )
        )
        row = self.read_ticket()
        self.assertEqual(row['status'], 'In Progress')
        self.assertEqual(row['assigned_team'], 'Access')
        self.assertIsNone(row['resolved_at'])
        with self.assertRaises(ValueError):
            update_incident_status(
                'INC100',
                'In Progress',
                self.db,
                assigned_team='   ',
            )
        self.assertEqual(self.read_ticket()['assigned_team'], 'Access')

    def test_batch_assigns_team_to_active_incidents(self):
        insert_new_incident(self.ticket('INC100'), self.db)
        insert_new_incident(self.ticket('INC200', status='In Progress'), self.db)

        updated = update_incidents_batch(
            ['INC100', 'INC200'],
            self.db,
            assigned_team='  Đội Mạng lõi  ',
        )

        self.assertEqual(updated, 2)
        self.assertEqual(self.read_ticket('INC100')['assigned_team'], 'Đội Mạng lõi')
        self.assertEqual(self.read_ticket('INC200')['assigned_team'], 'Đội Mạng lõi')
        self.assertEqual(self.read_ticket('INC100')['status'], 'Open')
        self.assertEqual(self.read_ticket('INC200')['status'], 'In Progress')

    def test_batch_moves_open_incidents_to_in_progress(self):
        insert_new_incident(self.ticket('INC100'), self.db)
        insert_new_incident(self.ticket('INC200'), self.db)

        updated = update_incidents_batch(
            ['INC100', 'INC200'],
            self.db,
            new_status='In Progress',
        )

        self.assertEqual(updated, 2)
        self.assertEqual(self.read_ticket('INC100')['status'], 'In Progress')
        self.assertEqual(self.read_ticket('INC200')['status'], 'In Progress')

    def test_batch_rejects_ineligible_ticket_without_partial_update(self):
        insert_new_incident(self.ticket('INC100'), self.db)
        insert_new_incident(self.ticket('INC200', status='In Progress'), self.db)

        with self.assertRaisesRegex(ValueError, 'only Open incidents'):
            update_incidents_batch(
                ['INC100', 'INC200'],
                self.db,
                new_status='In Progress',
            )

        self.assertEqual(self.read_ticket('INC100')['status'], 'Open')
        self.assertEqual(self.read_ticket('INC200')['status'], 'In Progress')

    def test_batch_rejects_invalid_team_and_missing_ticket(self):
        insert_new_incident(self.ticket('INC100'), self.db)

        with self.assertRaisesRegex(ValueError, 'allowed teams'):
            update_incidents_batch(
                ['INC100'],
                self.db,
                assigned_team='Unknown team',
            )
        with self.assertRaisesRegex(ValueError, 'not found'):
            update_incidents_batch(
                ['INC100', 'MISSING'],
                self.db,
                assigned_team='Đội Truy nhập',
            )

        self.assertIsNone(self.read_ticket('INC100')['assigned_team'])

    def test_concurrent_batches_wait_for_sqlite_write_lock(self):
        insert_new_incident(self.ticket('INC100'), self.db)
        insert_new_incident(self.ticket('INC200'), self.db)

        with ThreadPoolExecutor(max_workers=4) as executor:
            results = list(executor.map(
                lambda _: update_incidents_batch(
                    ['INC100', 'INC200'],
                    self.db,
                    assigned_team='Đội Truyền dẫn',
                ),
                range(4),
            ))

        self.assertEqual(results, [2, 2, 2, 2])
        self.assertEqual(self.read_ticket('INC100')['assigned_team'], 'Đội Truyền dẫn')
        self.assertEqual(self.read_ticket('INC200')['assigned_team'], 'Đội Truyền dẫn')

    def test_status_update_migrates_legacy_database(self):
        legacy = self._legacy_db('legacy_status.db')
        self.assertTrue(
            update_incident_status(
                'INC100',
                'Resolved',
                legacy,
                resolved_at='2026-10-20 12:00:00',
            )
        )
        row = self._read_path(legacy)
        self.assertEqual(row['status'], 'Resolved')
        self.assertEqual(row['resolved_at'], '2026-10-20 12:00:00')
        self.assertEqual(row['actual_ttr_hours'], 2.0)
        self.assertEqual(row['predicted_ttr_hours'], 12.5)
        self.assertEqual(row['incident_type'], 'Mạng lõi')
        self.assertEqual(self._versions(legacy)[-1][0], SCHEMA_VERSION)
        self.assertEqual(
            [item['ticket_id'] for item in get_resolved_incidents(legacy)],
            ['INC100'],
        )

    def test_batch_assignment_migrates_legacy_database(self):
        legacy = self._legacy_db('legacy_batch.db')

        updated = update_incidents_batch(
            ['INC100'],
            legacy,
            assigned_team='Đội Truy nhập',
        )

        self.assertEqual(updated, 1)
        row = self._read_path(legacy)
        self.assertEqual(row['assigned_team'], 'Đội Truy nhập')
        self.assertEqual(self._versions(legacy)[-1][0], SCHEMA_VERSION)


if __name__ == '__main__':
    unittest.main()
