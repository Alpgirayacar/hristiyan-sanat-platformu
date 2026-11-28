"""Creator applications (admins and up, spec 0008): the site's sign-up forms, approved or rejected.

Approving opens a creator account for the applicant's address; they then sign in with Google.
"""

from collections.abc import Callable

from flask import Blueprint, redirect, render_template, request, url_for
from werkzeug.wrappers import Response

from app.backend import ApiError
from app.session_store import ROLE_ADMIN
from app.views.common import (
    PAGE_SIZE,
    FormReader,
    backend,
    flash_error,
    flash_notice,
    page_offset,
    require_role,
)
from app.views.works import FIELDS

blueprint = Blueprint("applications", __name__, url_prefix="/applications")

STATUSES = ("pending", "approved", "rejected")


@blueprint.get("")
@require_role(ROLE_ADMIN)
def index() -> str:
    status = request.args.get("status", "")
    status = status if status in STATUSES else ""
    page = backend().applications.list(status=status, limit=PAGE_SIZE, offset=page_offset())
    return render_template("applications/list.html", page=page, status=status, statuses=STATUSES)


@blueprint.get("/<int:application_id>")
@require_role(ROLE_ADMIN)
def detail(application_id: int) -> str:
    application = backend().applications.get(application_id)
    return render_template("applications/detail.html", application=application, fields=FIELDS)


@blueprint.post("/<int:application_id>/approve")
@require_role(ROLE_ADMIN)
def approve(application_id: int) -> Response:
    return _decide(
        application_id, lambda: backend().applications.approve(application_id), "approved"
    )


@blueprint.post("/<int:application_id>/reject")
@require_role(ROLE_ADMIN)
def reject(application_id: int) -> Response:
    note = FormReader().text("note")
    return _decide(
        application_id, lambda: backend().applications.reject(application_id, note), "rejected"
    )


def _decide(application_id: int, call: Callable[[], object], outcome: str) -> Response:
    try:
        call()
    except ApiError as exc:
        if not exc.shows_on_form:
            raise
        flash_error(exc.code)
        return redirect(url_for("applications.detail", application_id=application_id))
    flash_notice(f"application_{outcome}")
    return redirect(url_for("applications.index"))
