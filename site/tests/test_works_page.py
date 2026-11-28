"""The works page: kind chips, one column, and the audio player for works with sound."""

import httpx
import respx
from fastapi.testclient import TestClient

from tests.conftest import ARTICLES_URL, article_item, file_out, page


def test_the_kind_chips_filter_the_list(client: TestClient, api: respx.MockRouter) -> None:
    route = api.get(ARTICLES_URL).mock(
        return_value=httpx.Response(200, json=page([article_item("yol", kind="hymn")]))
    )
    response = client.get("/articles?kind=hymn")
    assert response.status_code == 200
    assert route.calls.last.request.url.params["kind"] == "hymn"
    assert 'href="/articles?kind=hymn" aria-current="page"' in response.text


def test_an_unknown_kind_shows_everything(client: TestClient, api: respx.MockRouter) -> None:
    route = api.get(ARTICLES_URL).mock(return_value=httpx.Response(200, json=page([])))
    assert client.get("/articles?kind=../users").status_code == 200
    assert "kind" not in route.calls.last.request.url.params


def test_a_work_with_sound_gets_the_player(client: TestClient, api: respx.MockRouter) -> None:
    hymn = article_item("yol", kind="hymn", audio=file_out("audio"))
    api.get(ARTICLES_URL).mock(return_value=httpx.Response(200, json=page([hymn])))
    text = client.get("/articles").text
    assert "data-player" in text
    assert 'data-act="seek"' in text
    assert 'data-act="forward"' in text
    # Without JavaScript the browser's own controls still work.
    assert "<audio controls" in text


def test_pins_show_each_kinds_content(client: TestClient, api: respx.MockRouter) -> None:
    poem = article_item(
        "isik", kind="poem", like_count=5, preview_html="<p>bir<br>iki<br>uc<br>dort</p>"
    )
    cartoon = article_item("otopark", kind="cartoon", cover=file_out("image"))
    api.get(ARTICLES_URL).mock(return_value=httpx.Response(200, json=page([poem, cartoon])))
    text = client.get("/articles").text
    assert '<div class="pin-text pin-verse"><p>bir<br>iki<br>uc<br>dort</p></div>' in text
    assert 'class="pin-image"' in text
    assert 'aria-label="5 ' in text
