"""Transparent, deterministic lexical retrieval and temporal/authority evaluation."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from .models import (
    AUTHORITY_RANK,
    AuthorityLevel,
    KnowledgeRecord,
    RecordStatus,
    RecordType,
    SourceDocument,
)

_TOKEN_RE = re.compile(r"[a-z0-9]+")

_STOPWORDS: frozenset[str] = frozenset(
    {
        "a", "about", "an", "and", "any", "applicable", "applied", "are", "as", "at",
        "available", "be", "been", "by", "can", "could", "current", "currently", "date",
        "did", "do", "does", "for", "from", "had", "has", "have", "historical", "how",
        "in", "into", "is", "issue", "it", "its", "may", "might", "must", "of", "on",
        "or", "our", "say", "says", "should", "source", "sources", "specified", "that", "the", "their",
        "them", "there", "these", "they", "this", "to", "was", "we", "were", "what",
        "when", "where", "which", "who", "why", "will", "with", "would", "answer",
    }
)

_TYPE_HINTS: dict[str, RecordType] = {
    "policy": RecordType.POLICY,
    "policies": RecordType.POLICY,
    "decision": RecordType.DECISION,
    "decisions": RecordType.DECISION,
    "fact": RecordType.FACT,
    "facts": RecordType.FACT,
    "observation": RecordType.FACT,
    "observations": RecordType.FACT,
    "hypothesis": RecordType.HYPOTHESIS,
    "hypotheses": RecordType.HYPOTHESIS,
    "question": RecordType.OPEN_QUESTION,
    "questions": RecordType.OPEN_QUESTION,
}

_DISPUTE_HINTS: frozenset[str] = frozenset(
    {"dispute", "disputed", "contradict", "contradiction", "contradictory", "conflict", "conflicting", "disagreement"}
)


def normalize_token(token: str) -> str:
    """Lightweight deterministic stemmer (no external NLP libraries)."""
    if len(token) > 5 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 5 and token.endswith("ing"):
        return token[:-3]
    if len(token) > 4 and token.endswith("ed"):
        return token[:-2]
    if len(token) > 4 and token.endswith("es") and not token.endswith(("ses", "xes", "zes")):
        return token[:-1]
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def tokenize(text: str) -> list[str]:
    """Extract normalized non-stopword tokens."""
    tokens: list[str] = []
    for raw in _TOKEN_RE.findall(text.lower()):
        if raw in _STOPWORDS or len(raw) <= 1:
            continue
        tokens.append(normalize_token(raw))
    return tokens


@dataclass(frozen=True)
class ParsedQuery:
    raw: str
    topical_terms: frozenset[str]
    type_hints: frozenset[RecordType]
    asks_about_dispute: bool


def parse_query(query: str) -> ParsedQuery:
    raw_tokens = _TOKEN_RE.findall(query.lower())
    type_hints: set[RecordType] = set()
    topical: set[str] = set()
    asks_dispute = False

    for raw in raw_tokens:
        if raw in _DISPUTE_HINTS:
            asks_dispute = True
            continue
        if raw in _TYPE_HINTS:
            type_hints.add(_TYPE_HINTS[raw])
            continue
        if raw in _STOPWORDS or len(raw) <= 1:
            continue
        # Ignore pure 4-digit years or date fragments when used only as temporal markers
        if raw.isdigit() and len(raw) in {2, 4}:
            continue
        topical.add(normalize_token(raw))

    return ParsedQuery(
        raw=query,
        topical_terms=frozenset(topical),
        type_hints=frozenset(type_hints),
        asks_about_dispute=asks_dispute,
    )


def record_authority(record: KnowledgeRecord, sources: dict[str, SourceDocument]) -> AuthorityLevel:
    """Derive highest explicit authority level from a record's supporting sources."""
    if not record.source_refs:
        return AuthorityLevel.UNSPECIFIED
    best = AuthorityLevel.UNSPECIFIED
    for ref in record.source_refs:
        src = sources.get(ref)
        if src and AUTHORITY_RANK[src.authority] > AUTHORITY_RANK[best]:
            best = src.authority
    return best


