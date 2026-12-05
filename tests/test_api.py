"""Tests for DuckDB storage, FastAPI endpoints, decision audit history, and CSV export."""

from __future__ import annotations

import csv
import io
from pathlib import Path

from fastapi.testclient import TestClient

from brasswork.pipeline import run_pipeline
from brasswork.server import create_app


def test_review_api_workflow_and_decision_history(tmp_path: Path) -> None:
    run_pipeline(input_dir=Path("data"), output_dir=tmp_path, offline=True)
    app = create_app(output_dir=tmp_path, input_dir=Path("data"))
    client = TestClient(app)

    home_resp = client.get("/")
    assert home_resp.status_code == 200
    assert "Brasswork Makerspace" in home_resp.text

    meta_resp = client.get("/api/meta")
    assert meta_resp.status_code == 200
    meta = meta_resp.json()
    assert len(meta["rejected"]) == 4
    assert len(meta["superseded"]) == 1

    list_resp = client.get("/api/applications", params={"area": "METAL"})
    assert list_resp.status_code == 200
    data = list_resp.json()
    assert data["stats"]["total"] == 205
    assert len(data["items"]) > 0
    target_id = data["items"][0]["application_id"]

    detail_resp = client.get(f"/api/applications/{target_id}")
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["draft"]["is_draft"] is True
    assert detail["decision"] is None
    assert detail["decision_history"] == []

    # 1. Book an induction
    r1 = client.post(
        f"/api/applications/{target_id}/decision",
        json={"decision": "book_induction", "reason": "Slots match Sat 14:00", "reviewer": "Asha"},
    )
    assert r1.status_code == 200
    assert r1.json()["decision"]["decision"] == "book_induction"
    assert len(r1.json()["decision_history"]) == 1

    # 2. Decline without reason -> 422 validation error
    r_bad = client.post(
        f"/api/applications/{target_id}/decision",
        json={"decision": "decline", "reason": "   ", "reviewer": "Asha"},
    )
    assert r_bad.status_code == 422

    # 3. Ask for more info, then decline with valid reason -> history keeps all changes
    r2 = client.post(
        f"/api/applications/{target_id}/decision",
        json={"decision": "ask_more_info", "reason": "Need guardian signature", "reviewer": "Ravi"},
    )
    assert r2.status_code == 200
    r3 = client.post(
        f"/api/applications/{target_id}/decision",
        json={"decision": "decline", "reason": "Area closed until Feb 2027", "reviewer": "Asha"},
    )
    assert r3.status_code == 200
    hist = r3.json()["decision_history"]
    assert [h["decision"] for h in hist] == ["decline", "ask_more_info", "book_induction"]
    assert r3.json()["draft"]["is_draft"] is True

    # 4. Export decisions.csv
    exp = client.get("/api/export/decisions.csv")
    assert exp.status_code == 200
    assert "text/csv" in exp.headers["content-type"]
    rows = list(csv.DictReader(io.StringIO(exp.text)))
    assert len(rows) == 1
    assert rows[0]["application_id"] == target_id
    assert rows[0]["decision"] == "decline"
    assert rows[0]["change_count"] == "3"

    # 5. Re-running pipeline preserves staff decisions and audit history
    run_pipeline(input_dir=Path("data"), output_dir=tmp_path, offline=True)
    app_after = create_app(output_dir=tmp_path, input_dir=Path("data"))
    client_after = TestClient(app_after)
    detail_after = client_after.get(f"/api/applications/{target_id}").json()
    assert detail_after["decision"]["decision"] == "decline"
    assert len(detail_after["decision_history"]) == 3
