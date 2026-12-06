# Changelog

All notable changes to this project will be documented in this file.

## [1.0.0] - 2026-12-06

### Added
- OpenAI-compatible LLM drafter (`src/brasswork/drafter_llm.py`) with PII removal (`sanitize.py`), repetition-flood compression, prompt-injection defense, verbatim quote verification, exponential-backoff retries, and `LLM_BASE_URL` / `LLM_MODEL` / `LLM_API_KEY` configuration.
- Automated evaluation runner (`src/brasswork/eval.py` / `brasswork-eval`) measuring tag accuracy/F1, `needs_review` confusion matrix, error breakdowns, 3-run consistency, and latency on `data/labelled_sample.jsonl` into `output/eval.md`.
- DuckDB analytical & decision audit layer (`src/brasswork/storage.py`) separating AI drafts from human decisions and preserving an immutable `decision_history` log across pipeline re-runs.
- One-command local review web app (`brasswork-app` / FastAPI + compiled React & TypeScript UI) supporting multi-facet filtering, clear `DRAFT ONLY` visual separation, human decision recording (`book_induction`, `ask_more_info`, `decline` with required reason), change history timeline, and `decisions.csv` export.
- Multi-model evaluation comparison (`offline-deterministic`, hosted `gemini-3.1-flash-lite`, and local `llama.cpp` `Qwen2.5-7B-Instruct-GGUF:Q4_K_M`) plus `DESIGN.md`, `AI_LOG.md`, and complete `output/` artifacts.

### Changed
- Refined LLM prompt and message formatting after initial evaluation showed `needs_review` over-flagging when `requested_areas` was absent and over-inference of `electronics` on general `repair`/`software` applications.

## [0.1.0] - 2026-12-05

### Added
- Line-by-line JSONL ingestion and schema validation emitting `rejected.csv` without crashing on malformed lines (`APP-40318`).
- Identity normalization and deduplication emitting `superseded.csv` (handles zero-width characters while keeping distinct siblings sharing a family email separate).
- Deterministic rule engine evaluating `area_open`, `age` (with `min_age`, `guardian_below`, and `stated_age` consistency checks), 12-month `induction` validity, and multi-timezone `availability` overlaps (`>= 60` minutes) as of `2026-12-01`.
- PII-free sanitization and `--offline` deterministic drafter emitting schema-validated `drafts.jsonl`.
- Unified CLI (`brasswork-pipeline` / `python -m brasswork.cli`), `pytest` test suite, `.env.example`, and GitHub Actions CI workflow.
