# Changelog

All notable changes to this project will be documented in this file.

## [0.1.0] - 2026-12-05

### Added
- Line-by-line JSONL ingestion and schema validation emitting `rejected.csv` without crashing on malformed lines (`APP-40318`).
- Identity normalization and deduplication emitting `superseded.csv` (handles zero-width characters while keeping distinct siblings sharing a family email separate).
- Deterministic rule engine evaluating `area_open`, `age` (with `min_age`, `guardian_below`, and `stated_age` consistency checks), 12-month `induction` validity, and multi-timezone `availability` overlaps (`>= 60` minutes) as of `2026-12-01`.
- PII-free sanitization and `--offline` deterministic drafter emitting schema-validated `drafts.jsonl`.
- Unified CLI (`brasswork-pipeline` / `python -m brasswork.cli`), `pytest` test suite, `.env.example`, and GitHub Actions CI workflow.
