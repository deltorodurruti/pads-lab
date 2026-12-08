#!/usr/bin/env python3
"""Revisa que los scripts de Live (AbletonMCP y el del KeyLab) sean los del repo y, si alguien los cambió, los repone.

El repo (`remote_scripts/`) es la fuente: un plugin o una herramienta externa puede reemplazar el script instalado
(pasó el 2026-12-07 con el plugin ableton-live). Lo instalado distinto se respalda antes de reponerlo.
Live lee estos scripts solo al arrancar: si se repuso algo, hay que reiniciar Live.

Uso: python3 live/revisar_scripts.py     (sale con 0 si todo estaba bien, 3 si repuso algo)
"""
import filecmp
import os
import shutil
import sys
import time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FUENTE = os.path.join(RAIZ, "remote_scripts")
DESTINO = os.path.expanduser("~/Music/Ableton/User Library/Remote Scripts")


def archivos(fuente=FUENTE, extension=".py"):
    """Rutas relativas de los archivos del repo con esa extensión (sin las pruebas: Live no las usa)."""
    salida = []
    for raiz, dirs, nombres in os.walk(fuente):
        dirs[:] = [d for d in dirs if d not in ("tests", "__pycache__")]
        salida += [os.path.relpath(os.path.join(raiz, n), fuente) for n in nombres if n.endswith(extension)]
    return sorted(salida)


def revisar(fuente=FUENTE, destino=DESTINO, log=print):
    """Repone lo que falte o sea distinto. Devuelve la lista de archivos repuestos."""
    repuestos = []
    sello = time.strftime("%Y%m%d-%H%M%S")
    for rel in archivos(fuente):
        origen, instalado = os.path.join(fuente, rel), os.path.join(destino, rel)
        if os.path.isfile(instalado) and filecmp.cmp(origen, instalado, shallow=False):
            continue
        if os.path.isfile(instalado):
            shutil.copy2(instalado, "%s.reemplazado-%s" % (instalado, sello))
        os.makedirs(os.path.dirname(instalado), exist_ok=True)
        shutil.copy2(origen, instalado)
        repuestos.append(rel)
        log("Repuesto: %s" % rel)
    # Los perfiles (.json) los reescribe la app: solo se ponen si faltan, para que el script del KeyLab pueda arrancar.
    for rel in archivos(fuente, ".json"):
        instalado = os.path.join(destino, rel)
        if not os.path.exists(instalado):
            os.makedirs(os.path.dirname(instalado), exist_ok=True)
            shutil.copy2(os.path.join(fuente, rel), instalado)
            repuestos.append(rel)
            log("Puesto (faltaba): %s" % rel)
    return repuestos


if __name__ == "__main__":
    if revisar():
        print("Los scripts de Live se repusieron desde el repo. Cierra y vuelve a abrir Live para que los use.")
        sys.exit(3)
    print("Scripts de Live: en orden.")
