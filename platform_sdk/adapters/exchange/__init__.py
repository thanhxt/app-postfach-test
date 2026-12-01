"""Exchange (Mail und Kalender der angemeldeten Person). Beschreibung: README.md in diesem Ordner."""

from . import errors
from .client import ExchangeClient

__all__ = ["ExchangeClient", "errors"]
