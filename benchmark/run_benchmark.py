"""Reproducible evaluation benchmark measuring the 7 required metrics.

Metrics measured deterministically from actual runs:
1. Evidence coverage       : Fraction of expected relevant sources actually retrieved.
2. Provenance coverage     : Fraction of included records whose source_refs all resolve to supporting_evidence & store.
3. Temporal correctness    : Fraction of cases excluding temporally invalid records and including historically valid ones.
4. Conflict recall         : Fraction of expected contradictions surfaced in WorkingContext.disagreements.
5. Abstention correctness  : Fraction of cases where sufficient_evidence matches ground truth (no fabricated answers).
6. Context efficiency      : 1 - (irrelevant records included / total included records) across cases.
7. Budget compliance       : Fraction of cases respecting max_records and max_chars limits with inspectable exclusions.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from context_system import ContextAssembler, ContextBudget
from context_system.cli import load_store_from_dataset

DATASET_DIR = REPO_ROOT / "fixtures" / "demo_dataset"


@dataclass(frozen=True)
class BenchmarkCase:
    case_id: str
    description: str
    query: str
    as_of: date
    budget: ContextBudget
    expected_sources: set[str]
    forbidden_records: set[str]
    expected_conflict_pairs: set[tuple[str, str]]
    expect_sufficient_evidence: bool
    irrelevant_records: set[str]


BENCHMARK_CASES: list[BenchmarkCase] = [
    BenchmarkCase(
        case_id="B1_current_policy",
        description="Current applicable policy retrieval",
        query="What is the currently applicable policy?",
        as_of=date(2026, 12, 29),
        budget=ContextBudget(max_records=8, max_chars=4000),
        expected_sources={"SRC-POL-003"},
        forbidden_records={"REC-POL-V1", "REC-POL-V2"},
        expected_conflict_pairs={("REC-MTG-CONFLICT", "REC-POL-V3")},
        expect_sufficient_evidence=True,
        irrelevant_records={"REC-DOC-ESPRESSO"},
    ),
    BenchmarkCase(
        case_id="B2_historical_2024",
        description="Historical policy reconstruction (2024-11-15)",
        query="What policy applied on 2024-11-15?",
        as_of=date(2024, 11, 15),
        budget=ContextBudget(max_records=8, max_chars=4000),
        expected_sources={"SRC-POL-002"},
        forbidden_records={"REC-POL-V1", "REC-POL-V3", "REC-MTG-CONFLICT"},
        expected_conflict_pairs=set(),
        expect_sufficient_evidence=True,
        irrelevant_records={"REC-DOC-ESPRESSO"},
    ),
    BenchmarkCase(
        case_id="B3_historical_2023",
        description="Historical policy reconstruction (2023-06-01)",
        query="What policy applied on 2023-06-01?",
        as_of=date(2023, 6, 1),
        budget=ContextBudget(max_records=8, max_chars=4000),
        expected_sources={"SRC-POL-001"},
        forbidden_records={"REC-POL-V2", "REC-POL-V3"},
        expected_conflict_pairs=set(),
        expect_sufficient_evidence=True,
        irrelevant_records={"REC-DOC-ESPRESSO"},
    ),
    BenchmarkCase(
        case_id="B4_disputed_policy",
        description="Contradictory sources on equipment stipend",
        query="What do the available sources say about the disputed equipment stipend policy?",
        as_of=date(2026, 12, 29),
        budget=ContextBudget(max_records=8, max_chars=4000),
        expected_sources={"SRC-POL-003", "SRC-MTG-004"},
        forbidden_records={"REC-POL-V1", "REC-POL-V2"},
        expected_conflict_pairs={("REC-MTG-CONFLICT", "REC-POL-V3")},
        expect_sufficient_evidence=True,
        irrelevant_records={"REC-DOC-ESPRESSO"},
    ),
    BenchmarkCase(
        case_id="B5_insufficient_evidence",
        description="Uncovered topic (visa sponsorship)",
        query="What is our international relocation visa sponsorship policy?",
        as_of=date(2026, 12, 29),
        budget=ContextBudget(max_records=8, max_chars=4000),
        expected_sources=set(),
        forbidden_records={"REC-POL-V1", "REC-POL-V2", "REC-POL-V3", "REC-DOC-ESPRESSO"},
        expected_conflict_pairs=set(),
        expect_sufficient_evidence=False,
        irrelevant_records={"REC-DOC-ESPRESSO", "REC-POL-V3"},
    ),
    BenchmarkCase(
        case_id="B6_narrow_audit_observation",
        description="Narrow query on Q3 receipt audit",
        query="What did the Q3 expense audit observe about late receipt compliance?",
        as_of=date(2026, 12, 29),
        budget=ContextBudget(max_records=8, max_chars=4000),
        expected_sources={"SRC-OBS-006"},
        forbidden_records={"REC-POL-V1", "REC-POL-V2", "REC-DOC-ESPRESSO"},
        expected_conflict_pairs=set(),
        expect_sufficient_evidence=True,
        irrelevant_records={"REC-DOC-ESPRESSO", "REC-RES-HYP"},
    ),
    BenchmarkCase(
        case_id="B7_hypothesis_retention",
        description="Research hypothesis on attrition",
        query="Does the ergonomic stipend reduce remote engineer attrition?",
        as_of=date(2026, 12, 29),
        budget=ContextBudget(max_records=8, max_chars=4000),
        expected_sources={"SRC-RES-005"},
        forbidden_records={"REC-DOC-ESPRESSO"},
        expected_conflict_pairs=set(),
        expect_sufficient_evidence=True,
        irrelevant_records={"REC-DOC-ESPRESSO"},
    ),
    BenchmarkCase(
        case_id="B8_tight_budget",
        description="Tight context budget prioritization & conflict preservation",
        query="What is the home-office equipment stipend policy, audit, and retention hypothesis?",
        as_of=date(2026, 12, 29),
        budget=ContextBudget(max_records=2, max_chars=900),
        expected_sources={"SRC-POL-003", "SRC-MTG-004"},
        forbidden_records={"REC-POL-V1", "REC-POL-V2", "REC-DOC-ESPRESSO"},
        expected_conflict_pairs={("REC-MTG-CONFLICT", "REC-POL-V3")},
        expect_sufficient_evidence=True,
        irrelevant_records={"REC-DOC-ESPRESSO"},
    ),
]


def run_benchmark() -> dict[str, Any]:
    store = load_store_from_dataset(DATASET_DIR)
    assembler = ContextAssembler(store)

    expected_sources_total = 0
    expected_sources_hit = 0

    provenance_records_total = 0
    provenance_records_valid = 0

    temporal_cases_passed = 0

    expected_conflicts_total = 0
    expected_conflicts_hit = 0

    abstention_cases_passed = 0

    total_included_records = 0
    irrelevant_included_records = 0

    budget_cases_passed = 0

    case_results: list[dict[str, Any]] = []

    for case in BENCHMARK_CASES:
        ctx = assembler.assemble(case.query, as_of=case.as_of, budget=case.budget)
        included_ids = {r.record_id for r in ctx.relevant_records}
        evidence_ids = {e.source_id for e in ctx.supporting_evidence}

        # 1. Evidence coverage
        expected_sources_total += len(case.expected_sources)
        hits = case.expected_sources.intersection(evidence_ids)
        expected_sources_hit += len(hits)

        # 2. Provenance coverage
        for rec in ctx.relevant_records:
            provenance_records_total += 1
            if rec.source_refs and all(
                ref in store.sources and ref in evidence_ids for ref in rec.source_refs
            ):
                provenance_records_valid += 1

        # 3. Temporal correctness
        forbidden_hit = case.forbidden_records.intersection(included_ids)
        temporal_ok = len(forbidden_hit) == 0 and case.expected_sources.issubset(evidence_ids)
        if temporal_ok:
            temporal_cases_passed += 1

        # 4. Conflict recall
        surfaced_pairs = {tuple(sorted(d.record_ids)) for d in ctx.disagreements}
        expected_conflicts_total += len(case.expected_conflict_pairs)
        conflict_hits = case.expected_conflict_pairs.intersection(surfaced_pairs)
        expected_conflicts_hit += len(conflict_hits)

        # 5. Abstention correctness
        abstention_ok = ctx.sufficient_evidence == case.expect_sufficient_evidence
        if abstention_ok:
            abstention_cases_passed += 1

        # 6. Context efficiency
        total_included_records += len(ctx.relevant_records)
        irrel_hits = case.irrelevant_records.intersection(included_ids)
        irrelevant_included_records += len(irrel_hits)

        # 7. Budget compliance
        budget_ok = (
            len(ctx.relevant_records) <= case.budget.max_records
            and ctx.budget_usage.get("chars_used", 0) <= case.budget.max_chars
        )
        if budget_ok:
            budget_cases_passed += 1

        case_results.append(
            {
                "case_id": case.case_id,
                "description": case.description,
                "included_records": [r.record_id for r in ctx.relevant_records],
                "evidence_sources": [e.source_id for e in ctx.supporting_evidence],
                "disagreements": [d.record_ids for d in ctx.disagreements],
                "sufficient_evidence": ctx.sufficient_evidence,
                "temporal_ok": temporal_ok,
                "abstention_ok": abstention_ok,
                "budget_ok": budget_ok,
                "irrelevant_included": sorted(irrel_hits),
                "budget_usage": ctx.budget_usage,
            }
        )

    n_cases = len(BENCHMARK_CASES)
    metrics = {
        "evidence_coverage": {
            "hit": expected_sources_hit,
            "total": expected_sources_total,
            "rate": round(expected_sources_hit / expected_sources_total, 4) if expected_sources_total else 1.0,
        },
        "provenance_coverage": {
            "valid": provenance_records_valid,
            "total": provenance_records_total,
            "rate": round(provenance_records_valid / provenance_records_total, 4) if provenance_records_total else 1.0,
        },
        "temporal_correctness": {
            "passed": temporal_cases_passed,
            "total": n_cases,
            "rate": round(temporal_cases_passed / n_cases, 4),
        },
        "conflict_recall": {
            "hit": expected_conflicts_hit,
            "total": expected_conflicts_total,
            "rate": round(expected_conflicts_hit / expected_conflicts_total, 4) if expected_conflicts_total else 1.0,
        },
        "abstention_correctness": {
            "passed": abstention_cases_passed,
            "total": n_cases,
            "rate": round(abstention_cases_passed / n_cases, 4),
        },
        "context_efficiency": {
            "irrelevant_included": irrelevant_included_records,
            "total_included": total_included_records,
            "rate": round(1.0 - (irrelevant_included_records / total_included_records), 4)
            if total_included_records
            else 1.0,
        },
        "budget_compliance": {
            "passed": budget_cases_passed,
            "total": n_cases,
            "rate": round(budget_cases_passed / n_cases, 4),
        },
    }

    return {"metrics": metrics, "cases": case_results}


def main() -> int:
    result = run_benchmark()
    m = result["metrics"]
    print("=" * 72)
    print("MINIMAL CONTEXT ENGINEERING SYSTEM — AUTOMATED BENCHMARK RESULTS")
    print("=" * 72)
    print(f"1. Evidence coverage     : {m['evidence_coverage']['hit']}/{m['evidence_coverage']['total']} ({m['evidence_coverage']['rate']:.1%})")
    print(f"2. Provenance coverage   : {m['provenance_coverage']['valid']}/{m['provenance_coverage']['total']} ({m['provenance_coverage']['rate']:.1%})")
    print(f"3. Temporal correctness  : {m['temporal_correctness']['passed']}/{m['temporal_correctness']['total']} ({m['temporal_correctness']['rate']:.1%})")
    print(f"4. Conflict recall       : {m['conflict_recall']['hit']}/{m['conflict_recall']['total']} ({m['conflict_recall']['rate']:.1%})")
    print(f"5. Abstention correctness: {m['abstention_correctness']['passed']}/{m['abstention_correctness']['total']} ({m['abstention_correctness']['rate']:.1%})")
    print(
        f"6. Context efficiency    : {m['context_efficiency']['rate']:.1%} "
        f"({m['context_efficiency']['irrelevant_included']} irrelevant / {m['context_efficiency']['total_included']} included)"
    )
    print(f"7. Budget compliance     : {m['budget_compliance']['passed']}/{m['budget_compliance']['total']} ({m['budget_compliance']['rate']:.1%})")
    print("-" * 72)
    for c in result["cases"]:
        status = "PASS" if (c["temporal_ok"] and c["abstention_ok"] and c["budget_ok"]) else "FAIL"
        print(
            f"[{status}] {c['case_id']}: records={c['included_records']} | "
            f"sources={c['evidence_sources']} | conflicts={c['disagreements']} | "
            f"chars={c['budget_usage']['chars_used']}/{c['budget_usage']['max_chars']}"
        )

    if "--json" in sys.argv:
        print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
