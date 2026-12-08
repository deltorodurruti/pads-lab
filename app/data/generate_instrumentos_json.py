#!/usr/bin/env python3
"""Genera instruments.json a partir de live/instrumentos.py — datos reales, no inventados."""
import json
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.abspath(os.path.join(AQUI, "..", ".."))
sys.path.insert(0, os.path.join(RAIZ, "live"))
sys.path.insert(0, os.path.join(RAIZ, "sonidos"))
import instrumentos
import generar

# Categorías normalizadas únicas (metadato `tipo`)
TIPOS = (
    "Piano",
    "Teclas",
    "Órgano",
    "Cuerdas y coros",
    "Sintetizador",
    "Bajo",
    "Guitarra",
    "Batería",
    "Mundo",
    "Bibliotecas",
    "Pads",
    "Vientos",
    "Percusión",
    "Efectos",
)

_CATEGORIA_A_TIPO = {
    "Guitarras": "Guitarra",
    "Bajos": "Bajo",
    "Bajos y sintes graves": "Bajo",
    "Baterías": "Batería",
    "Órganos": "Órgano",
    "Órganos y Acordeones": "Órgano",
    "Cuerdas y Coros": "Cuerdas y coros",
    "Cuerdas y coros": "Cuerdas y coros",
    "Sintetizadores": "Sintetizador",
    "Sintetizadores clásicos": "Sintetizador",
    "Sintetizadores modernos": "Sintetizador",
    "Instrumentos del Mundo": "Mundo",
    "Bibliotecas de sonidos": "Bibliotecas",
    "Pads": "Pads",
    "Vientos y Bronces": "Vientos",
    "Percusión y Mallets": "Percusión",
    "Efectos de Sonido": "Efectos",
}

_MARCADORES_TECLAS = (
    "teclado",
    "eléctrico",
    "electric",
    "rhodes",
    "wurlitzer",
    "wurli",
    "pianet",
    "cp80",
    "cp-70",
    "stage-73",
    "clavinet",
    "harpsichord",
    "clave",
)


def clasificar_tipo(entrada: dict) -> str:
    """Devuelve el `tipo` normalizado (de `TIPOS`) para una entrada del catálogo."""
    categoria = entrada.get("categoria", "")
    if categoria in ("Pianos y Teclados", "Pianos y eléctricos"):
        nombre = (entrada.get("nombre") or "").lower()
        grupo = entrada.get("grupo_biblioteca", "")
        if grupo in ("Eléctricos", "Claves") or any(m in nombre for m in _MARCADORES_TECLAS):
            return "Teclas"
        return "Piano"
    if categoria in _CATEGORIA_A_TIPO:
        return _CATEGORIA_A_TIPO[categoria]
    raise ValueError(f"Categoría sin mapeo a TIPOS: {categoria!r}")


def clasificar_banco(entrada: dict) -> str:
    """Devuelve el `banco` de procedencia para filtros estilo Analog Lab."""
    origen = entrada.get("origen", "")
    if origen in ("ableton_user_library", "piano_propuesta", "piano_otro"):
        return "Mis sonidos"
    if origen in ("preset_guitarra", "guitarra_paleta"):
        return "Guitarra"
    if origen in ("plugin_auv2", "plugin_vst3"):
        return "Arturia" if entrada.get("fabricante") == "Arturia" else "Plugins"
    if origen in ("pad_lazo", "pad_glitch"):
        return "Pads Lab"
    raise ValueError(f"Origen sin mapeo a banco: {origen!r}")


def clasificar_destino(entrada: dict) -> str:
    """Devuelve `destino` ('teclas', 'guitarra' o 'bateria') según el servidor/UI."""
    if entrada.get("origen") == "preset_guitarra":
        return "guitarra"
    if clasificar_tipo(entrada) == "Batería":
        return "bateria"
    return "teclas"


def clasificar_destinos(entrada: dict) -> list[str]:
    """Devuelve la lista de destinos válidos ('teclas', 'guitarra', 'bateria')."""
    destino = clasificar_destino(entrada)
    if destino == "bateria":
        return ["teclas", "bateria"]
    return [destino]


# Mapeo de carpeta -> (categoría, subcategoría, fabricante por defecto)
CAT_MAP = {
    "piano": ("Pianos y Teclados", "Piano Acústico", "Varios"),
    "tono": ("Guitarras", "Tono de Banda", "Varios"),
    "amp": ("Guitarras", "Amplificador", "Varios"),
    "pedal": ("Guitarras", "Pedal/Efecto", "Varios"),
    "guitarra_teclas": ("Guitarras", "Guitarra para Teclado", "Varios"),
    "bajo": ("Bajos", "Bajo Eléctrico/Contrabajo", "Varios"),
    "organo": ("Órganos y Acordeones", "Órgano", "Varios"),
    "sinte": ("Sintetizadores", "Sintetizador", "Varios"),
    "cuerdas": ("Cuerdas y Coros", "Cuerdas", "Varios"),
    "mundo": ("Instrumentos del Mundo", "Étnico", "Varios"),
    "bateria": ("Baterías", "Kit de Batería", "Varios"),
    "vientos": ("Vientos y Bronces", "Viento", "Varios"),
    "percusion": ("Percusión y Mallets", "Percusión", "Varios"),
    "efectos": ("Efectos de Sonido", "Efecto", "Varios"),
}

