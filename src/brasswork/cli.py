"""Command-line entrypoints for Brasswork Reviewer."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from dotenv import load_dotenv

from brasswork.pipeline import run_pipeline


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


def main(argv: list[str] | None = None) -> int:
    """Unified CLI entrypoint supporting direct flags or subcommands."""
    raw_args = list(sys.argv[1:] if argv is None else argv)
    if raw_args and raw_args[0] == "pipeline":
        return pipeline_main(raw_args[1:])
    return pipeline_main(raw_args)


if __name__ == "__main__":
    raise SystemExit(main())
