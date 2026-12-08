#!/usr/bin/env python3
"""Mide con números un WAV que Live exportó (Archivo > Exportar audio): nivel, golpes, silencios.

Sirve para comprobar sin oídos: ataque lento de los pads, cantidad de golpes (los glitches repiten), saturación.
No toca Live: solo lee el archivo. (Una versión que grababa sola con la entrada «Resampling» se descartó: no se podía
devolver la entrada «Ext. In» de la guitarra ni empezar a grabar en una ranura vacía por el puente.)

Uso:  python3 sonidos/analizar.py exportado.wav
Solo usa numpy.
"""
import os
import struct
import sys

import numpy as np


def leer_wav(ruta):
    """WAV PCM 16/24/32 bits o float32 -> (canales, muestras) en [-1, 1] y frecuencia de muestreo."""
    with open(ruta, "rb") as f:
        datos = f.read()
    if datos[:4] != b"RIFF" or datos[8:12] != b"WAVE":
        raise ValueError("no es un WAV: %s" % ruta)
    pos, fmt, crudo = 12, None, None
    while pos + 8 <= len(datos):
        nombre, tam = datos[pos:pos + 4], struct.unpack("<I", datos[pos + 4:pos + 8])[0]
        cuerpo = datos[pos + 8:pos + 8 + tam]
        if nombre == b"fmt ":
            fmt = struct.unpack("<HHIIHH", cuerpo[:16])
        elif nombre == b"data":
            crudo = cuerpo
        pos += 8 + tam + (tam & 1)
    if fmt is None or crudo is None:
        raise ValueError("WAV incompleto")
    formato, canales, sr, _, _, bits = fmt
    if formato == 3 and bits == 32:
        x = np.frombuffer(crudo, dtype="<f4").astype(np.float64)
    elif bits == 16:
        x = np.frombuffer(crudo, dtype="<i2").astype(np.float64) / 32768.0
    elif bits == 24:
        b = np.frombuffer(crudo[: len(crudo) // 3 * 3], dtype=np.uint8).reshape(-1, 3)
        x = ((b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16)) << 8 >> 8) / 8388608.0
    elif bits == 32:
        x = np.frombuffer(crudo, dtype="<i4").astype(np.float64) / 2147483648.0
    else:
        raise ValueError("formato no soportado: %s/%s bits" % (formato, bits))
    n = x.size // canales * canales
    return x[:n].reshape(-1, canales).T, sr


def medir_grabacion(x, sr, ventana_ms=10, umbral_db=12.0):
    """Números de una grabación (canales, muestras)."""
    mono = x.mean(axis=0)
    v = max(1, int(sr * ventana_ms / 1000))
    n = mono.size // v * v
    env = np.sqrt(np.mean(mono[:n].reshape(-1, v) ** 2, axis=1)) + 1e-9
    db = 20 * np.log10(env)
    suelo = np.maximum.accumulate(db[::-1])[::-1]                  # para no contar la cola como golpe
    golpes = []
    for i in range(5, len(db)):
        previo = np.min(db[max(0, i - 5):i])
        if db[i] - previo >= umbral_db and db[i] > -60 and (not golpes or i - golpes[-1] > 5):
            golpes.append(i)
    por_segundo = [20 * np.log10(np.sqrt(np.mean(mono[k * sr:(k + 1) * sr] ** 2)) + 1e-9) for k in range(mono.size // sr)]
    return {
        "segundos": mono.size / sr,
        "pico_db": 20 * np.log10(np.max(np.abs(x)) + 1e-9),
        "rms_db": 20 * np.log10(np.sqrt(np.mean(mono ** 2)) + 1e-9),
        "rms_por_segundo_db": [round(float(d), 1) for d in por_segundo],
        "golpes": len(golpes),
        "golpes_en_s": [round(i * ventana_ms / 1000.0, 2) for i in golpes[:40]],
        "silencio_pct": float(100.0 * np.mean(db < -60)),
        "satura": bool(np.max(np.abs(x)) >= 0.999),
    }


def main(argv):
    if len(argv) != 1:
        print(__doc__)
        return 2
    x, sr = leer_wav(argv[0])
    for k, v in medir_grabacion(x, sr).items():
        print("%-20s %s" % (k, v))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
