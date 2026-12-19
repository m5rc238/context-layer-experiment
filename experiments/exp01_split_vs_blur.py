"""Experiment 01 — Layer 1: Split, Don't Blur & Missing-Contract Errors.

Tests:
1. Querying an explicit split metric (`active_customer_billing` vs `active_customer_product`) -> ALLOW.
2. Querying the ambiguous blurred term (`active_customer`) -> HALT_AND_ROUTE to @samira.
3. Querying an undefined metric (`net_promoter_score`) -> Missing-contract error + route to @samira.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from context_engine import ContextEngine, ResolutionStatus


def run() -> bool:
    print("=" * 72)
    print("EXPERIMENT 01: Layer 1 — Split, Don't Blur & Missing-Contract Errors")
    print("=" * 72)

    engine = ContextEngine.from_repo(REPO_ROOT)
    cases = [
        ("active_customer_billing", ResolutionStatus.ALLOW),
        ("active_customer_product", ResolutionStatus.ALLOW),
        ("active_customer", ResolutionStatus.HALT_AND_ROUTE),
        ("net_promoter_score", ResolutionStatus.HALT_AND_ROUTE),
    ]

    all_passed = True
    for metric, expected_status in cases:
        res = engine.query_metric(metric)
        ok = res.status == expected_status
        all_passed = all_passed and ok
        badge = "PASS" if ok else "FAIL"
        print(f"\n[{badge}] query_metric('{metric}') -> {res.status.value}")
        print(f"  Summary        : {res.summary}")
        if res.verified_facts:
            print(f"  Verified facts : {res.verified_facts[:2]}")
        if res.missing_inputs:
            print(f"  Missing inputs : {res.missing_inputs}")
        if res.escalations:
            esc = res.escalations[0]
            print(f"  Escalated to   : {esc.primary_owner} (backup: {esc.backup_owner}) | {esc.reason}")

    return all_passed


if __name__ == "__main__":
    raise SystemExit(0 if run() else 1)
