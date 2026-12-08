"""Tonalidad de un sonido y cuántos semitonos moverlo para que calce con el tono elegido para los pads.

Primero se lee del nombre (los paquetes lo traen: «Gm», «A min», «Dmaj», «- C», «re-menor»); si no está, se escucha:
el croma del audio contra los perfiles de Krumhansl. Un ruido o una lluvia no tienen tono claro: se dejan como están.
Solo usa numpy.
"""
import os
import re
import subprocess
import sys
import tempfile

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "sonidos"))
import analizar  # noqa: E402
import tonos  # noqa: E402

_NOTA = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_ALT = {"#": 1, "♯": 1, "b": -1, "♭": -1, "": 0}
# «Gm», «A min», «Dmaj», «G Minor», «C#m»: nota en mayúscula y el modo pegado o tras un espacio
_INGLES = re.compile(r"(?<![A-Za-z])([A-G])([#♯b♭]?)[ ]?([Mm]aj(?:or)?|MAJ|[Mm]in(?:or)?|MIN|m(?=$|[ _-]*\d|[_-]))(?![A-Za-z])")
# «PAD 5 - C», «sub_kick_02_C#»: una nota sola al final, tras « - » o «_» («Part B» o «Soul A» no cuentan)
_NOTA_FINAL = re.compile(r"(?: - |_)([A-G])([#♯b♭]?)$")
_ESPANOL = re.compile(r"(?<![a-z])(do|re|mi|fa|sol|la|si)((?:[-_ ](?:sost|bemol))?)[-_ ](mayor|menor)(?![a-z])", re.I)

# Krumhansl-Kessler: cuánto pesa cada grado en una tonalidad mayor y en una menor
_MAYOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
_MENOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
CLARIDAD_MINIMA = 0.6      # por debajo, el sonido no tiene un tono claro (ruido, lluvia, golpes) y no se mueve


def por_nombre(nombre):
    """(tónica 0-11, «mayor»|«menor»|None) leída del nombre, o None. None como modo: una nota suelta."""
    base = os.path.splitext(os.path.basename(nombre))[0]
    m = _ESPANOL.search(base)
    if m:
        alt = m.group(2).lower().replace("_", " ").replace("-", " ").strip()
        return tonos.leer("%s %s %s" % (m.group(1), alt, m.group(3)))
    m = _INGLES.search(base)
    if m:
        modo = "mayor" if m.group(3).lower().startswith("maj") else "menor"
        return (_NOTA[m.group(1)] + _ALT[m.group(2)]) % 12, modo
    m = _NOTA_FINAL.search(base.strip())
    if m:
        return (_NOTA[m.group(1)] + _ALT[m.group(2)]) % 12, None
    return None


def _audio(ruta, segundos=20):
    """Mono, hasta `segundos`, y su frecuencia de muestreo. Lo que no es WAV se convierte con afconvert."""
    if ruta.lower().endswith(".wav"):
        x, sr = analizar.leer_wav(ruta)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            wav = os.path.join(tmp, "a.wav")
            subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16", ruta, wav], check=True, capture_output=True,
                           timeout=60)
            x, sr = analizar.leer_wav(wav)
    x = np.atleast_2d(x).mean(axis=0)
    return x[: int(sr * segundos)], sr


def croma(x, sr, n=16384):
    """Energía de cada clase de altura (Do..Si) entre 60 Hz y 2 kHz."""
    f = np.fft.rfftfreq(n, 1.0 / sr)
    banda = (f >= 60) & (f <= 2000)
    clase = np.round(69 + 12 * np.log2(f[banda] / 440.0)).astype(int) % 12
    total = np.zeros(12)
    ventana = np.hanning(n)
    for i in range(0, max(1, len(x) - n + 1), n):
        trozo = x[i:i + n]
        if len(trozo) < n:
            trozo = np.pad(trozo, (0, n - len(trozo)))
        total += np.bincount(clase, weights=np.abs(np.fft.rfft(trozo * ventana))[banda], minlength=12)
    return total


def por_croma(c):
    """(tónica, modo, claridad) del croma: la tonalidad cuyo perfil más se le parece."""
    if not np.any(c) or not np.all(np.isfinite(c)):      # silencio o un archivo con valores rotos: sin tono
        return 0, "menor", 0.0
    mejor = max(((np.corrcoef(c, np.roll(p, t))[0, 1], t, modo) for modo, p in (("mayor", _MAYOR), ("menor", _MENOR))
                 for t in range(12)), key=lambda r: r[0])
    return mejor[1], mejor[2], float(mejor[0])


def ajuste_por_croma(c, destino):
    """Semitonos (-6..+5) que hacen que el croma calce mejor con el perfil del tono destino, o None si no hay tono.
    No se adivina la tónica: un dron de quinta (Re y La) no dice si es mayor o menor ni cuál de las dos manda."""
    if por_croma(c)[2] < CLARIDAD_MINIMA:
        return None
    perfil = np.roll(_MAYOR if destino[1] == "mayor" else _MENOR, destino[0])
    return max(range(-6, 6), key=lambda k: (np.corrcoef(np.roll(c, k), perfil)[0, 1], -abs(k)))


def ajuste(ruta, destino, nombre=None):
    """Semitonos para llevar el sonido al tono `destino` (tónica, modo): por el nombre si lo trae, si no escuchándolo.
    0 si no tiene un tono claro."""
    leida = por_nombre(nombre or ruta) or por_nombre(ruta)
    if leida:
        return semitonos(leida, destino)
    k = ajuste_por_croma(croma(*_audio(ruta)), destino)
    return 0 if k is None else k


def semitonos(origen, destino):
    """Cuánto mover `origen` (tónica, modo|None) para que calce con `destino` (tónica, modo), entre -6 y +5.
    Una tonalidad mayor calza con la menor relativa (Fa mayor ya suena en Re menor): se mueve lo mínimo."""
    t, modo = origen
    dt, dmodo = destino
    if modo == "mayor" and dmodo == "menor":
        t = t + 9
    elif modo == "menor" and dmodo == "mayor":
        t = t + 3
    return (dt - t + 6) % 12 - 6
