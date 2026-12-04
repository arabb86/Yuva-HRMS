"""Letters HR writes in the HRMS (3 Dec 2026): the content format and the requests and answers around it.

A letter is a list of blocks: heading, paragraph, bullets or table. **Bold** works inside any text. The markers
{{name}}, {{role}}, {{joining_date}} and {{release_date}} are filled in per candidate when the letter is previewed
or released."""

import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator
from typing_extensions import Annotated

MAX_BLOCKS = 200
MAX_TEXT = 4000
MAX_ITEMS = 60
MAX_ITEM = 1000
MAX_ROWS = 80
MAX_COLS = 8
MAX_CELL = 400
MAX_TOTAL_CHARS = 60_000

# JSON in the database can't hold a NUL, and other control characters only break the PDF. Newline and tab stay.
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _clean(text: str) -> str:
    return _CONTROL.sub("", text)


class LetterBlock(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["heading", "paragraph", "bullets", "table"]
    text: str = Field(default="", max_length=MAX_TEXT)  # heading, paragraph
    items: list[Annotated[str, StringConstraints(max_length=MAX_ITEM)]] = Field(default_factory=list, max_length=MAX_ITEMS)  # bullets
    rows: list[list[Annotated[str, StringConstraints(max_length=MAX_CELL)]]] = Field(default_factory=list, max_length=MAX_ROWS)  # table
    header: bool = True  # table: the first row is a header row

    @field_validator("text")
    @classmethod
    def _text(cls, v: str) -> str:
        return _clean(v)

    @field_validator("items")
    @classmethod
    def _items(cls, v: list[str]) -> list[str]:
        return [_clean(i) for i in v]

    @model_validator(mode="after")
    def _shape(self) -> "LetterBlock":
        if self.type in ("heading", "paragraph") and (self.items or self.rows):
            raise ValueError("A heading or paragraph only has text.")
        if self.type == "bullets" and (self.text or self.rows):
            raise ValueError("Bullets only have items.")
        if self.type == "table":
            if self.text or self.items:
                raise ValueError("A table only has rows.")
            width = max((len(r) for r in self.rows), default=0)
            if width > MAX_COLS:
                raise ValueError(f"A table can have up to {MAX_COLS} columns.")
            self.rows = [[_clean(c) for c in r] + [""] * (width - len(r)) for r in self.rows]  # every row as wide as the widest
        return self

    def strings(self) -> list[str]:
        return [self.text, *self.items, *(c for r in self.rows for c in r)]


class LetterContent(BaseModel):
    model_config = ConfigDict(extra="forbid")

    blocks: list[LetterBlock] = Field(default_factory=list, max_length=MAX_BLOCKS)

    @model_validator(mode="after")
    def _size(self) -> "LetterContent":
        if sum(len(s) for b in self.blocks for s in b.strings()) > MAX_TOTAL_CHARS:
            raise ValueError("The letter is too long.")
        return self


class MarkerOut(BaseModel):
    key: str
    label: str
    value: str | None  # what it will be for this candidate; none when it isn't known yet


class DraftIn(BaseModel):
    content: LetterContent
    based_on_id: uuid.UUID | None = None


class DraftOut(BaseModel):
    content: LetterContent
    based_on_id: uuid.UUID | None
    based_on_name: str | None
    updated_at: datetime
    updated_by: str | None


class OfferLetterView(BaseModel):
    """What the letter editor opens with: the saved draft (if any) and the markers HR can use."""

    draft: DraftOut | None
    markers: list[MarkerOut]


class OfferLetterIn(BaseModel):
    content: LetterContent


class LetterTextIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=120)]
    content: LetterContent


class LetterTextOut(BaseModel):
    id: uuid.UUID
    name: str
    created_at: datetime
    created_by: str | None


class LetterTextFull(LetterTextOut):
    content: LetterContent
