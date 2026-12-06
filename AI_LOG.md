# AI Usage Log

## Tools Used and Purpose

- **Antigravity Agentic Coding Assistant (Gemini):** Used interactively in the workspace for architecture planning, read-only exploration of edge cases in `data/applications.jsonl` and `data/labelled_sample.jsonl`, writing Python pipeline modules (`ingest`, `dedupe`, `rules`, `sanitize`, `drafter_offline`, `drafter_llm`, `eval`, `storage`, `server`), scaffolding the React + TypeScript UI, writing `pytest` test cases, and iterating on prompt boundaries after running empirical evaluations.
- **Hosted LLM under test (`gemini-3.1-flash-lite`, preceded by `gemini-3.5-flash-lite` during prompt tuning):** Used strictly at runtime by `brasswork-pipeline` and `brasswork-eval` to draft application notes.
- **Local LLM under test (`bartowski/Qwen2.5-7B-Instruct-GGUF:Q4_K_M` via `llama.cpp` `llama-server`):** Used strictly at runtime by `brasswork-eval` for the local vs. hosted benchmark comparison.

---

## Places Where the AI Was Wrong or Changed, and How We Noticed

### 1. Missing `tzdata` Dependency on Windows (`ZoneInfoNotFoundError`)
- **What the AI assumed:** The initial implementation and overlap verification script used Python's standard-library `zoneinfo.ZoneInfo("Asia/Kolkata")` assuming the operating system always provides IANA timezone definitions.
- **How we noticed:** Running the timezone overlap script against `data/applications.jsonl` on Windows 11 Python 3.12 immediately crashed with `ZoneInfoNotFoundError: No time zone found with key Asia/Kolkata` (`ModuleNotFoundError: No module named 'tzdata'`).
- **What we changed:** Added `tzdata>=2024.1` directly to `dependencies` in `pyproject.toml` so clean installs on Windows, macOS, and Linux resolve all IANA timezones reliably, and added multi-timezone tests in `tests/test_rules.py`.

### 2. Non-Existent Frontend Package Version (`@types/react-dom@^18.3.12`)
- **What the AI generated:** When scaffolding `frontend/package.json`, the assistant pinned `"@types/react-dom": "^18.3.12"` alongside `"@types/react": "^18.3.12"`.
- **How we noticed:** Running `npm install` failed immediately with `npm error code ETARGET: No matching version found for @types/react-dom@^18.3.12`.
- **What we changed:** Updated both `@types/react` and `@types/react-dom` to `^18.3.0`, re-ran `npm install` and `tsc -b && vite build`, and verified clean compilation with zero errors.

### 3. Prompt Design Bias Causing `needs_review` False Positives and Tag Drops
- **What the AI wrote initially:** In `src/brasswork/drafter_llm.py`, `build_llm_messages()` emitted `"Requested areas:\n- (not specified)"` whenever `requested_areas` was absent (as in `labelled_sample.jsonl`), the JSON schema template showed `"needs_review": true` and `"area_id": "ELEC"`, and the prompt told the model to ignore `"day-job skills"`.
- **How we noticed:** Running `brasswork-eval` on `labelled_sample.jsonl` exposed catastrophic first-pass scores:
  - `local-llamacpp` (`Qwen2.5-7B-Instruct Q4_K_M`) scored only **23.3% `needs_review` accuracy** (flagging 27/30 clean items because `requested_areas` was `"not specified"`) and **58.9% tag exact match**.
  - `hosted-gemini` (`gemini-3.5-flash-lite`) scored **56.7% tag exact match** because it dropped `software` on `"I write Python scripts at work"` (`S02`, `S05`, `S20`) and over-tagged `electronics` on general `repair` items (`S01`, `S03`, `S08`, `S09`, `S17`, `S19`).
- **What we changed:** Rewrote `build_llm_messages()` to omit `Requested areas:` when empty, changed schema placeholders to neutral values (`"AREA_ID"`, `"needs_review": false`), and added explicit positive/negative boundary rules in `_SYSTEM_PROMPT` distinguishing `electronics`, `repair`, `metalwork`, and contrasted vs. non-contrasted `software`. Re-running `brasswork-eval` raised `local-llamacpp` to **100.0% `needs_review` accuracy / 82.2% tag exact match** and `hosted-gemini` to **100.0% `needs_review` accuracy / 93.3% tag exact match**.

### 4. Naive Deduplication Risk on Shared Family Emails vs. Zero-Width Characters
- **What the AI initially proposed:** Early deduplication logic treated matching email or matching phone independently as sufficient to merge repeat applicants.
- **How we noticed:** Inspecting `data/applications.jsonl` revealed two deliberate edge cases: `APP-62677` (`Kiran Kulkarni`, DOB `2011-03-23`) and `APP-92817` (`Divya Kulkarni`, DOB `2013-09-29`) are two siblings sharing `kulkarni.family@example.net`, whereas `APP-24485` and `APP-76366` (`Zoya Menon`) share identity despite different phone numbers and an invisible `\u200b` zero-width space inside `"ZOYA.MENON66\u200b@EXAMPLE.COM"`.
- **What we changed:** Added `strip_invisible()` (removing Unicode `Cf` characters) and tightened `are_same_person()` in `src/brasswork/dedupe.py` to require corroborating `name` or `date_of_birth` without DOB contradiction before merging contact matches, backed by regression tests in `tests/test_dedupe.py`.

### 5. Outdated Model Default & Shared `httpx.Client` Thread Contention / Quota Handling
- **What happened:** Initial `.env` targeted `gemini-2.5-flash` (returned HTTP 404 from Google's endpoint), while `draft_batch_llm()` shared a single synchronous `httpx.Client` across `ThreadPoolExecutor` workers (causing a stall during the 205-item batch) and lacked Google `retry in Xs` parsing or fast-fail on daily RPD exhaustion (`500/day` hit on `gemini-3.5-flash-lite` mid-batch).
- **How we noticed & fixed:** Caught via API smoke tests, `task` process inspection, and `429` body inspection; switched `draft_batch_llm()` to sequential keep-alive execution by default (with isolated thread-local clients when `concurrency > 1`), added granular connect/read timeouts, progress logging, `retry in Xs` parsing, and daily-limit fast-fail, and generated the complete `output/` + `output/eval.md` run cleanly with `gemini-3.1-flash-lite`.
