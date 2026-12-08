"""Pads con cualquier sonido: cada pad del KeyLab prende o apaga su propia muestra en el Drum Rack de la pista PADS.

Fondos, ritmos y efectos suenan en bucle mientras el pad está encendido; los golpes se repiten a cada pulso.
El script del teclado (modo Drum Rack: "pad_note" en cada parte) silencia o deja sonar cada pad sin cortar a los demás.
"""
import copy
import glob
import hashlib
import json
import os
import re
import shutil
import time

import puente
import tonalidad

PISTA = "PADS"
NOTA_BASE = 36                  # pad 1 = C1 en el Drum Rack
LARGO = 64.0                    # pulsos del clip de la pista: 16 compases de 4/4
EXTENSIONES = (".wav", ".aif", ".aiff", ".flac", ".mp3", ".ogg")
MODOS = ("bucle", "golpe")
PERILLAS = [{"label": "Velocidad", "explica": "Perilla 1: baja y sube el tempo de Live, de 60 a 160 bpm.",
             "targets": [{"song": "tempo", "bpm": [60, 160]}]}]
CATEGORIAS = ("Fondos", "Ritmos", "Golpes", "Efectos")
MUESTRAS = os.path.expanduser("~/Music/Ableton/User Library/Samples")
ELECCION = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "data", "pads_libres.json")
PERFIL = os.path.expanduser("~/Music/Ableton/User Library/Remote Scripts/KeyLab_Essential_8Pads/patterns_vrioon.json")


def _core():
    for ruta in sorted(glob.glob("/Applications/Ableton Live 12*.app/Contents/App-Resources/Core Library/Samples")):
        return ruta
    return None


def fuentes():
    """(carpeta, categoría fija o None = según el nombre, recursivo, etiqueta de la fuente)."""
    core = _core()
    lista = [(os.path.join(MUESTRAS, "Pads Lab"), "Fondos", False, "Pads Lab")]
    if core:
        lista += [(os.path.join(core, "Loops", "Texture"), "Fondos", True, "Ableton"),
                  (os.path.join(core, "Loops", "Tonal"), "Fondos", True, "Ableton"),
                  (os.path.join(core, "Loops", "Drums"), "Ritmos", True, "Ableton"),
                  (os.path.join(core, "Loops", "FX"), "Efectos", True, "Ableton"),
                  (os.path.join(core, "One Shots", "Drums"), "Golpes", True, "Ableton"),
                  (os.path.join(core, "One Shots", "FX"), "Efectos", True, "Ableton")]
    return lista + [(os.path.join(MUESTRAS, "Pads Lab", "Descargas"), None, True, "Descargas")]


def categoria_por_nombre(ruta):
    """Para las descargas, que no vienen ordenadas: se deduce de las palabras del nombre y, si no dice nada, de las
    carpetas (el nombre va primero: «Music Loops/Drum Oneshots/Kick - 010» es un golpe, no un ritmo)."""
    for texto in (os.path.basename(ruta).lower(), ruta.lower()):
        palabras_del_nombre = re.findall(r"[a-z]+", texto)       # por comienzo de palabra: «sharp» no es «arp»
        for categoria, palabras in _PALABRAS:
            if any(w.startswith(p) for w in palabras_del_nombre for p in palabras):
                return categoria
    return "Efectos"


_PALABRAS = (
    ("Fondos", ("ambi", "pad", "drone", "dron", "texture", "textura", "atmos", "choir", "coro", "flute", "flauta",
                "piano", "rhodes", "organ", "string", "cuerda", "cello", "violin", "swell", "cinematic", "vox",
                "voice", "voz", "vocal", "brass", "lead", "pluck", "keys", "guitar", "chord", "melod", "arp",
                "instrument")),
    ("Ritmos", ("loop", "beat", "groove", "break", "bpm")),
    ("Golpes", ("drum", "kick", "snare", "hat", "hihat", "bd", "sn", "perc", "tom", "clap", "elec", "bass", "bajo")),
)


