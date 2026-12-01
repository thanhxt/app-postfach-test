"""Exchange für Tests der App: Posteingang, gesendete Mails und Kalender im Speicher, ohne Adapter.

Verhält sich wie der Exchange-Adapter in der Betriebsart ``mock`` (gleiche Antworten, gleiche Fehlertypen, gleiche
Reihenfolge der Prüfungen). Ohne Angaben gelten die Testdaten aus ``fixtures/testdaten.json``; dieselben nutzt
``make dev`` ohne Adapter.

Beispiel (pytest)::

    from platform_sdk.adapters.exchange import errors
    from platform_sdk.adapters.exchange.testing import FakeExchange

    fake = FakeExchange().install(portal)            # Testdaten aus fixtures/testdaten.json
    fake.fail = (403, errors.FORBIDDEN)              # jeder Aufruf scheitert so
"""

from __future__ import annotations

import json
import re
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from ...context import current_user
from ...errors import AdapterError
from ..transport import BACKEND_UNAVAILABLE, NO_USER_CONTEXT
from .client import ExchangeClient
from .errors import FORBIDDEN, INVALID, NO_MAILBOX

TESTDATEN = Path(__file__).parent / "fixtures" / "testdaten.json"
BERLIN = ZoneInfo("Europe/Berlin")
MAX_SENT = 100  # gesendete Mails je Person, wie im Adapter
_ADDRESS = re.compile(r'[^@\s<>,;"]+@[^@\s<>,;"]+\.[^@\s<>,;"]+')


def _iso(moment: datetime) -> str:
    return moment.astimezone(BERLIN).replace(microsecond=0).isoformat()


class FakeExchange:
    """``daten`` wie ``fixtures/testdaten.json``: ``ohne_postfach`` (``sub`` ohne Postfach, 404), ``gesperrt``
    (``sub`` mit gesperrtem Postfach, 403), ``posteingang`` (je Mail ``vor_minuten``, ``von``, ``betreff``; relativ
    zu ``jetzt``) und ``termine`` (``wochentag``, 0 = Montag, ``beginn``, ``ende``, ``titel``; sie gelten jede Woche).
    ``jetzt`` (``datetime`` mit Zeitzone) gilt statt der Uhr. Gesendete Mails bleiben je Person in ``sent_items``.
    ``fail = (status, type)`` wie bei FakeBwSync: dann scheitert jeder Aufruf so.
    """

    def __init__(self, daten: dict[str, Any] | None = None, *, jetzt: datetime | None = None) -> None:
        self.daten = daten if daten is not None else json.loads(TESTDATEN.read_text(encoding="utf-8"))
        self.jetzt = jetzt
        self.calls: list[tuple[str, str, Any]] = []
        self.fail: tuple[int, str | None] | None = None
        self.sent_items: dict[str, list[dict[str, Any]]] = {}
        self._count = 0
        self._installed: tuple[Any, Any] | None = None

    def client(self) -> ExchangeClient:
        return ExchangeClient(self)

    def install(self, portal: Any) -> FakeExchange:
        self._installed = (portal, portal.adapters.exchange)
        portal.adapters.exchange = self.client()
        return self

    def uninstall(self) -> None:
        if self._installed:
            portal, original = self._installed
            portal.adapters.exchange = original
            self._installed = None

    def _now(self) -> datetime:
        return (self.jetzt or datetime.now(UTC)).astimezone(BERLIN)

    def _begin(self, method: str, path: str, data: Any) -> str:
        user = current_user.get()
        if user is None:
            raise AdapterError(500, NO_USER_CONTEXT, "Aufruf außerhalb einer Anfrage einer angemeldeten Person.")
        self.calls.append((method, path, data))
        if self.fail:
            status, kind = self.fail
            raise AdapterError(status, kind or BACKEND_UNAVAILABLE, "Fake")
        return user.sub

    def _mailbox(self, sub: str) -> None:
        if sub in self.daten.get("ohne_postfach", []):
            raise AdapterError(404, NO_MAILBOX, "Fake")
        if sub in self.daten.get("gesperrt", []):
            raise AdapterError(403, FORBIDDEN, "Fake")

    async def get(self, path: str, params: dict[str, str] | None) -> Any:
        sub = self._begin("GET", path, params)
        params = params or {}
        if path == "/exchange/mail/inbox":
            self._mailbox(sub)
            now = self._now().astimezone(UTC).replace(second=0, microsecond=0)
            mails = sorted(self.daten["posteingang"], key=lambda m: m["vor_minuten"])
            items = [{"from": m["von"], "subject": m["betreff"], "received": _iso(now - timedelta(minutes=m["vor_minuten"]))}
                     for m in mails]
            return {"items": items[: int(params.get("limit", 20))]}
        if path == "/exchange/mail/sent":
            self._mailbox(sub)
            return {"items": self.sent_items.get(sub, [])[: int(params.get("limit", 20))]}
        if path == "/exchange/calendar":
            day = date.fromisoformat(params["date"]) if params.get("date") else self._now().date()
            if not 2000 <= day.year <= 2099:
                raise AdapterError(422, INVALID, "Fake")
            self._mailbox(sub)
            monday = day - timedelta(days=day.weekday())

            def at(weekday: int, clock: str) -> str:
                return _iso(datetime.combine(monday + timedelta(days=weekday), time.fromisoformat(clock), tzinfo=BERLIN))

            items = [{"start": at(t["wochentag"], t["beginn"]), "end": at(t["wochentag"], t["ende"]), "title": t["titel"]}
                     for t in self.daten["termine"]]
            return {"week_start": monday.isoformat(), "items": sorted(items, key=lambda e: e["start"])}
        raise AssertionError(f"unerwarteter Aufruf GET {path}")

    async def post(self, path: str, body: Any) -> Any:
        sub = self._begin("POST", path, body)
        if path != "/exchange/mail/messages":
            raise AssertionError(f"unerwarteter Aufruf POST {path}")
        to, subject, text = body["to"], body["subject"], body["text"]
        if (not 1 <= len(to) <= 5 or any(len(a) > 254 or not _ADDRESS.fullmatch(a) for a in to)
                or not subject.strip() or len(subject) > 120 or "\r" in subject or "\n" in subject
                or not text.strip() or len(text) > 5000):
            raise AdapterError(422, INVALID, "Fake")  # wie der Adapter: erst die Mail, dann das Postfach
        self._mailbox(sub)
        self._count += 1
        item = {"id": f"fake-{self._count}", "to": list(to), "subject": subject, "text": text,
                "sent": _iso(self._now())}
        self.sent_items[sub] = [item, *self.sent_items.get(sub, [])][:MAX_SENT]
        return {"id": item["id"]}
