from datetime import datetime

from sqlalchemy import case, func, select, update

from app.core.pagination import Page, PageRequest
from app.models.applications import APPLICATION_PENDING, CreatorApplication
from app.models.users import ROLE_SUPERADMIN, AuditLog, AuthSession, RefreshToken, User
from app.repositories.base import SqlRepository


class AdminUserRepository(SqlRepository[User]):
    model = User

    def by_email(self, email: str) -> User | None:
        return self.get_by(email=email.strip().lower())

    def with_email_suffix(self, suffix: str) -> list[User]:
        pattern = "%" + suffix.replace("%", r"\%").replace("_", r"\_")
        query = select(User).where(User.email.like(pattern, escape="\\"))
        return list(self.session.scalars(query.order_by(User.email)))

    def list_all(self) -> list[User]:
        return list(self.session.scalars(select(User).order_by(User.email)))

    def count_all(self) -> int:
        return self.count()

    def count_active_superadmins(self) -> int:
        query = select(func.count()).where(User.role == ROLE_SUPERADMIN, User.is_active.is_(True))
        return self.session.scalar(query) or 0


class AuthSessionRepository(SqlRepository[AuthSession]):
    model = AuthSession

    def revoke_all_for_user(self, user_id: int, now: datetime) -> None:
        self.session.execute(
            update(AuthSession)
            .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )


class RefreshTokenRepository(SqlRepository[RefreshToken]):
    model = RefreshToken

    def by_hash(self, token_hash: str) -> RefreshToken | None:
        """Locks the row: two parallel refreshes with one token cannot both rotate it."""
        query = (
            select(RefreshToken)
            .where(RefreshToken.token_hash == token_hash)
            .with_for_update(of=RefreshToken)
        )
        return self.session.scalars(query).first()


class AuditLogRepository(SqlRepository[AuditLog]):
    model = AuditLog

    def recent(self, limit: int) -> list[AuditLog]:
        query = select(AuditLog).order_by(AuditLog.at.desc(), AuditLog.id.desc()).limit(limit)
        return list(self.session.scalars(query))


class CreatorApplicationRepository(SqlRepository[CreatorApplication]):
    model = CreatorApplication

    def search(self, status: str | None, page: PageRequest) -> Page[CreatorApplication]:
        query = select(CreatorApplication)
        if status is not None:
            query = query.where(CreatorApplication.status == status)
        # Waiting ones first, then the newest.
        waiting = case((CreatorApplication.status == APPLICATION_PENDING, 0), else_=1)
        order = (waiting, CreatorApplication.created_at.desc(), CreatorApplication.id.desc())
        return self.paginate(query.order_by(*order), page)

    def pending_for(self, email: str) -> CreatorApplication | None:
        return self.get_by(email=email, status=APPLICATION_PENDING)

    def count_from_since(self, email: str, since: datetime) -> int:
        query = select(func.count()).where(
            CreatorApplication.email == email, CreatorApplication.created_at >= since
        )
        return self.session.scalar(query) or 0
