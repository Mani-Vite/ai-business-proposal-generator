import sys
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import (
    URL,
    create_engine,
    event,
    insert,
    inspect,
    literal,
    select,
    union_all,
    update,
)
from sqlalchemy.orm import Session, selectinload, sessionmaker

from .models import Base, ChatMessage, Proposal, ProposalSection, ProposalVersion
from .schemas import SECTION_HEADINGS, GeneratedProposal, Metadata, SaveRequest


class MissingProposal(Exception):
    pass


class StaleRevision(Exception):
    pass


class MissingVersion(Exception):
    pass


VERSION_FIELDS = ("title", *Metadata.model_fields)


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds")


def column_values(record: Base) -> dict:
    return {
        column.key: getattr(record, column.key)
        for column in inspect(record).mapper.column_attrs
    }


def configure_sqlite(connection, _record):
    # SQLite requires this connection setting to enforce mapped foreign keys.
    if hasattr(connection, "autocommit"):
        previous_autocommit = connection.autocommit
        connection.autocommit = True
    else:
        # Python 3.11 needs SQLAlchemy to initiate read transactions explicitly.
        connection.isolation_level = None

    cursor = connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()
        if hasattr(connection, "autocommit"):
            connection.autocommit = previous_autocommit


def begin_legacy_sqlite_transaction(connection):
    connection.exec_driver_sql("BEGIN")


