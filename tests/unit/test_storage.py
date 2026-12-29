"""The storage module, on a folder of its own. All names are invented."""

from __future__ import annotations

import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from urlaubskasse.model import Entry
from urlaubskasse.storage import Damaged, NotFound, Storage, default_folder, new_id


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

        changed = expense("Neu", 250)
        changed["id"] = middle["id"]
        self.storage.change_entry(settlement["id"], changed)
        self.assertEqual(self.storage.load(settlement["id"])["entries"], [first, changed, last])

        self.storage.delete_entry(settlement["id"], middle["id"])
        self.assertEqual(self.storage.load(settlement["id"])["entries"], [first, last])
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

    def test_two_programs_at_once_lose_nothing(self) -> None:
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
