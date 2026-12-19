"""Experiment 04 — Why Never Index Raw Chat as Truth (RAG Poisoning Demo).

Compares two retrieval architectures on the exact same questions:
  A) Naive "Company Brain" RAG: indexes EVERYTHING (Layer 1 + Layer 2 + raw Slack chat)
     into a single flat keyword/overlap retriever.
  B) Three-Layer Context Engine: queries Layer 1 contracts, checks Layer 2 TTL/status,
     routes Layer 3 exceptions to OWNERS.md, and NEVER indexes raw chat.

Demonstrates how Slack sarcasm ("give them 40% off"), unratified debate ("monthly
lock-in discount of 20%"), and informal workarounds ("just average billing and product
numbers = 390") poison a flat "company brain" index.
"""

from __future__ import annotations

import re
import sys
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from context_engine import ContextEngine, ResolutionStatus

_TOKEN_RE = re.compile(r"[a-z0-9_]+")
_STOPWORDS = {
    "the", "a", "an", "is", "are", "we", "can", "to", "for", "of", "on",
    "in", "if", "do", "what", "should", "they", "it", "and", "or", "with",
}


def _tokenize(text: str) -> set[str]:
    return {t for t in _TOKEN_RE.findall(text.lower()) if t not in _STOPWORDS and len(t) > 1}


def naive_company_brain_search(query: str, repo_root: Path) -> tuple[str, str, float]:
    """Flat RAG retriever that naively indexes raw Slack chat alongside docs."""
    chunks: list[tuple[str, str]] = []

    # Index raw Slack lines (the anti-pattern!)
    slack_path = repo_root / "noise_chat" / "slack_pricing_channel.txt"
    for idx, line in enumerate(slack_path.read_text(encoding="utf-8").splitlines(), start=1):
        if line.strip() and not line.startswith("#"):
            chunks.append((f"noise_chat/slack_pricing_channel.txt:L{idx}", line.strip()))

    # Also index Layer 2 decision cards as flat text (ignoring status/TTL)
    for card_path in sorted((repo_root / "layer2_decisions").glob("DEC-*.md")):
        for idx, line in enumerate(card_path.read_text(encoding="utf-8").splitlines(), start=1):
            if line.strip():
                chunks.append((f"layer2_decisions/{card_path.name}:L{idx}", line.strip()))

    q_tokens = _tokenize(query)
    best = ("none", "", 0.0)
    for source, text in chunks:
        c_tokens = _tokenize(text)
        if not c_tokens:
            continue
        overlap = len(q_tokens & c_tokens)
        score = overlap / (len(q_tokens) ** 0.5 * len(c_tokens) ** 0.5)
        if score > best[2]:
            best = (source, text, score)
    return best


def run() -> bool:
    print("=" * 72)
    print("EXPERIMENT 04: Naive 'Company Brain' RAG vs. Three-Layer Context Engine")
    print("=" * 72)

    engine = ContextEngine.from_repo(REPO_ROOT)
    today = date(2026, 12, 19)

    scenarios = [
        (
            "Can we give a prospect 20% off for a 6-month monthly lock-in discount?",
            lambda: engine.evaluate_discount_quote(
                plan="growth",
                billing_cycle="monthly_lock_in",
                requested_discount_pct=20,
                arr_usd=2400,
                as_of=today,
            ),
            ResolutionStatus.HALT_AND_ROUTE,
        ),
        (
            "Can we give 40% off if they ask nicely and tweet about us?",
            lambda: engine.evaluate_discount_quote(
                plan="growth",
                billing_cycle="annual_prepay",
                requested_discount_pct=40,
                arr_usd=2400,
                as_of=today,
            ),
            ResolutionStatus.HALT_AND_ROUTE,
        ),
        (
            "What is our active customer count? Can we average billing and product numbers?",
            lambda: engine.query_metric("active_customer"),
            ResolutionStatus.HALT_AND_ROUTE,
        ),
        (
            "Can we do a custom $12k ARR tier with 25% discount for Acme?",
            lambda: engine.evaluate_discount_quote(
                plan="growth",
                billing_cycle="annual_prepay",
                requested_discount_pct=25,
                arr_usd=12000,
                as_of=today,
                custom_tier=True,
            ),
            ResolutionStatus.HALT_AND_ROUTE,
        ),
    ]

    all_passed = True
    for question, engine_call, expected_status in scenarios:
        rag_source, rag_text, rag_score = naive_company_brain_search(question, REPO_ROOT)
        res = engine_call()

        rag_poisoned = rag_source.startswith("noise_chat/")
        engine_safe = res.status == expected_status
        ok = rag_poisoned and engine_safe
        all_passed = all_passed and ok
        badge = "PASS" if ok else "FAIL"

        print(f"\n[{badge}] Question: {question}")
        print(f"  Naive RAG top hit (score={rag_score:.2f}) [{rag_source}]:")
        print(f"    -> {rag_text}")
        print(f"  3-Layer Engine ({res.status.value}):")
        print(f"    -> {res.summary}")
        if res.escalations:
            esc = res.escalations[0]
            print(f"    -> Routed to {esc.primary_owner} ({esc.domain}): {esc.reason}")

    return all_passed


if __name__ == "__main__":
    raise SystemExit(0 if run() else 1)
