"""Deterministic makerspace rule evaluation (never delegated to an LLM)."""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from brasswork.ingest import strip_invisible
from brasswork.schemas import ParsedApplication, RuleCheckRow

_DAY_TO_INDEX: dict[str, int] = {
    "mon": 0,
    "monday": 0,
    "tue": 1,
    "tuesday": 1,
    "wed": 2,
    "wednesday": 2,
    "thu": 3,
    "thursday": 3,
    "fri": 4,
    "friday": 4,
    "sat": 5,
    "saturday": 5,
    "sun": 6,
    "sunday": 6,
}
_INDEX_TO_DAY = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
_MINUTES_PER_WEEK = 7 * 24 * 60


def load_areas_config(areas_path: Path) -> dict[str, Any]:
    """Load areas.json configuration with reference date and slot timezone."""
    with areas_path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)

    as_of_str = data.get("as_of", "2026-12-01")
    slot_tz_name = data.get("slot_timezone", "Asia/Kolkata")
    areas_by_id = {area["area_id"]: area for area in data.get("areas", [])}
    return {
        "as_of": date.fromisoformat(as_of_str),
        "as_of_str": as_of_str,
        "slot_timezone_name": slot_tz_name,
        "slot_timezone": ZoneInfo(slot_tz_name),
        "areas": areas_by_id,
    }


def _subtract_12_months(ref_date: date) -> date:
    """Return the exact calendar date 12 months before ref_date."""
    try:
        return ref_date.replace(year=ref_date.year - 1)
    except ValueError:
        # Handle Feb 29 -> Feb 28 in non-leap year.
        return ref_date.replace(year=ref_date.year - 1, day=28)


def _anchor_monday(ref_date: date) -> datetime:
    """Return midnight on the Monday of ref_date's week for timezone offsets."""
    monday_date = ref_date - timedelta(days=ref_date.weekday())
    return datetime(monday_date.year, monday_date.month, monday_date.day, 0, 0)


def _parse_hhmm(value: Any) -> tuple[int, int] | None:
    text = strip_invisible(value)
    if text == "24:00":
        return (24, 0)
    match = _TIME_RE.match(text)
    if not match:
        return None
    return int(match.group(1)), int(match.group(2))


