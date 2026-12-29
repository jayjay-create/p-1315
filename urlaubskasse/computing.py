"""Balances and transfers, in whole cents. Pure: nothing is read or written."""

from __future__ import annotations

from collections.abc import Sequence
from typing import NamedTuple, cast

from .model import Entry, Expense, Repayment


class Transfer(NamedTuple):
    sender: str
    recipient: str
    cents: int


def shares(cents: int, participants: Sequence[str]) -> dict[str, int]:
    """Split an amount; leftover cents go one each to the first participants."""
    each, leftover = divmod(cents, len(participants))
    return {name: each + (1 if i < leftover else 0) for i, name in enumerate(participants)}


def balances(travellers: Sequence[str], entries: Sequence[Entry]) -> dict[str, int]:
    """What each traveller is owed (positive) or owes (negative)."""
    balance = {name: 0 for name in travellers}
    for entry in entries:
        if entry["type"] == "expense":
            expense = cast(Expense, entry)
            balance[expense["payer"]] += expense["cents"]
            taking_part = [name for name in travellers if name in expense["participants"]]
            for name, share in shares(expense["cents"], taking_part).items():
                balance[name] -= share
        else:
            repayment = cast(Repayment, entry)
            balance[repayment["from"]] += repayment["cents"]
            balance[repayment["to"]] -= repayment["cents"]
    return balance


def transfers(balance: dict[str, int]) -> list[Transfer]:
    """The fewest transfers after which everybody is even.

    A group of n balances adding up to zero is settled with n-1 transfers, so the
    fewest transfers come from splitting the balances into as many such groups
    as possible.
    """
    open_balances = [(name, cents) for name, cents in balance.items() if cents != 0]
    result: list[Transfer] = []
    for group in _zero_groups([cents for _, cents in open_balances]):
        result.extend(_settle_group([open_balances[i] for i in group]))
    return result


def _zero_groups(values: list[int]) -> list[list[int]]:
    """Split indices into the largest number of groups that each add up to zero."""
    size = 1 << len(values)
    total = [0] * size
    most = [0] * size  # most zero-sum groups closed while adding the members one by one
    last = [0] * size  # the member added last on the way to that number
    for mask in range(1, size):
        low = mask & -mask
        total[mask] = total[mask ^ low] + values[low.bit_length() - 1]
        best = -1
        rest = mask
        while rest:
            bit = rest & -rest
            rest ^= bit
            if most[mask ^ bit] > best:
                best = most[mask ^ bit]
                last[mask] = bit
        most[mask] = best + (1 if total[mask] == 0 else 0)

    groups: list[list[int]] = []
    mask = size - 1
    while mask:
        if total[mask] == 0:
            groups.append([])
        bit = last[mask]
        groups[-1].append(bit.bit_length() - 1)
        mask ^= bit
    return groups


def _settle_group(group: list[tuple[str, int]]) -> list[Transfer]:
    remaining = dict(group)
    result: list[Transfer] = []
    while any(remaining.values()):
        debtor = min(remaining, key=lambda name: remaining[name])
        creditor = max(remaining, key=lambda name: remaining[name])
        cents = min(-remaining[debtor], remaining[creditor])
        result.append(Transfer(debtor, creditor, cents))
        remaining[debtor] += cents
        remaining[creditor] -= cents
    return result
