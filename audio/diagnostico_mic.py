#!/usr/bin/env python3
"""Diagnóstico del micrófono USB (HyperX QuadCast) sin colgarse.

Uso: python3 audio/diagnostico_mic.py [--segundos 3] [--sin-grabar]
Solo lee y graba a un archivo temporal; no cambia ajustes del Mac.
"""
import argparse
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile

# El HyperX QuadCast usa un chip C-Media; si su EEPROM pierde los nombres,
# macOS lo muestra con el nombre genérico del chip (mismo VID:PID).
CMEDIA_GENERICO = ("0x0d8c", "0x016c")
NOMBRE_GENERICO = "USB Advanced Audio Device"
TCC = os.path.expanduser("~/Library/Application Support/com.apple.TCC/TCC.db")
UMBRAL_RUIDO_DB = -50.0   # piso de ruido aceptable en silencio
UMBRAL_ZUMBIDO_DB = 6.0   # graves sobre medios que delatan zumbido eléctrico


def entradas(perfil_audio):
    """Dispositivos con canales de entrada, desde `system_profiler SPAudioDataType -json`."""
    salida = []
    for grupo in perfil_audio.get("SPAudioDataType", []):
        for d in grupo.get("_items", []):
            if d.get("coreaudio_device_input"):
                salida.append({
                    "nombre": d.get("_name", ""),
                    "fabricante": d.get("coreaudio_device_manufacturer", ""),
                    "canales": d["coreaudio_device_input"],
                    "hz": d.get("coreaudio_device_srate"),
                    "usb": d.get("coreaudio_device_transport") == "coreaudio_device_type_usb",
                    "por_defecto": d.get("coreaudio_default_audio_input_device") == "spaudio_yes",
                })
    return salida


def usb_cmedia_generico(perfil_usb):
    """True si hay un C-Media 0d8c:016c conectado (el QuadCast con EEPROM genérica)."""
    pendientes = list(perfil_usb.get("SPUSBDataType", []))
    while pendientes:
        d = pendientes.pop()
        pendientes.extend(d.get("_items", []))
        vid = d.get("vendor_id", "").split()[0] if d.get("vendor_id") else ""
        if (vid, d.get("product_id", "")) == CMEDIA_GENERICO:
            return True
    return False


def permiso_terminal(ruta=TCC, cliente="com.apple.Terminal"):
    """'si', 'no' o 'desconocido' según el registro de privacidad del usuario."""
    try:
        con = sqlite3.connect(f"file:{ruta}?mode=ro", uri=True)
        fila = con.execute("select auth_value from access where service='kTCCServiceMicrophone' and client=?",
                           (cliente,)).fetchone()
        con.close()
    except sqlite3.Error:
        return "desconocido"
    if fila is None:
        return "desconocido"
    return "si" if fila[0] == 2 else "no"


def clasificar_captura(codigo, stderr, colgado):
    """Separa 'sin permiso' de 'no responde': antes se confundían."""
    if "Cannot use" in stderr:
        return "sin_permiso"
    if colgado:
        return "no_responde"
    return "ok" if codigo == 0 else "error"


def leer_db(stderr, campo):
    m = re.search(rf"{campo}:\s*(-?[\d.]+|-inf) dB", stderr)
    if not m:
        return None
    return float("-inf") if m.group(1) == "-inf" else float(m.group(1))


def veredicto(niveles):
    """Consejos a partir de pico, promedio y bandas (graves vs 1 kHz)."""
    consejos = []
    pico = niveles.get("pico")
    if pico is None or pico == float("-inf") or pico < -60:
        return ["Silencio total: revisa el botón de silencio de arriba (luz roja apagada = silenciado) y la ganancia."]
    if pico > -1:
        consejos.append("Satura: baja la rueda de ganancia de abajo.")
    piso = niveles.get("piso")
    if pico <= -1 and piso is not None and piso > UMBRAL_RUIDO_DB:  # saturado, el piso no se puede medir
        consejos.append("Ruido de fondo alto para silencio: baja ganancia, acércate al micrófono y usa patrón cardioide.")
    graves, medios = niveles.get("graves"), niveles.get("medios")
    if graves is not None and medios is not None and graves - medios > UMBRAL_ZUMBIDO_DB:
        consejos.append("Zumbido grave (50-100 Hz): conéctalo directo al Mac sin hub, lejos de cargadores; en Live, EQ Eight con corte en 80 Hz.")
    return consejos or ["Señal limpia."]


