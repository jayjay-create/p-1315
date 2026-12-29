"""Settlements as files: one JSON file each, in one folder.

A file is only ever replaced as a whole, and only after it has been read and
found sound, so a damaged file stays as it is. A lock file keeps two running
programs, or two requests, from overwriting each other's changes.
"""

from __future__ import annotations

import builtins
import contextlib
import fcntl
import json
import os
import re
import tempfile
import uuid
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any

from .model import (
    KRONER,
    MAX_CENTS,
    MAX_NAME,
    MAX_RATE,
    MAX_TITLE,
    MAX_TRAVELLERS,
    MIN_RATE,
    MIN_TRAVELLERS,
    Entry,
    Settlement,
)

FOLDER_VARIABLE = "URLAUBSKASSE_DIR"
# A settlement with a rate is written as version 2, so that a program that knows no
# kroner reports the file as damaged instead of counting them as euro.
VERSION = 1
VERSION_WITH_RATE = 2
_ID = re.compile(r"[0-9a-f]{32}")


class Damaged(Exception):
    """A data file that cannot be read as a settlement."""

    def __init__(self, path: Path) -> None:
        super().__init__(str(path))
        self.path = path


class NotFound(Exception):
    """There is no such settlement or entry."""


class Outdated(Exception):
    """A change that no longer fits the settlement."""


class RateNeeded(Exception):
    """The rate cannot be removed while amounts in kroner are entered."""


def default_folder() -> Path:
    override = os.environ.get(FOLDER_VARIABLE)
    if override:
        return Path(override).expanduser()
    return Path.home() / "Documents" / "Urlaubskasse"


def new_id() -> str:
    return uuid.uuid4().hex


class Storage:
    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def list(self) -> tuple[builtins.list[Settlement], builtins.list[str]]:
        """All sound settlements, newest first, and the names of damaged files."""
        try:
            names = os.listdir(self.folder)
        except FileNotFoundError:
            return [], []
        settlements: list[Settlement] = []
        damaged: list[str] = []
        for name in sorted(names):
            # Names with a leading dot are the lock, half-written files and macOS's own.
            if name.startswith(".") or not name.endswith(".json"):
                continue
            try:
                settlements.append(self._read(self.folder / name))
            except Damaged:
                damaged.append(name)
        settlements.sort(key=lambda s: s["created"], reverse=True)
        return settlements, damaged

    def load(self, settlement_id: str) -> Settlement:
        if not _ID.fullmatch(settlement_id):
            raise NotFound(settlement_id)
        path = self.folder / f"{settlement_id}.json"
        if not os.path.lexists(path):
            raise NotFound(settlement_id)
        return self._read(path)

    def create(
        self, title: str, travellers: builtins.list[str], rate: int | None = None
    ) -> Settlement:
        settlement: Settlement = {
            "version": VERSION,
            "id": new_id(),
            "title": title,
            "created": datetime.now().isoformat(timespec="microseconds"),
            "travellers": travellers,
            "entries": [],
        }
        _with_rate(settlement, rate)
        with self._locked():
            self._write(settlement)
        return settlement

    def rename(self, settlement_id: str, title: str, travellers: builtins.list[str]) -> Settlement:
        """Correct the title and names; each traveller keeps their place in the list."""
        with self._locked():
            settlement = self.load(settlement_id)
            if len(travellers) != len(settlement["travellers"]):
                raise Outdated(settlement_id)
            names = dict(zip(settlement["travellers"], travellers))
            for entry in settlement["entries"]:
                if entry["type"] == "expense":
                    entry["payer"] = names[entry["payer"]]
                    entry["participants"] = [names[name] for name in entry["participants"]]
                else:
                    entry["from"], entry["to"] = names[entry["from"]], names[entry["to"]]
            settlement["title"], settlement["travellers"] = title, travellers
            self._write(settlement)
        return settlement

    def set_rate(self, settlement_id: str, rate: int | None) -> Settlement:
        with self._locked():
            settlement = self.load(settlement_id)
            if rate is None and any("currency" in entry for entry in settlement["entries"]):
                raise RateNeeded(settlement_id)
            _with_rate(settlement, rate)
            self._write(settlement)
        return settlement

    def add_entry(self, settlement_id: str, entry: Entry) -> Settlement:
        with self._locked():
            settlement = self.load(settlement_id)
            _fits(entry, settlement)
            settlement["entries"].append(entry)
            self._write(settlement)
        return settlement

    def change_entry(self, settlement_id: str, entry: Entry) -> Settlement:
        """Replace the entry that has the same id."""
        with self._locked():
            settlement = self.load(settlement_id)
            position = _position(settlement, entry["id"])
            _fits(entry, settlement)
            settlement["entries"][position] = entry
            self._write(settlement)
        return settlement

    def delete_entry(self, settlement_id: str, entry_id: str) -> Settlement:
        with self._locked():
            settlement = self.load(settlement_id)
            del settlement["entries"][_position(settlement, entry_id)]
            self._write(settlement)
        return settlement

    @contextlib.contextmanager
    def _locked(self) -> Iterator[None]:
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        with open(self.folder / ".lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            yield

    def _write(self, settlement: Settlement) -> None:
        path = self.folder / f"{settlement['id']}.json"
        handle, temporary = tempfile.mkstemp(dir=self.folder, prefix=".", suffix=".tmp")
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as file:
                json.dump(settlement, file, ensure_ascii=False, indent=2)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary, path)
        finally:
            with contextlib.suppress(FileNotFoundError):
                os.remove(temporary)
        folder = os.open(self.folder, os.O_RDONLY)
        try:
            os.fsync(folder)
        finally:
            os.close(folder)

    def _read(self, path: Path) -> Settlement:
        try:
            with open(path, encoding="utf-8") as file:
                data = json.load(file)
        except PermissionError:
            raise
        except (OSError, ValueError, RecursionError) as error:
            raise Damaged(path) from error
        settlement = _checked(data)
        if settlement is None or f"{settlement['id']}.json" != path.name:
            raise Damaged(path)
        return settlement


