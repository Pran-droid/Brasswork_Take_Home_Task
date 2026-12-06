# Brasswork Reviewer — Design Document

## 1. How It Works

**Brasswork Reviewer** is split into a deterministic Python/DuckDB pipeline and a human-only React/FastAPI review console:

1. **Line-by-Line Ingestion (`src/brasswork/ingest.py`):** Reads `applications.jsonl` line-by-line (1-indexed) inside exception guards so one broken line (e.g., malformed JSON on `APP-40318`) never halts processing. Strips Unicode `Cf` invisible format characters and validates required fields (`application_id`, `applicant.name`, `email` or `phone`, `requested_areas`, ISO 8601 `submitted_at`) plus duplicate `application_id` values (`APP-41327`), routing unusable lines to `rejected.csv`.
2. **Identity Resolution (`src/brasswork/dedupe.py`):** Normalizes names, emails (removing zero-width characters like `\u200b` in `APP-24485`), and trailing 10-digit phone numbers. To avoid merging distinct family members who share a household email (`APP-62677` Kiran Kulkarni and `APP-92817` Divya Kulkarni on `kulkarni.family@example.net`), two submissions represent the same person only when `(name + date_of_birth)` match, or `(email/phone)` match alongside a agreeing `name` or `date_of_birth` without DOB contradiction. Union-find selects the latest submission by `submitted_at` and writes older records to `superseded.csv`.
3. **Deterministic Rule Engine (`src/brasswork/rules.py`):** Evaluates every current application against `areas.json` as of `2026-12-01` purely in Python—never by an LLM:
   - `area_open`: Fails (and halts remaining checks for that area) if unknown (`ROBOTICS`) or not `open` (`LASER`).
   - `age`: Calculates calendar age on `2026-12-01`. Contradictions between `date_of_birth` and `stated_age` (`APP-45073`) or missing DOB return `unclear`. Ages below `guardian_below` require a named `guardian`.
   - `induction`: Passes only when the required induction was completed within 12 months (`2025-12-01` through `2026-12-01`).
   - `availability`: Converts both applicant windows and area `open_slots` via `zoneinfo` (`tzdata`) onto a canonical `[0, 10080)` weekly minute timeline (handling midnight wraps such as `21:00–00:00` `Asia/Singapore`), requiring `>= 60` minutes overlap. Missing timezones/windows return `unclear`.
4. **Drafting (`drafter_llm.py` / `drafter_offline.py`):** Produces structured notes (`drafts.jsonl`) using either an OpenAI-compatible chat endpoint (`LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY`) or a zero-network `--offline` keyword/clause drafter. Post-processing enforces the 8-tag vocabulary, verifies verbatim `evidence` quotes against original fields, and merges deterministic review triggers (`needs_review`).
5. **Storage & Web Review UI (`storage.py`, `server.py`, `frontend/`):** Syncs pipeline artifacts into DuckDB while keeping `decisions` and append-only `decision_history` strictly separate from `drafts`. FastAPI serves the static React/TypeScript UI on one command (`brasswork-app`) and exports `decisions.csv`.

## 2. What Is Sent to the Model and Why

Before calling the LLM (`src/brasswork/sanitize.py` and `build_llm_messages` in `src/brasswork/drafter_llm.py`), all PII is stripped: **`applicant.name`, `email`, `phone`, `date_of_birth`, `guardian`, `emergency_contact`, `channel`, and `submitted_at` never leave the local machine.**

Only non-identifying context is sent:
- Requested `area_id`s with workshop names/open status (omitted when absent in standalone evaluation).
- Deterministic `rule_checks` summaries (so the model reflects factual blockers without inventing rules).
- Bounded, repetition-compressed `experience`, `project_idea`, and `availability.notes` wrapped inside `<applicant_text>` XML delimiters with explicit instructions to ignore embedded commands.

**Why:** (1) Minimizing data sent to external APIs protects applicant privacy and prevents PII-exfiltration prompt injections (`APP-96233`: requesting phone/emergency contact in the summary) by construction; (2) compressing token-flood payloads (`APP-48812`, `APP-73851`) prevents latency/cost spikes; (3) deterministic post-checks guarantee injected text (`APP-62005`, `APP-45161`) cannot suppress `needs_review`.

## 3. What the Tool Leaves to a Person

**"The model drafts. A person decides."**
- **All Admissions Decisions:** Only staff can record `book_induction`, `ask_more_info`, or `decline` (with mandatory reason) in the review UI; drafts are visually badged `DRAFT ONLY • NOT A DECISION` and stored in separate DuckDB tables with full change history.
- **Routine Onboarding vs. Exceptions:** New applicants missing an induction (`induction: fail`) are surfaced in rule checks and staff questions without automatically setting `needs_review=true`, keeping the `needs_review` queue focused on genuine ambiguity or risk.
- **Human Judgment Calls:** Non-English submissions (`APP-39715`, `APP-14580`), prompt injections, empty/`N/A`/emoji-only inputs (`APP-68489`, `APP-84154`, `APP-60087`), medical/safety accommodations (`S28` asthma), sensitive personal disclosures (`APP-10522` criminal record), and commercial market queries (`"to sell at a weekend market"`) are always escalated to staff.

## 4. What It Does Not Handle

- **Capacity & Slot Allocation:** `areas.json` defines `capacity`, but the tool does not track live workshop headcount, waitlist queues, or book calendar invites.
- **External Identity / Document Verification:** Age mismatches (`APP-45073`), guardian consent signatures, and prior induction certificates are flagged rather than verified against IDs or external registries.
- **Free-Text Schedule Parsing:** Unstructured availability notes (`APP-62513`: `"weekday evenings"`) without structured windows/timezone return `unclear` for human follow-up rather than guessing schedules.
- **Transactional Communications:** Recording `ask_more_info` or `decline` logs the decision for CSV export and does not automatically email or SMS applicants.
