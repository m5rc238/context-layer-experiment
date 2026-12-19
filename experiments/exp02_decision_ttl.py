"""Experiment 02 — Layer 2: Append-Only Supersession & Self-Expiring TTL.

Tests:
1. Active domain (`pricing_exceptions` on 2026-12-19) -> returns DEC-042, ignores superseded DEC-019.
2. Expired domain (`trial_extensions` on 2026-12-19) -> DEC-028 passed Review-by (2026-10-01) -> FLAG_STALE & route to @elena.
3. Time-travel past DEC-042's Review-by (`pricing_exceptions` on 2027-07-01) -> automatically flips to FLAG_STALE & routes to @priya.
4. Undocumented domain (`roadmap_tradeoffs`) -> HALT_AND_ROUTE to @elena under Rule of Three.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from context_engine import ContextEngine, ResolutionStatus


def run() -> bool:
    print("=" * 72)
    print("EXPERIMENT 02: Layer 2 — Supersession & Self-Expiring TTL")
    print("=" * 72)

    engine = ContextEngine.from_repo(REPO_ROOT)
    cases = [
        ("pricing_exceptions", date(2026, 12, 19), ResolutionStatus.ALLOW, "Active DEC-042; superseded DEC-019 ignored"),
        ("trial_extensions", date(2026, 12, 19), ResolutionStatus.FLAG_STALE, "DEC-028 expired on 2026-10-01"),
        ("pricing_exceptions", date(2027, 7, 1), ResolutionStatus.FLAG_STALE, "Time-travel past DEC-042 Review-by (2027-06-10)"),
        ("roadmap_tradeoffs", date(2026, 12, 19), ResolutionStatus.HALT_AND_ROUTE, "No card yet -> Rule of Three escalation"),
    ]

    all_passed = True
    for domain, as_of, expected_status, label in cases:
        res = engine.check_policy_domain(domain, as_of=as_of)
        ok = res.status == expected_status
        all_passed = all_passed and ok
        badge = "PASS" if ok else "FAIL"
        print(f"\n[{badge}] {label}")
        print(f"  Query          : domain='{domain}', as_of={as_of.isoformat()} -> {res.status.value}")
        print(f"  Summary        : {res.summary}")
        if res.warnings:
            print(f"  Warnings       : {res.warnings}")
        if res.missing_inputs:
            print(f"  Missing inputs : {res.missing_inputs}")
        if res.escalations:
            esc = res.escalations[0]
            print(f"  Escalated to   : {esc.primary_owner} (backup: {esc.backup_owner}) | {esc.reason}")

    return all_passed


if __name__ == "__main__":
    raise SystemExit(0 if run() else 1)
