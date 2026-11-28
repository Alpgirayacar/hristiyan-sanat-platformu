"""Creator applications (spec 0008)."""

from datetime import date, datetime

from pydantic import EmailStr, Field

from app.api.schemas.common import InputModel, OutputModel
from app.api.schemas.works import CreatorFieldName


class ApplicationIn(InputModel):
    """The sign-up form the site sends (no account behind it)."""

    email: EmailStr
    display_name: str = Field(min_length=1, max_length=200)
    fields: list[CreatorFieldName] = Field(min_length=1, max_length=6)
    accuracy_confirmed: bool
    full_name: str = Field(default="", max_length=200)
    bio: str = Field(default="", max_length=5000)
    pastor_name: str = Field(default="", max_length=200)
    special_data_consent: bool = False
    birth_date: date | None = None
    city: str = Field(default="", max_length=100)
    captcha_token: str = Field(default="", max_length=4096)
    # The visitor's address as the site saw it, only for the captcha check; never stored.
    remote_ip: str | None = Field(default=None, max_length=45)


class ApplicationOut(OutputModel):
    """Everything on the form, private details included: only ever sent to admins."""

    id: int
    email: str
    display_name: str
    full_name: str
    fields: list[str]
    bio: str
    pastor_name: str
    special_data_consent_at: datetime | None
    birth_date: date | None
    city: str
    status: str
    review_note: str
    created_at: datetime
    decided_at: datetime | None


class ApplicationRejectIn(InputModel):
    note: str = Field(default="", max_length=1000)
