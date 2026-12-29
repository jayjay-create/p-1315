"""German wording of amounts, entries and the message sent to the others."""

from __future__ import annotations

from collections.abc import Sequence

from .computing import Transfer, euro_cents
from .model import Entry, Settlement


def number(cents: int, thousands: str = "") -> str:
    """The amount as it is typed: "1234,50", or with a separator "1.234,50"."""
    whole, fraction = divmod(cents, 100)
    grouped = f"{whole:,}".replace(",", thousands)
    return f"{grouped},{fraction:02d}"


def euro(cents: int) -> str:
    return number(cents, ".") + "\u00a0€"


def kroner(cents: int) -> str:
    return number(cents, ".") + "\u00a0kr"


def amount(entry: Entry, rate: int | None) -> str:
    """The amount of an entry; kroner with what they are in euro."""
    in_euro = euro(euro_cents(entry, rate))
    return f"{kroner(entry['cents'])} = {in_euro}" if "currency" in entry else in_euro


def rate_typed(rate: int) -> str:
    """The rate as it is typed: "13,40", with up to four decimals."""
    whole, fraction = divmod(rate, 10_000)
    return f"{whole},{f'{fraction:04d}'.rstrip('0').ljust(2, '0')}"


def describe(entry: Entry, travellers: Sequence[str]) -> tuple[str, str]:
    """Heading of an entry, and who paid or gave it and for or to whom."""
    if entry["type"] == "repayment":
        return "Zurückgegeben", f"{entry['from']} an {entry['to']}"
    if len(entry["participants"]) == len(travellers):
        whom = "für alle"
    else:
        whom = "für " + ", ".join(entry["participants"])
    return entry["title"], f"{entry['payer']} hat bezahlt, {whom}"


def message(settlement: Settlement, transfers: list[Transfer]) -> str:
    """Transfers and entries as plain text."""
    lines = [settlement["title"], "", "So werden alle quitt:"]
    if not transfers:
        lines.append("Alle sind quitt.")
    for transfer in transfers:
        lines.append(f"{transfer.sender} schickt {transfer.recipient} {euro(transfer.cents)}")
    if settlement["entries"]:
        lines += ["", "Alle Einträge:"]
    for entry in settlement["entries"]:
        heading, detail = describe(entry, settlement["travellers"])
        lines.append(f"- {heading}: {amount(entry, settlement.get('rate'))} ({detail})")
    return "\n".join(lines).replace("\u00a0", " ")
