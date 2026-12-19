"""Loaders for Layer 1 (contracts), Layer 2 (decision cards), and Layer 3 (OWNERS.md)."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from typing import Any

from .models import DecisionCard, DomainOwner


def load_layer1_contracts(contracts_dir: Path) -> dict[str, Any]:
    """Load all deterministic JSON contracts from Layer 1."""
    contracts: dict[str, Any] = {}
    if not contracts_dir.exists():
        return contracts
    for path in sorted(contracts_dir.glob("*.json")):
        contracts[path.stem] = json.loads(path.read_text(encoding="utf-8"))
    return contracts


_TITLE_RE = re.compile(r"^#\s+(DEC-\d+):\s*(.+)$")
_FIELD_RE = re.compile(r"^-\s+([A-Za-z][A-Za-z\s-]+?):\s*(.+)$")
_SUPERSEDES_RE = re.compile(r"Supersedes:\s*(DEC-\d+)", re.IGNORECASE)
_SUPERSEDED_BY_RE = re.compile(r"Superseded-by:\s*(DEC-\d+)", re.IGNORECASE)


def parse_decision_card(path: Path) -> DecisionCard:
    """Parse a 10-line markdown decision card into a DecisionCard record."""
    lines = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not lines:
        raise ValueError(f"Empty decision card: {path}")

    title_match = _TITLE_RE.match(lines[0])
    if not title_match:
        raise ValueError(f"Invalid decision card header in {path}: {lines[0]}")

    card_id, title = title_match.group(1), title_match.group(2).strip()
    fields: dict[str, str] = {}
    for line in lines[1:]:
        match = _FIELD_RE.match(line)
        if match:
            fields[match.group(1).strip().lower()] = match.group(2).strip()

    raw_status = fields.get("status", "Active")
    supersedes_match = _SUPERSEDES_RE.search(raw_status)
    superseded_by_match = _SUPERSEDED_BY_RE.search(raw_status)

    return DecisionCard(
        card_id=card_id,
        title=title,
        created_date=date.fromisoformat(fields["date"]),
        owner=fields["owner"],
        review_by=date.fromisoformat(fields["review-by"]),
        domain=fields.get("domain", "general"),
        raw_status=raw_status,
        chosen=fields["chosen"],
        explicitly_rejected=fields.get("explicitly rejected", ""),
        why=fields["why"],
        revisit_trigger=fields.get("revisit trigger", ""),
        supersedes=supersedes_match.group(1) if supersedes_match else None,
        superseded_by=superseded_by_match.group(1) if superseded_by_match else None,
        source_path=str(path),
    )


def load_layer2_decisions(decisions_dir: Path) -> list[DecisionCard]:
    """Load all Layer 2 decision cards from markdown files."""
    if not decisions_dir.exists():
        return []
    return [parse_decision_card(path) for path in sorted(decisions_dir.glob("DEC-*.md"))]


def load_layer3_owners(owners_path: Path) -> dict[str, DomainOwner]:
    """Parse the 1-page OWNERS.md markdown table into domain -> DomainOwner."""
    owners: dict[str, DomainOwner] = {}
    if not owners_path.exists():
        return owners

    for raw_line in owners_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line.startswith("|") or line.startswith("| ---"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) < 4 or cells[0].lower() == "domain":
            continue
        domain = cells[0].strip("`")
        owners[domain] = DomainOwner(
            domain=domain,
            primary_owner=cells[1],
            backup_owner=cells[2],
            escalation_trigger=cells[3],
        )
    return owners
