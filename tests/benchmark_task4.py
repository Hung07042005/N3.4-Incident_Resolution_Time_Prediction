"""Real TASK-4 server benchmark; no model/Form/persistence stubs.

Run from the repository root with the model-compatible Python environment:
    .\.venv\Scripts\python.exe tests/benchmark_task4.py --output reports/task4_day3_benchmark.json

AppTest drives the actual form and app on temporary SQLite. Its wall clock is a
server-harness measurement, not browser/network/paint latency.
"""
from __future__ import annotations

import argparse
from contextlib import redirect_stdout
import gc
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import statistics
import sys
import tempfile
from time import perf_counter
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd
import sklearn
import streamlit
import xgboost
from streamlit.testing.v1 import AppTest

from dashboard.backlog import load_backlog, position_of
from dashboard.incident_form import BINARY_FIELDS, CATEGORIES, validate_features
from dashboard.prediction_adapter import VALIDATION_PATH, prepare_prediction
from src.db_setup import init_db, seed_active_tickets
from src.prediction_service import FEATURE_COLUMNS

TIMING_KEYS = ('prediction_ms', 'xai_ms', 'db_write_ms', 'backlog_ms', 'render_ms', 'server_total_ms')


def sha256(path: Path) -> str | None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def summarize(values):
    ordered = sorted(values)
    return {
        'mean_ms': statistics.mean(values),
        'median_ms': statistics.median(values),
        'p95_ms': ordered[math.ceil(len(ordered) * .95) - 1],
        'max_ms': max(values),
        'samples_below_1000_ms': sum(value < 1000 for value in values),
    }


def assert_app_ok(app):
    if app.exception:
        raise AssertionError('Streamlit exception: ' + '; '.join(item.message for item in app.exception))


