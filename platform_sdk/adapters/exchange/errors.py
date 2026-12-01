"""Exchange: Fehlertypen (``AdapterError.type``).

Nur Konstanten. Bedeutung und typische Reaktion stehen in ``README.md`` (Abschnitt „Fehler“); allgemeine Typen
(``backend-unavailable`` usw.) in ``platform_sdk.adapters.transport``.
"""

from __future__ import annotations

NO_MAILBOX = "exchange-no-mailbox"  # 404: für die angemeldete Person gibt es kein Postfach
FORBIDDEN = "exchange-forbidden"  # 403: Postfach vorhanden, aber kein Zugriff (z. B. gesperrt)
INVALID = "exchange-invalid"  # 422: Mail ungültig (Empfänger, Betreff, Text) oder Datum nicht in 2000 bis 2099
