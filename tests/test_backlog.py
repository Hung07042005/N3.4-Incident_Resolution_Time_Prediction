"""Day 2: isolated SQLite, deterministic ordering, persistence and safe display."""
import gc
import hashlib
import csv
from io import BytesIO, StringIO
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from openpyxl import load_workbook

from dashboard.backlog import (load_backlog, sort_backlog, position_of,
                               save_submission_once, render_backlog, search_backlog,
                               backlog_csv, backlog_excel, _table_rows)
from src.db_setup import init_db


class BacklogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / 'backlog.db'
        init_db(self.db)
        self.prediction = dict(ttr_hours=4.567891, lower_hours=3.0, upper_hours=6.0,
                               interval_method='Phân vị sai số Validation')

    def tearDown(self):
        # db_manager currently scopes transactions but connections close on GC.
        gc.collect()
        self.tmp.cleanup()

    def submission(self, sid='s1', ticket_id='INC-NEW', **changes):
        features = dict(priority='P2', incident_type='Mạng lõi', region='Bắc',
                        network_layer='Lõi', affected_customers_est_at_open=10,
                        team_backlog_at_open=2)
        features.update(changes)
        return dict(submission_id=sid, ticket_id=ticket_id,
                    open_time='2026-11-21 10:00:00', features=features, priority=features['priority'])

    def insert(self, ticket, priority, opened='2026-11-21 09:00:00', status='Open', prediction=None):
        with sqlite3.connect(self.db) as db:
            db.execute('INSERT INTO incidents(ticket_id,priority,open_time,status,predicted_ttr_hours) VALUES(?,?,?,?,?)',
                       (ticket, priority, opened, status, prediction))
        db.close()

    def test_sort_priority_time_id_and_no_mutation(self):
        rows = [dict(ticket_id='Z', priority='P4', open_time='2026-11-20 00:00:00'),
                dict(ticket_id='B', priority='P1', open_time='2026-11-21 10:00:00'),
                dict(ticket_id='A', priority='P1', open_time='2026-11-21 10:00:00'),
                dict(ticket_id='C', priority='P1', open_time='2026-11-21 09:00:00')]
        ordered = sort_backlog(rows)
        self.assertEqual([r['ticket_id'] for r in ordered], ['C', 'A', 'B', 'Z'])
        self.assertEqual([r['position'] for r in ordered], [1, 2, 3, 4])
        self.assertNotIn('position', rows[0])
        self.assertEqual(position_of(rows, 'B'), 3)
        self.assertIsNone(position_of(rows, 'missing'))

    def test_read_only_active_rows(self):
        self.insert('OLD', 'P1', status='Resolved')
        self.insert('NEW', 'P2', status='In Progress')
        rows = load_backlog(self.db)
        self.assertEqual([r['ticket_id'] for r in rows], ['NEW'])
        self.assertIsNone(rows[0]['predicted_ttr_hours'])

    def test_real_save_once_keeps_full_prediction_precision(self):
        state = {}
        first = save_submission_once(state, self.submission(), self.prediction, db_path=self.db)
        again = save_submission_once(state, self.submission(), self.prediction, db_path=self.db)
        self.assertIs(first, again)
        self.assertTrue(first['saved'])
        rows = load_backlog(self.db)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['predicted_ttr_hours'], 4.567891)
        self.assertEqual(position_of(rows, 'INC-NEW'), 1)

    def test_duplicate_id_is_not_reported_as_saved(self):
        self.insert('INC-NEW', 'P1')
        state = {}
        result = save_submission_once(state, self.submission(), self.prediction, db_path=self.db)
        self.assertFalse(result['saved'])
        self.assertIn('mã sự cố', result['save_error'])
        self.assertEqual(result['prediction'], self.prediction)
        self.assertEqual(len(load_backlog(self.db)), 1)

    def test_database_failure_preserves_prediction_no_retry_on_rerun(self):
        state = {}
        with patch('dashboard.backlog.db_manager.insert_new_incident', side_effect=sqlite3.OperationalError('readonly database')) as insert:
            result = save_submission_once(state, self.submission(), self.prediction, db_path=self.db)
            repeated = save_submission_once(state, self.submission(), self.prediction, db_path=self.db)
        self.assertFalse(result['saved'])
        self.assertIs(result, repeated)
        self.assertEqual(result['prediction'], self.prediction)
        self.assertEqual(insert.call_count, 1)
        self.assertEqual(load_backlog(self.db), [])

    def test_demo_never_calls_db_and_does_not_change_hash(self):
        before = hashlib.sha256(self.db.read_bytes()).hexdigest()
        state = {}
        prediction = {**self.prediction, 'interval_method': 'MOCK – Minh họa'}
        with patch('dashboard.backlog.db_manager.insert_new_incident') as insert:
            result = save_submission_once(state, self.submission(), prediction, demo=True, db_path=self.db)
            save_submission_once(state, self.submission(), prediction, demo=True, db_path=self.db)
            insert.assert_not_called()
        self.assertTrue(result['saved'])
        self.assertTrue(result['is_demo'])
        self.assertEqual(len(state['demo_tickets']), 1)
        self.assertEqual(before, hashlib.sha256(self.db.read_bytes()).hexdigest())

    def test_mock_cannot_be_saved_to_real_db(self):
        prediction = {**self.prediction, 'interval_method': 'MOCK – Minh họa'}
        result = save_submission_once({}, self.submission(), prediction, db_path=self.db)
        self.assertFalse(result['saved'])
        self.assertEqual(load_backlog(self.db), [])

    def test_missing_db_is_not_created(self):
        path = Path(self.tmp.name) / 'missing.db'
        with self.assertRaises(FileNotFoundError):
            load_backlog(path)
        result = save_submission_once({}, self.submission(), self.prediction, db_path=path)
        self.assertFalse(result['saved'])
        self.assertFalse(path.exists())

    def test_empty_and_single_table_with_escaped_highlight(self):
        with patch('dashboard.backlog.st') as ui:
            render_backlog([])
            ui.info.assert_called_once()
        rows = [dict(ticket_id=f'INC-{i:02}', priority='P1', open_time='2026-11-21 10:00:00', status='Open',
                     region='Bắc', predicted_ttr_hours=None) for i in range(12)]
        rows.append(dict(ticket_id='<script>new</script>', priority='P4', open_time='2026-11-21 10:00:00',
                         status='Open', region='<b>region</b>', predicted_ttr_hours=4.5))
        with patch('dashboard.backlog.st') as ui:
            render_backlog(rows, '<script>new</script>')
            tables = [call.args[0] for call in ui.markdown.call_args_list if 'class="queue-table"' in call.args[0]]
            self.assertEqual(len(tables), 1)
            ui.expander.assert_not_called()
            table = tables[0]
            self.assertEqual(table.split('<tbody>')[1].count('<tr '), len(rows))
            self.assertIn('<tr class="new" id="queue-live-new-ticket"', table)
            self.assertIn('href="#queue-live-new-ticket"', ui.html.call_args.args[0])
            self.assertIn('★ 1', table)  # Predicted ticket ranks before missing-TTR rows.
            self.assertIn('Chưa có khoảng dự báo', table)
            self.assertIn('&lt;script&gt;new&lt;/script&gt;', table)
            self.assertNotIn('<script>', table)
            self.assertIn('&lt;b&gt;region&lt;/b&gt;', table)

    def test_filter_can_hide_highlight_without_hiding_short_table(self):
        rows = [dict(ticket_id=f'INC-{i:02}', position=i, priority='P2', open_time='2026-11-21 10:00:00',
                     status='Open', region='Bắc', predicted_ttr_hours=5) for i in range(1, 8)]
        with patch('dashboard.backlog.st') as ui:
            ui.text_input.return_value = 'INC-07'
            render_backlog(rows, 'INC-01', demo=True)
            table = next(call.args[0] for call in ui.markdown.call_args_list if 'class="queue-table"' in call.args[0])
            self.assertEqual(table.split('<tbody>')[1].count('<tr '), 1)
            self.assertIn('<td>7</td>', table)
            self.assertIn('INC-07', table)
            self.assertNotIn('INC-01', table)
            ui.html.assert_not_called()
            self.assertIn('đang bị ẩn', ui.info.call_args.args[0])

    def test_changed_payload_cannot_reuse_submission_id(self):
        state = {}
        save_submission_once(state, self.submission(), self.prediction, demo=True)
        with self.assertRaises(ValueError):
            save_submission_once(state, self.submission(ticket_id='OTHER'), self.prediction, demo=True)

    def test_team_filter_table_and_exports_share_assigned_team(self):
        rows = [
            dict(ticket_id='A', incident_type='Mạng lõi', priority='P1', region='Bắc', status='Open',
                 open_time='2026-11-21 10:00:00', assigned_team='Đội Mạng lõi', position=1),
            dict(ticket_id='B', incident_type='Truyền dẫn', priority='P2', region='Nam', status='Open',
                 open_time='2026-11-21 10:00:00', assigned_team=None, position=2),
        ]
        visible = search_backlog(rows, '', assigned_teams=['Đội Mạng lõi'])
        self.assertEqual([row['ticket_id'] for row in visible], ['A'])
        row_html = _table_rows(visible, None)[0]
        self.assertLess(row_html.index('A'), row_html.index('Mạng lõi'))
        self.assertLess(row_html.index('Mạng lõi'), row_html.index('priority-P1'))
        self.assertEqual(row_html.count('Đội Mạng lõi'), 1)

        with patch('dashboard.backlog.st') as ui:
            render_backlog(visible)
        queue_html = next(call.args[0] for call in ui.markdown.call_args_list if 'queue-table' in call.args[0])
        self.assertIn(
            '<th>Mã sự cố</th><th>Loại sự cố</th><th>Ưu tiên</th>',
            queue_html,
        )

        csv_rows = list(csv.reader(StringIO(backlog_csv(visible).decode('utf-8-sig'))))
        self.assertEqual(csv_rows[0][-1], 'Đội xử lý')
        self.assertEqual(csv_rows[1][-1], 'Đội Mạng lõi')
        workbook = load_workbook(BytesIO(backlog_excel(visible)), read_only=True, data_only=True)
        try:
            exported = list(workbook.active.values)
        finally:
            workbook.close()
        self.assertEqual(exported[0][-1], 'Đội xử lý')
        self.assertEqual(exported[1][-1], 'Đội Mạng lõi')

        unassigned = search_backlog(rows, '', assigned_teams=[''])
        self.assertEqual([row['ticket_id'] for row in unassigned], ['B'])


if __name__ == '__main__':
    unittest.main()
