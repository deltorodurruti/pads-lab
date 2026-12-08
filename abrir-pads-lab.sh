#!/bin/bash
# Abre Pads Lab (página local que aplica a Ableton lo que eliges). Cierra la ventana de Terminal o Ctrl+C para apagarlo.
# No necesita Claude: solo Python, Live con los scripts AbletonMCP y KeyLab_Essential_8Pads, y el KeyLab.
cd "$(dirname "$0")" || exit 2
# El Python con numpy: el de Anaconda si está, si no el del sistema (o el que digas con PY=...).
PY="${PY:-/opt/anaconda3/bin/python3}"
[ -x "$PY" ] || PY=python3

# 1. Los scripts de Live deben ser los del repo (una herramienta externa podría haberlos cambiado).
"$PY" live/revisar_scripts.py
[ $? -eq 3 ] && echo ">>> Cierra y vuelve a abrir Live para que use los scripts repuestos."

# 2. numpy hace falta para generar los lazos de Pads Lab; si alguien lo quitó, se reinstala la versión probada.
if ! "$PY" -c "import numpy" 2>/dev/null; then
  echo "Falta numpy en Python: instalándolo…"
  "$PY" -m pip install --quiet "numpy==1.26.4" || { echo "No pude instalar numpy (¿sin internet?)."; exit 2; }
fi

# 3. Si ya hay un Pads Lab abierto (quizás con código viejo), se cierra para abrir el actual.
for pid in $(lsof -nP -iTCP:8795 -sTCP:LISTEN -t 2>/dev/null); do
  # solo el servidor de este proyecto: su línea de comando y su carpeta de trabajo
  if ps -o command= -p "$pid" | grep -q "app/servidor.py" && lsof -a -p "$pid" -d cwd -Fn 2>/dev/null | grep -qx "n$PWD"; then
    echo "Cerrando el Pads Lab que ya estaba abierto…"
    kill "$pid"
    for _ in 1 2 3 4 5 6 7 8 9 10; do lsof -nP -iTCP:8795 -sTCP:LISTEN -t >/dev/null 2>&1 || break; sleep 0.5; done
  fi
done

exec "$PY" app/servidor.py
