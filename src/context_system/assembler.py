"""Component C: Task-specific, inspectable, budget-aware Context Assembly."""

from __future__ import annotations

from datetime import date
from typing import Any

from .models import (
    AUTHORITY_RANK,
    AuthorityLevel,
    ContextBudget,
    Disagreement,
    EvidenceItem,
    KnowledgeRecord,
    RecordStatus,
    RecordType,
    RelationType,
    SelectionDecision,
    SourceDocument,
    WorkingContext,
)
from .retrieval import (
    ScoredCandidate,
    evaluate_temporal_state,
    parse_query,
    record_authority,
    score_record,
    tokenize,
)
from .store import KnowledgeStore

_VALID_TEMPORAL_STATES = frozenset({"valid", "historically_valid"})
_MIN_RELEVANCE_SCORE = 0.25


def _extract_excerpt(source: SourceDocument, query_terms: frozenset[str], max_len: int = 140) -> str:
    """Select the most relevant non-frontmatter line(s) from a source document."""
    body = source.content
    if body.startswith("---"):
        parts = body.split("---", 2)
        if len(parts) == 3:
            body = parts[2]
    lines = [
        line.strip()
        for line in body.splitlines()
        if line.strip() and not line.strip().startswith("#") and not line.strip().startswith(">")
    ]
    if not lines:
        return source.title[:max_len]

    if query_terms:
        best_line = max(
            lines,
            key=lambda ln: len(query_terms.intersection(set(tokenize(ln)))),
        )
        if query_terms.intersection(set(tokenize(best_line))):
            return best_line[:max_len] + ("..." if len(best_line) > max_len else "")

    first = lines[0]
    return first[:max_len] + ("..." if len(first) > max_len else "")


def _estimate_record_chars(
    record: KnowledgeRecord,
    sources: dict[str, SourceDocument],
    query_terms: frozenset[str],
    seen_sources: set[str],
) -> int:
    """Deterministic character footprint estimate for budget enforcement.

    Only counts source excerpt characters once per unique source_id.
    """
    total = len(record.record_id) + len(record.content)
    for ref in record.source_refs:
        if ref in seen_sources:
            continue
        src = sources.get(ref)
        if src:
            total += len(src.source_id) + len(_extract_excerpt(src, query_terms))
    return total


def _priority_key(candidate: ScoredCandidate, is_conflict_companion: bool = False) -> tuple[Any, ...]:
    """Transparent deterministic priority ordering (higher sorts first via reverse=True).

    Balances lexical relevance with explicit formal authority and conflict preservation
    so that:
    - A strongly matching record is not buried under a weakly matching policy.
    - Among equally relevant records, ratified authority outranks informal notes
      (recency never overrides formal approval).
    - Direct contradiction companions are boosted to survive tight context budgets.
    """
    is_authoritative_rule = candidate.record.record_type in {RecordType.POLICY, RecordType.DECISION} and (
        candidate.authority == AuthorityLevel.AUTHORITATIVE
    )
    status_rank = {
        RecordStatus.ACTIVE: 3,
        RecordStatus.DISPUTED: 2,
        RecordStatus.PROVISIONAL: 1,
        RecordStatus.SUPERSEDED: 0,
    }[candidate.record.status]
    composite = candidate.lexical_score + (0.20 if is_authoritative_rule else 0.0) + (
        0.15 if is_conflict_companion else 0.0
    )
    return (
        round(composite, 4),
        AUTHORITY_RANK[candidate.authority],
        status_rank,
        candidate.record.record_id,
    )


