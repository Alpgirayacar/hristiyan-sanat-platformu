"""Creator applications (spec 0008).

Rules:
  Anyone may apply from the site (captcha-checked, a few per address a day). The form's rules are
  the panel profile's (`check_signup_rules`). An address that already has an account, or an
  application still waiting, cannot apply again.
  Only a waiting application is decided. Approving opens an active creator account for the address
  and its creator profile from the form, in one transaction; the person then signs in with Google
  (or Apple) using that address. Rejecting keeps the application with the reviewer's note.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from app.core.clock import Clock
from app.core.errors import ConflictError, NotFoundError, RuleViolationError, TooManyRequestsError
from app.core.pagination import Page, PageRequest
from app.integrations.captcha import CaptchaVerifier
from app.models.applications import (
    APPLICATION_APPROVED,
    APPLICATION_PENDING,
    APPLICATION_REJECTED,
    APPLICATION_STATUSES,
    CreatorApplication,
)
from app.models.content import REVIEW_NOTE_MAX_LENGTH, Author, CreatorField
from app.models.users import ROLE_CREATOR, User
from app.repositories.unit_of_work import UnitOfWork
from app.service.auth import Caller
from app.service.text import SlugGenerator
from app.service.works import ProfileInput, check_signup_rules

APPLICATIONS_PER_ADDRESS_PER_DAY = 3


@dataclass(frozen=True)
class ApplicationInput:
    email: str
    display_name: str
    fields: list[str]
    accuracy_confirmed: bool
    full_name: str = ""
    bio: str = ""
    pastor_name: str = ""
    special_data_consent: bool = False
    birth_date: date | None = None
    city: str = ""
    captcha_token: str = ""


class CreatorApplicationService:
    def __init__(
        self, uow: UnitOfWork, captcha: CaptchaVerifier, slugs: SlugGenerator, clock: Clock
    ) -> None:
        self._uow = uow
        self._captcha = captcha
        self._slugs = slugs
        self._clock = clock

    def submit(self, data: ApplicationInput, remote_ip: str | None) -> CreatorApplication:
        if not self._captcha.verify(data.captcha_token, remote_ip):
            raise RuleViolationError("captcha_failed")
        now = self._clock.now()
        fields = check_signup_rules(
            ProfileInput(
                fields=data.fields,
                accuracy_confirmed=data.accuracy_confirmed,
                display_name=data.display_name,
                pastor_name=data.pastor_name,
                special_data_consent=data.special_data_consent,
                birth_date=data.birth_date,
            ),
            now.date(),
        )
        email = data.email.strip().lower()
        repository = self._uow.creator_applications
        if repository.count_from_since(email, now - timedelta(days=1)) >= (
            APPLICATIONS_PER_ADDRESS_PER_DAY
        ):
            raise TooManyRequestsError("too_many_applications")
        if self._uow.users.by_email(email) is not None:
            raise ConflictError("account_exists", "an account with this address exists")
        if repository.pending_for(email) is not None:
            raise ConflictError("application_pending", "an application is already waiting")
        pastor_name = data.pastor_name.strip()[:200]
        application = repository.add(
            CreatorApplication(
                email=email,
                display_name=data.display_name.strip()[:200],
                full_name=data.full_name.strip()[:200],
                fields=fields,
                bio=data.bio.strip(),
                pastor_name=pastor_name,
                special_data_consent_at=now if pastor_name else None,
                birth_date=data.birth_date,
                city=data.city.strip()[:100],
                accuracy_confirmed_at=now,
            )
        )
        self._uow.commit()
        return application

    def search(self, status: str | None, page: PageRequest) -> Page[CreatorApplication]:
        if status is not None and status not in APPLICATION_STATUSES:
            raise RuleViolationError("status_invalid")
        return self._uow.creator_applications.search(status, page)

    def get(self, application_id: int) -> CreatorApplication:
        found = self._uow.creator_applications.get(application_id)
        if found is None:
            raise NotFoundError("application", application_id)
        return found

    def approve(self, actor: Caller, application_id: int) -> CreatorApplication:
        application = self._waiting(application_id)
        if self._uow.users.by_email(application.email) is not None:
            raise ConflictError("account_exists", "an account with this address exists")
        user = self._uow.users.add(
            User(
                email=application.email,
                name=application.full_name or application.display_name,
                role=ROLE_CREATOR,
            )
        )
        authors = self._uow.authors
        author = authors.add(
            Author(
                name=application.display_name,
                slug=self._slugs.unique(application.display_name, authors.slug_taken, "creator"),
                user_id=user.id,
                bio=application.bio,
                pastor_name=application.pastor_name,
                special_data_consent_at=application.special_data_consent_at,
                birth_date=application.birth_date,
                city=application.city,
            )
        )
        author.field_links = [
            CreatorField(author_id=author.id, field=f) for f in application.fields
        ]
        application.user_id = user.id
        self._decide(actor, application, APPLICATION_APPROVED, "")
        return application

    def reject(self, actor: Caller, application_id: int, note: str) -> CreatorApplication:
        application = self._waiting(application_id)
        self._decide(actor, application, APPLICATION_REJECTED, note.strip())
        return application

    def _waiting(self, application_id: int) -> CreatorApplication:
        application = self.get(application_id)
        if application.status != APPLICATION_PENDING:
            raise RuleViolationError("application_decided")
        return application

    def _decide(
        self, actor: Caller, application: CreatorApplication, status: str, note: str
    ) -> None:
        application.status = status
        application.review_note = note[:REVIEW_NOTE_MAX_LENGTH]
        application.decided_at = self._clock.now()
        application.decided_by_user_id = actor.user_id
        self._uow.commit()
