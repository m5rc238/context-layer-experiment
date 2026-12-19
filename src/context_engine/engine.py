"""Core Three-Layer Context Engine enforcing the Abstention Contract."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from .loaders import load_layer1_contracts, load_layer2_decisions, load_layer3_owners
from .models import (
    AbstentionResponse,
    DecisionCard,
    DomainOwner,
    EscalationBrief,
    ResolutionStatus,
)


class ContextEngine:
    """Strict 3-layer context resolver.

    Design invariants:
    1. Layer 1 (Hard Contracts) is read-only and deterministic; never inferred.
    2. Layer 2 (Decision Logs) is always checked for supersession and Review-by TTL.
    3. Layer 3 (Tacit Judgment) halts and routes to OWNERS.md on exceptions/gaps.
    4. Raw chat (noise_chat/) is NEVER loaded or indexed by this engine.
    """

    def __init__(
        self,
        contracts: dict[str, Any],
        decisions: list[DecisionCard],
        owners: dict[str, DomainOwner],
    ) -> None:
        self.contracts = contracts
        self.decisions = decisions
        self.owners = owners

    @classmethod
    def from_repo(cls, repo_root: Path) -> ContextEngine:
        return cls(
            contracts=load_layer1_contracts(repo_root / "layer1_contracts"),
            decisions=load_layer2_decisions(repo_root / "layer2_decisions"),
            owners=load_layer3_owners(repo_root / "layer3_routing" / "OWNERS.md"),
        )

    def _route(self, domain: str, reason: str, options: list[str] | None = None) -> EscalationBrief:
        owner = self.owners.get(domain)
        if owner is None:
            return EscalationBrief(
                domain=domain,
                primary_owner="@unassigned",
                backup_owner="@unassigned",
                reason=f"{reason} (domain '{domain}' missing from OWNERS.md)",
                options=options or [],
            )
        return EscalationBrief(
            domain=domain,
            primary_owner=owner.primary_owner,
            backup_owner=owner.backup_owner,
            reason=reason,
            options=options or [],
        )

    # ------------------------------------------------------------------
    # Layer 1: Deterministic Metric & Contract Queries
    # ------------------------------------------------------------------

    def query_metric(self, metric_name: str) -> AbstentionResponse:
        """Query a metric from Layer 1 without blurring or guessing."""
        metrics_doc = self.contracts.get("metrics")
        if not metrics_doc:
            return AbstentionResponse(
                status=ResolutionStatus.HALT_AND_ROUTE,
                summary="Layer 1 metrics contract is missing.",
                missing_inputs=["layer1_contracts/metrics.json"],
                blocked_actions=[f"query_metric({metric_name})"],
                escalations=[self._route("metric_disputes", "Missing metrics contract file.")],
            )

        metrics = metrics_doc.get("metrics", {})
        aliases = metrics_doc.get("ambiguous_aliases", {})

        # Anti-bureaucracy rule: split, don't blur.
        if metric_name in aliases:
            variants = aliases[metric_name]
            return AbstentionResponse(
                status=ResolutionStatus.HALT_AND_ROUTE,
                summary=(
                    f"Ambiguous term '{metric_name}' maps to multiple explicit Layer 1 contracts: "
                    f"{', '.join(variants)}. Refusing to blend or average."
                ),
                verified_facts=[
                    f"{v} = {metrics[v]['current_value']} {metrics[v]['unit']} ({metrics[v]['team']})"
                    for v in variants
                    if v in metrics
                ],
                missing_inputs=[f"explicit metric variant choice ({' | '.join(variants)})"],
                blocked_actions=[f"return_single_number({metric_name})"],
                escalations=[
                    self._route(
                        "metric_disputes",
                        f"Caller requested unsplit term '{metric_name}'.",
                        options=[f"Use {v}" for v in variants],
                    )
                ],
            )

        if metric_name not in metrics:
            return AbstentionResponse(
                status=ResolutionStatus.HALT_AND_ROUTE,
                summary=f"Missing-contract error: '{metric_name}' does not exist in Layer 1.",
                missing_inputs=[f"layer1.metrics.{metric_name}"],
                blocked_actions=[f"estimate_metric({metric_name})"],
                escalations=[
                    self._route(
                        "metric_disputes",
                        f"Requested metric '{metric_name}' is undefined in Layer 1.",
                        options=[
                            f"Define '{metric_name}' as a versioned SQL view / Layer 1 spec",
                            "Map request to an existing Layer 1 metric",
                        ],
                    )
                ],
            )

        spec = metrics[metric_name]
        return AbstentionResponse(
            status=ResolutionStatus.ALLOW,
            summary=f"{metric_name} = {spec['current_value']} {spec['unit']} (as of {spec['as_of']})",
            verified_facts=[
                f"metric={metric_name}",
                f"value={spec['current_value']} {spec['unit']}",
                f"team={spec['team']}",
                f"sql_view={spec['sql_view']}",
                f"definition={spec['definition']}",
            ],
        )

    # ------------------------------------------------------------------
    # Layer 2: Living Decision Log Queries (with Supersession & TTL)
    # ------------------------------------------------------------------

    def get_decisions_for_domain(self, domain: str, as_of: date) -> dict[str, list[DecisionCard]]:
        """Partition decision cards for a domain into active, stale, and superseded."""
        grouped: dict[str, list[DecisionCard]] = {"ACTIVE": [], "STALE": [], "SUPERSEDED": []}
        for card in self.decisions:
            if card.domain != domain:
                continue
            grouped[card.effective_state(as_of)].append(card)
        return grouped

    def check_policy_domain(self, domain: str, as_of: date) -> AbstentionResponse:
        """Inspect Layer 2 policy for a domain with strict TTL enforcement."""
        grouped = self.get_decisions_for_domain(domain, as_of)
        active = grouped["ACTIVE"]
        stale = grouped["STALE"]
        superseded = grouped["SUPERSEDED"]

        if active:
            facts = [
                f"{c.card_id} (ACTIVE until {c.review_by.isoformat()}, owner {c.owner}): {c.chosen}"
                for c in active
            ]
            facts.extend(
                f"{c.card_id} explicitly rejected: {c.explicitly_rejected}"
                for c in active
                if c.explicitly_rejected
            )
            warnings = [
                f"Ignored superseded card {c.card_id} (superseded by {c.superseded_by})."
                for c in superseded
            ]
            return AbstentionResponse(
                status=ResolutionStatus.ALLOW,
                summary=f"Found {len(active)} active decision card(s) for '{domain}' as of {as_of.isoformat()}.",
                verified_facts=facts,
                warnings=warnings,
            )

        if stale:
            stale_ids = ", ".join(f"{c.card_id} (expired {c.review_by.isoformat()})" for c in stale)
            return AbstentionResponse(
                status=ResolutionStatus.FLAG_STALE,
                summary=f"Only expired Layer 2 decision card(s) exist for '{domain}': {stale_ids}.",
                verified_facts=[f"stale_card={c.card_id} (Review-by {c.review_by.isoformat()})" for c in stale],
                missing_inputs=[f"renewed Layer 2 decision card for '{domain}' (current as of {as_of.isoformat()})"],
                blocked_actions=[f"apply_policy_automatically({domain})"],
                escalations=[
                    self._route(
                        domain,
                        f"Decision card(s) {stale_ids} passed Review-by date ({as_of.isoformat()}).",
                        options=[
                            "One-click renew existing decision card with a new Review-by date",
                            "Supersede with a new 10-line decision card",
                        ],
                    )
                ],
            )

        return AbstentionResponse(
            status=ResolutionStatus.HALT_AND_ROUTE,
            summary=f"No Layer 2 decision cards exist for domain '{domain}'.",
            missing_inputs=[f"layer2 decision card for '{domain}'"],
            blocked_actions=[f"infer_policy({domain})"],
            escalations=[
                self._route(
                    domain,
                    f"Undocumented policy domain '{domain}'.",
                    options=[
                        "Handle as one-off human judgment (Rule of Three)",
                        "Create a new 10-line Layer 2 decision card if this is the 3rd+ occurrence",
                    ],
                )
            ],
        )

    # ------------------------------------------------------------------
    # Combined Write/Decision Workflow (Enforces Abstention Contract)
    # ------------------------------------------------------------------

    def evaluate_discount_quote(
        self,
        *,
        plan: str,
        billing_cycle: str,
        requested_discount_pct: float,
        arr_usd: float,
        as_of: date,
        custom_tier: bool = False,
    ) -> AbstentionResponse:
        """Evaluate whether an agent may auto-approve a pricing/discount quote.

        Demonstrates:
        - Layer 1 strict contract verification
        - Layer 2 active vs stale policy & explicitly rejected paths
        - Layer 3 exception threshold routing via OWNERS.md
        - Abstention Contract: any missing input or exception halts execution.
        """
        verified: list[str] = []
        missing: list[str] = []
        blocked: list[str] = []
        escalations: list[EscalationBrief] = []
        warnings: list[str] = []

        # 1. Layer 1 check (strict precedence)
        pricing = self.contracts.get("pricing")
        if not pricing:
            missing.append("layer1_contracts/pricing.json")
            blocked.append("approve_discount_quote")
            escalations.append(
                self._route("pricing_exceptions", "Layer 1 pricing contract is missing.")
            )
            return AbstentionResponse(
                status=ResolutionStatus.HALT_AND_ROUTE,
                summary="Halted: Layer 1 pricing contract missing.",
                verified_facts=verified,
                missing_inputs=missing,
                blocked_actions=blocked,
                escalations=escalations,
            )

        guardrails = pricing.get("guardrails", {})
        plans = pricing.get("plans", {})

        if plan not in plans:
            missing.append(f"layer1.pricing.plans.{plan}")
            blocked.append("approve_discount_quote")
            escalations.append(
                self._route("pricing_exceptions", f"Unknown plan '{plan}' not in Layer 1 pricing contract.")
            )
        else:
            verified.append(f"Layer 1 plan='{plan}' exists in pricing.json")

        max_auto_discount = guardrails.get("auto_approve_max_discount_pct")
        custom_min_arr = guardrails.get("custom_tier_min_arr_usd")
        monthly_lockin_allowed = guardrails.get("monthly_lock_in_discount_allowed")

        if max_auto_discount is None or custom_min_arr is None or monthly_lockin_allowed is None:
            missing.append("layer1.pricing.guardrails (complete guardrail set)")
            blocked.append("approve_discount_quote")
            escalations.append(
                self._route("pricing_exceptions", "Incomplete Layer 1 pricing guardrails.")
            )
        else:
            verified.append(
                f"Layer 1 guardrails: max_auto_discount={max_auto_discount}%, "
                f"custom_tier_min_arr=${custom_min_arr:,.0f}, "
                f"monthly_lock_in_allowed={monthly_lockin_allowed}"
            )

        # 2. Layer 2 check (TTL + explicitly rejected paths)
        policy = self.check_policy_domain("pricing_exceptions", as_of=as_of)
        verified.extend(policy.verified_facts)
        warnings.extend(policy.warnings)

        if policy.status != ResolutionStatus.ALLOW:
            missing.extend(policy.missing_inputs)
            blocked.append("approve_discount_quote")
            escalations.extend(policy.escalations)
            return AbstentionResponse(
                status=policy.status,
                summary=f"Halted: {policy.summary}",
                verified_facts=verified,
                missing_inputs=missing,
                blocked_actions=blocked,
                escalations=escalations,
                warnings=warnings,
            )

        if missing:
            return AbstentionResponse(
                status=ResolutionStatus.HALT_AND_ROUTE,
                summary="Halted due to missing Layer 1 inputs.",
                verified_facts=verified,
                missing_inputs=missing,
                blocked_actions=blocked,
                escalations=escalations,
                warnings=warnings,
            )

        # 3. Evaluate rules & Layer 3 exception thresholds
        if billing_cycle == "monthly_lock_in" and not monthly_lockin_allowed:
            blocked.append("approve_monthly_lock_in_discount")
            escalations.append(
                self._route(
                    "pricing_exceptions",
                    "Monthly lock-in discounts are explicitly rejected (Layer 1 & DEC-042).",
                    options=[
                        "Offer standard 15% annual prepay discount instead",
                        "Escalate to @priya if strategic exception is warranted",
                    ],
                )
            )

        if custom_tier and arr_usd < custom_min_arr:
            blocked.append("create_custom_tier_under_threshold")
            escalations.append(
                self._route(
                    "pricing_exceptions",
                    f"Custom tier requested at ${arr_usd:,.0f} ARR (below ${custom_min_arr:,.0f} minimum).",
                    options=[
                        "Place customer on standard self-serve tier",
                        "Request exception sign-off from @priya",
                    ],
                )
            )

        if requested_discount_pct > max_auto_discount:
            blocked.append(f"approve_discount_{requested_discount_pct:g}pct")
            escalations.append(
                self._route(
                    "pricing_exceptions",
                    f"Requested discount {requested_discount_pct:g}% exceeds auto-approve cap ({max_auto_discount}%).",
                    options=[
                        f"Counter with standard {max_auto_discount}% annual prepay discount",
                        "Prepare deal brief for @priya (backup: @devon)",
                    ],
                )
            )

        if arr_usd >= custom_min_arr and plan == "enterprise":
            blocked.append("auto_approve_enterprise_contract")
            escalations.append(
                self._route(
                    "enterprise_contracts",
                    f"Enterprise deal (${arr_usd:,.0f} ARR) requires human contract review.",
                    options=["Route quote & redlines to @devon (backup: @priya)"],
                )
            )

        if blocked:
            return AbstentionResponse(
                status=ResolutionStatus.HALT_AND_ROUTE,
                summary="Halted: quote crosses Layer 1/2 guardrails or Layer 3 exception thresholds.",
                verified_facts=verified,
                missing_inputs=missing,
                blocked_actions=blocked,
                escalations=escalations,
                warnings=warnings,
            )

        return AbstentionResponse(
            status=ResolutionStatus.ALLOW,
            summary=(
                f"Auto-approved: {plan} ({billing_cycle}) at {requested_discount_pct:g}% discount "
                f"(${arr_usd:,.0f} ARR)."
            ),
            verified_facts=verified,
            warnings=warnings,
        )
