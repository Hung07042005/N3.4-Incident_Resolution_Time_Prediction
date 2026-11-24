"""Unit tests using an isolated temporary SQLite DB; no db_setup dependency."""
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from db_manager import (
    get_active_incidents,
    insert_new_incident,
    update_incident_prediction,
    update_incident_status,
)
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

        self.assertEqual(after, expected)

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




if __name__ == '__main__':
    unittest.main()