def ffmpeg(args, limite):
    """Corre ffmpeg con tope de tiempo; devuelve (código, stderr, colgado)."""
    try:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-nostdin", *args],
                           capture_output=True, text=True, timeout=limite)
        return r.returncode, r.stderr, False
    except subprocess.TimeoutExpired as e:
        err = e.stderr.decode(errors="replace") if isinstance(e.stderr, bytes) else (e.stderr or "")
        return None, err, True


def medir(wav):
    niveles = {}
    _, err, _ = ffmpeg(["-i", wav, "-af", "volumedetect", "-f", "null", "-"], 20)
    niveles["pico"], niveles["promedio"] = leer_db(err, "max_volume"), leer_db(err, "mean_volume")
    for clave, filtro in (("graves", "lowpass=f=120"), ("medios", "bandpass=f=1000:w=400")):
        _, err, _ = ffmpeg(["-i", wav, "-af", f"{filtro},volumedetect", "-f", "null", "-"], 20)
        niveles[clave] = leer_db(err, "mean_volume")
    _, err, _ = ffmpeg(["-i", wav, "-af", "astats=measure_perchannel=none", "-f", "null", "-"], 20)
    m = re.search(r"Noise floor dB:\s*(-?[\d.]+|-inf)", err)
    niveles["piso"] = (float("-inf") if m.group(1) == "-inf" else float(m.group(1))) if m else None
    return niveles


def perfil(tipo):
    r = subprocess.run(["system_profiler", tipo, "-json"], capture_output=True, text=True, timeout=60)
    return json.loads(r.stdout or "{}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--segundos", type=float, default=3)
    ap.add_argument("--sin-grabar", action="store_true")
    a = ap.parse_args(argv)

    lista = entradas(perfil("SPAudioDataType"))
    generico = usb_cmedia_generico(perfil("SPUSBDataType"))
    for d in lista:
        marca = " (entrada por defecto)" if d["por_defecto"] else ""
        print(f"- {d['nombre']} · {d['fabricante']} · {d['canales']} canales · {d['hz']} Hz{marca}")
    mic = next((d for d in lista if "quadcast" in d["nombre"].lower()), None) or \
        next((d for d in lista if d["nombre"] == NOMBRE_GENERICO), None)
    if mic is None:
        print("No veo el HyperX: desconéctalo y conéctalo directo al Mac.")
        return 2
    if generico:
        print("El HyperX aparece con el nombre genérico del chip C-Media (EEPROM sin nombre). Funciona igual en el Mac; no es un tema de codecs.")
    permiso = permiso_terminal()
    print(f"Permiso de micrófono para Terminal: {permiso}")
    if a.sin_grabar:
        return 0

    with tempfile.TemporaryDirectory() as tmp:
        wav = os.path.join(tmp, "mic.wav")
        codigo, err, colgado = ffmpeg(["-y", "-f", "avfoundation", "-i", f":{mic['nombre']}",
                                       "-t", str(a.segundos), wav], a.segundos + 10)
        estado = clasificar_captura(codigo, err, colgado)
        if estado == "sin_permiso":
            print("macOS no deja grabar a Terminal: Ajustes > Privacidad y seguridad > Micrófono > activar Terminal y reabrirla.")
            return 3
        if estado != "ok" or not os.path.exists(wav):
            print("El micrófono no responde: desconéctalo, espera 5 s, conéctalo directo (sin hub) y repite.")
            return 4
        niveles = medir(wav)
    print("Niveles (dB): " + ", ".join(f"{k} {v:.1f}" for k, v in niveles.items() if v is not None))
    for c in veredicto(niveles):
        print(f"* {c}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
