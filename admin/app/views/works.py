"""A creator's area (their works, their profile, one form per kind) and the moderation queue.

The creator writes plain text (a poem keeps its line breaks); the panel turns it into simple HTML
(paragraphs and line breaks) and the backend cleans it with its allow-list like any other body.
Files are uploaded first (POST /files) and the work JSON carries the returned ids.
"""

import html
import re
from dataclasses import dataclass

from flask import Blueprint, redirect, render_template, request, url_for
from werkzeug.wrappers import Response

from app.backend import ApiError, BackendClient, Json
from app.session_store import ROLE_EDITOR
from app.views.common import FormReader, backend, flash_error, flash_notice, require_role

blueprint = Blueprint("works", __name__, url_prefix="/my")
moderation = Blueprint("moderation", __name__, url_prefix="/moderation")

KINDS = ("article", "prose", "poem", "prayer", "story", "testimony", "cartoon", "artwork", "hymn")
FIELDS = ("writer", "poet", "storyteller", "musician", "illustrator", "witness")
# What each kind's form asks for (the backend checks the same rules on submit).
AUDIO_KINDS = frozenset({"hymn", "prayer", "testimony"})
IMAGE_KINDS = frozenset({"cartoon", "artwork"})
TEXT_MAX_LENGTH = 100_000
_BLANK_LINES = re.compile(r"\n\s*\n")
_TAG = re.compile(r"<[^>]+>")


def text_to_html(text: str) -> str:
    """Plain text to paragraphs; single line breaks stay (verses)."""
    text = text.replace("\r\n", "\n").strip()[:TEXT_MAX_LENGTH]
    if not text:
        return ""
    paragraphs = [p.strip() for p in _BLANK_LINES.split(text) if p.strip()]
    return "".join(
        "<p>" + "<br>".join(html.escape(line) for line in p.split("\n")) + "</p>"
        for p in paragraphs
    )


def html_to_text(value: str) -> str:
    """The reverse of text_to_html, to fill the form again."""
    value = re.sub(r"<br\s*/?>", "\n", value)
    value = re.sub(r"</p>\s*<p[^>]*>", "\n\n", value)
    return html.unescape(_TAG.sub("", value)).strip()


@dataclass
class WorkForm:
    kind: str
    title: str = ""
    summary: str = ""
    body: str = ""
    lyrics: str = ""
    external_url: str = ""
    category: str = ""

    @classmethod
    def from_work(cls, work: Json) -> WorkForm:
        category = work.get("category") or {}
        return cls(
            kind=str(work["kind"]),
            title=str(work["title"]),
            summary=str(work.get("summary") or ""),
            body=html_to_text(str(work.get("body_html") or "")),
            lyrics=html_to_text(str(work.get("lyrics_html") or "")),
            external_url=str(work.get("external_url") or ""),
            category=str(category.get("slug") or ""),
        )

    @classmethod
    def from_form(cls, kind: str, form: FormReader) -> WorkForm:
        return cls(
            kind=kind,
            title=form.text("title"),
            summary=form.text("summary"),
            body=(request.form.get("body") or "").strip(),
            lyrics=(request.form.get("lyrics") or "").strip(),
            external_url=form.text("external_url"),
            category=form.text("category"),
        )

    def payload(self) -> Json:
        return {
            "kind": self.kind,
            "title": self.title,
            "summary": self.summary,
            "body_html": text_to_html(self.body),
            "lyrics_html": text_to_html(self.lyrics) if self.kind == "hymn" else "",
            "external_url": self.external_url if self.kind == "hymn" else "",
            "category": self.category or None,
        }


def _files(client: BackendClient, form: FormReader, kind: str) -> Json:
    """Upload the chosen files; keys left out mean "unchanged"."""
    changes: Json = {}
    cover = form.upload("cover")
    if cover is not None:
        changes["cover_file_id"] = str(client.files.upload("image", cover)["id"])
    audio = form.upload("audio") if kind in AUDIO_KINDS else None
    if audio is not None:
        changes["audio_file_id"] = str(client.files.upload("audio", audio)["id"])
    return changes


def _form_page(
    data: WorkForm, work: Json | None, error: str | None = None, status: int = 200
) -> tuple[str, int]:
    page = render_template(
        "works/form.html",
        data=data,
        work=work,
        error=error,
        topics=backend().categories.list(),
        audio_kinds=AUDIO_KINDS,
        image_kinds=IMAGE_KINDS,
    )
    return page, status


# --- the creator's area ---------------------------------------------------------------------


@blueprint.get("")
def mine() -> str | Response:
    client = backend()
    creator = client.works.creator()
    if not creator["fields"] and not creator["allowed_kinds"]:
        flash_notice("choose_fields")
        return redirect(url_for("works.profile"))
    return render_template("works/mine.html", creator=creator, page=client.works.mine())


