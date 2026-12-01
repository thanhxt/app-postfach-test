# Exchange (`portal.adapters.exchange`)

## Wozu

Mail und Kalender der angemeldeten Person aus Exchange (Outlook): Posteingang lesen, Mail senden, gesendete Mails
lesen, Termine einer Woche lesen. Das Postfach ist immer das der angemeldeten Person; einen Parameter für eine andere
Person gibt es nicht.

Vorerst liefert der Adapter nur die Simulation (Betriebsart `mock`, HKA-116): erfundene Mails von Funktionsadressen
auf `hka.example` und Termine in jeder Woche. Eine gesendete Mail wird nirgends zugestellt, sie liegt nur unter den
gesendeten Mails der Person. Das echte Exchange ist noch nicht angebunden.

## Voraussetzungen

- Rechte in `manifest.json` → `adapters`, nur die nötigen: `exchange:mail-read` (Posteingang, gesendete Mails),
  `exchange:mail-send` (Senden), `exchange:calendar-read` (Kalender).
- Im Entwicklungsmodus (`make dev`, ohne Adapter) kommen feste Testdaten aus `fixtures/testdaten.json` (für alle
  Personen gleich). `student-empty` hat dort kein Postfach. Gesendete Mails bleiben bis zum Neustart der App. Im
  Gateway-Testbetrieb antwortet der Adapter (Simulation im Adapter, `EXCHANGE_MODE=mock`); die App merkt davon nichts.

## Aufrufe

Python `await portal.adapters.exchange.<aufruf>(…)`, JavaScript `await portal.adapters.exchange.<aufruf>(req, …)`.

| Python | JavaScript | Recht | Rückgabe |
|---|---|---|---|
| `inbox(limit=20)` | `inbox(req, limit)` | `exchange:mail-read` | `Inbox`: Posteingang, neueste zuerst |
| `sent(limit=20)` | `sent(req, limit)` | `exchange:mail-read` | `SentList`: gesendete Mails, neueste zuerst |
| `send_mail(to, subject, text)` | `sendMail(req, to, subject, text)` | `exchange:mail-send` | `Accepted`: Nummer der Mail |
| `week(datum=None)` | `week(req, datum)` | `exchange:calendar-read` | `Week`: Termine Montag bis Sonntag |

Formate der Eingaben:

- `limit`: ganze Zahl von 1 bis 50 (Standard 20).
- `to`: Liste mit einer bis fünf Adressen, z. B. `["pruefungsamt@hka.example"]`.
- `subject`: 1 bis 120 Zeichen, ohne Zeilenumbruch. `text`: nur Klartext, 1 bis 5000 Zeichen.
- `datum`: ein Tag der gewünschten Woche; Python `datetime.date`, JavaScript `"JJJJ-MM-TT"`. Ohne `datum` gilt diese
  Woche.

Falsche Typen und ein `limit` außerhalb von 1 bis 50 lehnt der Client vor dem Senden ab (Python `ValueError`,
JavaScript `TypeError`). Ob eine Mail gültig ist (Empfänger, Betreff, Text), prüft der Adapter: sonst
`exchange-invalid`. Die Person hat sie selbst eingegeben, die App zeigt dann einen eigenen Text.

## Daten

`Inbox`: `items` (Liste `InboxItem`, höchstens 50, neueste zuerst).

`InboxItem`: `sender` (str, Absender; der Adapter nennt das Feld `from`), `subject` (str), `received` (str,
Zeitpunkt mit Offset, z. B. `"2026-11-30T09:15:00+01:00"`). Kein Inhalt der Mail.

`SentList`: `items` (Liste `SentItem`, höchstens 50, neueste zuerst).

`SentItem`: `id` (str), `to` (Liste str), `subject` (str), `text` (str), `sent` (str, Zeitpunkt mit Offset).

`Accepted`: `id` (str, Nummer der gesendeten Mail).

`Week`: `week_start` (str `"JJJJ-MM-TT"`, der Montag), `items` (Liste `Event`, nach Beginn sortiert).

`Event`: `start`, `end` (str, Zeitpunkt mit Offset, z. B. `"2026-11-30T09:45:00+01:00"`), `title` (str).

Zeitpunkte gelten in Europe/Berlin, mit Sommer- und Winterzeit (`+01:00` bzw. `+02:00`).

## Fehler

Alle Fehler sind `AdapterError`. Entscheiden nach `type` (Konstante aus `errors` bzw. `transport`), Text schreibt die
App. Einteilung und Standardbehandlung nicht abgefangener Fehler: `sdk/README.md`, Abschnitt „Fehler: Standard“.

