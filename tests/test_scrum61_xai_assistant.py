"""SCRUM-69: Acceptance & unit tests for SCRUM-61 (Vietnamese XAI Summary & High Uncertainty Warning)."""
from copy import deepcopy
import gc
import math
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from dashboard.explanation_view import METHOD, _hours, prepare_explanation, render_explanation
from dashboard.incident_form import CATEGORIES, build_submission
from dashboard.prediction_adapter import predict_incident_with_explanation
from dashboard.xai_summary import build_xai_summary
from dashboard.xai_uncertainty import HIGH_UNCERTAINTY_WIDTH_HOURS, high_uncertainty_width
from src.db_setup import init_db
from src.prediction_service import FEATURE_COLUMNS

ROOT = Path(__file__).resolve().parents[1]
APP_PATH = str(ROOT / "app.py")
REAL_MODE = "Mô hình thật · Lưu SQLite"
DEMO_MODE = "Demo · Chỉ lưu trong phiên"


def make_features(**overrides):
    data = {key: choices[0] for key, choices in CATEGORIES.items()}
    data.update(
        affected_customers_est_at_open=120,
        complexity_est_at_open=3,
        team_backlog_at_open=5,
        distance_to_site_km_est_at_open=12.0,
        vendor_support_expected_at_open=0,
        is_off_hours_at_open=0,
    )
    data.update(overrides)
    return data


def fill_form(app: AppTest, feature_dict: dict) -> None:
    for key, val in feature_dict.items():
        widget = f"input_{key}"
        if key in CATEGORIES:
            app.selectbox(key=widget).select(val)
        elif key in ("vendor_support_expected_at_open", "is_off_hours_at_open"):
            app.checkbox(key=widget).set_value(bool(val))
        else:
            app.number_input(key=widget).set_value(val)


def make_synthetic_prediction(contributions_list, base=10.0, lower=5.0, upper=20.0):
    feats = make_features()
    ttr = base + math.fsum(contributions_list)
    exp = {
        "method": METHOD,
        "base_value_hours": base,
        "reconstructed_ttr_hours": ttr,
        "additivity_error_hours": 0.0,
        "contributions": [
            {"feature": f, "value": feats[f], "contribution_hours": c}
            for f, c in zip(FEATURE_COLUMNS, contributions_list)
        ],
    }
    return (
        {"ttr_hours": ttr, "lower_hours": lower, "upper_hours": upper, "explanation": exp},
        {"ticket_id": "INC-SYN-001", "features": feats},
    )


