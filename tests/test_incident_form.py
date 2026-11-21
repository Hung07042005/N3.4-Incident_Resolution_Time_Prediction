import unittest
from dashboard.incident_form import CATEGORIES, validate_features, build_submission
from src.prediction_service import FEATURE_COLUMNS

class IncidentFormTests(unittest.TestCase):
    def setUp(self):
        self.features = {k: v[0] for k, v in CATEGORIES.items()}
        self.features.update(affected_customers_est_at_open=100, complexity_est_at_open=3,
            distance_to_site_km_est_at_open=5.5, team_backlog_at_open=4,
            vendor_support_expected_at_open=False, is_off_hours_at_open=True)

    def test_valid_features(self):
        data = validate_features(self.features)
        self.assertEqual(tuple(data), tuple(FEATURE_COLUMNS))
        self.assertEqual(len(data), 15)
        self.assertIs(type(data['is_off_hours_at_open']), int)

    def test_invalid_values(self):
        for key, value in [('priority','P5'), ('region',None), ('complexity_est_at_open',0),
            ('complexity_est_at_open',6), ('affected_customers_est_at_open',-1),
            ('team_backlog_at_open',1.5), ('distance_to_site_km_est_at_open',float('nan')),
            ('distance_to_site_km_est_at_open',float('inf')), ('vendor_support_expected_at_open',2)]:
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                validate_features(dict(self.features, **{key:value}))

    def test_missing_feature(self):
        del self.features['priority']
        with self.assertRaises(ValueError):
            validate_features(self.features)

    def test_reject_target_leakage(self):
        with self.assertRaises(ValueError):
            validate_features(dict(self.features, target_ttr_hours=10))

    def test_submission_contract(self):
        a, b = build_submission(self.features), build_submission(self.features)
        self.assertEqual(set(a), {'submission_id','ticket_id','open_time','priority','features'})
        self.assertEqual(a['priority'], a['features']['priority'])
        self.assertNotEqual(a['submission_id'], b['submission_id'])
        self.assertNotEqual(a['ticket_id'], b['ticket_id'])

if __name__ == '__main__':
    unittest.main()
