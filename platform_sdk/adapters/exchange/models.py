"""Exchange: Datenmodelle der Adapter-Antworten. Streng: unbekannte Felder sind ein Fehler.

Die Feldnamen sind die des Adapters, bis auf ``sender``: Der Adapter nennt das Feld ``from``, das ist in Python ein
Schlüsselwort. Zeitpunkte sind ``"JJJJ-MM-TTTHH:MM:SS+01:00"`` (Europe/Berlin, mit Offset), Daten ``"JJJJ-MM-TT"``.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

DATE = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"
DATETIME = r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(Z|[+-][0-9]{2}:[0-9]{2})$"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class InboxItem(_Strict):
    """Kopfdaten einer empfangenen Mail, ohne Inhalt: Absender (``from``), Betreff, Empfangszeit."""
    sender: str = Field(alias="from", min_length=1, max_length=320)
    subject: str = Field(max_length=1000)
    received: str = Field(pattern=DATETIME)


class Inbox(_Strict):
    """Posteingang, neueste Mail zuerst."""
    items: list[InboxItem] = Field(max_length=50)


class SentItem(_Strict):
    """Eine gesendete Mail: Nummer, Empfänger, Betreff, Text, Sendezeit."""
    id: str = Field(min_length=1, max_length=100)
    to: list[str] = Field(min_length=1, max_length=5)
    subject: str = Field(min_length=1, max_length=120)
    text: str = Field(min_length=1, max_length=5000)
    sent: str = Field(pattern=DATETIME)


class SentList(_Strict):
    """Gesendete Mails der Person, neueste zuerst."""
    items: list[SentItem] = Field(max_length=50)


class Accepted(_Strict):
    """Antwort auf das Senden: Nummer der Mail."""
    id: str = Field(min_length=1, max_length=100)


class Event(_Strict):
    """Ein Termin: Beginn, Ende (Zeitpunkte mit Offset) und Titel."""
    start: str = Field(pattern=DATETIME)
    end: str = Field(pattern=DATETIME)
    title: str = Field(min_length=1, max_length=500)


class Week(_Strict):
    """Termine einer Woche (Montag bis Sonntag), nach Beginn sortiert; ``week_start`` ist der Montag."""
    week_start: str = Field(pattern=DATE)
    items: list[Event] = Field(max_length=500)
