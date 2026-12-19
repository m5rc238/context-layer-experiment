# Context Layer Experiment

A hands-on lab for exploring **organizational context architecture** for AI agents—starting from the hypothesis that a context system survives in a small-to-midsize team only if it stops putting every kind of knowledge into one "company brain."

Instead, knowledge is split into **three strict lanes** sorted by how fast truth changes and how expensive guessing is:

| Layer | Stores | Directory | Agent Rule |
| --- | --- | --- | --- |
| **1. Hard Contracts** | Metrics, schemas, pricing, SLAs | [`layer1_contracts/`](layer1_contracts/) | Query directly; never infer |
| **2. Decision Log** | Choices, rejected paths, owners, TTLs | [`layer2_decisions/`](layer2_decisions/) | Read with expiry check |
| **3. Tacit Judgment** | Strategy, nuance, exceptions, politics | [`layer3_routing/OWNERS.md`](layer3_routing/OWNERS.md) | Halt and route to owner |

Raw chat transcripts ([`noise_chat/`](noise_chat/)) are kept explicitly **outside** the agent's retrieval layer.

---

## Repository Layout

```text
context-layer-experiment/
├── study/
│   └── 01-three-layer-context-architecture.md   # Foundational study
├── layer1_contracts/                            # Deterministic JSON specs
│   ├── metrics.json                             # Split definitions (no blurred terms)
│   ├── pricing.json                             # Canonical tiers, discounts, caps
│   └── slas.json                                # Contractual uptime & response SLAs
├── layer2_decisions/                            # Append-only, self-expiring 10-line cards
│   ├── DEC-019-annual-discount-legacy.md        # Superseded
│   ├── DEC-028-free-trial-extension.md          # Expired (stale TTL)
│   ├── DEC-042-annual-billing-discount.md       # Active
│   └── DEC-051-enterprise-sla-credits.md        # Active
├── layer3_routing/
│   └── OWNERS.md                                # 1-page domain owner & escalation map
├── noise_chat/
│   └── slack_pricing_channel.txt                # Unindexed raw chat (for RAG poisoning test)
├── src/context_engine/                          # Minimal Python 3 stdlib reference engine
│   ├── models.py                                # Structured AbstentionResponse & records
│   ├── loaders.py                               # Layer 1/2/3 parsers + TTL checker
│   └── engine.py                                # Precedence, gap reporting, and routing
└── experiments/                                 # Runnable little experiments
    ├── exp01_split_vs_blur.py                   # Layer 1 ambiguity & missing-contract errors
    ├── exp02_decision_ttl.py                    # Layer 2 supersession & expiry time-travel
    ├── exp03_abstention_ablation.py             # Abstention contract & ablation test suite
    ├── exp04_chat_rag_poisoning.py              # Naive "company brain" RAG vs 3-layer engine
    └── run_all.py                               # Run all experiments together
```

---

## Quick Start

Requires Python 3.11+ (no external packages needed).

Run all experiments:

```bash
python3 experiments/run_all.py
```

Or run an individual experiment:

```bash
python3 experiments/exp01_split_vs_blur.py
python3 experiments/exp02_decision_ttl.py
python3 experiments/exp03_abstention_ablation.py
python3 experiments/exp04_chat_rag_poisoning.py
```

---

## Study & Experiments

1. **Study 01**: [Three-Layer Context Architecture](study/01-three-layer-context-architecture.md)
2. **Experiment 01 — Split, Don't Blur**: Shows what happens when an agent queries a contested term (`active_customer`), explicit split contracts (`active_customer_billing` vs `active_customer_product`), or an undefined metric.
3. **Experiment 02 — Living Decision Logs & TTL**: Demonstrates supersession (`DEC-019` → `DEC-042`) and automatic staleness detection when `Review-by` dates pass.
4. **Experiment 03 — Abstention Contract Ablation Suite**: Strips facts, expires decision cards, and crosses exception thresholds to verify the agent halts with structured `verified_facts`, `missing_inputs`, and `blocked_actions` routed to `OWNERS.md`.
5. **Experiment 04 — Why Never Index Raw Chat**: Compares a naive TF-IDF "company brain" over Slack + docs against the 3-layer engine, showing how unratified threads and sarcasm turn into authoritative hallucinations.
