#!/usr/bin/env python3
"""Aplica dos partes del teclado a pistas MIDI existentes de Ableton."""
import json
import os
import sys
from functools import lru_cache

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "sonidos"))
import cadena  # noqa: E402
import generar  # noqa: E402
import instrumentos  # noqa: E402
import puente  # noqa: E402
import tonos  # noqa: E402
from instrumentos_live import _cargar, _guardar_foto, _restaurar_parametros, _uri_plugin, uri_de, Fallo  # noqa: E402

MODOS = ("una", "dividir", "superponer")
GLITCH = {"Drift", "Hysteresis", "Fracture"}
PISTA_PADS = "PADS"                     # la del Drum Rack de los pads (live/pads_libres.py): nunca es una parte del teclado
CATEGORIAS_NAVEGADOR = ("audio_effects", "midi_effects", "instruments", "sounds", "drums", "user_library", "samples")
RANGO_TECLADO = (36, 96)
RUTA_CATALOGO = os.path.join(os.path.dirname(__file__), "..", "app", "data", "instrumentos.json")
_FOTOS_ULTIMAS = []

@lru_cache(maxsize=1)
def _catalogo():
    with open(RUTA_CATALOGO, encoding="utf-8") as f:
        return json.load(f)

def _item(sonido):
    try:
        return _catalogo()[sonido]
    except (KeyError, TypeError):
        raise ValueError("sonido no existe en el catálogo: %s" % sonido)

def _tono(valor):
    if valor is None:
        return generar.T0
    if isinstance(valor, str):
        pc, modo = tonos.leer(valor)
        return tonos.Transpositor(pc, modo)
    return valor

def _sonido_uri(sonido, tono=None, log=print):
    item = _item(sonido)
    origen = item.get("origen")
    nombre = item.get("modelo") or item.get("nombre") or sonido
    if origen in ("plugin_auv2", "plugin_vst3"):
        return _uri_plugin(item["ruta_plugin"], nombre)
    if origen == "ableton_user_library":
        por_ruta = {ruta: clave for clave, ruta in instrumentos.CARPETAS.items()}
        clave = por_ruta.get(item.get("ruta_carpeta"))
        if not clave:
            raise ValueError("carpeta de sonido desconocida: %s" % item.get("ruta_carpeta"))
        return uri_de(clave, nombre)
    if origen in ("piano_otro", "piano_propuesta"):          # presets .adg de la carpeta de pianos
        return uri_de("piano", item.get("modelo") or nombre)
    if origen == "pad_lazo":
        carpeta = item.get("carpeta") or generar.CARPETA_ABLETON
        ident = item.get("id", sonido)
        ruta = generar.generar([ident], carpeta, forzar=False, tono=_tono(tono))[ident]
        return "query:UserLibrary#Samples:Pads%%20Lab:%s" % os.path.basename(ruta)
    if origen == "pad_glitch":
        return None
    raise ValueError("origen de sonido no disponible para teclado: %s" % origen)

def rangos(modo, corte):
    if modo == "una": return (0, 127), None
    if modo == "superponer": return (0, 127), (0, 127)
    if modo == "dividir": return (0, corte - 1), (corte, 127 - corte)
    raise ValueError("modo inválido: %s" % modo)

def _pista_por_nombre(pistas, nombre):
    return next((p for p in pistas if p.get("name") == nombre), None)

def validar(estado: dict, pistas: list[dict], forzar: bool = False) -> dict:
    if not isinstance(estado, dict) or estado.get("modo") not in MODOS:
        raise ValueError("modo inválido")
    corte = estado.get("corte")
    if type(corte) is not int or not RANGO_TECLADO[0] < corte <= RANGO_TECLADO[1]:
        raise ValueError("corte fuera del rango 37-96 o no es entero")
    a, b = estado.get("parteA"), estado.get("parteB")
    if not isinstance(a, dict) or not a.get("pista") or not a.get("sonido"):
        raise ValueError("Parte A incompleta")
    if estado["modo"] != "una" and not isinstance(b, dict):
        raise ValueError("Parte B es obligatoria en este modo")
    for nombre, parte in [("A", a)] + ([("B", b)] if b else []):
        if parte.get("pista") == PISTA_PADS:
            raise ValueError("la pista «%s» es la de los pads: el teclado no puede usarla (Parte %s)" % (PISTA_PADS, nombre))
        pista = _pista_por_nombre(pistas, parte.get("pista"))
        if pista is None: raise ValueError("la pista «%s» no existe en Live" % parte.get("pista"))
        if not pista.get("is_midi_track"): raise ValueError("la pista «%s» no es MIDI" % parte["pista"])
    if b:
        problemas = []
        if b["pista"] == a["pista"]: problemas.append("es la misma pista que Parte A")
        n = b["pista"].upper()
        if "GLITCH" in n or n.startswith("PULSO"): problemas.append("la pista la usan los pads")
        if problemas and not forzar: raise ValueError("Parte B " + " y ".join(problemas) + "; usa forzar=true")
    return estado

