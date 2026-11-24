"""Explicit demo fixtures and pure queue operations. No database access."""
from datetime import datetime, timedelta
from uuid import uuid4

SCENARIOS = {"Nhanh · 4,5 giờ": (4.5, 3.8, 5.2),
             "Trung bình · 18 giờ": (18.0, 14.0, 22.0),
             "Phức tạp · 30 giờ": (30.0, 25.0, 36.0)}


def mock_predict(scenario):
    ttr, lower, upper = SCENARIOS[scenario]
    return dict(ttr_hours=ttr, lower_hours=lower, upper_hours=upper,
                interval_method="MOCK – Minh họa, chưa kiểm định", coverage=None)


def initial_queue(now):
    specs = [("P1", "Mạng lõi", "Bắc", 8.5), ("P2", "Truyền dẫn", "Trung", 18.0),
             ("P2", "Thiết bị truy nhập", "Nam", 6.0), ("P3", "Đường truyền", "Bắc", 30.0),
             ("P4", "Thiết bị truy nhập", "Nam", 4.5)]
    return [dict(ticket_id=f"DEMO-{i:03}", priority=p, incident_type=kind, region=region,
                 open_time=(now-timedelta(hours=6-i)).isoformat(sep=" ", timespec="seconds"),
                 status="In Progress" if i % 2 else "Open", predicted_ttr_hours=ttr,
                 lower_hours=[6.0, 14.0, 4.0, 25.0, 3.8][i-1],
                 upper_hours=[11.0, 22.0, 8.0, 36.0, 5.2][i-1],
                 interval_method='MOCK — Khoảng minh họa, chưa kiểm định')
            for i, (p, kind, region, ttr) in enumerate(specs, 1)]


def sorted_queue(tickets):
    return sorted(tickets, key=lambda r: (int(r["priority"][1:]),
                                        datetime.fromisoformat(r["open_time"]), r["ticket_id"]))


def commit_submission(state, submission, prediction):
    """Idempotent within this session; called only after successful submit."""
    if submission["submission_id"] in state["processed"]:
        return
    ticket = {k: v for k, v in submission.items() if k != "submission_id"}
    ticket.update(status="Open", predicted_ttr_hours=prediction["ttr_hours"])
    state["tickets"] = state["tickets"] + [ticket]
    state["processed"] = state["processed"] | {submission["submission_id"]}
    state["current"] = dict(ticket=ticket, prediction=prediction)


def new_id():
    return uuid4().hex
