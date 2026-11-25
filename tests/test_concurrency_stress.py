from __future__ import annotations

"""SCRUM-48 (TEST-SCRUM-PERF): SQLite Concurrency, Latency Benchmark & Fault Tolerance Tests.

Chạy bằng môi trường chuẩn của dự án (scikit-learn==1.7.2):
    .\\.venv\\Scripts\\python.exe -m pytest tests/test_concurrency_stress.py -v -s
"""

from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
import gc
import math
import os
from pathlib import Path
import random
import shutil
import sqlite3
import stat
import statistics
import sys
from time import perf_counter, sleep
from unittest.mock import patch

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dashboard.backlog import load_backlog, save_submission_once
from dashboard.incident_form import validate_features
from dashboard.prediction_adapter import VALIDATION_PATH, prepare_prediction
from src import db_manager, explanation_service, prediction_service
from src.db_setup import init_db

SCHEMA_SQL_PATH = ROOT / "sql" / "incidents_schema.sql"


def _init_isolated_db(db_path: Path, enable_wal: bool = True) -> None:
    """Khởi tạo database cô lập từ schema chuẩn của dự án và đóng handle ngay sau khi tạo."""
    if SCHEMA_SQL_PATH.is_file():
        db_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(db_path)) as conn, conn:
            if enable_wal:
                conn.execute("PRAGMA journal_mode=WAL;")
                conn.execute("PRAGMA synchronous=NORMAL;")
            conn.executescript(SCHEMA_SQL_PATH.read_text(encoding="utf-8"))
    else:
        init_db(db_path)
        if enable_wal:
            with closing(sqlite3.connect(db_path)) as conn, conn:
                conn.execute("PRAGMA journal_mode=WAL;")


def _load_valid_feature_samples(count: int = 30) -> list[dict]:
    """Lấy mẫu sự cố hợp lệ từ Validation set theo đúng 15 đặc trưng đầu vào."""
    df = pd.read_csv(VALIDATION_PATH)
    records = df.loc[:, list(prediction_service.FEATURE_COLUMNS)].to_dict("records")
    samples: list[dict] = []
    while len(samples) < count:
        for row in records:
            try:
                samples.append(validate_features(row))
                if len(samples) == count:
                    break
            except ValueError:
                continue
    return samples


def _build_incident_payload(index: int, features: dict, predicted_ttr: float | None = None) -> dict:
    """Tạo dict bản ghi khớp schema bảng incidents trong src/db_manager.py."""
    minute = index % 60
    second = (index * 7) % 60
    return {
        "ticket_id": f"INC-STRESS-{index:04d}",
        "open_time": f"2026-11-25 10:{minute:02d}:{second:02d}",
        "priority": features["priority"],
        "incident_type": features["incident_type"],
        "region": features["region"],
        "network_layer": features["network_layer"],
        "affected_customers_est_at_open": int(features["affected_customers_est_at_open"]),
        "team_backlog_at_open": int(features["team_backlog_at_open"]),
        "status": "Open",
        "predicted_ttr_hours": predicted_ttr if predicted_ttr is not None else round(4.5 + (index % 17) * 2.15, 4),
    }


@pytest.fixture()
def isolated_db(tmp_path: Path) -> Path:
    """Tạo bản sao cô lập của itsm_backlog.db để không làm bẩn dữ liệu gốc."""
    db_path = tmp_path / "itsm_backlog_stress.db"
    _init_isolated_db(db_path, enable_wal=True)
    return db_path


