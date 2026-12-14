"""Erkennung eines erschöpften Anthropic-Budgets (Ausgabenlimit oder Guthaben).

Hintergrund (Lauf 10.12.2026): Nach Erreichen des Ausgabenlimits lief die Recherche weiter, setzte rund 300
weitere Aufrufe ab und verwarf 17 Firmen als «Fehler». Ein solcher Fehler ist nicht vorübergehend: Der Lauf muss
sofort sauber enden, die nicht bearbeiteten Firmen bleiben für den nächsten Lauf in der Warteschlange.
"""

from __future__ import annotations

# Typische Meldungen der Anthropic-API, wenn kein Budget mehr da ist
BUDGET_MUSTER = (
    "usage limits",            # «You have reached your specified API usage limits»
    "credit balance is too low",
    "credit balance",
    "insufficient credit",
    "billing_error",
)


class BudgetErschoepft(BaseException):
    """Ausgabenlimit oder Guthaben bei Anthropic erschöpft.

    Bewusst von BaseException abgeleitet: Die Rechercheschritte fangen Fehler einzelner Seiten oder Firmen mit
    `except Exception` ab, damit ein Fehler den Lauf nicht abbricht. Dieser Fehler soll genau das tun.
    """


def ist_budgetfehler(e: BaseException | str) -> bool:
    msg = str(e).lower()
    return any(m in msg for m in BUDGET_MUSTER)


def pruefe_budget(e: BaseException) -> None:
    """Wirft BudgetErschoepft, wenn `e` ein erschöpftes Budget meldet; sonst nichts."""
    if isinstance(e, BudgetErschoepft):
        raise e
    if ist_budgetfehler(e):
        raise BudgetErschoepft(str(e)) from e
