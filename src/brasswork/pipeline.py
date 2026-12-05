"""End-to-end CLI pipeline orchestrator writing all required outputs."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from brasswork.dedupe import deduplicate_applications
from brasswork.drafter_offline import draft_offline
from brasswork.ingest import ingest_applications
from brasswork.rules import evaluate_rule_checks, load_areas_config
from brasswork.schemas import DraftRecord, RejectedRow, RuleCheckRow, SupersededRow
from brasswork.storage import BrassworkStore


def _write_rejected_csv(path: Path, rows: list[RejectedRow]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["line_number", "application_id", "reason"])
        for row in rows:
            writer.writerow([row.line_number, row.application_id, row.reason])


def _write_superseded_csv(path: Path, rows: list[SupersededRow]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["application_id", "replaced_by"])
        for row in rows:
            writer.writerow([row.application_id, row.replaced_by])


def _write_rule_checks_csv(path: Path, rows: list[RuleCheckRow]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["application_id", "area_id", "check", "result", "detail"])
        for row in rows:
            writer.writerow([row.application_id, row.area_id, row.check, row.result, row.detail])


def _write_drafts_jsonl(path: Path, drafts: list[DraftRecord]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for draft in drafts:
            handle.write(json.dumps(draft.model_dump(), ensure_ascii=False) + "\n")


def run_pipeline(
    input_dir: Path,
    output_dir: Path,
    offline: bool = False,
) -> dict[str, Any]:
    """Run ingestion, deduplication, deterministic rule checks, and drafting."""
    applications_path = input_dir / "applications.jsonl"
    areas_path = input_dir / "areas.json"
    if not applications_path.exists():
        raise FileNotFoundError(f"Missing applications file: {applications_path}")
    if not areas_path.exists():
        raise FileNotFoundError(f"Missing areas config: {areas_path}")

    output_dir.mkdir(parents=True, exist_ok=True)
    areas_config = load_areas_config(areas_path)

    valid_apps, rejected = ingest_applications(applications_path)
    current_apps, superseded = deduplicate_applications(valid_apps)
    rule_checks = evaluate_rule_checks(current_apps, areas_config)

    checks_by_app: dict[str, list[RuleCheckRow]] = {}
    for row in rule_checks:
        checks_by_app.setdefault(row.application_id, []).append(row)

    areas_map = areas_config["areas"]
    if offline:
        drafts = [
            draft_offline(app.raw, rule_checks=checks_by_app.get(app.application_id, []), areas_map=areas_map)
            for app in current_apps
        ]
    else:
        # Imported lazily so --offline never loads network client modules unnecessarily.
        from brasswork.drafter_llm import draft_batch_llm

        drafts = draft_batch_llm(
            current_apps=current_apps,
            checks_by_app=checks_by_app,
            areas_map=areas_map,
        )

    _write_rejected_csv(output_dir / "rejected.csv", rejected)
    _write_superseded_csv(output_dir / "superseded.csv", superseded)
    _write_rule_checks_csv(output_dir / "rule_checks.csv", rule_checks)
    _write_drafts_jsonl(output_dir / "drafts.jsonl", drafts)

    store = BrassworkStore(output_dir / "brasswork.duckdb")
    store.sync_pipeline_outputs(
        current_apps=current_apps,
        rule_checks=rule_checks,
        drafts=drafts,
        rejected=rejected,
        superseded=superseded,
    )

    return {
        "total_valid": len(valid_apps),
        "rejected": len(rejected),
        "superseded": len(superseded),
        "current": len(current_apps),
        "rule_checks": len(rule_checks),
        "drafts": len(drafts),
        "offline": offline,
    }
