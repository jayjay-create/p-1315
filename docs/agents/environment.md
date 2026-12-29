<!-- devloop: 0.242.0 508737215 -->
# Environment

No run costs money. No service has to be up for development or tests.

## Running the program

`./Urlaubskasse.command` (or `python3 -m urlaubskasse` in the project folder) serves
the page on `127.0.0.1`, on a free port and under a secret path that is new at every
start. It prints that address, opens it in the default browser and keeps its terminal
occupied until it is ended. Without the secret path every request is refused. It needs Python 3.9 or newer and
nothing outside the standard library.

Settings, both through the environment:

- `URLAUBSKASSE_DIR`: folder for the data instead of `~/Documents/Urlaubskasse`.
  Set it whenever you try the program, so that the real data is never touched.
- `BROWSER=true`: opens no browser (read by Python's `webbrowser`).

## Development

uv manages the development packages (Ruff, mypy, Playwright, pip-audit).

    uv sync
    uv run playwright install chromium   # test browser, a few hundred MB, once

Tests (each uses temporary folders of its own):

    uv run python -m unittest discover -s tests/unit -t .
    uv run python -m unittest discover -s tests/e2e -t .    # in the browser

Format, lint and types:

    uv run ruff format --check .
    uv run ruff check .
    uv run mypy

## Language

language: German
language-recorded: 2026-12-29