def evaluate_temporal_state(
    record: KnowledgeRecord,
    as_of: date,
    all_records: dict[str, KnowledgeRecord],
    sources: dict[str, SourceDocument],
) -> tuple[str, str]:
    """Evaluate a record's temporal validity on `as_of`.

    Returns (state, explanation), where state is one of:
      - 'valid': active/usable on `as_of`
      - 'historically_valid': valid on `as_of`, though later superseded
      - 'not_yet_effective': effective_from or observed_date is after `as_of`
      - 'expired': effective_until is before `as_of`
      - 'superseded': superseded on or before `as_of`
    """
    src_eff_starts = [
        sources[ref].effective_from
        for ref in record.source_refs
        if ref in sources and sources[ref].effective_from is not None
    ]
    src_eff_ends = [
        sources[ref].effective_until
        for ref in record.source_refs
        if ref in sources and sources[ref].effective_until is not None
    ]

    eff_from = record.valid_from or (min(src_eff_starts) if src_eff_starts else None)
    eff_until = record.valid_until or (max(src_eff_ends) if src_eff_ends else None)

    if eff_from is not None and as_of < eff_from:
        return (
            "not_yet_effective",
            f"Effective from {eff_from.isoformat()}, which is after as_of={as_of.isoformat()}.",
        )
    if eff_from is None and as_of < record.observed_date:
        return (
            "not_yet_effective",
            f"Observed on {record.observed_date.isoformat()}, which is after as_of={as_of.isoformat()}.",
        )

    if record.status == RecordStatus.SUPERSEDED or record.superseded_by:
        superseding = all_records.get(record.superseded_by) if record.superseded_by else None
        if superseding is not None:
            sup_start = superseding.valid_from or superseding.observed_date
            if as_of >= sup_start:
                return (
                    "superseded",
                    f"Superseded by {superseding.record_id} effective {sup_start.isoformat()}.",
                )
            # Not yet superseded on as_of: check if expired before as_of.
            if eff_until is not None and as_of > eff_until:
                return (
                    "expired",
                    f"Validity ended on {eff_until.isoformat()} (before as_of={as_of.isoformat()}).",
                )
            return (
                "historically_valid",
                f"Valid on {as_of.isoformat()} (later superseded by {superseding.record_id} on {sup_start.isoformat()}).",
            )
        if eff_until is not None and as_of <= eff_until:
            return (
                "historically_valid",
                f"Valid on {as_of.isoformat()} within window ending {eff_until.isoformat()} (later superseded).",
            )
        return ("superseded", "Marked superseded prior to as_of.")

    if eff_until is not None and as_of > eff_until:
        return (
            "expired",
            f"Validity ended on {eff_until.isoformat()} (before as_of={as_of.isoformat()}).",
        )

    return ("valid", f"Valid on {as_of.isoformat()}.")


@dataclass(frozen=True)
class ScoredCandidate:
    record: KnowledgeRecord
    lexical_score: float
    matched_terms: tuple[str, ...]
    type_matched: bool
    temporal_state: str
    temporal_note: str
    authority: AuthorityLevel


def score_record(
    parsed: ParsedQuery,
    record: KnowledgeRecord,
    as_of: date,
    all_records: dict[str, KnowledgeRecord],
    sources: dict[str, SourceDocument],
) -> ScoredCandidate:
    """Compute a transparent lexical + metadata match score for a single record."""
    temporal_state, temporal_note = evaluate_temporal_state(record, as_of, all_records, sources)
    authority = record_authority(record, sources)

    # Build record searchable term set from content, tags, and source titles.
    record_tokens = set(tokenize(record.content))
    for tag in record.tags:
        record_tokens.update(tokenize(tag))
    for ref in record.source_refs:
        src = sources.get(ref)
        if src:
            record_tokens.update(tokenize(src.title))

    type_matched = record.record_type in parsed.type_hints

    if parsed.topical_terms:
        matched = sorted(parsed.topical_terms.intersection(record_tokens))
        lexical_score = len(matched) / len(parsed.topical_terms)
        # Small boost when record type also matches explicit query hint, only if topical overlap > 0.
        if matched and type_matched:
            lexical_score = min(1.0, lexical_score + 0.15)
    elif parsed.type_hints:
        matched = [record.record_type.value] if type_matched else []
        lexical_score = 0.8 if type_matched else 0.0
    elif parsed.asks_about_dispute:
        has_conflict = record.status == RecordStatus.DISPUTED or any(
            rel.relation_type.value == "contradicts" for rel in record.relations
        )
        matched = ["disputed"] if has_conflict else []
        lexical_score = 0.8 if has_conflict else 0.0
    else:
        matched = []
        lexical_score = 0.0

    return ScoredCandidate(
        record=record,
        lexical_score=round(lexical_score, 4),
        matched_terms=tuple(matched),
        type_matched=type_matched,
        temporal_state=temporal_state,
        temporal_note=temporal_note,
        authority=authority,
    )
