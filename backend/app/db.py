import sys
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import URL, create_engine, event, insert, inspect, literal, select, union_all, update
from sqlalchemy.orm import Session, selectinload, sessionmaker

from .models import Base, ChatMessage, Proposal, ProposalSection
from .schemas import GeneratedProposal, SaveRequest, SECTION_HEADINGS


class MissingProposal(Exception):
    pass


class StaleRevision(Exception):
    pass


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds")


def column_values(record: Base) -> dict:
    return {column.key: getattr(record, column.key) for column in inspect(record).mapper.column_attrs}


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
        query = select(
            Proposal.id, Proposal.title, Proposal.client_name,
            Proposal.budget, Proposal.timeline, Proposal.updated_at,
        ).order_by(Proposal.updated_at.desc(), Proposal.id.desc()).limit(limit)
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
            sections=[ProposalSection(section_key=key, body=body) for key, body in proposal.sections],
        )
        with self.sessions.begin() as session:
            session.add(record)
            session.flush()
            return {"id": record.id, "revision": record.revision}

    @staticmethod
    def raise_write_conflict(session: Session, proposal_id: int):
        if session.scalar(select(Proposal.id).where(Proposal.id == proposal_id)) is None:
            raise MissingProposal
        raise StaleRevision

    def read(self, proposal_id: int, revision: int | None = None, *, history: bool = False) -> dict:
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
            sections = {section.section_key: section.body for section in record.sections}
            proposal["sections"] = {key: sections[key] for key in SECTION_HEADINGS}
            if history:
                proposal["chat_messages"] = [column_values(row) for row in record.chat_messages]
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
            return {"id": proposal_id, "revision": new_revision, "updated_at": timestamp}

    def record_exchange(self, proposal_id: int, revision: int, message: str, reply: str) -> list[dict]:
        timestamp = utc_now()
        # Insert both messages only if the revision still matches, without modifying the proposal.
        rows = union_all(
            select(Proposal.id, literal("user"), literal(message), literal(timestamp))
            .where(Proposal.id == proposal_id, Proposal.revision == revision),
            select(Proposal.id, literal("assistant"), literal(reply), literal(timestamp))
            .where(Proposal.id == proposal_id, Proposal.revision == revision),
        )
        query = insert(ChatMessage).from_select(
            ["proposal_id", "role", "content", "created_at"], rows,
        ).returning(ChatMessage)
        with self.sessions.begin() as session:
            messages = session.scalars(query).all()
            if not messages:
                self.raise_write_conflict(session, proposal_id)
            return [column_values(row) for row in sorted(messages, key=lambda row: row.id)]
