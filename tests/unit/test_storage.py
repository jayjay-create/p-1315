"""The storage module, on a folder of its own. All names are invented."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from urlaubskasse.model import Entry
from urlaubskasse.storage import (
    Damaged,
    NotFound,
    Outdated,
    RateNeeded,
    Storage,
    default_folder,
    new_id,
)

# What one of two running programs does: wait until both are ready, then save.
PROGRAM = """
import sys
from pathlib import Path
from urlaubskasse.storage import Storage, new_id

storage = Storage(Path(sys.argv[1]))
print("ready", flush=True)
sys.stdin.readline()
for _ in range(100):
    storage.add_entry(sys.argv[2], {"id": new_id(), "type": "expense", "title": "Eis",
        "cents": 100, "payer": "Anna", "participants": ["Anna"]})
"""


def expense(title: str, cents: int = 1000) -> Entry:
    return {
        "id": new_id(),
        "type": "expense",
        "title": title,
        "cents": cents,
        "payer": "Anna",
        "participants": ["Anna", "Ben"],
    }


class StorageTest(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name) / "Urlaubskasse"
        self.storage = Storage(self.folder)

    def bytes_of(self, settlement_id: str) -> bytes:
        return (self.folder / f"{settlement_id}.json").read_bytes()

    def test_the_folder_can_be_overridden(self) -> None:
        with mock.patch.dict("os.environ", {"URLAUBSKASSE_DIR": str(self.folder)}):
            self.assertEqual(default_folder(), self.folder)
        with mock.patch.dict("os.environ", {}, clear=True):
            self.assertEqual(default_folder(), Path.home() / "Documents" / "Urlaubskasse")

    def test_a_rate_and_kroner_are_kept_in_a_newer_version(self) -> None:
        created = self.storage.create("Bergsee", ["Anna", "Ben"])
        self.assertIn(b'"version": 1', self.bytes_of(created["id"]))
        self.assertNotIn(b"rate", self.bytes_of(created["id"]))
        entry = expense("Eis")
        entry["currency"] = "DKK"
        with self.assertRaises(Outdated):
            self.storage.add_entry(created["id"], entry)
        self.storage.set_rate(created["id"], 134000)
        self.storage.add_entry(created["id"], entry)
        self.assertIn(b'"version": 2', self.bytes_of(created["id"]))
        self.storage.rename(created["id"], "Bergsee", ["Anna", "Bruno"])
        loaded = self.storage.load(created["id"])
        self.assertEqual(loaded["rate"], 134000)
        self.assertEqual(loaded["entries"][0]["currency"], "DKK")

    def test_the_rate_stays_while_kroner_are_entered(self) -> None:
        created = self.storage.create("Bergsee", ["Anna", "Ben"], 134000)
        entry = expense("Eis")
        entry["currency"] = "DKK"
        self.storage.add_entry(created["id"], entry)
        before = self.bytes_of(created["id"])
        with self.assertRaises(RateNeeded):
            self.storage.set_rate(created["id"], None)
        self.assertEqual(self.bytes_of(created["id"]), before)
        self.storage.delete_entry(created["id"], entry["id"])
        self.storage.set_rate(created["id"], None)
        self.assertIn(b'"version": 1', self.bytes_of(created["id"]))

    def test_kroner_without_a_rate_are_a_damaged_file(self) -> None:
        created = self.storage.create("Bergsee", ["Anna", "Ben"], 134000)
        entry = expense("Eis")
        entry["currency"] = "DKK"
        self.storage.add_entry(created["id"], entry)
        path = self.folder / f"{created['id']}.json"
        sound = path.read_text(encoding="utf-8")
        for broken in (
            sound.replace('"rate": 134000', '"rate": 5'),
            sound.replace('"rate": 134000,', "").replace('"version": 2', '"version": 1'),
            sound.replace('"DKK"', '"SEK"'),
        ):
            path.write_text(broken, encoding="utf-8")
            with self.assertRaises(Damaged):
                self.storage.load(created["id"])

    def test_what_was_saved_is_loaded_again(self) -> None:
        created = self.storage.create("Bergsee", ["Anna", "Ben"])
        entry = expense("Käse & Brot")
        self.storage.add_entry(created["id"], entry)
        loaded = Storage(self.folder).load(created["id"])
        self.assertEqual(loaded["title"], "Bergsee")
        self.assertEqual(loaded["travellers"], ["Anna", "Ben"])
        self.assertEqual(loaded["entries"], [entry])
        self.assertEqual(Storage(self.folder).list(), ([loaded], []))

    def test_a_new_settlement_leaves_the_earlier_ones(self) -> None:
        first = self.storage.create("Bergsee", ["Anna", "Ben"])
        before = self.bytes_of(first["id"])
        second = self.storage.create("Bergsee", ["Anna", "Ben"])
        self.assertNotEqual(first["id"], second["id"])
        self.assertEqual(self.bytes_of(first["id"]), before)
        self.assertEqual([s["id"] for s in self.storage.list()[0]], [second["id"], first["id"]])

    def test_changing_and_deleting_touch_only_that_entry(self) -> None:
        other = self.storage.create("Meer", ["Anna", "Ben"])
        self.storage.add_entry(other["id"], expense("Boot"))
        untouched = self.bytes_of(other["id"])
        settlement = self.storage.create("Bergsee", ["Anna", "Ben"])
        first, middle, last = expense("Eins"), expense("Zwei"), expense("Drei")
        for entry in (first, middle, last):
            self.storage.add_entry(settlement["id"], entry)

        before = self.storage.load(settlement["id"])
        changed = expense("Neu", 250)
        changed["id"] = middle["id"]
        self.storage.change_entry(settlement["id"], changed)
        expected = {**before, "entries": [first, changed, last]}
        self.assertEqual(self.storage.load(settlement["id"]), expected)

        self.storage.delete_entry(settlement["id"], middle["id"])
        expected = {**before, "entries": [first, last]}
        self.assertEqual(self.storage.load(settlement["id"]), expected)
        self.assertEqual(self.bytes_of(other["id"]), untouched)
        self.assertEqual(
            sorted(p.name for p in self.folder.iterdir()),
            sorted([".lock", f"{other['id']}.json", f"{settlement['id']}.json"]),
        )
        with self.assertRaises(NotFound):
            self.storage.delete_entry(settlement["id"], middle["id"])

    def test_a_damaged_file_is_reported_and_left_unchanged(self) -> None:
        sound = self.storage.create("Bergsee", ["Anna", "Ben"])
        entry = expense("Boot")
        for content in (
            b"",
            b'{"version": 1, "id": "',
            b"\xff\xfe",
            b"[1, 2]",
            b"[" * 100000,
            b'{"version": 2}',
            self.bytes_of(sound["id"]).replace(b'"entries": []', b'"entries": [{}]'),
        ):
            with self.subTest(content=content[:30]):
                broken = self.storage.create("Meer", ["Anna", "Ben"])
                path = self.folder / f"{broken['id']}.json"
                path.write_bytes(content)
                with self.assertRaises(Damaged):
                    self.storage.load(broken["id"])
                with self.assertRaises(Damaged):
                    self.storage.add_entry(broken["id"], entry)
                with self.assertRaises(Damaged):
                    self.storage.change_entry(broken["id"], entry)
                with self.assertRaises(Damaged):
                    self.storage.delete_entry(broken["id"], entry["id"])
                settlements, damaged = self.storage.list()
                self.assertIn(path.name, damaged)
                self.assertIn(sound["id"], [s["id"] for s in settlements])
                self.assertEqual(path.read_bytes(), content)

    def test_correcting_names_changes_them_everywhere_and_nothing_else(self) -> None:
        other = self.storage.create("Meer", ["Anna", "Brnuo"])
        untouched = self.bytes_of(other["id"])
        settlement = self.storage.create("Bregsee", ["Anna", "Brnuo", "Clara"])
        paid = expense("Boot")
        paid = {**paid, "payer": "Brnuo", "participants": ["Brnuo", "Clara"]}  # type: ignore
        returned: Entry = {
            "id": new_id(),
            "type": "repayment",
            "cents": 100,
            "from": "Clara",
            "to": "Brnuo",
        }
        self.storage.add_entry(settlement["id"], paid)
        self.storage.add_entry(settlement["id"], returned)
        before = self.storage.load(settlement["id"])

        # Two names change places as well, to show that each is replaced once.
        self.storage.rename(settlement["id"], "Bergsee", ["Clara", "Bruno", "Anna"])
        expected = {
            **before,
            "title": "Bergsee",
            "travellers": ["Clara", "Bruno", "Anna"],
            "entries": [
                {**paid, "payer": "Bruno", "participants": ["Bruno", "Anna"]},
                {**returned, "from": "Anna", "to": "Bruno"},
            ],
        }
        self.assertEqual(self.storage.load(settlement["id"]), expected)
        self.assertEqual(self.bytes_of(other["id"]), untouched)

    def test_what_no_longer_fits_the_names_is_not_saved(self) -> None:
        settlement = self.storage.create("Bergsee", ["Anna", "Brnuo"])
        entry = expense("Boot")
        entry = {**entry, "participants": ["Anna", "Brnuo"]}  # type: ignore
        self.storage.add_entry(settlement["id"], entry)
        self.storage.rename(settlement["id"], "Bergsee", ["Anna", "Bruno"])
        before = self.bytes_of(settlement["id"])
        late: Entry = {**entry, "id": new_id()}  # type: ignore
        with self.assertRaises(Outdated):
            self.storage.add_entry(settlement["id"], late)
        with self.assertRaises(Outdated):
            self.storage.change_entry(settlement["id"], entry)
        with self.assertRaises(Outdated):
            self.storage.rename(settlement["id"], "Bergsee", ["Anna"])
        self.assertEqual(self.bytes_of(settlement["id"]), before)

    def test_two_programs_at_once_lose_nothing(self) -> None:
        settlement = self.storage.create("Bergsee", ["Anna", "Ben"])
        command = [sys.executable, "-B", "-c", PROGRAM, str(self.folder), settlement["id"]]
        root = Path(__file__).parents[2]
        programs = [
            subprocess.Popen(
                command, cwd=root, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
            )
            for _ in range(2)
        ]
        for program in programs:
            assert program.stdout is not None
            self.assertEqual(program.stdout.readline(), "ready\n")
        for program in programs:
            assert program.stdin is not None
            program.stdin.write("go\n")
            program.stdin.flush()
        for program in programs:
            program.communicate(timeout=60)
            self.assertEqual(program.returncode, 0)
        self.assertEqual(len(self.storage.load(settlement["id"])["entries"]), 200)

    def test_two_requests_at_once_lose_nothing(self) -> None:
        settlement = self.storage.create("Bergsee", ["Anna", "Ben"])

        def add_some() -> None:
            own = Storage(self.folder)
            for _ in range(10):
                own.add_entry(settlement["id"], expense("Eis"))

        threads = [threading.Thread(target=add_some) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(len(self.storage.load(settlement["id"])["entries"]), 40)


if __name__ == "__main__":
    unittest.main()
