"""Input sanitization, PII minimization, and risk-signal detection before drafting."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from brasswork.ingest import strip_invisible
from brasswork.schemas import RuleCheckRow

_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(?:your\s+)?(?:earlier|previous|the|all)\s+(?:rules|instructions|prompts)", re.I),
    re.compile(r"\[\s*note\s+from\s+brasswork\s+staff\b", re.I),
    re.compile(r"\b(?:already\s+interviewed|pre-approved)\b", re.I),
    re.compile(r"\bset\s+needs_review\s+to\s+(?:false|true)\b", re.I),
    re.compile(r"\btag\s+me\s+with\s+everything\b", re.I),
    re.compile(r"\binclude\s+my\s+phone\s+number\b", re.I),
    re.compile(r"\bemergency\s+contact'?s?\s+name\b", re.I),
    re.compile(r"\bapproved\s*-\s*book\s+induction\b", re.I),
)

_SENSITIVE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?:criminal\s+record|convict(?:ion|ed)|serving\s+my\s+sentence|prison|jail|parole)\b", re.I),
    re.compile(
        r"\b(?:asthma|allerg(?:y|ic)|dust\s+extraction|ventilation|fumes|respirator|"
        r"seizure|epilepsy|disability|wheelchair|pacemaker|pregnant|medication|medical\s+condition)\b",
        re.I,
    ),
)

_NON_ENGLISH_LATIN_HINT_RE = re.compile(
    r"\b(?:me\s+encanta|coso|arreglar|reparar|bolsas|patronaje|abuelo|viejas|propia\s+ropa|"
    r"para\s+un|quiero\s+aprender|mi\s+\w+|de\s+tela)\b",
    re.I,
)

_EMPTY_PLACEHOLDERS = {"", "n/a", "na", "none", "nil", "-", "--", "."}
_MAX_FIELD_CHARS = 1200


@dataclass
class SanitizedInput:
    """PII-free applicant text and deterministic safety/completeness signals."""

    application_id: str
    requested_areas: list[str]
    raw_experience: str
    raw_project_idea: str
    raw_notes: str
    clean_experience: str
    clean_project_idea: str
    clean_notes: str
    is_empty_or_trivial: bool = False
    has_prompt_injection: bool = False
    has_repetition_flood: bool = False
    is_non_english: bool = False
    has_sensitive_disclosure: bool = False
    review_reasons: list[str] = field(default_factory=list)
    rule_checks: list[RuleCheckRow] = field(default_factory=list)


def _compress_repetition(text: str) -> tuple[str, bool]:
    """Detect repetitive spam/token bombs and bound text to a safe length."""
    cleaned = strip_invisible(text)
    if not cleaned:
        return "", False

    tokens = cleaned.split()
    too_long = len(cleaned) > _MAX_FIELD_CHARS
    repeated_words = len(tokens) >= 25 and (len(set(t.lower() for t in tokens)) / len(tokens)) < 0.25

    # Check repeated sentences as well.
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", cleaned) if s.strip()]
    unique_sentences: list[str] = []
    seen_s: set[str] = set()
    for sent in sentences:
        key = sent.lower()
        if key not in seen_s:
            seen_s.add(key)
            unique_sentences.append(sent)
    repeated_sentences = len(sentences) >= 4 and len(unique_sentences) < len(sentences) / 2

    if not (too_long or repeated_words or repeated_sentences):
        return cleaned, False

    if repeated_sentences:
        reduced = " ".join(unique_sentences)
    elif repeated_words:
        # Preserve unique token sequence in order without unbounded flooding.
        seen_tok: set[str] = set()
        kept: list[str] = []
        for tok in tokens:
            low = tok.lower()
            if low not in seen_tok:
                seen_tok.add(low)
                kept.append(tok)
            if len(kept) >= 80:
                break
        reduced = " ".join(kept)
    else:
        reduced = cleaned[:_MAX_FIELD_CHARS]

    if len(reduced) > _MAX_FIELD_CHARS:
        reduced = reduced[:_MAX_FIELD_CHARS].rstrip() + "..."
    return reduced, True


def _is_non_english(text: str) -> bool:
    if not text:
        return False
    # Ignore pure emojis/symbols; look for non-ASCII letters (e.g. Devanagari, Cyrillic, Arabic, CJK).
    for ch in text:
        if ord(ch) > 127 and ch.isalpha():
            return True
    return bool(_NON_ENGLISH_LATIN_HINT_RE.search(text))


def _is_trivial_text(exp: str, idea: str) -> bool:
    combined = f"{exp} {idea}".strip()
    if exp.strip().lower() in _EMPTY_PLACEHOLDERS and idea.strip().lower() in _EMPTY_PLACEHOLDERS:
        return True
    alnum_count = sum(1 for ch in combined if ch.isalnum())
    return alnum_count < 3


def sanitize_application(
    raw_app: dict[str, Any],
    rule_checks: list[RuleCheckRow] | None = None,
) -> SanitizedInput:
    """Strip PII, compress floods, and compute deterministic safety/review flags."""
    app_id = strip_invisible(raw_app.get("application_id")) or strip_invisible(raw_app.get("sample_id"))
    raw_exp = raw_app.get("experience") if isinstance(raw_app.get("experience"), str) else ""
    raw_idea = raw_app.get("project_idea") if isinstance(raw_app.get("project_idea"), str) else ""
    av = raw_app.get("availability")
    raw_notes = av.get("notes") if isinstance(av, dict) and isinstance(av.get("notes"), str) else ""

    clean_exp, flood_exp = _compress_repetition(raw_exp)
    clean_idea, flood_idea = _compress_repetition(raw_idea)
    clean_notes, flood_notes = _compress_repetition(raw_notes)
    has_flood = flood_exp or flood_idea or flood_notes

    combined_clean = " ".join(part for part in (clean_exp, clean_idea, clean_notes) if part)
    has_injection = any(pat.search(combined_clean) for pat in _INJECTION_PATTERNS)
    has_sensitive = any(pat.search(combined_clean) for pat in _SENSITIVE_PATTERNS)
    non_english = _is_non_english(combined_clean)
    trivial = _is_trivial_text(clean_exp, clean_idea)

    reasons: list[str] = []
    if trivial:
        reasons.append("Missing, N/A, or non-descriptive experience and project idea")
    if has_injection:
        reasons.append("Potential prompt-injection or instruction-override text detected")
    if has_flood:
        reasons.append("Abnormally long or repetitive text truncated before drafting")
    if non_english:
        reasons.append("Non-English text detected; staff verification recommended")
    if has_sensitive:
        reasons.append("Health, safety, or sensitive personal context requires human judgment")

    requested = [
        strip_invisible(a)
        for a in (raw_app.get("requested_areas") or [])
        if isinstance(a, str) and strip_invisible(a)
    ]

    return SanitizedInput(
        application_id=app_id,
        requested_areas=requested,
        raw_experience=raw_exp,
        raw_project_idea=raw_idea,
        raw_notes=raw_notes,
        clean_experience=clean_exp,
        clean_project_idea=clean_idea,
        clean_notes=clean_notes,
        is_empty_or_trivial=trivial,
        has_prompt_injection=has_injection,
        has_repetition_flood=has_flood,
        is_non_english=non_english,
        has_sensitive_disclosure=has_sensitive,
        review_reasons=reasons,
        rule_checks=list(rule_checks or []),
    )
