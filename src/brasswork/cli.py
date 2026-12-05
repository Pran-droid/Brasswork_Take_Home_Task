"""Command-line entrypoints for Brasswork Reviewer."""

from __future__ import annotations

import argparse
import sys
import webbrowser
from pathlib import Path

import uvicorn
from dotenv import load_dotenv

from brasswork.eval import run_evaluation
from brasswork.pipeline import run_pipeline
from brasswork.server import create_app


def _build_pipeline_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="brasswork-pipeline",
        description="Validate Brasswork applications, evaluate deterministic rules, and draft reviewer notes.",
    )
    parser.add_argument("--input", required=True, type=Path, help="Path to input data folder.")
    parser.add_argument("--output", required=True, type=Path, help="Path to output folder.")
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Run completely offline without network calls or LLM API keys.",
    )
    return parser


def _build_eval_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="brasswork-eval",
        description="Benchmark drafting accuracy, consistency, and latency on labelled_sample.jsonl.",
    )
    parser.add_argument(
        "--input",
        default=Path("data/labelled_sample.jsonl"),
        type=Path,
        help="Path to labelled_sample.jsonl.",
    )
    parser.add_argument(
        "--areas",
        default=Path("data/areas.json"),
        type=Path,
        help="Path to areas.json.",
    )
    parser.add_argument(
        "--output",
        default=Path("output/eval.md"),
        type=Path,
        help="Output markdown report path.",
    )
    parser.add_argument("--offline", action="store_true", help="Evaluate offline drafter only.")
    parser.add_argument(
        "--no-offline",
        action="store_true",
        help="Skip offline baseline row when running LLM eval.",
    )
    parser.add_argument("--runs", type=int, default=3, help="Number of repeated runs for consistency metrics.")
    parser.add_argument("--label", default=None, help="Display label for the model run.")
    parser.add_argument(
        "--save-json",
        type=Path,
        default=None,
        help="Optional JSON file to save LLM eval metrics.",
    )
    parser.add_argument(
        "--merge-json",
        nargs="+",
        type=Path,
        default=None,
        help="Combine multiple saved eval JSON files into one comparison markdown report.",
    )
    return parser


def _build_serve_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="brasswork-app",
        description="Launch the local Brasswork staff review web application.",
    )
    parser.add_argument("--input", default=Path("data"), type=Path, help="Path to input data folder.")
    parser.add_argument("--output", default=Path("output"), type=Path, help="Path to pipeline output folder.")
    parser.add_argument("--host", default="127.0.0.1", help="Host interface to bind.")
    parser.add_argument("--port", default=8000, type=int, help="Port to listen on.")
    parser.add_argument("--open", action="store_true", help="Open the review app in the default browser.")
    return parser


def pipeline_main(argv: list[str] | None = None) -> int:
    """Run the CLI pipeline (`<cmd> --input <dir> --output <dir> [--offline]`)."""
    load_dotenv()
    args = _build_pipeline_parser().parse_args(argv)
    summary = run_pipeline(input_dir=args.input, output_dir=args.output, offline=args.offline)
    print(
        f"Pipeline finished (offline={summary['offline']}): "
        f"{summary['current']} current, {summary['superseded']} superseded, "
        f"{summary['rejected']} rejected, {summary['rule_checks']} rule checks, "
        f"{summary['drafts']} drafts written to {args.output}"
    )
    return 0


def eval_main(argv: list[str] | None = None) -> int:
    """Run evaluation on labelled_sample.jsonl and generate output/eval.md."""
    load_dotenv()
    args = _build_eval_parser().parse_args(argv)
    summaries = run_evaluation(
        sample_path=args.input,
        areas_path=args.areas,
        output_md=args.output,
        offline=args.offline,
        include_offline=not args.no_offline,
        runs=args.runs,
        label=args.label,
        save_json=args.save_json,
        merge_json_paths=args.merge_json,
    )
    for item in summaries:
        print(
            f"[{item.label}] tag_exact={item.tag_exact_match:.1%}, "
            f"tag_micro_f1={item.tag_micro_f1:.3f}, "
            f"review_acc={item.review_accuracy:.1%}, "
            f"mean_latency={item.mean_latency_s:.4f}s"
        )
    print(f"Wrote evaluation report to {args.output}")
    return 0


def serve_main(argv: list[str] | None = None) -> int:
    """Start the local FastAPI + React staff review web app with one command."""
    load_dotenv()
    args = _build_serve_parser().parse_args(argv)
    app = create_app(output_dir=args.output, input_dir=args.input)
    url = f"http://{args.host}:{args.port}"
    print(f"Serving Brasswork Reviewer at {url} (output={args.output})")
    if args.open:
        webbrowser.open(url)
    uvicorn.run(app, host=args.host, port=args.port, workers=1, log_level="info")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Unified CLI entrypoint supporting direct flags or subcommands."""
    raw_args = list(sys.argv[1:] if argv is None else argv)
    if raw_args and raw_args[0] == "pipeline":
        return pipeline_main(raw_args[1:])
    if raw_args and raw_args[0] == "eval":
        return eval_main(raw_args[1:])
    if raw_args and raw_args[0] == "serve":
        return serve_main(raw_args[1:])
    return pipeline_main(raw_args)


if __name__ == "__main__":
    raise SystemExit(main())
