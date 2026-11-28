"""SQLAlchemy models. Importing this package registers every table on `Base.metadata`."""

from app.models.applications import CreatorApplication
from app.models.base import STATUS_DRAFT, STATUS_PUBLISHED, STATUSES, Base, Entity
from app.models.content import (
    Article,
    ArticleAuthor,
    ArticleView,
    Author,
    Category,
    CreatorField,
    Tag,
)
from app.models.files import FileAttachment, StoredFile
from app.models.site import (
    CloudflareDailyStat,
    ContactMessage,
    Redirect,
    SiteEventDaily,
    SiteSetting,
)
from app.models.social import Comment, Follow, Notification, Report, WorkLike, WorkSave
from app.models.users import AuditLog, AuthSession, RefreshToken, User

__all__ = [
    "STATUSES",
    "STATUS_DRAFT",
    "STATUS_PUBLISHED",
    "Article",
    "ArticleAuthor",
    "ArticleView",
    "AuditLog",
    "AuthSession",
    "Author",
    "Base",
    "Category",
    "CloudflareDailyStat",
    "Comment",
    "ContactMessage",
    "CreatorApplication",
    "CreatorField",
    "Entity",
    "FileAttachment",
    "Follow",
    "Notification",
    "Redirect",
    "RefreshToken",
    "Report",
    "SiteEventDaily",
    "SiteSetting",
    "StoredFile",
    "Tag",
    "User",
    "WorkLike",
    "WorkSave",
]
