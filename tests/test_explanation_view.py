"""Truthfulness, binding and safe rendering checks for the local/global XAI views."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from dashboard.incident_form import CATEGORIES
from dashboard.explanation_view import METHOD, prepare_explanation, render_explanation, render_global_importance
from dashboard.xai_uncertainty import HIGH_UNCERTAINTY_WIDTH_HOURS, high_uncertainty_width
from src.prediction_service import FEATURE_COLUMNS


def sample():
    features = {key: choices[0] for key, choices in CATEGORIES.items()}
    features.update(affected_customers_est_at_open=100, complexity_est_at_open=3,
                    team_backlog_at_open=5, distance_to_site_km_est_at_open=10.0,
                    vendor_support_expected_at_open=0, is_off_hours_at_open=0)
    contributions = [2., -1., .5, -.3, .2, .1] + [0.] * 9
    exp = {'method': METHOD, 'base_value_hours': 3., 'reconstructed_ttr_hours': 4.5,
           'additivity_error_hours': 0., 'contributions': [
               {'feature': feature, 'value': features[feature], 'contribution_hours': value}
               for feature, value in zip(FEATURE_COLUMNS, contributions)]}
    return {'ttr_hours': 4.5, 'explanation': exp}, {'ticket_id': 'INC-TEST-XAI', 'features': features}


class UncertaintyTests(unittest.TestCase):
    def test_interval_width_and_threshold_at_display_precision(self):
        threshold = HIGH_UNCERTAINTY_WIDTH_HOURS
        for width, expected_high in ((threshold - .01, False), (threshold - .001, True),
                                     (threshold, True), (threshold + .01, True)):
            with self.subTest(width=width):
                prediction = {'ttr_hours': 14.0, 'lower_hours': 4.0, 'upper_hours': 4.0 + width}
                actual = high_uncertainty_width(prediction)
                if expected_high:
                    self.assertAlmostEqual(actual, width)
                else:
                    self.assertIsNone(actual)

    def test_missing_invalid_and_mock_intervals_are_not_flagged(self):
        valid = {'ttr_hours': 14, 'lower_hours': 0, 'upper_hours': 40}
        for changes in (
            {'lower_hours': None}, {'upper_hours': None}, {'lower_hours': None, 'upper_hours': None},
            {'lower_hours': -1}, {'lower_hours': 20, 'upper_hours': 10}, {'lower_hours': 15},
            {'upper_hours': float('inf')}, {'upper_hours': float('nan')}, {'upper_hours': '40'},
            {'lower_hours': False}, {'coverage': 2}, {'is_demo': True}, {'is_mock': True},
            {'interval_method': 'MOCK – Minh họa'},
        ):
            with self.subTest(changes=changes):
                self.assertIsNone(high_uncertainty_width({**valid, **changes}))


class ExplanationViewTests(unittest.TestCase):
    def test_top_n_and_signed_remainder_reconstruct_total(self):
        p, s = sample()
        result = prepare_explanation(p, s, top_n=2)
        self.assertEqual([row['contribution_hours'] for row in result['shown']], [2., -1.])
        self.assertAlmostEqual(result['remainder_hours'], .5)
        self.assertEqual(result['remaining_count'], 13)
        self.assertAlmostEqual(result['base_hours'] + result['shown_sum_hours'] + result['remainder_hours'], p['ttr_hours'])

    def test_all_factors_and_zero_contributions(self):
        p, s = sample()
        for row in p['explanation']['contributions']:
            row['contribution_hours'] = 0.
        p['explanation']['reconstructed_ttr_hours'] = p['ttr_hours'] = 3.
        result = prepare_explanation(p, s, top_n=15)
        self.assertEqual(result['remaining_count'], 0)
        self.assertEqual(result['remainder_hours'], 0)
        with patch('dashboard.explanation_view.st') as ui:
            self.assertTrue(render_explanation(p, submission=s, top_n=15))
            self.assertNotIn('nan%', ''.join(call.args[0] for call in ui.markdown.call_args_list))

    def test_reject_invalid_method_and_unit(self):
        for field, value in [('method', 'Feature Importance'), ('unit', 'log-hours'), ('scale', 'probability'), ('is_mock', True)]:
            p, s = sample()
            p['explanation'][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                prepare_explanation(p, s)

    def test_reject_wrong_total_baseline_and_reported_error(self):
        for field, value in [('reconstructed_ttr_hours', 6), ('base_value_hours', 10), ('additivity_error_hours', .2), ('base_value_hours', float('nan'))]:
            p, s = sample()
            p['explanation'][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                prepare_explanation(p, s)
        p, s = sample()
        p['ttr_hours'] = 4.7
        with self.assertRaises(ValueError):
            prepare_explanation(p, s)

    def test_reject_incomplete_duplicate_unknown_or_nonfinite_factors(self):
        for variant in ('missing', 'duplicate', 'unknown', 'nan', 'no_input', 'bad_type'):
            p, s = sample()
            rows = p['explanation']['contributions']
            if variant == 'missing': rows.pop()
            elif variant == 'duplicate': rows[1]['feature'] = rows[0]['feature']
            elif variant == 'unknown': rows[0]['feature'] = 'unexpected_feature'
            elif variant == 'nan': rows[0]['contribution_hours'] = float('inf')
            elif variant == 'no_input': del rows[0]['value']
            else: rows[0] = []
            with self.subTest(variant=variant), self.assertRaises(ValueError):
                prepare_explanation(p, s)

    def test_reject_mismatched_ticket_and_feature_input(self):
        p, s = sample()
        p['explanation']['ticket_id'] = 'OTHER-TICKET'
        with self.assertRaises(ValueError): prepare_explanation(p, s)
        p, s = sample()
        p['explanation']['contributions'][0]['value'] = 'Other incident'
        with self.assertRaises(ValueError): prepare_explanation(p, s)

    def test_allow_normal_numeric_types_but_reject_bad_top_n(self):
        p, s = sample()
        feature = next(row for row in p['explanation']['contributions'] if row['feature'] == 'distance_to_site_km_est_at_open')
        feature['value'] = 10
        self.assertEqual(prepare_explanation(p, s)['ttr_hours'], 4.5)
        for top_n in (True, 0, 16, 2.5):
            with self.subTest(top_n=top_n), self.assertRaises(ValueError):
                prepare_explanation(p, s, top_n=top_n)

    def test_render_escapes_inputs_and_shows_ticket(self):
        p, s = sample()
        malicious = '<img src=x onerror=alert(1)>'
        p['explanation']['contributions'][0]['value'] = s['features'][FEATURE_COLUMNS[0]] = malicious
        with patch('dashboard.explanation_view.st') as ui:
            self.assertTrue(render_explanation(p, submission=s))
            html = ''.join(call.args[0] for call in ui.markdown.call_args_list)
            self.assertNotIn('<img', html)
            self.assertIn('&lt;img', html)
            self.assertIn('10 yếu tố còn lại', html)
            self.assertIn('INC-TEST-XAI', ui.caption.call_args.args[0])
            self.assertIn('giờ', html)

    def test_render_summary_and_warn_only_for_wide_intervals(self):
        for upper, warns in ((22.42, False), (40.0, True)):
            with self.subTest(upper=upper):
                p, s = sample()
                s['features'].update(priority='P1', incident_type='Phần mềm')
                for row in p['explanation']['contributions']:
                    row['value'] = s['features'][row['feature']]
                p.update(lower_hours=0.0, upper_hours=upper)
                original = deepcopy((p, s))
                with patch('dashboard.explanation_view.st') as ui:
                    self.assertTrue(render_explanation(p, submission=s, top_n=1))
                    html = ''.join(call.args[0] for call in ui.markdown.call_args_list)
                self.assertIn('Tóm tắt TreeSHAP', html)
                self.assertIn('TTR dự báo 4,50 giờ', html)
                self.assertIn('+2,00 giờ', html)
                self.assertIn('−1,00 giờ', html)
                self.assertEqual('Độ bất định dự báo cao' in html, warns)
                self.assertEqual((p, s), original)

    def test_wide_interval_can_warn_without_valid_shap_but_never_in_demo(self):
        p, s = sample()
        p.update(lower_hours=0.0, upper_hours=40.0, explanation=None)
        with patch('dashboard.explanation_view.st') as ui:
            self.assertFalse(render_explanation(p, submission=s))
            html = ''.join(call.args[0] for call in ui.markdown.call_args_list)
            self.assertIn('Độ bất định dự báo cao', html)
            self.assertNotIn('Tóm tắt TreeSHAP', html)
            ui.info.assert_called_once()

        p, s = sample()
        p.update(lower_hours=0.0, upper_hours=40.0)
        with patch('dashboard.explanation_view.st') as ui:
            self.assertFalse(render_explanation(p, submission=s, demo=True))
            html = ''.join(call.args[0] for call in ui.markdown.call_args_list)
            self.assertNotIn('Độ bất định dự báo cao', html)
            self.assertNotIn('Tóm tắt TreeSHAP', html)

    def test_unavailable_demo_and_malformed_explanation_do_not_raise(self):
        for prediction in (None, {}, [], {'ttr_hours': 4.5, 'explanation': []}, {'ttr_hours': 4.5, 'explanation': {'method': METHOD}}):
            with self.subTest(prediction=prediction), patch('dashboard.explanation_view.st') as ui:
                self.assertFalse(render_explanation(prediction))
                ui.info.assert_called_once()
        p, s = sample()
        with patch('dashboard.explanation_view.st') as ui:
            self.assertFalse(render_explanation(p, submission=s, demo=True))
            self.assertIn('MOCK', ui.info.call_args.args[0])
            self.assertNotIn('4,5', ui.info.call_args.args[0])

    def test_missing_local_explanation_preserves_prediction(self):
        p, s = sample()
        p['explanation'] = None
        original = deepcopy(p)
        with patch('dashboard.explanation_view.st') as ui:
            self.assertFalse(render_explanation(p, submission=s))
            self.assertIn('Giải thích chưa khả dụng', ui.info.call_args.args[0])
        self.assertEqual(p, original)

    def test_global_importance_is_separate_and_keeps_provenance(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / 'N34_feature_importance.csv').write_text('feature,importance_mean,importance_std\npriority,2.5,0.4\n', encoding='utf-8')
            (folder / 'N34_feature_importance_metadata.json').write_text(json.dumps({'model': 'RandomForestRegressor', 'input_file': 'training.csv', 'scoring': 'neg_mean_absolute_error'}), encoding='utf-8')
            with patch('dashboard.explanation_view.DATA_DIR', folder), patch('dashboard.explanation_view.st') as ui:
                self.assertTrue(render_global_importance())
                self.assertIn('RandomForestRegressor', ui.write.call_args.args[0])
                self.assertIn('không phải TreeSHAP', ui.info.call_args.args[0])
                frame = ui.dataframe.call_args.args[0]
                self.assertNotIn('Đóng góp (giờ)', frame.columns)
                self.assertEqual(frame['Điểm quan trọng trung bình'].iloc[0], 2.5)

    def test_missing_global_file_is_nonfatal(self):
        with tempfile.TemporaryDirectory() as tmp, patch('dashboard.explanation_view.DATA_DIR', Path(tmp)), patch('dashboard.explanation_view.st') as ui:
            self.assertFalse(render_global_importance())
            ui.info.assert_called_once()


if __name__ == '__main__':
    unittest.main()
