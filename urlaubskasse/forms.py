"""Turn what was typed into a settlement or an entry, or say in German what is missing."""

from __future__ import annotations

import re
from typing import Any

from .model import (
    MAX_CENTS,
    MAX_NAME,
    MAX_TITLE,
    MAX_TRAVELLERS,
    MIN_TRAVELLERS,
    Entry,
)


class Invalid(Exception):
    """Input that is refused; `messages` is shown to the person."""

    def __init__(self, messages: list[str]) -> None:
        super().__init__(" ".join(messages))
        self.messages = messages


# "1.234,56" with dots between the thousands, or "12", "12,5" and "12.50".
_THOUSANDS = re.compile(r"([0-9]{1,3}(?:\.[0-9]{3})+)(?:,([0-9]{1,2}))?")
_PLAIN = re.compile(r"([0-9]+)(?:[,.]([0-9]{1,2}))?")


def cents(typed: str) -> int:
    text = typed.replace("€", "").strip()
    if not text:
        raise Invalid(["Der Betrag fehlt."])
    match = _THOUSANDS.fullmatch(text) or _PLAIN.fullmatch(text)
    if match is None:
        raise Invalid(["Der Betrag ist keine Zahl in Euro, zum Beispiel 12,50."])
    whole, fraction = match.group(1).replace(".", "").lstrip("0"), match.group(2) or ""
    if len(whole) > len(str(MAX_CENTS)):
        value = MAX_CENTS + 1  # far too large, and too long to convert
    else:
        value = int(whole or "0") * 100 + int(fraction.ljust(2, "0"))
    if value == 0:
        raise Invalid(["Der Betrag muss größer als 0 sein."])
    if value > MAX_CENTS:
        raise Invalid(["Der Betrag ist zu groß (höchstens 1.000.000 €)."])
    return value


def line(value: Any) -> str:
    """One line of text: outer and repeated spaces and line breaks removed."""
    if not isinstance(value, str):
        return ""
    printable = "".join(c for c in value if not "\ud800" <= c <= "\udfff")
    return " ".join(printable.split())


def settlement(data: Any) -> tuple[str, list[str]]:
    data = data if isinstance(data, dict) else {}
    title = line(data.get("title"))
    raw = data.get("travellers")
    travellers = [name for name in map(line, raw if isinstance(raw, list) else []) if name]
    messages = []
    if not title:
        messages.append("Der Name der Reise fehlt.")
    elif len(title) > MAX_TITLE:
        messages.append(f"Der Name der Reise ist länger als {MAX_TITLE} Zeichen.")
    if len(travellers) < MIN_TRAVELLERS:
        messages.append("Es fehlen Namen: mindestens zwei Reisende, einer pro Zeile.")
    elif len(travellers) > MAX_TRAVELLERS:
        messages.append(f"Höchstens {MAX_TRAVELLERS} Reisende sind möglich.")
    if any(len(name) > MAX_NAME for name in travellers):
        messages.append(f"Ein Name ist länger als {MAX_NAME} Zeichen.")
    if len({name.casefold() for name in travellers}) != len(travellers):
        messages.append("Ein Name kommt doppelt vor.")
    if messages:
        raise Invalid(messages)
    return title, travellers


def names(data: Any, count: int) -> tuple[str, list[str]]:
    """Corrected title and names of a settlement that has `count` travellers."""
    title, travellers = settlement(data)
    if len(travellers) != count:
        raise Invalid([f"Es müssen {count} Namen bleiben, keiner darf leer sein."])
    return title, travellers


def entry(data: Any, travellers: list[str], entry_id: str) -> Entry:
    data = data if isinstance(data, dict) else {}
    messages: list[str] = []
    amount = 0
    try:
        amount = cents(line(data.get("amount")))
    except Invalid as error:
        messages.extend(error.messages)

    if data.get("type") == "repayment":
        sender, recipient = data.get("from"), data.get("to")
        if sender not in travellers:
            messages.append("Wähle, wer zurückgegeben hat.")
        if recipient not in travellers:
            messages.append("Wähle, wer das Geld bekommen hat.")
        elif sender == recipient:
            messages.append("Zurückgeben geht nur an eine andere Person.")
        if messages:
            raise Invalid(messages)
        return {
            "id": entry_id,
            "type": "repayment",
            "cents": amount,
            "from": str(sender),
            "to": str(recipient),
        }

    if data.get("type") != "expense":
        raise Invalid(["Diese Art von Eintrag gibt es nicht."])
    title, payer, chosen = line(data.get("title")), data.get("payer"), data.get("participants")
    chosen = chosen if isinstance(chosen, list) else []
    participants = [name for name in travellers if name in chosen]
    if not title:
        messages.append("Es fehlt, wofür bezahlt wurde.")
    elif len(title) > MAX_TITLE:
        messages.append(f"„Wofür“ ist länger als {MAX_TITLE} Zeichen.")
    if payer not in travellers:
        messages.append("Wähle, wer bezahlt hat.")
    if not participants:
        messages.append("Niemand ist ausgewählt: für wen war die Ausgabe?")
    if messages:
        raise Invalid(messages)
    return {
        "id": entry_id,
        "type": "expense",
        "title": title,
        "cents": amount,
        "payer": str(payer),
        "participants": participants,
    }
