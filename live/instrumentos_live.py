#!/usr/bin/env python3
"""Herramientas de cadena de Live por el puente: cargar y verificar dispositivos, fotos para deshacer, la guitarra y
los clips de ejercicios.

Guitarra: vacía la cadena, carga las piezas de la receta en orden y vuelve a poner Erosion, Delay y Reverb con los
ajustes que tenías (guardados en respaldos/guitarra_original.json). guitarra_original() lo deshace.
Uso: python3 live/instrumentos_live.py guitarra <receta> | guitarra-original
"""
import json
import os
import shutil
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import instrumentos  # noqa: E402
import puente  # noqa: E402

RESPALDOS = os.path.join(AQUI, "..", "respaldos")
COLA_GUITARRA = [("Erosion", "query:AudioFx#Erosion"), ("Delay", "query:AudioFx#Delay"), ("Reverb", "query:AudioFx#Reverb")]


class Fallo(Exception):
    pass


def _nombres(ruta):
    x = puente.cmd("get_browser_items_at_path", path=ruta)
    return {i["name"]: i["uri"] for i in x.get("items", x)}


def uri_de(tipo, nombre):
    """URI del navegador de Live para una pieza; falla antes de tocar nada si no aparece."""
    if tipo == "nativo":
        lista, clave = _nombres("audio_effects"), nombre
    else:
        lista, clave = _nombres("user_library/Mis sonidos/" + instrumentos.CARPETAS[tipo]), nombre + ".adg"
    if clave not in lista:
        raise Fallo("«%s» no aparece en el navegador de Live" % nombre)
    return lista[clave]


def _pista(prefijo):
    s = puente.cmd("get_session_info")
    for i in range(s["track_count"]):
        t = puente.cmd("get_track_info", track_index=i)
        if t["name"].upper().startswith(prefijo):
            return i, t
    raise Fallo("no encuentro una pista que empiece con «%s»" % prefijo)


def _dispositivos(pista):
    return [d["name"] for d in puente.cmd("get_track_info", track_index=pista)["devices"]]


def _cargar(pista, uri, esperado, limite=25.0, en_lugar=False):
    antes = _dispositivos(pista)
    puente.cmd("load_browser_item", track_index=pista, item_uri=uri, append_device=not en_lugar, timeout=90)
    fin = time.monotonic() + limite
    while time.monotonic() < fin:
        ahora = _dispositivos(pista)
        if not en_lugar and len(ahora) > len(antes) and ahora != antes + [esperado]:
            raise Fallo("Live insertó «%s» fuera de orden: %s" % (esperado, ahora))
        if (en_lugar and esperado in ahora and ahora != antes and len(ahora) == len(antes)) or (not en_lugar and ahora == antes + [esperado]):
            return ahora
        time.sleep(0.4)
    raise Fallo("no terminó de cargar «%s» en %.0f s (hay %s)" % (esperado, limite, _dispositivos(pista)))


def _restaurar_parametros(pista, indice, params):
    """Pone cada parámetro por nombre; los que no se dejan (solo lectura) se ignoran."""
    for p in params:
        if p["name"] == "Device On":
            continue
        try:
            puente.cmd("set_device_parameter", track_index=pista, device_index=indice, parameter=p["name"], value=p["value"])
        except RuntimeError:
            pass


def _original(nombre):
    with open(os.path.join(RESPALDOS, nombre), encoding="utf-8") as f:
        return json.load(f)


def _guardar_foto(prefijo, pista, etiqueta):
    os.makedirs(RESPALDOS, exist_ok=True)
    foto = {}
    for i, d in enumerate(puente.cmd("get_track_info", track_index=pista)["devices"]):
        foto[str(i)] = {"name": d["name"], "class": d["class_name"],
                        "params": puente.cmd("get_device_parameters", track_index=pista, device_index=i)["parameters"]}
    ruta = os.path.join(RESPALDOS, "%s_%s_%s.json" % (prefijo, etiqueta, time.strftime("%Y%m%d-%H%M%S")))
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(foto, f, ensure_ascii=False)
    return ruta



def _uri_plugin(ruta, nombre):
    lista = _nombres("plugins/" + ruta)
    if nombre not in lista:
        raise Fallo("el plugin «%s» no aparece en el navegador de Live (%s)" % (nombre, ruta))
    return lista[nombre]



# ---------------------------------------------------------------- guitarra
def _vaciar(pista):
    for i in range(len(_dispositivos(pista)) - 1, -1, -1):
        puente.cmd("delete_device", track_index=pista, device_index=i)


