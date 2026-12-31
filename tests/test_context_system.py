"""Automated unit and integration tests covering all 8 required evaluation scenarios."""

from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from context_system import (
    AuthorityLevel,
    ContextAssembler,
    ContextBudget,
    FeedbackLabel,
    KnowledgeRecord,
    KnowledgeStore,
    RecordStatus,
    RecordType,
)
from context_system.cli import load_store_from_dataset

DATASET_DIR = REPO_ROOT / "fixtures" / "demo_dataset"


class TestContextSystemScenarios(unittest.TestCase):
    def setUp(self) -> None:
        self.store = load_store_from_dataset(DATASET_DIR)
        self.assembler = ContextAssembler(self.store)

    # ------------------------------------------------------------------
    # Test 1: Relevant retrieval
    # ------------------------------------------------------------------
    def test_01_relevant_retrieval_current_policy(self) -> None:
        ctx = self.assembler.assemble(
            "What is the currently applicable policy?",
            as_of=date(2026, 12, 29),
        )
        rec_ids = [r.record_id for r in ctx.relevant_records]
        src_ids = [e.source_id for e in ctx.supporting_evidence]

        self.assertTrue(ctx.sufficient_evidence)
        self.assertIn("REC-POL-V3", rec_ids)
        self.assertIn("SRC-POL-003", src_ids)
        self.assertNotIn("REC-POL-V1", rec_ids)
        self.assertNotIn("REC-POL-V2", rec_ids)
        self.assertNotIn("REC-DOC-ESPRESSO", rec_ids)
        # Current approved policy must rank first ahead of informal meeting note.
        self.assertEqual(rec_ids[0], "REC-POL-V3")

    # ------------------------------------------------------------------
    # Test 2: Historical reconstruction
    # ------------------------------------------------------------------
    def test_02_historical_reconstruction(self) -> None:
        ctx = self.assembler.assemble(
            "What policy applied on 2024-11-15?",
            as_of=date(2024, 11, 15),
        )
        rec_ids = [r.record_id for r in ctx.relevant_records]
        src_ids = [e.source_id for e in ctx.supporting_evidence]

        self.assertTrue(ctx.sufficient_evidence)
        self.assertIn("REC-POL-V2", rec_ids)
        self.assertIn("SRC-POL-002", src_ids)
        # Must NOT substitute today's policy (effective 2025-06-01) or outdated v1.0 (ended 2023-12-31).
        self.assertNotIn("REC-POL-V3", rec_ids)
        self.assertNotIn("REC-POL-V1", rec_ids)
        # Must preserve historical context noting later supersession.
        self.assertTrue(
            any("REC-POL-V2" in tc and "REC-POL-V3" in tc for tc in ctx.temporal_constraints)
        )

    # ------------------------------------------------------------------
    # Test 3: Contradictory information
    # ------------------------------------------------------------------
    def test_03_contradictory_information(self) -> None:
        ctx = self.assembler.assemble(
            "What do the available sources say about the disputed equipment stipend policy?",
            as_of=date(2026, 12, 29),
        )
        rec_ids = [r.record_id for r in ctx.relevant_records]
        self.assertIn("REC-POL-V3", rec_ids)
        self.assertIn("REC-MTG-CONFLICT", rec_ids)
        self.assertGreaterEqual(len(ctx.disagreements), 1)

        conflict = ctx.disagreements[0]
        self.assertEqual(set(conflict.record_ids), {"REC-POL-V3", "REC-MTG-CONFLICT"})
        self.assertIn("authoritative", conflict.authority_comparison)
        self.assertIn("informal", conflict.authority_comparison)
        self.assertTrue(len(conflict.resolution_needed) > 0)
        # Approved policy still ranks above newer informal meeting note.
        self.assertLess(rec_ids.index("REC-POL-V3"), rec_ids.index("REC-MTG-CONFLICT"))

    # ------------------------------------------------------------------
    # Test 4: Insufficient evidence
    # ------------------------------------------------------------------
    def test_04_insufficient_evidence(self) -> None:
        ctx = self.assembler.assemble(
            "What is our international relocation visa sponsorship policy?",
            as_of=date(2026, 12, 29),
        )
        self.assertFalse(ctx.sufficient_evidence)
        self.assertEqual(ctx.relevant_records, [])
        self.assertTrue(len(ctx.missing_information) > 0)
        self.assertTrue(any("Insufficient evidence" in u for u in ctx.uncertainty_notes))

    # ------------------------------------------------------------------
    # Test 5: Relevance and noise
    # ------------------------------------------------------------------
    def test_05_relevance_and_noise(self) -> None:
        ctx = self.assembler.assemble(
            "What did the Q3 expense audit observe about late receipt compliance?",
            as_of=date(2026, 12, 29),
        )
        rec_ids = [r.record_id for r in ctx.relevant_records]
        self.assertIn("REC-OBS-AUDIT", rec_ids)
        self.assertNotIn("REC-DOC-ESPRESSO", rec_ids)

        # Selection audit must explain why unrelated espresso guide was excluded.
        espresso_audit = [a for a in ctx.selection_audit if a.record_id == "REC-DOC-ESPRESSO"]
        self.assertEqual(len(espresso_audit), 1)
        self.assertFalse(espresso_audit[0].included)
        self.assertIn("Below relevance threshold", espresso_audit[0].reason)

        # Provisional observation must trigger explicit uncertainty note.
        self.assertTrue(any("REC-OBS-AUDIT" in u and "provisional" in u for u in ctx.uncertainty_notes))

    # ------------------------------------------------------------------
    # Test 6: Provenance
    # ------------------------------------------------------------------
    def test_06_provenance_integrity(self) -> None:
        ctx = self.assembler.assemble(
            "What is the home-office equipment stipend and retention hypothesis?",
            as_of=date(2026, 12, 29),
        )
        evidence_ids = {e.source_id for e in ctx.supporting_evidence}
        for rec in ctx.relevant_records:
            self.assertTrue(len(rec.source_refs) > 0, f"{rec.record_id} missing source_refs")
            for ref in rec.source_refs:
                self.assertIn(ref, self.store.sources)
                self.assertIn(ref, evidence_ids)

        # Attempting to register a record with an unknown source must fail.
        with self.assertRaises(ValueError):
            self.store.add_record(
                KnowledgeRecord(
                    record_id="REC-BAD-PROVENANCE",
                    content="Unsupported claim.",
                    record_type=RecordType.FACT,
                    source_refs=["SRC-DOES-NOT-EXIST"],
                    observed_date=date(2026, 12, 1),
                    status=RecordStatus.ACTIVE,
                )
            )

        # Attempting to register an active fact without any source_refs must fail.
        with self.assertRaises(ValueError):
            self.store.add_record(
                KnowledgeRecord(
                    record_id="REC-UNGROUNDED-FACT",
                    content="Claim with zero evidence.",
                    record_type=RecordType.FACT,
                    source_refs=[],
                    observed_date=date(2026, 12, 1),
                    status=RecordStatus.ACTIVE,
                )
            )

    # ------------------------------------------------------------------
    # Test 7: Context budget
    # ------------------------------------------------------------------
    def test_07_context_budget_and_inspectable_exclusions(self) -> None:
        tight_budget = ContextBudget(max_records=2, max_chars=900)
        ctx = self.assembler.assemble(
            "What is the home-office equipment stipend policy, audit, and retention hypothesis?",
            as_of=date(2026, 12, 29),
            budget=tight_budget,
        )
        self.assertLessEqual(len(ctx.relevant_records), tight_budget.max_records)
        self.assertLessEqual(ctx.budget_usage["records_used"], tight_budget.max_records)
        # Prioritize authoritative policy and preserve its contradiction companion!
        rec_ids = [r.record_id for r in ctx.relevant_records]
        self.assertIn("REC-POL-V3", rec_ids)
        self.assertIn("REC-MTG-CONFLICT", rec_ids)
        self.assertGreaterEqual(len(ctx.disagreements), 1)
        # Budget exclusions must be inspectable in selection_audit.
        budget_excluded = [
            a for a in ctx.selection_audit if not a.included and "context budget" in a.reason
        ]
        self.assertGreaterEqual(len(budget_excluded), 1)

    # ------------------------------------------------------------------
    # Test 8: Feedback and revision
    # ------------------------------------------------------------------
    def test_08_feedback_and_validated_revision(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            store = load_store_from_dataset(DATASET_DIR, storage_dir=Path(tmpdir))
            original_source_hash = store.sources["SRC-POL-003"].content_sha256
            original_record_count = len(store.records)

            fb = store.record_feedback(
                query="Are part-time contractors eligible for the equipment stipend?",
                as_of=date(2026, 12, 29),
                labels=[FeedbackLabel.INCOMPLETE],
                notes="Need ratified contractor eligibility addendum once approved.",
                context_record_ids=["REC-QST-CONTRACTOR"],
            )
            # Feedback must NOT mutate sources or retained records automatically.
            self.assertEqual(len(store.records), original_record_count)
            self.assertEqual(store.sources["SRC-POL-003"].content_sha256, original_source_hash)
            self.assertTrue((Path(tmpdir) / "feedback.jsonl").exists())

            # Proposing a revision stages it without mutating active knowledge yet.
            proposed = KnowledgeRecord(
                record_id="REC-POL-V3-ADDENDUM",
                content="Clarification: Policy v3.0 applies to full-time employees only; contractors are excluded pending Legal review.",
                record_type=RecordType.DECISION,
                source_refs=["SRC-POL-003", "SRC-QST-007"],
                observed_date=date(2026, 12, 29),
                valid_from=date(2026, 12, 29),
                status=RecordStatus.ACTIVE,
                tags=["contractor", "eligibility", "stipend", "policy"],
            )
            prop = store.propose_revision(
                feedback_id=fb.feedback_id,
                proposed_record=proposed,
                rationale="Explicitly document current scope boundary from Policy v3.0.",
            )
            self.assertEqual(prop.status, "pending")
            self.assertNotIn("REC-POL-V3-ADDENDUM", store.records)

            # Explicit human validation applies the change while preserving original sources.
            store.validate_and_apply_revision(prop.proposal_id, reviewer="@people-ops-lead", approve=True)
            self.assertEqual(prop.status, "approved")
            self.assertIn("REC-POL-V3-ADDENDUM", store.records)
            self.assertEqual(store.sources["SRC-POL-003"].content_sha256, original_source_hash)

    # ------------------------------------------------------------------
    # Additional unit invariants: Immutability & Hypothesis Distinction
    # ------------------------------------------------------------------
    def test_09_source_immutability_and_hypothesis_distinction(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            p = Path(tmpdir) / "note.md"
            p.write_text("---\nsource_id: SRC-TEST\ntitle: Original\n---\nBody v1\n", encoding="utf-8")
            store = KnowledgeStore()
            store.ingest_file(p)
            # Re-ingesting identical content is idempotent.
            store.ingest_file(p)
            # Modifying content with same source_id must fail instead of silently overwriting.
            p.write_text("---\nsource_id: SRC-TEST\ntitle: Original\n---\nBody v2\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                store.ingest_file(p)

        # Hypothesis must rank #1 for its specific research question and be marked non-verified.
        ctx = self.assembler.assemble(
            "Does the ergonomic stipend reduce remote engineer attrition?",
            as_of=date(2026, 12, 29),
        )
        self.assertEqual(ctx.relevant_records[0].record_id, "REC-RES-HYP")
        self.assertTrue(any("hypothesis" in u.lower() for u in ctx.uncertainty_notes))


if __name__ == "__main__":
    unittest.main(verbosity=2)
