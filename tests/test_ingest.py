"""Tests for line-by-line JSONL ingestion and validation."""

from __future__ import annotations

import json
from pathlib import Path

from brasswork.ingest import ingest_applications, strip_invisible


def test_strip_invisible_removes_zero_width() -> None:
    assert strip_invisible(" ZOYA\u200b@EXAMPLE.COM ") == "ZOYA@EXAMPLE.COM"


def test_ingest_handles_bad_lines_and_duplicates(tmp_path: Path) -> None:
    sample_file = tmp_path / "applications.jsonl"
    lines = [
        json.dumps(
            {
                "application_id": "APP-1",
                "submitted_at": "2026-11-10T10:00:00+05:30",
                "applicant": {"name": "Alice", "email": "alice@example.com"},
                "requested_areas": ["WOOD"],
            }
        ),
        '{"application_id": "APP-BAD", "broken": ',
        json.dumps(
            {
                "application_id": "APP-2",
                "submitted_at": "2026-11-10T10:00:00+05:30",
                "applicant": {"name": "No Contact", "email": "", "phone": ""},
                "requested_areas": ["ELEC"],
            }
        ),
        json.dumps(
            {
                "application_id": "APP-3",
                "submitted_at": "2026-11-10T10:00:00+05:30",
                "applicant": {"name": "No Areas", "phone": "7000012345"},
                "requested_areas": [],
            }
        ),
        json.dumps(
            {
                "application_id": "APP-1",
                "submitted_at": "2026-11-10T10:00:00+05:30",
                "applicant": {"name": "Alice", "email": "alice@example.com"},
                "requested_areas": ["WOOD"],
            }
        ),
    ]
    sample_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    valid, rejected = ingest_applications(sample_file)

    assert [v.application_id for v in valid] == ["APP-1"]
    assert [(r.line_number, r.application_id) for r in rejected] == [
        (2, "APP-BAD"),
        (3, "APP-2"),
        (4, "APP-3"),
        (5, "APP-1"),
    ]
    assert "Invalid JSON" in rejected[0].reason
    assert "contact" in rejected[1].reason.lower()
    assert "requested_areas" in rejected[2].reason
    assert "Duplicate application_id" in rejected[3].reason
