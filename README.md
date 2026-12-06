# Brasswork Makerspace — Application Review Tool

> **AI drafts, a person decides.** Nothing in this tool makes or automates any decision about an applicant.

A human-in-the-loop intake pipeline, deterministic rule checker, evaluation harness, and one-command local review web app (`Python + DuckDB + FastAPI + React/TypeScript`) for Brasswork Makerspace.

---

## 1. Setup on a Clean Machine

### Prerequisites
- Python 3.11+ (tested on Python 3.12)
- *(Optional, only needed if modifying the frontend source)* Node.js 20+ (compiled static assets are already bundled in `src/brasswork/static/` so the web app runs with Python alone)

### Installation
```bash
git clone https://github.com/Pran-droid/Brasswork_Take_Home_Task.git
cd Brasswork_Take_Home_Task

python -m venv .venv
# Linux / macOS:
source .venv/bin/activate
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1

pip install -e ".[dev]"
```

Configure environment variables by copying `.env.example` to `.env` (not needed for `--offline` mode):
```env
LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
LLM_MODEL=gemini-3.1-flash-lite
LLM_API_KEY=<your-api-key>
```

---

## 2. How to Run the Pipeline

### With an OpenAI-Compatible Model
```bash
brasswork-pipeline --input data --output output
```
*(Or via module invocation: `python -m brasswork.cli --input data --output output`)*

### In Offline Mode (Zero Network Calls, No API Key Required)
```bash
brasswork-pipeline --input data --output output --offline
```

Both modes write all required artifacts into `--output`:
- `rejected.csv` (`line_number, application_id, reason`)
- `superseded.csv` (`application_id, replaced_by`)
- `rule_checks.csv` (`application_id, area_id, check, result, detail`)
- `drafts.jsonl` (one JSON draft object per current application)
- `brasswork.duckdb` (normalized SQL tables + separate staff `decisions` & `decision_history`)

---

## 3. How to Run the Review Web App (One Command)

```bash
brasswork-app --input data --output output
```
*(Or `python -m brasswork.cli serve --input data --output output --open`)*

Open **http://127.0.0.1:8000** in your browser. Staff can:
- Filter current applications by search text, requested area, deterministic rule state, `needs_review` flag, draft tag, and staff decision status.
- Inspect raw submission details, code-computed rule checks, and the clearly badged model draft (`DRAFT ONLY • NOT A DECISION`).
- Record or update human decisions (`book_induction`, `ask_more_info`, `decline` with mandatory reason) stored separately from AI drafts with an immutable change history.
- Export all staff decisions to `decisions.csv`.

*(To rebuild the React + TypeScript frontend after editing `frontend/src/`: `cd frontend && npm install && npm run build`.)*

---

## 4. How to Run Tests & Evaluation

```bash
# Lint & automated test suite
ruff check src tests
pytest -v

# Run evaluation on data/labelled_sample.jsonl (offline vs configured LLM)
brasswork-eval --input data/labelled_sample.jsonl --output output/eval.md --runs 3
```

---

## 5. Models Used & Bonus Local Model Benchmark

### Hosted Model (Committed `output/`)
- **Endpoint:** Google Gemini OpenAI-compatible API (`https://generativelanguage.googleapis.com/v1beta/openai/`)
- **Model:** `gemini-3.1-flash-lite`

### Bonus: Local Model Setup & Hardware
- **Model:** `bartowski/Qwen2.5-7B-Instruct-GGUF:Q4_K_M`
- **Parameters & Quantisation:** `7.6B` parameters (`7,615,616,512`), `Q4_K_M` (`4.68 GB` GGUF)
- **Runtime & Version:** `llama.cpp` (`llama-server`) `version: 1.1.0-dev (build 12774, commit 171527522)` (Clang 22.1.8, Windows x86_64)
- **Hardware:** NVIDIA GeForce RTX 5060 Laptop GPU (`8,151 MiB` VRAM; `6,155 MiB` used with full offload), Intel Core Ultra 9 275HX, 32 GB RAM
- **Local Endpoint:** `http://127.0.0.1:9931/v1`

### Benchmark Comparison on `data/labelled_sample.jsonl` (30 samples, 3 runs each)

All numbers below were generated directly by `brasswork-eval` (see `output/eval.md`):

| Mode / Label | Model | Tag Exact Match | Tag Micro-F1 | Tag Macro-F1 | `needs_review` Acc | Run-to-Run Tag Exact | Mean Latency (s/draft) | Median Latency (s/draft) |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `offline-deterministic` | `(none)` | 93.3% | 0.977 | 0.982 | 100.0% | 100.0% | 0.0001 | 0.0001 |
| `hosted-gemini` | `gemini-3.1-flash-lite` | 90.0% | 0.966 | 0.971 | 100.0% | 100.0% | 3.6918 | 1.4869 |
| `local-llamacpp` | `bartowski/Qwen2.5-7B-Instruct-GGUF:Q4_K_M` | 82.2% | 0.927 | 0.941 | 100.0% | 96.7% | 3.0107 | 2.8841 |

**Key Takeaways:**
- `hosted-gemini` (`gemini-3.1-flash-lite`) achieved **100.0% recall** and **0.966 micro-F1** on tags, **100.0% `needs_review` accuracy**, **100.0% run-to-run consistency** across 3 runs, and `1.49s` median latency (free-tier 15 RPM backoff raised mean latency to `3.69s`, max `49.02s`). All 205 applications in `output/drafts.jsonl` completed cleanly (`drafted_by="llm"`, zero fallbacks).
- `local-llamacpp` (`Qwen2.5-7B-Instruct Q4_K_M` on RTX 5060) matched **100.0% `needs_review` accuracy** with `96.7%` run-to-run tag consistency, predictable `~3.0s` local latency with no rate limits, and full data locality, trading off ~8 points in tag exact match (`82.2%`, `0.927` micro-F1) due to occasional over-inference (e.g., bicycle parts → `metalwork`).

---

## 6. Demo Recording
- Add or link your `<= 3 minute` screen recording of the review web app here before final submission.
