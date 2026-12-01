"""Postfach (HKA-116): Mail und Kalender der angemeldeten Person aus Exchange.

Posteingang, gesendete Mails, neue Mail (mit Bestätigung, weil Senden nicht zurückzunehmen ist) und der Kalender
einer Woche im Raster wie die App „Stundenplan“ (HKA-121). Daten nur über ``portal.adapters.exchange``
(``platform_sdk/adapters/exchange/README.md``); die App speichert nichts.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from platform_sdk import AdapterError, Portal, User
from platform_sdk.adapters import transport
from platform_sdk.adapters.exchange import errors
from platform_sdk.adapters.exchange.models import Event, Week

templates = Jinja2Templates(directory=Path(__file__).parent / "templates")  # autoescape ist an

# Raster wie in der App „Stundenplan“: 08 bis 20 Uhr in Schritten von 15 Minuten (Klassen z-a…/z-e… in app.css)
FIRST_HOUR, LAST_HOUR, STEP = 8, 20, 15
SLOTS = (LAST_HOUR - FIRST_HOUR) * 60 // STEP
MAX_LANES = 4
# Grenzen einer Mail wie in der Beschreibung (README von Exchange); die App prüft sie selbst, mit eigenem Text.
MAX_RECIPIENTS, MAX_SUBJECT, MAX_TEXT = 5, 120, 5000
ADDRESS = re.compile(r'[^@\s<>,;"]+@[^@\s<>,;"]+\.[^@\s<>,;"]+')

# Alle Texte der Seite auf Deutsch und Englisch (Regel R-UI-7); portal.language(request) nennt die Sprache der Person.
TEXTS = {
    "de": {
        "title": "Postfach",
        "lead": "Ihre Mails und Termine aus Exchange. In der Testumgebung sind alle Mails und Termine erfunden.",
        "sections": "Bereiche des Postfachs",
        "inbox": "Posteingang",
        "sent": "Gesendet",
        "new": "Neue Mail",
        "calendar": "Kalender",
        "col_subject": "Betreff",
        "col_from": "Absender",
        "col_received": "Empfangen",
        "col_to": "An",
        "col_sent": "Gesendet am",
        "col_text": "Text",
        "inbox_empty": "Ihr Posteingang ist leer.",
        "sent_empty": "Sie haben noch keine Mail gesendet.",
        "sent_ok": "Ihre Mail wurde gesendet.",
        "show_text": "Text anzeigen",
        "to_label": "An",
        "to_hint": "Eine bis fünf Adressen, mit Komma getrennt.",
        "subject_label": "Betreff",
        "subject_hint": "Höchstens 120 Zeichen.",
        "text_label": "Text",
        "text_hint": "Nur Text, höchstens 5000 Zeichen.",
        "required": "(Pflichtfeld)",
        "send_open": "Senden …",
        "dialog_title": "Mail senden?",
        "dialog_text": "Die Mail geht an die Adressen im Feld „An“. Das lässt sich danach nicht zurücknehmen.",
        "cancel": "Abbrechen",
        "send": "Senden",
        "errors_title": "Bitte prüfen Sie Ihre Eingaben",
        "to_missing": "Bitte geben Sie mindestens eine Adresse ein.",
        "to_too_many": "Bitte geben Sie höchstens fünf Adressen ein.",
        "to_invalid": "Die Adresse „{address}“ ist ungültig. Bitte prüfen Sie sie.",
        "subject_missing": "Bitte geben Sie einen Betreff ein.",
        "subject_too_long": "Der Betreff ist zu lang. Bitte kürzen Sie ihn auf 120 Zeichen.",
        "text_missing": "Bitte geben Sie einen Text ein.",
        "text_too_long": "Der Text ist zu lang. Bitte kürzen Sie ihn auf 5000 Zeichen.",
        "mail_invalid": "Exchange hat die Mail nicht angenommen. Bitte prüfen Sie Adressen, Betreff und Text.",
        "send_unknown": "Exchange ist gerade nicht erreichbar. Ob die Mail gesendet wurde, sehen Sie unter "
        "„Gesendet“. Bitte senden Sie sie nicht einfach noch einmal.",
        "date": "Datum",
        "show": "Anzeigen",
        "back4": "4 Wochen zurück",
        "back1": "Vorige Woche",
        "today": "Diese Woche",
        "next1": "Nächste Woche",
        "next4": "4 Wochen vor",
        "nav_symbols": {"back4": "«", "back1": "‹", "today": "⌖", "next1": "›", "next4": "»"},
        "week_heading": "Woche vom {montag}",
        "hour": "{h} Uhr",
        "no_entries": "Keine Termine",
        "weekdays": ["Mo.", "Di.", "Mi.", "Do.", "Fr.", "Sa.", "So."],
        "weekdays_long": ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"],
        "no_mailbox": "Für Ihr Konto gibt es kein Postfach in Exchange. Mail und Kalender können Sie hier deshalb "
        "nicht nutzen.",
        "forbidden": "Der Zugriff auf Ihr Postfach ist gesperrt. Mail und Kalender können Sie hier deshalb nicht "
        "nutzen.",
        "date_invalid": "Für dieses Datum gibt es keinen Kalender. Bitte wählen Sie ein Datum zwischen 2000 und 2099.",
        "unavailable": "Exchange ist gerade nicht erreichbar. Bitte versuchen Sie es später erneut.",
        "app_error": "In dieser Anwendung ist ein Fehler aufgetreten. Wenn das wieder passiert, nennen Sie bitte "
        "die Vorgangsnummer.",
        "request_id": "Vorgangsnummer",
    },
    "en": {
        "title": "Mailbox",
        "lead": "Your mail and appointments from Exchange. In the test environment, all mail and appointments are "
        "made up.",
        "sections": "Parts of the mailbox",
        "inbox": "Inbox",
        "sent": "Sent",
        "new": "New mail",
        "calendar": "Calendar",
        "col_subject": "Subject",
        "col_from": "From",
        "col_received": "Received",
        "col_to": "To",
        "col_sent": "Sent on",
        "col_text": "Text",
        "inbox_empty": "Your inbox is empty.",
        "sent_empty": "You have not sent any mail yet.",
        "sent_ok": "Your mail has been sent.",
        "show_text": "Show text",
        "to_label": "To",
        "to_hint": "One to five addresses, separated by commas.",
        "subject_label": "Subject",
        "subject_hint": "At most 120 characters.",
        "text_label": "Text",
        "text_hint": "Plain text only, at most 5000 characters.",
        "required": "(required)",
        "send_open": "Send …",
        "dialog_title": "Send this mail?",
        "dialog_text": "The mail goes to the addresses in the “To” field. This cannot be undone.",
        "cancel": "Cancel",
        "send": "Send",
        "errors_title": "Please check your entries",
        "to_missing": "Please enter at least one address.",
        "to_too_many": "Please enter at most five addresses.",
        "to_invalid": "The address “{address}” is not valid. Please check it.",
        "subject_missing": "Please enter a subject.",
        "subject_too_long": "The subject is too long. Please shorten it to 120 characters.",
        "text_missing": "Please enter a text.",
        "text_too_long": "The text is too long. Please shorten it to 5000 characters.",
        "mail_invalid": "Exchange did not accept the mail. Please check the addresses, subject and text.",
        "send_unknown": "Exchange cannot be reached right now. Check “Sent” to see whether the mail was sent. "
        "Please do not simply send it again.",
        "date": "Date",
        "show": "Show",
        "back4": "4 weeks back",
        "back1": "Previous week",
        "today": "This week",
        "next1": "Next week",
        "next4": "4 weeks ahead",
        "nav_symbols": {"back4": "«", "back1": "‹", "today": "⌖", "next1": "›", "next4": "»"},
        "week_heading": "Week of {montag}",
        "hour": "{h}:00",
        "no_entries": "No appointments",
        "weekdays": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
        "weekdays_long": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
        "no_mailbox": "There is no Exchange mailbox for your account. You cannot use mail and calendar here.",
        "forbidden": "Access to your mailbox is blocked. You cannot use mail and calendar here.",
        "date_invalid": "There is no calendar for this date. Please choose a date between 2000 and 2099.",
        "unavailable": "Exchange cannot be reached right now. Please try again later.",
        "app_error": "An error occurred in this app. If it happens again, please give the reference number.",
        "request_id": "Reference number",
    },
}


@dataclass(frozen=True)
class Block:
    """Ein Termin im Raster: Zeile von/bis (Raster-Linien), Spur bei Überschneidung."""

    beginn: str
    ende: str
    titel: str
    start_line: int
    end_line: int
    lane: int


@dataclass(frozen=True)
class Column:
    datum: date
    blocks: list[Block]
    lanes: int

    @property
    def today(self) -> bool:
        return self.datum == date.today()


def _line(clock: str) -> int:
    """``"10:15"`` → Raster-Linie (1 = 08:00), begrenzt auf das Raster."""
    hours, minutes = map(int, clock.split(":"))
    slot = round(((hours - FIRST_HOUR) * 60 + minutes) / STEP)
    return min(max(slot, 0), SLOTS) + 1


def columns(week: Week) -> list[Column]:
    """Termine auf die Tage Montag bis Sonntag verteilen; sich überschneidende Termine nebeneinander (Spuren)."""
    monday = date.fromisoformat(week.week_start)
    by_day: dict[date, list[Event]] = {}
    for event in week.items:
        by_day.setdefault(datetime.fromisoformat(event.start).date(), []).append(event)
    result = []
    for offset in range(7):
        day = monday + timedelta(days=offset)
        lane_ends: list[int] = []
        blocks = []
        for event in by_day.get(day, []):
            start, end = datetime.fromisoformat(event.start), datetime.fromisoformat(event.end)
            beginn = start.strftime("%H:%M")
            ende = end.strftime("%H:%M") if end.date() == day else f"{LAST_HOUR}:00"  # endet erst an einem anderen Tag
            first, last = _line(beginn), max(_line(ende), _line(beginn) + 1)
            lane = next((i for i, used in enumerate(lane_ends) if used <= first), len(lane_ends))
            if lane == len(lane_ends):
                lane_ends.append(last)
            else:
                lane_ends[lane] = last
            blocks.append(Block(beginn, ende, event.title, first, last, min(lane, MAX_LANES - 1) + 1))
        result.append(Column(day, blocks, min(max(len(lane_ends), 1), MAX_LANES)))
    return result


def format_moment(value: str, language: str) -> str:
    moment = datetime.fromisoformat(value)
    return moment.strftime("%d.%m.%Y, %H:%M" if language == "de" else "%d/%m/%Y %H:%M")


def format_day(day: date, language: str) -> str:
    return day.strftime("%d.%m.%Y" if language == "de" else "%d/%m/%Y")


def parse_day(value: str) -> date | None:
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None


def problem_for(err: AdapterError, tx: dict) -> dict[str, object]:
    """Eigener Text je ``type`` (Fehler-Tabelle in der README von Exchange, Regel R-SCHN-3)."""
    if err.type == errors.NO_MAILBOX:
        text = tx["no_mailbox"]
    elif err.type == errors.FORBIDDEN:
        text = tx["forbidden"]
    elif err.type == errors.INVALID:
        text = tx["date_invalid"]
    elif transport.category(err) == "technical":
        text = tx["unavailable"]
    else:  # Aufruf-Fehler wie scope-not-granted: Fehler in der App
        text = tx["app_error"]
    return {"text": text, "request_id": err.request_id}


def problem_status(err: AdapterError) -> int:
    category = transport.category(err)
    if category == "domain":
        return err.status
    return 503 if category == "technical" else 500


def check_mail(to: str, subject: str, text: str, tx: dict) -> tuple[list[str], dict[str, str]]:
    """Eingaben selbst prüfen (Skill ui-regeln, Regel 6): Adressen und Fehlertexte je Feld."""
    addresses = [part.strip() for part in to.split(",") if part.strip()]
    problems = {}
    if not addresses:
        problems["to"] = tx["to_missing"]
    elif len(addresses) > MAX_RECIPIENTS:
        problems["to"] = tx["to_too_many"]
    elif bad := next((a for a in addresses if len(a) > 254 or not ADDRESS.fullmatch(a)), None):
        problems["to"] = tx["to_invalid"].format(address=bad)
    if not subject.strip():
        problems["subject"] = tx["subject_missing"]
    elif len(subject) > MAX_SUBJECT:
        problems["subject"] = tx["subject_too_long"]
    if not text.strip():
        problems["text"] = tx["text_missing"]
    elif len(text) > MAX_TEXT:
        problems["text"] = tx["text_too_long"]
    return addresses, problems


def build_router(portal: Portal) -> APIRouter:
    router = portal.router()

    async def page(request: Request, user: User, template: str, status: int = 200, **context) -> HTMLResponse:
        tx = TEXTS[portal.language(request)]
        body = templates.get_template(template).render(
            tx=tx, url=portal.url, hours=range(FIRST_HOUR, LAST_HOUR), **context
        )
        html = await portal.layout(title=tx["title"], body=body, current=portal.url("/"), user=user)
        return HTMLResponse(html, status_code=status)

    @router.get("/", response_class=HTMLResponse)
    async def inbox(request: Request, user: User = Depends(portal.user)) -> HTMLResponse:
        language = portal.language(request)
        try:
            items = (await portal.adapters.exchange.inbox(limit=50)).items
        except AdapterError as err:
            problem = problem_for(err, TEXTS[language])
            return await page(request, user, "page.html", problem_status(err), current="inbox", problem=problem)
        mails = [
            {"sender": m.sender, "subject": m.subject, "received": format_moment(m.received, language)} for m in items
        ]
        return await page(request, user, "page.html", current="inbox", mails=mails)

    @router.get("/gesendet", response_class=HTMLResponse)
    async def sent(request: Request, user: User = Depends(portal.user), gesendet: str = "") -> HTMLResponse:
        language = portal.language(request)
        try:
            items = (await portal.adapters.exchange.sent(limit=50)).items
        except AdapterError as err:
            problem = problem_for(err, TEXTS[language])
            return await page(request, user, "gesendet.html", problem_status(err), current="sent", problem=problem)
        mails = [
            {"to": ", ".join(m.to), "subject": m.subject, "text": m.text, "sent": format_moment(m.sent, language)}
            for m in items
        ]
        return await page(request, user, "gesendet.html", current="sent", mails=mails, sent_ok=gesendet == "1")

    @router.get("/neu", response_class=HTMLResponse)
    async def new_mail(request: Request, user: User = Depends(portal.user)) -> HTMLResponse:
        return await page(
            request, user, "neu.html", current="new", form={"to": "", "subject": "", "text": ""}, errors={}
        )

    @router.post("/neu", response_class=HTMLResponse, response_model=None)
    async def send_mail(
        request: Request,
        user: User = Depends(portal.user),
        to: str = Form(""),
        subject: str = Form(""),
        text: str = Form(""),
    ) -> HTMLResponse | RedirectResponse:
        tx = TEXTS[portal.language(request)]
        form = {"to": to, "subject": subject, "text": text}
        addresses, problems = check_mail(to, subject, text, tx)
        if problems:
            return await page(request, user, "neu.html", 400, current="new", form=form, errors=problems)
        try:
            await portal.adapters.exchange.send_mail(addresses, subject, text)
        except AdapterError as err:
            if err.type == errors.INVALID:
                problem = {"text": tx["mail_invalid"], "request_id": err.request_id}
            elif transport.category(err) == "technical":
                problem = {"text": tx["send_unknown"], "request_id": err.request_id}  # Senden wird nie wiederholt
            else:
                problem = problem_for(err, tx)
            return await page(
                request, user, "neu.html", problem_status(err), current="new", form=form, errors={}, problem=problem
            )
        return RedirectResponse(portal.url("/gesendet") + "?gesendet=1", status_code=303)

    @router.get("/kalender", response_class=HTMLResponse)
    async def calendar(request: Request, user: User = Depends(portal.user), datum: str = "") -> HTMLResponse:
        language = portal.language(request)
        tx = TEXTS[language]
        day = parse_day(datum)
        try:
            week = await portal.adapters.exchange.week(day)
        except AdapterError as err:
            return await page(
                request,
                user,
                "kalender.html",
                problem_status(err),
                current="calendar",
                problem=problem_for(err, tx),
                datum=(day or date.today()).isoformat(),
            )
        monday = date.fromisoformat(week.week_start)

        def link(target: date | None) -> str:
            return portal.url("/kalender") + ("?" + urlencode({"datum": target.isoformat()}) if target else "")

        nav = [
            ("back4", link(monday - timedelta(weeks=4))),
            ("back1", link(monday - timedelta(weeks=1))),
            ("today", link(None)),
            ("next1", link(monday + timedelta(weeks=1))),
            ("next4", link(monday + timedelta(weeks=4))),
        ]
        return await page(
            request,
            user,
            "kalender.html",
            current="calendar",
            week=week,
            columns=columns(week),
            nav=nav,
            datum=(day or monday).isoformat(),
            montag_text=format_day(monday, language),
        )

    return router
