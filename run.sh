#!/bin/bash
# BrowGuard v2: crea il venv, installa le versioni giuste e avvia.
set -e
cd "$(dirname "$0")"
echo "Python: $(python3 --version)"
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
fi
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
echo "Avvio BrowGuard: consenti la Fotocamera se macOS la chiede."
exec .venv/bin/python main.py
