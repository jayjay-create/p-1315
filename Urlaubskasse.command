#!/bin/sh
# Double-click this file in the Finder to start the program.
cd "$(dirname "$0")" || exit 1
exec python3 -B -m urlaubskasse
