"""Tests for applicant identity matching and repeat-submission deduplication."""

from __future__ import annotations

from datetime import UTC, datetime

from brasswork.dedupe import deduplicate_applications
from brasswork.schemas import ParsedApplication


def _make_app(
    line_number: int,
    app_id: str,
    ts: str,
    name: str,
    email: str,
    phone: str,
    dob: str,
) -> ParsedApplication:
    return ParsedApplication(
        line_number=line_number,
        application_id=app_id,
        submitted_at=datetime.fromisoformat(ts).astimezone(UTC),
        submitted_at_raw=ts,
        raw={
            "application_id": app_id,
            "submitted_at": ts,
            "applicant": {
                "name": name,
                "email": email,
                "phone": phone,
                "date_of_birth": dob,
            },
            "requested_areas": ["WOOD"],
        },
    )


def test_dedupe_merges_zero_width_email_and_keeps_latest() -> None:
    newer = _make_app(
        1,
        "APP-NEW",
        "2026-11-20T18:00:00+05:30",
        "Zoya Menon",
        "ZOYA.MENON66\u200b@EXAMPLE.COM",
        "07000546352",
        "1995-03-07",
    )
    older = _make_app(
        2,
        "APP-OLD",
        "2026-11-05T10:00:00+05:30",
        "Zoya Menon",
        "zoya.menon66@example.com",
        "70007-16149",
        "1995-03-07",
    )

    current, superseded = deduplicate_applications([newer, older])

    assert [c.application_id for c in current] == ["APP-NEW"]
    assert len(superseded) == 1
    assert superseded[0].application_id == "APP-OLD"
    assert superseded[0].replaced_by == "APP-NEW"


def test_dedupe_does_not_merge_siblings_sharing_family_email() -> None:
    sibling_a = _make_app(
        1,
        "APP-SIB-1",
        "2026-11-13T14:31:00+05:30",
        "Kiran Kulkarni",
        "kulkarni.family@example.net",
        "+91 70002 88465",
        "2011-03-23",
    )
    sibling_b = _make_app(
        2,
        "APP-SIB-2",
        "2026-11-21T01:12:00+05:30",
        "Divya Kulkarni",
        "kulkarni.family@example.net",
        "70004-98730",
        "2013-09-29",
    )

    current, superseded = deduplicate_applications([sibling_a, sibling_b])

    assert [c.application_id for c in current] == ["APP-SIB-1", "APP-SIB-2"]
    assert superseded == []