def _id(ruta):
    return hashlib.sha1(ruta.encode("utf-8")).hexdigest()[:12]


def _archivos(carpeta, recursivo):
    if not os.path.isdir(carpeta):
        return []
    if not recursivo:
        return [os.path.join(carpeta, n) for n in sorted(os.listdir(carpeta)) if n.lower().endswith(EXTENSIONES)]
    salida = []
    for raiz, dirs, nombres in os.walk(carpeta):
        dirs.sort()
        salida += [os.path.join(raiz, n) for n in sorted(nombres) if n.lower().endswith(EXTENSIONES)]
    return salida


def biblioteca():
    """Todos los sonidos que puede tocar un pad: [{id, nombre, categoria, modo, ruta, fuente}]."""
    vistos, sonidos = set(), []
    for carpeta, fija, recursivo, fuente in fuentes():
        for ruta in _archivos(carpeta, recursivo):
            if ruta in vistos:
                continue
            vistos.add(ruta)
            cat = fija or categoria_por_nombre(os.path.relpath(ruta, carpeta))
            nombre = os.path.splitext(os.path.basename(ruta))[0].replace("_", " ").strip()
            sonidos.append({"id": _id(ruta), "nombre": nombre, "categoria": cat,
                            "modo": "golpe" if cat == "Golpes" else "bucle", "ruta": ruta, "fuente": fuente})
    return sonidos


def por_omision(sonidos):
    """Ocho pads para empezar: cuatro fondos, tres ritmos y un golpe (o lo que haya)."""
    elegidos, familias = [], set()
    for cat, cuantos in (("Fondos", 4), ("Ritmos", 3), ("Golpes", 1)):
        de_esta = []
        for s in sonidos:
            familia = (s["nombre"].split() or [s["id"]])[0].lower()   # «aire 20s» y «aire 29s» son el mismo sonido
            if s["categoria"] == cat and familia not in familias and len(de_esta) < cuantos:
                familias.add(familia)
                de_esta.append(s)
        elegidos += de_esta
    resto = [s for s in sonidos if s not in elegidos]
    return [{"id": s["id"], "modo": s["modo"]} for s in (elegidos + resto)[:8]]