def _poner_cola(pista):
    """Erosion, Delay y Reverb con los ajustes originales (por nombre)."""
    foto = _original("guitarra_original.json")
    por_nombre = {v["name"]: v["params"] for v in foto.values()}
    for nombre, uri in COLA_GUITARRA:
        despues = _cargar(pista, uri, nombre)
        _restaurar_parametros(pista, len(despues) - 1, por_nombre.get(nombre, []))


def piezas_guitarra(receta):
    uris = [(nombre, uri_de(tipo, nombre)) for tipo, nombre in receta["cadena"]]       # todo se resuelve antes de tocar
    _original("guitarra_original.json")                                                  # sin esa foto no hay cola ni vuelta atrás: se comprueba antes de vaciar
    return uris


def guitarra_aplicar(receta_id):
    """Cadena de la receta + Erosion/Delay/Reverb. Si algo falla en la mitad, vuelve a la guitarra original."""
    receta = next((r for r in instrumentos.PRESETS_GUITARRA if r["id"] == receta_id), None)
    if receta is None:
        raise Fallo("no existe la receta «%s»" % receta_id)
    pista, _ = _pista("GUITARRA")
    original = os.path.join(RESPALDOS, "guitarra_original.json")
    if not os.path.exists(original):          # primera vez en esta máquina: la cadena de hoy pasa a ser «la original»
        shutil.copyfile(_guardar_foto("guitarra", pista, "original"), original)
    uris = piezas_guitarra(receta)
    _guardar_foto("guitarra", pista, "antes_" + receta_id)
    try:
        _vaciar(pista)
        for nombre, uri in uris:
            _cargar(pista, uri, nombre)
        _poner_cola(pista)
    except Exception as error:
        try:
            guitarra_original()
        except Exception as error2:
            raise Fallo("falló (%s) y tampoco pude volver a la original (%s): revisa la pista GUITARRA" % (error, error2))
        raise Fallo("falló (%s); volví a la guitarra original (Durutti Column)" % error)
    return _dispositivos(pista)


def guitarra_original():
    """Durutti Column limpio + Erosion, Delay y Reverb, con los ajustes del 24-nov-2026."""
    pista, _ = _pista("GUITARRA")
    foto = _original("guitarra_original.json")
    uri = uri_de("tono", foto["0"]["name"])                          # se resuelve antes de vaciar: si falla, la pista queda intacta
    _vaciar(pista)
    _cargar(pista, uri, foto["0"]["name"])
    _restaurar_parametros(pista, 0, foto["0"]["params"])
    _poner_cola(pista)
    return _dispositivos(pista)


