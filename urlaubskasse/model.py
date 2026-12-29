"""The shape of a settlement, and the limits every part of the program keeps to."""

from __future__ import annotations

from typing import Literal, TypedDict, Union

# The exact search for the fewest transfers doubles its work with every
# traveller; 16 is still answered at once.
MAX_TRAVELLERS = 16
MIN_TRAVELLERS = 2
MAX_CENTS = 100_000_000  # 1,000,000.00 euro
MAX_NAME = 40
MAX_TITLE = 100


class Expense(TypedDict):
    id: str
    type: Literal["expense"]
    title: str
    cents: int
    payer: str
    participants: list[str]


# "from" is a keyword, so this one cannot be written as a class.
Repayment = TypedDict(
    "Repayment",
    {"id": str, "type": Literal["repayment"], "cents": int, "from": str, "to": str},
)

Entry = Union[Expense, Repayment]


class Settlement(TypedDict):
    version: int
    id: str
    title: str
    created: str
    travellers: list[str]
    entries: list[Entry]