def _with_rate(settlement: Settlement, rate: int | None) -> None:
    if rate is None:
        settlement.pop("rate", None)
        settlement["version"] = VERSION
    else:
        settlement["rate"] = rate
        settlement["version"] = VERSION_WITH_RATE


def _position(settlement: Settlement, entry_id: str) -> int:
    for position, entry in enumerate(settlement["entries"]):
        if entry["id"] == entry_id:
            return position
    raise NotFound(entry_id)


def _fits(entry: Entry, settlement: Settlement) -> None:
    # Names or rate may have changed since the entry was checked against them.
    if not _entry(entry, settlement["travellers"], "rate" in settlement):
        raise Outdated(settlement["id"])


def _text(value: Any, limit: int) -> bool:
    if not isinstance(value, str) or not 0 < len(value) <= limit:
        return False
    # A lone surrogate can come out of JSON but cannot be written back.
    return not any("\ud800" <= character <= "\udfff" for character in value)


def _names(value: Any, least: int) -> bool:
    return (
        isinstance(value, list)
        and least <= len(value) <= MAX_TRAVELLERS
        and all(_text(name, MAX_NAME) for name in value)
        and len(set(value)) == len(value)
    )


def _entry(entry: Any, travellers: list[str], has_rate: bool) -> bool:
    if not isinstance(entry, dict) or not isinstance(entry.get("id"), str):
        return False
    cents = entry.get("cents")
    if type(cents) is not int or not 0 < cents <= MAX_CENTS:
        return False
    if "currency" in entry and not (has_rate and entry["currency"] == KRONER):
        return False
    if entry.get("type") == "expense":
        participants = entry.get("participants")
        return (
            _text(entry.get("title"), MAX_TITLE)
            and entry.get("payer") in travellers
            and _names(participants, 1)
            and all(name in travellers for name in participants or [])
        )
    if entry.get("type") == "repayment":
        sender, recipient = entry.get("from"), entry.get("to")
        return sender in travellers and recipient in travellers and sender != recipient
    return False


def _checked(data: Any) -> Settlement | None:
    """The data as a settlement, or None where it is not one this version knows."""
    if not isinstance(data, dict):
        return None
    has_rate = "rate" in data
    if data.get("version") != (VERSION_WITH_RATE if has_rate else VERSION):
        return None
    if has_rate and not (type(data["rate"]) is int and MIN_RATE <= data["rate"] <= MAX_RATE):
        return None
    travellers, entries = data.get("travellers"), data.get("entries")
    if not (
        isinstance(data.get("id"), str)
        and _ID.fullmatch(data["id"])
        and _text(data.get("title"), MAX_TITLE)
        and isinstance(data.get("created"), str)
        and isinstance(travellers, list)
        and _names(travellers, MIN_TRAVELLERS)
        and isinstance(entries, list)
        and all(_entry(entry, travellers, has_rate) for entry in entries)
        and len({entry["id"] for entry in entries}) == len(entries)
    ):
        return None
    return data  # type: ignore[return-value]
