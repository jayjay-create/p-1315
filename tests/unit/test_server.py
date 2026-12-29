"""The HTTP interface, on a folder of its own. All names are invented."""

from __future__ import annotations

import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from urlaubskasse.server import Server
from urlaubskasse.storage import Storage


class ServerTest(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.server = Server(Storage(self.folder))
        threading.Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.own = f"127.0.0.1:{self.server.server_port}"
        # The path of the address the program opens, without its last slash.
        self.secret = urlsplit(self.server.url).path.rstrip("/")

    def request(
        self,
        method: str,
        path: str,
        data: Any = None,
        headers: dict[str, str] | None = None,
        body: bytes | None = None,
        secret: str | None = None,
    ) -> tuple[int, Any]:
        if headers is None:
            headers = {"Host": self.own, "Origin": f"http://{self.own}"}
        if data is not None:
            body = json.dumps(data).encode()
        connection = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=10)
        self.addCleanup(connection.close)
        path = (self.secret if secret is None else secret) + path
        connection.putrequest(method, path, skip_host=True)
        for name, value in headers.items():
            connection.putheader(name, value)
        if body is not None:
            connection.putheader("Content-Length", str(len(body)))
        connection.endheaders(body)
        response = connection.getresponse()
        content = response.read()
        if response.headers["Content-Type"] == "application/json":
            return response.status, json.loads(content)
        return response.status, content

    def create(self) -> str:
        status, answer = self.request(
            "POST", "/api/settlements", {"title": "Bergsee", "travellers": ["Anna", "Ben", ""]}
        )
        self.assertEqual(status, 201)
        return str(answer["id"])

    def saved(self) -> dict[str, bytes]:
        return {path.name: path.read_bytes() for path in self.folder.glob("*.json")}

    def expense(self, **changes: Any) -> dict[str, Any]:
        return {
            "type": "expense",
            "amount": "12,50",
            "title": "Boot",
            "payer": "Anna",
            "participants": ["Anna", "Ben"],
            **changes,
        }

    def test_kroner_are_settled_in_euro_at_the_rate(self) -> None:
        one = f"/api/settlements/{self.create()}"
        kroner = self.expense(amount="200 kr", currency="DKK")
        before = self.saved()
        status, answer = self.request("POST", f"{one}/entries", kroner)
        self.assertEqual(status, 400)
        self.assertEqual(self.saved(), before)
        for implausible in ("7,46", "746", "abc", "13,40001"):
            status, answer = self.request("PUT", f"{one}/rate", {"rate": implausible})
            self.assertEqual(status, 400, implausible)
        self.assertEqual(self.saved(), before)

        status, answer = self.request("PUT", f"{one}/rate", {"rate": "13,4"})
        self.assertEqual((status, answer["rate"]), (200, "13,40"))
        status, answer = self.request("POST", f"{one}/entries", kroner)
        self.assertEqual(status, 201)
        self.assertEqual(answer["entries"][0]["typed"], "200,00")
        self.assertIn("Ben schickt Anna 13,40 €", answer["text"])
        self.assertIn("- Boot: 200,00 kr = 26,80 € (", answer["text"])
        status, answer = self.request("PUT", f"{one}/rate", {"rate": "15"})
        self.assertIn("Ben schickt Anna 15,00 €", answer["text"])
        status, answer = self.request("PUT", f"{one}/rate", {"rate": ""})
        self.assertEqual(status, 400)
        status, answer = self.request("POST", f"{one}/entries", self.expense(currency="SEK"))
        self.assertEqual(status, 400)

    def test_a_rate_given_at_the_start(self) -> None:
        data = {"title": "Meer", "travellers": ["Anna", "Ben"], "rate": "1"}
        status, answer = self.request("POST", "/api/settlements", data)
        self.assertEqual((status, self.saved()), (400, {}))
        status, answer = self.request("POST", "/api/settlements", {**data, "rate": "13,40"})
        self.assertEqual((status, answer["rate"]), (201, "13,40"))

    def test_enter_change_delete(self) -> None:
        base = f"/api/settlements/{self.create()}/entries"
        status, answer = self.request("POST", base, self.expense(amount=" 1.234,5 € "))
        self.assertEqual(status, 201)
        self.assertEqual(answer["entries"][0]["cents"], 123450)
        self.assertEqual(answer["transfers"][0]["from"], "Ben")
        entry = f"{base}/{answer['entries'][0]['id']}"
        status, answer = self.request("PUT", entry, self.expense(amount="10.00"))
        self.assertEqual((status, answer["entries"][0]["cents"]), (200, 1000))
        self.assertIn("Ben schickt Anna 5,00 €", answer["text"])
        status, answer = self.request("DELETE", entry)
        self.assertEqual((status, answer["entries"]), (200, []))
        self.assertEqual(self.request("DELETE", entry)[0], 404)

    def test_an_invalid_entry_is_refused_and_nothing_saved(self) -> None:
        base = f"/api/settlements/{self.create()}/entries"
        _, answer = self.request("POST", base, self.expense())
        entry = f"{base}/{answer['entries'][0]['id']}"
        before = self.saved()
        amounts = ["", "  ", "abc", "-5", "0", "0,00", "1,234", "1e3", "NaN", "9" * 5000, 12]
        invalid: list[Any] = [self.expense(amount=amount) for amount in amounts]
        invalid += [
            self.expense(participants=[]),
            self.expense(participants=["Zora"]),
            self.expense(payer=None),
            self.expense(title="   "),
            self.expense(title="x" * 101),
            {"type": "repayment", "amount": "5", "from": "Anna", "to": "Anna"},
            {"type": "repayment", "amount": "5", "from": "Anna"},
            {"type": "gift", "amount": "5"},
            [],
        ]
        for data in invalid:
            for method, path in (("POST", base), ("PUT", entry)):
                with self.subTest(method=method, data=str(data)[:80]):
                    status, answer = self.request(method, path, data)
                    self.assertEqual(status, 400)
                    self.assertTrue(answer["errors"])
        for body in (b"{", b"\xff", b"[" * 60000, b" " * 70000):
            self.assertEqual(self.request("POST", base, body=body)[0], 400)
        self.assertEqual(self.saved(), before)

    def test_the_message_says_what_is_missing(self) -> None:
        base = f"/api/settlements/{self.create()}/entries"
        _, answer = self.request("POST", base, self.expense(amount="", participants=[]))
        self.assertEqual(
            answer["errors"],
            ["Der Betrag fehlt.", "Niemand ist ausgewählt: für wen war die Ausgabe?"],
        )

    def test_an_invalid_settlement_is_refused(self) -> None:
        for title, travellers in (
            ("", ["Anna", "Ben"]),
            ("Meer", ["Anna"]),
            ("Meer", ["Anna", "anna"]),
            ("Meer", [f"P{i}" for i in range(17)]),
            ("Meer", "Anna"),
        ):
            data = {"title": title, "travellers": travellers}
            self.assertEqual(self.request("POST", "/api/settlements", data)[0], 400, data)
        self.assertEqual(self.saved(), {})

    def test_a_foreign_host_or_origin_is_refused(self) -> None:
        base = f"/api/settlements/{self.create()}/entries"
        _, answer = self.request("POST", base, self.expense())
        entry = f"{base}/{answer['entries'][0]['id']}"
        before = self.saved()
        origin = f"http://{self.own}"
        foreign = [
            {"Host": self.own},
            {"Host": self.own, "Origin": "http://evil.example"},
            {"Host": self.own, "Origin": "null"},
            {"Host": "evil.example", "Origin": origin},
            {"Host": "evil.example", "Origin": "http://evil.example"},
            {"Origin": origin},
        ]
        for headers in foreign:
            for method, path, data in (
                ("POST", "/api/settlements", {"title": "Meer", "travellers": ["Anna", "Ben"]}),
                ("POST", base, self.expense()),
                ("PUT", entry, self.expense(amount="1")),
                ("DELETE", entry, None),
            ):
                with self.subTest(method=method, headers=headers):
                    self.assertEqual(self.request(method, path, data, headers)[0], 403)
        self.assertEqual(self.saved(), before)
        for path in ("/", "/api/settlements"):
            headers = {"Host": "evil.example"}
            self.assertEqual(self.request("GET", path, headers=headers)[0], 403)

    def test_without_the_secret_nothing_is_read_or_changed(self) -> None:
        settlement = self.create()
        base = f"/api/settlements/{settlement}"
        _, answer = self.request("POST", f"{base}/entries", self.expense())
        entry = f"{base}/entries/{answer['entries'][0]['id']}"
        before = self.saved()
        other = Server(Storage(self.folder))
        self.addCleanup(other.server_close)
        another_run = urlsplit(other.url).path.rstrip("/") or "/another"
        meer = {"title": "Meer", "travellers": ["Anna", "Ben"]}
        for secret in ("", "/wrong", another_run, self.secret[:-1] or "/x"):
            for method, path, data in (
                ("GET", "/", None),
                ("GET", "/app.js", None),
                ("GET", "/api/settlements", None),
                ("GET", base, None),
                ("POST", "/api/settlements", meer),
                ("PUT", base, meer),
                ("POST", f"{base}/entries", self.expense()),
                ("PUT", entry, self.expense(amount="1")),
                ("DELETE", entry, None),
            ):
                with self.subTest(secret=secret, method=method, path=path):
                    status, answer = self.request(method, path, data, secret=secret)
                    self.assertEqual(status, 403)
                    self.assertNotIn("Anna", str(answer))
        self.assertEqual(self.saved(), before)

    def test_names_and_title_are_corrected(self) -> None:
        base = f"/api/settlements/{self.create()}"
        self.request("POST", f"{base}/entries", self.expense())
        status, answer = self.request("PUT", base, {"title": "Meer", "travellers": ["Anna", "Udo"]})
        self.assertEqual(status, 200)
        self.assertEqual((answer["title"], answer["travellers"]), ("Meer", ["Anna", "Udo"]))
        self.assertEqual(answer["transfers"][0]["from"], "Udo")
        self.assertIn("Udo schickt Anna", answer["text"])
        self.assertNotIn("Ben", answer["text"])

        before = self.saved()
        for title, travellers in (
            ("", ["Anna", "Udo"]),
            ("x" * 101, ["Anna", "Udo"]),
            ("Meer", ["Anna", "x" * 41]),
            ("Meer", ["Anna", "anna"]),
            ("Meer", ["Anna", ""]),
            ("Meer", ["Anna"]),
            ("Meer", ["Anna", "Udo", "Clara"]),
        ):
            with self.subTest(title=title, travellers=travellers):
                data = {"title": title, "travellers": travellers}
                status, answer = self.request("PUT", base, data)
                self.assertEqual(status, 400)
                self.assertTrue(answer["errors"])
        self.assertEqual(self.saved(), before)

    def test_a_damaged_file_is_reported_and_not_overwritten(self) -> None:
        settlement = self.create()
        path = self.folder / f"{settlement}.json"
        path.write_text("{")
        status, answer = self.request("GET", "/api/settlements")
        self.assertEqual((status, answer["damaged"]), (200, [path.name]))
        status, answer = self.request(
            "POST", f"/api/settlements/{settlement}/entries", self.expense()
        )
        self.assertEqual(status, 409)
        self.assertIn(path.name, answer["errors"][0])
        self.assertEqual(path.read_text(), "{")

    def test_only_the_page_and_the_interface_are_served(self) -> None:
        for path in ("/", "/app.js", "/style.css"):
            self.assertEqual(self.request("GET", path)[0], 200, path)
        for path in ("/../server.py", "/server.py", "/api/settlements/../x", "/x"):
            self.assertEqual(self.request("GET", path)[0], 404, path)


if __name__ == "__main__":
    unittest.main()
