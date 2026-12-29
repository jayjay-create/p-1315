# Urlaubskasse

Keeps track of who owes whom after a shared holiday. One person records on their Mac
what was paid; the program shows who sends whom how much, with as few transfers as
possible, and gives the result as a text to send to the others. Its interface is in
German.

## Using it

The names in quotation marks are the ones a Mac set to German shows. The examples
assume that the program lies in the folder `p-1315` directly in your home folder.

### Start the program

With the mouse:

1. Click the Finder icon (the blue face) in the Dock.
2. In the menu bar at the top, click "Gehe zu", then "Benutzerordner".
3. Double-click the folder `p-1315`.
4. Double-click `Urlaubskasse.command`.

In the terminal: press ⌘ and the space bar, type `Terminal`, press the return key,
then type this and press the return key:

    ~/p-1315/Urlaubskasse.command

A terminal window stays open while the program runs, and the page opens in your
browser. The first time something is saved or read, macOS may ask whether "Terminal"
may access your "Dokumente" folder: click "Erlauben". If it was refused, allow it
under the Apple menu, "Systemeinstellungen", "Datenschutz & Sicherheit",
"Dateien & Ordner", "Terminal".

If no browser opens, or you have closed the tab, copy the whole address that the
terminal window shows after "Seite im Browser:" (mark it with the mouse, then ⌘ and C)
and paste it into your browser's address line. The address holds a secret that is new
at every start, so that nobody else using this Mac can get at your settlements while
the program runs. Do not pass it on. A shortened or older address does not work.

The program uses the Python on your Mac and needs nothing else installed to run.

### End the program

Close the terminal window (the red dot at its top left). If macOS asks whether the
running process should be ended, click "Beenden". Or click into the terminal window
and press the control key and C. Closing only the browser tab does not end the
program. Everything you have saved stays.

### From day to day

- At the start of a holiday, click "Neue Abrechnung", give the trip a name and type
  the travellers' names, one per line. Nobody can be added or removed later, so
  check that nobody is missing.
- A mistyped trip name or traveller name is put right with "Namen ändern"; the new
  name then shows everywhere.
- In the evening, click "Ausgabe eintragen" for everything that was paid: the amount,
  what for, who paid, and for whom. Everybody is ticked; untick who does not take
  part. The payer need not take part. A bill with both wine and food is two expenses.
- For a trip where you also pay in Danish kroner, type the rate as the price of 100
  kroner in euro, for example 13,40, when creating the settlement or later with "Kurs
  eintragen". Then choose "Kronen" for an expense or repayment paid in kroner; "Euro"
  is preselected. Everybody is settled in euro. "Kurs ändern" converts all kroner
  amounts of the settlement anew.
- When somebody has already paid money back, click "Rückzahlung eintragen".
- A mistake is put right with "Ändern" or "Löschen" next to the entry. What is
  deleted is gone.
- At the end, click "Text kopieren", open your messaging app and paste with ⌘ and V.
- Earlier holidays are under "Alle Abrechnungen".

### Where the program and your data lie

The program is in the folder `p-1315` in your home folder. GitHub holds a copy of
the program.

Your data (names, what was paid, amounts) is in the folder `Urlaubskasse` in your
"Dokumente" folder, one file per holiday. GitHub does not hold it, and the program
sends it nowhere. To see it with the mouse: Finder, menu "Gehe zu", "Dokumente",
folder `Urlaubskasse` (it appears once you have created the first settlement). In
the terminal:

    open ~/Documents/Urlaubskasse

If your Mac is set to keep "Schreibtisch" and "Dokumente" in iCloud, macOS copies
this folder to iCloud as it does everything else in "Dokumente".

If the page says that a file is damaged, the program has left that file as it was.

### Changing the program

A change begins with `/devloop:start-work` in the program's folder, which asks what
the change is to be. Open the terminal as above (with the mouse: Finder, menu
"Gehe zu", "Dienstprogramme", double-click "Terminal"), then type these lines, each
followed by the return key:

    cd ~/p-1315
    claude
    /devloop:start-work

### What the program does not do

- Only you enter things; the others cannot.
- There is no app for phones.
- No currencies other than euro and Danish kroner. It fetches no rate, knows one rate
  per settlement and no bank fees.
- Everybody taking part in an expense pays the same share. For unequal shares, enter
  two expenses.
- It sends nothing and pays nothing by itself.
- It does not use iCloud of its own accord.
- A whole settlement cannot be deleted in the program.
- A settlement has 2 to 16 travellers.

## Developing

Needs [uv](https://docs.astral.sh/uv/). `docs/agents/environment.md` says how to run
the program and its tests.
