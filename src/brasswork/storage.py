"""DuckDB persistence layer for pipeline artifacts and staff decision audit history."""

from __future__ import annotations

import csv
import io
import json
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb

from brasswork.dedupe import deduplicate_applications
from brasswork.ingest import ingest_applications
from brasswork.rules import evaluate_rule_checks, load_areas_config
from brasswork.schemas import (
    DecisionChoice,
    DraftRecord,
    ParsedApplication,
    RejectedRow,
    RuleCheckRow,
    SupersededRow,
)


class BrassworkStore:
    """Thread-safe DuckDB repository separating AI drafts from human staff decisions."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_schema()

    def _connect(self) -> duckdb.DuckDBPyConnection:
        return duckdb.connect(str(self.db_path))

    def _init_schema(self) -> None:
        with self._lock, self._connect() as con:
            con.execute(
                """
                CREATE SEQUENCE IF NOT EXISTS seq_decision_history START 1;

                CREATE TABLE IF NOT EXISTS applications (
                    application_id VARCHAR PRIMARY KEY,
                    line_number INTEGER,
                    submitted_at VARCHAR,
                    channel VARCHAR,
                    applicant_name VARCHAR,
                    email VARCHAR,
                    phone VARCHAR,
                    date_of_birth VARCHAR,
                    stated_age INTEGER,
                    guardian_json VARCHAR,
                    requested_areas_json VARCHAR,
                    availability_json VARCHAR,
                    experience VARCHAR,
                    project_idea VARCHAR,
                    inductions_json VARCHAR,
                    emergency_contact_json VARCHAR,
                    raw_json VARCHAR
                );

                CREATE TABLE IF NOT EXISTS rule_checks (
                    application_id VARCHAR,
                    area_id VARCHAR,
                    check_name VARCHAR,
                    result VARCHAR,
                    detail VARCHAR
                );

                CREATE TABLE IF NOT EXISTS drafts (
                    application_id VARCHAR PRIMARY KEY,
                    tags_json VARCHAR,
                    summary VARCHAR,
                    suggested_areas_json VARCHAR,
                    evidence_json VARCHAR,
                    questions_json VARCHAR,
                    needs_review BOOLEAN,
                    review_reasons_json VARCHAR,
                    drafted_by VARCHAR,
                    model VARCHAR
                );

                CREATE TABLE IF NOT EXISTS rejected_records (
                    line_number INTEGER,
                    application_id VARCHAR,
                    reason VARCHAR
                );

                CREATE TABLE IF NOT EXISTS superseded_records (
                    application_id VARCHAR,
                    replaced_by VARCHAR
                );

                CREATE TABLE IF NOT EXISTS decisions (
                    application_id VARCHAR PRIMARY KEY,
                    decision VARCHAR NOT NULL,
                    reason VARCHAR NOT NULL,
                    reviewer VARCHAR NOT NULL,
                    updated_at VARCHAR NOT NULL
                );

                CREATE TABLE IF NOT EXISTS decision_history (
                    id BIGINT DEFAULT nextval('seq_decision_history'),
                    application_id VARCHAR NOT NULL,
                    decision VARCHAR NOT NULL,
                    reason VARCHAR NOT NULL,
                    reviewer VARCHAR NOT NULL,
                    changed_at VARCHAR NOT NULL
                );
                """
            )

    def sync_pipeline_outputs(
        self,
        current_apps: list[ParsedApplication],
        rule_checks: list[RuleCheckRow],
        drafts: list[DraftRecord],
        rejected: list[RejectedRow],
        superseded: list[SupersededRow],
    ) -> None:
        """Replace pipeline tables while preserving existing staff decisions and audit history."""
        with self._lock, self._connect() as con:
            con.execute("BEGIN TRANSACTION")
            try:
                con.execute("DELETE FROM applications")
                con.execute("DELETE FROM rule_checks")
                con.execute("DELETE FROM drafts")
                con.execute("DELETE FROM rejected_records")
                con.execute("DELETE FROM superseded_records")

                app_rows = []
                for app in current_apps:
                    raw = app.raw
                    applicant = raw.get("applicant") or {}
                    stated = applicant.get("stated_age")
                    try:
                        stated_int = int(stated) if stated is not None else None
                    except (TypeError, ValueError):
                        stated_int = None
                    app_rows.append(
                        (
                            app.application_id,
                            app.line_number,
                            app.submitted_at_raw,
                            str(raw.get("channel") or ""),
                            str(applicant.get("name") or ""),
                            str(applicant.get("email") or ""),
                            str(applicant.get("phone") or ""),
                            str(applicant.get("date_of_birth") or ""),
                            stated_int,
                            json.dumps(raw.get("guardian"), ensure_ascii=False),
                            json.dumps(raw.get("requested_areas") or [], ensure_ascii=False),
                            json.dumps(raw.get("availability") or {}, ensure_ascii=False),
                            str(raw.get("experience") or ""),
                            str(raw.get("project_idea") or ""),
                            json.dumps(raw.get("inductions") or [], ensure_ascii=False),
                            json.dumps(raw.get("emergency_contact") or {}, ensure_ascii=False),
                            json.dumps(raw, ensure_ascii=False),
                        )
                    )
                if app_rows:
                    con.executemany(
                        "INSERT INTO applications VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        app_rows,
                    )

                rc_rows = [
                    (rc.application_id, rc.area_id, rc.check, rc.result, rc.detail)
                    for rc in rule_checks
                ]
                if rc_rows:
                    con.executemany("INSERT INTO rule_checks VALUES (?, ?, ?, ?, ?)", rc_rows)

                draft_rows = [
                    (
                        d.application_id,
                        json.dumps(d.tags, ensure_ascii=False),
                        d.summary,
                        json.dumps([s.model_dump() for s in d.suggested_areas], ensure_ascii=False),
                        json.dumps([e.model_dump() for e in d.evidence], ensure_ascii=False),
                        json.dumps(d.questions_for_staff, ensure_ascii=False),
                        d.needs_review,
                        json.dumps(d.review_reasons, ensure_ascii=False),
                        d.drafted_by,
                        d.model,
                    )
                    for d in drafts
                ]
                if draft_rows:
                    con.executemany(
                        "INSERT INTO drafts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        draft_rows,
                    )

                if rejected:
                    con.executemany(
                        "INSERT INTO rejected_records VALUES (?, ?, ?)",
                        [(r.line_number, r.application_id, r.reason) for r in rejected],
                    )
                if superseded:
                    con.executemany(
                        "INSERT INTO superseded_records VALUES (?, ?)",
                        [(s.application_id, s.replaced_by) for s in superseded],
                    )
                con.execute("COMMIT")
            except Exception:
                con.execute("ROLLBACK")
                raise

    def bootstrap_from_files(self, input_dir: Path, output_dir: Path) -> None:
        """Populate DuckDB from existing input/output files when starting the app directly."""
        with self._lock, self._connect() as con:
            existing_count = con.execute("SELECT COUNT(*) FROM applications").fetchone()[0]
        if existing_count > 0:
            return

        apps_path = input_dir / "applications.jsonl"
        areas_path = input_dir / "areas.json"
        drafts_path = output_dir / "drafts.jsonl"
        if not (apps_path.exists() and areas_path.exists() and drafts_path.exists()):
            return

        valid_apps, rejected = ingest_applications(apps_path)
        current_apps, superseded = deduplicate_applications(valid_apps)

        rc_path = output_dir / "rule_checks.csv"
        if rc_path.exists():
            with rc_path.open("r", encoding="utf-8") as handle:
                rule_checks = [
                    RuleCheckRow(
                        application_id=row["application_id"],
                        area_id=row["area_id"],
                        check=row["check"],  # type: ignore[arg-type]
                        result=row["result"],  # type: ignore[arg-type]
                        detail=row["detail"],
                    )
                    for row in csv.DictReader(handle)
                ]
        else:
            rule_checks = evaluate_rule_checks(current_apps, load_areas_config(areas_path))

        with drafts_path.open("r", encoding="utf-8") as handle:
            drafts = [DraftRecord(**json.loads(line)) for line in handle if line.strip()]

        self.sync_pipeline_outputs(current_apps, rule_checks, drafts, rejected, superseded)

    def list_applications(
        self,
        search: str = "",
        area: str = "",
        rule_status: str = "",
        needs_review: str = "",
        decision_status: str = "",
        tag: str = "",
    ) -> dict[str, Any]:
        """Return filtered application summaries plus global dashboard counts via DuckDB SQL."""
        with self._lock, self._connect() as con:
            rows = con.execute(
                """
                SELECT
                    a.application_id,
                    a.submitted_at,
                    a.channel,
                    a.applicant_name,
                    a.email,
                    a.phone,
                    a.requested_areas_json,
                    a.experience,
                    a.project_idea,
                    d.tags_json,
                    d.summary,
                    d.needs_review,
                    d.drafted_by,
                    d.model,
                    dec.decision,
                    dec.reason AS decision_reason,
                    dec.reviewer,
                    dec.updated_at AS decision_updated_at,
                    COALESCE(
                        SUM(CASE WHEN rc.result = 'fail' AND rc.check_name != 'induction' THEN 1 ELSE 0 END),
                        0,
                    ) AS blocking_fail_count,
                    COALESCE(SUM(CASE WHEN rc.result = 'fail' THEN 1 ELSE 0 END), 0) AS fail_count,
                    COALESCE(SUM(CASE WHEN rc.result = 'unclear' THEN 1 ELSE 0 END), 0) AS unclear_count,
                    COALESCE(SUM(CASE WHEN rc.result = 'pass' THEN 1 ELSE 0 END), 0) AS pass_count
                FROM applications a
                LEFT JOIN drafts d ON a.application_id = d.application_id
                LEFT JOIN decisions dec ON a.application_id = dec.application_id
                LEFT JOIN rule_checks rc ON a.application_id = rc.application_id
                GROUP BY
                    a.application_id, a.submitted_at, a.channel, a.applicant_name,
                    a.email, a.phone, a.requested_areas_json, a.experience, a.project_idea,
                    d.tags_json, d.summary, d.needs_review, d.drafted_by, d.model,
                    dec.decision, dec.reason, dec.reviewer, dec.updated_at
                ORDER BY a.submitted_at DESC, a.application_id ASC
                """
            ).fetchall()

            meta_counts = con.execute(
                """
                SELECT
                    (SELECT COUNT(*) FROM rejected_records) AS rejected_count,
                    (SELECT COUNT(*) FROM superseded_records) AS superseded_count
                """
            ).fetchone()

        all_items: list[dict[str, Any]] = []
        stats = {
            "total": 0,
            "pending": 0,
            "book_induction": 0,
            "ask_more_info": 0,
            "decline": 0,
            "needs_review": 0,
            "rejected": int(meta_counts[0]) if meta_counts else 0,
            "superseded": int(meta_counts[1]) if meta_counts else 0,
        }

        q_low = search.strip().lower()
        for r in rows:
            req_areas = json.loads(r[6] or "[]")
            tags = json.loads(r[9] or "[]")
            dec = r[14] or "pending"
            rev_flag = bool(r[11])
            blocking_fails = int(r[18])
            fails = int(r[19])
            unclears = int(r[20])
            passes = int(r[21])

            stats["total"] += 1
            stats[dec] = stats.get(dec, 0) + 1
            if rev_flag:
                stats["needs_review"] += 1

            item = {
                "application_id": r[0],
                "submitted_at": r[1],
                "channel": r[2],
                "applicant_name": r[3],
                "email": r[4],
                "phone": r[5],
                "requested_areas": req_areas,
                "tags": tags,
                "summary": r[10] or "",
                "needs_review": rev_flag,
                "drafted_by": r[12] or "",
                "model": r[13] or "",
                "decision": r[14],
                "decision_reason": r[15] or "",
                "reviewer": r[16] or "",
                "decision_updated_at": r[17] or "",
                "blocking_fail_count": blocking_fails,
                "fail_count": fails,
                "unclear_count": unclears,
                "pass_count": passes,
            }

            if q_low:
                haystack = " ".join(
                    [r[0], r[3], r[4], r[5], r[7] or "", r[8] or "", r[10] or ""]
                ).lower()
                if q_low not in haystack:
                    continue
            if area and area not in req_areas:
                continue
            if tag and tag not in tags:
                continue
            if needs_review == "true" and not rev_flag:
                continue
            if needs_review == "false" and rev_flag:
                continue
            if decision_status and dec != decision_status:
                continue
            if rule_status == "blocking" and blocking_fails == 0 and unclears == 0:
                continue
            if rule_status == "has_fail" and fails == 0:
                continue
            if rule_status == "has_unclear" and unclears == 0:
                continue
            if rule_status == "ready" and (blocking_fails > 0 or unclears > 0):
                continue

            all_items.append(item)

        return {"items": all_items, "stats": stats}

    def get_application_detail(self, application_id: str) -> dict[str, Any] | None:
        """Return full application payload, deterministic rule checks, AI draft, and decision history."""
        with self._lock, self._connect() as con:
            app_row = con.execute(
                "SELECT raw_json, line_number FROM applications WHERE application_id = ?",
                [application_id],
            ).fetchone()
            if not app_row:
                return None

            rc_rows = con.execute(
                """
                SELECT area_id, check_name, result, detail
                FROM rule_checks
                WHERE application_id = ?
                """,
                [application_id],
            ).fetchall()

            draft_row = con.execute(
                """
                SELECT tags_json, summary, suggested_areas_json, evidence_json,
                       questions_json, needs_review, review_reasons_json, drafted_by, model
                FROM drafts
                WHERE application_id = ?
                """,
                [application_id],
            ).fetchone()

            dec_row = con.execute(
                """
                SELECT decision, reason, reviewer, updated_at
                FROM decisions
                WHERE application_id = ?
                """,
                [application_id],
            ).fetchone()

            hist_rows = con.execute(
                """
                SELECT id, decision, reason, reviewer, changed_at
                FROM decision_history
                WHERE application_id = ?
                ORDER BY id DESC
                """,
                [application_id],
            ).fetchall()

        raw_app = json.loads(app_row[0])
        rule_checks = [
            {"area_id": r[0], "check": r[1], "result": r[2], "detail": r[3]}
            for r in rc_rows
        ]
        draft = None
        if draft_row:
            draft = {
                "application_id": application_id,
                "is_draft": True,
                "tags": json.loads(draft_row[0] or "[]"),
                "summary": draft_row[1],
                "suggested_areas": json.loads(draft_row[2] or "[]"),
                "evidence": json.loads(draft_row[3] or "[]"),
                "questions_for_staff": json.loads(draft_row[4] or "[]"),
                "needs_review": bool(draft_row[5]),
                "review_reasons": json.loads(draft_row[6] or "[]"),
                "drafted_by": draft_row[7],
                "model": draft_row[8],
            }

        current_decision = (
            {
                "decision": dec_row[0],
                "reason": dec_row[1],
                "reviewer": dec_row[2],
                "updated_at": dec_row[3],
            }
            if dec_row
            else None
        )
        history = [
            {
                "id": int(h[0]),
                "decision": h[1],
                "reason": h[2],
                "reviewer": h[3],
                "changed_at": h[4],
            }
            for h in hist_rows
        ]

        return {
            "application_id": application_id,
            "line_number": int(app_row[1]),
            "application": raw_app,
            "rule_checks": rule_checks,
            "draft": draft,
            "decision": current_decision,
            "decision_history": history,
        }

    def record_decision(
        self,
        application_id: str,
        decision: DecisionChoice,
        reason: str,
        reviewer: str = "staff",
    ) -> dict[str, Any]:
        """Persist a staff decision separately from the AI draft and append change history."""
        clean_reason = reason.strip()
        clean_reviewer = reviewer.strip() or "staff"
        if decision == "decline" and not clean_reason:
            raise ValueError("Declining an application requires a reason.")

        now_iso = datetime.now(UTC).isoformat(timespec="seconds")

        with self._lock, self._connect() as con:
            exists = con.execute(
                "SELECT 1 FROM applications WHERE application_id = ?",
                [application_id],
            ).fetchone()
            if not exists:
                raise KeyError(f"Application '{application_id}' not found")

            con.execute("BEGIN TRANSACTION")
            try:
                con.execute("DELETE FROM decisions WHERE application_id = ?", [application_id])
                con.execute(
                    "INSERT INTO decisions (application_id, decision, reason, reviewer, updated_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    [application_id, decision, clean_reason, clean_reviewer, now_iso],
                )
                con.execute(
                    "INSERT INTO decision_history (application_id, decision, reason, reviewer, changed_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    [application_id, decision, clean_reason, clean_reviewer, now_iso],
                )
                con.execute("COMMIT")
            except Exception:
                con.execute("ROLLBACK")
                raise

        detail = self.get_application_detail(application_id)
        assert detail is not None
        return detail

    def list_audit_meta(self) -> dict[str, Any]:
        """Return rejected and superseded rows for optional transparency inspection."""
        with self._lock, self._connect() as con:
            rej = con.execute(
                "SELECT line_number, application_id, reason FROM rejected_records ORDER BY line_number"
            ).fetchall()
            sup = con.execute(
                "SELECT application_id, replaced_by FROM superseded_records ORDER BY application_id"
            ).fetchall()
        return {
            "rejected": [{"line_number": r[0], "application_id": r[1], "reason": r[2]} for r in rej],
            "superseded": [{"application_id": s[0], "replaced_by": s[1]} for s in sup],
        }

    def export_decisions_csv(self, output_csv_path: Path | None = None) -> str:
        """Export all recorded staff decisions joined with applicant names and revision counts."""
        with self._lock, self._connect() as con:
            rows = con.execute(
                """
                SELECT
                    d.application_id,
                    a.applicant_name,
                    d.decision,
                    d.reason,
                    d.reviewer,
                    d.updated_at,
                    COUNT(h.id) AS change_count
                FROM decisions d
                JOIN applications a ON d.application_id = a.application_id
                LEFT JOIN decision_history h ON d.application_id = h.application_id
                GROUP BY
                    d.application_id, a.applicant_name, d.decision, d.reason, d.reviewer, d.updated_at
                ORDER BY d.updated_at DESC, d.application_id ASC
                """
            ).fetchall()

        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "application_id",
                "applicant_name",
                "decision",
                "reason",
                "reviewer",
                "updated_at",
                "change_count",
            ]
        )
        for row in rows:
            writer.writerow(list(row))

        csv_text = buf.getvalue()
        if output_csv_path is not None:
            output_csv_path.parent.mkdir(parents=True, exist_ok=True)
            output_csv_path.write_text(csv_text, encoding="utf-8")
        return csv_text
