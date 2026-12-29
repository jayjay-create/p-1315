"""The page in a real browser, on a folder of its own. All names are invented."""

from __future__ import annotations

import tempfile
import threading
import unittest
from collections.abc import Sequence
from pathlib import Path
from typing import ClassVar

from playwright.sync_api import Browser, Dialog, Page, Playwright, expect, sync_playwright

from urlaubskasse.server import Server
from urlaubskasse.storage import Storage

NAMES = ["Anna", "Ben", "Clara"]


class PageTest(unittest.TestCase):
    playwright: ClassVar[Playwright]
    browser: ClassVar[Browser]
    page: Page

    @classmethod
    def setUpClass(cls) -> None:
        cls.playwright = sync_playwright().start()
        cls.addClassCleanup(cls.playwright.stop)
        cls.browser = cls.playwright.chromium.launch()
        cls.addClassCleanup(cls.browser.close)

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        server = Server(Storage(self.folder))
        threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        context = self.browser.new_context(permissions=["clipboard-read", "clipboard-write"])
        self.addCleanup(context.close)
        context.set_default_timeout(5000)
        self.page = context.new_page()
        self.errors: list[str] = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.addCleanup(lambda: self.assertEqual(self.errors, []))
        self.page.goto(server.url)

    def click(self, name: str) -> None:
        self.page.get_by_role("button", name=name, exact=True).click()

    def create(self, title: str = "Bergsee", names: Sequence[str] = NAMES) -> None:
        self.click("Neue Abrechnung")
        self.page.get_by_label("Name der Reise").fill(title)
        self.page.get_by_label("Wer ist dabei?").fill("\n".join(names))
        self.click("Speichern")
        expect(self.page.get_by_text("Noch ist nichts eingetragen")).to_be_visible()

    def choose(self, group: str, name: str) -> None:
        self.page.get_by_role("group", name=group).get_by_label(name, exact=True).check()

    def enter(self, amount: str, title: str, payer: str, without: Sequence[str] = ()) -> None:
        self.click("Ausgabe eintragen")
        self.page.get_by_label("Betrag in Euro").fill(amount)
        self.page.get_by_label("Wofür?").fill(title)
        self.choose("Wer hat bezahlt?", payer)
        for name in without:
            self.page.get_by_role("group", name="Für wen?").get_by_label(name, exact=True).uncheck()
        self.click("Speichern")

    def test_creating_entering_changing_deleting_and_copying(self) -> None:
        expect(self.page.get_by_text("Noch gibt es keine Abrechnung")).to_be_visible()
        self.create()
        cards = self.page.locator(".card")
        rows = self.page.locator("li")

        self.click("Ausgabe eintragen")
        for name in NAMES:
            group = self.page.get_by_role("group", name="Für wen?")
            expect(group.get_by_label(name, exact=True)).to_be_checked()
        self.click("Abbrechen")

        self.enter("90", "Abendessen", "Anna")
        expect(cards).to_have_count(2)
        expect(rows).to_contain_text(["Anna hat bezahlt, für alle"])
        self.enter("10,00", "Wein", "Clara", without=["Clara"])
        expect(rows).to_have_count(2)
        expect(cards).to_contain_text(["35,00 €", "20,00 €"])

        self.click("Rückzahlung eintragen")
        self.page.get_by_label("Betrag in Euro").fill("5")
        self.choose("Wer hat zurückgegeben?", "Ben")
        self.choose("An wen?", "Anna")
        self.click("Speichern")
        expect(rows).to_have_count(3)
        expect(cards).to_contain_text(["30,00 €"])

        rows.filter(has_text="Abendessen").get_by_role("button", name="Ändern").click()
        expect(self.page.get_by_label("Betrag in Euro")).to_have_value("90,00")
        self.page.get_by_label("Betrag in Euro").fill("120")
        self.click("Speichern")
        expect(rows.filter(has_text="Abendessen")).to_contain_text("120,00 €")
        expect(cards).to_have_count(2)

        def answer(accept: bool) -> None:
            def handle(dialog: Dialog) -> None:
                dialog.accept() if accept else dialog.dismiss()

            self.page.once("dialog", handle)
            rows.filter(has_text="Wein").get_by_role("button", name="Löschen").click()

        answer(False)
        expect(rows).to_have_count(3)
        answer(True)
        expect(rows).to_have_count(2)
        expect(self.page.get_by_text("Wein")).to_have_count(0)
        expect(cards).to_contain_text(["40,00 €", "35,00 €"])

        self.click("Text kopieren")
        expect(self.page.get_by_role("status")).to_contain_text("Kopiert")
        text = self.page.evaluate("navigator.clipboard.readText()")
        self.assertIn("Ben schickt Anna 35,00 €", text)
        self.assertIn("Clara schickt Anna 40,00 €", text)
        self.assertIn("- Abendessen: 120,00 € (Anna hat bezahlt, für alle)", text)
        self.assertIn("- Zurückgegeben: 5,00 € (Ben an Anna)", text)

        self.page.reload()
        expect(rows).to_have_count(2)

    def test_kroner_with_a_rate(self) -> None:
        self.create()
        self.click("Ausgabe eintragen")
        expect(self.page.get_by_role("group", name="Währung")).to_have_count(0)
        self.page.get_by_role("link", name="Trag zuerst den Kurs ein").click()
        self.page.get_by_label("Euro für 100 Kronen").fill("13,40")
        self.click("Speichern")
        expect(self.page.get_by_text("100 Kronen = 13,40 €")).to_be_visible()

        self.click("Ausgabe eintragen")
        expect(self.page.get_by_label("Euro", exact=True)).to_be_checked()
        self.choose("Währung", "Kronen")
        self.page.get_by_label("Betrag in Kronen").fill("300")
        self.page.get_by_label("Wofür?").fill("Fähre")
        self.choose("Wer hat bezahlt?", "Anna")
        self.click("Speichern")
        rows = self.page.locator("li")
        expect(rows).to_contain_text(["300,00 kr = 40,20 €"])

        self.click("Rückzahlung eintragen")
        self.choose("Währung", "Kronen")
        self.page.get_by_label("Betrag in Kronen").fill("100")
        self.choose("Wer hat zurückgegeben?", "Ben")
        self.choose("An wen?", "Anna")
        self.click("Speichern")
        expect(rows).to_contain_text(["300,00 kr", "100,00 kr = 13,40 €"])

        self.click("Kurs ändern")
        self.page.get_by_label("Euro für 100 Kronen").fill("15")
        self.click("Speichern")
        expect(rows).to_contain_text(["300,00 kr = 45,00 €", "100,00 kr = 15,00 €"])
        expect(self.page.locator(".card")).to_contain_text(["15,00 €"])

        rows.filter(has_text="Fähre").get_by_role("button", name="Ändern").click()
        expect(self.page.get_by_label("Kronen", exact=True)).to_be_checked()
        expect(self.page.get_by_label("Betrag in Kronen")).to_have_value("300,00")

    def test_a_mistyped_name_is_corrected_everywhere(self) -> None:
        self.create("Bregsee", ["Anna", "Brnuo"])
        self.enter("10", "Eis", "Brnuo")
        self.click("Namen ändern")
        expect(self.page.get_by_label("Name der Reise")).to_have_value("Bregsee")
        self.page.get_by_label("Name der Reise").fill("Bergsee")
        expect(self.page.get_by_label("2. Person")).to_have_value("Brnuo")
        self.page.get_by_label("2. Person").fill("Bruno")
        self.click("Speichern")
        expect(self.page.get_by_role("heading")).to_contain_text("Bergsee")
        expect(self.page.locator(".card")).to_contain_text(["Anna schickt Bruno"])
        expect(self.page.locator("li")).to_contain_text(["Bruno hat bezahlt"])
        self.click("Text kopieren")
        expect(self.page.get_by_role("status")).to_contain_text("Kopiert")
        text = self.page.evaluate("navigator.clipboard.readText()")
        self.assertIn("Anna schickt Bruno 5,00 €", text)
        self.assertNotIn("Brnuo", text)

    def test_what_is_missing_is_said_and_nothing_saved(self) -> None:
        self.create()
        self.click("Ausgabe eintragen")
        for name in NAMES:
            self.page.get_by_role("group", name="Für wen?").get_by_label(name).uncheck()
        self.click("Speichern")
        alert = self.page.get_by_role("alert")
        expect(alert).to_contain_text("Der Betrag fehlt.")
        expect(alert).to_contain_text("Niemand ist ausgewählt")
        self.click("Abbrechen")
        expect(self.page.get_by_text("Noch ist nichts eingetragen")).to_be_visible()

    def test_everybody_even_and_earlier_settlements(self) -> None:
        self.create("Meer")
        self.enter("10", "Eis", "Anna", without=["Ben", "Clara"])
        expect(self.page.get_by_text("Alle sind quitt.")).to_be_visible()
        self.page.get_by_role("link", name="Alle Abrechnungen").click()
        self.create("Berge")
        self.page.get_by_role("link", name="Alle Abrechnungen").click()
        self.page.get_by_role("link", name="Meer").click()
        expect(self.page.locator("li")).to_contain_text(["Eis"])

    def test_names_are_shown_as_text_and_never_run(self) -> None:
        name = '<img src=x onerror="window.ran=1">'
        title = "<script>window.ran=1</script>"
        self.create(title, [name, "<b>Ben</b>"])
        self.enter("10", title, name)
        expect(self.page.locator(".card")).to_contain_text([f"<b>Ben</b> schickt {name}"])
        expect(self.page.get_by_role("heading")).to_contain_text(title)
        expect(self.page.locator("main img, main script, main b")).to_have_count(0)
        self.assertIsNone(self.page.evaluate("window.ran"))

    def test_a_damaged_file_is_told(self) -> None:
        broken = self.folder / ("0" * 32 + ".json")
        broken.write_text("{")
        self.page.reload()
        expect(self.page.get_by_role("alert")).to_contain_text(broken.name)
        self.assertEqual(broken.read_text(), "{")


if __name__ == "__main__":
    unittest.main()
