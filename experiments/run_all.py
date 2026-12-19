"""Run all Three-Layer Context Architecture experiments."""

from __future__ import annotations

import exp01_split_vs_blur
import exp02_decision_ttl
import exp03_abstention_ablation
import exp04_chat_rag_poisoning


def main() -> int:
    experiments = [
        ("exp01_split_vs_blur", exp01_split_vs_blur.run),
        ("exp02_decision_ttl", exp02_decision_ttl.run),
        ("exp03_abstention_ablation", exp03_abstention_ablation.run),
        ("exp04_chat_rag_poisoning", exp04_chat_rag_poisoning.run),
    ]

    results: list[tuple[str, bool]] = []
    for name, fn in experiments:
        passed = fn()
        results.append((name, passed))
        print()

    print("=" * 72)
    print("SUMMARY")
    print("=" * 72)
    all_ok = True
    for name, passed in results:
        status = "PASS" if passed else "FAIL"
        print(f"  [{status}] {name}")
        all_ok = all_ok and passed

    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