Fachlich (Exchange):

| `type` (Konstante) | `status` | Bedeutung | empfohlene Reaktion |
|---|---|---|---|
| `exchange-no-mailbox` (`NO_MAILBOX`) | 404 | für die angemeldete Person gibt es kein Postfach | sagen, dass es kein Postfach gibt |
| `exchange-forbidden` (`FORBIDDEN`) | 403 | Postfach vorhanden, aber kein Zugriff (z. B. gesperrt) | sagen, dass der Zugriff gesperrt ist |
| `exchange-invalid` (`INVALID`) | 422 | Mail ungültig (Empfänger, Betreff, Text) oder Datum nicht in den Jahren 2000 bis 2099 | Eingaben prüfen lassen |

Allgemein (Konstanten in `transport`):

| `type` (Konstante) | `status` | Bedeutung | empfohlene Reaktion |
|---|---|---|---|
| `backend-unavailable` (`transport.BACKEND_UNAVAILABLE`) | 503 u. a. | Adapter nicht erreichbar, Exchange nicht angebunden (501) oder Antwort ohne eigenen `type` | später erneut |
| `backend-timeout` (`transport.BACKEND_TIMEOUT`) | 504 | Adapter oder Exchange zu langsam | später erneut |
| `contract-violation` (`transport.CONTRACT_VIOLATION`) | 502 | Antwort passt nicht zur Beschreibung | später erneut, Log prüfen |
| `no-user-context` (`transport.NO_USER_CONTEXT`) | 500 | Aufruf außerhalb einer Anfrage einer angemeldeten Person | Programmierfehler beheben |
| `scope-not-granted` (`transport.SCOPE_NOT_GRANTED`) | 403 | der App fehlt das Recht (`exchange:mail-read` usw.) im Manifest | Programmierfehler: Recht im Manifest ergänzen |

Senden wird nie wiederholt. Kommt beim Senden ein technischer Fehler, ist offen, ob die Mail angekommen ist: Die App
sagt das und verweist auf die gesendeten Mails.

## Tests

`testing.FakeExchange(daten=None, jetzt=None)` (JavaScript: `new FakeExchange(daten, { jetzt })`). Ohne `daten`
gelten die Testdaten aus `fixtures/testdaten.json`; eigene `daten` haben denselben Aufbau (`ohne_postfach`,
`gesperrt`, `posteingang` mit `vor_minuten`, `von`, `betreff`, `termine` mit `wochentag`, 0 = Montag, `beginn`, `ende`,
`titel`). `jetzt` gilt statt der Uhr (Python `datetime` mit Zeitzone, JavaScript Zeitpunkt als Text). Dazu
`install(portal)`, `uninstall()`, `calls`, `sent_items` (gesendete Mails je `sub`), `fail = (status, type)` wie bei
`FakeBwSync`. Der Fake meldet dieselben Typen wie der Adapter.

```python
from platform_sdk.adapters.exchange import errors
from platform_sdk.adapters.exchange.testing import FakeExchange

fake = FakeExchange().install(portal)
fake.fail = (403, errors.FORBIDDEN)
```

```js
const { errors } = require("../platform_sdk/adapters/exchange");
const { FakeExchange } = require("../platform_sdk/adapters/exchange/testing");
const fake = new FakeExchange().install(portal);
fake.fail = [403, errors.FORBIDDEN];
```

## Beispiele

Posteingang mit eigenem Text, wenn es kein Postfach gibt:

```python
from platform_sdk import AdapterError
from platform_sdk.adapters.exchange import errors

try:
    mails = (await portal.adapters.exchange.inbox(limit=10)).items
except AdapterError as err:
    if err.type != errors.NO_MAILBOX:
        raise
    mails = None  # Vorlage: „Für Ihr Konto gibt es kein Postfach.“
```

```js
const { AdapterError } = require("../platform_sdk");
const { errors } = require("../platform_sdk/adapters/exchange");

try {
  const { items } = await portal.adapters.exchange.inbox(req, 10);
  res.render("posteingang.html", { items });
} catch (err) {
  if (!(err instanceof AdapterError) || err.type !== errors.NO_MAILBOX) throw err;
  res.status(404).render("posteingang.html", { fehler: "Für Ihr Konto gibt es kein Postfach." });
}
```

Mail senden:

```python
accepted = await portal.adapters.exchange.send_mail(["pruefungsamt@hka.example"], "Frage", "Guten Tag, …")
```
