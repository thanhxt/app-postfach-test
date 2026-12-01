"""Postfach (HKA-116): Posteingang, Gesendet, neue Mail und Kalender gegen den Fake von Exchange (wie der Adapter)."""

import pytest
from conftest import make_token

from platform_sdk.adapters.exchange import errors
from platform_sdk.adapters.transport import SCOPE_NOT_GRANTED

PAGES = ["/", "/gesendet", "/neu", "/kalender"]
MAIL = {"to": "pruefungsamt@hka.example", "subject": "Frage zur Anmeldung", "text": "Guten Tag,\nich habe eine Frage."}


def als(sub, language="de"):
    headers = {"X-Portal-Assertion": make_token(sub=sub), "Accept": "text/html"}
    if language == "en":
        headers["Accept-Language"] = "en"
    return headers


# --- Posteingang (AK1 aus Sicht der App) ------------------------------------------------------------------------


def test_posteingang(client, as_student):
    response = client.get("/", headers=as_student)
    assert response.status_code == 200
    html = response.text
    assert html.count("<tr>") == 1 + 8  # Kopfzeile und acht Mails
    assert "Geplante Wartung des WLANs am Samstag" in html and "it-service@hka.example" in html
    assert "02.12.2026, 09:15" in html  # 45 Minuten vor der festen Uhrzeit des Fakes
    assert html.index("it-service@hka.example") < html.index("hochschulsport@hka.example")  # neueste zuerst
    assert 'aria-current="page">Posteingang<' in html


def test_posteingang_englisch(client):
    html = client.get("/", headers=als("test-person", "en")).text
    assert "<h1>Mailbox</h1>" in html and "02/12/2026 09:15" in html and ">Inbox<" in html


# --- Kalender (AK2) ---------------------------------------------------------------------------------------------


def test_kalender_einer_woche(client, as_student):
    response = client.get("/kalender?datum=2026-12-02", headers=as_student)
    assert response.status_code == 200
    html = response.text
    assert "Woche vom 30.11.2026" in html
    assert "09:45–11:15" in html and "Vorlesung Softwaretechnik" in html
    assert html.count('class="termin ') == 7
    assert html.count('<section class="tag') == 7  # Montag bis Sonntag
    assert 'value="2026-12-02"' in html
    assert "/kalender?datum=2026-12-07" in html and "/kalender?datum=2026-11-02" in html  # nächste, 4 zurück


def test_kalender_ohne_datum_diese_woche(client, as_student):
    html = client.get("/kalender", headers=as_student).text
    assert "Woche vom 30.11.2026" in html  # Uhrzeit des Fakes: 02.12.2026


def test_kalender_unlesbares_datum_gilt_als_diese_woche(client, as_student):
    assert "Woche vom 30.11.2026" in client.get("/kalender?datum=morgen", headers=as_student).text


def test_kalender_datum_ausserhalb(client, as_student):
    response = client.get("/kalender?datum=1999-12-31", headers=as_student)
    assert response.status_code == 422
    assert "zwischen 2000 und 2099" in response.text


# --- Senden (AK3) -----------------------------------------------------------------------------------------------


def test_neue_mail_formular_mit_bestaetigung(client, as_student):
    html = client.get("/neu", headers=as_student).text
    assert 'data-dialog-open="confirm-send"' in html and "Senden …" in html
    assert '<h2 id="confirm-send-title">Mail senden?</h2>' in html
    assert html.index(">Abbrechen<") < html.index(">Senden<")  # Abbrechen links