class Database:
    def __init__(self, path: Path):
        self.path = path
        modern_sqlite = sys.version_info >= (3, 12)
        self.engine = create_engine(
            URL.create("sqlite+pysqlite", database=str(path)),
            connect_args={"autocommit": False} if modern_sqlite else {},
        )
        event.listen(self.engine, "connect", configure_sqlite)
        if not modern_sqlite:
            event.listen(self.engine, "begin", begin_legacy_sqlite_transaction)
        self.sessions = sessionmaker(self.engine)

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        Base.metadata.create_all(self.engine)

    def close(self):
        self.engine.dispose()

    def recent(self, limit: int | None) -> list[dict]:
        query = (
            select(
                Proposal.id,
                Proposal.title,
                Proposal.client_name,
                Proposal.budget,
                Proposal.timeline,
                Proposal.updated_at,
            )
            .order_by(Proposal.updated_at.desc(), Proposal.id.desc())
            .limit(limit)
        )
        with self.sessions.begin() as session:
            return [dict(row) for row in session.execute(query).mappings()]

    def create(self, prompt: str, proposal: GeneratedProposal) -> dict:
        timestamp = utc_now()
        record = Proposal(
            source_prompt=prompt,
            title=proposal.title,
            **proposal.metadata.model_dump(),
            created_at=timestamp,
            updated_at=timestamp,
            sections=[
                ProposalSection(section_key=key, body=body)
                for key, body in proposal.sections
            ],
        )
        with self.sessions.begin() as session:
            session.add(record)
            session.flush()
            return {"id": record.id, "revision": record.revision}

    @staticmethod
    def raise_write_conflict(session: Session, proposal_id: int):
        if (
            session.scalar(select(Proposal.id).where(Proposal.id == proposal_id))
            is None
        ):
            raise MissingProposal
        raise StaleRevision

    def read(
        self, proposal_id: int, revision: int | None = None, *, history: bool = False
    ) -> dict:
        eager_load = [selectinload(Proposal.sections)]
        if history:
            eager_load.append(selectinload(Proposal.chat_messages))
        with self.sessions.begin() as session:
            record = session.get(Proposal, proposal_id, options=eager_load)
            if record is None:
                raise MissingProposal
            if revision is not None and record.revision != revision:
                raise StaleRevision
            proposal = column_values(record)
            sections = {
                section.section_key: section.body for section in record.sections
            }
            proposal["sections"] = {key: sections[key] for key in SECTION_HEADINGS}
            if history:
                proposal["chat_messages"] = [
                    column_values(row) for row in record.chat_messages
                ]
            return proposal

    def save(self, proposal_id: int, request: SaveRequest) -> dict:
        changes = request.model_dump(exclude_unset=True)
        sections = changes.pop("sections", {})
        revision = changes.pop("revision")
        timestamp = utc_now()
        query = (
            update(Proposal)
            .where(Proposal.id == proposal_id, Proposal.revision == revision)
            .values(**changes, revision=Proposal.revision + 1, updated_at=timestamp)
            .returning(Proposal.revision)
        )
        with self.sessions.begin() as session:
            new_revision = session.scalar(query)
            if new_revision is None:
                self.raise_write_conflict(session, proposal_id)
            for key, body in sections.items():
                section = session.get(ProposalSection, (proposal_id, key))
                if section is None:
                    raise MissingProposal
                section.body = body
            return {
                "id": proposal_id,
                "revision": new_revision,
                "updated_at": timestamp,
            }

    @staticmethod
    def version_record(
        session: Session, proposal_id: int, version_id: int
    ) -> ProposalVersion:
        version = session.scalar(
            select(ProposalVersion).where(
                ProposalVersion.proposal_id == proposal_id,
                ProposalVersion.id == version_id,
            )
        )
        if version is None:
            raise MissingVersion
        return version

    @staticmethod
    def snapshot(proposal: Proposal) -> dict:
        return {
            **{key: getattr(proposal, key) for key in VERSION_FIELDS},
            "sections": {
                section.section_key: section.body for section in proposal.sections
            },
        }

    @staticmethod
    def lock_revision(session: Session, proposal_id: int, revision: int) -> Proposal:
        # Acquire SQLite's write lock before reading the snapshot and its sections.
        row = session.scalar(
            update(Proposal)
            .where(
                Proposal.id == proposal_id,
                Proposal.revision == revision,
            )
            .values(revision=Proposal.revision)
            .returning(Proposal)
        )
        if row is None:
            Database.raise_write_conflict(session, proposal_id)
        return row

    def versions(self, proposal_id: int) -> list[dict]:
        with self.sessions.begin() as session:
            if session.get(Proposal, proposal_id) is None:
                raise MissingProposal
            query = (
                select(
                    ProposalVersion.id,
                    ProposalVersion.name,
                    ProposalVersion.source_revision,
                    ProposalVersion.created_at,
                )
                .where(ProposalVersion.proposal_id == proposal_id)
                .order_by(
                    ProposalVersion.created_at.desc(),
                    ProposalVersion.id.desc(),
                )
            )
            return [dict(row) for row in session.execute(query).mappings()]

    def read_version(self, proposal_id: int, version_id: int) -> dict:
        with self.sessions.begin() as session:
            return column_values(self.version_record(session, proposal_id, version_id))

    def create_version(self, proposal_id: int, revision: int, name: str) -> dict:
        with self.sessions.begin() as session:
            proposal = self.lock_revision(session, proposal_id, revision)
            version = ProposalVersion(
                proposal_id=proposal_id,
                source_revision=revision,
                name=name,
                created_at=utc_now(),
                snapshot=self.snapshot(proposal),
            )
            session.add(version)
            session.flush()
            return {
                "id": version.id,
                "name": version.name,
                "created_at": version.created_at,
                "source_revision": revision,
            }

    def restore_version(self, proposal_id: int, version_id: int, revision: int) -> dict:
        with self.sessions.begin() as session:
            proposal = self.lock_revision(session, proposal_id, revision)
            selected = self.version_record(session, proposal_id, version_id)
            current = self.snapshot(proposal)
            restored = selected.snapshot
            if current != restored:
                timestamp = utc_now()
                session.add(
                    ProposalVersion(
                        proposal_id=proposal_id,
                        source_revision=revision,
                        name=f"Before restoring {selected.name}"[:80],
                        created_at=timestamp,
                        snapshot=current,
                    )
                )
                for key in VERSION_FIELDS:
                    setattr(proposal, key, restored[key])
                for section in proposal.sections:
                    section.body = restored["sections"][section.section_key]
                proposal.revision += 1
                proposal.updated_at = timestamp
            return {
                **self.snapshot(proposal),
                "id": proposal_id,
                "revision": proposal.revision,
                "updated_at": proposal.updated_at,
            }

    def record_exchange(
        self, proposal_id: int, revision: int, message: str, reply: str
    ) -> list[dict]:
        timestamp = utc_now()
        # Insert both messages only if the revision still matches, without modifying the proposal.
        rows = union_all(
            select(
                Proposal.id, literal("user"), literal(message), literal(timestamp)
            ).where(Proposal.id == proposal_id, Proposal.revision == revision),
            select(
                Proposal.id, literal("assistant"), literal(reply), literal(timestamp)
            ).where(Proposal.id == proposal_id, Proposal.revision == revision),
        )
        query = (
            insert(ChatMessage)
            .from_select(
                ["proposal_id", "role", "content", "created_at"],
                rows,
            )
            .returning(ChatMessage)
        )
        with self.sessions.begin() as session:
            messages = session.scalars(query).all()
            if not messages:
                self.raise_write_conflict(session, proposal_id)
            return [
                column_values(row) for row in sorted(messages, key=lambda row: row.id)
            ]
