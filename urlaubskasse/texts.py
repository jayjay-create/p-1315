"""German wording of amounts, entries and the message sent to the others."""

from __future__ import annotations

from collections.abc import Sequence
from typing import cast

from .computing import Transfer
from .model import Expense, Repayment, Settlement


def euro(cents: int) -> str:
    whole, fraction = divmod(cents, 100)
    grouped = f"{whole:,}".replace(",", ".")
    return f"{grouped},{fraction:02d}\u00a0€"


def for_whom(participants: Sequence[str], travellers: Sequence[str]) -> str:
    if len(participants) == len(travellers):
        return "für alle"
    return "für " + ", ".join(participants)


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
        if entry["type"] == "expense":
            expense = cast(Expense, entry)
            whom = for_whom(expense["participants"], settlement["travellers"])
            lines.append(
                f"- {expense['title']}: {euro(expense['cents'])} "
                f"({expense['payer']} hat bezahlt, {whom})"
            )
        else:
            repayment = cast(Repayment, entry)
            lines.append(
                f"- Zurückgegeben: {euro(repayment['cents'])} "
                f"({repayment['from']} an {repayment['to']})"
            )
    return "\n".join(lines).replace("\u00a0", " ")
