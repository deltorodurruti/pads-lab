"""Cadenas de dispositivos en una pista de Live: cargar, fijar parámetros, vaciar y reemplazar.
También la receta del timbre glitch (Drift → Hysteresis → Fracture) que el teclado dividido ofrece como sonido."""
import time

import puente

URI_DRIFT = "query:Synths#Drift"
URI_HYSTERESIS = "query:Plugins#AUv2:Glitchmachines:Hysteresis"
URI_FRACTURE = "query:Plugins#AUv2:Glitchmachines:Fracture"
RECETA_DRIFT = {"Osc 1 Wave": 0, "Osc 2 On": 0, "Noise Gain": 0.4, "Env 1 Attack": "1 ms", "Env 1 Decay": "140 ms",
                "Env 1 Sustain": 1.0, "Env 1 Release": "30 ms", "LP Freq": 1.0, "Osc 1 Gain": 0.8, "Volume": 0.5}
RECETA_HYSTERESIS = {"Dry/Wet": 0.5, "Delay Feedback": 0.35, "Stutter Mix": 0.6, "Stutter Speed": 0.3, "Mod FX Amount": 0.12,
                     "Cutoff Mod Depth": 0.4, "Filter Cutoff": 0.55, "Out Level": 0.84}
RECETA_FRACTURE = {"Dry/Wet": 0.55, "Buffer Size": 0.22, "Buffer Repeats": 0.18, "Buffer Speed Ratio": 0.75, "LFO1 Wave": 5,
                   "LFO1 Rate": 0.35, "Buffer Size Mod": 0.35, "Buffer Repeats Mod": 0.3, "Delay Mix": 0.0, "Amp": 0.84}


def fijar(pista, dispositivo, parametros):
    for nombre, valor in parametros.items():
        puente.cmd("set_device_parameter", track_index=pista, device_index=dispositivo, parameter=nombre, value=valor)


def vaciar_pista(pista):
    for _ in range(len(puente.cmd("get_track_info", track_index=pista)["devices"])):
        puente.cmd("delete_device", track_index=pista, device_index=0)


class NoEntro(RuntimeError):
    """El puente aceptó la carga pero el dispositivo no apareció en la pista (distinto de un error del puente)."""


def cargar(pista, uri, nombre_esperado, limite=20.0):
    """Carga un elemento del navegador y espera a que aparezca en la pista. Devuelve el índice del dispositivo nuevo."""
    antes = [d["name"] for d in puente.cmd("get_track_info", track_index=pista)["devices"]]
    puente.cmd("load_browser_item", track_index=pista, item_uri=uri)
    fin = time.monotonic() + limite
    while True:
        nombres = [d["name"] for d in puente.cmd("get_track_info", track_index=pista)["devices"]]
        if nombre_esperado in nombres and (len(nombres) > len(antes) or nombres != antes):   # Live reemplaza en el sitio un instrumento por otro
            return len(nombres) - 1 - nombres[::-1].index(nombre_esperado)
        if time.monotonic() > fin:
            raise NoEntro("no se cargó «%s» en la pista %d tras %.0f s (hay %s)" % (nombre_esperado, pista, limite, nombres))
        time.sleep(0.4)


def reemplazar_instrumento(pista, uri, nombre_nuevo):
    """Carga el nuevo y solo después quita los demás. Si Live no lo deja entrar en el sitio, vacía la pista y lo carga limpio."""
    try:
        nuevo = cargar(pista, uri, nombre_nuevo, limite=8.0)
    except NoEntro:
        # Live no cambia un Instrument Rack por una muestra en el sitio: el puente dice «cargado» y la pista no cambia.
        # Esa pista es de un pad, así que se vacía y se carga en limpio (en una pista vacía la muestra siempre entra).
        vaciar_pista(pista)
        nuevo = cargar(pista, uri, nombre_nuevo)
    nombres = [d["name"] for d in puente.cmd("get_track_info", track_index=pista)["devices"]]
    for i in range(len(nombres) - 1, -1, -1):
        if i != nuevo:
            puente.cmd("delete_device", track_index=pista, device_index=i)