# Estilos: 8 pads de un clic y el tempo al que suenan bien sus lazos. Cada pad se busca por el comienzo del nombre.
ESTILOS = [
    # Grabaciones de 99Sounds Project Pegasus (descarga gratis): aparecen solo si están en Descargas.
    {"nombre": "Vangelis (Project Pegasus)", "tempo": 70, "pads": [
        "Cinema Pad", "Synth Strings", "Fairlight Vocal", "Glass Choir",
        "Breathy Saw", "Northern Lights", "Futura Flute", "Shimmering Heights"]},
    {"nombre": "Cine oscuro (Project Pegasus)", "tempo": 70, "pads": [
        "Dark Strings", "Brooding Saw", "Darkness Falls", "Nightshade",
        "Octaved Drone", "Huge Bass Swell", "Dark Mirror", "Haunted Dungeons"]},
    # Fondos largos, todos en Re menor para que los 8 suenen juntos sin chocar (los genera sonidos/generar.py).
    {"nombre": "Fondos de cine (Vangelis)", "tempo": 70, "pads": [
        "cs80 32.25s re-menor", "cuerdas 25.875s re-menor", "coro 23.5s re-menor", "cello lento 34s re-menor",
        "halo 39s re-menor", "dron 31.5s re-menor", "campana tubular 43.5s re-menor", "aire 20s re-menor"]},
    {"nombre": "Fondos con piano y flauta", "tempo": 70, "pads": [
        "piano budd 30.75s re-menor", "flauta cinta 14s re-menor", "armonio 17s re-menor", "arco 36.5s re-menor",
        "voz baja 28.5s re-menor", "cristal 29.9375s re-menor", "cuenco 45s re-menor", "casete 18s re-menor"]},
    {"nombre": "Homeshake (lo-fi de dormitorio)", "tempo": 84, "pads": [
        "Dirty Herbie Chords", "Underwater Synth Progression", "Phasersynth F", "Noise Tape Floor",
        "Slow Hop 80", "Break Phenom 84", "Shaker Ambient 80", "Vinyl Dirt 1"]},
    {"nombre": "Chillhop con lluvia", "tempo": 80, "pads": [
        "Piano Warped G Minor", "Rain and Train", "Crackle Vinyl Pop", "Underwater Synth Progression",
        "Slow Hop 80", "Hihat and Clap 80", "Shaker Ambient 80", "Sugar Groove 82"]},
    {"nombre": "Rock suave de cinta (Mac DeMarco)", "tempo": 92, "pads": [
        "Electric Guitar Muffled", "Organ Laid Back", "Vinyl Kl3", "Noise Amp Hum",
        "Two One Two 95", "Hihat Monarch 92", "Tambourine Sampled 86", "Break Claves 92"]},
    {"nombre": "Neo soul con Rhodes", "tempo": 102, "pads": [
        "Rhodes Dust", "Dirty Herbie Chords", "Organ Laid Back", "Vinyl Dirt 2",
        "Break Funky 102", "Hihat Closed Beats 102", "Shaker 102", "Conga and Tambourine"]},
    {"nombre": "Boom bap con polvo", "tempo": 90, "pads": [
        "Grand Piano Dirty Stabs", "Electric Guitar Muffled", "Vinyl Dirt 2", "Crackle Vinyl Pop",
        "Hip Hop Shuffle Dry 90", "Break Ghosts 90", "Hihat Duck Hunt 84", "Clap Vinyl"]},
    {"nombre": "Funk", "tempo": 111, "pads": [
        "Electric Guitar Funky Wah", "Organ Laid Back", "Rhodes Dust", "Vinyl Kl3",
        "Funk 111", "Soul Funk No Dice", "Guiro 110", "Tambourine 110"]},
    {"nombre": "Dub y reggae", "tempo": 77, "pads": [
        "Organ Laid Back", "Noise Amp Hum", "Impact Dub Chamber", "Siren Wind",
        "Reggae Dub 77", "Reggae 88", "Dancehall 90", "Echo Strike"]},
    {"nombre": "Ambiental (Eno)", "tempo": 60, "pads": [
        "aire", "armonio", "cuerdas", "campana", "dron", "lluvia", "nieve", "Shaker Ambient 80"]},
    {"nombre": "Bosque y lluvia", "tempo": 70, "pads": [
        "Forest Ambience", "Rain and Train", "Wind Air God", "Singing Bowl D",
        "Ambient Swells", "Bowed Guitar G", "Jazz Brushes 70", "Bell Brush 70"]},
    {"nombre": "Voces y coros", "tempo": 86, "pads": [
        "Vocal Patience Hum", "Vocal Demo Hum Low", "Kyathe Monks", "ambi choir",
        "Vocal Patience Harmony", "L10 Demo Voc Reverb 1", "Shaker 87", "Dewey Phantom Chop 87"]},
    {"nombre": "Percusión latina", "tempo": 100, "pads": [
        "Banjo Arpeggio", "Forest Ambience", "Conga 100", "Semba Percussion 100",
        "Agogo Bells 90", "Pandeiro 110", "Tamb Snoopy 100", "Hip Hop Congas 100"]},
    {"nombre": "House profundo", "tempo": 122, "pads": [
        "Synth Chords Cmin11", "Pluck Pad Progression", "Atmos First One", "Wavetable Pads",
        "Deep House 120", "House Beat 122", "Hihat Funk 120", "Kick 4-4 Soft"]},
    {"nombre": "Sintes de los 80", "tempo": 120, "pads": [
        "Light Fm", "Synth Swell F", "Wavetable Pads", "Stinger F",
        "Synth Pop Geomatrix 120", "80s Drum Machine Wingman 120", "New Wave Manic 120", "Tamb 12bit 120"]},
    {"nombre": "Electrónica oscura", "tempo": 130, "pads": [
        "Atmos Dark Bells", "Bleak Atmosphere", "Grainy Electric Shield", "Machine Noise Ambient",
        "Lava Beat 130", "Dark Garage 130", "Hihat Convergence 130", "Atmos Dark Monkey"]},
    {"nombre": "Glitch (Alva Noto)", "tempo": 120, "pads": [
        "Soft Tinitus", "Static Sunny Eve", "Seq Blip", "Heart Rate",
        "glitch perc1", "glitch perc3", "elec tick", "glitch bass g"]},
    {"nombre": "Trap lento", "tempo": 70, "pads": [
        "Atmos Calm", "Vocal Patience Adlib", "bajo808", "Riser Sine",
        "Dubstep Claps 70", "Tops Squashed Overheads 70", "Trap Tastic 140", "Hihat Triplet Hybrid"]},
]


