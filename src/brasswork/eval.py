"""Automated evaluation script measuring drafting quality, consistency, and latency."""

from __future__ import annotations

import json
import statistics
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from brasswork.drafter_llm import LLMConfig, draft_one_llm, load_llm_config_from_env
from brasswork.drafter_offline import draft_offline
from brasswork.rules import load_areas_config
from brasswork.schemas import ALLOWED_TAGS


@dataclass
class SamplePrediction:
    """Single prediction record for one labelled_sample.jsonl item in one run."""

    sample_id: str
    expected_tags: list[str]
    predicted_tags: list[str]
    expected_needs_review: bool
    predicted_needs_review: bool
    review_reasons: list[str]
    latency_seconds: float
    experience: str
    project_idea: str


@dataclass
class EvalSummary:
    """Aggregated evaluation report for one drafter configuration across K runs."""

    label: str
    drafted_by: str
    model: str
    sample_count: int
    runs: int
    tag_exact_match: float
    tag_micro_precision: float
    tag_micro_recall: float
    tag_micro_f1: float
    tag_macro_f1: float
    tag_mean_jaccard: float
    review_accuracy: float
    review_precision: float
    review_recall: float
    review_f1: float
    tp: int
    fp: int
    tn: int
    fn: int
    run_tag_exact_agreement: float
    run_tag_mean_jaccard: float
    run_review_agreement: float
    flaky_sample_ids: list[str]
    mean_latency_s: float
    median_latency_s: float
    p95_latency_s: float
    min_latency_s: float
    max_latency_s: float
    total_wall_s: float
    errors: list[dict[str, Any]]


def load_labelled_samples(path: Path) -> list[dict[str, Any]]:
    """Read labelled_sample.jsonl rows preserving order."""
    samples: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                samples.append(json.loads(line))
    return samples


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 1.0
    union = a | b
    return len(a & b) / len(union) if union else 1.0


def _sample_f1(expected: set[str], predicted: set[str]) -> float:
    if not expected and not predicted:
        return 1.0
    if not expected or not predicted:
        return 0.0
    inter = len(expected & predicted)
    if inter == 0:
        return 0.0
    prec = inter / len(predicted)
    rec = inter / len(expected)
    return 2 * prec * rec / (prec + rec)


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((pct / 100.0) * (len(ordered) - 1)))))
    return ordered[idx]


