"""The HTTP interface, bound to this computer only."""

from __future__ import annotations

import json
import re
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from typing import Any, Callable

from . import computing, forms, texts
from .model import Entry, Settlement
from .storage import Damaged, NotFound, Outdated, RateNeeded, Storage, new_id

HOST = "127.0.0.1"
MAX_BODY = 64 * 1024

_PAGE = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}
_HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": (
        "default-src 'self'; img-src data:; base-uri 'none'; form-action 'none'; "
        "frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}
_SETTLEMENTS = re.compile(r"/api/settlements")
_SETTLEMENT = re.compile(r"/api/settlements/([0-9a-f]{32})")
_RATE = re.compile(r"/api/settlements/([0-9a-f]{32})/rate")
_ENTRIES = re.compile(r"/api/settlements/([0-9a-f]{32})/entries")
_ENTRY = re.compile(r"/api/settlements/([0-9a-f]{32})/entries/([0-9a-f]{32})")


def summary(settlement: Settlement) -> dict[str, Any]:
    year, month, day = (settlement["created"][:10].split("-") + ["", ""])[:3]
    return {
        "id": settlement["id"],
        "title": settlement["title"],
        "travellers": settlement["travellers"],
        "created": f"{day}.{month}.{year}",
    }


def view(settlement: Settlement) -> dict[str, Any]:
    """Everything the page shows of one settlement."""
    travellers = settlement["travellers"]
    rate = settlement.get("rate")
    transfers = computing.transfers(computing.balances(travellers, settlement["entries"], rate))
    entries: list[dict[str, Any]] = []
    for entry in settlement["entries"]:
        shown: dict[str, Any] = dict(entry)
        shown["amount"] = texts.amount(entry, rate)
        shown["typed"] = texts.number(entry["cents"])
        shown["heading"], shown["detail"] = texts.describe(entry, travellers)
        entries.append(shown)
    return {
        **summary(settlement),
        "rate": "" if rate is None else texts.rate_typed(rate),
        "entries": entries,
        "transfers": [
            {"from": t.sender, "to": t.recipient, "amount": texts.euro(t.cents)} for t in transfers
        ],
        "text": texts.message(settlement, transfers),
    }


class Server(ThreadingHTTPServer):
    def __init__(self, storage: Storage) -> None:
        super().__init__((HOST, 0), Handler)
        self.storage = storage
        # Only the address the program opens and prints holds this, so another
        # account on this computer cannot read or change anything.
        self.path = f"/{secrets.token_urlsafe(16)}/"

    @property
    def url(self) -> str:
        return f"http://{HOST}:{self.server_port}{self.path}"