def test_senden_und_danach_unter_gesendet(client, as_student, exchange):
    response = client.post("/neu", data=MAIL, headers=as_student, follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"].endswith("/gesendet?gesendet=1")
    assert [c[0] for c in exchange.calls] == ["POST"]
    html = client.get(response.headers["location"], headers=as_student).text
    assert "Ihre Mail wurde gesendet." in html
    assert "Frage zur Anmeldung" in html and "pruefungsamt@hka.example" in html and "02.12.2026, 10:00" in html
    assert "Guten Tag,\nich habe eine Frage." in html


def test_mehrere_empfaenger_mit_komma(client, as_student, exchange):
    data = MAIL | {"to": "a@hka.example, b@hka.example"}
    assert client.post("/neu", data=data, headers=as_student, follow_redirects=False).status_code == 303
    assert exchange.calls[0][2]["to"] == ["a@hka.example", "b@hka.example"]


def test_gesendet_nur_eigene(client, as_student):
    client.post("/neu", data=MAIL, headers=as_student, follow_redirects=False)
    html = client.get("/gesendet", headers=als("andere-person")).text
    assert "Sie haben noch keine Mail gesendet." in html


@pytest.mark.parametrize(
    ("data", "field", "text"),
    [
        (MAIL | {"to": ""}, "to", "mindestens eine Adresse"),
        (MAIL | {"to": ", ".join(f"s{i}@hka.example" for i in range(6))}, "to", "höchstens fünf"),
        (MAIL | {"to": "keine-adresse"}, "to", "„keine-adresse“ ist ungültig"),
        (MAIL | {"subject": " "}, "subject", "einen Betreff"),
        (MAIL | {"subject": "x" * 121}, "subject", "Betreff ist zu lang"),
        (MAIL | {"text": ""}, "text", "einen Text"),
        (MAIL | {"text": "x" * 5001}, "text", "Text ist zu lang"),
    ],
)
def test_eingaben_prueft_die_app_selbst(client, as_student, exchange, data, field, text):
    response = client.post("/neu", data=data, headers=as_student)
    assert response.status_code == 400
    html = response.text
    assert 'class="error-summary"' in html and f'href="#{field}"' in html and text in html
    assert f'id="{field}-error"' in html and 'aria-invalid="true"' in html
    assert exchange.calls == []  # nichts gesendet


def test_ohne_formularfelder_kein_422_von_fastapi(client, as_student):
    response = client.post("/neu", headers=as_student)
    assert response.status_code == 400 and "Bitte prüfen Sie Ihre Eingaben" in response.text


def test_exchange_nimmt_die_mail_nicht_an(client, as_student, exchange):
    exchange.fail = (422, errors.INVALID)
    response = client.post("/neu", data=MAIL, headers=as_student)
    assert response.status_code == 422
    assert "Exchange hat die Mail nicht angenommen" in response.text
    assert 'value="Frage zur Anmeldung"' in response.text  # Eingaben bleiben stehen


def test_technischer_fehler_beim_senden(client, as_student, exchange):
    exchange.fail = (503, None)
    response = client.post("/neu", data=MAIL, headers=as_student)
    assert response.status_code == 503
    assert "Ob die Mail gesendet wurde" in response.text
    assert len(exchange.calls) == 1  # nicht wiederholt


# --- Fehlerfälle (AK4) ------------------------------------------------------------------------------------------


@pytest.mark.parametrize("path", PAGES[:2] + PAGES[3:])
@pytest.mark.parametrize(
    ("sub", "status", "text"),
    [
        ("dev:gast", 404, "Für Ihr Konto gibt es kein Postfach"),
        ("student-empty", 404, "Für Ihr Konto gibt es kein Postfach"),
        ("dev:admin", 403, "Der Zugriff auf Ihr Postfach ist gesperrt"),
    ],
)
def test_kein_postfach_oder_gesperrt(client, path, sub, status, text):
    response = client.get(path, headers=als(sub))
    assert response.status_code == status
    assert text in response.text and 'role="alert"' in response.text


def test_senden_ohne_postfach(client):
    response = client.post("/neu", data=MAIL, headers=als("dev:gast"))
    assert response.status_code == 404 and "Für Ihr Konto gibt es kein Postfach" in response.text


@pytest.mark.parametrize("path", PAGES[:2] + PAGES[3:])
def test_recht_fehlt_ist_fehler_der_app(client, as_student, exchange, path):
    exchange.fail = (403, SCOPE_NOT_GRANTED)
    response = client.get(path, headers=as_student)
    assert response.status_code == 500
    assert "In dieser Anwendung ist ein Fehler aufgetreten" in response.text


@pytest.mark.parametrize("path", PAGES[:2] + PAGES[3:])
def test_exchange_nicht_erreichbar(client, as_student, exchange, path):
    exchange.fail = (503, None)
    response = client.get(path, headers=as_student)
    assert response.status_code == 503
    assert "Exchange ist gerade nicht erreichbar" in response.text


@pytest.mark.parametrize("path", PAGES)
def test_jede_seite_verlangt_anmeldung(client, path):
    assert client.get(path, headers={"Accept": "text/html"}).status_code == 401


def test_manifest_nennt_genau_die_rechte():
    import json
    from pathlib import Path

    manifest = json.loads((Path(__file__).parents[1] / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["adapters"] == ["exchange:mail-read", "exchange:mail-send", "exchange:calendar-read"]