class Scrum61XaiAssistantTests(unittest.TestCase):
    def test_real_mode_summary_matches_treeshap_table(self):
        """Submit real incident in Live mode and verify XAI summary matches TreeSHAP table values."""
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
            tmp_db = Path(tmp_dir) / "scrum61_live.db"
            init_db(tmp_db)
            feats = make_features(
                priority="P3",
                incident_type="Đường truyền",
                complexity_est_at_open=4,
                distance_to_site_km_est_at_open=25.0,
                vendor_support_expected_at_open=1,
            )

            with patch.dict(os.environ, {"N34_DB_PATH": str(tmp_db)}):
                app = AppTest.from_file(APP_PATH, default_timeout=45).run()
                app.radio(key="task4_mode").set_value(REAL_MODE).run()
                fill_form(app, feats)
                app.button[0].click().run()

            self.assertFalse(app.exception)
            current = app.session_state["task4_live"]["current"]
            pred = current["prediction"]
            sub = current["submission"]
            view = prepare_explanation(pred, sub)

            html = "\n".join(m.value for m in app.markdown)
            self.assertIn("xai-summary", html)
            self.assertIn("Tóm tắt TreeSHAP", html)

            # Verify TTR and diff vs baseline appear accurately
            ttr_str = _hours(view["ttr_hours"])
            self.assertIn(f"TTR dự báo {ttr_str} giờ", html)
            diff = view["ttr_hours"] - view["base_hours"]
            if diff > 0:
                self.assertIn(f"cao hơn mức nền {_hours(diff, signed=True)} giờ", html)
            elif diff < 0:
                self.assertIn(f"thấp hơn mức nền {_hours(abs(diff))} giờ", html)
            else:
                self.assertIn("bằng mức nền", html)

            # Top 3 non-zero TreeSHAP contributors must appear in summary with exact hours
            top3 = sorted(
                (r for r in view["rows"] if r["contribution_hours"] != 0),
                key=lambda r: (-abs(r["contribution_hours"]), r["feature"]),
            )[:3]
            for factor in top3:
                self.assertIn(factor["label"], html)
                self.assertIn(f"{_hours(factor['contribution_hours'], signed=True)} giờ", html)

            gc.collect()

    def test_summary_edge_cases_all_positive_all_negative_zeros_and_html_escape(self):
        """Edge cases: all +, all -, mixed/all 0.0 hours, and XSS HTML escaping."""
        # 1. All positive (with trailing 0.0s)
        pos_contribs = [3.5, 2.0, 1.25] + [0.0] * 12
        p_pos, s_pos = make_synthetic_prediction(pos_contribs, base=10.0)
        summary_pos = build_xai_summary(prepare_explanation(p_pos, s_pos))
        self.assertIn("cao hơn mức nền +6,75 giờ", summary_pos)
        self.assertIn("làm tăng thời gian xử lý dự báo", summary_pos)
        self.assertNotIn("rút ngắn thời gian xử lý dự báo", summary_pos)

        # 2. All negative (with trailing 0.0s)
        neg_contribs = [-4.0, -1.5, -0.5] + [0.0] * 12
        p_neg, s_neg = make_synthetic_prediction(neg_contribs, base=20.0)
        summary_neg = build_xai_summary(prepare_explanation(p_neg, s_neg))
        self.assertIn("thấp hơn mức nền 6,00 giờ", summary_neg)
        self.assertIn("rút ngắn thời gian xử lý dự báo", summary_neg)
        self.assertNotIn("làm tăng thời gian xử lý dự báo", summary_neg)

        # 3. All 0.0 contributions
        zero_contribs = [0.0] * 15
        p_zero, s_zero = make_synthetic_prediction(zero_contribs, base=15.0)
        summary_zero = build_xai_summary(prepare_explanation(p_zero, s_zero))
        self.assertIn("TTR dự báo 15,00 giờ, bằng mức nền.", summary_zero)
        self.assertIn("Không có yếu tố riêng lẻ nào làm thay đổi TTR dự báo so với mức nền.", summary_zero)

        # 4. HTML escaping in summary & waterfall DOM
        p_xss, s_xss = make_synthetic_prediction([5.0] + [0.0] * 14, base=10.0)
        xss_str = '<script>alert("xss")</script>'
        p_xss["explanation"]["contributions"][0]["value"] = xss_str
        s_xss["features"][FEATURE_COLUMNS[0]] = xss_str
        with patch("dashboard.explanation_view.st") as mock_st:
            self.assertTrue(render_explanation(p_xss, submission=s_xss))
            rendered_html = "".join(c.args[0] for c in mock_st.markdown.call_args_list)
        self.assertNotIn("<script>", rendered_html)
        self.assertIn("&lt;script&gt;alert(&quot;xss&quot;)&lt;/script&gt;", rendered_html)

    def test_uncertainty_warning_triggered_and_not_triggered_with_real_model(self):
        """Real model: wide interval (P3 Đường truyền / P4 Phần mềm) triggers warning; narrow (P3 Mạng lõi) does not."""
        # Wide interval case: P3 + Đường truyền (radius ~21.0h -> width ~42.0h >= 36.62h)
        wide_feats = make_features(priority="P3", incident_type="Đường truyền", complexity_est_at_open=5)
        wide_pred = predict_incident_with_explanation(wide_feats)
        wide_width = wide_pred["upper_hours"] - wide_pred["lower_hours"]
        self.assertGreaterEqual(round(wide_width, 2), HIGH_UNCERTAINTY_WIDTH_HOURS)
        self.assertIsNotNone(high_uncertainty_width(wide_pred))

        with patch("dashboard.explanation_view.st") as mock_st:
            self.assertTrue(render_explanation(wide_pred, submission=build_submission(wide_feats)))
            wide_html = "".join(c.args[0] for c in mock_st.markdown.call_args_list)
        self.assertIn("xai-uncertainty", wide_html)
        self.assertIn("Độ bất định dự báo cao", wide_html)

        # Narrow interval case: P3 + Mạng lõi (radius ~10.99h -> width ~21.98h < 36.62h)
        narrow_feats = make_features(priority="P3", incident_type="Mạng lõi", complexity_est_at_open=1)
        narrow_pred = predict_incident_with_explanation(narrow_feats)
        narrow_width = narrow_pred["upper_hours"] - narrow_pred["lower_hours"]
        self.assertLess(round(narrow_width, 2), HIGH_UNCERTAINTY_WIDTH_HOURS)
        self.assertIsNone(high_uncertainty_width(narrow_pred))

        with patch("dashboard.explanation_view.st") as mock_st:
            self.assertTrue(render_explanation(narrow_pred, submission=build_submission(narrow_feats)))
            narrow_html = "".join(c.args[0] for c in mock_st.markdown.call_args_list)
        self.assertNotIn("xai-uncertainty", narrow_html)
        self.assertNotIn("Độ bất định dự báo cao", narrow_html)
        self.assertIn("xai-summary", narrow_html)

    def test_demo_mode_isolation_and_xai_fallback_keeps_ttr_card(self):
        """Demo mode must never show real TreeSHAP summary; XAI error keeps TTR & CI cards intact."""
        # 1. Demo mode isolation via AppTest
        app_demo = AppTest.from_file(APP_PATH, default_timeout=30).run()
        app_demo.radio(key="task4_mode").set_value(DEMO_MODE).run()
        fill_form(app_demo, make_features(priority="P1", incident_type="Phần mềm"))
        app_demo.button[0].click().run()
        self.assertFalse(app_demo.exception)
        demo_html = "\n".join(m.value for m in app_demo.markdown)
        self.assertNotIn('<div class="xai-callout xai-summary"', demo_html)
        self.assertNotIn("Tóm tắt TreeSHAP", demo_html)
        self.assertNotIn('<div class="xai-callout xai-uncertainty"', demo_html)
        self.assertNotIn("Độ bất định dự báo cao", demo_html)
        self.assertTrue(any("MOCK" in info.value for info in app_demo.info))

        # 2. Live mode with explanation missing / failing -> TTR & CI remain, no crash
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp_dir:
            tmp_db = Path(tmp_dir) / "fallback.db"
            init_db(tmp_db)
            feats = make_features(priority="P3", incident_type="Mạng lõi")
            fallback_pred = {
                "ttr_hours": 18.5,
                "lower_hours": 7.51,
                "upper_hours": 29.49,
                "interval_method": "Dynamic empirical absolute residual quantile (Validation)",
                "coverage": 0.9,
                "explanation": None,
                "explanation_error": "Simulated TreeSHAP failure",
                "timings": {"prediction_ms": 5.0, "xai_ms": 1.0},
            }
            with patch.dict(os.environ, {"N34_DB_PATH": str(tmp_db)}), \
                 patch("dashboard.prediction_adapter.prepare_prediction", return_value=10.0), \
                 patch("dashboard.prediction_adapter.predict_incident_with_explanation", return_value=fallback_pred):
                app_fb = AppTest.from_file(APP_PATH, default_timeout=30).run()
                app_fb.radio(key="task4_mode").set_value(REAL_MODE).run()
                fill_form(app_fb, feats)
                app_fb.button[0].click().run()

            self.assertFalse(app_fb.exception)
            fb_html = "\n".join(m.value for m in app_fb.markdown)
            # TTR and confidence interval cards still visible
            self.assertIn("18,50 giờ", fb_html)
            self.assertIn("7,51 – 29,49 giờ", fb_html)
            # No TreeSHAP summary rendered, clean fallback notice shown
            self.assertNotIn("Tóm tắt TreeSHAP", fb_html)
            self.assertTrue(any("Giải thích chưa khả dụng" in info.value for info in app_fb.info))
            gc.collect()


if __name__ == "__main__":
    unittest.main()
