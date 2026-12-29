"""Start the program: serve the page and open it in the default browser."""

from __future__ import annotations

import webbrowser

from .server import Server
from .storage import Storage, default_folder


def main() -> None:
    folder = default_folder()
    with Server(Storage(folder)) as server:
        print("Die Urlaubskasse läuft.")
        print(f"Seite im Browser: {server.url}")
        print(f"Deine Daten liegen in: {folder}")
        print("Zum Beenden dieses Fenster schließen (oder Ctrl+C drücken).", flush=True)
        webbrowser.open(server.url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nDie Urlaubskasse ist beendet.")


if __name__ == "__main__":
    main()
