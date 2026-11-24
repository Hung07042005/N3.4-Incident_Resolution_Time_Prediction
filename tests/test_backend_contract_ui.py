"""Contract acceptance while Backend APIs are still being implemented."""
import tempfile
from pathlib import Path
from unittest.mock import patch
import unittest
from dashboard import backlog, backend_contract
from dashboard.status_view import change_status

class BackendContractTests(unittest.TestCase):
    def test_ttr_first_missing_last_ties(self):
        def row(i,p,t):return dict(ticket_id=i,priority=p,predicted_ttr_hours=t,open_time='2026-11-01')
        rows=[row('NULL','P1',None),row('B','P1',4),row('A','P1',4),row('LONG','P4',30),row('ZERO','P1',0)]
        with patch.object(backlog.prediction_service,'rank_backlog',None,create=True):
            ordered=backlog.sort_backlog(rows)
        self.assertEqual([r['ticket_id'] for r in ordered],['LONG','A','B','ZERO','NULL'])
        self.assertEqual(backlog.search_backlog(ordered,'null')[0]['position'],5)
        self.assertEqual(backlog.position_of(ordered,'LONG'),1)

    def test_actual_ranker_and_reader_hook(self):
        rows=[dict(ticket_id='B'),dict(ticket_id='A')]
        with patch.object(backlog.prediction_service,'rank_backlog',return_value=rows,create=True) as rank:
            self.assertEqual(backlog.sort_backlog([])[0]['ticket_id'],'B')
            rank.assert_called_once()
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'db';p.touch()
            with patch.object(backlog.prediction_service,'get_ranked_backlog',return_value=rows,create=True) as read:
                self.assertEqual(backlog.load_backlog(p)[1]['position'],2)
                read.assert_called_once_with(db_path=p)

    def test_prepare_once_refresh_and_missing(self):
        state={};summary=dict(total_active=30,already_predicted=0,predicted_count=30,failed_count=0,errors=[])
        with patch('dashboard.backend_contract.backlog_predictor',return_value=None):
            self.assertIsNone(backend_contract.prepare_missing(state,'db'))
        with patch('dashboard.backend_contract.backlog_predictor') as discover:
            discover.return_value.return_value=summary
            backend_contract.prepare_missing(state,'db');backend_contract.prepare_missing(state,'db')
            discover.return_value.assert_called_once_with(db_path='db')
            state.pop('backlog_prepared_for')
            backend_contract.prepare_missing(state,'db')
            self.assertEqual(discover.return_value.call_count,2)

    def test_interval_adapter_and_demo_isolation(self):
        rows=[dict(ticket_id='A',predicted_ttr_hours=4.5)]
        band=dict(ttr_hours=4.5,lower_hours=3.8,upper_hours=5.2,interval_method='Validation')
        with patch.object(backend_contract.prediction_adapter,'interval_from_ttr',return_value=band,create=True) as fn:
            self.assertEqual(backend_contract.attach_intervals(rows)[0]['lower_hours'],3.8)
            backend_contract.attach_intervals(rows,demo=True)
            fn.assert_called_once_with(4.5)
        with patch.object(backend_contract.prediction_adapter,'interval_from_ttr',side_effect=ValueError,create=True):
            result=backend_contract.attach_intervals([dict(rows[0],lower_hours=1,upper_hours=2)])
            self.assertNotIn('lower_hours',result[0])

    def test_status_false_not_saved(self):
        with patch('dashboard.status_view.db_manager.update_incident_status',create=True,return_value=False) as fn:
            with self.assertRaises(ValueError):change_status({},'X','Resolved',db_path='db')
            fn.assert_called_once_with('X','Resolved',db_path='db')

if __name__=='__main__':unittest.main()
