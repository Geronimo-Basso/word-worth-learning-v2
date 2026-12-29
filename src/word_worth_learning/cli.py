"""
Command-line interface (`wwl`) for word-worth-learning.

Examples:
    wwl fetch-data
    wwl check serendipity conundrum perambulate embassiment
    wwl check mitosis --profile research --json
    wwl benchmark
    wwl serve --port 8000
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .datasets import fetch_all_datasets
from .engine import ProfileName, batch_evaluate

DEFAULT_BENCHMARK_WORDS = [
    "House",
    "conundrum",
    "serendipity",
    "ubiquitous",
    "inadvertent",
    "ephemeral",
    "tacit",
    "flabbergasted",
    "orthogonal",
    "epistemic",
    "dowry",
    "mitosis",
    "utilize",
    "ameliorate",
    "perambulate",
    "loquacious",
    "Kilimanjaro",
    "LLM",
    "embassiment",
]


def _print_table(words: list[str], profile: ProfileName) -> None:
    results = batch_evaluate(words, profile=profile)
    print(
        f"{'WORD':16s} | {'VERDICT':14s} | {'SCORE':5s} | {'F-ZIPF':6s} | "
        f"{'IRREP':5s} | {'LEGACY':10s} | SUMMARY"
    )
    print("-" * 112)
    for r in results:
        fz = f"{r.effective_zipf:.2f}" if r.effective_zipf is not None else "  -  "
        if r.suggestions:
            summary = f"Did you mean: {', '.join(r.suggestions[:4])}"
        elif r.simpler_alternatives:
            summary = f"{r.verdict_headline} (swap: {r.simpler_alternatives[0].word})"
        else:
            summary = r.verdict_headline
        print(
            f"{r.original:16s} | {r.tier_label:14s} | {r.worth_score:5d} | {fz:6s} | "
            f"{r.irreplaceability_score:5d} | {r.legacy_tier_label:10s} | {summary}"
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="wwl",
        description="100% offline 5-stage English vocabulary evaluator.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_fetch = sub.add_parser("fetch-data", help="Download all open-source linguistic datasets locally.")
    p_fetch.add_argument("--dir", type=Path, default=None, help="Target data directory.")
    p_fetch.add_argument("--force", action="store_true", help="Re-download existing files.")

    p_check = sub.add_parser("check", help="Evaluate one or more English words.")
    p_check.add_argument("words", nargs="+", help="Words to evaluate.")
    p_check.add_argument(
        "--profile",
        choices=("c1_c2", "research", "everyday"),
        default="c1_c2",
        help="Learner profile lens (default: c1_c2).",
    )
    p_check.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")

    p_bench = sub.add_parser("benchmark", help="Run the built-in Before vs. After benchmark table.")
    p_bench.add_argument(
        "--profile",
        choices=("c1_c2", "research", "everyday"),
        default="c1_c2",
        help="Learner profile lens (default: c1_c2).",
    )

    p_serve = sub.add_parser("serve", help="Start the local FastAPI workbench UI & HTTP API.")
    p_serve.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1).")
    p_serve.add_argument("--port", type=int, default=8000, help="Bind port (default: 8000).")
    p_serve.add_argument("--reload", action="store_true", help="Enable auto-reload for development.")

    args = parser.parse_args(argv)

    if args.command == "fetch-data":
        print("Downloading open-source linguistic datasets...")
        target = fetch_all_datasets(data_dir=args.dir, force=args.force, verbose=True)
        print(f"All datasets ready in: {target}")
        return 0

    if args.command == "check":
        if args.as_json:
            payload = [r.to_dict() for r in batch_evaluate(args.words, profile=args.profile)]
            print(json.dumps(payload if len(payload) > 1 else payload[0], indent=2))
        else:
            _print_table(args.words, profile=args.profile)
        return 0

    if args.command == "benchmark":
        _print_table(DEFAULT_BENCHMARK_WORDS, profile=args.profile)
        return 0

    if args.command == "serve":
        try:
            import uvicorn
        except ImportError:
            print(
                "FastAPI/Uvicorn not installed. Run: pip install 'word-worth-learning[server]'",
                file=sys.stderr,
            )
            return 1
        uvicorn.run(
            "word_worth_learning.server:app",
            host=args.host,
            port=args.port,
            reload=args.reload,
        )
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
