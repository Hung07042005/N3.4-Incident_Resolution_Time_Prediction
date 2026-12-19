"""SCRUM-72: Backlog sorting acceptance tests."""

import csv
import unittest
from copy import deepcopy
from io import BytesIO, StringIO

from openpyxl import load_workbook

from dashboard.backlog import (
    backlog_csv,
    backlog_excel,
    search_backlog,
    sort_backlog,
)


def sample_rows():
    return [
        {
            "ticket_id": "INC-P4-LONG",
            "priority": "P4",
            "region": "North",
            "status": "Open",
            "predicted_ttr_hours": 50.0,
            "open_time": "2026-11-01 08:00:00",
        },
        {
            "ticket_id": "INC-P1-SHORT",
            "priority": "P1",
            "region": "North",
            "status": "Open",
            "predicted_ttr_hours": 5.0,
            "open_time": "2026-11-01 09:00:00",
        },
        {
            "ticket_id": "INC-P2-MEDIUM",
            "priority": "P2",
            "region": "South",
            "status": "In Progress",
            "predicted_ttr_hours": 20.0,
            "open_time": "2026-11-01 10:00:00",
        },
    ]


class Scrum72SortingTests(unittest.TestCase):

    def test_both_ranking_modes_and_positions(self):
        rows = sample_rows()
        original = deepcopy(rows)

        ttr = sort_backlog(rows, mode="ttr_desc")
        priority = sort_backlog(rows, mode="priority_first")

        self.assertEqual(
            [row["ticket_id"] for row in ttr],
            ["INC-P4-LONG", "INC-P2-MEDIUM", "INC-P1-SHORT"],
        )

        self.assertEqual(
            [row["ticket_id"] for row in priority],
            ["INC-P1-SHORT", "INC-P2-MEDIUM", "INC-P4-LONG"],
        )

        for ranked in (ttr, priority):
            self.assertEqual(
                [row["position"] for row in ranked],
                [1, 2, 3],
            )
            self.assertEqual(
                [row["rank"] for row in ranked],
                [1, 2, 3],
            )

        self.assertEqual(rows, original)

    def test_filter_preserves_global_position(self):
        rows = sample_rows()

        expected_positions = {
            "ttr_desc": 3,
            "priority_first": 1,
        }

        for mode, expected_position in expected_positions.items():
            with self.subTest(mode=mode):
                ranked = sort_backlog(rows, mode=mode)

                visible = search_backlog(
                    ranked,
                    "",
                    priorities=["P1"],
                    regions=["North"],
                    statuses=["Open"],
                )

                self.assertEqual(len(visible), 1)
                self.assertEqual(
                    visible[0]["ticket_id"],
                    "INC-P1-SHORT",
                )
                self.assertEqual(
                    visible[0]["position"],
                    expected_position,
                )

    def test_csv_excel_follow_selected_ranking(self):
        for mode in ("ttr_desc", "priority_first"):
            with self.subTest(mode=mode):
                ranked = sort_backlog(
                    sample_rows(),
                    mode=mode,
                )

                expected = [
                    (row["position"], row["ticket_id"])
                    for row in ranked
                ]

                csv_data = backlog_csv(ranked)

                self.assertTrue(
                    csv_data.startswith(b"\xef\xbb\xbf")
                )

                csv_rows = list(
                    csv.reader(
                        StringIO(csv_data.decode("utf-8-sig"))
                    )
                )

                csv_result = [
                    (int(row[0]), row[1])
                    for row in csv_rows[1:]
                ]

                self.assertEqual(csv_result, expected)

                workbook = load_workbook(
                    BytesIO(backlog_excel(ranked)),
                    read_only=True,
                    data_only=True,
                )

                try:
                    excel_result = [
                        (int(row[0]), row[1])
                        for row in list(workbook.active.values)[1:]
                    ]
                finally:
                    workbook.close()

                self.assertEqual(excel_result, expected)

    def test_same_priority_descending_and_missing_ttr_last_within_group(self):
        rows = sample_rows() + [
            {
                "ticket_id": "INC-P1-HIGHER",
                "priority": "P1",
                "region": "North",
                "status": "Open",
                "predicted_ttr_hours": 18.0,
                "open_time": "2026-11-01 09:30:00",
            },
            {
                "ticket_id": "INC-P1-NONE",
                "priority": "P1",
                "region": "North",
                "status": "Open",
                "predicted_ttr_hours": None,
                "open_time": "2026-11-01 07:00:00",
            },
        ]
        prio = sort_backlog(rows, mode="priority_first")
        self.assertEqual(
            [r["ticket_id"] for r in prio],
            ["INC-P1-HIGHER", "INC-P1-SHORT", "INC-P1-NONE", "INC-P2-MEDIUM", "INC-P4-LONG"],
        )
        ttr = sort_backlog(rows, mode="ttr_desc")
        self.assertEqual(
            [r["ticket_id"] for r in ttr],
            ["INC-P4-LONG", "INC-P2-MEDIUM", "INC-P1-HIGHER", "INC-P1-SHORT", "INC-P1-NONE"],
        )

    def test_filtered_csv_excel_preserve_global_positions_in_both_modes(self):
        rows = sample_rows()
        for mode, expected_pos in (("ttr_desc", 3), ("priority_first", 1)):
            with self.subTest(mode=mode):
                ranked = sort_backlog(rows, mode=mode)
                visible = search_backlog(ranked, "P1", priorities=["P1"], regions=["North"], statuses=["Open"])
                csv_rows = list(csv.reader(StringIO(backlog_csv(visible).decode("utf-8-sig"))))
                self.assertEqual([(int(r[0]), r[1]) for r in csv_rows[1:]], [(expected_pos, "INC-P1-SHORT")])
                wb = load_workbook(BytesIO(backlog_excel(visible)), read_only=True, data_only=True)
                try:
                    xlsx_rows = list(wb.active.values)[1:]
                    self.assertEqual([(int(r[0]), r[1]) for r in xlsx_rows], [(expected_pos, "INC-P1-SHORT")])
                finally:
                    wb.close()