# ---------------------------------------------------------------- ejercicios: crear clip MIDI en Live
def crear_clip_ejercicio(instrumento, semana, ejercicio):
    """Crea un clip MIDI en la pista PIANO o GUITARRA con las notas del ejercicio.
    Devuelve dict con info del clip creado.
    Nota: usa comandos del puente AbletonMCP que deben existir en el bridge.
    Si los comandos de clip MIDI no están disponibles, lanza Fallo descriptivo."""
    import json
    import os
    import re

    # Cargar datos de ejercicios
    ruta_ej = os.path.join(os.path.dirname(__file__), "..", "datos", "ejercicios.json")
    with open(ruta_ej, encoding="utf-8") as f:
        data = json.load(f)

    inst_data = data[instrumento]
    sem_data = next((s for s in inst_data["semanas"] if s["semana"] == semana), None)
    if sem_data is None:
        raise Fallo("semana %d no existe para %s" % (semana, instrumento))
    ej_data = next((e for e in sem_data["ejercicios"] if e["num"] == ejercicio), None)
    if ej_data is None:
        raise Fallo("ejercicio %d no existe en semana %d" % (ejercicio, semana))

    notas_raw = ej_data.get("notas", [])
    if not notas_raw:
        raise Fallo("el ejercicio %d no tiene notas (es un resumen semanal)" % ejercicio)

    compases = ej_data.get("compases", 4)
    tempo = ej_data.get("tempo", 60)

    # Validar que compases y tempo sean positivos
    if not isinstance(compases, (int, float)) or compases <= 0:
        raise Fallo("compases debe ser un número positivo (ejercicio %d)" % ejercicio)
    if not isinstance(tempo, (int, float)) or tempo <= 0:
        raise Fallo("tempo debe ser un número positivo (ejercicio %d)" % ejercicio)

    # Determinar pista
    if instrumento == "piano":
        track_name = "PIANO"
    elif instrumento == "guitarra":
        track_name = "GUITARRA"
    else:
        raise Fallo("instrumento debe ser 'piano' o 'guitarra'")

    pista_idx, pista = _pista(track_name)
    if not pista.get("is_midi_track"):
        raise Fallo("La pista %s solo recibe audio. Elige un ejercicio para una pista MIDI." % track_name)
    slot = next((ranura["index"] for ranura in pista["clip_slots"] if not ranura["has_clip"]), None)
    if slot is None:
        raise Fallo("La pista %s necesita una ranura libre para el ejercicio." % track_name)

    # Crear clip nuevo
    clip_len = compases * 4  # 4 pulsos por compás

    # Convertir notas: acepta "C4", "Eb4", "F#4" (simple) o "C4E4G4" (acorde concatenado)
    # Devuelve lista de pitches MIDI
    def parse_notas(nota_str):
        """Parsea string de nota(s) y devuelve lista de pitches MIDI.
        Acepta: 'C4' (simple), 'C4E4G4' (acorde concatenado), 'C4 Eb4 G4' (separado por espacio)."""
        if not nota_str:
            return []
        # Si tiene espacios, separar por espacio
        if " " in nota_str:
            partes = nota_str.split()
        else:
            # Dividir en grupos de 2-3 chars: nota + octava (ej: C4, Eb4, F#4)
            # Patrón: letra + alteración opcional + dígito(s)
            partes = re.findall(r"[A-G][b#]?\d+", nota_str)
        pitches = []
        for p in partes:
            m = re.match(r"([A-G][b#]?)(\d+)", p)
            if not m:
                continue
            nombre, octava = m.groups()
            octava = int(octava)
            base = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
            alter = {"b": -1, "#": 1}
            pitch = base[nombre[0]] + (alter.get(nombre[1], 0) if len(nombre) > 1 else 0)
            pitches.append(12 * (octava + 1) + pitch)
        return pitches

    # Crear notas MIDI para el clip
    midi_notas = []  # cada elemento: [pitch, start, dur, vel, mute]
    for i, n in enumerate(notas_raw):
        pitches = parse_notas(n)
        if not pitches:
            continue
        start = i * 1.0  # 1 pulso entre eventos
        if start >= clip_len:
            break
        dur = min(1.0, clip_len - start)
        for pitch in pitches:
            midi_notas.append([pitch, start, dur, 100, False])

    if not midi_notas:
        raise Fallo("no se pudieron convertir las notas a MIDI")

    # Crear clip vía puente AbletonMCP
    # El puente crea el clip con create_clip; add_notes_to_clip reemplaza todas las notas.
    try:
        puente.cmd("create_clip", track_index=pista_idx, clip_index=slot, length=clip_len)
        puente.cmd("add_notes_to_clip", track_index=pista_idx, clip_index=slot,
                   notes=[dict(zip(("pitch", "start_time", "duration", "velocity", "mute"), n)) for n in midi_notas])
        # Activar loop
        puente.cmd("set_clip_loop", track_index=pista_idx, clip_index=slot, loop_start=0, loop_end=clip_len)
        # Nombre del clip
        nombre_clip = "%s S%02d E%02d" % (instrumento.capitalize(), semana, ejercicio)
        puente.cmd("set_clip_name", track_index=pista_idx, clip_index=slot, name=nombre_clip)
    except RuntimeError as e:
        msg = str(e)
        if "unknown command" in msg.lower() or "not found" in msg.lower() or "method not found" in msg.lower():
            raise Fallo("el puente AbletonMCP no soporta creación de clips MIDI (falta create_midi_clip/add_notes_to_clip). Usa Live manualmente.")
        raise Fallo("no se pudo crear clip MIDI en %s: %s" % (track_name, e))
    except Exception as e:
        raise Fallo("no se pudo crear clip MIDI en %s: %s" % (track_name, e))

    return {"clip": "creado", "track": track_name, "slot": slot, "nombre": nombre_clip, "notas": len(midi_notas), "compases": compases, "tempo": tempo}


if __name__ == "__main__":
    accion = sys.argv[1] if len(sys.argv) > 1 else ""
    try:
        if accion == "guitarra":
            print(guitarra_aplicar(sys.argv[2]))
        elif accion == "guitarra-original":
            print(guitarra_original())
        else:
            print(__doc__)
            sys.exit(2)
    except (Fallo, puente.PuenteCerrado, RuntimeError) as e:
        print("ERROR:", e, file=sys.stderr)
        sys.exit(1)