# Detectar fabricante/modelo/año del nombre
def parse_instrument_name(nombre, categoria):
    """Extrae fabricante, modelo, año aproximado y características del nombre."""
    nombre_lower = nombre.lower()

    # Marcas conocidas
    fabricantes = {
        "yamaha": "Yamaha",
        "kawai": "Kawai",
        "steinway": "Steinway & Sons",
        "osiris": "Osiris",
        "roland": "Roland",
        "marshall": "Marshall",
        "fender": "Fender",
        "gibson": "Gibson",
        "vox": "Vox",
        "mesa": "Mesa Boogie",
        "mesa boogie": "Mesa Boogie",
        "dumble": "Dumble",
        "soldano": "Soldano",
        "matchless": "Matchless",
        "bad cat": "Bad Cat",
        "blackstar": "Blackstar",
        "engl": "ENGL",
        "prs": "PRS",
        "peavey": "Peavey",
        "hughes": "Hughes & Kettner",
        "kettner": "Hughes & Kettner",
        "sovtek": "Sovtek",
        "sound city": "Sound City",
        "splawn": "Splawn",
        "shift": "Shift",
        "neural": "Neural",
        "john": "Neural",
        "trainwreck": "Trainwreck",
        "el coyote": "El Coyote",
        "chameleon": "Chameleon",
        "smartamp": "SmartAmp",
        "rockman": "Rockman",
        "film": "Filmosound",
        "gibson": "Gibson",
        "ethos": "Ethos",
        "ua": "Universal Audio",
        "victory": "Victory",
        "wampler": "Wampler",
        "t-rex": "T-Rex",
        "tea": "Tea",
        "xotic": "Xotic",
        "zen drive": "Zen Drive",
        "pro co": "Pro Co",
        "mxr": "MXR",
        "ibanez": "Ibanez",
        "joyo": "Joyo",
        "mooer": "Mooer",
        "dod": "DOD",
        "digitech": "DigiTech",
        "boss": "Boss",
        "effectrode": "Effectrode",
        "barber": "Barber",
        "benson": "Benson",
        "bsiab": "BSIAB",
        "access": "Access",
        "landgraff": "Landgraff",
        "lightspeed": "Lightspeed",
        "friedman": "Friedman",
        "goat": "Goat",
        "guvnor": "Guvnor",
        "hustle": "Hustle Drive",
        "jhs": "JHS",
        "jekyll": "Jekyll & Hyde",
        "klone": "Klone (Klon)",
        "little big muff": "Little Big Muff",
        "princess": "Prince of Tone",
        "pure sky": "Pure Sky",
        "revv": "Revv",
        "supro": "Supro",
        "sweet": "Sweet Cream",
        "rub": "Tubeworks",
        "vahlbruch": "Vahlbruch",
        "wild fire": "Wild Fire",
        "xcomp": "XComp",
        "byod": "BYOD",
        "durutti": "Durutti Column",
        "pink floyd": "Pink Floyd",
        "gilmour": "David Gilmour",
        "wes montgomery": "Wes Montgomery",
        "ghostemane": "Ghostemane",
        "slipknot": "Slipknot",
        "smashing pumpkins": "Smashing Pumpkins",
        "the doors": "The Doors",
        "hendrix": "Jimi Hendrix",
        "beatles": "The Beatles",
        "clapton": "Eric Clapton",
        "srv": "Stevie Ray Vaughan",
        "edge": "The Edge",
        "pumpkins": "Smashing Pumpkins",
    }

    fabricante = "Desconocido"
    for key, val in fabricantes.items():
        if key in nombre_lower:
            fabricante = val
            break

    # Detectar tipo de instrumento para características
    caracteristicas = []
    generos = []

    if "piano" in categoria.lower() or "teclado" in categoria.lower():
        if "cola" in nombre_lower or "grand" in nombre_lower:
            caracteristicas.append("Piano de cola")
            generos.extend(["Clásico", "Jazz", "Pop"])
        elif "vertical" in nombre_lower:
            caracteristicas.append("Piano vertical")
            generos.extend(["Clásico", "Estudio"])
        elif "eléctrico" in nombre_lower or "electric" in nombre_lower or "rhodes" in nombre_lower or "wurlitzer" in nombre_lower or "cp80" in nombre_lower or "pianet" in nombre_lower:
            caracteristicas.append("Piano eléctrico")
            generos.extend(["Jazz", "Funk", "R&B", "Pop"])
        elif "clave" in nombre_lower or "harpsichord" in nombre_lower:
            caracteristicas.append("Clavicémbalo")
            generos.extend(["Barroco", "Clásico"])
        elif "preparado" in nombre_lower or "scary" in nombre_lower:
            caracteristicas.append("Piano preparado")
            generos.extend(["Experimental", "Ambient"])
        elif "lo-fi" in nombre_lower or "intimo" in nombre_lower:
            caracteristicas.append("Piano íntimo/lo-fi")
            generos.extend(["Ambient", "Lo-fi", "Cinemático"])
        else:
            caracteristicas.append("Piano/Teclado")
            generos.extend(["General"])

    elif "guitarra" in categoria.lower() or "tono" in categoria.lower():
        if "limpio" in nombre_lower or "clean" in nombre_lower:
            caracteristicas.append("Tono limpio")
            generos.extend(["Jazz", "Pop", "Funk", "Ambient"])
        elif "saturado" in nombre_lower or "distorsion" in nombre_lower or "overdrive" in nombre_lower or "ganancia" in nombre_lower or "metal" in nombre_lower:
            caracteristicas.append("Tono saturado/distorsionado")
            generos.extend(["Rock", "Metal", "Hard Rock"])
        elif "jazz" in nombre_lower:
            caracteristicas.append("Tono jazz")
            generos.extend(["Jazz", "Bossa Nova"])
        elif "blues" in nombre_lower:
            caracteristicas.append("Tono blues")
            generos.extend(["Blues", "Rock"])
        elif "gitano" in nombre_lower or "selmer" in nombre_lower:
            caracteristicas.append("Guitarra gitana/Selmer")
            generos.extend(["Gypsy Jazz", "Jazz Manouche"])
        elif "laúd" in nombre_lower or "lute" in nombre_lower:
            caracteristicas.append("Laúd/sonido laúd")
            generos.extend(["Renacentista", "Barroco", "Folk"])
        else:
            caracteristicas.append("Tono de guitarra")
            generos.extend(["General"])

    elif "amplificador" in categoria.lower() or "amp" in categoria.lower():
        if "limpio" in nombre_lower or "clean" in nombre_lower:
            caracteristicas.append("Canal limpio")
            generos.extend(["Jazz", "Country", "Pop", "Clean tones"])
        elif "alta ganancia" in nombre_lower or "high gain" in nombre_lower or "lead" in nombre_lower:
            caracteristicas.append("Alta ganancia/Lead")
            generos.extend(["Rock", "Metal", "Hard Rock"])
        elif "media ganancia" in nombre_lower or "crunch" in nombre_lower:
            caracteristicas.append("Media ganancia/Crunch")
            generos.extend(["Rock", "Blues", "Classic Rock"])
        elif "preamp" in nombre_lower:
            caracteristicas.append("Solo preamp")
            generos.extend(["Grabación", "Directo"])
        elif "microfoneado" in nombre_lower or "mic" in nombre_lower:
            caracteristicas.append("Microfoneado")
            generos.extend(["Grabación", "Estudio"])
        else:
            caracteristicas.append("Amplificador de guitarra")
            generos.extend(["General"])

    elif "pedal" in categoria.lower() or "efecto" in categoria.lower():
        if "fuzz" in nombre_lower:
            caracteristicas.append("Fuzz")
            generos.extend(["Rock", "Psicodelia", "Stoner"])
        elif "overdrive" in nombre_lower or "tube screamer" in nombre_lower or "ts9" in nombre_lower or "ts7" in nombre_lower or "ts808" in nombre_lower:
            caracteristicas.append("Overdrive")
            generos.extend(["Blues", "Rock", "Country"])
        elif "distortion" in nombre_lower or "distorsion" in nombre_lower or "metal" in nombre_lower:
            caracteristicas.append("Distorsión")
            generos.extend(["Metal", "Hard Rock", "Punk"])
        elif "boost" in nombre_lower:
            caracteristicas.append("Boost")
            generos.extend(["Rock", "Blues", "Lead"])
        elif "chorus" in nombre_lower:
            caracteristicas.append("Chorus")
            generos.extend(["Pop", "Rock", "Ambient", "Shoegaze"])
        elif "delay" in nombre_lower or "tape" in nombre_lower or "brigade" in nombre_lower:
            caracteristicas.append("Delay/Eco")
            generos.extend(["Ambient", "Rock", "Experimental"])
        elif "phaser" in nombre_lower or "bi-tron" in nombre_lower:
            caracteristicas.append("Phaser")
            generos.extend(["Funk", "Rock", "Psicodelia"])
        elif "rotary" in nombre_lower or "leslie" in nombre_lower or "cls-222" in nombre_lower:
            caracteristicas.append("Rotary/Leslie")
            generos.extend(["Rock", "Blues", "Gospel"])
        elif "reverb" in nombre_lower or "plate" in nombre_lower or "rev " in nombre_lower:
            caracteristicas.append("Reverb")
            generos.extend(["Ambient", "Pop", "Rock", "Cinemático"])
        elif "compressor" in nombre_lower or "comp" in nombre_lower or "xcomp" in nombre_lower:
            caracteristicas.append("Compresor")
            generos.extend(["Estudio", "Grabación", "Country", "Funk"])
        elif "wah" in nombre_lower:
            caracteristicas.append("Wah")
            generos.extend(["Funk", "Rock", "Blues"])
        elif "vibrato" in nombre_lower:
            caracteristicas.append("Vibrato")
            generos.extend(["Surf", "Rock", "Ambient"])
        elif "tremolo" in nombre_lower:
            caracteristicas.append("Tremolo")
            generos.extend(["Surf", "Rock", "Country"])
        elif "eq" in nombre_lower or "equalizer" in nombre_lower:
            caracteristicas.append("Ecualizador")
            generos.extend(["Estudio", "Grabación", "Directo"])
        elif "noise gate" in nombre_lower or "gate" in nombre_lower:
            caracteristicas.append("Noise Gate")
            generos.extend(["Metal", "High Gain", "Estudio"])
        else:
            caracteristicas.append("Pedal/Efecto")
            generos.extend(["General"])

    elif "bajo" in categoria.lower():
        if "contrabajo" in nombre_lower:
            caracteristicas.append("Contrabajo")
            generos.extend(["Jazz", "Clásico", "Orquestal"])
        elif "eléctrico" in nombre_lower or "electric" in nombre_lower or "bass" in nombre_lower:
            caracteristicas.append("Bajo eléctrico")
            generos.extend(["Rock", "Funk", "Jazz", "Pop"])
        else:
            caracteristicas.append("Bajo")
            generos.extend(["General"])

    elif "órgano" in categoria.lower() or "organo" in categoria.lower() or "acordeon" in categoria.lower():
        if "iglesia" in nombre_lower or "tubo" in nombre_lower or "tubos" in nombre_lower or "renacentista" in nombre_lower:
            caracteristicas.append("Órgano de iglesia/tubos")
            generos.extend(["Clásico", "Litúrgico", "Barroco"])
        elif "hammond" in nombre_lower or "b-3" in nombre_lower or "b3" in nombre_lower:
            caracteristicas.append("Órgano Hammond B-3")
            generos.extend(["Jazz", "Rock", "Blues", "Gospel", "Funk"])
        elif "farfisa" in nombre_lower:
            caracteristicas.append("Órgano Farfisa")
            generos.extend(["Rock 60s", "Garage", "Psicodelia"])
        elif "vox" in nombre_lower or "continental" in nombre_lower:
            caracteristicas.append("Órgano Vox Continental")
            generos.extend(["Rock 60s", "Beat", "Garage"])
        elif "acordeon" in nombre_lower or "accordion" in nombre_lower:
            caracteristicas.append("Acordeón")
            generos.extend(["Folk", "Tango", "Música étnica"])
        else:
            caracteristicas.append("Órgano/Acordeón")
            generos.extend(["General"])

    elif "sintetizador" in categoria.lower() or "sinte" in categoria.lower():
        if "cs-80" in nombre_lower:
            caracteristicas.append("Yamaha CS-80 (Vangelis)")
            generos.extend(["Ambient", "Cinemático", "Electrónica", "New Age"])
        elif "jup-8" in nombre_lower or "jupiter" in nombre_lower:
            caracteristicas.append("Roland Jupiter-8")
            generos.extend(["Synthpop", "New Wave", "Ambient", "Electrónica 80s"])
        elif "prophet" in nombre_lower:
            caracteristicas.append("Sequential Prophet")
            generos.extend(["Synthpop", "Electrónica", "Ambient", "New Wave"])
        elif "matrix-12" in nombre_lower or "oberheim matrix" in nombre_lower:
            caracteristicas.append("Oberheim Matrix-12")
            generos.extend(["Ambient", "Cinemático", "Electrónica"])
        elif "ob-xa" in nombre_lower or "ob xa" in nombre_lower:
            caracteristicas.append("Oberheim OB-Xa")
            generos.extend(["Synthpop", "Electrónica", "Rock"])
        elif "synthex" in nombre_lower or "synthx" in nombre_lower:
            caracteristicas.append("Elka Synthex")
            generos.extend(["Electrónica", "Synthpop", "Ambient"])
        elif "dx7" in nombre_lower:
            caracteristicas.append("Yamaha DX7 (FM)")
            generos.extend(["Pop 80s", "Electrónica", "Jazz Fusion"])
        elif "cmi" in nombre_lower or "fairlight" in nombre_lower:
            caracteristicas.append("Fairlight CMI")
            generos.extend(["Pop 80s", "Electrónica", "Experimental"])
        elif "synclavier" in nombre_lower:
            caracteristicas.append("Synclavier")
            generos.extend(["Electrónica", "Cinemático", "Pop"])
        elif "jun-6" in nombre_lower or "juno-6" in nombre_lower or "juno" in nombre_lower:
            caracteristicas.append("Roland Juno")
            generos.extend(["Synthpop", "Ambient", "Electrónica"])
        elif "sq80" in nombre_lower or "ensoniq" in nombre_lower:
            caracteristicas.append("Ensoniq SQ-80")
            generos.extend(["Electrónica", "Ambient", "Synthpop"])
        elif "arp 2600" in nombre_lower or "arp2600" in nombre_lower:
            caracteristicas.append("ARP 2600")
            generos.extend(["Electrónica", "Experimental", "Cinemático"])
        elif "synthi" in nombre_lower or "ems" in nombre_lower:
            caracteristicas.append("EMS Synthi")
            generos.extend(["Experimental", "Ambient", "Electrónica"])
        elif "modular" in nombre_lower or "moog" in nombre_lower:
            caracteristicas.append("Moog Modular")
            generos.extend(["Electrónica", "Experimental", "Ambient"])
        elif "buchla" in nombre_lower or "easel" in nombre_lower:
            caracteristicas.append("Buchla Easel")
            generos.extend(["Experimental", "Ambient", "West Coast Synthesis"])
        elif "mini" in nombre_lower and "moog" in nombre_lower:
            caracteristicas.append("Minimoog (Bajos clásicos)")
            generos.extend(["Funk", "Electrónica", "Rock", "Bass lines"])
        elif "acid" in nombre_lower or "tb-303" in nombre_lower or "303" in nombre_lower:
            caracteristicas.append("TB-303 Acid Bass")
            generos.extend(["Acid House", "Techno", "Electrónica"])
        elif "ms-20" in nombre_lower or "korg ms" in nombre_lower:
            caracteristicas.append("Korg MS-20")
            generos.extend(["Electrónica", "Experimental", "Industrial"])
        elif "pigments" in nombre_lower:
            caracteristicas.append("Arturia Pigments (Moderno)")
            generos.extend(["Electrónica moderna", "Cinemático", "Sound Design"])
        elif "minifreak" in nombre_lower:
            caracteristicas.append("Arturia MiniFreak (Híbrido)")
            generos.extend(["Electrónica moderna", "Experimental", "Sound Design"])
        elif "analog lab" in nombre_lower:
            caracteristicas.append("Analog Lab (Biblioteca Arturia)")
            generos.extend(["General", "Producción", "Sound Design"])
        elif "serum" in nombre_lower:
            caracteristicas.append("Xfer Serum 2 (Wavetable)")
            generos.extend(["EDM", "Trap", "Electrónica moderna", "Sound Design"])
        elif "surge" in nombre_lower:
            caracteristicas.append("Surge XT (Open Source)")
            generos.extend(["Electrónica", "Experimental", "General"])
        elif "dexed" in nombre_lower:
            caracteristicas.append("Dexed (DX7 FM)")
            generos.extend(["FM Synthesis", "Electrónica", "Pop 80s"])
        elif "ragnarok" in nombre_lower:
            caracteristicas.append("Ragnarok2 (Wavetable)")
            generos.extend(["Electrónica", "Sound Design"])
        elif "halion" in nombre_lower:
            caracteristicas.append("HALion Sonic (Sampler)")
            generos.extend(["Producción", "General", "Orquestal"])
        elif "kontakt" in nombre_lower:
            caracteristicas.append("Native Instruments Kontakt 8 (Sampler)")
            generos.extend(["Producción", "Orquestal", "Cinemático", "Sound Design"])
        elif "sforzando" in nombre_lower:
            caracteristicas.append("Sforzando (SFZ Player)")
            generos.extend(["Orquestal", "General", "Gratuito"])
        elif "esw" in nombre_lower or "vinyl guitar" in nombre_lower:
            caracteristicas.append("ESW Vinyl Guitar 2")
            generos.extend(["Lo-fi", "Guitarra", "Texturas"])
        else:
            caracteristicas.append("Sintetizador")
            generos.extend(["Electrónica", "General"])

    elif "cuerdas" in categoria.lower() or "coros" in categoria.lower():
        if "mellotron" in nombre_lower:
            caracteristicas.append("Mellotron (Cintas)")
            generos.extend(["Progresivo", "Rock 70s", "Ambient", "Cinemático"])
        elif "solina" in nombre_lower:
            caracteristicas.append("Solina String Ensemble")
            generos.extend(["Disco", "Pop 70s", "Ambient", "Rock"])
        elif "augmented" in nombre_lower:
            if "strings" in nombre_lower:
                caracteristicas.append("Augmented Strings (Híbrido)")
                generos.extend(["Cinemático", "Ambient", "Moderno", "Híbrido"])
            elif "voices" in nombre_lower:
                caracteristicas.append("Augmented Voices (Híbrido)")
                generos.extend(["Cinemático", "Ambient", "Coral", "Híbrido"])
            elif "brass" in nombre_lower:
                caracteristicas.append("Augmented Brass (Híbrido)")
                generos.extend(["Cinemático", "Orquestal", "Híbrido"])
            elif "woodwinds" in nombre_lower:
                caracteristicas.append("Augmented Woodwinds (Híbrido)")
                generos.extend(["Cinemático", "Orquestal", "Híbrido"])
            elif "mallets" in nombre_lower:
                caracteristicas.append("Augmented Mallets (Híbrido)")
                generos.extend(["Cinemático", "Percusión", "Híbrido"])
            elif "yangtze" in nombre_lower or "guzheng" in nombre_lower:
                caracteristicas.append("Augmented Yangtze (Guzheng)")
                generos.extend(["Étnico", "Cinemático", "Híbrido", "Chino"])
            else:
                caracteristicas.append("Augmented (Híbrido)")
                generos.extend(["Cinemático", "Híbrido", "Moderno"])
        elif "vcs" in nombre_lower:
            caracteristicas.append("VCSL (Cuerdas)")
            generos.extend(["Orquestal", "Cinemático"])
        elif "extra" in nombre_lower:
            caracteristicas.append("Extra/Adicional")
            generos.extend(["General"])
        else:
            caracteristicas.append("Cuerdas/Coro")
            generos.extend(["Orquestal", "Cinemático", "Pop"])

    elif "mundo" in categoria.lower():
        if "guzheng" in nombre_lower or "yangtze" in nombre_lower:
            caracteristicas.append("Guzheng chino")
            generos.extend(["Chino", "Étnico", "Cinemático"])
        else:
            caracteristicas.append("Instrumento étnico/mundo")
            generos.extend(["World", "Étnico", "Cinemático"])

    elif "batería" in categoria.lower() or "bateria" in categoria.lower():
        if "tr-808" in nombre_lower or "808" in nombre_lower:
            caracteristicas.append("Roland TR-808")
            generos.extend(["Hip Hop", "Trap", "Electrónica", "Techno"])
        elif "tr-909" in nombre_lower or "909" in nombre_lower:
            caracteristicas.append("Roland TR-909")
            generos.extend(["Techno", "House", "Electrónica"])
        elif "electronic" in nombre_lower or "moog" in nombre_lower or "retro" in nombre_lower:
            caracteristicas.append("Kit electrónico")
            generos.extend(["Electrónica", "Synthpop", "Experimental"])
        else:
            caracteristicas.append("Kit acústico")
            generos.extend(["Rock", "Pop", "Jazz", "General"])

    # Artistas asociados (basado en presets de guitarra y conocimiento general)
    artistas = []
    if "gilmour" in nombre_lower or "pink floyd" in nombre_lower:
        artistas.append("David Gilmour")
    if "hendrix" in nombre_lower or "jimi" in nombre_lower:
        artistas.append("Jimi Hendrix")
    if "clapton" in nombre_lower or "eric" in nombre_lower:
        artistas.append("Eric Clapton")
    if "srv" in nombre_lower or "stevie ray" in nombre_lower or "vaughan" in nombre_lower:
        artistas.append("Stevie Ray Vaughan")
    if "edge" in nombre_lower or "u2" in nombre_lower:
        artistas.append("The Edge")
    if "pumpkins" in nombre_lower or "smashing" in nombre_lower:
        artistas.append("Billy Corgan / Smashing Pumpkins")
    if "ghostemane" in nombre_lower:
        artistas.append("Ghostemane")
    if "system" in nombre_lower or "mudvayne" in nombre_lower:
        artistas.append("System of a Down / Mudvayne")
    if "wes montgomery" in nombre_lower:
        artistas.append("Wes Montgomery")
    if "durutti" in nombre_lower:
        artistas.append("Durutti Column / Vini Reilly")
    if "the doors" in nombre_lower or "krieger" in nombre_lower:
        artistas.append("Robby Krieger / The Doors")
    if "vangelis" in nombre_lower:
        artistas.append("Vangelis")
    if "sakamoto" in nombre_lower:
        artistas.append("Ryuichi Sakamoto")
    if "eno" in nombre_lower or "brian eno" in nombre_lower:
        artistas.append("Brian Eno")

    # Año aproximado (muy aproximado, basado en el modelo)
    año = None
    if "cs-80" in nombre_lower:
        año = 1977
    elif "jup-8" in nombre_lower or "jupiter-8" in nombre_lower:
        año = 1981
    elif "prophet-5" in nombre_lower and "prophet v3" not in nombre_lower:
        año = 1978
    elif "prophet v3" in nombre_lower:
        año = 2020
    elif "matrix-12" in nombre_lower:
        año = 1985
    elif "ob-xa" in nombre_lower:
        año = 1980
    elif "synthex" in nombre_lower:
        año = 1981
    elif "dx7" in nombre_lower:
        año = 1983
    elif "cmi" in nombre_lower or "fairlight" in nombre_lower:
        año = 1979
    elif "synclavier" in nombre_lower:
        año = 1977
    elif "jun-6" in nombre_lower or "juno-6" in nombre_lower:
        año = 1982
    elif "sq80" in nombre_lower or "sq-80" in nombre_lower:
        año = 1987
    elif "arp 2600" in nombre_lower:
        año = 1971
    elif "synthi" in nombre_lower:
        año = 1971
    elif "modular v3" in nombre_lower or "moog modular" in nombre_lower:
        año = 1964
    elif "buchla" in nombre_lower:
        año = 1973
    elif "mini v4" in nombre_lower or "minimoog" in nombre_lower:
        año = 1970
    elif "acid v" in nombre_lower or "tb-303" in nombre_lower:
        año = 1981
    elif "ms-20" in nombre_lower:
        año = 1978
    elif "pigments" in nombre_lower:
        año = 2019
    elif "minifreak" in nombre_lower:
        año = 2022
    elif "analog lab" in nombre_lower:
        año = 2023
    elif "serum 2" in nombre_lower:
        año = 2024
    elif "surge" in nombre_lower:
        año = 2018
    elif "halion" in nombre_lower:
        año = 2023
    elif "kontakt 8" in nombre_lower:
        año = 2023
    elif "mellotron" in nombre_lower:
        año = 1963
    elif "solina" in nombre_lower:
        año = 1974
    elif "b-3" in nombre_lower or "hammond" in nombre_lower:
        año = 1954
    elif "farfisa" in nombre_lower:
        año = 1960
    elif "vox continental" in nombre_lower:
        año = 1962
    elif "stage-73" in nombre_lower or "rhodes" in nombre_lower:
        año = 1965
    elif "wurli" in nombre_lower or "wurlitzer" in nombre_lower:
        año = 1954
    elif "cp-70" in nombre_lower or "cp70" in nombre_lower:
        año = 1976
    elif "clavinet" in nombre_lower:
        año = 1964
    elif "augmented" in nombre_lower:
        año = 2022
    elif "piano v3" in nombre_lower:
        año = 2022

    # Controles típicos
    controles = []
    if "piano" in categoria.lower() or "teclado" in categoria.lower():
        controles = ["Touch/Velocity", "Pedal Sustain", "Pedal Soft", "Pedal Sostenuto"]
        if "eléctrico" in nombre_lower or "electric" in nombre_lower or "rhodes" in nombre_lower or "wurlitzer" in nombre_lower or "cp80" in nombre_lower:
            controles += ["Drive/Overdrive", "Tremolo", "EQ", "Phaser/Chorus"]
    elif "guitarra" in categoria.lower() or "tono" in categoria.lower():
        controles = ["Volume", "Tone", "Pickup Selector"]
    elif "amplificador" in categoria.lower() or "amp" in categoria.lower():
        controles = ["Gain/Drive", "Volume", "Bass", "Middle", "Treble", "Presence", "Master"]
    elif "pedal" in categoria.lower() or "efecto" in categoria.lower():
        controles = ["Level", "Drive/Gain", "Tone"]
        if "fuzz" in nombre_lower:
            controles += ["Bias", "Gate"]
        elif "overdrive" in nombre_lower or "tube screamer" in nombre_lower:
            controles += ["Drive", "Tone", "Level"]
        elif "delay" in nombre_lower:
            controles += ["Time", "Feedback", "Mix", "Modulation"]
        elif "reverb" in nombre_lower:
            controles += ["Decay", "Pre-delay", "Mix", "Size", "Damping"]
        elif "chorus" in nombre_lower:
            controles += ["Rate", "Depth", "Mix", "Delay"]
        elif "phaser" in nombre_lower:
            controles += ["Rate", "Depth", "Feedback", "Stages"]
        elif "compressor" in nombre_lower:
            controles += ["Threshold", "Ratio", "Attack", "Release", "Makeup Gain"]
    elif "sintetizador" in categoria.lower() or "sinte" in categoria.lower():
        controles = ["Oscillators", "Filter Cutoff", "Filter Resonance", "Envelope ADSR", "LFO", "Mod Matrix"]
    elif "batería" in categoria.lower() or "bateria" in categoria.lower():
        controles = ["Kit Select", "Tuning", "Decay", "Level per pad", "Effects Send"]

    # Compatibilidad
    compatibilidad = ["Ableton Live (User Library)", "AUv2/VST3"]
    if "arturia" in str(type(nombre)).lower() or any(p[0] == "AUv2/Arturia" for p in instrumentos.PLUGINS_TECLAS if p[1] == nombre):
        compatibilidad.append("Arturia Plugin (AUv2)")

    return {
        "fabricante": fabricante,
        "modelo": nombre,
        "año": año,
        "caracteristicas": list(dict.fromkeys(caracteristicas)),
        "generos": list(dict.fromkeys(generos)),
        "artistas_asociados": list(dict.fromkeys(artistas)),
        "controles_principales": controles,
        "compatibilidad": compatibilidad,
        "presets_destacados": [],
        "notas": ""
    }