class Scrum72DemoAppTests(unittest.TestCase):

    def test_demo_sort_switch_preserves_filter_and_table(self):
        from hashlib import sha256
        from pathlib import Path
        from streamlit.testing.v1 import AppTest

        from dashboard.backlog import active_demo_rows

        root = Path(__file__).resolve().parents[1]
        db = root / "data" / "itsm_backlog.db"
        before = sha256(db.read_bytes()).hexdigest()

        app = AppTest.from_file(
            str(root / "app.py"),
            default_timeout=60,
        ).run()

        self.assertFalse(app.exception)
        self.assertEqual(
            app.radio(key="backlog_sort_demo").value,
            "ttr_desc",
        )

        app.multiselect(
            key="backlog_priority_demo"
        ).set_value(["P1"]).run()

        self.assertFalse(app.exception)

        for mode in ("priority_first", "ttr_desc"):
            app.radio(
                key="backlog_sort_demo"
            ).set_value(mode).run()

            self.assertFalse(app.exception)
            self.assertEqual(
                app.multiselect(
                    key="backlog_priority_demo"
                ).value,
                ["P1"],
            )

            state = app.session_state["task4_demo"]

            ranked = active_demo_rows(
                state,
                mode=mode,
            )

            visible = search_backlog(
                ranked,
                "",
                priorities=["P1"],
            )

            tables = [
                element.value
                for element in app.markdown
                if "queue-table" in element.value
                and "<tbody>" in element.value
            ]

            self.assertTrue(tables)

            html = tables[0]
            previous_index = -1

            for row in visible:
                index = html.find(row["ticket_id"])

                self.assertGreater(index, previous_index)
                self.assertIn(
                    f'<td>{row["position"]}</td>',
                    html,
                )

                previous_index = index

        after = sha256(db.read_bytes()).hexdigest()
        self.assertEqual(before, after)

