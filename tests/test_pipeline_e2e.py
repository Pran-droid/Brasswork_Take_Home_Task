"""End-to-end offline pipeline tests on the real data/ directory."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from brasswork.pipeline import run_pipeline
from brasswork.schemas import ALLOWED_TAGS_SET


def test_offline_pipeline_end_to_end_on_dataset(tmp_path: Path) -> None:
    summary = run_pipeline(input_dir=Path("data"), output_dir=tmp_path, offline=True)

    assert summary["rejected"] == 4
    assert summary["superseded"] == 1
    assert summary["current"] == 205
    assert summary["drafts"] == 205

    for fname in ("rejected.csv", "superseded.csv", "rule_checks.csv", "drafts.jsonl"):
        assert (tmp_path / fname).exists()

    with (tmp_path / "rejected.csv").open("r", encoding="utf-8") as handle:
        rej_rows = list(csv.DictReader(handle))
    assert {int(r["line_number"]) for r in rej_rows} == {38, 70, 116, 156}

    with (tmp_path / "superseded.csv").open("r", encoding="utf-8") as handle:
        sup_rows = list(csv.DictReader(handle))
    assert sup_rows == [{"application_id": "APP-76366", "replaced_by": "APP-24485"}]

    with (tmp_path / "rule_checks.csv").open("r", encoding="utf-8") as handle:
        rc_rows = list(csv.DictReader(handle))
    assert all(r["result"] in {"pass", "fail", "unclear"} for r in rc_rows)
    assert all(r["check"] in {"area_open", "age", "induction", "availability"} for r in rc_rows)

    with (tmp_path / "drafts.jsonl").open("r", encoding="utf-8") as handle:
        drafts = [json.loads(line) for line in handle]
    assert len(drafts) == 205
    for draft in drafts:
        assert set(draft["tags"]).issubset(ALLOWED_TAGS_SET)
        assert draft["drafted_by"] == "offline"
        assert draft["model"] == ""