def estilos(sonidos):
    """Los estilos que se pueden armar con lo que hay: {nombre, tempo, pads: [{id, modo}]} (8 pads o nada)."""
    salida = []
    for estilo in ESTILOS:
        pads = []
        for inicio in estilo["pads"]:
            s = next((x for x in sonidos if x["nombre"].lower().startswith(inicio.lower())), None)
            if s is None:
                break
            pads.append({"id": s["id"], "modo": s["modo"]})
        if len(pads) == 8:
            salida.append({"nombre": estilo["nombre"], "tempo": estilo["tempo"], "pads": pads})
    return salida


def resolver(eleccion, sonidos=None):
    """La elección guardada ({id, modo} por pad) con los datos de cada sonido. ValueError si algo no cuadra."""
    if not isinstance(eleccion, list) or len(eleccion) != 8:
        raise ValueError("hacen falta 8 pads")
    indice = {s["id"]: s for s in (sonidos if sonidos is not None else biblioteca())}
    salida = []
    for n, pad in enumerate(eleccion, 1):
        if not isinstance(pad, dict) or pad.get("id") not in indice:
            raise ValueError("el pad %d no tiene un sonido de la biblioteca" % n)
        modo = pad.get("modo") or indice[pad["id"]]["modo"]
        if modo not in MODOS:
            raise ValueError("el modo del pad %d debe ser bucle o golpe" % n)
        salida.append(dict(indice[pad["id"]], modo=modo))
    return salida


def notas_del_pad(indice, modo):
    nota = NOTA_BASE + indice
    if modo == "golpe":
        return [[nota, float(t), 0.25, 110, False] for t in range(int(LARGO))]
    return [[nota, 0.0, LARGO, 100, False]]


def perfil(base, pads, tempo=None, pistas=None):
    """El perfil del teclado con los 8 pads en la pista PADS; el pulso (parte 9) sigue en su pista si está en el set
    (`pistas`: nombres de las pistas de Live; None = no se comprueba). Sin ella el teclado no enlazaría el perfil."""
    p = copy.deepcopy(base)
    pulso = copy.deepcopy(p["parts"][8]) if len(p.get("parts", [])) > 8 else None
    pista_pulso = p["tracks"][pulso["group"]] if pulso else None
    if pista_pulso and pistas is not None and pista_pulso not in pistas:
        pulso = pista_pulso = None
    p["tracks"] = [PISTA] + ([pista_pulso] if pista_pulso else [])
    partes = [{"name": "PAD %d - %s" % (i + 1, pad["nombre"]), "group": 0, "pad_note": NOTA_BASE + i,
               "scenes": [notas_del_pad(i, pad["modo"]) for _ in p["lengths"]]} for i, pad in enumerate(pads)]
    if pulso:
        pulso["group"] = 1
        partes.append(pulso)
    p["parts"] = partes
    p["group_lengths"] = {"0": LARGO}
    p["auto_arrange"] = False                      # cada pad lo prende o apaga quien toca; cambiar de escena no los toca
    p["knobs"] = PERILLAS                          # las perillas viejas apuntaban a pistas que ya no existen
    if tempo is not None:
        p["tempo"] = tempo                         # el teclado pone este tempo en Live al enlazar el set
    # Los faders que movían pistas de pads viejas pasan a la pista PADS (el primero) o quedan libres
    viejas = set(base.get("tracks", [])) - set(p["tracks"])
    faders, puesto = [], PISTA in (base.get("fader_tracks") or [])
    for nombre in base.get("fader_tracks") or []:
        if nombre in viejas:
            nombre, puesto = (None, True) if puesto else (PISTA, True)
        faders.append(nombre)
    if "fader_tracks" in base:
        p["fader_tracks"] = faders
    return p