def compute_summary(
    label: str,
    drafted_by: str,
    model: str,
    all_runs: list[list[SamplePrediction]],
    total_wall_s: float,
) -> EvalSummary:
    """Compute all tag, needs_review, consistency, error, and latency metrics."""
    first_run = all_runs[0]
    n_samples = len(first_run)
    n_runs = len(all_runs)

    # Tag metrics across all predictions (all runs combined for stable averages).
    flat = [pred for run in all_runs for pred in run]
    exact_hits = sum(1 for p in flat if set(p.predicted_tags) == set(p.expected_tags))
    macro_f1 = statistics.mean(_sample_f1(set(p.expected_tags), set(p.predicted_tags)) for p in flat)
    mean_jaccard = statistics.mean(_jaccard(set(p.expected_tags), set(p.predicted_tags)) for p in flat)

    tp_tags = fp_tags = fn_tags = 0
    for pred in flat:
        exp_s, got_s = set(pred.expected_tags), set(pred.predicted_tags)
        tp_tags += len(exp_s & got_s)
        fp_tags += len(got_s - exp_s)
        fn_tags += len(exp_s - got_s)

    micro_p = tp_tags / (tp_tags + fp_tags) if (tp_tags + fp_tags) else 1.0
    micro_r = tp_tags / (tp_tags + fn_tags) if (tp_tags + fn_tags) else 1.0
    micro_f1 = (2 * micro_p * micro_r / (micro_p + micro_r)) if (micro_p + micro_r) else 0.0

    # needs_review metrics (using Run 1 for integer confusion matrix counts + accuracy).
    tp = sum(1 for p in first_run if p.expected_needs_review and p.predicted_needs_review)
    fp = sum(1 for p in first_run if not p.expected_needs_review and p.predicted_needs_review)
    tn = sum(1 for p in first_run if not p.expected_needs_review and not p.predicted_needs_review)
    fn = sum(1 for p in first_run if p.expected_needs_review and not p.predicted_needs_review)

    rev_acc = (tp + tn) / n_samples if n_samples else 0.0
    rev_prec = tp / (tp + fp) if (tp + fp) else 1.0
    rev_rec = tp / (tp + fn) if (tp + fn) else 1.0
    rev_f1 = (2 * rev_prec * rev_rec / (rev_prec + rev_rec)) if (rev_prec + rev_rec) else 0.0

    # Error list from Run 1.
    errors: list[dict[str, Any]] = []
    for pred in first_run:
        tag_err = set(pred.predicted_tags) != set(pred.expected_tags)
        rev_err = pred.predicted_needs_review != pred.expected_needs_review
        if tag_err or rev_err:
            errors.append(
                {
                    "sample_id": pred.sample_id,
                    "tag_mismatch": tag_err,
                    "review_mismatch": rev_err,
                    "expected_tags": pred.expected_tags,
                    "predicted_tags": pred.predicted_tags,
                    "expected_needs_review": pred.expected_needs_review,
                    "predicted_needs_review": pred.predicted_needs_review,
                    "experience": pred.experience,
                    "project_idea": pred.project_idea,
                }
            )

    # Run-to-run consistency across K runs.
    flaky_ids: list[str] = []
    if n_runs >= 2 and n_samples > 0:
        same_tags_all = 0
        same_rev_all = 0
        pairwise_jaccards: list[float] = []
        for idx in range(n_samples):
            sample_preds = [run[idx] for run in all_runs]
            tag_sets = [frozenset(p.predicted_tags) for p in sample_preds]
            rev_flags = [p.predicted_needs_review for p in sample_preds]
            if len(set(tag_sets)) == 1:
                same_tags_all += 1
            if len(set(rev_flags)) == 1:
                same_rev_all += 1
            if len(set(tag_sets)) > 1 or len(set(rev_flags)) > 1:
                flaky_ids.append(sample_preds[0].sample_id)
            for i in range(n_runs):
                for j in range(i + 1, n_runs):
                    pairwise_jaccards.append(_jaccard(set(tag_sets[i]), set(tag_sets[j])))
        run_tag_exact = same_tags_all / n_samples
        run_rev_agree = same_rev_all / n_samples
        run_jacc = statistics.mean(pairwise_jaccards) if pairwise_jaccards else 1.0
    else:
        run_tag_exact = 1.0
        run_jacc = 1.0
        run_rev_agree = 1.0

    latencies = [p.latency_seconds for p in flat]
    return EvalSummary(
        label=label,
        drafted_by=drafted_by,
        model=model,
        sample_count=n_samples,
        runs=n_runs,
        tag_exact_match=exact_hits / len(flat) if flat else 0.0,
        tag_micro_precision=micro_p,
        tag_micro_recall=micro_r,
        tag_micro_f1=micro_f1,
        tag_macro_f1=macro_f1,
        tag_mean_jaccard=mean_jaccard,
        review_accuracy=rev_acc,
        review_precision=rev_prec,
        review_recall=rev_rec,
        review_f1=rev_f1,
        tp=tp,
        fp=fp,
        tn=tn,
        fn=fn,
        run_tag_exact_agreement=run_tag_exact,
        run_tag_mean_jaccard=run_jacc,
        run_review_agreement=run_rev_agree,
        flaky_sample_ids=flaky_ids,
        mean_latency_s=statistics.mean(latencies) if latencies else 0.0,
        median_latency_s=statistics.median(latencies) if latencies else 0.0,
        p95_latency_s=_percentile(latencies, 95.0),
        min_latency_s=min(latencies) if latencies else 0.0,
        max_latency_s=max(latencies) if latencies else 0.0,
        total_wall_s=total_wall_s,
        errors=errors,
    )


