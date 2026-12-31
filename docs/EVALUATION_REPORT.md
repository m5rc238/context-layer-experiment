# Evaluation Report

## 1. Automated Test Results (Objective)

Command executed:

```bash
python3 -m unittest discover -s tests -v
```

Result: **9/9 tests passed** (`0.052s`), covering all 8 required evaluation scenarios plus source immutability and hypothesis distinction:

| Test | Scenario | Result |
| --- | --- | --- |
| `test_01_relevant_retrieval_current_policy` | Test 1: Relevant retrieval | PASS |
| `test_02_historical_reconstruction` | Test 2: Historical reconstruction (`2024-11-15`) | PASS |
| `test_03_contradictory_information` | Test 3: Contradictory information & authority comparison | PASS |
| `test_04_insufficient_evidence` | Test 4: Insufficient evidence & abstention | PASS |
| `test_05_relevance_and_noise` | Test 5: Narrow query, noise exclusion & audit | PASS |
| `test_06_provenance_integrity` | Test 6: Provenance resolution & ungrounded claim rejection | PASS |
| `test_07_context_budget_and_inspectable_exclusions` | Test 7: Tight budget (`2 records / 900 chars`) & conflict preservation | PASS |
| `test_08_feedback_and_validated_revision` | Test 8: Feedback logging & human-validated revision gate | PASS |
| `test_09_source_immutability_and_hypothesis_distinction` | Source immutability & hypothesis labeling | PASS |

Regression check (`python3 experiments/run_all.py`): **4/4 existing repository experiments passed**.

## 2. Automated Benchmark Results (Objective)

Command executed:

```bash
python3 benchmark/run_benchmark.py
```

Dataset: `fixtures/demo_dataset/` (8 fictional sources, 8 structured records, clearly marked as test fixtures).

| Metric | Actual Measured Result |
| --- | --- |
| 1. Evidence coverage | **9 / 9 (100.0%)** |
| 2. Provenance coverage | **15 / 15 (100.0%)** |
| 3. Temporal correctness | **8 / 8 (100.0%)** |
| 4. Conflict recall | **3 / 3 (100.0%)** |
| 5. Abstention correctness | **8 / 8 (100.0%)** |
| 6. Context efficiency | **100.0%** (`0 irrelevant / 15 included`) |
| 7. Budget compliance | **8 / 8 (100.0%)** |

Per-case actual outputs:

- `B1_current_policy`: `['REC-POL-V3', 'REC-MTG-CONFLICT']` (`696/4000` chars) — surfaces active Policy v3.0 first, preserves conflict, excludes v1/v2.
- `B2_historical_2024`: `['REC-POL-V2']` (`263/4000` chars) — reconstructs Policy v2.0 valid on `2024-11-15`; excludes future v3.0 and expired v1.0.
- `B3_historical_2023`: `['REC-POL-V1']` (`239/4000` chars) — reconstructs Policy v1.0 valid on `2023-06-01`.
- `B4_disputed_policy`: `['REC-POL-V3', 'REC-MTG-CONFLICT', 'REC-QST-CONTRACTOR', 'REC-RES-HYP', 'REC-OBS-AUDIT']` (`1741/4000` chars) — preserves conflict and authority distinction (`authoritative` vs `informal`).
- `B5_insufficient_evidence`: `[]` (`0/4000` chars) — abstains (`sufficient_evidence=False`) on uncovered visa sponsorship query.
- `B6_narrow_audit_observation`: `['REC-OBS-AUDIT']` (`366/4000` chars) — retrieves provisional Q3 audit only; excludes cafeteria noise.
- `B7_hypothesis_retention`: `['REC-RES-HYP', 'REC-POL-V3', 'REC-MTG-CONFLICT']` (`1072/4000` chars) — ranks research hypothesis #1 and flags it as unverified.
- `B8_tight_budget`: `['REC-POL-V3', 'REC-MTG-CONFLICT']` (`722/900` chars) — respects tight budget while preserving contradiction and logging budget exclusions.

## 3. Issues Found & Fixed During Testing (Stage 4 & Stage 5)

1. **Budget inversion on tight `max_chars` (found in `test_07`)**: Initially, a verbose excerpt caused `REC-MTG-CONFLICT` to exceed the remaining `max_chars`, so the loop skipped it and selected a shorter lower-priority open question (`REC-QST-CONTRACTOR`). Fixed by deduplicating source excerpt char accounting, tightening excerpts (`140` chars, skipping boilerplate blockquotes), and pairing contradiction companions directly behind their primary record in the selection queue.
2. **Authority over-dominating lexical relevance (found in `B7`)**: Initially, hard-tiering `authoritative` policies above `lexical_score` caused `REC-POL-V3` (weak 0.33 match) to rank ahead of `REC-RES-HYP` (1.00 match) on a retention hypothesis query. Fixed by using a transparent additive composite (`lexical_score + authority_boost + conflict_boost`) so high relevance wins while equal-relevance ties still favor formal authority over recency.
3. **Meta-word dilution**: `"source"` / `"sources"` in queries like *"What do the available sources say..."* diluted lexical overlap denominators. Added both to the stopword set.

## 4. Subjective Assessment vs. Automated Proof

Passing 9/9 tests and 100% on an 8-case synthetic benchmark **does not prove general production reliability**. The benchmark verifies that the core invariants (temporal reconstruction, provenance integrity, conflict preservation, abstention, budget enforcement, and feedback isolation) behave deterministically on the fixture dataset. Real-world corpora introduce vocabulary mismatch, implicit contradictions, and scale effects not exercised by 8 documents.

## 5. Known Limitations and Architectural Risks

1. **Lexical vocabulary mismatch (retrieval blind spot)**: Pure token overlap + lightweight suffix stripping will miss synonyms or paraphrases (e.g., querying *"WFH allowance"* when records say *"home-office equipment stipend"*).
2. **Explicit-only conflict detection**: Contradictions are only surfaced when a `contradicts` relation exists between records. Two contradictory documents ingested without a curated relation will not be flagged automatically.
3. **Manual record curation**: Ingesting raw Markdown preserves sources automatically, but creating `KnowledgeRecord` entries in `records.json` is still a deliberate human/curated step (by design to avoid sentence-shattering noise, though it limits throughput on large corpora).
4. **Static relevance threshold (`0.25`)**: Long, verbose user queries with many incidental nouns can depress `matched_terms / len(topical_terms)` below `0.25`, causing false abstentions.
5. **Single-file JSON storage**: `records.json` and `feedback.jsonl` are ideal for a small local prototype (tens to low thousands of records) but do not handle concurrent multi-user writes.

## 6. What Should NOT Be Implemented Yet

- **Vector databases / embeddings**: Premature until lexical blind spots are measured on real user queries and a benchmark proves hybrid retrieval improves evidence coverage without hurting context efficiency or abstention.
- **Automated LLM extraction / conflict resolution**: High risk of hallucinated facts, silent conflict smoothing, and provenance drift.
- **Confidence score floats**: No calibrated statistical basis exists yet; adding numbers would create false epistemic precision.
- **Web frontend / microservices / multi-agent orchestration**: Adds maintenance burden with zero measurable benefit to context selection quality.