def escribir_perfil(nuevo, ruta=None, respaldo=None):
    """Escribe el perfil de forma atómica. Antes copia el actual: con `respaldo` a un archivo fijo que se va
    reemplazando (para cambios chicos y frecuentes, como un fader); sin él, a uno fechado nuevo."""
    ruta = ruta or PERFIL
    if respaldo:
        copia = "%s.bak-%s" % (ruta, respaldo)
    else:
        copia = "%s.bak-antes-padslibres-%s" % (ruta, time.strftime("%Y%m%d-%H%M%S"))
        n = 1
        while os.path.exists(copia):                 # dos aplicaciones en el mismo segundo no pisan el respaldo
            copia = "%s.bak-antes-padslibres-%s-%d" % (ruta, time.strftime("%Y%m%d-%H%M%S"), n)
            n += 1
    shutil.copy2(ruta, copia)
    temporal = ruta + ".tmp"
    with open(temporal, "w", encoding="utf-8") as f:
        json.dump(nuevo, f, ensure_ascii=False)
    with open(temporal, encoding="utf-8") as f:
        json.load(f)
    os.replace(temporal, ruta)
    return copia


def _pista_pads(log, viejas=()):
    """Índice de la pista PADS. Si no existe se crea; con el set lleno (Live Lite: 8 pistas) se reusa la primera
    pista de pads del diseño anterior, vaciada: los pads nuevos ya no la tocan."""
    sesion = puente.cmd("get_session_info")
    info = [puente.cmd("get_track_info", track_index=i) for i in range(sesion["track_count"])]
    nombres = [p["name"] for p in info]
    if PISTA in nombres:
        return nombres.index(PISTA)
    if len(nombres) < 8:
        puente.cmd("create_midi_track", index=-1)
        indice = len(nombres)
        log("Pista «PADS» creada")
    else:
        indice = next((nombres.index(v) for v in viejas if v in nombres and info[nombres.index(v)].get("is_midi_track")), None)
        if indice is None:
            raise RuntimeError("Live Lite admite 8 pistas y el set ya tiene 8: borra una o renombra a «PADS» la que quieras usar")
        for slot, clip in enumerate(info[indice].get("clip_slots", [])):
            if clip.get("has_clip"):
                puente.cmd("delete_clip", track_index=indice, clip_index=slot)
        for d in reversed(range(len(info[indice].get("devices", [])))):
            puente.cmd("delete_device", track_index=indice, device_index=d)
        log("La pista «%s» (pads del diseño anterior) pasa a ser «PADS»" % nombres[indice])
    puente.cmd("set_track_name", track_index=indice, name=PISTA)
    return indice


def uri_en_live(ruta):
    """El elemento del navegador de Live para un archivo: Live 12.3 carga muestras en un pad solo desde el navegador."""
    archivo = os.path.basename(ruta)
    categoria = "user_library" if os.path.realpath(ruta).startswith(os.path.realpath(MUESTRAS)) else "samples"
    r = puente.cmd("search_browser", query=os.path.splitext(archivo)[0], category=categoria, max_results=20)
    for m in r.get("matches", []):
        if m.get("name") == archivo:
            return m["uri"]
    raise RuntimeError("Live todavía no ve «%s» en su navegador (si es una descarga nueva, espera a que la indexe)" % archivo)


TONO = "re menor"


