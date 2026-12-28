"""Day-3 integrated acceptance: isolated SQLite, local XAI and failure recovery.

Run with the artifact-compatible Python 3.10 environment:
    .\\.venv\\Scripts\\python.exe -m unittest discover -s tests -p test_app_flow.py -v
"""
from contextlib import closing
from copy import deepcopy
import hashlib
import math
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest
from dashboard.incident_form import CATEGORIES, build_submission
from dashboard.results import classify_ttr
from src.db_setup import init_db, seed_active_tickets
from src.prediction_service import FEATURE_COLUMNS

ROOT = Path(__file__).resolve().parents[1]
APP = str(ROOT / 'app.py')
REAL_MODE = 'Mô hình thật · Lưu SQLite'


def features(**changes):
    value = {name: options[0] for name, options in CATEGORIES.items()}
    value.update(affected_customers_est_at_open=120, complexity_est_at_open=3,
                 team_backlog_at_open=5, distance_to_site_km_est_at_open=12.0,
                 vendor_support_expected_at_open=0, is_off_hours_at_open=0)
    value.update(changes)
    return value


def valid_prediction(submission, ttr=4.1):
    """Controlled additive fixture, only used for fault injection tests."""
    return {
        'ttr_hours': ttr, 'lower_hours': max(0., ttr-1), 'upper_hours': ttr+1,
        'interval_method': 'Phân vị sai số tuyệt đối trên Validation',
        'explanation': {
            'method': 'XGBoost TreeSHAP (grouped by original feature)',
            'base_value_hours': ttr-.1,
            'reconstructed_ttr_hours': ttr,
            'additivity_error_hours': 0.,
            'contributions': [
                {'feature': key, 'value': submission['features'][key],
                 'contribution_hours': .1 if index == 0 else 0.}
                for index, key in enumerate(FEATURE_COLUMNS)
            ],
        },
        'explanation_error': None,
    }


class AppFlowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / 'review.db'
        init_db(self.db)
        self.env = patch.dict(os.environ, {'N34_DB_PATH': str(self.db)})
        self.env.start()
        self.main_db = ROOT / 'data' / 'itsm_backlog.db'
        self.main_hash = hashlib.sha256(self.main_db.read_bytes()).hexdigest()
        self.submission = build_submission(features())

    def tearDown(self):
        self.env.stop()
        self.assertEqual(hashlib.sha256(self.main_db.read_bytes()).hexdigest(), self.main_hash,
                         'Acceptance tests must not change the main SQLite database')
        self.tmp.cleanup()

    def rows(self):
        with closing(sqlite3.connect(self.db)) as db:
            return db.execute('SELECT ticket_id, predicted_ttr_hours FROM incidents ORDER BY ticket_id').fetchall()

    def html(self, app):
        return ' '.join(element.value for element in app.markdown)

    def start_live(self, form):
        form.return_value = None
        app = AppTest.from_file(APP, default_timeout=15).run()
        app.radio(key='task4_mode').set_value(REAL_MODE).run()
        self.assertFalse(app.exception)
        return app

    def test_real_what_if_changes_ttr_without_writing_sqlite(self):
        from dashboard.prediction_adapter import predict_incident
        from dashboard.results import hours

        with patch('dashboard.incident_form.render_incident_form') as form, patch(
            'dashboard.what_if_view.predict_incident', wraps=predict_incident
        ) as run_draft:
            app = self.start_live(form)
            self.assertFalse(any(button.label == 'Chạy giả lập' for button in app.button))

            form.return_value = self.submission
            app.run()
            self.assertFalse(app.exception)
            form.return_value = None
            original = deepcopy(app.session_state['task4_live']['current'])
            self.assertTrue(original['saved'])
            database_before = self.db.read_bytes()
            self.assertEqual(len(self.rows()), 1)

            prefix = f"what_if_{self.submission['submission_id']}"
            app.checkbox(key=f'{prefix}_vendor_support').check()
            app.checkbox(key=f'{prefix}_off_hours').check()
            app.number_input(key=f'{prefix}_team_backlog').set_value(20)
            app.selectbox(key=f'{prefix}_site_access').select('Khó')
            next(button for button in app.button if button.label == 'Chạy giả lập').click().run()
            self.assertFalse(app.exception)

            expected_features = dict(self.submission['features'], vendor_support_expected_at_open=1,
                                     is_off_hours_at_open=1, team_backlog_at_open=20, site_access_at_open='Khó')
            run_draft.assert_called_once_with(expected_features)
            original_ttr = original['prediction']['ttr_hours']
            draft_ttr = predict_incident(expected_features)['ttr_hours']
            delta = round(draft_ttr - original_ttr, 2)
            self.assertNotEqual(delta, 0)
            metrics = {metric.label: metric.value for metric in app.metric}
            self.assertEqual(metrics['TTR gốc'], f'{hours(original_ttr)} giờ')
            self.assertEqual(metrics['TTR giả lập'], f'{hours(draft_ttr)} giờ')
            self.assertEqual(metrics['Chênh lệch'], f"{delta:+.2f}".replace('.', ',') + ' giờ')

            app.run()
            run_draft.assert_called_once()
            self.assertEqual(app.session_state['task4_live']['current'], original)
            self.assertEqual(self.db.read_bytes(), database_before)
            app.radio(key='task4_mode').set_value('Demo · Chỉ lưu trong phiên').run()
            self.assertFalse(app.exception)
            self.assertFalse(any(button.label == 'Chạy giả lập' for button in app.button))

    def test_real_model_official_form_persists_and_explains_exact_ticket(self):
        """No prediction/XAI stub: real model + official form + temporary DB."""
        from dashboard.explanation_view import prepare_explanation
        seed_active_tickets(db_path=self.db)
        app = AppTest.from_file(APP, default_timeout=30).run()
        app.radio(key='task4_mode').set_value(REAL_MODE).run()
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
        current = app.session_state['task4_live']['current']
        self.assertTrue(current['saved'])
        self.assertTrue(math.isfinite(current['prediction']['ttr_hours']))
        self.assertIsNotNone(current['prediction']['explanation'])
        # Validating against the exact submission proves the feature values belong
        # to this incident rather than a stale/previous ticket.
        self.assertIsNotNone(prepare_explanation(current['prediction'], current['submission']))
        matching = [row for row in self.rows() if row[0] == current['submission']['ticket_id']]
        self.assertEqual(matching, [(current['submission']['ticket_id'], current['prediction']['ttr_hours'])])
        self.assertEqual(len(self.rows()), 31)
        self.assertIn('class="new"', self.html(app))
        self.assertIn('/ 31', self.html(app))
        timings = deepcopy(current['timings'])
        for key in ('prediction_ms', 'xai_ms', 'db_write_ms', 'backlog_ms', 'render_ms', 'server_total_ms'):
            self.assertIn(key, timings)
            self.assertTrue(math.isfinite(timings[key]))
            self.assertGreaterEqual(timings[key], 0.)
        self.assertGreater(timings['server_total_ms'], 0.)
        app.run()
        self.assertFalse(app.exception)
        self.assertEqual(len(self.rows()), 31)
        self.assertEqual(app.session_state['task4_live']['current']['submission'], current['submission'])
        self.assertEqual(app.session_state['task4_live']['current']['timings'], timings,
                         'Rerun must not replace the measurement from the actual submit')

    def test_new_ticket_updates_binding_and_rerun_never_inserts_again(self):
        from dashboard.explanation_view import render_explanation
        first = self.submission
        second = build_submission(features(affected_customers_est_at_open=777))
        results = [valid_prediction(first), valid_prediction(second, ttr=19.3)]
        with patch('dashboard.incident_form.render_incident_form') as form, \
             patch('dashboard.prediction_adapter.prepare_prediction', return_value=1.), \
             patch('dashboard.prediction_adapter.predict_incident_with_explanation', side_effect=results) as predict, \
             patch('dashboard.explanation_view.render_explanation', wraps=render_explanation) as render:
            app = self.start_live(form)
            form.return_value = first
            app.run()
            self.assertFalse(app.exception)
            self.assertEqual(render.call_args.kwargs['submission'], first)
            app.run()
            predict.assert_called_once_with(first['features'])
            self.assertEqual(len(self.rows()), 1)
            form.return_value = second
            app.run()
            self.assertFalse(app.exception)
            self.assertEqual(render.call_args.kwargs['submission'], second)
            self.assertEqual(app.session_state['task4_live']['current']['prediction']['ttr_hours'], 19.3)
            app.run()
            self.assertEqual(predict.call_count, 2)
            self.assertEqual(len(self.rows()), 2)

    def test_malformed_explanation_does_not_erase_prediction_or_saved_ticket(self):
        prediction = valid_prediction(self.submission)
        prediction['explanation']['base_value_hours'] = 5000.
        with patch('dashboard.incident_form.render_incident_form') as form, \
             patch('dashboard.prediction_adapter.prepare_prediction', return_value=1.), \
             patch('dashboard.prediction_adapter.predict_incident_with_explanation', return_value=prediction):
            app = self.start_live(form)
            form.return_value = self.submission
            app.run()
            self.assertFalse(app.exception)
            self.assertIn('4,10 giờ', self.html(app))
            self.assertTrue(app.session_state['task4_live']['current']['saved'])
            self.assertTrue(any('Giải thích chưa khả dụng' in entry.value for entry in app.info))
            self.assertNotIn('class="xai-layout', self.html(app))
            self.assertEqual(len(self.rows()), 1)

    def test_xai_exception_preserves_prediction_via_real_adapter(self):
        from dashboard.prediction_adapter import predict_incident_with_explanation
        base = valid_prediction(self.submission)
        base.pop('explanation')
        base.pop('explanation_error')
        with patch('dashboard.prediction_adapter.predict_incident', return_value=base), \
             patch('src.explanation_service.explain_incident', side_effect=RuntimeError('XAI unavailable')):
            result = predict_incident_with_explanation(self.submission['features'])
        self.assertEqual(result['ttr_hours'], 4.1)
        self.assertIsNone(result['explanation'])
        self.assertIn('XAI unavailable', result['explanation_error'])
        self.assertGreaterEqual(result['timings']['prediction_ms'], 0.)
        self.assertGreaterEqual(result['timings']['xai_ms'], 0.)

    def test_database_write_failure_retains_valid_local_explanation(self):
        from dashboard.explanation_view import render_explanation
        prediction = valid_prediction(self.submission)
        with patch('dashboard.incident_form.render_incident_form') as form, \
             patch('dashboard.prediction_adapter.prepare_prediction', return_value=1.), \
             patch('dashboard.prediction_adapter.predict_incident_with_explanation', return_value=prediction), \
             patch('dashboard.backlog.db_manager.insert_new_incident', side_effect=sqlite3.OperationalError('read only')) as insert, \
             patch('dashboard.explanation_view.render_explanation', wraps=render_explanation) as render:
            app = self.start_live(form)
            form.return_value = self.submission
            app.run()
            self.assertFalse(app.exception)
            self.assertFalse(app.session_state['task4_live']['current']['saved'])
            self.assertEqual(render.call_args.kwargs['submission'], self.submission)
            self.assertIn('4,10 giờ', self.html(app))
            self.assertNotIn('class="position-strip"', self.html(app))
            self.assertNotIn('class="new"', self.html(app))
            app.run()
            insert.assert_called_once()
            self.assertEqual(self.rows(), [])

    def test_database_read_failure_keeps_ttr_and_local_explanation(self):
        from dashboard.explanation_view import render_explanation
        with patch('dashboard.incident_form.render_incident_form') as form, \
             patch('dashboard.prediction_adapter.prepare_prediction', return_value=1.), \
             patch('dashboard.prediction_adapter.predict_incident_with_explanation', return_value=valid_prediction(self.submission)), \
             patch('dashboard.backlog.load_backlog', side_effect=sqlite3.OperationalError('read unavailable')), \
             patch('dashboard.explanation_view.render_explanation', wraps=render_explanation) as render:
            app = self.start_live(form)
            form.return_value = self.submission
            app.run()
            self.assertFalse(app.exception)
            self.assertTrue(app.session_state['task4_live']['current']['saved'])
            self.assertIn('4,10 giờ', self.html(app))
            self.assertEqual(render.call_args.kwargs['submission'], self.submission)
            self.assertNotIn('class="position-strip"', self.html(app))
            self.assertEqual(len(self.rows()), 1)

    def test_warmup_failure_never_falls_back_or_writes(self):
        with patch('dashboard.incident_form.render_incident_form') as form, \
             patch('dashboard.prediction_adapter.prepare_prediction', side_effect=RuntimeError('model missing')), \
             patch('dashboard.prediction_adapter.predict_incident_with_explanation') as predict:
            app = self.start_live(form)
            form.return_value = self.submission
            app.run()
            self.assertFalse(app.exception)
            self.assertTrue(app.error)
            self.assertIsNone(app.session_state['task4_live']['current'])
            predict.assert_not_called()
            self.assertEqual(self.rows(), [])

    def test_badge_boundary_contract(self):
        for value, expected in ((11.99, 'Xử lý nhanh'), (12., 'Trung bình'),
                                (24., 'Trung bình'), (24.01, 'Phức tạp')):
            with self.subTest(value=value):
                self.assertEqual(classify_ttr(value)[0], expected)


if __name__ == '__main__':
    unittest.main()
