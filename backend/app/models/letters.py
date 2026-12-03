import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, UUIDPk


class LetterText(UUIDPk, Base):
    """A saved starting text for letters HR writes (3 Dec 2026). HR picks one to start from and can change anything.

    Never edited or deleted: a changed version is saved under a new name. The content holds markers such as {{name}}
    that are filled in per candidate, never a real candidate's details."""

    __tablename__ = "letter_texts"

    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    content: Mapped[dict] = mapped_column(JSONB, nullable=False)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class OfferLetterDraft(UUIDPk, Base):
    """The offer letter HR is writing for one new hire; saved as HR works so they can leave and come back."""

    __tablename__ = "offer_letter_drafts"

    employee_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("employees.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    content: Mapped[dict] = mapped_column(JSONB, nullable=False)
    # The starting text it began from, for the record. Not kept in step if HR then changes the letter.
    based_on_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("letter_texts.id", ondelete="SET NULL"))
    updated_by_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
