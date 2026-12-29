"""The shape of a settlement, and the limits every part of the program keeps to."""

from __future__ import annotations

from typing import Literal, TypedDict, Union

# The exact search for the fewest transfers doubles its work with every
# traveller; 16 is still answered at once.
MAX_TRAVELLERS = 16
MIN_TRAVELLERS = 2
MAX_CENTS = 100_000_000  # 1,000,000.00 in either currency
# A rate is the price of 100 Danish kroner in ten-thousandths of a euro. The limits
# refuse a rate typed the other way round, as kroner for one euro.
MIN_RATE = 100_000  # 10 euro
MAX_RATE = 200_000  # 20 euro
KRONER = "DKK"
MAX_NAME = 40
MAX_TITLE = 100


class _Currency(TypedDict, total=False):
    currency: Literal["DKK"]  # absent means euro


class Expense(_Currency):
    id: str
    type: Literal["expense"]
    title: str
    cents: int
    payer: str
    participants: list[str]


# "from" is a keyword, so this one cannot be written as a class.
_Repayment = TypedDict(
    "_Repayment",
    {"id": str, "type": Literal["repayment"], "cents": int, "from": str, "to": str},
)


class Repayment(_Repayment, total=False):
    currency: Literal["DKK"]


Entry = Union[Expense, Repayment]


class _Rate(TypedDict, total=False):
    rate: int


class Settlement(_Rate):
    version: int
    id: str
    title: str
    created: str
    travellers: list[str]
    entries: list[Entry]
