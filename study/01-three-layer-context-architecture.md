# Study 01: Three-Layer Context Architecture

A context architecture survives in a small-to-midsize team only if it stops trying to put every kind of knowledge in the same bucket. Instead of building one sprawling "company brain," split organizational context into **three strict lanes** sorted by how fast the truth changes and how expensive guessing is.

| Layer | Stores | Agent Rule |
| --- | --- | --- |
| **1. Hard Contracts** | Metrics, schemas, pricing, APIs | Query directly; never infer |
| **2. Decision Log** | Choices, rejected paths, owners | Read with expiry check |
| **3. Tacit Judgment** | Strategy, nuance, politics | Halt and route to owner |

---

## Layer 1: Deterministic Data Contracts (Zero Ambiguity)

This layer holds facts where two interpretations mean a bug: revenue definitions, "active customer" criteria, API schemas, pricing tiers, SLAs, and permissions.

* **Where it lives:** Directly beside production code or data pipelines—SQL views, dbt models, OpenAPI specs, or versioned YAML/JSON files in Git. Never keep canonical definitions in a wiki where they immediately drift from reality.
* **Anti-bureaucracy rule (split, don't blur):** If Sales and Product disagree on what "active customer" means, don't write a 4-paragraph compromise in Notion. Ship two explicit definitions in code (`active_customer_billing` and `active_customer_product`) until leadership resolves the conflict.
* **Agent boundary:** Read-only deterministic tools (API or structured query). If a requested field or metric does not exist in Layer 1, the agent must return a missing-contract error rather than estimating it from docs or chat history.

> **Try it:** [`experiments/exp01_split_vs_blur.py`](../experiments/exp01_split_vs_blur.py)

---

## Layer 2: Living Decision Logs (Append-Only, Self-Expiring)

This layer captures *why* things are the way they are—the rationale, constraints, and deliberately rejected options that schemas cannot express.

* **Where it lives:** One flat folder in Git (or a single structured database in Linear/Notion) using a **10-line decision card** adapted from Architecture Decision Records (ADRs) for product, engineering, and ops decisions:

```markdown
# DEC-042: Self-serve annual billing discount
- Date: 2026-12-10
- Owner: @priya
- Review-by: 2027-06-10
- Status: Active (Supersedes: DEC-019)
- Chosen: Flat 15% discount on annual prepay; no custom tiers under $25k ARR.
- Explicitly rejected: Monthly lock-in discounts (too much billing ops overhead).
- Why: Cuts sales cycle time without discounting enterprise deals.
- Revisit trigger: Churn on annual cohort exceeds 12% or enterprise reps lose 3+ deals on price.
```

* **Anti-bureaucracy rule (append-only plus TTL):** Nobody maintains a "master strategy wiki." When a decision changes, write a new 10-line card that supersedes the old one. Every card carries a mandatory **Review-by** date. Once that date passes without a one-click renewal, the card automatically flags as **stale**—directly solving the paradox where the most authoritative documents are the most out of date.
* **Agent boundary:** Agents read active cards to respect constraints and avoid re-suggesting rejected paths. If the only relevant decision card is expired, the agent must flag the staleness to the user instead of treating it as current policy.

> **Try it:** [`experiments/exp02_decision_ttl.py`](../experiments/exp02_decision_ttl.py)

---

## Layer 3: Tacit Human Judgment (Explicitly Uncodified)

This layer covers live trade-offs, shifting priorities, customer relationships, policy exceptions, and organizational politics. The key design choice is **refusing to encode it**.

* **Where it lives:** Nowhere in a knowledge base. The only artifact you maintain is a **1-page routing table** (`OWNERS.md`) mapping 8–15 core domains (pricing exceptions, security sign-off, roadmap trade-offs, incident escalation) to one named decision owner and one backup.
* **Anti-bureaucracy rule (the Rule of Three):** Do not document a judgment call the first or second time it comes up—just talk it through. Only when the *same* question or exception repeats a third time does it graduate into a Layer 2 decision card (or a Layer 1 rule if it's purely mechanical). This prevents wiki bloat while still stopping routine glue work from falling endlessly on the same few people.
* **Agent boundary:** Hard stop. Whenever a workflow hits an exception threshold (dollar cap, undocumented precedent, conflicting signals, or an expired Layer 2 card), the agent prepares a concise brief of options and escalates to the named owner in `OWNERS.md`.

---

## The Abstention Contract (Stopping Silent Fabrication)

Without explicit failure rules, agents will smoothly bridge gaps between layers by inventing plausible answers. Enforce three constraints at the prompt and orchestration layer:

1. **Strict precedence:** Layer 1 overrides Layer 2; expired Layer 2 cards cannot override live Layer 1 data.
2. **Mandatory gap reporting:** Require agents to separate `verified_facts`, `missing_inputs`, and `blocked_actions` in their output schema. If `missing_inputs` is non-empty for a write or decision task, execution halts.
3. **Never index raw chat as truth:** Keep Slack, Teams, and meeting transcripts out of your default retrieval layer. Chat is where ideas are debated, not ratified; feeding it into RAG turns half-baked threads and sarcasm into authoritative hallucinations. Only promoted Layer 2 decision cards enter the agent's memory.

> **Try it:** [`experiments/exp03_abstention_ablation.py`](../experiments/exp03_abstention_ablation.py) and [`experiments/exp04_chat_rag_poisoning.py`](../experiments/exp04_chat_rag_poisoning.py)

---

## Rolling It Out Without Creating Bureaucracy

You do not need a knowledge manager or a new platform to stand this up. Sequence adoption around existing friction:

1. **Lock down your top 10 contested terms** *(Week 1 — 2-hour session with functional leads)*:
   List the 10 metrics or definitions that cause recurring arguments (active user, churn, qualified lead, SLA breach). Move each into a single versioned query or spec in Layer 1. If two teams disagree, name both variants explicitly instead of stalling.
2. **Publish a 1-page domain owner map** *(Week 1 — replaces tribal Slack hunting)*:
   Create `OWNERS.md` with 10 to 15 operational domains, each assigned to one human owner and one backup. Wire every agent escalation rule to this file so neither new hires nor bots have to guess who holds decision rights.
3. **Turn on 10-line decision cards with expiry dates** *(Week 2 — triggered only by real decisions)*:
   Stop trying to backfill old history. From this week forward, any decision that changes pricing, architecture, policy, or roadmap gets a 2-minute card with a 3- to 6-month `Review-by` date. Let older tribal knowledge surface organically under the Rule of Three.
4. **Gate every agent with missing-fact tests** *(Weeks 3 to 4 — required before automating write actions)*:
   Before giving an agent autonomy on any workflow, run 5 to 10 ablation tests: strip one "obvious" fact or expire one Layer 2 card, and verify the agent halts and routes to `OWNERS.md` instead of guessing and logging success.

The reason this stays lightweight is that it asks almost nothing extra of the team: engineers and analysts already maintain code and queries (Layer 1), leaders already make decisions worth 10 lines of record (Layer 2), and humans keep doing the fluid judgment work they are actually good at (Layer 3) without pretending an enterprise ontology can replace them.
