"""Create a reproducible simulation CSV without modifying source data."""

import csv
from collections import Counter
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "data" / "N34_Test_Set.csv"
OUTPUT = ROOT / "data" / "N34_Test_Set_with_status.csv"
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def prepare_status(source=SOURCE, output=OUTPUT):
    """Fail before writing on malformed rows, duplicate IDs or invalid dates.

    Active IDs are sorted lexicographically: even ranks Open, odd ranks
    In Progress. Original row order and all source field strings are preserved.
    The cutoff is the latest open_time, ensuring every ticket has a status.
    Existing status is replaced; all other columns are preserved.
    No actual TTR or prediction column is read to calculate status.
    """
    source, output = Path(source), Path(output)
    if source.resolve() == output.resolve():
        raise ValueError("Output must differ from source")
    original = source.read_bytes()
    with source.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, strict=True)
        fields = reader.fieldnames or []
        rows = list(reader)
    if (len(fields) != len(set(fields))
            or not {"ticket_id", "open_time", "resolved_at"}.issubset(fields)):
        raise ValueError("Source requires unique headers and time fields")
    errors, history, seen = [], [], set()
    for line, row in enumerate(rows, start=2):
        if None in row or any(value is None for value in row.values()):
            errors.append(f"Line {line}: malformed CSV row")
            continue
        ticket = row["ticket_id"]
        if not ticket.strip() or ticket.strip() in seen:
            errors.append(f"Line {line}: empty or duplicate ticket_id {ticket!r}")
        seen.add(ticket.strip())
        try:
            opened = datetime.strptime(row["open_time"], TIME_FORMAT)
            resolved = datetime.strptime(row["resolved_at"], TIME_FORMAT)
            if resolved < opened:
                raise ValueError("resolved_at precedes open_time")
        except ValueError as exc:
            errors.append(f"Line {line}: invalid timestamp ({exc})")
            continue
        history.append((row, opened, resolved))
    if errors:
        raise ValueError("Source validation failed:\n" + "\n".join(errors))
    if not history:
        raise ValueError("Source contains no tickets")
    cutoff = max(opened for _, opened, _ in history)
    active_ids = sorted(row["ticket_id"] for row, opened, resolved in history
                        if opened <= cutoff < resolved)
    simulated = {ticket: ("Open" if rank % 2 == 0 else "In Progress")
                 for rank, ticket in enumerate(active_ids)}
    result = []
    for row, opened, resolved in history:
        status = "" if opened > cutoff else (
            "Resolved" if resolved <= cutoff else simulated[row["ticket_id"]])
        result.append(dict(row, status=status))
    output_fields = fields if "status" in fields else fields + ["status"]
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=output_fields)
        writer.writeheader()
        writer.writerows(result)
    with output.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        saved = list(reader)
        assert reader.fieldnames == output_fields
    assert len(saved) == len(rows)
    original_fields = [key for key in fields if key != "status"]
    assert all(all(row[key] == old[key] for key in original_fields)
               for old, row in zip(rows, saved))
    assert source.read_bytes() == original
    return Counter(row["status"] or "(blank)" for row in saved)


if __name__ == "__main__":
    print("Status counts:", dict(prepare_status()))
    print("Saved:", OUTPUT)
