"""Applicant identity resolution and repeat-submission deduplication."""

from __future__ import annotations

import re
from datetime import UTC

from brasswork.ingest import strip_invisible
from brasswork.schemas import ParsedApplication, SupersededRow


def normalize_name(value: object) -> str:
    """Normalize a person's name by removing invisible chars and collapsing whitespace."""
    cleaned = strip_invisible(value).lower()
    return " ".join(cleaned.split())


def normalize_email(value: object) -> str:
    """Normalize an email address (case-insensitive, invisible format chars removed)."""
    return "".join(strip_invisible(value).lower().split())


def normalize_phone(value: object) -> str:
    """Normalize a phone string to trailing 10 digits when country/trunk prefixes exist."""
    digits = re.sub(r"\D", "", strip_invisible(value))
    if len(digits) > 10:
        return digits[-10:]
    return digits


def normalize_dob(value: object) -> str:
    """Return trimmed YYYY-MM-DD date_of_birth string if present."""
    return strip_invisible(value)


def _identity_tuple(app: ParsedApplication) -> tuple[str, str, str, str]:
    applicant = app.raw.get("applicant") or {}
    return (
        normalize_name(applicant.get("name")),
        normalize_email(applicant.get("email")),
        normalize_phone(applicant.get("phone")),
        normalize_dob(applicant.get("date_of_birth")),
    )


def are_same_person(a: tuple[str, str, str, str], b: tuple[str, str, str, str]) -> bool:
    """Determine if two normalized (name, email, phone, dob) profiles represent one person.

    Guards against shared family emails/phones (e.g. siblings under one parent email)
    by requiring contact matches to corroborate name or date of birth, or matching both
    email and phone without conflicting dates of birth.
    """
    name_a, email_a, phone_a, dob_a = a
    name_b, email_b, phone_b, dob_b = b

    same_name = bool(name_a and name_a == name_b)
    same_dob = bool(dob_a and dob_a == dob_b)
    conflicting_dob = bool(dob_a and dob_b and dob_a != dob_b)

    if same_name and same_dob:
        return True
    if email_a and email_a == email_b and (same_name or same_dob) and not conflicting_dob:
        return True
    if phone_a and phone_a == phone_b and (same_name or same_dob) and not conflicting_dob:
        return True
    return bool(email_a and email_a == email_b and phone_a and phone_a == phone_b and not conflicting_dob)


def deduplicate_applications(
    applications: list[ParsedApplication],
) -> tuple[list[ParsedApplication], list[SupersededRow]]:
    """Keep the latest submission per applicant and emit superseded pairs."""
    n = len(applications)
    if n == 0:
        return [], []

    identities = [_identity_tuple(app) for app in applications]
    parent = list(range(n))

    def find(idx: int) -> int:
        while parent[idx] != idx:
            parent[idx] = parent[parent[idx]]
            idx = parent[idx]
        return idx

    def union(i: int, j: int) -> None:
        ri, rj = find(i), find(j)
        if ri != rj:
            parent[rj] = ri

    for i in range(n):
        for j in range(i + 1, n):
            if are_same_person(identities[i], identities[j]):
                union(i, j)

    groups: dict[int, list[ParsedApplication]] = {}
    for idx, app in enumerate(applications):
        groups.setdefault(find(idx), []).append(app)

    winner_ids: set[str] = set()
    replaced_map: dict[str, str] = {}

    for group in groups.values():
        ordered = sorted(
            group,
            key=lambda item: (item.submitted_at.astimezone(UTC), item.line_number),
        )
        winner = ordered[-1]
        winner_ids.add(winner.application_id)
        for older in ordered[:-1]:
            replaced_map[older.application_id] = winner.application_id

    current: list[ParsedApplication] = []
    superseded: list[SupersededRow] = []
    for app in applications:
        if app.application_id in winner_ids:
            current.append(app)
        else:
            superseded.append(
                SupersededRow(
                    application_id=app.application_id,
                    replaced_by=replaced_map[app.application_id],
                )
            )

    return current, superseded