class ContextAssembler:
    """Constructs a temporary, inspectable WorkingContext for a specific task/query."""

    def __init__(self, store: KnowledgeStore) -> None:
        self.store = store

    def _find_contradiction_partners(self, record_id: str) -> set[str]:
        """Find all records explicitly linked via a `contradicts` relation (either direction)."""
        partners: set[str] = set()
        rec = self.store.records.get(record_id)
        if rec:
            for rel in rec.relations:
                if rel.relation_type == RelationType.CONTRADICTS and rel.target_id in self.store.records:
                    partners.add(rel.target_id)
        for other_id, other in self.store.records.items():
            for rel in other.relations:
                if rel.relation_type == RelationType.CONTRADICTS and rel.target_id == record_id:
                    partners.add(other_id)
        return partners

    def assemble(
        self,
        query: str,
        *,
        as_of: date | None = None,
        budget: ContextBudget | None = None,
        record_types: set[RecordType] | None = None,
    ) -> WorkingContext:
        effective_as_of = as_of or date.today()
        effective_budget = budget or ContextBudget()
        parsed = parse_query(query)

        # 1. Task interpretation
        intent_parts: list[str] = []
        if parsed.asks_about_dispute:
            intent_parts.append("conflict/disagreement inspection")
        if parsed.type_hints:
            intent_parts.append(
                "targeted types=[" + ", ".join(sorted(t.value for t in parsed.type_hints)) + "]"
            )
        if parsed.topical_terms:
            intent_parts.append(
                "topical terms=[" + ", ".join(sorted(parsed.topical_terms)) + "]"
            )
        if not intent_parts:
            intent_parts.append("general inquiry")
        task_interpretation = (
            f"Evaluate {', '.join(intent_parts)} as of {effective_as_of.isoformat()} "
            f"(budget: max {effective_budget.max_records} records, {effective_budget.max_chars} chars)."
        )

        # 2. Score all records
        scored: dict[str, ScoredCandidate] = {}
        for rec_id, rec in sorted(self.store.records.items()):
            scored[rec_id] = score_record(
                parsed, rec, effective_as_of, self.store.records, self.store.sources
            )

        audit: list[SelectionDecision] = []
        temporal_constraints: list[str] = []
        eligible: list[ScoredCandidate] = []

        for rec_id, cand in scored.items():
            if record_types and cand.record.record_type not in record_types:
                audit.append(
                    SelectionDecision(
                        record_id=rec_id,
                        included=False,
                        reason=f"Filtered out by record_types constraint ({cand.record.record_type.value}).",
                        score=cand.lexical_score,
                        temporal_state=cand.temporal_state,
                        authority=cand.authority.value,
                    )
                )
                continue

            if cand.lexical_score < _MIN_RELEVANCE_SCORE:
                audit.append(
                    SelectionDecision(
                        record_id=rec_id,
                        included=False,
                        reason=f"Below relevance threshold ({cand.lexical_score:.2f} < {_MIN_RELEVANCE_SCORE:.2f}); unrelated to query.",
                        score=cand.lexical_score,
                        temporal_state=cand.temporal_state,
                        authority=cand.authority.value,
                    )
                )
                continue

            if cand.temporal_state not in _VALID_TEMPORAL_STATES:
                temporal_constraints.append(f"[{rec_id}] excluded ({cand.temporal_state}): {cand.temporal_note}")
                audit.append(
                    SelectionDecision(
                        record_id=rec_id,
                        included=False,
                        reason=f"Excluded by temporal validity ({cand.temporal_state}): {cand.temporal_note}",
                        score=cand.lexical_score,
                        temporal_state=cand.temporal_state,
                        authority=cand.authority.value,
                    )
                )
                continue

            if cand.temporal_state == "historically_valid":
                temporal_constraints.append(f"[{rec_id}] historical match: {cand.temporal_note}")

            eligible.append(cand)

        # 3. Pull in explicit contradiction partners of eligible records (if temporally valid on as_of)
        eligible_ids = {c.record.record_id for c in eligible}
        conflict_companion_ids: set[str] = set()
        for cand in list(eligible):
            for partner_id in sorted(self._find_contradiction_partners(cand.record.record_id)):
                if partner_id in eligible_ids:
                    conflict_companion_ids.add(partner_id)
                    continue
                partner_cand = scored[partner_id]
                if partner_cand.temporal_state in _VALID_TEMPORAL_STATES:
                    eligible.append(partner_cand)
                    eligible_ids.add(partner_id)
                    conflict_companion_ids.add(partner_id)
                    # Remove earlier low-relevance exclusion audit entry for this partner.
                    audit = [a for a in audit if a.record_id != partner_id]

        # 4. Separate open questions from primary evidence records, then apply transparent budget prioritization
        eligible.sort(
            key=lambda c: _priority_key(c, is_conflict_companion=(c.record.record_id in conflict_companion_ids)),
            reverse=True,
        )

        selected_records: list[KnowledgeRecord] = []
        selected_cands: list[ScoredCandidate] = []
        selected_id_set: set[str] = set()
        seen_sources: set[str] = set()
        chars_used = 0
        budget_excluded_ids: list[str] = []

        eligible_by_id = {c.record.record_id: c for c in eligible}

        # Build an ordered queue: after each primary candidate, enqueue any eligible
        # contradiction partner so a selected claim is not emitted without its qualification.
        selection_queue: list[ScoredCandidate] = []
        queued_ids: set[str] = set()
        for cand in eligible:
            if cand.record.record_id not in queued_ids:
                selection_queue.append(cand)
                queued_ids.add(cand.record.record_id)
            for partner_id in sorted(self._find_contradiction_partners(cand.record.record_id)):
                if partner_id in eligible_by_id and partner_id not in queued_ids:
                    selection_queue.append(eligible_by_id[partner_id])
                    queued_ids.add(partner_id)

        for cand in selection_queue:
            rec = cand.record
            est_chars = _estimate_record_chars(rec, self.store.sources, parsed.topical_terms, seen_sources)
            within_count = len(selected_records) < effective_budget.max_records
            within_chars = (chars_used + est_chars) <= effective_budget.max_chars

            if within_count and within_chars:
                selected_records.append(rec)
                selected_cands.append(cand)
                selected_id_set.add(rec.record_id)
                seen_sources.update(rec.source_refs)
                chars_used += est_chars
                reason_bits = [f"matched={list(cand.matched_terms)}" if cand.matched_terms else "contradiction companion"]
                if rec.record_id in conflict_companion_ids:
                    reason_bits.append("preserved contradiction")
                if cand.temporal_state == "historically_valid":
                    reason_bits.append("historically valid on as_of")
                audit.append(
                    SelectionDecision(
                        record_id=rec.record_id,
                        included=True,
                        reason="; ".join(reason_bits) + f" (est_chars={est_chars})",
                        score=cand.lexical_score,
                        temporal_state=cand.temporal_state,
                        authority=cand.authority.value,
                    )
                )
            else:
                budget_excluded_ids.append(rec.record_id)
                limit_reason = (
                    f"max_records={effective_budget.max_records}"
                    if not within_count
                    else f"max_chars={effective_budget.max_chars} (would require {chars_used + est_chars} chars)"
                )
                audit.append(
                    SelectionDecision(
                        record_id=rec.record_id,
                        included=False,
                        reason=f"Excluded due to context budget ({limit_reason}).",
                        score=cand.lexical_score,
                        temporal_state=cand.temporal_state,
                        authority=cand.authority.value,
                    )
                )

        # 5. Resolve supporting source evidence (strict provenance)
        evidence_by_id: dict[str, EvidenceItem] = {}
        for rec in selected_records:
            for ref in rec.source_refs:
                if ref in evidence_by_id:
                    continue
                src = self.store.sources.get(ref)
                if src is not None:
                    evidence_by_id[ref] = EvidenceItem(
                        source_id=src.source_id,
                        title=src.title,
                        source_type=src.source_type.value,
                        authority=src.authority.value,
                        published_date=src.published_date.isoformat(),
                        effective_window=src.effective_window_str(),
                        path=src.path,
                        excerpt=_extract_excerpt(src, parsed.topical_terms),
                    )
        supporting_evidence = list(evidence_by_id.values())

        # 6. Build disagreements (preserving both perspectives without silently resolving)
        disagreements: list[Disagreement] = []
        seen_pairs: set[tuple[str, str]] = set()
        selected_id_set = {r.record_id for r in selected_records}

        for rec in selected_records:
            for partner_id in sorted(self._find_contradiction_partners(rec.record_id)):
                pair = tuple(sorted((rec.record_id, partner_id)))
                if pair in seen_pairs:
                    continue
                partner = self.store.records.get(partner_id)
                if partner is None:
                    continue
                partner_state, _ = evaluate_temporal_state(
                    partner, effective_as_of, self.store.records, self.store.sources
                )
                if partner_state not in _VALID_TEMPORAL_STATES:
                    continue
                seen_pairs.add(pair)

                r1, r2 = self.store.records[pair[0]], self.store.records[pair[1]]
                a1 = record_authority(r1, self.store.sources)
                a2 = record_authority(r2, self.store.sources)
                s1_state, _ = evaluate_temporal_state(r1, effective_as_of, self.store.records, self.store.sources)
                s2_state, _ = evaluate_temporal_state(r2, effective_as_of, self.store.records, self.store.sources)

                perspectives = [
                    {
                        "record_id": r.record_id,
                        "record_type": r.record_type.value,
                        "status": r.status.value,
                        "observed_date": r.observed_date.isoformat(),
                        "temporal_state": st,
                        "authority": auth.value,
                        "source_refs": list(r.source_refs),
                        "content": r.content,
                        "in_working_context": r.record_id in selected_id_set,
                    }
                    for r, auth, st in ((r1, a1, s1_state), (r2, a2, s2_state))
                ]

                if AUTHORITY_RANK[a1] > AUTHORITY_RANK[a2]:
                    auth_cmp = (
                        f"{r1.record_id} ({a1.value}) has higher formal authority than "
                        f"{r2.record_id} ({a2.value}); recency does not override formal approval."
                    )
                elif AUTHORITY_RANK[a2] > AUTHORITY_RANK[a1]:
                    auth_cmp = (
                        f"{r2.record_id} ({a2.value}) has higher formal authority than "
                        f"{r1.record_id} ({a1.value}); recency does not override formal approval."
                    )
                else:
                    auth_cmp = (
                        f"Both {r1.record_id} and {r2.record_id} have equal authority ({a1.value})."
                    )

                disagreements.append(
                    Disagreement(
                        record_ids=[r1.record_id, r2.record_id],
                        perspectives=perspectives,
                        authority_comparison=auth_cmp,
                        resolution_needed=(
                            "Obtain a ratified amendment or formal policy decision explicitly "
                            f"reconciling {r1.record_id} and {r2.record_id} with an effective date."
                        ),
                    )
                )

        # 7. Unresolved questions, uncertainty notes, and missing information / abstention
        unresolved_questions: list[str] = []
        uncertainty_notes: list[str] = []
        missing_information: list[str] = []

        for rec in selected_records:
            if rec.record_type == RecordType.OPEN_QUESTION:
                unresolved_questions.append(f"[{rec.record_id}] {rec.content}")
            elif rec.record_type == RecordType.HYPOTHESIS:
                uncertainty_notes.append(
                    f"[{rec.record_id}] is an unverified hypothesis (status={rec.status.value}), not a verified fact."
                )
            elif rec.status == RecordStatus.PROVISIONAL:
                uncertainty_notes.append(
                    f"[{rec.record_id}] is provisional with incomplete evidence; do not treat as conclusive."
                )

        if budget_excluded_ids:
            uncertainty_notes.append(
                f"{len(budget_excluded_ids)} relevant record(s) excluded by context budget: {', '.join(budget_excluded_ids)}."
            )

        # Determine whether evidence is sufficient to answer the query
        substantive_records = [
            r for r in selected_records if r.record_type != RecordType.OPEN_QUESTION
        ]
        sufficient_evidence = len(substantive_records) > 0

        if not sufficient_evidence:
            missing_terms = ", ".join(sorted(parsed.topical_terms)) if parsed.topical_terms else query
            missing_information.append(
                f"No temporally valid retained knowledge or supporting sources cover: {missing_terms} (as of {effective_as_of.isoformat()})."
            )
            uncertainty_notes.append(
                "Insufficient evidence: available sources do not support a conclusion. Refusing to fabricate an answer."
            )
        elif all(
            r.record_type == RecordType.HYPOTHESIS or r.status == RecordStatus.PROVISIONAL
            for r in substantive_records
        ):
            missing_information.append(
                "Only provisional observations or hypotheses exist; no verified fact or ratified policy confirms a conclusion."
            )

        return WorkingContext(
            query=query,
            as_of=effective_as_of,
            budget=effective_budget,
            task_interpretation=task_interpretation,
            sufficient_evidence=sufficient_evidence,
            relevant_records=selected_records,
            supporting_evidence=supporting_evidence,
            temporal_constraints=temporal_constraints,
            disagreements=disagreements,
            missing_information=missing_information,
            unresolved_questions=unresolved_questions,
            uncertainty_notes=uncertainty_notes,
            selection_audit=audit,
            budget_usage={
                "records_used": len(selected_records),
                "max_records": effective_budget.max_records,
                "chars_used": chars_used,
                "max_chars": effective_budget.max_chars,
                "excluded_by_budget": len(budget_excluded_ids),
            },
        )
