"""TASK-1 acceptance using real model and isolated SQLite."""
from contextlib import closing
from copy import deepcopy
import hashlib
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
from dashboard.backend_contract import attach_intervals,pending_apis
from dashboard.backlog import load_backlog,search_backlog
from dashboard.prediction_adapter import interval_from_ttr,prepare_prediction
from src.db_manager import insert_new_incident,update_incident_status
from src.db_setup import init_db,seed_active_tickets
from src.prediction_service import rank_backlog,get_ranked_backlog

ROOT=Path(__file__).resolve().parents[1]

class Task1AcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.db=Path(self.tmp.name)/'task1.db';init_db(self.db)
        self.protected={p:hashlib.sha256(p.read_bytes()).hexdigest() for p in [ROOT/'data/itsm_backlog.db',ROOT/'models/best_ttr_model.joblib']}
    def tearDown(self):
        for p,h in self.protected.items():self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(),h)
        self.tmp.cleanup()
    def test_rank_ties_missing_zero_immutable(self):
        def row(i,p,t,time='2026-11-01 01:00:00'):return dict(ticket_id=i,priority=p,predicted_ttr_hours=t,open_time=time)
        rows=[row('NULL','P1',None),row('ZERO','P1',0),row('LONG','P4',40),row('B','P1',10),row('A','P1',10),row('EARLY','P1',10,'2026-11-01 00:00:00'),row('P2','P2',10)]
        old=deepcopy(rows);ranked=rank_backlog(rows)
        self.assertEqual([r['ticket_id'] for r in ranked],['LONG','EARLY','A','B','P2','ZERO','NULL'])
        self.assertEqual([r['rank'] for r in ranked],list(range(1,8)));self.assertEqual(rows,old)
        self.assertEqual(rank_backlog([]),[])
        for value in [-1,True,float('nan'),float('inf'),'4']:
            with self.subTest(value=value),self.assertRaises(ValueError):rank_backlog([row('BAD','P1',value)])
    def test_interval_calibration_contract(self):
        with patch('dashboard.prediction_adapter.calibration_radius',return_value=6) as radius:
            result=interval_from_ttr(4.5)
            self.assertEqual(result['lower_hours'],0);self.assertEqual(result['upper_hours'],10.5)
            self.assertEqual(result['ttr_hours'],4.5)
            for value in [None,True,-1,float('inf'),float('nan'),'4']:
                with self.subTest(value=value),self.assertRaises(ValueError):interval_from_ttr(value)
            self.assertEqual(radius.call_count,1)
    def test_status_preserves_row_and_prediction(self):
        for name in ["X' OR 1=1 --",'OTHER']:
            insert_new_incident(dict(ticket_id=name,open_time='2026-11-01',priority='P1',predicted_ttr_hours=4.5),self.db)
        self.assertTrue(update_incident_status("X' OR 1=1 --",'In Progress',self.db))
        self.assertTrue(update_incident_status("X' OR 1=1 --",'Resolved',self.db))
        self.assertEqual([r['ticket_id'] for r in get_ranked_backlog(self.db)],['OTHER'])
        with closing(sqlite3.connect(self.db)) as c:
            self.assertEqual(c.execute('SELECT status,predicted_ttr_hours FROM incidents WHERE ticket_id=?',("X' OR 1=1 --",)).fetchone(),('Resolved',4.5))
            self.assertEqual(c.execute('SELECT count(*) FROM incidents').fetchone()[0],2)
        self.assertFalse(update_incident_status('MISSING','Open',self.db))
        for value in [None,[], 'Closed']:
            with self.assertRaises(ValueError):update_incident_status('OTHER',value,self.db)
        missing=Path(self.tmp.name)/'absent.db'
        with self.assertRaises(FileNotFoundError):update_incident_status('OTHER','Open',missing)
        self.assertFalse(missing.exists())
    def test_real_app_backfills_ranges_and_resolves_sqlite(self):
        seed_active_tickets(db_path=self.db)
        with patch.dict('os.environ',{'N34_DB_PATH':str(self.db)}):
            app=AppTest.from_file(str(ROOT/'app.py'),default_timeout=30).run()
            app.radio(key='task4_mode').set_value('Mô hình thật · Lưu SQLite').run()
            self.assertFalse(app.exception)
            summary=app.session_state['task4_live']['backlog_preparation']
            self.assertEqual(summary['predicted_count'],30);self.assertEqual(summary['failed_count'],0)
            self.assertEqual(pending_apis(),[])
            rows=attach_intervals(load_backlog(self.db))
            self.assertEqual(len(rows),30)
            self.assertTrue(all(r['lower_hours']<=r['predicted_ttr_hours']<=r['upper_hours'] for r in rows))
            self.assertTrue(all(rows[i]['predicted_ttr_hours']>=rows[i+1]['predicted_ttr_hours'] for i in range(29)))
            ticket=rows[0]['ticket_id']
            app.text_input(key='backlog_search_live').set_value(ticket).run()
            self.assertEqual(search_backlog(load_backlog(self.db),ticket)[0]['position'],1)
            app.selectbox(key='edit_task4_live_ticket').select(ticket).run()
            app.selectbox(key='edit_task4_live_target').select('Resolved')
            app.checkbox(key='edit_task4_live_confirm').check()
            [b for b in app.button if b.label=='Cập nhật trạng thái'][0].click().run()
            self.assertFalse(app.exception)
            self.assertEqual(len(load_backlog(self.db)),29)
            self.assertEqual(search_backlog(load_backlog(self.db),ticket),[])
            with closing(sqlite3.connect(self.db)) as c:
                self.assertEqual(c.execute('SELECT status FROM incidents WHERE ticket_id=?',(ticket,)).fetchone()[0],'Resolved')
                self.assertEqual(c.execute('SELECT count(*) FROM incidents').fetchone()[0],30)
            self.assertNotEqual(app.selectbox(key='edit_task4_live_ticket').value, ticket)
            self.assertIsNone(app.selectbox(key='edit_task4_live_target').value)
            self.assertFalse(app.checkbox(key='edit_task4_live_confirm').value)
            app.button(key='edit_task4_live_submit').click().run()
            self.assertFalse(app.exception)
            self.assertEqual(len(load_backlog(self.db)), 29)

if __name__=='__main__':unittest.main()
