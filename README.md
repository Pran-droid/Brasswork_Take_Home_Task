# Brasswork Makerspace — Application Review Tool

> **AI drafts, a person decides.** Nothing in this tool makes or automates a decision about an applicant.

## Setup (v0.1 Offline Pipeline)

```bash
python -m venv .venv
# Linux / macOS:
source .venv/bin/activate
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1

pip install -e ".[dev]"
```

## Run the Pipeline (Offline Mode)

```bash
brasswork-pipeline --input data --output output --offline
```

Or via module invocation:

```bash
python -m brasswork.cli --input data --output output --offline
```

This reads `applications.jsonl` and `areas.json` from `--input` and writes:
- `rejected.csv` (`line_number, application_id, reason`)
- `superseded.csv` (`application_id, replaced_by`)
- `rule_checks.csv` (`application_id, area_id, check, result, detail`)
- `drafts.jsonl` (one JSON draft object per current application)

## Run Tests

```bash
ruff check src tests
pytest -v
```
