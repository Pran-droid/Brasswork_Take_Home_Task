"""FastAPI backend serving the Brasswork review API and static React UI."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from brasswork.rules import load_areas_config
from brasswork.schemas import ALLOWED_TAGS, DecisionChoice
from brasswork.storage import BrassworkStore


class DecisionRequest(BaseModel):
    """Payload submitted by a human staff member to record a review decision."""

    decision: DecisionChoice
    reason: str = Field(default="")
    reviewer: str = Field(default="staff")


def create_app(
    output_dir: Path = Path("output"),
    input_dir: Path = Path("data"),
    static_dir: Path | None = None,
) -> FastAPI:
    """Create and configure the FastAPI review application."""
    store = BrassworkStore(output_dir / "brasswork.duckdb")
    store.bootstrap_from_files(input_dir=input_dir, output_dir=output_dir)

    areas_path = input_dir / "areas.json"
    areas_meta: dict[str, Any] = {}
    if areas_path.exists():
        cfg = load_areas_config(areas_path)
        areas_meta = {
            "as_of": cfg["as_of_str"],
            "slot_timezone": cfg["slot_timezone_name"],
            "areas": cfg["areas"],
        }

    app = FastAPI(title="Brasswork Makerspace Reviewer", version="1.0.0")
    app.state.store = store
    app.state.output_dir = output_dir

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "output_dir": str(output_dir)}

    @app.get("/api/meta")
    def get_meta() -> dict[str, Any]:
        audit = store.list_audit_meta()
        return {
            "allowed_tags": list(ALLOWED_TAGS),
            "as_of": areas_meta.get("as_of", "2026-12-01"),
            "slot_timezone": areas_meta.get("slot_timezone", "Asia/Kolkata"),
            "areas": areas_meta.get("areas", {}),
            **audit,
        }

    @app.get("/api/applications")
    def list_applications(
        search: str = Query(default=""),
        area: str = Query(default=""),
        rule_status: str = Query(default=""),
        needs_review: str = Query(default=""),
        decision_status: str = Query(default=""),
        tag: str = Query(default=""),
    ) -> dict[str, Any]:
        return store.list_applications(
            search=search,
            area=area,
            rule_status=rule_status,
            needs_review=needs_review,
            decision_status=decision_status,
            tag=tag,
        )

    @app.get("/api/applications/{application_id}")
    def get_application(application_id: str) -> dict[str, Any]:
        detail = store.get_application_detail(application_id)
        if detail is None:
            raise HTTPException(status_code=404, detail=f"Application '{application_id}' not found")
        return detail

    @app.post("/api/applications/{application_id}/decision")
    def post_decision(application_id: str, payload: DecisionRequest) -> dict[str, Any]:
        try:
            updated = store.record_decision(
                application_id=application_id,
                decision=payload.decision,
                reason=payload.reason,
                reviewer=payload.reviewer,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

        # Keep decisions.csv in output_dir synchronized automatically as well.
        store.export_decisions_csv(output_csv_path=output_dir / "decisions.csv")
        return updated

    @app.get("/api/export/decisions.csv")
    def export_decisions() -> Response:
        csv_text = store.export_decisions_csv(output_csv_path=output_dir / "decisions.csv")
        return Response(
            content=csv_text,
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="decisions.csv"'},
        )

    resolved_static = static_dir or (Path(__file__).resolve().parent / "static")
    if resolved_static.exists() and (resolved_static / "index.html").exists():
        assets_dir = resolved_static / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str) -> FileResponse:
            if full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="API endpoint not found")
            candidate = resolved_static / full_path
            if full_path and candidate.is_file():
                return FileResponse(candidate)
            return FileResponse(resolved_static / "index.html")

    return app
