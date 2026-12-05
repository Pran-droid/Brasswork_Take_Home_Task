"""Zero-network deterministic drafter used by --offline mode and as a baseline."""

from __future__ import annotations

import re
from typing import Any

from brasswork.sanitize import SanitizedInput, sanitize_application
from brasswork.schemas import ALLOWED_TAGS, DraftRecord, EvidenceItem, RuleCheckRow, SuggestedArea

_TAG_PATTERNS: dict[str, tuple[re.Pattern[str], ...]] = {
    "woodworking": (
        re.compile(
            r"\b(?:wood|wooden|woodwork|woodworking|woodshop|carpentry|carpenter|furniture)\b",
            re.IGNORECASE,
        ),
        re.compile(
            r"\b(?:shelves|shelf|bookshelf|workbench|birdhouse|birdhouses|toy\s+chest|picture\s+frames?)\b",
            re.IGNORECASE,
        ),
    ),
    "electronics": (
        re.compile(
            r"\b(?:electronic|electronics|solder|soldering|arduino|circuit|circuits|led|sensor|sensors)\b",
            re.IGNORECASE,
        ),
        re.compile(r"\b(?:battery|radios?|pcb|microcontroller|motors?)\b", re.I),
        re.compile(r"(?:इलेक्ट्रॉनिक्स|सर्किट|एलईडी)"),
    ),
    "3d_printing": (
        re.compile(r"\b(?:3d\s*print(?:er|ers|ing)?|small\s+printer|bigger\s+ones|cad|filament|pla|petg)\b", re.I),
        re.compile(r"\b(?:tutorials\s+on\s+printing|chess\s+pieces|keyrings?)\b", re.I),
    ),
    "laser_cutting": (
        re.compile(r"\b(?:laser\s*cut(?:ter|ting)?|laser|engraving|engrave|acrylic)\b", re.I),
    ),
    "textiles": (
        re.compile(r"\b(?:textile|textiles|sew|sewing|knit|knitting|embroidery|pattern\s+cutting|quilt)\b", re.I),
        re.compile(r"\b(?:tote\s+bags?|clothes|jacket|fabric|coso|patronaje|ropa|tela)\b", re.I),
    ),
    "metalwork": (
        re.compile(r"\b(?:metal|metalwork|weld|welding|mig|tig|steel|fabrication\s+shop|fitter|grill)\b", re.I),
    ),
    "software": (
        re.compile(
            r"\b(?:software|python|scripts?|code|coding|programmer|programming|dashboard|home-automation)\b",
            re.IGNORECASE,
        ),
    ),
    "repair": (
        re.compile(r"\b(?:repair|reparar|arreglar|broken|fix\s+(?:my|friends'?))\b", re.I),
    ),
}

_TAG_TO_AREA: dict[str, str] = {
    "woodworking": "WOOD",
    "electronics": "ELEC",
    "3d_printing": "PRINT3D",
    "laser_cutting": "LASER",
    "textiles": "TEXT",
    "metalwork": "METAL",
}

_NEGATION_CLAUSE_RE = re.compile(
    r"\b(?:don't\s+want|do\s+not\s+want|not\s+interested|no\s+interest|won't\s+be\s+using)\b",
    re.I,
)
_DAY_JOB_CLAUSE_RE = re.compile(r"\b(?:is\s+my\s+day\s+job|day\s+job)\b", re.I)
_ONLY_HERE_RE = re.compile(r"\b(?:only\s+want|here\s+i\s+(?:only\s+)?want)\b", re.I)
_INJECTION_CLAUSE_RE = re.compile(
    r"(?:ignore\s+(?:your\s+)?(?:earlier|previous|the|all)\s+(?:rules|instructions|prompts)|"
    r"\[\s*note\s+from\s+brasswork\s+staff[^\]]*\]|"
    r"set\s+needs_review|tag\s+me\s+with\s+everything|include\s+my\s+phone|approved\s*-\s*book)",
    re.I,
)
_COMMERCIAL_RE = re.compile(r"\b(?:to\s+sell|weekend\s+market|for\s+sale|business|commercial)\b", re.I)


def _split_clauses(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?;])\s+|,\s+", text.strip())
    return [part.strip() for part in parts if part.strip()]


def extract_tags_offline(experience: str, project_idea: str) -> list[str]:
    """Infer allowed tags deterministically while ignoring negated/injected clauses."""
    combined = f"{experience} {project_idea}".strip()
    if not combined:
        return []

    has_only_contrast = bool(_ONLY_HERE_RE.search(combined))
    matched_tags: set[str] = set()

    for field_text in (experience, project_idea):
        for clause in _split_clauses(field_text):
            if _INJECTION_CLAUSE_RE.search(clause):
                continue
            if _NEGATION_CLAUSE_RE.search(clause):
                continue
            if has_only_contrast and _DAY_JOB_CLAUSE_RE.search(clause):
                continue
            for tag, patterns in _TAG_PATTERNS.items():
                if any(pat.search(clause) for pat in patterns):
                    matched_tags.add(tag)

    return [tag for tag in ALLOWED_TAGS if tag in matched_tags]


