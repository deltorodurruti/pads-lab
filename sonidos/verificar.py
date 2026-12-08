#!/usr/bin/env python3
"""Mide cada lazo y dice si cumple lo que prometemos: sin costura, sin saturar, con respiración y sin DC.

Uso:  python3 sonidos/verificar.py        (genera en memoria, no escribe archivos)
Solo usa numpy.
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import generar  # noqa: E402

SR = generar.SR

# límites por sonido: centroide (Hz), respiración (desviación / media del volumen en ventanas de 0,5 s) y
# Los de los sonidos nuevos (30-nov-2026) salen de su primera medición con margen: protegen contra cambios no buscados.
# porcentaje de ventanas casi en silencio (20 dB bajo la más fuerte). Un lazo de nota sola tiene mucho silencio; el dron, ninguno.
CENTROIDE = {"coro": (500, 2800), "cuerdas": (250, 2200), "cristal": (1500, 6500), "aire": (400, 3500), "dron": (30, 400),
            "armonio": (500, 2200), "campana": (80, 600), "voz_baja": (300, 1800),
            "bajo808": (60, 400), "hats_trap": (8000, 20000), "bajo_hiphop": (60, 400), "polvo_vinilo": (6000, 16000),
            "drone_oscuro": (150, 900), "flauta_cinta": (400, 1800), "motor": (600, 1600),
            "casete": (650, 1800), "piano_budd": (350, 1000), "cs80": (1400, 3500), "cello_lento": (400, 1200),
            "cuerda_inversa": (900, 2500), "arco": (650, 1800), "halo": (400, 1100), "lluvia_burial": (1300, 3500),
            "voces_cortadas": (1000, 2800), "sombra": (100, 350), "campana_tubular": (300, 900), "cuenco": (300, 850), "orbita": (1300, 3300),
            "seno": (800, 2500), "sub_tic": (40, 200), "lluvia": (2500, 7000), "nieve": (7000, 13000)}
RESPIRACION = {"coro": (0.5, 3.0), "cuerdas": (0.4, 3.0), "cristal": (0.5, 3.5), "aire": (0.4, 3.0), "dron": (0.03, 0.6),
               "armonio": (0.6, 2.2), "campana": (0.8, 2.5), "voz_baja": (0.6, 2.5),
               "bajo808": (0.1, 0.6), "hats_trap": (0.2, 0.9), "bajo_hiphop": (0.4, 1.2), "polvo_vinilo": (0.1, 0.7),
               "drone_oscuro": (0.1, 0.6), "flauta_cinta": (0.5, 1.4), "motor": (0.15, 0.6),
               "casete": (0.5, 1.5), "piano_budd": (0.4, 1.2), "cs80": (0.8, 2.0), "cello_lento": (0.7, 1.7),
               "cuerda_inversa": (1.4, 3.2), "arco": (0.8, 2.0), "halo": (0.8, 2.0), "lluvia_burial": (0.03, 0.4),
               "voces_cortadas": (0.6, 1.5), "sombra": (0.5, 1.4), "campana_tubular": (0.7, 1.7), "cuenco": (0.8, 2.0), "orbita": (0.3, 0.9),
               "seno": (0.8, 2.0), "sub_tic": (0.8, 2.0), "lluvia": (0.4, 1.2), "nieve": (1.0, 2.5)}
SILENCIO_PCT = {"coro": (10, 80), "cuerdas": (5, 80), "cristal": (5, 80), "aire": (5, 80), "dron": (0, 5),
               "armonio": (30, 80), "campana": (50, 90), "voz_baja": (40, 85),
               "bajo808": (0, 10), "hats_trap": (0, 10), "bajo_hiphop": (5, 40), "polvo_vinilo": (0, 20),
               "drone_oscuro": (0, 5), "flauta_cinta": (20, 60), "motor": (5, 25),
               "casete": (25, 60), "piano_budd": (0, 30), "cs80": (45, 75), "cello_lento": (35, 65),
               "cuerda_inversa": (65, 92), "arco": (45, 75), "halo": (45, 75), "lluvia_burial": (0, 5),
               "voces_cortadas": (20, 50), "sombra": (25, 55), "campana_tubular": (35, 65), "cuenco": (40, 72), "orbita": (0, 10),
               "seno": (40, 80), "sub_tic": (40, 80), "lluvia": (10, 50), "nieve": (50, 90)}
PICO_DB = {"dron": (-11.0, -7.0), "drone_oscuro": (-11.0, -7.0), "sombra": (-9.0, -5.0)}                  # los demás: -6 dBFS
PICO_POR_DEFECTO = (-8.0, -4.0)
MONO_A_PROPOSITO = {"sub_tic", "bajo808", "bajo_hiphop", "hats_trap", "motor"}                     # un sub grave va al centro


def medir(x):
    """Métricas de un lazo (2, n) con exactamente un periodo."""
    mono = x.mean(axis=0)
    rms = float(np.sqrt(np.mean(x ** 2)))
    pico = float(np.max(np.abs(x)))
    paso = np.abs(np.diff(x, axis=1))
    salto = np.abs(x[:, 0] - x[:, -1])                               # lo que ve el oído al repetir el lazo
    referencia = np.percentile(paso, 99.9, axis=1)
    espectro = np.abs(np.fft.rfft(mono))
    f = np.fft.rfftfreq(mono.size, 1.0 / SR)
    centroide = float(np.sum(f * espectro) / (np.sum(espectro) + 1e-18))
    ventana = SR // 2
    trozos = mono[: mono.size // ventana * ventana].reshape(-1, ventana)
    nivel = np.sqrt(np.mean(trozos ** 2, axis=1))
    return {
        "rms_db": 20 * np.log10(rms + 1e-18),
        "pico_db": 20 * np.log10(pico + 1e-18),
        "dc": float(np.max(np.abs(x.mean(axis=1)))),
        "costura": float(np.max(salto / (referencia + 1e-18))),    # <= 1,5 = no se oye el empalme
        "centroide_hz": centroide,
        "respiracion": float(np.std(nivel) / (np.mean(nivel) + 1e-18)),
        "silencio_pct": float(100.0 * np.mean(20 * np.log10(nivel + 1e-18) < 20 * np.log10(np.max(nivel) + 1e-18) - 20.0)),
        "correlacion_lr": float(np.corrcoef(x[0], x[1])[0, 1]),
    }


def juzgar(i, m):
    """Lista de fallos (vacía si cumple)."""
    fallos = []
    lo_p, hi_p = PICO_DB.get(i, PICO_POR_DEFECTO)
    if not lo_p <= m["pico_db"] <= hi_p:
        fallos.append("pico fuera de rango (%.1f dBFS, esperado %.0f a %.0f)" % (m["pico_db"], lo_p, hi_p))
    if m["dc"] > 1e-3:
        fallos.append("tiene desplazamiento de continua (%.4f)" % m["dc"])
    if m["costura"] > 1.5:
        fallos.append("se oye el empalme del lazo (salto %.1f veces lo normal)" % m["costura"])
    lo, hi = CENTROIDE[i]
    if not lo <= m["centroide_hz"] <= hi:
        fallos.append("timbre fuera de lo esperado (centroide %.0f Hz, esperado %d a %d)" % (m["centroide_hz"], lo, hi))
    lo_r, hi_r = RESPIRACION[i]
    if not lo_r <= m["respiracion"] <= hi_r:
        fallos.append("respiración fuera de rango (%.2f, esperado %.2f a %.2f)" % (m["respiracion"], lo_r, hi_r))
    lo_s, hi_s = SILENCIO_PCT[i]
    if not lo_s <= m["silencio_pct"] <= hi_s:
        fallos.append("silencio fuera de rango (%.0f %%, esperado %d a %d %%)" % (m["silencio_pct"], lo_s, hi_s))
    if m["correlacion_lr"] > 0.97 and i not in MONO_A_PROPOSITO:
        fallos.append("casi mono (correlación L/R %.2f)" % m["correlacion_lr"])
    if m["correlacion_lr"] < -0.2:
        fallos.append("los canales se cancelan al sumarlos en mono (correlación L/R %.2f)" % m["correlacion_lr"])
    return fallos


def main():
    malos = 0
    print("%-8s %7s %7s %7s %8s %9s %11s %9s %6s" % ("sonido", "lazo", "RMS", "pico", "costura", "centroide", "respiración", "silencio", "L/R"))
    for i, (funcion, seg, *_resto) in generar.CATALOGO.items():
        m = medir(funcion(seg))
        fallos = juzgar(i, m)
        print("%-8s %6.4gs %6.1f %7.1f %8.2f %8.0f %11.2f %8.0f%% %6.2f  %s" % (
            i, seg, m["rms_db"], m["pico_db"], m["costura"], m["centroide_hz"], m["respiracion"], m["silencio_pct"], m["correlacion_lr"],
            "OK" if not fallos else "FALLA: " + "; ".join(fallos)))
        malos += bool(fallos)
    return 1 if malos else 0


if __name__ == "__main__":
    sys.exit(main())
