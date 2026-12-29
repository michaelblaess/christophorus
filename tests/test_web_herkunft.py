"""Fremde Webseiten duerfen das Fahrtenbuch weder lesen noch aendern."""

from __future__ import annotations

import pytest

pytest.importorskip("fasthtml")

from starlette.testclient import TestClient  # noqa: E402

from tests.test_diary import _notizen, client  # noqa: E402, F401

EIGENE = "http://127.0.0.1:5056"
NOTIZ = {"datum": "01.12.2026", "text": "Notiz"}


@pytest.mark.parametrize("host", ["boese.example", "127.0.0.1.boese.example", "localhost.boese.example:5056", ""])
def test_foreign_host_cannot_read(client: TestClient, host: str) -> None:  # noqa: F811
    antwort = client.get("/api/info", headers={"Host": host})
    assert antwort.status_code == 403
    assert "quelle" not in antwort.text


@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": "https://boese.example"},
        {"Origin": "null"},
        {"Origin": "http://127.0.0.1:8000"},
        {"Origin": "http://127.0.0.1:5056.boese.example"},
        {"Sec-Fetch-Site": "cross-site"},
        {"Sec-Fetch-Site": "same-site"},
    ],
)
def test_foreign_page_cannot_write(client: TestClient, headers: dict[str, str]) -> None:  # noqa: F811
    assert client.post("/tagebuch/neu", data=NOTIZ, headers=headers).status_code == 403
    assert _notizen(client) == []


@pytest.mark.parametrize("headers", [{}, {"Origin": EIGENE, "Sec-Fetch-Site": "same-origin"}])
def test_own_page_can_write(client: TestClient, headers: dict[str, str]) -> None:  # noqa: F811
    antwort = client.post("/tagebuch/neu", data=NOTIZ, headers=headers)
    assert antwort.status_code == 200
    assert antwort.headers["X-Frame-Options"] == "SAMEORIGIN"
    assert len(_notizen(client)) == 1


def test_localhost_and_static_files_work(client: TestClient) -> None:  # noqa: F811
    assert client.get("/api/info", headers={"Host": "localhost:5056"}).status_code == 200
    assert client.get("/static/christo-web.js").status_code == 200