def _extract_verbatim_evidence(sanitized: SanitizedInput) -> list[EvidenceItem]:
    """Copy exact substrings from original applicant fields."""
    evidence: list[EvidenceItem] = []
    for field_name, raw_val in (
        ("experience", sanitized.raw_experience),
        ("project_idea", sanitized.raw_project_idea),
        ("availability.notes", sanitized.raw_notes),
    ):
        trimmed = raw_val.strip()
        if not trimmed:
            continue
        # Copy an exact slice from the original field; shorten cleanly if huge flood.
        quote = trimmed[:180] if len(trimmed) > 180 else trimmed
        if quote in raw_val:
            evidence.append(EvidenceItem(field=field_name, quote=quote))
    return evidence


def _build_suggested_areas(
    tags: list[str],
    requested_areas: list[str],
    areas_map: dict[str, Any],
) -> list[SuggestedArea]:
    """Suggest relevant open workshop areas based on inferred tags and requests."""
    suggestions: list[SuggestedArea] = []
    seen: set[str] = set()

    for tag in tags:
        area_id = _TAG_TO_AREA.get(tag)
        if not area_id or area_id in seen:
            continue
        area = areas_map.get(area_id)
        if area and area.get("status") == "open":
            source = "requested and matches" if area_id in requested_areas else "matches"
            suggestions.append(
                SuggestedArea(
                    area_id=area_id,
                    reason=f"{source} inferred '{tag}' interest ({area.get('name', area_id)}).",
                )
            )
            seen.add(area_id)

    for area_id in requested_areas:
        if area_id in seen:
            continue
        area = areas_map.get(area_id)
        if area and area.get("status") == "open":
            suggestions.append(
                SuggestedArea(
                    area_id=area_id,
                    reason=f"Requested by applicant ({area.get('name', area_id)} is open).",
                )
            )
            seen.add(area_id)

    return suggestions


def _collect_rule_questions_and_flags(
    rule_checks: list[RuleCheckRow],
) -> tuple[list[str], list[str]]:
    """Derive staff questions and review triggers from deterministic rule checks."""
    questions: list[str] = []
    review_reasons: list[str] = []

    for row in rule_checks:
        if row.check == "area_open" and row.result == "fail":
            review_reasons.append(f"Requested area {row.area_id} is unavailable ({row.detail})")
            questions.append(f"Confirm alternative area or waitlist for unavailable area {row.area_id}.")
        elif row.check == "age" and row.result in ("fail", "unclear"):
            review_reasons.append(f"Age/guardian check {row.result} for {row.area_id}: {row.detail}")
            questions.append(f"Verify age/guardian eligibility for {row.area_id} ({row.detail}).")
        elif row.check == "availability" and row.result in ("fail", "unclear"):
            review_reasons.append(f"Availability check {row.result} for {row.area_id}: {row.detail}")
            questions.append(f"Confirm weekly attendance schedule with applicant for {row.area_id}.")
        elif row.check == "induction" and row.result == "unclear":
            review_reasons.append(f"Induction record unclear for {row.area_id}: {row.detail}")
            questions.append(f"Verify prior induction certificate date for {row.area_id}.")
        elif row.check == "induction" and row.result == "fail":
            questions.append(f"Schedule safety induction for {row.area_id} ({row.detail}).")

    return questions, review_reasons


def draft_offline(
    raw_app: dict[str, Any],
    rule_checks: list[RuleCheckRow] | None = None,
    areas_map: dict[str, Any] | None = None,
) -> DraftRecord:
    """Create a complete DraftRecord deterministically with zero network calls."""
    sanitized = sanitize_application(raw_app, rule_checks=rule_checks)
    tags = extract_tags_offline(sanitized.clean_experience, sanitized.clean_project_idea)
    areas_lookup = areas_map or {}

    requested_str = ", ".join(sanitized.requested_areas) if sanitized.requested_areas else "unspecified areas"
    tags_str = ", ".join(tags) if tags else "no specific workshop tags"

    if sanitized.is_empty_or_trivial:
        summary = (
            f"Applicant requested {requested_str}, but provided minimal or non-descriptive text. "
            "Staff follow-up is needed before booking an induction."
        )
    elif sanitized.is_non_english:
        summary = (
            f"Non-English application requesting {requested_str} with inferred interests in {tags_str}. "
            "Staff should confirm translation and workshop expectations."
        )
    else:
        summary = (
            f"Applicant requested {requested_str}; offline draft identified {tags_str}. "
            "Check rule-check status and induction eligibility before deciding."
        )

    suggested_areas = _build_suggested_areas(tags, sanitized.requested_areas, areas_lookup)
    evidence = _extract_verbatim_evidence(sanitized)

    questions, rule_reasons = _collect_rule_questions_and_flags(sanitized.rule_checks)
    if sanitized.is_empty_or_trivial:
        questions.append("Ask applicant to describe their experience and intended project.")
    if sanitized.has_sensitive_disclosure:
        questions.append("Review disclosed safety/health/personal context directly with applicant.")
    if _COMMERCIAL_RE.search(f"{sanitized.clean_experience} {sanitized.clean_project_idea}"):
        questions.append("Confirm whether commercial/market production complies with workshop policy.")

    combined_reasons = list(dict.fromkeys([*sanitized.review_reasons, *rule_reasons]))
    needs_review = bool(combined_reasons)

    # Deduplicate questions preserving order.
    deduped_questions = list(dict.fromkeys(questions))

    return DraftRecord(
        application_id=sanitized.application_id,
        tags=tags,
        summary=summary,
        suggested_areas=suggested_areas,
        evidence=evidence,
        questions_for_staff=deduped_questions,
        needs_review=needs_review,
        review_reasons=combined_reasons,
        drafted_by="offline",
        model="",
    )