def evaluate_offline(
    samples: list[dict[str, Any]],
    areas_map: dict[str, Any],
    runs: int = 3,
    label: str = "offline-deterministic",
) -> EvalSummary:
    """Evaluate the deterministic --offline drafter across K runs."""
    wall_start = time.perf_counter()
    all_runs: list[list[SamplePrediction]] = []
    for _ in range(runs):
        run_preds: list[SamplePrediction] = []
        for s in samples:
            raw_app = {
                "application_id": s["sample_id"],
                "requested_areas": [],
                "experience": s.get("experience", ""),
                "project_idea": s.get("project_idea", ""),
            }
            t0 = time.perf_counter()
            draft = draft_offline(raw_app, rule_checks=[], areas_map=areas_map)
            elapsed = time.perf_counter() - t0
            run_preds.append(
                SamplePrediction(
                    sample_id=s["sample_id"],
                    expected_tags=list(s.get("expected_tags", [])),
                    predicted_tags=draft.tags,
                    expected_needs_review=bool(s.get("expected_needs_review")),
                    predicted_needs_review=draft.needs_review,
                    review_reasons=draft.review_reasons,
                    latency_seconds=elapsed,
                    experience=s.get("experience", ""),
                    project_idea=s.get("project_idea", ""),
                )
            )
        all_runs.append(run_preds)

    total_wall = time.perf_counter() - wall_start
    return compute_summary(
        label=label,
        drafted_by="offline",
        model="(none)",
        all_runs=all_runs,
        total_wall_s=total_wall,
    )


def evaluate_llm(
    samples: list[dict[str, Any]],
    areas_map: dict[str, Any],
    config: LLMConfig | None = None,
    runs: int = 3,
    label: str | None = None,
) -> EvalSummary:
    """Evaluate an OpenAI-compatible LLM endpoint on labelled_sample.jsonl."""
    resolved = config or load_llm_config_from_env()
    eval_label = label or f"llm:{resolved.model}"
    wall_start = time.perf_counter()
    all_runs: list[list[SamplePrediction]] = []
    drafted_by = "llm"

    with httpx.Client(timeout=resolved.timeout_seconds) as client:
        for _ in range(runs):
            run_preds: list[SamplePrediction] = []
            for s in samples:
                raw_app = {
                    "application_id": s["sample_id"],
                    "requested_areas": [],
                    "experience": s.get("experience", ""),
                    "project_idea": s.get("project_idea", ""),
                }
                draft, elapsed = draft_one_llm(
                    raw_app=raw_app,
                    config=resolved,
                    client=client,
                    rule_checks=[],
                    areas_map=areas_map,
                )
                drafted_by = draft.drafted_by
                run_preds.append(
                    SamplePrediction(
                        sample_id=s["sample_id"],
                        expected_tags=list(s.get("expected_tags", [])),
                        predicted_tags=draft.tags,
                        expected_needs_review=bool(s.get("expected_needs_review")),
                        predicted_needs_review=draft.needs_review,
                        review_reasons=draft.review_reasons,
                        latency_seconds=elapsed,
                        experience=s.get("experience", ""),
                        project_idea=s.get("project_idea", ""),
                    )
                )
            all_runs.append(run_preds)

    total_wall = time.perf_counter() - wall_start
    return compute_summary(
        label=eval_label,
        drafted_by=drafted_by,
        model=resolved.model,
        all_runs=all_runs,
        total_wall_s=total_wall,
    )