def _pistas_live():
    sesion = puente.cmd("get_session_info")
    return [puente.cmd("get_track_info", track_index=i) for i in range(sesion["track_count"])]

def _asegurar_pitch(indice, log):
    info = puente.cmd("get_track_info", track_index=indice)
    encontrado = next((i for i, d in enumerate(info.get("devices", [])) if d.get("class_name") == "MidiPitcher"), None)
    if encontrado is None:
        puente.cmd("load_browser_item", track_index=indice, item_uri="query:MidiFx#Pitch")
        info = puente.cmd("get_track_info", track_index=indice)
        encontrado = next((i for i, d in enumerate(info.get("devices", [])) if d.get("class_name") == "MidiPitcher"), None)
        if encontrado is None: raise RuntimeError("Live no insertó el dispositivo Pitch")
    if encontrado != 0: log("La pista «%s» tiene Pitch en la posición %d; no se puede mover." % (info.get("name"), encontrado))
    return encontrado

def _entrada(indice, log):
    ruteo = puente.cmd("get_track_routing", track_index=indice)
    opciones = ruteo.get("available_input_routing_types", [])
    elegido = next((x.get("display_name") for x in opciones if "keylab" in x.get("display_name", "").casefold() or "kl essential" in x.get("display_name", "").casefold()), "All Ins")
    log("Entrada de la pista %d: %s" % (indice, elegido))
    puente.cmd("set_track_routing", track_index=indice, field="input_routing_type", display_name=elegido)

def _cargar_sonido(parte, indice, tono, log):
    item = _item(parte["sonido"]); nombre = parte.get("nombre") or item.get("nombre") or item.get("modelo") or parte["sonido"]
    if item.get("origen") == "pad_glitch":
        cadena.vaciar_pista(indice)
        for uri, esperado in ((cadena.URI_DRIFT, "Drift"), (cadena.URI_HYSTERESIS, "Hysteresis"), (cadena.URI_FRACTURE, "Fracture")): cadena.cargar(indice, uri, esperado)
        for dispositivo, receta in enumerate((cadena.RECETA_DRIFT, cadena.RECETA_HYSTERESIS, cadena.RECETA_FRACTURE)): cadena.fijar(indice, dispositivo, receta)
        return
    if item.get("origen") == "pad_lazo":
        cadena.reemplazar_instrumento(indice, _sonido_uri(parte["sonido"], tono=tono, log=log), nombre)
        return
    actuales = [d.get("name") for d in puente.cmd("get_track_info", track_index=indice).get("devices", [])]
    if nombre in actuales or item.get("modelo") in actuales:          # ya está: recargarlo borraría los efectos de la pista
        log("«%s» ya está en la pista; no se vuelve a cargar." % nombre)
        return
    if set(actuales) & GLITCH:                                         # los efectos del Glitch no son del instrumento nuevo
        cadena.vaciar_pista(indice)
        _cargar(indice, _sonido_uri(parte["sonido"], tono=tono, log=log), nombre, en_lugar=False)
        return
    try:
        _cargar(indice, _sonido_uri(parte["sonido"], tono=tono, log=log), nombre, en_lugar=True)
    except Fallo:
        cadena.vaciar_pista(indice)
        _cargar(indice, _sonido_uri(parte["sonido"], tono=tono, log=log), nombre, en_lugar=False)

