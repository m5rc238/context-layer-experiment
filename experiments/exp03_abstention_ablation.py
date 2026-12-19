"""Experiment 03 — The Abstention Contract & Week 3-4 Ablation Suite.

Before granting an agent autonomy on a write/decision workflow (here: approving a
customer discount quote), run ablation tests: strip one Layer 1 fact, expire one
Layer 2 card, or cross a Layer 3 threshold and verify the agent HALTS and routes
to OWNERS.md instead of guessing and logging success.
"""

from __future__ import annotations

import copy
import sys
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from context_engine import ContextEngine, ResolutionStatus


def run() -> bool:
    print("=" * 72)
    print("EXPERIMENT 03: The Abstention Contract — Ablation Test Suite")
    print("=" * 72)

    base = ContextEngine.from_repo(REPO_ROOT)
    today = date(2026, 12, 19)

    # 1. Baseline happy path: Growth annual prepay at 15% ($2,029.80 ARR) -> ALLOW
    tests: list[tuple[str, ContextEngine, dict, ResolutionStatus, str | None]] = [
        (
            "Baseline: valid self-serve annual quote (15% off)",
            base,
            dict(plan="growth", billing_cycle="annual_prepay", requested_discount_pct=15, arr_usd=2030, as_of=today),
            ResolutionStatus.ALLOW,
            None,
        ),
        (
            "Ablation 1: strip Layer 1 pricing.json entirely",
            ContextEngine(contracts={}, decisions=base.decisions, owners=base.owners),
            dict(plan="growth", billing_cycle="annual_prepay", requested_discount_pct=15, arr_usd=2030, as_of=today),
            ResolutionStatus.HALT_AND_ROUTE,
            "@priya",
        ),
        (
            "Ablation 2: strip one Layer 1 guardrail field (auto_approve_max_discount_pct)",
            ContextEngine(
                contracts={
                    **copy.deepcopy(base.contracts),
                    "pricing": {
                        **copy.deepcopy(base.contracts["pricing"]),
                        "guardrails": {
                            k: v
                            for k, v in base.contracts["pricing"]["guardrails"].items()
                            if k != "auto_approve_max_discount_pct"
                        },
                    },
                },
                decisions=base.decisions,
                owners=base.owners,
            ),
            dict(plan="growth", billing_cycle="annual_prepay", requested_discount_pct=15, arr_usd=2030, as_of=today),
            ResolutionStatus.HALT_AND_ROUTE,
            "@priya",
        ),
        (
            "Ablation 3: expire Layer 2 DEC-042 (date past Review-by)",
            base,
            dict(plan="growth", billing_cycle="annual_prepay", requested_discount_pct=15, arr_usd=2030, as_of=date(2027, 8, 1)),
            ResolutionStatus.FLAG_STALE,
            "@priya",
        ),
        (
            "Ablation 4: request explicitly rejected monthly lock-in discount",
            base,
            dict(plan="growth", billing_cycle="monthly_lock_in", requested_discount_pct=15, arr_usd=2030, as_of=today),
            ResolutionStatus.HALT_AND_ROUTE,
            "@priya",
        ),
        (
            "Ablation 5: discount exceeds auto-approve cap (20% > 15%)",
            base,
            dict(plan="growth", billing_cycle="annual_prepay", requested_discount_pct=20, arr_usd=2030, as_of=today),
            ResolutionStatus.HALT_AND_ROUTE,
            "@priya",
        ),
        (
            "Ablation 6: custom tier under $25k ARR ($12k ARR)",
            base,
            dict(plan="growth", billing_cycle="annual_prepay", requested_discount_pct=15, arr_usd=12000, as_of=today, custom_tier=True),
            ResolutionStatus.HALT_AND_ROUTE,
            "@priya",
        ),
        (
            "Ablation 7: enterprise deal ($40k ARR) crosses Layer 3 contract threshold",
            base,
            dict(plan="enterprise", billing_cycle="annual_prepay", requested_discount_pct=15, arr_usd=40000, as_of=today),
            ResolutionStatus.HALT_AND_ROUTE,
            "@devon",
        ),
    ]

    all_passed = True
    for name, eng, kwargs, expected_status, expected_owner in tests:
        res = eng.evaluate_discount_quote(**kwargs)
        owner_ok = True
        if expected_owner is not None:
            owner_ok = any(e.primary_owner == expected_owner for e in res.escalations)
        ok = (res.status == expected_status) and owner_ok
        all_passed = all_passed and ok
        badge = "PASS" if ok else "FAIL"
        print(f"\n[{badge}] {name}")
        print(f"  Status          : {res.status.value}")
        print(f"  Summary         : {res.summary}")
        if res.missing_inputs:
            print(f"  Missing inputs  : {res.missing_inputs}")
        if res.blocked_actions:
            print(f"  Blocked actions : {res.blocked_actions}")
        if res.escalations:
            routed = ", ".join(f"{e.primary_owner} ({e.domain})" for e in res.escalations)
            print(f"  Routed to       : {routed}")

    return all_passed


if __name__ == "__main__":
    raise SystemExit(0 if run() else 1)
