# Minimal Context Engineering System — Architecture

## 1. Purpose and Scope

`src/context_system/` extends this repository (`context-layer-experiment`) with a minimal, local-first prototype that keeps **Sources**, **Retained Knowledge**, and **Context Assembly** strictly separated.

- **Runtime**: Python 3.11+ standard library only (zero external packages, no vector DB, no graph DB, no external model APIs).
- **Existing repo compatibility**: `src/context_engine/` and `experiments/` remain untouched and continue to pass.

## 2. Three Distinct Components

```text
+--------------------+     provenance refs      +-----------------------+
| A. Sources         | <----------------------- | B. Retained Knowledge |
| (immutable files)  |                          | (records.json)        |
+--------------------+                          +-----------------------+
          \                                                /
           \  excerpts + authority + dates                / lexical + temporal + conflict filter
            \                                            /
             v                                          v
          +--------------------------------------------------+
          | C. Context Assembly (ephemeral WorkingContext)   |
          |  - Task interpretation   - Disagreements         |
          |  - Relevant records      - Missing information   |
          |  - Supporting evidence   - Unresolved questions  |
          |  - Temporal constraints  - Selection audit       |
          +--------------------------------------------------+
                                   |
                                   v (separate append-only log)
                       Feedback & Validated Revisions
                       (never auto-mutates knowledge)
```

### A. Sources (`store.py`, `SourceDocument`)
- Ingests Markdown or text files with optional lightweight `---` frontmatter; falls back to filename and file mtime when metadata is absent (no elaborate forms).
- Preserves original text verbatim with a SHA-256 integrity hash.
- Refuses to silently overwrite an existing `source_id` with modified content.
- Does **not** automatically shatter every sentence into permanent records.

### B. Retained Knowledge (`store.py`, `KnowledgeRecord`)
- Supports five record types: `fact`, `hypothesis`, `decision`, `policy`, `open_question`.
- Supports four statuses: `active`, `provisional`, `disputed`, `superseded`.
- Enforces two hard invariants at write time:
  1. Every `source_ref` must resolve to an ingested `SourceDocument`.
  2. An `active` `fact`, `policy`, or `decision` cannot be registered without at least one `source_ref`.
- Omits uncalibrated confidence scores and heavyweight ontologies.

### C. Context Assembly (`retrieval.py`, `assembler.py`, `WorkingContext`)
- Deterministic pipeline:
  1. **Query parsing**: separates topical terms from record-type hints (`policy`, `hypothesis`, etc.) and dispute indicators so a question like *"What is our visa sponsorship policy?"* does not falsely match an unrelated policy solely on the word *"policy"*.
  2. **Temporal evaluation (`as_of`)**: classifies each record as `valid`, `historically_valid` (valid on `as_of`, though later superseded), `not_yet_effective`, `expired`, or `superseded`.
  3. **Lexical + authority scoring**: computes transparent token overlap with lightweight stemming, never treating recency as a proxy for formal authority.
  4. **Contradiction expansion**: pulls in temporally valid `contradicts` partners of eligible records and emits structured `Disagreement` objects comparing dates, provenance, and authority without silently resolving the conflict.
  5. **Budget-aware selection**: enforces `max_records` and `max_chars` via a deterministic priority queue that keeps a selected claim's contradiction partner paired with it. Every included and excluded candidate is recorded in `selection_audit`.
  6. **Abstention & uncertainty**: sets `sufficient_evidence=False` when no valid substantive records match; labels hypotheses and provisional observations explicitly in `uncertainty_notes`.
- `WorkingContext` is ephemeral and is never auto-saved into retained knowledge.

### Feedback & Validation Gate (`store.py`)
- Human feedback (`useful`, `incomplete`, `incorrect`, `contains_irrelevant_information`, `misses_contradictory_evidence`) is appended to `feedback.jsonl` for evaluation.
- Feedback never mutates sources or active records. Changes require staging a `RevisionProposal` and calling `validate_and_apply_revision(..., reviewer=..., approve=True)`.

## 3. Running and Testing

Run all automated tests (all 8 required scenarios + immutability/hypothesis invariants):

```bash
python3 -m unittest discover -s tests -v
```

Run the reproducible evaluation benchmark:

```bash
python3 benchmark/run_benchmark.py
```

Inspect the demonstration dataset via CLI:

```bash
PYTHONPATH=src python3 -m context_system inspect
```

Assemble a working context via CLI:

```bash
PYTHONPATH=src python3 -m context_system query "What is the currently applicable policy?" --as-of 2026-12-29
PYTHONPATH=src python3 -m context_system query "What policy applied on 2024-11-15?" --as-of 2024-11-15
PYTHONPATH=src python3 -m context_system query "What do the available sources say about the disputed equipment stipend policy?" --as-of 2026-12-29
```

Run the original repository experiments to verify zero regressions:

```bash
python3 experiments/run_all.py
```
