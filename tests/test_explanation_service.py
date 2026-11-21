import unittest
import numpy as np
from src.explanation_service import group_contributions, explain_incident
from src.prediction_service import FEATURE_COLUMNS, MODEL_PATH, predict_incident_ttr
import pandas as pd

class ExplanationTests(unittest.TestCase):
    def test_grouping(self):
        names = ['numeric__'+f for f in FEATURE_COLUMNS] + ['categorical__priority_P1']
        grouped = group_contributions(names, np.ones(len(names)))
        self.assertEqual(len(grouped), 15)
        self.assertEqual(grouped['priority'], 2)
        self.assertEqual(sum(grouped.values()), 16)

    def test_unknown_mapping(self):
        with self.assertRaises(ValueError):
            group_contributions(['unknown'], [1])

    def test_incomplete_mapping(self):
        with self.assertRaises(ValueError):
            group_contributions(['numeric__priority'], [1])

    def test_nonfinite(self):
        with self.assertRaises(ValueError):
            group_contributions(['numeric__priority'], [float('nan')])

    def test_real_model_additivity(self):
        path = MODEL_PATH.parents[1] / 'data' / 'N34_Validation_Set.csv'
        df = pd.read_csv(path)
        for features in df.loc[:, list(FEATURE_COLUMNS)].head(5).to_dict('records'):
            predicted = predict_incident_ttr(features)
            result = explain_incident(features, predicted)
            self.assertEqual({r['feature'] for r in result['contributions']}, set(FEATURE_COLUMNS))
            self.assertAlmostEqual(result['reconstructed_ttr_hours'], predicted, delta=0.001)
            self.assertEqual(len(result['contributions']), 15)
