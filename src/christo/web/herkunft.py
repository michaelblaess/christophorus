"""Laesst nur Anfragen durch, die von der eigenen Oberflaeche kommen.

Der Server lauscht nur auf 127.0.0.1 und kennt keine Anmeldung. Das allein genuegt nicht:
Jede Webseite im selben Browser kann Formulare an diese Adresse schicken, und ueber einen
Hostnamen, den sie auf 127.0.0.1 umbiegt, auch Antworten lesen (DNS-Rebinding).
"""

from __future__ import annotations

from urllib.parse import urlsplit

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

ERLAUBTE_HOSTS = frozenset({"127.0.0.1", "localhost"})
LESEND = frozenset({"GET", "HEAD", "OPTIONS"})


def ist_erlaubt(methode: str, headers: Headers) -> bool:
    """Prueft Host und Herkunft einer Anfrage."""
    host = headers.get("host", "").lower()
    if host.partition(":")[0] not in ERLAUBTE_HOSTS:
        return False
    if methode in LESEND:
        return True
    # Browser schicken bei schreibenden Anfragen immer eine Herkunft mit. Fehlt sie,
    # kommt der Aufruf nicht aus einer Webseite (curl, ein Skript auf diesem Rechner).
    herkunft = headers.get("origin")
    if herkunft is not None:
        return urlsplit(herkunft).netloc.lower() == host
    return headers.get("sec-fetch-site", "none") in {"none", "same-origin"}


class NurEigeneOberflaeche:
    """ASGI-Schicht vor allen Routen, auch vor den statischen Dateien."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        if not ist_erlaubt(scope["method"], Headers(scope=scope)):
            antwort = PlainTextResponse("Anfrage von einer fremden Seite abgelehnt.", status_code=403)
            await antwort(scope, receive, send)
            return

        async def mit_schutz(nachricht: Message) -> None:
            if nachricht["type"] == "http.response.start":
                headers = MutableHeaders(scope=nachricht)
                # Kein Einbetten in fremde Seiten, dort liessen sich Klicks unterschieben
                headers["X-Frame-Options"] = "SAMEORIGIN"
                headers["X-Content-Type-Options"] = "nosniff"
            await send(nachricht)

        await self.app(scope, receive, mit_schutz)