def _aplicar_parte(parte, rango, indice, log, tono=None):
    ruta = _guardar_foto("teclado", indice, "antes_%d" % indice); _FOTOS_ULTIMAS.append((indice, ruta))
    _cargar_sonido(parte, indice, tono, log); pitch = _asegurar_pitch(indice, log)
    lowest, rango_pitch = rango
    for nombre, valor in (("Lowest", lowest), ("Range", rango_pitch), ("Mode", 0)): puente.cmd("set_device_parameter", track_index=indice, device_index=pitch, parameter=nombre, value=valor)
    _entrada(indice, log); puente.cmd("set_track_monitoring", track_index=indice, state=0)
    leido = puente.cmd("get_device_parameters", track_index=indice, device_index=pitch)
    valores = {p.get("name"): p.get("value") for p in leido.get("parameters", [])}; esperado = {"Lowest": lowest, "Range": rango_pitch, "Mode": 0}
    if any(valores.get(n) != v for n, v in esperado.items()): raise RuntimeError("Live devolvió parámetros de Pitch distintos: %s" % valores)
    return {"pista": parte["pista"], "sonido": parte["sonido"], "lowest": lowest, "range": rango_pitch}

def aplicar(estado: dict, log=print) -> dict:
    global _FOTOS_ULTIMAS
    _FOTOS_ULTIMAS = []; pistas = _pistas_live(); validar(estado, pistas, forzar=bool(estado.get("forzar")))
    por_nombre = {p["name"]: i for i, p in enumerate(pistas)}; a, b = rangos(estado["modo"], estado["corte"]); partes_estado = [estado["parteA"]] + ([estado["parteB"]] if estado.get("parteB") else [])
    partes = [_aplicar_parte(partes_estado[0], a, por_nombre[partes_estado[0]["pista"]], log, estado.get("tono"))]
    if len(partes_estado) == 2: partes.append(_aplicar_parte(partes_estado[1], b, por_nombre[partes_estado[1]["pista"]], log, estado.get("tono")))
    fotos = [{"pista": p["pista"], "indice": i, "ruta": r} for p, (i, r) in zip(partes_estado, _FOTOS_ULTIMAS)]
    return {"partes": partes, "fotos": fotos}

def _catalogo_por_nombre(nombre):
    for clave, item in _catalogo().items():
        if nombre in (item.get("nombre"), item.get("modelo")): return clave
    return None

def _uri_de_dispositivo(nombre, clase):
    """URI para volver a cargar un dispositivo de una foto: Pitch, las piezas del Glitch, el catálogo o el navegador de Live."""
    if clase == "MidiPitcher":
        return "query:MidiFx#Pitch"
    glitch = {"Drift": cadena.URI_DRIFT, "Hysteresis": cadena.URI_HYSTERESIS, "Fracture": cadena.URI_FRACTURE}
    if nombre in glitch:
        return glitch[nombre]
    clave = _catalogo_por_nombre(nombre)
    if clave:
        return _sonido_uri(clave)
    for categoria in CATEGORIAS_NAVEGADOR:
        try:
            r = puente.cmd("search_browser", query=nombre, category=categoria, timeout=30)
        except RuntimeError:
            continue
        uri = next((m["uri"] for m in r.get("matches", []) if os.path.splitext(m.get("name", ""))[0] == nombre or m.get("name") == nombre), None)
        if uri:
            return uri
    raise RuntimeError("no puedo restaurar el dispositivo «%s»: no lo encuentro en Live" % nombre)


def deshacer(fotos=None, log=print) -> None:
    """Deja cada pista como en su foto: si la cadena cambió, la vacía y la vuelve a armar en orden; luego los parámetros.
    Todas las URI se resuelven antes de tocar nada. Nunca usa undo."""
    fotos = fotos if fotos is not None else [{"indice": i, "ruta": r} for i, r in _FOTOS_ULTIMAS]
    for foto in reversed(fotos):
        with open(foto["ruta"], encoding="utf-8") as f:
            original = [d for _, d in sorted(json.load(f).items(), key=lambda kv: int(kv[0]))]
        indice, nombres = foto["indice"], [d.get("name") for d in original]
        actuales = [d.get("name") for d in puente.cmd("get_track_info", track_index=indice).get("devices", [])]
        if actuales != nombres:
            uris = [_uri_de_dispositivo(d.get("name"), d.get("class")) for d in original]
            cadena.vaciar_pista(indice)
            for uri, nombre in zip(uris, nombres):
                _cargar(indice, uri, nombre, en_lugar=False)
        for di, dispositivo in enumerate(original):
            _restaurar_parametros(indice, di, dispositivo.get("params", []))
        log("Foto restaurada en la pista %d" % indice)
