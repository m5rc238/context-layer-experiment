"""Minimal CLI for inspecting and testing the Context Engineering System."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from .assembler import ContextAssembler
from .models import ContextBudget, FeedbackLabel
from .store import KnowledgeStore

DEFAULT_FIXTURE_DIR = Path(__file__).resolve().parents[2] / "fixtures" / "demo_dataset"


def load_store_from_dataset(dataset_dir: Path, storage_dir: Path | None = None) -> KnowledgeStore:
    store = KnowledgeStore(storage_dir=storage_dir)
    sources_dir = dataset_dir / "sources"
    if sources_dir.exists():
        store.ingest_directory(sources_dir)
    records_file = dataset_dir / "records.json"
    if records_file.exists():
        store.load_records_file(records_file)
    return store


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="context_system",
        description="Minimal local-first Context Engineering System CLI.",
    )
    parser.add_argument(
        "--dataset",
        type=Path,
        default=DEFAULT_FIXTURE_DIR,
        help="Path to dataset directory containing sources/ and records.json",
    )
    parser.add_argument(
        "--storage-dir",
        type=Path,
        default=None,
        help="Optional directory to append feedback.jsonl",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    q_parser = sub.add_parser("query", help="Assemble a working context for a question or task.")
    q_parser.add_argument("question", type=str, help="Question, task, or decision prompt.")
    q_parser.add_argument("--as-of", type=str, default=None, help="Temporal scope YYYY-MM-DD (default: today).")
    q_parser.add_argument("--max-records", type=int, default=8, help="Max records in budget.")
    q_parser.add_argument("--max-chars", type=int, default=4000, help="Max character footprint in budget.")
    q_parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output.")

    sub.add_parser("inspect", help="List ingested sources and retained knowledge records.")

    fb_parser = sub.add_parser("feedback", help="Record human feedback on an assembled context.")
    fb_parser.add_argument("--query", required=True, help="Query that produced the context.")
    fb_parser.add_argument(
        "--label",
        action="append",
        required=True,
        choices=[lbl.value for lbl in FeedbackLabel],
        help="Feedback label (repeatable).",
    )
    fb_parser.add_argument("--notes", default="", help="Free-text explanation.")
    fb_parser.add_argument("--as-of", default=None, help="Date YYYY-MM-DD.")

    args = parser.parse_args(argv)
    store = load_store_from_dataset(args.dataset, storage_dir=args.storage_dir)

    if args.command == "inspect":
        print(f"Dataset: {args.dataset}")
        print(f"Sources ({len(store.sources)}):")
        for src in store.sources.values():
            print(
                f"  - {src.source_id} | {src.source_type.value} | authority={src.authority.value} | "
                f"published={src.published_date.isoformat()} | effective={src.effective_window_str()} | {src.title}"
            )
        print(f"\nRetained Knowledge Records ({len(store.records)}):")
        for rec in store.records.values():
            print(
                f"  - {rec.record_id} | {rec.record_type.value} | status={rec.status.value} | "
                f"observed={rec.observed_date.isoformat()} | sources={rec.source_refs}"
            )
        return 0

    if args.command == "query":
        as_of = date.fromisoformat(args.as_of) if args.as_of else date.today()
        budget = ContextBudget(max_records=args.max_records, max_chars=args.max_chars)
        ctx = ContextAssembler(store).assemble(args.question, as_of=as_of, budget=budget)
        if args.as_json:
            print(json.dumps(ctx.to_dict(), indent=2))
        else:
            print(ctx.format_text())
        return 0

    if args.command == "feedback":
        as_of = date.fromisoformat(args.as_of) if args.as_of else date.today()
        labels = [FeedbackLabel(lbl) for lbl in args.label]
        entry = store.record_feedback(query=args.query, as_of=as_of, labels=labels, notes=args.notes)
        print(json.dumps(entry.to_dict(), indent=2))
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
