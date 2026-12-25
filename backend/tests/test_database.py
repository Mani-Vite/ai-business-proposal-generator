import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier

from app.db import Database, MissingProposal, StaleRevision
from app.models import ChatMessage, Proposal, ProposalSection
from app.schemas import GeneratedProposal, Metadata, SaveRequest, Sections
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.db = Database(Path(directory) / "test.sqlite3")
        self.addCleanup(self.db.close)
        self.db.initialize()
        self.proposal_id = self.db.create(
            "Create a proposal for a bakery website.",
            GeneratedProposal(
                title="Bakery website",
                metadata=Metadata(),
                sections=Sections(
                    scope="Scope.",
                    solutions="Solutions.",
                    plan="Plan.",
                    milestones="Milestones.",
                    risks="Risks.",
                ),
            ),
        )["id"]

    def test_concurrent_autosaves_cannot_overwrite_the_winner(self):
        start = Barrier(2)

        def save(body):
            start.wait(timeout=3)
            try:
                self.db.save(
                    self.proposal_id, SaveRequest(revision=1, sections={"scope": body})
                )
            except StaleRevision:
                return False
            return True

        bodies = ["First revision.", "Second revision."]
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(save, bodies))
        self.assertEqual(results.count(True), 1)
        record = self.db.read(self.proposal_id)
        self.assertEqual(record["revision"], 2)
        self.assertEqual(record["sections"]["scope"], bodies[results.index(True)])

    def test_stale_chat_does_not_save_any_messages(self):
        self.db.save(self.proposal_id, SaveRequest(revision=1, title="New title"))
        with self.assertRaises(StaleRevision):
            self.db.record_exchange(self.proposal_id, 1, "Question", "Answer")
        with self.assertRaises(MissingProposal):
            self.db.record_exchange(999, 1, "Question", "Answer")
        self.assertEqual(
            self.db.read(self.proposal_id, history=True)["chat_messages"], []
        )

    def test_sqlite_enforces_foreign_keys_checks_and_cascades(self):
        for section in (
            ProposalSection(proposal_id=999, section_key="scope", body="Orphan."),
            ProposalSection(
                proposal_id=self.proposal_id,
                section_key="extra",
                body="Unknown section.",
            ),
        ):
            with self.assertRaises(IntegrityError), self.db.sessions.begin() as session:
                session.add(section)
        self.db.record_exchange(self.proposal_id, 1, "Question", "Answer")
        with self.db.sessions.begin() as session:
            session.delete(session.get(Proposal, self.proposal_id))
        with self.db.sessions.begin() as session:
            self.assertIsNone(session.scalar(select(ProposalSection.proposal_id)))
            self.assertIsNone(session.scalar(select(ChatMessage.id)))
