# Minimal Data Model

All data contracts are immutable or explicit Python `dataclass` definitions in [models.py](../src/context_system/models.py).

## 1. SourceDocument (Component A)

| Field | Type | Purpose |
| --- | --- | --- |
| `source_id` | `str` | Stable identifier (frontmatter or filename stem) |
| `title` | `str` | Document title (frontmatter, H1 heading, or filename) |
| `source_type` | `SourceType` | `policy`, `decision`, `meeting_note`, `research_note`, `observation`, `external_reference`, `document` |
| `authority` | `AuthorityLevel` | `authoritative`, `operational`, `informal`, `exploratory`, `unspecified` |
| `published_date` | `date` | Publication or creation date |
| `effective_from` | `date \| None` | Optional start of validity window |
| `effective_until` | `date \| None` | Optional end of validity window |
| `author` | `str` | Provenance author / issuing group |
| `path` | `str` | Local file path |
| `content_sha256` | `str` | SHA-256 hash preventing silent mutation |
| `content` | `str` | Preserved original document text |

## 2. KnowledgeRecord (Component B)

| Field | Type | Purpose |
| --- | --- | --- |
| `record_id` | `str` | Unique record identifier |
| `content` | `str` | Concise reusable statement |
| `record_type` | `RecordType` | `fact`, `hypothesis`, `decision`, `policy`, `open_question` |
| `source_refs` | `list[str]` | Resolvable `SourceDocument.source_id` references |
| `observed_date` | `date` | Creation or observation date |
| `valid_from` | `date \| None` | Optional effective start date |
| `valid_until` | `date \| None` | Optional effective end date |
| `status` | `RecordStatus` | `active`, `provisional`, `disputed`, `superseded` |
| `superseded_by` | `str \| None` | Optional superseding `record_id` |
| `relations` | `list[RecordRelation]` | Explicit purposeful links (`contradicts`, `supersedes`, `supports`, `relates_to`) |
| `tags` | `list[str]` | Minimal optional topical terms |

**Deliberate omissions**:
- No uncalibrated `confidence` float (epistemic reliability is represented by `record_type`, `status`, `authority`, and explicit `source_refs`).
- No multi-level taxonomy or entity graph ontology.

## 3. WorkingContext (Component C — Ephemeral)

Constructed on demand by `ContextAssembler.assemble(query, as_of, budget)` and never persisted into retained knowledge:

- `task_interpretation`: parsed topical terms, type hints, temporal scope, and budget.
- `sufficient_evidence`: boolean abstention flag.
- `relevant_records`: selected `KnowledgeRecord` list within budget.
- `supporting_evidence`: resolved `EvidenceItem` provenance list with excerpts.
- `temporal_constraints`: human-readable list of excluded expired/superseded/future records and historical notes.
- `disagreements`: structured `Disagreement` entries preserving both perspectives, dates, provenance, authority comparison, and what evidence would resolve the conflict.
- `missing_information`: explicit gaps when evidence is absent or only provisional.
- `unresolved_questions`: relevant `open_question` records.
- `uncertainty_notes`: explicit warnings for hypotheses, provisional observations, budget exclusions, or abstention.
- `selection_audit`: full list of `SelectionDecision` entries (`included`, `reason`, `score`, `temporal_state`, `authority`).
- `budget_usage`: `records_used`, `max_records`, `chars_used`, `max_chars`, `excluded_by_budget`.

## 4. FeedbackEntry & RevisionProposal

- `FeedbackEntry`: append-only human evaluation record (`useful`, `incomplete`, `incorrect`, `contains_irrelevant_information`, `misses_contradictory_evidence`). Never alters sources or records.
- `RevisionProposal`: staged change linked to a `feedback_id`, requiring explicit human approval (`validate_and_apply_revision`) before modifying `KnowledgeStore.records`. When superseding an existing record, the old record is marked `superseded` rather than deleted.
