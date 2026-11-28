"""A creator's profile and works, and the moderation queue (spec 0004)."""

import uuid
from datetime import date
from typing import Literal

from pydantic import Field

from app.api.schemas.common import InputModel, OutputModel
from app.api.schemas.content import SLUG

Kind = Literal[
    "article", "prose", "poem", "prayer", "story", "testimony", "cartoon", "artwork", "hymn"
]
CreatorFieldName = Literal["writer", "poet", "storyteller", "musician", "illustrator", "witness"]


class CreatorOut(OutputModel):
    """The creator's own profile, private details included (only ever sent to the creator)."""

    slug: str
    name: str
    headline: str
    bio: str
    fields: list[str]
    is_trusted: bool
    # The kinds the upload buttons offer (from the fields; staff: every kind).
    allowed_kinds: list[str]
    email: str
    full_name: str
    pastor_name: str
    birth_date: date | None
    city: str
    special_data_consent: bool


class CreatorUpdate(InputModel):
    """The writer sign-up form (design 3)."""

    fields: list[CreatorFieldName] = Field(min_length=1, max_length=6)
    # "Bilgilerimin dogrulugundan sorumlu oldugumu onayliyorum" must be ticked.
    accuracy_confirmed: bool
    display_name: str | None = Field(default=None, max_length=200)
    full_name: str | None = Field(default=None, max_length=200)
    headline: str | None = Field(default=None, max_length=200)
    bio: str | None = Field(default=None, max_length=5000)
    pastor_name: str | None = Field(default=None, max_length=200)
    # Explicit consent to process the pastor's name (KVKK art. 6); required with a pastor name.
    special_data_consent: bool = False
    birth_date: date | None = None
    city: str | None = Field(default=None, max_length=100)


class WorkIn(InputModel):
    kind: Kind
    title: str = Field(min_length=1, max_length=300)
    summary: str = Field(default="", max_length=500)
    body_html: str = Field(default="", max_length=500_000)
    lyrics_html: str = Field(default="", max_length=100_000)
    external_url: str = Field(default="", max_length=500)
    category: str | None = Field(default=None, max_length=200, pattern=SLUG)
    cover_file_id: uuid.UUID | None = None
    audio_file_id: uuid.UUID | None = None


class WorkUpdate(InputModel):
    """Only the fields sent are changed; send null to clear the topic, cover or audio."""

    kind: Kind | None = None
    title: str | None = Field(default=None, min_length=1, max_length=300)
    summary: str | None = Field(default=None, max_length=500)
    body_html: str | None = Field(default=None, max_length=500_000)
    lyrics_html: str | None = Field(default=None, max_length=100_000)
    external_url: str | None = Field(default=None, max_length=500)
    category: str | None = Field(default=None, max_length=200, pattern=SLUG)
    cover_file_id: uuid.UUID | None = None
    audio_file_id: uuid.UUID | None = None


class SubmitIn(InputModel):
    # The uploader declares the work is their own (or they hold the rights to share it).
    rights_declared: bool


class CreatorMarkIn(InputModel):
    is_trusted: bool | None = None
    is_featured: bool | None = None


class CreatorMarkOut(OutputModel):
    slug: str
    name: str
    is_trusted: bool
    is_featured: bool


class RejectIn(InputModel):
    note: str = Field(min_length=1, max_length=1000)