class Scrum72SQLiteAppTests(unittest.TestCase):

    def test_sqlite_sort_switch_preserves_filter_and_positions(self):
        import os
        import tempfile
        from hashlib import sha256
        from pathlib import Path
        from unittest.mock import patch

        from streamlit.testing.v1 import AppTest
        from src.db_setup import init_db
        from src.db_manager import insert_new_incident
        from dashboard.backlog import load_backlog

        root = Path(__file__).resolve().parents[1]
        original_db = root / "data" / "itsm_backlog.db"
        original_hash = sha256(original_db.read_bytes()).hexdigest()

        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "scrum72.db"
            init_db(db)

            for row in sample_rows():
                insert_new_incident(row, db)

            with patch.dict(os.environ, {"N34_DB_PATH": str(db)}):
                app = AppTest.from_file(
                    str(root / "app.py"),
                    default_timeout=60,
                ).run()

                self.assertFalse(app.exception)

                live_option = app.radio(
                    key="task4_mode"
                ).options[1]

                app.radio(
                    key="task4_mode"
                ).set_value(live_option).run()

                self.assertFalse(app.exception)

                for mode, expected_ids in (
                    (
                        "priority_first",
                        [
                            "INC-P1-SHORT",
                            "INC-P2-MEDIUM",
                            "INC-P4-LONG",
                        ],
                    ),
                    (
                        "ttr_desc",
                        [
                            "INC-P4-LONG",
                            "INC-P2-MEDIUM",
                            "INC-P1-SHORT",
                        ],
                    ),
                                ):
                    with self.subTest(mode=mode):
                        # Clear the previous filter before checking all rows.
                        app.multiselect(
                            key="backlog_priority_live"
                        ).set_value([]).run()

                        self.assertFalse(app.exception)

                        app.radio(
                            key="backlog_sort_live"
                        ).set_value(mode).run()

                        self.assertFalse(app.exception)

                        ranked = load_backlog(db, mode=mode)

                        self.assertEqual(
                            [row["ticket_id"] for row in ranked],
                            expected_ids,
                        )

                        self.assertEqual(
                            [row["position"] for row in ranked],
                            [1, 2, 3],
                        )

                        tables = [
                            element.value
                            for element in app.markdown
                            if "queue-table" in element.value
                            and "<tbody>" in element.value
                        ]

                        self.assertTrue(tables)

                        html = tables[0]
                        previous_index = -1

                        for position, ticket_id in enumerate(
                            expected_ids, 1
                        ):
                            index = html.find(ticket_id)

                            self.assertGreater(
                                index,
                                previous_index,
                            )

                            self.assertIn(
                                f"<td>{position}</td>",
                                html,
                            )

                            previous_index = index
                        # Apply P1 filter after ranking the full queue.
                        app.multiselect(
                            key="backlog_priority_live"
                        ).set_value(["P1"]).run()

                        self.assertFalse(app.exception)

                        self.assertEqual(
                            app.multiselect(
                                key="backlog_priority_live"
                            ).value,
                            ["P1"],
                        )

                        filtered_tables = [
                            element.value
                            for element in app.markdown
                            if "queue-table" in element.value
                            and "<tbody>" in element.value
                        ]

                        self.assertTrue(filtered_tables)

                        filtered_html = filtered_tables[0]

                        self.assertIn(
                            "INC-P1-SHORT",
                            filtered_html,
                        )

                        self.assertNotIn(
                            "INC-P2-MEDIUM",
                            filtered_html,
                        )

                        self.assertNotIn(
                            "INC-P4-LONG",
                            filtered_html,
                        )

                        expected_position = (
                            1 if mode == "priority_first" else 3
                        )

                        self.assertIn(
                            f"<td>{expected_position}</td>",
                            filtered_html,
                        )

        self.assertEqual(
            sha256(original_db.read_bytes()).hexdigest(),
            original_hash,
        )

class Scrum72PositionCardTests(unittest.TestCase):

    def test_position_card_follows_selected_ranking(self):
        import re
        from hashlib import sha256
        from pathlib import Path

        from streamlit.testing.v1 import AppTest
        from dashboard.demo import SCENARIOS, mock_predict

        root = Path(__file__).resolve().parents[1]
        db = root / "data" / "itsm_backlog.db"
        before = sha256(db.read_bytes()).hexdigest()

        app = AppTest.from_file(
            str(root / "app.py"),
            default_timeout=60,
        ).run()

        self.assertFalse(app.exception)

        state = app.session_state["task4_demo"]

        state["current"] = {
            "submission": {
                "ticket_id": "DEMO-001",
                "priority": "P1",
            },
            "prediction": mock_predict(next(iter(SCENARIOS))),
            "saved": True,
            "save_error": None,
            "timings": {},
        }

        for mode, expected_position in (
            ("priority_first", 1),
            ("ttr_desc", 3),
        ):
            with self.subTest(mode=mode):
                app.radio(
                    key="backlog_sort_demo"
                ).set_value(mode).run()

                self.assertFalse(app.exception)

                cards = [
                    element.value
                    for element in app.markdown
                    if 'class="position-strip"' in element.value
                ]

                self.assertTrue(cards)

                match = re.search(
                    r'class="position-value">\s*(\d+)\s*/\s*(\d+)',
                    cards[0],
                )

                self.assertIsNotNone(match)

                self.assertEqual(
                    (int(match.group(1)), int(match.group(2))),
                    (expected_position, 5),
                )

        self.assertEqual(
            sha256(db.read_bytes()).hexdigest(),
            before,
        )