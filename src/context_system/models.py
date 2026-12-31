"""Minimal data contracts for Sources, Retained Knowledge, Context Assembly, and Feedback."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
from enum import Enum
from typing import Any


class SourceType(str, Enum):
    POLICY = "policy"
    DECISION = "decision"
    MEETING_NOTE = "meeting_note"
    RESEARCH_NOTE = "research_note"
    OBSERVATION = "observation"
    EXTERNAL_REFERENCE = "external_reference"
    DOCUMENT = "document"


class AuthorityLevel(str, Enum):
    AUTHORITATIVE = "authoritative"  # Ratified policy or formal decision
    OPERATIONAL = "operational"      # Verified operational record / observation
    INFORMAL = "informal"            # Meeting notes, chat, unratified discussion
    EXPLORATORY = "exploratory"      # Research note, hypothesis, draft
    UNSPECIFIED = "unspecified"


AUTHORITY_RANK: dict[AuthorityLevel, int] = {
    AuthorityLevel.AUTHORITATIVE: 4,
    AuthorityLevel.OPERATIONAL: 3,
    AuthorityLevel.INFORMAL: 2,
    AuthorityLevel.EXPLORATORY: 1,
    AuthorityLevel.UNSPECIFIED: 0,
}


class RecordType(str, Enum):
    FACT = "fact"
    HYPOTHESIS = "hypothesis"
    DECISION = "decision"
    POLICY = "policy"
    OPEN_QUESTION = "open_question"


class RecordStatus(str, Enum):
    ACTIVE = "active"
    PROVISIONAL = "provisional"
    DISPUTED = "disputed"
    SUPERSEDED = "superseded"


class RelationType(str, Enum):
    CONTRADICTS = "contradicts"
    SUPERSEDES = "supersedes"
    SUPPORTS = "supports"
    RELATES_TO = "relates_to"


class FeedbackLabel(str, Enum):
    USEFUL = "useful"
    INCOMPLETE = "incomplete"
    INCORRECT = "incorrect"
    CONTAINS_IRRELEVANT_INFORMATION = "contains_irrelevant_information"
    MISSES_CONTRADICTORY_EVIDENCE = "misses_contradictory_evidence"


@dataclass(frozen=True)
class SourceDocument:
    """Immutable record of an original source document."""

    source_id: str
    title: str
    source_type: SourceType
    authority: AuthorityLevel
    published_date: date
    content: str
    path: str
    content_sha256: str
    author: str = "unknown"
    effective_from: date | None = None
    effective_until: date | None = None

    def effective_window_str(self) -> str:
        start = self.effective_from.isoformat() if self.effective_from else "unspecified"
        end = self.effective_until.isoformat() if self.effective_until else "open"
        return f"{start} .. {end}"


@dataclass(frozen=True)
class RecordRelation:
    """Explicit, purposeful relationship between two knowledge records."""

    target_id: str
    relation_type: RelationType
    note: str = ""


@dataclass(frozen=True)
class KnowledgeRecord:
    """Lightweight structured representation of retained knowledge."""

    record_id: str
    content: str
    record_type: RecordType
    source_refs: list[str]
    observed_date: date
    status: RecordStatus
    valid_from: date | None = None
    valid_until: date | None = None
    superseded_by: str | None = None
    relations: list[RecordRelation] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "record_id": self.record_id,
            "content": self.content,
            "record_type": self.record_type.value,
            "source_refs": list(self.source_refs),
            "observed_date": self.observed_date.isoformat(),
            "status": self.status.value,
            "valid_from": self.valid_from.isoformat() if self.valid_from else None,
            "valid_until": self.valid_until.isoformat() if self.valid_until else None,
            "superseded_by": self.superseded_by,
            "relations": [
                {
                    "target_id": r.target_id,
                    "relation_type": r.relation_type.value,
                    "note": r.note,
                }
                for r in self.relations
            ],
            "tags": list(self.tags),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> KnowledgeRecord:
        return cls(
            record_id=data["record_id"],
            content=data["content"],
            record_type=RecordType(data["record_type"]),
            source_refs=list(data.get("source_refs", [])),
            observed_date=date.fromisoformat(data["observed_date"]),
            status=RecordStatus(data["status"]),
            valid_from=date.fromisoformat(data["valid_from"]) if data.get("valid_from") else None,
            valid_until=date.fromisoformat(data["valid_until"]) if data.get("valid_until") else None,
            superseded_by=data.get("superseded_by"),
            relations=[
                RecordRelation(
                    target_id=r["target_id"],
                    relation_type=RelationType(r["relation_type"]),
                    note=r.get("note", ""),
                )
                for r in data.get("relations", [])
            ],
            tags=list(data.get("tags", [])),
        )


@dataclass(frozen=True)
class ContextBudget:
    """Configurable size budget for context assembly."""

    max_records: int = 8
    max_chars: int = 4000


@dataclass(frozen=True)
class SelectionDecision:
    """Inspectable explanation for why a record was included or excluded."""

    record_id: str
    included: bool
    reason: str
    score: float
    temporal_state: str
    authority: str


@dataclass(frozen=True)
class EvidenceItem:
    """Resolved source provenance backing one or more records in working context."""

    source_id: str
    title: str
    source_type: str
    authority: str
    published_date: str
    effective_window: str
    path: str
    excerpt: str


@dataclass(frozen=True)
class Disagreement:
    """Preserved conflict between two or more records/sources."""

    record_ids: list[str]
    perspectives: list[dict[str, Any]]
    authority_comparison: str
    resolution_needed: str


@dataclass
class WorkingContext:
    """Temporary, inspectable, task-specific working context.

    Never persisted automatically into retained knowledge.
    """

    query: str
    as_of: date
    budget: ContextBudget
    task_interpretation: str
    sufficient_evidence: bool
    relevant_records: list[KnowledgeRecord] = field(default_factory=list)
    supporting_evidence: list[EvidenceItem] = field(default_factory=list)
    temporal_constraints: list[str] = field(default_factory=list)
    disagreements: list[Disagreement] = field(default_factory=list)
    missing_information: list[str] = field(default_factory=list)
    unresolved_questions: list[str] = field(default_factory=list)
    uncertainty_notes: list[str] = field(default_factory=list)
    selection_audit: list[SelectionDecision] = field(default_factory=list)
    budget_usage: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "as_of": self.as_of.isoformat(),
            "budget": asdict(self.budget),
            "task_interpretation": self.task_interpretation,
            "sufficient_evidence": self.sufficient_evidence,
            "relevant_records": [r.to_dict() for r in self.relevant_records],
            "supporting_evidence": [asdict(e) for e in self.supporting_evidence],
            "temporal_constraints": list(self.temporal_constraints),
            "disagreements": [asdict(d) for d in self.disagreements],
            "missing_information": list(self.missing_information),
            "unresolved_questions": list(self.unresolved_questions),
            "uncertainty_notes": list(self.uncertainty_notes),
            "selection_audit": [asdict(s) for s in self.selection_audit],
            "budget_usage": dict(self.budget_usage),
        }

    def format_text(self) -> str:
        """Render a concise, human-inspectable report of the assembled context."""
        lines: list[str] = [
            f"=== Working Context (as_of={self.as_of.isoformat()}) ===",
            f"Query: {self.query}",
            f"Task interpretation: {self.task_interpretation}",
            f"Sufficient evidence: {self.sufficient_evidence}",
            f"Budget usage: {self.budget_usage.get('records_used', 0)}/{self.budget.max_records} records, "
            f"{self.budget_usage.get('chars_used', 0)}/{self.budget.max_chars} chars",
            "",
        ]
        if self.relevant_records:
            lines.append("Relevant Records:")
            for r in self.relevant_records:
                refs = ", ".join(r.source_refs) if r.source_refs else "NONE"
                lines.append(
                    f"  - [{r.record_id}] ({r.record_type.value}, {r.status.value}, observed {r.observed_date.isoformat()}, sources: {refs}) {r.content}"
                )
            lines.append("")
        if self.supporting_evidence:
            lines.append("Supporting Source Evidence:")
            for e in self.supporting_evidence:
                lines.append(
                    f"  - [{e.source_id}] {e.title} ({e.source_type}, authority={e.authority}, "
                    f"published={e.published_date}, effective={e.effective_window})"
                )
                lines.append(f"    path: {e.path}")
                lines.append(f"    excerpt: {e.excerpt}")
            lines.append("")
        if self.temporal_constraints:
            lines.append("Applicable Temporal Constraints:")
            for tc in self.temporal_constraints:
                lines.append(f"  - {tc}")
            lines.append("")
        if self.disagreements:
            lines.append("Relevant Disagreements:")
            for d in self.disagreements:
                lines.append(f"  - Conflict between {', '.join(d.record_ids)}:")
                for p in d.perspectives:
                    lines.append(
                        f"    * [{p['record_id']}] ({p['authority']}, {p['observed_date']}, sources={p['source_refs']}): {p['content']}"
                    )
                lines.append(f"    Authority comparison: {d.authority_comparison}")
                lines.append(f"    To resolve: {d.resolution_needed}")
            lines.append("")
        if self.unresolved_questions:
            lines.append("Unresolved Questions:")
            for q in self.unresolved_questions:
                lines.append(f"  - {q}")
            lines.append("")
        if self.missing_information:
            lines.append("Missing Information:")
            for m in self.missing_information:
                lines.append(f"  - {m}")
            lines.append("")
        if self.uncertainty_notes:
            lines.append("Uncertainty Notes:")
            for u in self.uncertainty_notes:
                lines.append(f"  - {u}")
            lines.append("")
        if self.selection_audit:
            lines.append("Selection & Exclusion Audit:")
            for s in self.selection_audit:
                verdict = "INCLUDED" if s.included else "EXCLUDED"
                lines.append(
                    f"  - [{s.record_id}] {verdict} (score={s.score:.2f}, temporal={s.temporal_state}, "
                    f"authority={s.authority}): {s.reason}"
                )
        return "\n".join(lines)


@dataclass(frozen=True)
class FeedbackEntry:
    """Human feedback on an assembled context, stored separately for evaluation."""

    feedback_id: str
    timestamp: str
    query: str
    as_of: str
    labels: list[FeedbackLabel]
    notes: str
    context_record_ids: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "feedback_id": self.feedback_id,
            "timestamp": self.timestamp,
            "query": self.query,
            "as_of": self.as_of,
            "labels": [lbl.value for lbl in self.labels],
            "notes": self.notes,
            "context_record_ids": list(self.context_record_ids),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FeedbackEntry:
        return cls(
            feedback_id=data["feedback_id"],
            timestamp=data["timestamp"],
            query=data["query"],
            as_of=data["as_of"],
            labels=[FeedbackLabel(lbl) for lbl in data["labels"]],
            notes=data.get("notes", ""),
            context_record_ids=list(data.get("context_record_ids", [])),
        )


@dataclass
class RevisionProposal:
    """Pending knowledge change derived from feedback; requires explicit validation."""

    proposal_id: str
    feedback_id: str
    target_record_id: str | None
    proposed_record: KnowledgeRecord
    rationale: str
    status: str = "pending"  # pending | approved | rejected
    reviewed_by: str | None = None
    reviewed_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "proposal_id": self.proposal_id,
            "feedback_id": self.feedback_id,
            "target_record_id": self.target_record_id,
            "proposed_record": self.proposed_record.to_dict(),
            "rationale": self.rationale,
            "status": self.status,
            "reviewed_by": self.reviewed_by,
            "reviewed_at": self.reviewed_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RevisionProposal:
        return cls(
            proposal_id=data["proposal_id"],
            feedback_id=data["feedback_id"],
            target_record_id=data.get("target_record_id"),
            proposed_record=KnowledgeRecord.from_dict(data["proposed_record"]),
            rationale=data["rationale"],
            status=data.get("status", "pending"),
            reviewed_by=data.get("reviewed_by"),
            reviewed_at=data.get("reviewed_at"),
        )
