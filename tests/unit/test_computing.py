"""The computing module. All names are invented."""

from __future__ import annotations

import itertools
import random
import unittest

from urlaubskasse.computing import Transfer, balances, euro_cents, shares, transfers
from urlaubskasse.model import Entry

NAMES = ["Anna", "Ben", "Clara", "David", "Emil", "Frieda"]


def expense(cents: int, payer: str, participants: list[str]) -> Entry:
    return {
        "id": "x",
        "type": "expense",
        "title": "Einkauf",
        "cents": cents,
        "payer": payer,
        "participants": participants,
    }


def after(balance: dict[str, int], proposed: list[Transfer]) -> dict[str, int]:
    result = dict(balance)
    for transfer in proposed:
        assert transfer.cents > 0
        result[transfer.sender] += transfer.cents
        result[transfer.recipient] -= transfer.cents
    return result


def most_zero_groups(values: list[int]) -> int:
    """Brute force: the most groups summing to zero that the values split into."""
    if not values:
        return 0
    first, others = values[0], values[1:]
    best = 0
    for size in range(len(others) + 1):
        for chosen in itertools.combinations(range(len(others)), size):
            if first + sum(others[i] for i in chosen) == 0:
                rest = [v for i, v in enumerate(others) if i not in chosen]
                best = max(best, 1 + most_zero_groups(rest))
    return best


class Kroner(unittest.TestCase):
    def kroner(self, cents: int) -> Entry:
        entry = expense(cents, "Anna", ["Anna", "Ben"])
        entry["currency"] = "DKK"
        return entry

    def test_counts_at_the_rate_rounded_half_up(self) -> None:
        # 200,00 kr at 13,40 are 26,80; 1,25 kr at 14,00 are 17,5 cents.
        self.assertEqual(euro_cents(self.kroner(20000), 134000), 2680)
        self.assertEqual(euro_cents(self.kroner(125), 140000), 18)
        # 100,5 cents: rounding half to even would give 100.
        self.assertEqual(euro_cents(self.kroner(750), 134000), 101)
        self.assertEqual(euro_cents(expense(125, "Anna", ["Ben"]), 140000), 125)

    def test_the_rate_moves_kroner_and_leaves_euro_alone(self) -> None:
        entries = [self.kroner(20000), expense(1000, "Ben", ["Anna", "Ben"])]
        names = ["Anna", "Ben"]
        self.assertEqual(balances(names, entries, 134000), {"Anna": 840, "Ben": -840})
        self.assertEqual(balances(names, entries, 150000), {"Anna": 1000, "Ben": -1000})


class Shares(unittest.TestCase):
    def test_shares_add_up_to_the_amount(self) -> None:
        for cents in (1, 2, 100, 1000, 3799, 99999):
            for count in range(1, len(NAMES) + 1):
                split = shares(cents, NAMES[:count])
                self.assertEqual(sum(split.values()), cents)
                self.assertLessEqual(max(split.values()) - min(split.values()), 1)

    def test_leftover_cents_are_handed_out_one_each(self) -> None:
        self.assertEqual(shares(1001, NAMES[:3]), {"Anna": 334, "Ben": 334, "Clara": 333})


class Balances(unittest.TestCase):
    def test_balances_add_up_to_zero(self) -> None:
        entries: list[Entry] = [
            expense(12641, "Anna", NAMES),
            expense(3800, "Ben", NAMES[:4]),
            expense(3001, "Clara", ["David", "Emil"]),
            {"id": "r", "type": "repayment", "cents": 2000, "from": "Frieda", "to": "Anna"},
        ]
        self.assertEqual(sum(balances(NAMES, entries).values()), 0)

    def test_a_repayment_lowers_what_is_owed(self) -> None:
        entries: list[Entry] = [expense(2000, "Anna", ["Anna", "Ben"])]
        self.assertEqual(balances(NAMES[:2], entries), {"Anna": 1000, "Ben": -1000})
        entries.append({"id": "r", "type": "repayment", "cents": 400, "from": "Ben", "to": "Anna"})
        self.assertEqual(balances(NAMES[:2], entries), {"Anna": 600, "Ben": -600})

    def test_a_payer_outside_the_participants_is_owed_the_full_amount(self) -> None:
        balance = balances(NAMES[:3], [expense(3000, "Clara", ["Anna", "Ben"])])
        self.assertEqual(balance, {"Anna": -1500, "Ben": -1500, "Clara": 3000})


class Transfers(unittest.TestCase):
    def test_everybody_even_needs_no_transfer(self) -> None:
        self.assertEqual(transfers({name: 0 for name in NAMES}), [])

    def test_fewer_than_greedy_matching_needs(self) -> None:
        # Largest debtor to largest creditor takes 4 transfers here; 3 are enough.
        balance = {"Anna": 500, "Ben": 400, "Clara": -400, "David": -300, "Emil": -200}
        proposed = transfers(balance)
        self.assertEqual(len(proposed), 3)
        self.assertEqual(set(after(balance, proposed).values()), {0})

    def test_everybody_ends_at_zero_with_the_smallest_number(self) -> None:
        chance = random.Random(1)
        for _ in range(300):
            values = [chance.randint(-4, 4) * 100 for _ in range(chance.randint(1, 6))]
            values.append(-sum(values))
            balance = {f"P{i}": value for i, value in enumerate(values)}
            proposed = transfers(balance)
            self.assertEqual(set(after(balance, proposed).values()), {0}, values)
            nonzero = [v for v in values if v]
            self.assertEqual(len(proposed), len(nonzero) - most_zero_groups(nonzero), values)


if __name__ == "__main__":
    unittest.main()