class Handler(BaseHTTPRequestHandler):
    server: Server
    timeout = 30

    def do_GET(self) -> None:
        self._handle(self._get)

    def do_POST(self) -> None:
        self._handle(self._post, changes=True)

    def do_PUT(self) -> None:
        self._handle(self._put, changes=True)

    def do_DELETE(self) -> None:
        self._handle(self._delete, changes=True)

    def log_message(self, format: str, *args: Any) -> None:
        """Nothing is logged: the terminal window shows only how to end the program."""

    def _handle(self, action: Callable[[], None], changes: bool = False) -> None:
        if not self._ours(changes):
            self._error(
                403,
                ["Kein Zugang. Nimm die ganze Adresse aus dem Terminal-Fenster der Urlaubskasse."],
            )
            return
        # From here on the path as it is below the secret one.
        self.path = self.path[len(self.server.path) - 1 :]
        try:
            action()
        except forms.Invalid as error:
            self._error(400, error.messages)
        except NotFound:
            self._error(404, ["Das gibt es nicht (mehr). Lade die Seite neu."])
        except Outdated:
            self._error(409, ["Die Abrechnung wurde inzwischen geändert. Lade die Seite neu."])
        except RateNeeded:
            self._error(
                400,
                ["Es sind Beträge in Kronen eingetragen. Ohne Kurs geht es nicht."],
            )
        except Damaged as error:
            self._error(
                409,
                [f"Die Datei {error.path.name} ist beschädigt. Sie wurde nicht verändert."],
            )
        except PermissionError:
            self._error(
                500,
                [
                    f"Kein Zugriff auf den Ordner {self.server.storage.folder}. Erlaube ihn in "
                    "den Systemeinstellungen unter „Datenschutz & Sicherheit“ für das Terminal."
                ],
            )
        except OSError as error:
            self._error(500, [f"Das Speichern oder Lesen ging nicht: {error.strerror}."])

    def _ours(self, changes: bool) -> bool:
        """Refuse what does not come from the page this run of the program opened.

        The secret path keeps out whoever was not given the address. Host and
        Origin keep out other web pages open in the browser. The Host is checked on
        reading too: a foreign name that resolves to this computer would otherwise
        let its page read the settlements.
        """
        # The request line is read as Latin-1, so this gives back its bytes.
        start = self.path[: len(self.server.path)].encode("latin-1")
        if not secrets.compare_digest(start, self.server.path.encode("ascii")):
            return False
        port = self.server.server_port
        host = self.headers.get("Host", "")
        if host not in (f"{HOST}:{port}", f"localhost:{port}"):
            return False
        return not changes or self.headers.get("Origin") == f"http://{host}"

    def _get(self) -> None:
        if self.path in _PAGE:
            name, content_type = _PAGE[self.path]
            page = resources.files(__package__) / "page" / name
            self._send(200, content_type, page.read_bytes())
        elif _SETTLEMENTS.fullmatch(self.path):
            settlements, damaged = self.server.storage.list()
            self._json(
                200,
                {
                    "settlements": [summary(s) for s in settlements],
                    "damaged": damaged,
                    "folder": str(self.server.storage.folder),
                },
            )
        elif match := _SETTLEMENT.fullmatch(self.path):
            self._json(200, view(self.server.storage.load(match[1])))
        else:
            raise NotFound(self.path)

    def _post(self) -> None:
        storage = self.server.storage
        if _SETTLEMENTS.fullmatch(self.path):
            title, travellers, rate = forms.new_settlement(self._body())
            self._json(201, view(storage.create(title, travellers, rate)))
        elif match := _ENTRIES.fullmatch(self.path):
            entry = self._entry(match[1], new_id())
            self._json(201, view(storage.add_entry(match[1], entry)))
        else:
            raise NotFound(self.path)

    def _put(self) -> None:
        storage = self.server.storage
        if match := _SETTLEMENT.fullmatch(self.path):
            count = len(storage.load(match[1])["travellers"])
            title, travellers = forms.names(self._body(), count)
            self._json(200, view(storage.rename(match[1], title, travellers)))
        elif match := _RATE.fullmatch(self.path):
            data = self._body()
            typed = forms.line(data.get("rate") if isinstance(data, dict) else None)
            self._json(200, view(storage.set_rate(match[1], forms.rate(typed))))
        elif match := _ENTRY.fullmatch(self.path):
            entry = self._entry(match[1], match[2])
            self._json(200, view(storage.change_entry(match[1], entry)))
        else:
            raise NotFound(self.path)

    def _delete(self) -> None:
        match = _ENTRY.fullmatch(self.path)
        if not match:
            raise NotFound(self.path)
        self._json(200, view(self.server.storage.delete_entry(match[1], match[2])))

    def _entry(self, settlement_id: str, entry_id: str) -> Entry:
        data = self._body()
        # Storage checks the entry again under its lock, should the names change meanwhile.
        settlement = self.server.storage.load(settlement_id)
        return forms.entry(data, settlement["travellers"], entry_id, "rate" in settlement)

    def _body(self) -> Any:
        try:
            length = int(self.headers.get("Content-Length", ""))
            if not 0 <= length <= MAX_BODY:
                raise ValueError
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, RecursionError):
            raise forms.Invalid(["Die Eingabe war unlesbar oder zu lang."]) from None

    def _error(self, status: int, messages: list[str]) -> None:
        self._json(status, {"errors": messages})

    def _json(self, status: int, data: Any) -> None:
        body = json.dumps(data).encode("ascii")
        self._send(status, "application/json", body)

    def _send(self, status: int, content_type: str, body: bytes) -> None:
        headers: list[tuple[str, str]] = [
            ("Content-Type", content_type),
            ("Content-Length", str(len(body))),
            *_HEADERS.items(),
        ]
        self.send_response(status)
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)
