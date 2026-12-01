"""Exchange: alle Aufrufe des Exchange-Adapters (Beschreibung: README.md in diesem Ordner)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ValidationError

from ...errors import AdapterError
from ..transport import CONTRACT_VIOLATION, Transport
from .models import Accepted, Inbox, SentList, Week


class ExchangeClient:
    """Mail und Kalender der angemeldeten Person aus Exchange (über den Exchange-Adapter).

    Rechte: ``exchange:mail-read`` (Posteingang, gesendete Mails), ``exchange:mail-send`` (Senden),
    ``exchange:calendar-read`` (Kalender). Das Postfach ist immer das der angemeldeten Person; einen Parameter für
    eine andere Person gibt es nicht. Falsche Typen oder ein ``limit`` außerhalb von 1 bis 50 sind ein
    :class:`ValueError`, bevor etwas gesendet wird. Ob eine Mail gültig ist (Empfänger, Betreff, Text), prüft der
    Adapter: sonst ``AdapterError`` mit ``exchange-invalid``.
    """

    def __init__(self, transport: Transport) -> None:
        self._t = transport

    @staticmethod
    def _limit(limit: object) -> dict[str, str]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 50:
            raise ValueError("limit muss eine ganze Zahl von 1 bis 50 sein.")
        return {"limit": str(limit)}

    @staticmethod
    def _model(model: type[BaseModel], data: Any) -> Any:
        try:
            return model.model_validate(data)
        except ValidationError:
            raise AdapterError(502, CONTRACT_VIOLATION, "") from None

    async def inbox(self, limit: int = 20) -> Inbox:
        """Posteingang, neueste zuerst: Absender, Betreff, Empfangszeit (kein Inhalt)."""
        return self._model(Inbox, await self._t.get("/exchange/mail/inbox", self._limit(limit)))

    async def sent(self, limit: int = 20) -> SentList:
        """Gesendete Mails der Person, neueste zuerst."""
        return self._model(SentList, await self._t.get("/exchange/mail/sent", self._limit(limit)))

    async def send_mail(self, to: list[str], subject: str, text: str) -> Accepted:
        """Mail senden: ein bis fünf Empfänger, Betreff bis 120 Zeichen, nur Klartext bis 5000 Zeichen."""
        if not isinstance(to, list | tuple) or not all(isinstance(address, str) for address in to):
            raise ValueError("to als Liste von Adressen (str) erwartet.")
        if not isinstance(subject, str) or not isinstance(text, str):
            raise ValueError("subject und text als str erwartet.")
        body = {"to": list(to), "subject": subject, "text": text}
        return self._model(Accepted, await self._t.post("/exchange/mail/messages", body))

    async def week(self, datum: date | None = None) -> Week:
        """Termine der Woche (Montag bis Sonntag), in der ``datum`` liegt; ohne ``datum`` diese Woche."""
        params = None
        if datum is not None:
            if isinstance(datum, datetime) or not isinstance(datum, date):
                raise ValueError("Datum als datetime.date erwartet.")
            params = {"date": datum.isoformat()}
        return self._model(Week, await self._t.get("/exchange/calendar", params))
