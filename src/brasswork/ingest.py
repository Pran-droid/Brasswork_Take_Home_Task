"""Line-by-line JSONL ingestion and validation for applications."""

from __future__ import annotations

import json
import re
import unicodedata
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from brasswork.schemas import ParsedApplication, RejectedRow

_APP_ID_RE = re.compile(r'"application_id"\s*:\s*"([^"]+)"')


def strip_invisible(value: Any) -> str:
    """Return a trimmed string with Unicode format/zero-width characters removed."""
    if not isinstance(value, str):
        return ""
    cleaned = "".join(ch for ch in value if unicodedata.category(ch) != "Cf")
    return cleaned.strip()


def _extract_id_fallback(raw_line: str) -> str:
    match = _APP_ID_RE.search(raw_line)
    return strip_invisible(match.group(1)) if match else ""


def _parse_submitted_at(raw_ts: Any) -> datetime | None:
    text = strip_invisible(raw_ts)
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


def _validate_record(obj: Any, seen_ids: dict[str, int]) -> tuple[str, datetime | None, list[str]]:
    """Validate a parsed JSON value against DATA_DICTIONARY requirements."""
    if not isinstance(obj, dict):
        return "", None, ["JSON value must be an object"]

    app_id = strip_invisible(obj.get("application_id"))
    reasons: list[str] = []

    if not app_id:
        reasons.append("Missing required application_id")
    elif app_id in seen_ids:
        reasons.append(f"Duplicate application_id (already seen on line {seen_ids[app_id]})")

    applicant = obj.get("applicant")
    if not isinstance(applicant, dict):
        reasons.append("Missing or invalid applicant object")
    else:
        if not strip_invisible(applicant.get("name")):
            reasons.append("Missing required applicant.name")
        has_email = bool(strip_invisible(applicant.get("email")))
        has_phone = bool(strip_invisible(applicant.get("phone")))
        if not has_email and not has_phone:
            reasons.append("Missing contact method (need applicant.email or applicant.phone)")

    requested_areas = obj.get("requested_areas")
    if not isinstance(requested_areas, list) or not any(
        isinstance(area, str) and strip_invisible(area) for area in requested_areas
    ):
        reasons.append("Missing required requested_areas (must contain at least one area_id)")

    submitted_dt = _parse_submitted_at(obj.get("submitted_at"))
    if submitted_dt is None:
        reasons.append("Missing or invalid ISO 8601 submitted_at timestamp")

    return app_id, submitted_dt, reasons


def ingest_applications(jsonl_path: Path) -> tuple[list[ParsedApplication], list[RejectedRow]]:
    """Read and validate every line of applications.jsonl without failing on bad rows."""
    valid: list[ParsedApplication] = []
    rejected: list[RejectedRow] = []
    seen_ids: dict[str, int] = {}

    with jsonl_path.open("r", encoding="utf-8") as handle:
        for line_number, raw_line in enumerate(handle, start=1):
            stripped = raw_line.strip()
            if not stripped:
                rejected.append(RejectedRow(line_number=line_number, application_id="", reason="Empty line"))
                continue

            try:
                obj = json.loads(stripped)
            except json.JSONDecodeError as exc:
                rejected.append(
                    RejectedRow(
                        line_number=line_number,
                        application_id=_extract_id_fallback(raw_line),
                        reason=f"Invalid JSON: {exc.msg}",
                    )
                )
                continue

            app_id, submitted_dt, reasons = _validate_record(obj, seen_ids)
            if reasons or submitted_dt is None:
                rejected.append(
                    RejectedRow(
                        line_number=line_number,
                        application_id=app_id,
                        reason="; ".join(reasons),
                    )
                )
                continue

            seen_ids[app_id] = line_number
            valid.append(
                ParsedApplication(
                    line_number=line_number,
                    application_id=app_id,
                    submitted_at=submitted_dt,
                    submitted_at_raw=strip_invisible(obj.get("submitted_at")),
                    raw=obj,
                )
            )

    return valid, rejected