def main(sample_count=10):
    if not 1 <= sample_count <= 10:
        raise ValueError('samples must be between 1 and 10')
    main_db = ROOT / 'data' / 'itsm_backlog.db'
    model = ROOT / 'models' / 'best_ttr_model.joblib'
    protected_before = {'main_db': sha256(main_db), 'model': sha256(model)}
    records = []
    warmup_started = perf_counter()
    prepare_prediction()
    warmup_ms = (perf_counter() - warmup_started) * 1000
    candidates = pd.read_csv(VALIDATION_PATH).loc[:, list(FEATURE_COLUMNS)].to_dict('records')
    samples = []
    for candidate in candidates:
        try:
            samples.append(validate_features(candidate))
        except ValueError:
            continue
        if len(samples) == sample_count:
            break
    if len(samples) != sample_count:
        raise AssertionError('Not enough valid Validation rows for the official form')
    try:
        with tempfile.TemporaryDirectory(prefix='task4-day3-benchmark-') as folder:
            db = Path(folder) / 'backlog.db'
            init_db(db)
            with redirect_stdout(sys.stderr):
                seed_active_tickets(db_path=db)
            original_count = len(load_backlog(db))
            with patch.dict(os.environ, {'N34_DB_PATH': str(db)}):
                app = AppTest.from_file(str(ROOT / 'app.py'), default_timeout=30).run()
                assert_app_ok(app)
                app.radio(key='task4_mode').set_value('Mô hình thật · Lưu SQLite').run()
                assert_app_ok(app)
                for index, features in enumerate(samples, 1):
                    for key, value in features.items():
                        widget_key = 'input_' + key
                        if key in CATEGORIES:
                            app.selectbox(key=widget_key).select(value)
                        elif key in BINARY_FIELDS:
                            app.checkbox(key=widget_key).set_value(bool(value))
                        else:
                            app.number_input(key=widget_key).set_value(value)
                    started = perf_counter()
                    app.button[0].click().run()
                    harness_ms = (perf_counter() - started) * 1000
                    assert_app_ok(app)
                    state = app.session_state['task4_live']
                    record = state['current']
                    if not record['saved'] or record['is_demo']:
                        raise AssertionError('Real model submission was not saved: ' + str(record.get('save_error')))
                    ticket_id = record['submission']['ticket_id']
                    prediction = record['prediction']
                    exp = prediction.get('explanation')
                    if exp is None:
                        raise AssertionError('Real XAI failed: ' + str(prediction.get('explanation_error')))
                    if set(row['feature'] for row in exp['contributions']) != set(FEATURE_COLUMNS):
                        raise AssertionError('Local XAI must include the original 15 features')
                    if any(row['value'] != record['submission']['features'][row['feature']] for row in exp['contributions']):
                        raise AssertionError('Local XAI inputs do not match this submission')
                    reconstructed = exp['base_value_hours'] + math.fsum(row['contribution_hours'] for row in exp['contributions'])
                    if not math.isclose(reconstructed, prediction['ttr_hours'], rel_tol=0, abs_tol=.001):
                        raise AssertionError('SHAP reconstruction does not match this prediction')
                    backlog = load_backlog(db)
                    if len(backlog) != original_count + index:
                        raise AssertionError('Expected one additional active ticket per submit')
                    position = position_of(backlog, ticket_id)
                    html = ' '.join(item.value for item in app.markdown)
                    if f'{position} / {len(backlog)}' not in html:
                        raise AssertionError('Displayed position does not match sorted backlog')
                    if not any('class="new"' in item.value and ticket_id in item.value for item in app.markdown):
                        raise AssertionError('Latest ticket not highlighted in rendered backlog')
                    db_row = next(row for row in backlog if row['ticket_id'] == ticket_id)
                    if db_row['predicted_ttr_hours'] != prediction['ttr_hours']:
                        raise AssertionError('SQLite prediction lost precision')
                    timings = {key: float(record['timings'][key]) for key in TIMING_KEYS}
                    if any(not math.isfinite(value) or value < 0 for value in timings.values()):
                        raise AssertionError('Invalid measured timing')
                    records.append({
                        'sample': index, 'ticket_id': ticket_id,
                        'ttr_hours': prediction['ttr_hours'], 'rank': position,
                        'backlog_count': len(backlog), 'timings': timings,
                        'apptest_server_harness_ms': harness_ms,
                        'shap_additivity_error_hours': abs(reconstructed - prediction['ttr_hours']),
                    })
                    app.run()
                    assert_app_ok(app)
                    if len(load_backlog(db)) != original_count + index:
                        raise AssertionError('Rerun inserted an extra ticket')
                    if app.session_state['task4_live']['current']['timings'] != timings:
                        raise AssertionError('Rerun overwrote original submit timings')
            gc.collect()
    finally:
        protected_after = {'main_db': sha256(main_db), 'model': sha256(model)}
        if protected_before != protected_after:
            raise AssertionError('Benchmark changed the main database or model')
    return {
        'environment': {'python': platform.python_version(), 'scikit_learn': sklearn.__version__,
                        'xgboost': xgboost.__version__, 'streamlit': streamlit.__version__, 'pandas': pd.__version__},
        'sample_source': 'First valid Validation rows; no model/Form/DB stubs',
        'sample_count': len(records), 'warmup_ms': warmup_ms,
        'measurement_scope': 'Python model, XAI, SQLite, backlog and Streamlit server rendering; excludes browser, network and paint',
        'browser_end_to_end_verified': False,
        'summary': {key: summarize([record['timings'][key] for record in records]) for key in TIMING_KEYS},
        'apptest_server_harness': summarize([record['apptest_server_harness_ms'] for record in records]),
        'max_shap_additivity_error_hours': max(record['shap_additivity_error_hours'] for record in records),
        'main_database_and_model_unchanged': protected_before == protected_after,
        'protected_sha256_before': protected_before,
        'protected_sha256_after': protected_after,
        'samples': records,
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--samples', type=int, default=10)
    parser.add_argument('--output', type=Path, help='Optional JSON report path')
    arguments = parser.parse_args()
    report = main(arguments.samples)
    body = json.dumps(report, ensure_ascii=False, indent=2)
    if arguments.output:
        arguments.output.parent.mkdir(parents=True, exist_ok=True)
        arguments.output.write_text(body + '\n', encoding='utf-8')
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    print(body)
