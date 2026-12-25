from sqlalchemy import JSON, CheckConstraint, ForeignKey, Index, Text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from .schemas import SECTION_HEADINGS


class Base(DeclarativeBase):
    pass


class Proposal(Base):
    __tablename__ = "proposals"

    id: Mapped[int] = mapped_column(primary_key=True)
    source_prompt: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    client_name: Mapped[str | None] = mapped_column(Text)
    industry: Mapped[str | None] = mapped_column(Text)
    problem: Mapped[str | None] = mapped_column(Text)
    goals: Mapped[str | None] = mapped_column(Text)
    budget: Mapped[str | None] = mapped_column(Text)
    timeline: Mapped[str | None] = mapped_column(Text)
    revision: Mapped[int] = mapped_column(default=1, server_default="1")
    created_at: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[str] = mapped_column(Text)

    sections: Mapped[list["ProposalSection"]] = relationship(
        back_populates="proposal",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    chat_messages: Mapped[list["ChatMessage"]] = relationship(
        back_populates="proposal",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by=lambda: (ChatMessage.created_at, ChatMessage.id),
    )

    __table_args__ = (
        CheckConstraint(func.length(func.trim(source_prompt)) > 0),
        CheckConstraint(func.length(func.trim(title)) > 0),
        CheckConstraint(revision >= 1),
        Index("proposals_recent", updated_at.desc(), id.desc()),
    )


class ProposalSection(Base):
    __tablename__ = "proposal_sections"

    proposal_id: Mapped[int] = mapped_column(
        ForeignKey("proposals.id", ondelete="CASCADE"), primary_key=True
    )
    section_key: Mapped[str] = mapped_column(Text, primary_key=True)
    body: Mapped[str] = mapped_column(Text)

    proposal: Mapped[Proposal] = relationship(back_populates="sections")

    __table_args__ = (CheckConstraint(section_key.in_(tuple(SECTION_HEADINGS))),)


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    proposal_id: Mapped[int] = mapped_column(
        ForeignKey("proposals.id", ondelete="CASCADE")
    )
    role: Mapped[str] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(Text)

    proposal: Mapped[Proposal] = relationship(back_populates="chat_messages")

    __table_args__ = (
        CheckConstraint(role.in_(("user", "assistant"))),
        CheckConstraint(func.length(func.trim(content)) > 0),
        Index("chat_messages_history", proposal_id, created_at, id),
    )


class ProposalVersion(Base):
    __tablename__ = "proposal_versions"

    id: Mapped[int] = mapped_column(primary_key=True)
    proposal_id: Mapped[int] = mapped_column(
        ForeignKey("proposals.id", ondelete="CASCADE")
    )
    name: Mapped[str] = mapped_column(Text)
    source_revision: Mapped[int]
    created_at: Mapped[str] = mapped_column(Text)
    snapshot: Mapped[dict] = mapped_column(JSON)

    __table_args__ = (
        Index("proposal_versions_history", proposal_id, created_at.desc(), id.desc()),
    )
