"""Frontend acceptance with no production SQLite writes."""
import hashlib
import os
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
from dashboard.backlog import search_backlog, interval_text
from dashboard.status_view import change_status, update_batch
from src.db_setup import init_db
from src.db_manager import get_active_incidents, insert_new_incident

class FrontendUXTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / 'queue.db'
        init_db(self.db)
        environment = patch.dict(os.environ, {'N34_DB_PATH': str(self.db)})
        environment.start()
        self.addCleanup(environment.stop)

    def start_app(self):
        for index in range(1, 6):
            insert_new_incident({
                'ticket_id': f'TEST-{index:03d}', 'status': 'Open', 'priority': 'P1',
                'open_time': '2026-01-01 08:00:00', 'predicted_ttr_hours': 10 - index,
            }, self.db)
        return AppTest.from_file(str(Path(__file__).resolve().parents[1] / 'app.py'), default_timeout=45).run()

    def add_pair(self, second_status='Open'):
        for ticket, status in [('A', 'Open'), ('B', second_status)]:
            insert_new_incident({
                'ticket_id': ticket, 'status': status, 'priority': 'P1',
                'open_time': '2026-01-01 08:00:00', 'predicted_ttr_hours': 5,
            }, self.db)

    def test_search_preserves_global_rank(self):
        rows=[dict(ticket_id='A',priority='P1',open_time='2026-11-01'),dict(ticket_id='b',priority='P2',open_time='2026-11-01')]
        self.assertEqual(search_backlog(rows,' B ')[0]['position'],2)
        self.assertEqual(search_backlog(rows,'none'),[])

    def test_range_never_invented(self):
        self.assertEqual(interval_text(dict(predicted_ttr_hours=4)), 'Chưa có khoảng dự báo')
        self.assertIn('3 – 5',interval_text(dict(lower_hours=3,upper_hours=5)))
        self.assertEqual(interval_text(dict(lower_hours=5,upper_hours=3)),'Chưa có khoảng dự báo')

    def test_resolution_and_missing_backend(self):
        self.add_pair()
        self.assertTrue(change_status('A', 'In Progress', db_path=self.db))
        self.assertTrue(change_status('A', 'Resolved', db_path=self.db))
        self.assertEqual([row['ticket_id'] for row in get_active_incidents(self.db)], ['B'])
        with patch('dashboard.status_view.status_backend_available',return_value=False):
            with self.assertRaises(RuntimeError):change_status('X','Resolved')

    def test_batch_update_sqlite_contract(self):
        self.add_pair()
        self.assertEqual(
            update_batch(['A', 'B'], db_path=self.db, assigned_team='Đội Mạng lõi'),
            2,
        )
        self.assertEqual(
            [row['assigned_team'] for row in get_active_incidents(self.db)],
            ['Đội Mạng lõi', 'Đội Mạng lõi'],
        )
        self.assertEqual(
            update_batch(['A', 'B'], db_path=self.db, new_status='In Progress'),
            2,
        )
        self.assertEqual([row['status'] for row in get_active_incidents(self.db)], ['In Progress'] * 2)

        with patch('dashboard.status_view.db_manager.update_incidents_batch', return_value=2) as update:
            self.assertEqual(
                update_batch(['A', 'B'], db_path='test.db', assigned_team='Đội Phần mềm'),
                2,
            )
        update.assert_called_once_with(
            ['A', 'B'],
            db_path='test.db',
            new_status=None,
            assigned_team='Đội Phần mềm',
        )

    def test_batch_update_rejects_mixed_open_and_in_progress_atomically(self):
        self.add_pair(second_status='In Progress')
        with self.assertRaisesRegex(ValueError, 'only Open incidents'):
            update_batch(['A', 'B'], db_path=self.db, new_status='In Progress')
        self.assertEqual([row['status'] for row in get_active_incidents(self.db)], ['Open', 'In Progress'])

    def test_future_backend_contract(self):
        with patch('dashboard.status_view.db_manager.update_incident_status',create=True,return_value=True) as update:
            self.assertTrue(change_status('X','Resolved',db_path='test.db'))
            update.assert_called_once_with('X','Resolved',db_path='test.db')
        with patch('dashboard.status_view.db_manager.update_incident_status',create=True,return_value=False):
            with self.assertRaises(ValueError):change_status('X','Resolved')

    def test_ui_resolve_search_and_rerun(self):
        main=Path('data/itsm_backlog.db');before=hashlib.sha256(main.read_bytes()).hexdigest()
        app = self.start_app()
        self.assertFalse(app.exception)
        app.text_input(key='backlog_search_live').set_value('TEST-001').run()
        self.assertFalse(app.exception)
        app.selectbox(key='edit_task4_live_ticket').select('TEST-001').run()
        app.selectbox(key='edit_task4_live_target').select('Resolved')
        app.checkbox(key='edit_task4_live_confirm').check()
        [b for b in app.button if b.label=='Cập nhật trạng thái'][0].click().run()
        self.assertFalse(app.exception)
        self.assertEqual(len(get_active_incidents(self.db)),4)
        self.assertIn('Không tìm thấy', ' '.join(x.value for x in app.info))
        self.assertNotEqual(app.selectbox(key='edit_task4_live_ticket').value, 'TEST-001')
        self.assertIsNone(app.selectbox(key='edit_task4_live_target').value)
        self.assertFalse(app.checkbox(key='edit_task4_live_confirm').value)
        app.button(key='edit_task4_live_submit').click().run()
        self.assertFalse(app.exception)
        self.assertEqual(len(get_active_incidents(self.db)),4)
        self.assertEqual(hashlib.sha256(main.read_bytes()).hexdigest(),before)

    def test_batch_assignment_updates_selected_tickets(self):
        app = self.start_app()
        self.assertFalse(app.exception)
        app.multiselect(key='batch_task4_live_tickets').set_value(['TEST-002', 'TEST-004']).run()
        app.selectbox(key='batch_task4_live_team').select('Đội Mạng lõi').run()
        app.checkbox(key='batch_task4_live_confirm').check().run()
        app.button(key='batch_task4_live_assign').click().run()

        self.assertFalse(app.exception)
        assigned = {
            row['ticket_id']: row.get('assigned_team')
            for row in get_active_incidents(self.db)
        }
        self.assertEqual(assigned['TEST-002'], 'Đội Mạng lõi')
        self.assertEqual(assigned['TEST-004'], 'Đội Mạng lõi')

    def test_batch_moves_selected_open_tickets_to_in_progress(self):
        app = self.start_app()
        self.assertFalse(app.exception)
        app.multiselect(key='batch_task4_live_tickets').set_value(['TEST-002', 'TEST-004']).run()
        app.checkbox(key='batch_task4_live_confirm').check().run()
        app.button(key='batch_task4_live_in_progress').click().run()

        self.assertFalse(app.exception)
        statuses = {
            row['ticket_id']: row['status']
            for row in get_active_incidents(self.db)
        }
        self.assertEqual(statuses['TEST-002'], 'In Progress')
        self.assertEqual(statuses['TEST-004'], 'In Progress')

    def test_status_submit_rejects_confirmation_for_a_removed_ticket(self):
        app = self.start_app()
        app.selectbox(key='edit_task4_live_ticket').select('TEST-001').run()
        app.selectbox(key='edit_task4_live_target').select('Resolved').run()
        app.checkbox(key='edit_task4_live_confirm').check().run()

        self.assertTrue(change_status('TEST-001', 'Resolved', db_path=self.db))
        expected_rows = get_active_incidents(self.db)
        app.button(key='edit_task4_live_submit').click().run()

        self.assertFalse(app.exception)
        self.assertEqual(get_active_incidents(self.db), expected_rows)
        self.assertIsNone(app.selectbox(key='edit_task4_live_target').value)
        self.assertFalse(app.checkbox(key='edit_task4_live_confirm').value)

if __name__=='__main__':unittest.main()
