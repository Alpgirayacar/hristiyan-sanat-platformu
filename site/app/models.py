"""What the site reads from the backend, parsed and checked (unknown fields are ignored)."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict


class ApiModel(BaseModel):
    model_config = ConfigDict(extra="ignore", frozen=True)


class MediaFile(ApiModel):
    kind: str
    content_type: str
    size_bytes: int
    original_name: str
    width: int | None = None
    height: int | None = None
    duration_seconds: int | None = None
    url: str


class Attachment(ApiModel):
    title: str
    position: int
    file: MediaFile


class Category(ApiModel):
    name: str
    slug: str
    description: str = ""


class Tag(ApiModel):
    name: str
    slug: str


class Author(ApiModel):
    name: str
    slug: str
    title: str = ""
    bio: str = ""
    avatar: MediaFile | None = None


class ArticleItem(ApiModel):
    title: str
    slug: str
    summary: str = ""
    status: str
    # The work's form: poem, hymn, prayer, article... (docs/product-plan.md).
    kind: str = "article"
    published_at: datetime | None = None
    view_count: int = 0
    like_count: int = 0
    category: Category | None = None
    tags: list[Tag] = []
    authors: list[Author] = []
    cover: MediaFile | None = None
    audio: MediaFile | None = None
    # Clean HTML from the backend: a poem's first stanza or a text's first paragraph.
    preview_html: str = ""
    updated_at: datetime | None = None


class ArticleDetail(ArticleItem):
    # Already cleaned by the backend with an allow-list HTML sanitizer.
    body_html: str = ""
    seo_title: str = ""
    seo_description: str = ""
    documents: list[Attachment] = []
    # A hymn's lyrics, cleaned by the backend like the body.
    lyrics_html: str = ""
    # An https link only (checked by the backend and the database), e.g. the hymn's video.
    external_url: str = ""


class ArticlePage(ApiModel):
    items: list[ArticleItem]
    total: int
    limit: int
    offset: int


class Redirect(ApiModel):
    target_path: str
    status_code: int


class AnalyticsEvent(ApiModel):
    """One aggregated row for POST /api/v1/analytics/events."""

    day: date
    kind: str
    name: str
    device: str
    source: str
    count: int
    visits: int


class DevAccount(ApiModel):
    """A demo account the local sign-in buttons offer."""

    email: str
    name: str
    role: str


class TokenPair(ApiModel):
    access_token: str
    refresh_token: str


class Me(ApiModel):
    email: str
    name: str
    role: str


class Discover(ApiModel):
    """The home page's picks: the week's most liked work, creator and image."""

    favorite: ArticleItem | None = None
    top_creator: Author | None = None
    top_image: ArticleItem | None = None


class WorkState(ApiModel):
    """What the signed-in member did on one work."""

    liked: bool
    saved: bool
    like_count: int
    # Slugs of the work's creators the member follows.
    following: list[str] = []
