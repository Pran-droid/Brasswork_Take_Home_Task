"""Tests for deterministic rule evaluation against areas.json."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from brasswork.rules import evaluate_rule_checks, load_areas_config
from brasswork.schemas import ParsedApplication

AREAS_PATH = Path("data/areas.json")


def _app(app_id: str, raw: dict) -> ParsedApplication:
    return ParsedApplication(
        line_number=1,
        application_id=app_id,
        submitted_at=datetime(2026, 11, 10, tzinfo=UTC),
        submitted_at_raw="2026-11-10T00:00:00+00:00",
        raw={"application_id": app_id, **raw},
    )


def test_closed_and_unknown_areas_emit_only_area_open() -> None:
    config = load_areas_config(AREAS_PATH)
    app = _app(
        "APP-CLOSED",
        {
            "applicant": {"name": "Test", "date_of_birth": "1995-01-01"},
            "requested_areas": ["LASER", "ROBOTICS"],
            "availability": {"timezone": "Asia/Kolkata", "windows": []},
            "inductions": [],
        },
    )

    rows = evaluate_rule_checks([app], config)
    assert [(r.area_id, r.check, r.result) for r in rows] == [
        ("LASER", "area_open", "fail"),
        ("ROBOTICS", "area_open", "fail"),
    ]


def test_age_guardian_and_stated_age_mismatch() -> None:
    config = load_areas_config(AREAS_PATH)
    mismatch_app = _app(
        "APP-MISMATCH",
        {
            "applicant": {"name": "Omar", "date_of_birth": "2011-04-07", "stated_age": 19},
            "requested_areas": ["ELEC"],
            "availability": {
                "timezone": "Asia/Kolkata",
                "windows": [{"day": "Mon", "from": "17:00", "to": "19:00"}],
            },
            "inductions": [],
        },
    )
    minor_no_guardian = _app(
        "APP-GUARDIAN",
        {
            "applicant": {"name": "Teen", "date_of_birth": "2009-11-05"},
            "guardian": None,
            "requested_areas": ["WOOD"],
            "availability": {
                "timezone": "Asia/Kolkata",
                "windows": [{"day": "Tue", "from": "18:00", "to": "20:00"}],
            },
            "inductions": [],
        },
    )

    rows = {
        (r.application_id, r.check): r.result
        for r in evaluate_rule_checks([mismatch_app, minor_no_guardian], config)
    }
    assert rows[("APP-MISMATCH", "age")] == "unclear"
    assert rows[("APP-GUARDIAN", "age")] == "fail"


def test_induction_12_month_boundary() -> None:
    config = load_areas_config(AREAS_PATH)
    expired = _app(
        "APP-EXP",
        {
            "applicant": {"name": "A", "date_of_birth": "1990-01-01"},
            "requested_areas": ["ELEC"],
            "availability": {
                "timezone": "Asia/Kolkata",
                "windows": [{"day": "Mon", "from": "17:00", "to": "18:00"}],
            },
            "inductions": [{"induction": "IND-ELEC", "completed_on": "2025-11-30"}],
        },
    )
    exact_valid = _app(
        "APP-OK",
        {
            "applicant": {"name": "B", "date_of_birth": "1990-01-01"},
            "requested_areas": ["ELEC"],
            "availability": {
                "timezone": "Asia/Kolkata",
                "windows": [{"day": "Mon", "from": "17:00", "to": "18:00"}],
            },
            "inductions": [{"induction": "IND-ELEC", "completed_on": "2025-12-01"}],
        },
    )

    rows = {
        (r.application_id, r.check): r.result
        for r in evaluate_rule_checks([expired, exact_valid], config)
    }
    assert rows[("APP-EXP", "induction")] == "fail"
    assert rows[("APP-OK", "induction")] == "pass"


def test_availability_timezone_midnight_wrap_and_60_min_threshold() -> None:
    config = load_areas_config(AREAS_PATH)
    # Wed 21:00-00:00 Asia/Singapore -> Wed 18:30-21:30 Asia/Kolkata; TEXT open Wed 18:00-21:00 -> 150m overlap.
    wrap_pass = _app(
        "APP-WRAP",
        {
            "applicant": {"name": "Owen", "date_of_birth": "1981-08-18"},
            "requested_areas": ["TEXT"],
            "availability": {
                "timezone": "Asia/Singapore",
                "windows": [{"day": "Wed", "from": "21:00", "to": "00:00"}],
            },
            "inductions": [],
        },
    )
    # Exactly 59 min overlap fails.
    short_fail = _app(
        "APP-59",
        {
            "applicant": {"name": "Short", "date_of_birth": "1981-08-18"},
            "requested_areas": ["TEXT"],
            "availability": {
                "timezone": "Asia/Kolkata",
                "windows": [{"day": "Wed", "from": "18:00", "to": "18:59"}],
            },
            "inductions": [],
        },
    )
    missing_tz = _app(
        "APP-NOTZ",
        {
            "applicant": {"name": "NoTZ", "date_of_birth": "1981-08-18"},
            "requested_areas": ["TEXT"],
            "availability": {"timezone": None, "windows": [], "notes": "weekday evenings"},
            "inductions": [],
        },
    )

    rows = {
        (r.application_id, r.check): r.result
        for r in evaluate_rule_checks([wrap_pass, short_fail, missing_tz], config)
    }
    assert rows[("APP-WRAP", "availability")] == "pass"
    assert rows[("APP-59", "availability")] == "fail"
    assert rows[("APP-NOTZ", "availability")] == "unclear"
