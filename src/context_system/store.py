"""Local-first storage for immutable Sources, Retained Knowledge, Feedback, and Revision Proposals."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from .models import (
    AuthorityLevel,
    FeedbackEntry,
    FeedbackLabel,
    KnowledgeRecord,
    RecordStatus,
    RecordType,
    RevisionProposal,
    SourceDocument,
    SourceType,
)

_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n?", re.DOTALL)
_HEADING_RE = re.compile(r"^#\s+(.+)$", re.MULTILINE)


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _parse_frontmatter(raw_text: str) -> tuple[dict[str, str], str]:
    """Parse lightweight key: value frontmatter without external YAML dependencies."""
    match = _FRONTMATTER_RE.match(raw_text)
    if not match:
        return {}, raw_text
    meta: dict[str, str] = {}
    for line in match.group(1).splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or ":" not in stripped:
            continue
        key, val = stripped.split(":", 1)
        meta[key.strip().lower()] = val.strip().strip('"').strip("'")
    body = raw_text[match.end():]
    return meta, body


def _parse_optional_date(value: str | None) -> date | None:
    if not value or value.lower() in {"none", "null", "open", ""}:
        return None
    return date.fromisoformat(value)


def _infer_title(path: Path, body: str, meta: dict[str, str]) -> str:
    if meta.get("title"):
        return meta["title"]
    heading = _HEADING_RE.search(body)
    if heading:
        return heading.group(1).strip()
    return path.stem.replace("-", " ").replace("_", " ").title()


class KnowledgeStore:
    """In-memory + local-file store separating Sources, Retained Knowledge, and Feedback.

    Invariants:
    - Original source content is preserved verbatim and never silently overwritten.
    - Every active factual/policy/decision record must reference at least one existing source.
    - Feedback is recorded separately and NEVER automatically mutates sources or records.
    - Permanent record changes require an explicit validated revision proposal.
    """

    def __init__(self, storage_dir: Path | None = None) -> None:
        self.storage_dir = storage_dir
        self.sources: dict[str, SourceDocument] = {}
        self.records: dict[str, KnowledgeRecord] = {}
        self.feedback: list[FeedbackEntry] = []
        self.proposals: dict[str, RevisionProposal] = {}

    # ------------------------------------------------------------------
    # Component A: Sources (Immutable, Provenance-Preserving)
    # ------------------------------------------------------------------

    def ingest_file(self, path: Path) -> SourceDocument:
        """Import a Markdown or text document without requiring elaborate manual forms.

        Does NOT automatically convert sentences into permanent knowledge records.
        """
        raw_text = path.read_text(encoding="utf-8")
        meta, body = _parse_frontmatter(raw_text)

        source_id = meta.get("source_id") or meta.get("id") or path.stem
        content_hash = _sha256_text(raw_text)

        if source_id in self.sources:
            existing = self.sources[source_id]
            if existing.content_sha256 == content_hash:
                return existing
            raise ValueError(
                f"Refusing to overwrite existing source '{source_id}' with modified content. "
                "Create a new versioned source_id to preserve historical provenance."
            )

        mtime_date = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).date()
        published_date = _parse_optional_date(meta.get("published_date") or meta.get("date")) or mtime_date

        source_type_raw = meta.get("source_type", SourceType.DOCUMENT.value).lower()
        source_type = (
            SourceType(source_type_raw)
            if source_type_raw in {t.value for t in SourceType}
            else SourceType.DOCUMENT
        )

        authority_raw = meta.get("authority", AuthorityLevel.UNSPECIFIED.value).lower()
        authority = (
            AuthorityLevel(authority_raw)
            if authority_raw in {a.value for a in AuthorityLevel}
            else AuthorityLevel.UNSPECIFIED
        )

        doc = SourceDocument(
            source_id=source_id,
            title=_infer_title(path, body, meta),
            source_type=source_type,
            authority=authority,
            published_date=published_date,
            effective_from=_parse_optional_date(meta.get("effective_from")),
            effective_until=_parse_optional_date(meta.get("effective_until")),
            author=meta.get("author", "unknown"),
            path=str(path),
            content_sha256=content_hash,
            content=raw_text,
        )
        self.sources[doc.source_id] = doc
        return doc

    def ingest_directory(self, directory: Path) -> list[SourceDocument]:
        """Import all .md and .txt files in a directory."""
        imported: list[SourceDocument] = []
        for path in sorted(directory.iterdir()):
            if path.is_file() and path.suffix.lower() in {".md", ".txt"}:
                imported.append(self.ingest_file(path))
        return imported

    def get_source(self, source_id: str) -> SourceDocument | None:
        return self.sources.get(source_id)

    # ------------------------------------------------------------------
    # Component B: Retained Knowledge (Lightweight Structured Records)
    # ------------------------------------------------------------------

    def add_record(self, record: KnowledgeRecord, *, allow_replace: bool = False) -> KnowledgeRecord:
        """Register a structured knowledge record with strict provenance validation."""
        if not allow_replace and record.record_id in self.records:
            raise ValueError(
                f"Record '{record.record_id}' already exists. Use supersession or validated revision."
            )

        # Validate provenance: all source_refs must resolve to actual ingested sources.
        missing_refs = [ref for ref in record.source_refs if ref not in self.sources]
        if missing_refs:
            raise ValueError(
                f"Record '{record.record_id}' references unknown source(s): {', '.join(missing_refs)}"
            )

        # Epistemic rule: a claim without supporting evidence cannot become an active verified fact/policy/decision.
        if (
            not record.source_refs
            and record.status == RecordStatus.ACTIVE
            and record.record_type in {RecordType.FACT, RecordType.POLICY, RecordType.DECISION}
        ):
            raise ValueError(
                f"Record '{record.record_id}' ({record.record_type.value}) has no source_refs "
                "and cannot be registered as an active verified record."
            )

        self.records[record.record_id] = record
        return record

    def load_records_file(self, path: Path) -> list[KnowledgeRecord]:
        """Load retained knowledge records from a JSON file."""
        raw_items: list[dict[str, Any]] = json.loads(path.read_text(encoding="utf-8"))
        loaded: list[KnowledgeRecord] = []
        for item in raw_items:
            rec = KnowledgeRecord.from_dict(item)
            loaded.append(self.add_record(rec))
        return loaded

    def save_records_file(self, path: Path) -> None:
        """Persist retained knowledge records to a JSON file."""
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = [r.to_dict() for r in self.records.values()]
        path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    # ------------------------------------------------------------------
    # Feedback & Explicit Validation Workflow
    # ------------------------------------------------------------------

    def record_feedback(
        self,
        *,
        query: str,
        as_of: date,
        labels: list[FeedbackLabel],
        notes: str = "",
        context_record_ids: list[str] | None = None,
    ) -> FeedbackEntry:
        """Record human feedback for evaluation without mutating sources or knowledge."""
        if not labels:
            raise ValueError("At least one FeedbackLabel is required.")
        entry = FeedbackEntry(
            feedback_id=f"FB-{len(self.feedback) + 1:04d}",
            timestamp=datetime.now(timezone.utc).isoformat(),
            query=query,
            as_of=as_of.isoformat(),
            labels=list(labels),
            notes=notes,
            context_record_ids=list(context_record_ids or []),
        )
        self.feedback.append(entry)
        if self.storage_dir is not None:
            self.storage_dir.mkdir(parents=True, exist_ok=True)
            fb_path = self.storage_dir / "feedback.jsonl"
            with fb_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry.to_dict()) + "\n")
        return entry

    def propose_revision(
        self,
        *,
        feedback_id: str,
        proposed_record: KnowledgeRecord,
        rationale: str,
        target_record_id: str | None = None,
    ) -> RevisionProposal:
        """Stage a knowledge revision from feedback. Does NOT apply it until validated."""
        if not any(f.feedback_id == feedback_id for f in self.feedback):
            raise ValueError(f"Unknown feedback_id '{feedback_id}'.")
        proposal = RevisionProposal(
            proposal_id=f"PROP-{len(self.proposals) + 1:04d}",
            feedback_id=feedback_id,
            target_record_id=target_record_id,
            proposed_record=proposed_record,
            rationale=rationale,
            status="pending",
        )
        self.proposals[proposal.proposal_id] = proposal
        return proposal

    def validate_and_apply_revision(
        self,
        proposal_id: str,
        *,
        reviewer: str,
        approve: bool,
    ) -> RevisionProposal:
        """Explicit human validation gate before permanent knowledge changes."""
        proposal = self.proposals.get(proposal_id)
        if proposal is None:
            raise ValueError(f"Unknown proposal_id '{proposal_id}'.")
        if proposal.status != "pending":
            raise ValueError(f"Proposal '{proposal_id}' is already {proposal.status}.")

        proposal.reviewed_by = reviewer
        proposal.reviewed_at = datetime.now(timezone.utc).isoformat()
        if not approve:
            proposal.status = "rejected"
            return proposal

        # Apply revision without overwriting original sources.
        if proposal.target_record_id and proposal.target_record_id in self.records:
            old = self.records[proposal.target_record_id]
            if old.record_id != proposal.proposed_record.record_id:
                # Preserve history by marking the old record superseded instead of deleting it.
                superseded_old = KnowledgeRecord(
                    record_id=old.record_id,
                    content=old.content,
                    record_type=old.record_type,
                    source_refs=list(old.source_refs),
                    observed_date=old.observed_date,
                    status=RecordStatus.SUPERSEDED,
                    valid_from=old.valid_from,
                    valid_until=old.valid_until,
                    superseded_by=proposal.proposed_record.record_id,
                    relations=list(old.relations),
                    tags=list(old.tags),
                )
                self.records[old.record_id] = superseded_old
                self.add_record(proposal.proposed_record)
            else:
                self.add_record(proposal.proposed_record, allow_replace=True)
        else:
            self.add_record(proposal.proposed_record)

        proposal.status = "approved"
        return proposal
