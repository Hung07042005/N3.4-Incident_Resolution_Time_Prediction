"""Unit tests using an isolated temporary SQLite DB; no db_setup dependency."""
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from db_manager import get_active_incidents, insert_new_incident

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


if __name__ == '__main__':
    unittest.main()