def _to_weekly_intervals(
    day_str: Any,
    from_str: Any,
    to_str: Any,
    source_tz: ZoneInfo,
    target_tz: ZoneInfo,
    anchor_mon: datetime,
) -> list[tuple[int, int]] | None:
    """Convert a weekly day/time window into [start, end) minute intervals in target_tz."""
    day_idx = _DAY_TO_INDEX.get(strip_invisible(day_str).lower())
    start_hm = _parse_hhmm(from_str)
    end_hm = _parse_hhmm(to_str)
    if day_idx is None or start_hm is None or end_hm is None:
        return None

    start_naive = anchor_mon + timedelta(days=day_idx, hours=start_hm[0], minutes=start_hm[1])
    end_naive = anchor_mon + timedelta(days=day_idx, hours=end_hm[0], minutes=end_hm[1])
    if end_hm <= start_hm:
        end_naive += timedelta(days=1)

    start_target = start_naive.replace(tzinfo=source_tz).astimezone(target_tz)
    end_target = end_naive.replace(tzinfo=source_tz).astimezone(target_tz)
    week_origin = anchor_mon.replace(tzinfo=target_tz)

    s_min = int((start_target - week_origin).total_seconds() // 60)
    e_min = int((end_target - week_origin).total_seconds() // 60)
    if e_min <= s_min:
        return None

    while s_min < 0:
        s_min += _MINUTES_PER_WEEK
        e_min += _MINUTES_PER_WEEK
    while s_min >= _MINUTES_PER_WEEK:
        s_min -= _MINUTES_PER_WEEK
        e_min -= _MINUTES_PER_WEEK

    if e_min <= _MINUTES_PER_WEEK:
        return [(s_min, e_min)]
    return [(s_min, _MINUTES_PER_WEEK), (0, e_min - _MINUTES_PER_WEEK)]


def _format_interval(start_min: int, end_min: int) -> str:
    day_idx = (start_min // 1440) % 7
    s_m = start_min % 1440
    e_m = end_min - (start_min // 1440) * 1440
    return f"{_INDEX_TO_DAY[day_idx]} {s_m // 60:02d}:{s_m % 60:02d}-{e_m // 60:02d}:{e_m % 60:02d}"


def check_area_open(application_id: str, area_id: str, areas: dict[str, Any]) -> tuple[RuleCheckRow, bool]:
    """Check if the requested area exists and has status == 'open'."""
    area = areas.get(area_id)
    if area is None:
        return (
            RuleCheckRow(
                application_id=application_id,
                area_id=area_id,
                check="area_open",
                result="fail",
                detail=f"Unknown area '{area_id}' not found in areas.json",
            ),
            False,
        )

    status = area.get("status", "")
    if status != "open":
        note = strip_invisible(area.get("note"))
        closed_until = strip_invisible(area.get("closed_until"))
        extra_parts = [p for p in (f"closed_until={closed_until}" if closed_until else "", note) if p]
        extra = f" ({'; '.join(extra_parts)})" if extra_parts else ""
        return (
            RuleCheckRow(
                application_id=application_id,
                area_id=area_id,
                check="area_open",
                result="fail",
                detail=f"{area.get('name', area_id)} status is '{status}'{extra}",
            ),
            False,
        )

    return (
        RuleCheckRow(
            application_id=application_id,
            area_id=area_id,
            check="area_open",
            result="pass",
            detail=f"{area.get('name', area_id)} is open",
        ),
        True,
    )


def check_age(
    application_id: str,
    raw_app: dict[str, Any],
    area: dict[str, Any],
    as_of: date,
) -> RuleCheckRow:
    """Evaluate min_age and guardian_below requirements as of as_of."""
    area_id = area["area_id"]
    applicant = raw_app.get("applicant") or {}
    dob_str = strip_invisible(applicant.get("date_of_birth"))
    stated_age = applicant.get("stated_age")

    if not dob_str:
        stated_note = f" (stated_age={stated_age})" if stated_age is not None else ""
        return RuleCheckRow(
            application_id=application_id,
            area_id=area_id,
            check="age",
            result="unclear",
            detail=f"Missing date_of_birth{stated_note}; cannot verify age",
        )

    try:
        dob = date.fromisoformat(dob_str)
    except ValueError:
        return RuleCheckRow(
            application_id=application_id,
            area_id=area_id,
            check="age",
            result="unclear",
            detail=f"Invalid date_of_birth '{dob_str}'; cannot verify age",
        )

    calc_age = as_of.year - dob.year - ((as_of.month, as_of.day) < (dob.month, dob.day))

    if stated_age is not None:
        try:
            stated_int = int(stated_age)
        except (TypeError, ValueError):
            return RuleCheckRow(
                application_id=application_id,
                area_id=area_id,
                check="age",
                result="unclear",
                detail=f"Invalid stated_age '{stated_age}' alongside date_of_birth {dob_str} (age {calc_age})",
            )
        if stated_int != calc_age:
            return RuleCheckRow(
                application_id=application_id,
                area_id=area_id,
                check="age",
                result="unclear",
                detail=(
                    f"Age mismatch: date_of_birth {dob_str} gives age {calc_age} on {as_of.isoformat()}, "
                    f"but stated_age is {stated_int}"
                ),
            )

    min_age = int(area["min_age"])
    guardian_below = int(area["guardian_below"])

    if calc_age < min_age:
        return RuleCheckRow(
            application_id=application_id,
            area_id=area_id,
            check="age",
            result="fail",
            detail=f"Age {calc_age} on {as_of.isoformat()} is below min_age {min_age} for {area_id}",
        )

    if calc_age < guardian_below:
        guardian = raw_app.get("guardian")
        guardian_name = strip_invisible(guardian.get("name")) if isinstance(guardian, dict) else ""
        if guardian_name:
            return RuleCheckRow(
                application_id=application_id,
                area_id=area_id,
                check="age",
                result="pass",
                detail=(
                    f"Age {calc_age} on {as_of.isoformat()} meets min_age {min_age}; "
                    f"named guardian '{guardian_name}' provided (required below {guardian_below})"
                ),
            )
        return RuleCheckRow(
            application_id=application_id,
            area_id=area_id,
            check="age",
            result="fail",
            detail=(
                f"Age {calc_age} on {as_of.isoformat()} is below guardian_below {guardian_below} "
                "and no named guardian is on record"
            ),
        )

    return RuleCheckRow(
        application_id=application_id,
        area_id=area_id,
        check="age",
        result="pass",
        detail=f"Age {calc_age} on {as_of.isoformat()} meets min_age {min_age} (no guardian needed)",
    )


def check_induction(
    application_id: str,
    raw_app: dict[str, Any],
    area: dict[str, Any],
    as_of: date,
) -> RuleCheckRow:
    """Check whether a valid matching safety induction (<= 12 months) is already on record."""
    area_id = area["area_id"]
    required_ind = area["induction"]
    cutoff = _subtract_12_months(as_of)
    records = raw_app.get("inductions") or []

    valid_dates: list[date] = []
    expired_dates: list[date] = []
    future_dates: list[date] = []
    invalid_found = False

    if isinstance(records, list):
        for entry in records:
            if not isinstance(entry, dict) or strip_invisible(entry.get("induction")) != required_ind:
                continue
            completed_raw = strip_invisible(entry.get("completed_on"))
            if not completed_raw:
                invalid_found = True
                continue
            try:
                completed_dt = date.fromisoformat(completed_raw)
            except ValueError:
                invalid_found = True
                continue
            if completed_dt > as_of:
                future_dates.append(completed_dt)
            elif completed_dt >= cutoff:
                valid_dates.append(completed_dt)
            else:
                expired_dates.append(completed_dt)

    if valid_dates:
        latest = max(valid_dates)
        return RuleCheckRow(
            application_id=application_id,
            area_id=area_id,
            check="induction",
            result="pass",
            detail=(
                f"Valid {required_ind} completed on {latest.isoformat()} "
                f"(within 12 months of {as_of.isoformat()})"
            ),
        )
    if future_dates:
        return RuleCheckRow(
            application_id=application_id,
            area_id=area_id,
            check="induction",
            result="unclear",
            detail=(
                f"{required_ind} has future completed_on date "
                f"{max(future_dates).isoformat()} vs {as_of.isoformat()}"
            ),
        )
    if invalid_found:
        return RuleCheckRow(
            application_id=application_id,
            area_id=area_id,
            check="induction",
            result="unclear",
            detail=f"{required_ind} entry has missing or invalid completed_on date",
        )
    if expired_dates:
        latest_exp = max(expired_dates)
        return RuleCheckRow(
            application_id=application_id,
            area_id=area_id,
            check="induction",
            result="fail",
            detail=(
                f"{required_ind} completed on {latest_exp.isoformat()} expired "
                f"(cutoff {cutoff.isoformat()}); induction required"
            ),
        )
    return RuleCheckRow(
        application_id=application_id,
        area_id=area_id,
        check="induction",
        result="fail",
        detail=f"No {required_ind} on record; induction required",
    )


def check_availability(
    application_id: str,
    raw_app: dict[str, Any],
    area: dict[str, Any],
    config: dict[str, Any],
) -> RuleCheckRow:
    """Check for >= 60 minutes overlap between applicant availability and area open slots."""
    area_id = area["area_id"]
    slot_tz: ZoneInfo = config["slot_timezone"]
    slot_tz_name: str = config["slot_timezone_name"]
    anchor_mon = _anchor_monday(config["as_of"])

    availability = raw_app.get("availability")
    if not isinstance(availability, dict):
        return RuleCheckRow(
            application_id=application_id,
            area_id=area_id,
            check="availability",
            result="unclear",
            detail="Missing availability object",
        )

    tz_name = strip_invisible(availability.get("timezone"))
    windows = availability.get("windows") or []
    notes = strip_invisible(availability.get("notes"))
    notes_suffix = f"; notes: '{notes}'" if notes else ""

    if not tz_name:
        return RuleCheckRow(
            application_id=application_id,
            area_id=area_id,
            check="availability",
            result="unclear",
            detail=f"Missing availability timezone{notes_suffix}",
        )

    try:
        app_tz = ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        return RuleCheckRow(
            application_id=application_id,
            area_id=area_id,
            check="availability",
            result="unclear",
            detail=f"Unknown availability timezone '{tz_name}'{notes_suffix}",
        )

    if not isinstance(windows, list) or len(windows) == 0:
        return RuleCheckRow(
            application_id=application_id,
            area_id=area_id,
            check="availability",
            result="unclear",
            detail=f"No structured availability windows provided{notes_suffix}",
        )

    app_intervals: list[tuple[int, int]] = []
    invalid_windows = 0
    for win in windows:
        if not isinstance(win, dict):
            invalid_windows += 1
            continue
        parsed = _to_weekly_intervals(
            win.get("day"),
            win.get("from"),
            win.get("to"),
            app_tz,
            slot_tz,
            anchor_mon,
        )
        if parsed is None:
            invalid_windows += 1
        else:
            app_intervals.extend(parsed)

    if not app_intervals:
        return RuleCheckRow(
            application_id=application_id,
            area_id=area_id,
            check="availability",
            result="unclear",
            detail=f"Could not parse availability windows in timezone '{tz_name}'{notes_suffix}",
        )

    area_intervals: list[tuple[int, int]] = []
    for slot in area.get("open_slots", []):
        if isinstance(slot, list) and len(slot) == 3:
            parsed_slot = _to_weekly_intervals(slot[0], slot[1], slot[2], slot_tz, slot_tz, anchor_mon)
            if parsed_slot:
                area_intervals.extend(parsed_slot)

    best_overlap = 0
    best_range: tuple[int, int] | None = None
    for s1, e1 in app_intervals:
        for s2, e2 in area_intervals:
            ov_start = max(s1, s2)
            ov_end = min(e1, e2)
            overlap = ov_end - ov_start
            if overlap > best_overlap:
                best_overlap = overlap
                best_range = (ov_start, ov_end)

    if best_overlap >= 60 and best_range is not None:
        return RuleCheckRow(
            application_id=application_id,
            area_id=area_id,
            check="availability",
            result="pass",
            detail=(
                f"Overlaps {area_id} open slot by {best_overlap} min "
                f"({_format_interval(*best_range)} {slot_tz_name}; applicant tz {tz_name})"
            ),
        )

    return RuleCheckRow(
        application_id=application_id,
        area_id=area_id,
        check="availability",
        result="fail",
        detail=(
            f"Max overlap with {area_id} open slots is {best_overlap} min in {slot_tz_name} "
            f"(requires >= 60 min; applicant tz {tz_name}){notes_suffix}"
        ),
    )


def evaluate_rule_checks(
    applications: list[ParsedApplication],
    areas_config: dict[str, Any],
) -> list[RuleCheckRow]:
    """Evaluate all deterministic rules for every current application and requested area."""
    areas = areas_config["areas"]
    as_of: date = areas_config["as_of"]
    results: list[RuleCheckRow] = []

    for app in applications:
        seen_areas: set[str] = set()
        for raw_area in app.raw.get("requested_areas") or []:
            area_id = strip_invisible(raw_area)
            if not area_id or area_id in seen_areas:
                continue
            seen_areas.add(area_id)

            open_row, is_open = check_area_open(app.application_id, area_id, areas)
            results.append(open_row)
            if not is_open:
                continue

            area = areas[area_id]
            results.append(check_age(app.application_id, app.raw, area, as_of))
            results.append(check_induction(app.application_id, app.raw, area, as_of))
            results.append(check_availability(app.application_id, app.raw, area, areas_config))

    return results
