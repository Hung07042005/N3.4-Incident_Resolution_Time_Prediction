"""Frontend acceptance with no production SQLite writes."""
import hashlib
from pathlib import Path
import unittest
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
from dashboard.backlog import active_demo_rows, search_backlog, interval_text, enrich_intervals
from dashboard.status_view import change_status
from dashboard.incident_form import validate_features, CATEGORIES

class FrontendUXTests(unittest.TestCase):
    def test_search_preserves_global_rank(self):
        rows=[dict(ticket_id='A',priority='P1',open_time='2026-11-01'),dict(ticket_id='b',priority='P2',open_time='2026-11-01')]
        self.assertEqual(search_backlog(rows,' B ')[0]['position'],2)
        self.assertEqual(search_backlog(rows,'none'),[])

    def test_range_never_invented(self):
        self.assertEqual(interval_text(dict(predicted_ttr_hours=4)), 'Chưa có khoảng dự báo')
        self.assertIn('3 – 5',interval_text(dict(lower_hours=3,upper_hours=5)))
        self.assertEqual(interval_text(dict(lower_hours=5,upper_hours=3)),'Chưa có khoảng dự báo')

    def test_resolution_demo_and_missing_backend(self):
        state={'demo_tickets':[dict(ticket_id='X',status='Open',priority='P1',open_time='2026-11-01')]}
        with patch('dashboard.status_view.db_manager.insert_new_incident') as insert:
            self.assertTrue(change_status(state,'X','In Progress',demo=True))
            self.assertFalse(change_status(state,'X','In Progress',demo=True))
            self.assertTrue(change_status(state,'X','Resolved',demo=True))
            self.assertEqual(active_demo_rows(state),[])
            insert.assert_not_called()
        with patch('dashboard.status_view.status_backend_available',return_value=False):
            with self.assertRaises(RuntimeError):change_status({},'X','Resolved')

    def test_future_backend_contract(self):
        with patch('dashboard.status_view.db_manager.update_incident_status',create=True,return_value=True) as update:
            self.assertTrue(change_status({},'X','Resolved',db_path='test.db'))
            update.assert_called_once_with('X','Resolved',db_path='test.db')
        with patch('dashboard.status_view.db_manager.update_incident_status',create=True,return_value=False):
            with self.assertRaises(ValueError):change_status({},'X','Resolved')

    def test_demo_ui_resolve_search_and_rerun(self):
        main=Path('data/itsm_backlog.db');before=hashlib.sha256(main.read_bytes()).hexdigest()
        app=AppTest.from_file(str(Path(__file__).resolve().parents[1]/'app.py')).run()
        self.assertFalse(app.exception)
        app.text_input(key='backlog_search_demo').set_value('DEMO-001').run()
        self.assertFalse(app.exception)
        app.selectbox(key='edit_task4_demo_ticket').select('DEMO-001').run()
        app.selectbox(key='edit_task4_demo_target').select('Resolved')
        app.checkbox(key='edit_task4_demo_confirm').check()
        [b for b in app.button if b.label=='Cập nhật trạng thái'][0].click().run()
        self.assertFalse(app.exception)
        self.assertEqual(len(active_demo_rows(app.session_state['task4_demo'])),4)
        self.assertIn('Không tìm thấy', ' '.join(x.value for x in app.info))
        self.assertNotEqual(app.selectbox(key='edit_task4_demo_ticket').value, 'DEMO-001')
        self.assertIsNone(app.selectbox(key='edit_task4_demo_target').value)
        self.assertFalse(app.checkbox(key='edit_task4_demo_confirm').value)
        app.button(key='edit_task4_demo_submit').click().run()
        self.assertFalse(app.exception)
        self.assertEqual(len(active_demo_rows(app.session_state['task4_demo'])),4)
        self.assertEqual(hashlib.sha256(main.read_bytes()).hexdigest(),before)

    def test_status_submit_rejects_confirmation_for_a_removed_ticket(self):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / 'app.py')).run()
        app.selectbox(key='edit_task4_demo_ticket').select('DEMO-001').run()
        app.selectbox(key='edit_task4_demo_target').select('Resolved').run()
        app.checkbox(key='edit_task4_demo_confirm').check().run()

        state = app.session_state['task4_demo']
        self.assertTrue(change_status(state, 'DEMO-001', 'Resolved', demo=True))
        expected_rows = active_demo_rows(state)
        app.button(key='edit_task4_demo_submit').click().run()

        self.assertFalse(app.exception)
        self.assertEqual(active_demo_rows(app.session_state['task4_demo']), expected_rows)
        self.assertIsNone(app.selectbox(key='edit_task4_demo_target').value)
        self.assertFalse(app.checkbox(key='edit_task4_demo_confirm').value)

if __name__=='__main__':unittest.main()