@blueprint.get("/profile")
def profile() -> str:
    return render_template("works/profile.html", creator=backend().works.creator(), fields=FIELDS)


@blueprint.post("/profile")
def save_profile() -> tuple[str, int] | Response:
    form = FormReader()
    chosen = [field for field in form.values("fields") if field in FIELDS]
    body: Json = {
        "fields": chosen,
        "accuracy_confirmed": form.flag("accuracy_confirmed"),
        "display_name": form.text("display_name"),
        "full_name": form.text("full_name"),
        "bio": form.text("bio"),
        "pastor_name": form.text("pastor_name"),
        "special_data_consent": form.flag("special_data_consent"),
        "birth_date": form.optional("birth_date"),
        "city": form.text("city"),
    }
    try:
        backend().works.update_creator(body)
    except ApiError as exc:
        if not exc.shows_on_form:
            raise
        entered = {
            "name": body["display_name"],
            "fields": chosen,
            "full_name": body["full_name"],
            "bio": body["bio"],
            "pastor_name": body["pastor_name"],
            "special_data_consent": body["special_data_consent"],
            "birth_date": body["birth_date"],
            "city": body["city"],
        }
        creator = backend().works.creator() | entered
        page = render_template("works/profile.html", creator=creator, fields=FIELDS, error=exc.code)
        return page, 422
    flash_notice("saved")
    return redirect(url_for("works.mine"))


@blueprint.get("/new/<kind>")
def new(kind: str) -> tuple[str, int]:
    if kind not in KINDS:
        return _form_page(WorkForm(kind="poem"), None, "kind_invalid", 404)
    return _form_page(WorkForm(kind=kind), None)


@blueprint.post("/new/<kind>")
def create(kind: str) -> tuple[str, int] | Response:
    form = FormReader()
    data = WorkForm.from_form(kind, form)
    client = backend()
    try:
        created = client.works.create(data.payload() | _files(client, form, kind))
    except ApiError as exc:
        if not exc.shows_on_form:
            raise
        return _form_page(data, None, exc.code, 422)
    flash_notice("saved")
    return redirect(url_for("works.edit", slug=created["slug"]))


@blueprint.get("/<slug>")
def edit(slug: str) -> tuple[str, int]:
    work = backend().works.get(slug)
    return _form_page(WorkForm.from_work(work), work)


@blueprint.post("/<slug>")
def update(slug: str) -> tuple[str, int] | Response:
    client = backend()
    work = client.works.get(slug)
    form = FormReader()
    data = WorkForm.from_form(str(work["kind"]), form)
    try:
        changes = data.payload() | _files(client, form, data.kind)
        changes.pop("kind", None)
        client.works.update(slug, changes)
    except ApiError as exc:
        if not exc.shows_on_form:
            raise
        return _form_page(data, work, exc.code, 422)
    flash_notice("saved")
    return redirect(url_for("works.edit", slug=slug))


@blueprint.post("/<slug>/submit")
def submit(slug: str) -> Response:
    try:
        work = backend().works.submit(slug, FormReader().flag("rights_declared"))
    except ApiError as exc:
        if not exc.shows_on_form:
            raise
        flash_error(exc.code)
        return redirect(url_for("works.edit", slug=slug))
    flash_notice("work_published" if work["status"] == "published" else "work_submitted")
    return redirect(url_for("works.mine"))


@blueprint.post("/<slug>/delete")
def delete(slug: str) -> Response:
    try:
        backend().works.delete(slug)
    except ApiError as exc:
        if not exc.shows_on_form:
            raise
        flash_error(exc.code)
        return redirect(url_for("works.edit", slug=slug))
    flash_notice("deleted")
    return redirect(url_for("works.mine"))


# --- moderation (editors and up) ------------------------------------------------------------


@moderation.get("")
@require_role(ROLE_EDITOR)
def queue() -> str:
    return render_template("moderation/queue.html", page=backend().works.queue())


@moderation.get("/<slug>")
@require_role(ROLE_EDITOR)
def review(slug: str) -> str:
    return render_template("moderation/review.html", work=backend().articles.get(slug))


@moderation.post("/<slug>/approve")
@require_role(ROLE_EDITOR)
def approve(slug: str) -> Response:
    try:
        backend().works.approve(slug)
    except ApiError as exc:
        if not exc.shows_on_form:
            raise
        flash_error(exc.code)
        return redirect(url_for("moderation.review", slug=slug))
    flash_notice("work_approved")
    return redirect(url_for("moderation.queue"))


@moderation.post("/<slug>/reject")
@require_role(ROLE_EDITOR)
def reject(slug: str) -> Response:
    try:
        backend().works.reject(slug, FormReader().text("note"))
    except ApiError as exc:
        if not exc.shows_on_form:
            raise
        flash_error(exc.code)
        return redirect(url_for("moderation.review", slug=slug))
    flash_notice("work_rejected")
    return redirect(url_for("moderation.queue"))