def destino(texto=None):
    """«fa# mayor» -> (6, "mayor"). Los fondos se afinan a una tonalidad mayor o menor."""
    if texto is not None and not isinstance(texto, str):
        raise ValueError("el tono debe ser un texto, por ejemplo «re menor»")
    tonica, modo = tonalidad.tonos.leer(texto or TONO)
    if modo not in ("mayor", "menor"):
        raise ValueError("elige un tono mayor o menor")
    return tonica, modo


def afinacion(pad, tono, log=print):
    """Semitonos para el Simpler del pad: los fondos en bucle se llevan al tono; ritmos, golpes y efectos, no."""
    if pad["categoria"] != "Fondos" or pad["modo"] != "bucle":
        return 0
    try:
        return tonalidad.ajuste(pad["ruta"], tono, pad["nombre"])
    except Exception as error:                     # un archivo que no se puede leer suena igual, sin afinar
        log("No pude escuchar el tono de %s (%s): queda como está" % (pad["nombre"], error))
        return 0


def aplicar(eleccion, log=print, tempo=None, tono=None):
    """Carga los 8 sonidos en el Drum Rack de PADS, los afina al tono, los verifica leyendo de vuelta y escribe
    el perfil del teclado."""
    pads = resolver(eleccion)
    tono = destino(tono)
    if tempo is not None and (isinstance(tempo, bool) or not isinstance(tempo, (int, float)) or not 40 <= tempo <= 200):
        raise ValueError("el tempo debe estar entre 40 y 200")
    with open(PERFIL, encoding="utf-8") as f:
        base = json.load(f)
    pulso = base["tracks"][base["parts"][8]["group"]] if len(base.get("parts", [])) > 8 else None
    pista = _pista_pads(log, [t for t in base.get("tracks", []) if t != pulso])
    puente.cmd("set_track_monitoring", track_index=pista, state=2)     # Off: la pista solo suena por sus clips
    for i, pad in enumerate(pads):
        nota = NOTA_BASE + i
        puente.cmd("drum_pad_load", track_index=pista, note=nota, path=pad["ruta"], item_uri=uri_en_live(pad["ruta"]))
        semis = afinacion(pad, tono, log)
        leido = puente.cmd("drum_pad_setup", track_index=pista, note=nota, name=pad["nombre"],
                           loop=pad["modo"] == "bucle", transpose=semis)
        if leido.get("file") and os.path.realpath(leido["file"]) != os.path.realpath(pad["ruta"]):
            raise RuntimeError("el pad %d quedó con %s en vez de %s" % (i + 1, leido["file"], pad["ruta"]))
        if "transpose" not in leido:
            log("Live usa el puente viejo: cierra y abre Live para que los fondos se afinen al tono")
        elif leido["transpose"] is None or abs(leido["transpose"] - semis) > 0.01:    # suena igual, solo sin afinar
            log("Ojo: el pad %d no quedó afinado (Live dejó %s semitonos en vez de %+d)" % (i + 1, leido["transpose"], semis))
        log("Pad %d: %s (%s%s)" % (i + 1, pad["nombre"], pad["modo"], ", %+d semitonos" % semis if semis else ""))
    if tempo is not None:
        puente.cmd("set_tempo", tempo=float(tempo))
        log("Tempo: %g" % tempo)
    nombres = [puente.cmd("get_track_info", track_index=i)["name"] for i in range(puente.cmd("get_session_info")["track_count"])]
    respaldo = escribir_perfil(perfil(base, pads, tempo, nombres))
    log("Perfil del teclado escrito (respaldo: %s)" % os.path.basename(respaldo))
    temporal = ELECCION + ".tmp"                     # lo que quedó en Live es lo que la página muestra como aplicado
    with open(temporal, "w", encoding="utf-8") as f:
        json.dump([{"id": p["id"], "modo": p["modo"]} for p in pads], f, ensure_ascii=False)
    os.replace(temporal, ELECCION)
    return {"pista": pista, "pads": [{"nombre": p["nombre"], "modo": p["modo"]} for p in pads]}
