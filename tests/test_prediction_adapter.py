import unittest
from unittest.mock import patch
from dashboard.incident_form import CATEGORIES
from dashboard import prediction_adapter as adapter

class PredictionAdapterTests(unittest.TestCase):
    def setUp(self):
        self.features = {k:v[0] for k,v in CATEGORIES.items()}
        self.features.update(affected_customers_est_at_open=100, complexity_est_at_open=3,
            distance_to_site_km_est_at_open=5.5, team_backlog_at_open=4,
            vendor_support_expected_at_open=0, is_off_hours_at_open=1)

    def test_quantile(self):
        self.assertEqual(adapter.residual_radius(list(range(10)), [0]*10), 9)

    def test_bad_calibration(self):
        for a,p in [([],[]), ([1],[1,2]), ([float('nan')],[1]), ([-1],[1])]:
            with self.subTest(a=a,p=p), self.assertRaises(ValueError):
                adapter.residual_radius(a,p)

    def test_insufficient_calibration(self):
        with self.assertRaises(ValueError):
            adapter.residual_radius([1],[1])

    @patch.object(adapter,'dynamic_radius',return_value=6)
    @patch.object(adapter,'predict_incident_ttr',return_value=4.5)
    def test_contract_and_clipping(self, predict, radius):
        result = adapter.predict_incident(self.features)
        self.assertEqual(result['ttr_hours'], 4.5)
        self.assertEqual(result['lower_hours'], 0.0)
        self.assertEqual(result['upper_hours'], 10.5)
        predict.assert_called_once_with(self.features)

    @patch.object(adapter,'predict_incident_ttr')
    def test_invalid_input_blocks_model(self,predict):
        with self.assertRaises(ValueError):
            adapter.predict_incident(dict(self.features,priority='P5'))
        predict.assert_not_called()

    @patch.object(adapter,'predict_incident_ttr',return_value=float('nan'))
    def test_invalid_prediction(self,predict):
        with self.assertRaises(ValueError):
            adapter.predict_incident(self.features)

    @patch.object(adapter,'dynamic_radius',return_value=2)
    @patch.object(adapter,'predict_incident_ttr',return_value=10)
    def test_positive_lower_bound(self,predict,radius):
        self.assertEqual(adapter.predict_incident(self.features)['lower_hours'],8)

    def test_dynamic_radius_prefers_priority_incident_then_priority(self):
        adapter.dynamic_radius.cache_clear()
        self.assertAlmostEqual(adapter.dynamic_radius('P1', 'Phần mềm'), 11.211113638397617)
        self.assertAlmostEqual(adapter.dynamic_radius('P3', 'Phần mềm'), 8.761135414341108)

    @patch.object(adapter, "calibration_radius", return_value=6.0)
    def test_interval_from_ttr_contract(self, radius):
        result = adapter.interval_from_ttr(20.0)
        self.assertEqual(result, {
            "ttr_hours": 20.0,
            "lower_hours": 14.0,
            "upper_hours": 26.0,
            "interval_method": adapter.INTERVAL_METHOD,
        })
        radius.assert_called_once_with()

    @patch.object(adapter, "calibration_radius", return_value=6.0)
    def test_interval_from_ttr_clips_lower_bound(self, radius):
        result = adapter.interval_from_ttr(4.5)
        self.assertEqual(result["lower_hours"], 0.0)
        self.assertEqual(result["upper_hours"], 10.5)

    @patch.object(adapter, "calibration_radius", return_value=6.0)
    def test_interval_from_ttr_accepts_zero(self, radius):
        result = adapter.interval_from_ttr(0.0)
        self.assertEqual(result["ttr_hours"], 0.0)
        self.assertEqual(result["lower_hours"], 0.0)
        self.assertEqual(result["upper_hours"], 6.0)

    @patch.object(adapter, "calibration_radius", return_value=0.0)
    def test_interval_from_ttr_accepts_zero_radius(self, radius):
        result = adapter.interval_from_ttr(20.0)
        self.assertEqual(result["lower_hours"], 20.0)
        self.assertEqual(result["upper_hours"], 20.0)

    @patch.object(adapter, "calibration_radius")
    def test_interval_from_ttr_rejects_invalid_values(self, radius):
        invalid_values = [-1.0, float("nan"), float("inf"), float("-inf"), None, True, False, "24.5", [], {}]
        for value in invalid_values:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    adapter.interval_from_ttr(value)
        radius.assert_not_called()

    @patch.object(adapter, "calibration_radius")
    def test_interval_from_ttr_rejects_invalid_radius(self, radius):
        for value in [-1.0, float("nan"), float("inf"), float("-inf"), None, True, "6.0"]:
            radius.return_value = value
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    adapter.interval_from_ttr(20.0)

    @patch.object(adapter, "calibration_radius", return_value=1e308)
    def test_interval_from_ttr_rejects_overflow(self, radius):
        with self.assertRaises(ValueError):
            adapter.interval_from_ttr(1e308)

    @patch.object(adapter, "calibration_radius", return_value=6.0)
    @patch.object(adapter, "predict_incident_ttr")
    def test_interval_from_ttr_does_not_predict_ticket(self, predict, radius):
        result = adapter.interval_from_ttr(40.0)
        self.assertEqual(result["lower_hours"], 34.0)
        self.assertEqual(result["upper_hours"], 46.0)
        predict.assert_not_called()

    @patch.object(adapter, "dynamic_radius", return_value=6.0)
    @patch.object(adapter, "calibration_radius", return_value=6.0)
    @patch.object(adapter, "predict_incident_ttr", return_value=40.0)
    def test_new_and_existing_ticket_intervals_match(self, predict, calibration, dynamic):
        new_result = adapter.predict_incident(self.features)
        existing_result = adapter.interval_from_ttr(
            40.0,
            self.features['priority'],
            self.features['incident_type'],
        )
        self.assertEqual(new_result, existing_result)
        predict.assert_called_once_with(self.features)

    @patch.object(adapter, "calibration_radius", return_value=6.0)
    def test_interval_from_ttr_preserves_precision(self, radius):
        ttr = 24.567891234
        result = adapter.interval_from_ttr(ttr)
        self.assertEqual(result["ttr_hours"], ttr)
        self.assertAlmostEqual(result["lower_hours"], ttr - 6.0)
        self.assertAlmostEqual(result["upper_hours"], ttr + 6.0)