def build_catalog():
    catalogo = {}

    # Instrumentos de "Mis sonidos" (biblioteca de Ableton)
    for clave, (categoria, subcategoria, _) in CAT_MAP.items():
        nombres = instrumentos.archivos(clave)
        if not nombres:
            continue
        grupos = instrumentos.grupos_biblioteca(clave)
        for grupo, items in grupos:
            for nombre in items:
                parsed = parse_instrument_name(nombre, categoria)
                parsed.update({
                    "id": f"{clave}_{nombre}".replace(" ", "_").replace("/", "_").replace("-", "_").lower(),
                    "nombre": nombre,
                    "categoria": categoria,
                    "subcategoria": subcategoria,
                    "grupo_biblioteca": grupo,
                    "origen": "ableton_user_library",
                    "ruta_carpeta": instrumentos.CARPETAS[clave],
                })
                catalogo[parsed["id"]] = parsed

    # Plugins Arturia (y otros) de PLUGINS_TECLAS
    for ruta, nombre, grupo, desc in instrumentos.PLUGINS_TECLAS:
        parsed = parse_instrument_name(nombre, grupo)
        parsed.update({
            "id": f"plugin_{ruta}_{nombre}".replace(" ", "_").replace("/", "_").replace("-", "_").replace(".", "_").lower(),
            "nombre": nombre,
            "categoria": grupo,
            "subcategoria": "Plugin Instrumento",
            "grupo_biblioteca": grupo,
            "origen": "plugin_vst3" if ruta.startswith("VST3/") else "plugin_auv2",
            "ruta_plugin": ruta,
            "descripcion_plugin": desc,
        })
        # Marcar como Arturia si aplica
        if "Arturia" in ruta:
            parsed["fabricante"] = "Arturia"
            parsed["compatibilidad"].append("Arturia Software Center")
        catalogo[parsed["id"]] = parsed

    # Presets de guitarra con cadenas completas
    for preset in instrumentos.PRESETS_GUITARRA:
        preset_id = f"preset_guitarra_{preset['id']}"
        cadena_nombres = [n for _, n in preset["cadena"]]
        parsed = {
            "id": preset_id,
            "nombre": f"{preset['artista']} — {preset['idea']}",
            "categoria": "Guitarras",
            "subcategoria": "Preset Completo (Cadena)",
            "grupo_biblioteca": "Presets de Artista",
            "origen": "preset_guitarra",
            "fabricante": "Custom (Usuario)",
            "modelo": preset["artista"],
            "año": None,
            "caracteristicas": [f"Cadena inspirada en {preset['artista']}", preset["idea"]],
            "generos": ["Rock", "Blues", "Jazz", "Metal", "Ambient", "Experimental"],
            "artistas_asociados": [preset["artista"]],
            "controles_principales": ["Gain/Drive", "Tone", "Volume", "Effects Mix", "Delay Time", "Reverb Decay"],
            "compatibilidad": ["Ableton Live (Racks)", "Efectos de Live", "Pedales físicos"],
            "presets_destacados": cadena_nombres,
            "notas": preset["falta"],
            "cadena": [{"tipo": t, "nombre": n} for t, n in preset["cadena"]],
        }
        catalogo[preset_id] = parsed

    # Piano por sección
    for seccion, nombre, desc in instrumentos.PIANO_POR_SECCION:
        preset_id = f"piano_seccion_{seccion.replace(' ', '_').replace('-', '_').lower()}"
        parsed = parse_instrument_name(nombre, "Pianos y Teclados")
        parsed.update({
            "id": preset_id,
            "nombre": f"{seccion}: {nombre}",
            "categoria": "Pianos y Teclados",
            "subcategoria": "Piano por Sección (Propuesta)",
            "grupo_biblioteca": "Propuestas por Sección",
            "origen": "piano_propuesta",
            "descripcion_propuesta": desc,
            "seccion": seccion,
        })
        catalogo[preset_id] = parsed

    # Otros pianos para probar
    for nombre, desc in instrumentos.OTROS_PIANOS:
        preset_id = f"piano_otro_{nombre.replace(' ', '_').replace('-', '_').lower()}"
        parsed = parse_instrument_name(nombre, "Pianos y Teclados")
        parsed.update({
            "id": preset_id,
            "nombre": f"{nombre} ({desc})",
            "categoria": "Pianos y Teclados",
            "subcategoria": "Piano para Probar",
            "grupo_biblioteca": "Otros Pianos",
            "origen": "piano_otro",
            "descripcion_propuesta": desc,
        })
        catalogo[preset_id] = parsed

    # Guitarra por paleta
    for paleta, lista in instrumentos.GUITARRA_POR_PALETA.items():
        for nombre, desc in lista:
            preset_id = f"guitarra_paleta_{paleta}_{nombre.replace(' ', '_').replace('-', '_').replace('(', '').replace(')', '').lower()}"
            parsed = parse_instrument_name(nombre, "Guitarras")
            parsed.update({
                "id": preset_id,
                "nombre": f"{paleta}: {nombre}",
                "categoria": "Guitarras",
                "subcategoria": f"Tono por Paleta ({paleta})",
                "grupo_biblioteca": f"Guitarra por Paleta: {paleta}",
                "origen": "guitarra_paleta",
                "descripcion_propuesta": desc,
                "paleta": paleta,
            })
            catalogo[preset_id] = parsed

    # Lazos de pads (generar.CATALOGO + la descripción hablada de app/data/lazos_hablados.json)
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "lazos_hablados.json"), encoding="utf-8") as f:
        hablados = json.load(f)
    for lazo_id, (_fn, seg, nombre_cat, desc_cat, fam, tags) in generar.CATALOGO.items():
        hablado = hablados.get(lazo_id, {})
        nombre_lazo = hablado.get("nombre", nombre_cat)
        desc_lazo = hablado.get("descripcion", desc_cat)
        familia_nombre = generar.FAMILIAS.get(fam, "Pads")
        artista = generar.ARTISTA.get(lazo_id)
        notas_lazo = f"Lazo de {seg:g} s" if seg else ""
        preset_id = f"pad_lazo_{lazo_id}"
        catalogo[preset_id] = {
            "id": preset_id,
            "nombre": nombre_lazo,
            "categoria": "Pads",
            "subcategoria": familia_nombre,
            "grupo_biblioteca": familia_nombre,
            "origen": "pad_lazo",
            "fabricante": "Pads Lab",
            "modelo": nombre_cat,
            "año": None,
            "caracteristicas": list(tags),
            "generos": ["Ambient", "Experimental"],
            "artistas_asociados": [artista] if artista else [],
            "controles_principales": ["Simpler (Muestra)", "Filter", "Envelope", "Volume"],
            "compatibilidad": ["Ableton Live (Simpler)", "WAV 24-bit estéreo"],
            "presets_destacados": [],
            "notas": notas_lazo,
            "descripcion_propuesta": desc_lazo,
        }

    # Timbre de los pads 1 a 4 (Drift + Hysteresis + Fracture) para teclado
    catalogo["pad_glitch"] = {
        "id": "pad_glitch",
        "nombre": "Glitch: Drift + Hysteresis + Fracture",
        "categoria": "Pads",
        "subcategoria": "Cadena de Síntesis y Glitch",
        "grupo_biblioteca": "Glitch",
        "origen": "pad_glitch",
        "fabricante": "Pads Lab",
        "modelo": "Drift + Hysteresis + Fracture",
        "año": None,
        "caracteristicas": ["Glitch", "Drift", "Hysteresis", "Fracture", "Timbre de pads 1 a 4"],
        "generos": ["Experimental", "Glitch", "Ambient", "IDM"],
        "artistas_asociados": ["Alva Noto", "Ryuichi Sakamoto"],
        "controles_principales": ["Drift", "Hysteresis", "Fracture", "Filter", "Macro"],
        "compatibilidad": ["Ableton Live (Rack)", "Plugins Glitch"],
        "presets_destacados": [],
        "notas": "Cadena de los pads 1 a 4 para tocar notas con el teclado.",
        "descripcion_propuesta": "El timbre de los pads 1 a 4 (pitidos, tic-tac, redobles) para tocar notas con el teclado",
    }

    for entrada in catalogo.values():
        entrada["tipo"] = clasificar_tipo(entrada)
        entrada["banco"] = clasificar_banco(entrada)
        entrada["destino"] = clasificar_destino(entrada)
        entrada["destinos"] = clasificar_destinos(entrada)

    return catalogo

if __name__ == "__main__":
    catalogo = build_catalog()
    out_path = os.path.join(AQUI, "instrumentos.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(catalogo, f, ensure_ascii=False, indent=2)
    print(f"Generado {out_path} con {len(catalogo)} instrumentos")
