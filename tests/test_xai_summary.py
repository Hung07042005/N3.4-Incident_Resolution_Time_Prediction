"""SCRUM-61: Unit tests for Vietnamese TreeSHAP summaries."""

import unittest
from copy import deepcopy

from dashboard.xai_summary import build_xai_summary


def sample_view(contributions=None):
    """Create normalized XAI data for isolated unit tests."""
    if contributions is None:
        contributions = [6.4, 3.2, -1.5, 0.5]

    rows = [
        {
            "feature": f"feature_{index}",
            "label": f"Yếu tố {index}",
            "value": f"Giá trị {index}",
            "contribution_hours": contribution,
        }
        for index, contribution in enumerate(contributions)
    ]

    return {
        "ticket_id": "INC-TEST",
        "base_hours": 28.7,
        "ttr_hours": 36.5,
        "rows": rows,
    }


class XAISummaryTests(unittest.TestCase):

    def test_vietnamese_summary(self):
        text = build_xai_summary(sample_view())

        self.assertIn("36,50 giờ", text)
        self.assertIn("+7,80 giờ", text)
        self.assertIn("Yếu tố 0", text)
        self.assertIn("+6,40 giờ", text)
        self.assertIn("Yếu tố 1", text)
        self.assertIn("+3,20 giờ", text)
        self.assertIn("Yếu tố 2", text)
        self.assertIn("−1,50 giờ", text)

    def test_summary_has_two_or_three_sentences(self):
        text = build_xai_summary(sample_view())

        sentences = [
            sentence.strip()
            for sentence in text.split(".")
            if sentence.strip()
        ]

        self.assertGreaterEqual(len(sentences), 2)
        self.assertLessEqual(len(sentences), 3)

    def test_only_three_factors_selected(self):
        text = build_xai_summary(sample_view())

        self.assertIn("Yếu tố 0", text)
        self.assertIn("Yếu tố 1", text)
        self.assertIn("Yếu tố 2", text)
        self.assertNotIn("Yếu tố 3", text)

    def test_top_three_not_replaced_by_weaker_opposite_factor(self):
        view = sample_view([8.0, 5.0, 4.0, -2.0])

        text = build_xai_summary(view)

        self.assertIn("Yếu tố 0", text)
        self.assertIn("Yếu tố 1", text)
        self.assertIn("Yếu tố 2", text)
        self.assertNotIn("Yếu tố 3", text)

        self.assertIn("làm tăng", text)
        self.assertNotIn("rút ngắn", text)

    def test_all_zero_contributions(self):
        view = sample_view([0.0, 0.0, 0.0])
        view["base_hours"] = 36.5

        text = build_xai_summary(view)

        self.assertIn("bằng mức nền", text)
        self.assertIn("Không có yếu tố riêng lẻ", text)

    def test_only_positive_contributions(self):
        text = build_xai_summary(
            sample_view([5.0, 3.0, 1.0])
        )

        self.assertIn("làm tăng", text)
        self.assertNotIn("rút ngắn", text)

    def test_only_negative_contributions(self):
        text = build_xai_summary(
            sample_view([-5.0, -3.0, -1.0])
        )

        self.assertIn("rút ngắn", text)
        self.assertNotIn("làm tăng", text)

    def test_input_not_mutated(self):
        view = sample_view()
        original = deepcopy(view)

        build_xai_summary(view)

        self.assertEqual(view, original)

    def test_invalid_input_rejected(self):
        invalid_inputs = [
            None,
            {},
            [],
            {"base_hours": 1.0, "ttr_hours": 2.0, "rows": []},
        ]

        for value in invalid_inputs:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    build_xai_summary(value)

    def test_nonfinite_contributions_rejected(self):
        for value in [float("nan"), float("inf"), True]:
            view = sample_view([value])

            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    build_xai_summary(view)

    def test_small_contributions_not_rounded_before_selection(self):
        view = sample_view([0.0001, -0.0002, 0.0003, 0.0])

        text = build_xai_summary(view)

        self.assertIn("Yếu tố 2", text)
        self.assertIn("Yếu tố 1", text)
        self.assertIn("Yếu tố 0", text)
        self.assertNotIn("Yếu tố 3", text)


if __name__ == "__main__":
    unittest.main()