def render_eval_markdown(summaries: list[EvalSummary]) -> str:
    """Render a full Markdown evaluation report from computed EvalSummary objects."""
    timestamp = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%SZ")
    lines: list[str] = [
        "# Drafting Evaluation Report",
        "",
        f"- Generated at: `{timestamp}`",
        f"- Dataset: `labelled_sample.jsonl` ({summaries[0].sample_count} samples, {summaries[0].runs} runs each)",
        f"- Allowed tag vocabulary ({len(ALLOWED_TAGS)}): `{', '.join(ALLOWED_TAGS)}`",
        "",
        "## Summary Comparison",
        "",
        "| Mode / Label | Model | Tag Exact Match | Tag Micro-F1 | Tag Macro-F1 | "
        "`needs_review` Acc | `needs_review` F1 | Run-to-Run Tag Exact | Mean Latency (s) |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for s in summaries:
        lines.append(
            f"| `{s.label}` | `{s.model}` | {s.tag_exact_match:.1%} | {s.tag_micro_f1:.3f} | "
            f"{s.tag_macro_f1:.3f} | {s.review_accuracy:.1%} | {s.review_f1:.3f} | "
            f"{s.run_tag_exact_agreement:.1%} | {s.mean_latency_s:.4f} |"
        )

    for s in summaries:
        lines.extend(
            [
                "",
                f"## Detailed Results: `{s.label}` (`{s.model}`)",
                "",
                "### Tag & `needs_review` Metrics",
                "",
                f"- **Tag Exact Match:** {s.tag_exact_match:.1%}",
                f"- **Tag Micro Precision / Recall / F1:** "
                f"{s.tag_micro_precision:.3f} / {s.tag_micro_recall:.3f} / {s.tag_micro_f1:.3f}",
                f"- **Tag Macro-F1 / Mean Jaccard:** {s.tag_macro_f1:.3f} / {s.tag_mean_jaccard:.3f}",
                f"- **`needs_review` Accuracy / Precision / Recall / F1:** "
                f"{s.review_accuracy:.1%} / {s.review_precision:.3f} / {s.review_recall:.3f} / {s.review_f1:.3f}",
                f"- **`needs_review` Confusion Matrix (Run 1):** "
                f"`TP={s.tp}`, `FP={s.fp}`, `TN={s.tn}`, `FN={s.fn}`",
                "",
                f"### Run-to-Run Consistency ({s.runs} runs)",
                "",
                f"- **Identical Tag Set Across All Runs:** {s.run_tag_exact_agreement:.1%}",
                f"- **Mean Pairwise Tag Jaccard Across Runs:** {s.run_tag_mean_jaccard:.3f}",
                f"- **Identical `needs_review` Across All Runs:** {s.run_review_agreement:.1%}",
                f"- **Flaky Sample IDs:** `{', '.join(s.flaky_sample_ids) if s.flaky_sample_ids else 'None'}`",
                "",
                "### Latency",
                "",
                f"- **Mean / Median (p50) / p95:** "
                f"{s.mean_latency_s:.4f}s / {s.median_latency_s:.4f}s / {s.p95_latency_s:.4f}s",
                f"- **Min / Max / Total Wall Time:** "
                f"{s.min_latency_s:.4f}s / {s.max_latency_s:.4f}s / {s.total_wall_s:.2f}s",
                "",
                f"### Error Cases (Run 1: {len(s.errors)} mismatched out of {s.sample_count})",
                "",
            ]
        )

        if not s.errors:
            lines.append("No mismatches on Run 1.")
        else:
            lines.append(
                "| Sample | Expected Tags | Predicted Tags | Exp Review | Got Review | Snippet |"
            )
            lines.append("| --- | --- | --- | --- | --- | --- |")
            for err in s.errors:
                snippet = f"{err['experience']} / {err['project_idea']}".strip(" /")
                if len(snippet) > 90:
                    snippet = snippet[:87] + "..."
                snippet = snippet.replace("|", "\\|")
                lines.append(
                    f"| `{err['sample_id']}` | `{err['expected_tags']}` | `{err['predicted_tags']}` | "
                    f"`{err['expected_needs_review']}` | `{err['predicted_needs_review']}` | {snippet} |"
                )

    lines.append("")
    return "\n".join(lines)


def save_summary_json(summary: EvalSummary, path: Path) -> None:
    """Persist computed EvalSummary JSON so multiple models can be merged into one report."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(summary), indent=2), encoding="utf-8")


def load_summary_json(path: Path) -> EvalSummary:
    """Reload a previously saved EvalSummary JSON artifact."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return EvalSummary(**data)


def run_evaluation(
    sample_path: Path,
    areas_path: Path,
    output_md: Path,
    offline: bool = False,
    include_offline: bool = True,
    runs: int = 3,
    label: str | None = None,
    save_json: Path | None = None,
    merge_json_paths: list[Path] | None = None,
) -> list[EvalSummary]:
    """Run requested evaluations on labelled_sample.jsonl and write output/eval.md."""
    samples = load_labelled_samples(sample_path)
    areas_map = load_areas_config(areas_path)["areas"] if areas_path.exists() else {}

    summaries: list[EvalSummary] = []
    if merge_json_paths:
        for path in merge_json_paths:
            summaries.append(load_summary_json(path))
    else:
        if offline or include_offline:
            off_summary = evaluate_offline(samples, areas_map=areas_map, runs=runs)
            summaries.append(off_summary)
            if offline and save_json:
                save_summary_json(off_summary, save_json)
        if not offline:
            llm_summary = evaluate_llm(samples, areas_map=areas_map, runs=runs, label=label)
            summaries.append(llm_summary)
            if save_json:
                save_summary_json(llm_summary, save_json)

    output_md.parent.mkdir(parents=True, exist_ok=True)
    output_md.write_text(render_eval_markdown(summaries), encoding="utf-8")
    return summaries
