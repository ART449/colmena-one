#!/bin/sh
# Ejecutar con bash probar.sh --local o bash probar.sh --ssh usuario@equipo
set -eu
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
fi
if ! .venv/bin/python -c 'import fastapi,uvicorn,filelock' 2>/dev/null; then
  .venv/bin/python -m pip install -r requirements.txt
fi
exec .venv/bin/python validar_par.py "$@"