# ==============================================================================
# KỊCH BẢN 1: KIỂM THỬ TẢI & GỬI DỮ LIỆU ĐỒNG THỜI (CONCURRENCY / STRESS TEST)
# ==============================================================================
@pytest.mark.parametrize("concurrent_tickets,window_sec", [(10, 3.0), (20, 4.0), (30, 5.0)])
def test_sqlite_concurrency_stress(isolated_db: Path, concurrent_tickets: int, window_sec: float):
    """Mô phỏng 10–30 sự cố gửi đồng thời trong 3–5s vào SQLite:
    - Không phát sinh sqlite3.OperationalError: database is locked
    - 100% ticket được ghi nhận, không rơi rụng bản ghi
    - Toàn bộ hàng đợi có Rank duy nhất từ 1 đến N
    """
    samples = _load_valid_feature_samples(concurrent_tickets)
    payloads = [_build_incident_payload(i + 1, samples[i]) for i in range(concurrent_tickets)]

    rng = random.Random(48)
    jitters = [rng.uniform(0.0, min(window_sec * 0.4, 1.5)) for _ in range(concurrent_tickets)]

    orig_connect = sqlite3.connect

    def _connect_with_timeout(database, *args, **kwargs):
        kwargs.setdefault("timeout", 10.0)
        return orig_connect(database, *args, **kwargs)

    def _worker(idx: int, item: dict) -> float:
        sleep(jitters[idx])
        t0 = perf_counter()
        db_manager.insert_new_incident(item, db_path=isolated_db)
        return (perf_counter() - t0) * 1000.0

    locked_errors: list[str] = []
    other_errors: list[str] = []
    write_latencies_ms: list[float] = []

    with patch("src.db_manager.sqlite3.connect", side_effect=_connect_with_timeout):
        with ThreadPoolExecutor(max_workers=concurrent_tickets) as executor:
            futures = {
                executor.submit(_worker, i, payload): payload["ticket_id"]
                for i, payload in enumerate(payloads)
            }
            for future in as_completed(futures):
                tid = futures[future]
                try:
                    write_latencies_ms.append(future.result())
                except sqlite3.OperationalError as exc:
                    if "locked" in str(exc).lower():
                        locked_errors.append(f"{tid}: {exc}")
                    else:
                        other_errors.append(f"{tid}: {exc}")
                except Exception as exc:
                    other_errors.append(f"{tid}: {exc}")

    assert not locked_errors, f"Phát hiện lỗi database is locked: {locked_errors}"
    assert not other_errors, f"Phát hiện lỗi ghi dữ liệu đồng thời: {other_errors}"

    with closing(sqlite3.connect(isolated_db)) as conn:
        total_rows = conn.execute("SELECT COUNT(*) FROM incidents").fetchone()[0]
    assert total_rows == concurrent_tickets, (
        f"Mất dữ liệu khi ghi đồng thời: gửi {concurrent_tickets}, lưu {total_rows}"
    )

    ranked_backlog = prediction_service.get_ranked_backlog(db_path=isolated_db)
    assert len(ranked_backlog) == concurrent_tickets

    ranks = [row["rank"] for row in ranked_backlog]
    assert ranks == list(range(1, concurrent_tickets + 1)), f"Rank không liên tục 1..N: {ranks}"
    assert len(set(ranks)) == concurrent_tickets, "Phát hiện trùng lặp thứ hạng (Rank)!"

    for prev_row, curr_row in zip(ranked_backlog, ranked_backlog[1:]):
        assert prev_row["predicted_ttr_hours"] >= curr_row["predicted_ttr_hours"]


# ==============================================================================
# KỊCH BẢN 2: ĐO LƯỜNG THỜI GIAN PHẢN HỒI & HIỆU NĂNG (END-TO-END BENCHMARK)
# ==============================================================================
def test_end_to_end_latency_benchmark(isolated_db: Path):
    """Đo hiệu năng từng khâu (ms) trên 10 ticket thực tế sau warm-up:
    - XGBoost prediction <= 50 ms/ticket
    - TreeSHAP explanation <= 150 ms/ticket
    - SQLite write & rank recalculation <= 100 ms/ticket
    - Tổng thời gian chờ UI (server end-to-end) < 1500 ms (1.5s)
    """
    samples = _load_valid_feature_samples(35)
    for i in range(25):
        db_manager.insert_new_incident(_build_incident_payload(i + 1, samples[i]), db_path=isolated_db)

    prepare_prediction()

    xgb_ms_list: list[float] = []
    shap_ms_list: list[float] = []
    db_rank_ms_list: list[float] = []
    e2e_ms_list: list[float] = []

    for idx, features in enumerate(samples[25:35], start=101):
        e2e_start = perf_counter()

        t0 = perf_counter()
        pred_ttr = prediction_service.predict_incident_ttr(features)
        xgb_ms = (perf_counter() - t0) * 1000.0

        t1 = perf_counter()
        exp = explanation_service.explain_incident(features, predicted_ttr=pred_ttr)
        shap_ms = (perf_counter() - t1) * 1000.0
        assert math.isclose(exp["reconstructed_ttr_hours"], pred_ttr, abs_tol=1e-3)

        t2 = perf_counter()
        incident_row = _build_incident_payload(idx, features, predicted_ttr=pred_ttr)
        db_manager.insert_new_incident(incident_row, db_path=isolated_db)
        ranked = prediction_service.rank_in_backlog(incident_row["ticket_id"], db_path=isolated_db)
        db_rank_ms = (perf_counter() - t2) * 1000.0

        e2e_ms = (perf_counter() - e2e_start) * 1000.0
        assert any(r["ticket_id"] == incident_row["ticket_id"] for r in ranked)

        xgb_ms_list.append(xgb_ms)
        shap_ms_list.append(shap_ms)
        db_rank_ms_list.append(db_rank_ms)
        e2e_ms_list.append(e2e_ms)

    mean_xgb = statistics.mean(xgb_ms_list)
    mean_shap = statistics.mean(shap_ms_list)
    mean_db_rank = statistics.mean(db_rank_ms_list)
    mean_e2e = statistics.mean(e2e_ms_list)

    print(
        f"\n[BENCHMARK SCRUM-48] "
        f"XGBoost={mean_xgb:.2f}ms (max {max(xgb_ms_list):.2f}ms) | "
        f"TreeSHAP={mean_shap:.2f}ms (max {max(shap_ms_list):.2f}ms) | "
        f"SQLite+Rank={mean_db_rank:.2f}ms (max {max(db_rank_ms_list):.2f}ms) | "
        f"E2E={mean_e2e:.2f}ms (max {max(e2e_ms_list):.2f}ms)"
    )

    assert mean_xgb <= 50.0, f"XGBoost trung bình vượt ngưỡng 50ms: {mean_xgb:.2f}ms"
    assert mean_shap <= 150.0, f"TreeSHAP trung bình vượt ngưỡng 150ms: {mean_shap:.2f}ms"
    assert mean_db_rank <= 100.0, f"SQLite + Rank vượt ngưỡng 100ms: {mean_db_rank:.2f}ms"
    assert max(e2e_ms_list) < 1500.0, f"Tổng thời gian chờ vượt 1.5s: {max(e2e_ms_list):.2f}ms"


