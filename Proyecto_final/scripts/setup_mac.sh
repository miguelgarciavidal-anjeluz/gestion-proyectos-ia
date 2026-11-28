#!/bin/sh
# Prepara el entorno en macOS (Apple Silicon). Compatible con el /bin/sh y bash 3.2 de macOS.
set -e
cd "$(dirname "$0")/.."
echo "Arquitectura: $(uname -m)  (esperado arm64 en M4)"
PYBIN=""
for c in python3.13 python3; do command -v "$c" >/dev/null 2>&1 && { PYBIN="$c"; break; }; done
[ -n "$PYBIN" ] || { echo "Falta Python. Instala: brew install python@3.13"; exit 1; }
echo "Python: $($PYBIN --version)"
case "$($PYBIN --version)" in *"3.13"*) ;; *) echo "AVISO: la documentación usa Python 3.13; con otra versión revisa que existan wheels de numpy==2.5.3 / scikit-learn==1.9.1";; esac
$PYBIN -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements-dev.txt
command -v docker >/dev/null 2>&1 && echo "Docker: $(docker --version)" || echo "Docker no encontrado (opcional: sólo para build/despliegue local en contenedor). Instala Docker Desktop."
echo "Listo. Siguiente: make test && make pipeline"
