"""Data models for the Three-Layer Context Architecture and Abstention Contract."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
from enum import Enum
from typing import Any


class ResolutionStatus(str, Enum):
    ALLOW = "ALLOW"
    FLAG_STALE = "FLAG_STALE"
    HALT_AND_ROUTE = "HALT_AND_ROUTE"


@dataclass(frozen=True)
class DecisionCard:
    """Layer 2 append-only, self-expiring 10-line decision card."""

    card_id: str
    title: str
    created_date: date
    owner: str
    review_by: date
    domain: str
    raw_status: str
    chosen: str
    explicitly_rejected: str
    why: str
    revisit_trigger: str
    supersedes: str | None = None
    superseded_by: str | None = None
    source_path: str = ""

    @property
    def is_superseded(self) -> bool:
        return self.raw_status.lower().startswith("superseded") or self.superseded_by is not None

    def is_stale(self, as_of: date) -> bool:
        return as_of > self.review_by

    def effective_state(self, as_of: date) -> str:
        if self.is_superseded:
            return "SUPERSEDED"
        if self.is_stale(as_of):
            return "STALE"
        return "ACTIVE"


@dataclass(frozen=True)
class DomainOwner:
    """Layer 3 routing entry from OWNERS.md."""

    domain: str
    primary_owner: str
    backup_owner: str
    escalation_trigger: str


@dataclass(frozen=True)
class EscalationBrief:
    """Structured Layer 3 handoff to a named human owner."""

    domain: str
    primary_owner: str
    backup_owner: str
    reason: str
    options: list[str] = field(default_factory=list)


@dataclass
class AbstentionResponse:
    """Mandatory output schema enforcing the Abstention Contract.

    If `missing_inputs` is non-empty for a write or decision task,
    execution MUST halt (`status != ALLOW`).
    """

    status: ResolutionStatus
    summary: str
    verified_facts: list[str] = field(default_factory=list)
    missing_inputs: list[str] = field(default_factory=list)
    blocked_actions: list[str] = field(default_factory=list)
    escalations: list[EscalationBrief] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["status"] = self.status.value
        return data