# ==============================================================================
# KỊCH BẢN 3: KIỂM THỬ KHẢ NĂNG PHỤC HỒI KHI CSDL GẶP SỰ CỐ (FAULT TOLERANCE)
# ==============================================================================
def test_fault_tolerance_missing_and_readonly_db(tmp_path: Path):
    """Kiểm thử khả năng chịu lỗi khi file itsm_backlog.db bị xóa tạm hoặc khóa quyền ghi:
    - Tầng persistence bắt lỗi an toàn, trả về thông báo thân thiện
    - Giao diện Streamlit không sập màn hình trắng (không có app.exception)
    """
    samples = _load_valid_feature_samples(2)
    missing_db = tmp_path / "deleted_itsm_backlog.db"

    state: dict = {"current": None, "submission_results": {}, "error": None}
    submission = {
        "submission_id": "SUB-FAULT-001",
        "ticket_id": "INC-FAULT-001",
        "open_time": "2026-11-25 11:00:00",
        "priority": samples[0]["priority"],
        "features": samples[0],
    }
    prediction = {
        "ttr_hours": 14.5,
        "lower_hours": 10.0,
        "upper_hours": 19.0,
        "interval_method": "Conformal",
    }

    rec = save_submission_once(state, submission, prediction, demo=False, db_path=missing_db)
    assert rec["saved"] is False
    assert rec["save_error"] is not None and "Chưa có database" in rec["save_error"]

    with patch.dict(os.environ, {"N34_DB_PATH": str(missing_db)}):
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
        app.radio(key="task4_mode").set_value("Mô hình thật · Lưu SQLite").run()
        assert not app.exception, f"Streamlit bị sập khi thiếu DB: {app.exception}"
        error_messages = [err.value for err in app.error]
        assert any("Không thể đọc hàng đợi SQLite" in msg for msg in error_messages)

    ro_db = tmp_path / "readonly_itsm_backlog.db"
    _init_isolated_db(ro_db, enable_wal=False)
    ro_db.chmod(stat.S_IREAD)
    try:
        rec_ro = save_submission_once(
            state,
            {**submission, "submission_id": "SUB-FAULT-002", "ticket_id": "INC-FAULT-002"},
            prediction,
            demo=False,
            db_path=ro_db,
        )
        assert rec_ro["saved"] is False
        assert rec_ro["save_error"] is not None
        assert "Không lưu được" in rec_ro["save_error"]
    finally:
        ro_db.chmod(stat.S_IREAD | stat.S_IWRITE)


def test_fault_tolerance_backup_recovery(tmp_path: Path):
    """Kiểm thử phục hồi dữ liệu từ file backup (.db.bak):
    - Xóa file DB đang chạy, khôi phục từ bản backup
    - Hệ thống tự nhận diện, nạp lại đúng số lượng ticket và tính lại Rank chính xác
    """
    active_db = tmp_path / "itsm_backlog.db"
    backup_db = tmp_path / "itsm_backlog_backup.db.bak"
    _init_isolated_db(active_db, enable_wal=False)

    samples = _load_valid_feature_samples(5)
    for i, feat in enumerate(samples, start=1):
        db_manager.insert_new_incident(_build_incident_payload(i, feat), db_path=active_db)

    expected_backlog = load_backlog(active_db)
    assert len(expected_backlog) == 5

    shutil.copy2(active_db, backup_db)
    gc.collect()
    active_db.unlink()
    assert not active_db.exists()

    with pytest.raises(FileNotFoundError):
        load_backlog(active_db)

    shutil.copy2(backup_db, active_db)
    recovered_backlog = load_backlog(active_db)

    assert len(recovered_backlog) == len(expected_backlog)
    assert [r["ticket_id"] for r in recovered_backlog] == [r["ticket_id"] for r in expected_backlog]
    assert [r["rank"] for r in recovered_backlog] == [1, 2, 3, 4, 5]


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v", "-s"]))