"""Day-2 app acceptance with temporary SQLite and explicitly stubbed model calls."""
import gc
import hashlib
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest
from dashboard.incident_form import CATEGORIES, build_submission
from src.db_setup import init_db

APP = str(Path(__file__).resolve().parents[1] / 'app.py')
REAL_MODE = 'Mô hình thật · Lưu SQLite'
PREDICTION = dict(ttr_hours=4.567891, lower_hours=3.0, upper_hours=6.0,
                  interval_method='Phân vị sai số tuyệt đối (Validation, danh nghĩa 90%)',
                  explanation=None, explanation_error=None)


def features():
    result = {key: options[0] for key, options in CATEGORIES.items()}
    result.update(affected_customers_est_at_open=100, complexity_est_at_open=2,
                  team_backlog_at_open=4, distance_to_site_km_est_at_open=3.5,
                  vendor_support_expected_at_open=0, is_off_hours_at_open=0)
    return result


class Task4AppTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / 'backlog.db'
        init_db(self.db)
        self.environment = patch.dict(os.environ, {'N34_DB_PATH': str(self.db)})
        self.environment.start()
        self.submission = build_submission(features())

    def tearDown(self):
        self.environment.stop()
        gc.collect()
        self.tmp.cleanup()

    def rows(self):
        db = sqlite3.connect(self.db)
        try:
            return db.execute('SELECT ticket_id, predicted_ttr_hours FROM incidents').fetchall()
        finally:
            db.close()

    def test_actual_form_15_features_demo_submit_and_rerun(self):
        before = hashlib.sha256(self.db.read_bytes()).hexdigest()
        with patch('dashboard.prediction_adapter.prepare_prediction') as warmup, patch('dashboard.prediction_adapter.predict_incident_with_explanation') as predict:
            app = AppTest.from_file(APP).run()
            self.assertFalse(app.exception)
            for key, value in features().items():
                widget = f'input_{key}'
                if key in CATEGORIES:
                    app.selectbox(key=widget).select(value)
                elif key in ('vendor_support_expected_at_open', 'is_off_hours_at_open'):
                    app.checkbox(key=widget).set_value(bool(value))
                else:
                    app.number_input(key=widget).set_value(value)
            app.button[0].click().run()
            self.assertFalse(app.exception)
            state = app.session_state['task4_demo']
            self.assertTrue(state['current']['saved'])
            self.assertTrue(state['current']['is_demo'])
            self.assertEqual(len(state['demo_tickets']), 6)
            self.assertIn('class="new"', ' '.join(item.value for item in app.markdown))
            app.run()
            self.assertFalse(app.exception)
            self.assertEqual(len(app.session_state['task4_demo']['demo_tickets']), 6)
            warmup.assert_not_called()
            predict.assert_not_called()
        self.assertEqual(self.rows(), [])
        self.assertEqual(hashlib.sha256(self.db.read_bytes()).hexdigest(), before)

    def test_same_submission_demo_then_real_modes_separate_and_saved_once(self):
        with patch('dashboard.incident_form.render_incident_form', return_value=self.submission), patch('dashboard.prediction_adapter.prepare_prediction', return_value=1.0), patch('dashboard.prediction_adapter.predict_incident_with_explanation', return_value=PREDICTION) as predict:
            app = AppTest.from_file(APP).run()
            self.assertFalse(app.exception)
            self.assertEqual(self.rows(), [])
            app.run()
            self.assertEqual(len(app.session_state['task4_demo']['demo_tickets']), 6)
            predict.assert_not_called()
            app.radio(key='task4_mode').set_value(REAL_MODE).run()
            self.assertFalse(app.exception)
            self.assertTrue(app.session_state['task4_live']['current']['saved'])
            self.assertEqual(self.rows(), [(self.submission['ticket_id'], PREDICTION['ttr_hours'])])
            self.assertIn('1 / 1', ' '.join(item.value for item in app.markdown))
            app.run()
            self.assertFalse(app.exception)
            predict.assert_called_once_with(self.submission['features'])
            self.assertEqual(len(self.rows()), 1)
            self.assertEqual(len(app.session_state['task4_demo']['demo_tickets']), 6)

    def test_db_failure_preserves_prediction_and_never_shows_saved_position(self):
        with patch('dashboard.incident_form.render_incident_form', return_value=self.submission), patch('dashboard.prediction_adapter.prepare_prediction', return_value=1.0), patch('dashboard.prediction_adapter.predict_incident_with_explanation', return_value=PREDICTION) as predict, patch('dashboard.backlog.db_manager.insert_new_incident', side_effect=sqlite3.OperationalError('readonly database')) as insert:
            app = AppTest.from_file(APP).run()
            app.radio(key='task4_mode').set_value(REAL_MODE).run()
            self.assertFalse(app.exception)
            record = app.session_state['task4_live']['current']
            self.assertFalse(record['saved'])
            self.assertEqual(record['prediction']['ttr_hours'], PREDICTION['ttr_hours'])
            self.assertTrue(app.warning)
            html = ' '.join(item.value for item in app.markdown)
            self.assertNotIn('class="position-strip"', html)
            self.assertNotIn('class="new"', html)
            self.assertEqual(self.rows(), [])
            app.run()
            self.assertFalse(app.exception)
            insert.assert_called_once()
            predict.assert_called_once()

    def test_duplicate_id_is_failure_even_when_ticket_already_in_backlog(self):
        db = sqlite3.connect(self.db)
        try:
            db.execute('INSERT INTO incidents(ticket_id,open_time,priority,status) VALUES(?,?,?,?)',
                       (self.submission['ticket_id'], self.submission['open_time'], 'P1', 'Open'))
            db.commit()
        finally:
            db.close()
        with patch('dashboard.incident_form.render_incident_form', return_value=self.submission), patch('dashboard.prediction_adapter.prepare_prediction', return_value=1.0), patch('dashboard.prediction_adapter.predict_incident_with_explanation', return_value=PREDICTION):
            app = AppTest.from_file(APP).run()
            app.radio(key='task4_mode').set_value(REAL_MODE).run()
            self.assertFalse(app.exception)
            self.assertFalse(app.session_state['task4_live']['current']['saved'])
            self.assertTrue(app.warning)
            html = ' '.join(item.value for item in app.markdown)
            self.assertNotIn('class="position-strip"', html)
            self.assertNotIn('class="new"', html)
            self.assertEqual(len(self.rows()), 1)

    def test_invalid_form_does_not_predict_or_write(self):
        with patch('dashboard.prediction_adapter.prepare_prediction', return_value=1.0), patch('dashboard.prediction_adapter.predict_incident_with_explanation') as predict:
            app = AppTest.from_file(APP).run()
            app.radio(key='task4_mode').set_value(REAL_MODE).run()
            app.button[0].click().run()
            self.assertFalse(app.exception)
            self.assertTrue(app.error)
            predict.assert_not_called()
            self.assertEqual(self.rows(), [])
            self.assertIsNone(app.session_state['task4_live']['current'])


if __name__ == '__main__':
    unittest.main()
