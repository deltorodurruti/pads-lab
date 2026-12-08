#!/usr/bin/env python3
"""Piano y guitarra: qué sonidos de tu biblioteca de Ableton («Mis sonidos») conviene probar y dónde están.

No cambia nada en Live (eso lo hacen instrumentos_live.py y teclado_partes.py). Aquí solo viven
las propuestas (un piano por sección, guitarras por paleta) y la lista completa, para que no se desfasen del disco.
Uso:  python3 live/instrumentos.py     (reescribe catalogo/instrumentos.md)
"""
import os
import sys

BIBLIOTECA = os.path.expanduser("~/Music/Ableton/User Library/Mis sonidos")
CARPETAS = {
    "piano": "07 Pianos y teclados",
    "tono": "01 Guitarra - Tonos de bandas",
    "amp": "02 Guitarra - Amplificadores",
    "pedal": "03 Guitarra - Pedales y efectos",
    "guitarra_teclas": "11 Guitarras para tocar con el teclado",
    "bajo": "05 Bajos para tocar con el teclado",
    "organo": "08 Órganos y acordeones",
    "sinte": "13 Sintetizadores",
    "cuerdas": "09 Cuerdas y coros",
    "mundo": "14 Instrumentos del mundo",
    "bateria": "06 Baterías",
    "vientos": "10 Vientos y bronces",
    "percusion": "12 Percusión y mallets",
    "efectos": "15 Efectos de sonido y otros",
}
DESTINO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "catalogo", "instrumentos.md")

# Un piano por sección: propuesta, sin haberlos oído en tu equipo (el nombre dice qué es; el carácter lo decides tú).
PIANO_POR_SECCION = [
    ("A - Niebla", "Piano - Intimo (lo-fi)", "piano cercano y apagado, para abrir con poca luz"),
    ("B - Pulso", "Teclado - Rhodes", "eléctrico, redondo; acompaña al latido"),
    ("C - Piano", "Piano - Steinway B de cola", "el protagonista: piano de cola claro"),
    ("D - Grano", "Piano - Scarypiano (preparado)", "piano preparado, áspero; entra con los glitches"),
    ("E - Claro", "Piano - Kawai de cola", "cola más abierto, para la sección luminosa"),
    ("F - Cierre", "Piano - Osiris calido", "versión cálida, para despedirse"),
]
OTROS_PIANOS = [
    ("Piano - Yamaha CF3 Maestro", "cola de concierto"),
    ("Piano - Vertical VSCO", "vertical, íntimo y seco"),
    ("Piano - Osiris natural", "la versión sin calidez añadida del Osiris"),
    ("Teclado - Wurlitzer EP200", "eléctrico con mordida"),
    ("Teclado - Pianet T", "eléctrico de lengüetas, muy seco"),
    ("Teclado - Yamaha CP80", "piano eléctrico de cuerdas, brillante"),
]
# Guitarra: cadenas listas de «01 Guitarra - Tonos de bandas». La actual de tu pista es la de Durutti Column.
GUITARRA_POR_PALETA = {
    "eno": [("Durutti Column - limpio Roland JC", "el que ya tienes: limpio, frío, con espacio"),
            ("Pink Floyd - Gilmour limpio (Hiwatt)", "limpio y amplio, para notas largas")],
    "alva": [("Limpio general - Marshall JCM2000", "limpio y neutro, sin color: deja que mande el glitch"),
             ("Wes Montgomery - Twin limpio jazz", "limpio y redondo, sin agudos duros")],
    "sakamoto": [("Wes Montgomery - Twin limpio jazz", "redondo, para acompañar al piano"),
                 ("Laúd - guitarra como laúd renacentista", "suena a laúd: delicado, casi sin ataque")],
    "solo": [("Pink Floyd - Gilmour solo (poner Big Muff y delay)", "para una línea larga y cantada; pide Big Muff y delay")],
}


# Preajustes de guitarra «inspirados en»: cadena en el orden en que se carga (pedales, amplificador, efectos).
# Salen de lo que YA tienes: racks de «Mis sonidos» y efectos nativos de Live (nada de Arturia de pago). Son aproximaciones por nombre, no copias de nadie:
# cada una dice qué le falta a tu biblioteca para acercarse más. Clave de cada paso: (tipo, nombre); tipo = carpeta de CARPETAS
# o «nativo» (efecto de audio de Live, ver NATIVOS).
PRESETS_GUITARRA = [
    {'id': 'bruma', 'artista': 'Meddle · eco sumergido', 'idea': 'limpio con Leslie y eco largo', 'cadena': [('tono', 'Pink Floyd - Gilmour limpio (Hiwatt)'), ('nativo', 'Auto Pan-Tremolo')], 'falta': 'ajusta la mezcla del efecto al tocar'},
    {'id': 'orbital', 'artista': 'The Piper at the Gates of Dawn · órbita', 'idea': 'fuzz con phaser, psicodélico', 'cadena': [('pedal', 'Pedal - Tea Fuzz Max'), ('amp', 'Amp - Matchless SC30 canal 1'), ('nativo', 'Phaser-Flanger')], 'falta': 'ajusta la mezcla del efecto al tocar'},

    dict(id="hendrix", artista="Jimi Hendrix", idea="fuzz sobre un Marshall de los 60, con phaser y Leslie para el sonido «de agua»",
         cadena=[("pedal", "Pedal - Tea Fuzz Max"), ("pedal", "Pedal - Plexi Breed JTM"), ("nativo", "Phaser-Flanger"), ("nativo", "Auto Pan-Tremolo")],
         falta="un wah y un Uni-Vibe de verdad; el Phaser-Flanger hace de Uni-Vibe y el Auto Pan-Tremolo de Leslie"),
    dict(id="beatles", artista="The Beatles", idea="amplificador tipo Vox AC30 al borde de romperse, con eco corto de cinta",
         cadena=[("amp", "Amp - Matchless SC30 canal 1")],
         falta="un Vox AC30 propiamente tal; el Matchless SC30 es de la misma familia de sonido"),
    dict(id="gilmour", artista="David Gilmour", idea="Big Muff cantado con delay largo, y el tono limpio de Hiwatt para las notas sueltas",
         cadena=[("pedal", "Pedal - Big Muff V6 T3 S5"), ("tono", "Pink Floyd - Gilmour limpio (Hiwatt)"), ("nativo", "Phaser-Flanger")],
         falta="el tono «Gilmour solo» de tu biblioteca ya trae su propia receta (pide Big Muff y delay): úsalo en lugar del limpio si prefieres"),
    dict(id="clapton", artista="Eric Clapton (Cream)", idea="Tube Screamer empujando un Marshall: cálido, con sostenido «cantado»",
         cadena=[("pedal", "Pedal - Tube Screamer TS9 (perilla Drive)"), ("pedal", "Pedal - Colombo Plexi (perilla Drive)")],
         falta="un wah para el «woman tone»"),
    dict(id="srv", artista="Stevie Ray Vaughan", idea="Tube Screamer al frente de un Fender: grueso, de blues",
         cadena=[("pedal", "Pedal - Tube Screamer TS9 drive alto"), ("amp", "Amp - Fender Bassman (perilla Drive)")],
         falta="nada importante; sube la perilla Drive del Bassman para más mordida"),
    dict(id="edge", artista="The Edge (U2)", idea="limpio brillante con eco repetido en corcheas con puntillo",
         cadena=[("amp", "Amp - Matchless SC30 canal 1")],
         falta="el eco con puntillo se ajusta a mano en el Delay de Live (tiempo de 3/16)"),
    dict(id="pumpkins", artista="Smashing Pumpkins", idea="Big Muff delante de un Marshall saturado, con chorus: pared de guitarras de los 90",
         cadena=[("pedal", "Pedal - Big Muff V6 T3 S5"), ("tono", "Smashing Pumpkins - Marshall (poner Big Muff antes)"), ("nativo", "Chorus-Ensemble")],
         falta="el tono ya pide el Big Muff delante: por eso va primero"),
    dict(id="ghostemane", artista="Ghostemane", idea="metal saturado al servicio del trap: distorsión cerrada y sin matices",
         cadena=[("pedal", "Pedal - Boss MT-2 alta ganancia"), ("tono", "Ghostemane - 6505+ saturado")],
         falta="el tono «HM2 motosierra» de tu biblioteca es la otra opción, más áspera"),
    dict(id="numetal", artista="System of a Down, Mudvayne (nu metal)", idea="distorsión pesada con amplificador de alta ganancia",
         cadena=[("pedal", "Pedal - DOD American Metal"), ("amp", "Amp - Mesa Boogie Mini Rectifier alta ganancia")],
         falta="afinación grave: eso se hace en la guitarra, no en Live"),
    dict(id="electro", artista="Electrónica francesa (AIR, FKJ, Daft Punk)", idea="limpio y brillante con chorus y eco: guitarra de groove",
         cadena=[("tono", "Limpio general - Marshall JCM2000"), ("nativo", "Chorus-Ensemble")],
         falta="nada importante"),
    dict(id="wes", artista="Jazz y lofi (Wes Montgomery)", idea="Twin limpio de jazz con reverb de placa",
         cadena=[("tono", "Wes Montgomery - Twin limpio jazz")],
         falta="nada: tono de tu biblioteca más la Reverb de Live"),
    dict(id="doors", artista="The Doors (Krieger)", idea="Fender Twin limpio de los 60: redondo y brillante",
         cadena=[("tono", "The Doors - Fender Twin")], falta="nada: es un tono de tu biblioteca tal cual"),
]




NATIVOS = ("Auto Filter", "Auto Pan-Tremolo", "Chorus-Ensemble", "Delay", "Erosion", "Phaser-Flanger", "Redux", "Reverb", "Saturator")   # los trae Live 12 Lite


# Plugins instalados en este Mac que sirven como instrumento de las teclas (visibles en el navegador de Live).
# (ruta del navegador, nombre, grupo, descripción). Se cargan con su sonido inicial: el preset se afina en la ventana del plugin.
PLUGINS_TECLAS = [
    ("AUv2/Arthur Benilov", "Aeolus", "Órganos", "órgano de tubos de iglesia"),
    # De Arturia solo Analog Lab V: con los sonidos gratis que trae funciona; los instrumentos sueltos (Piano V3, CS-80...) son de pago
    ("AUv2/Arturia", "Analog Lab V", "Sintetizadores modernos", "Analog Lab: el preset se elige dentro del plugin"),
    ("AUv2/Xfer Records", "Serum 2", "Sintetizadores modernos", "sintetizador de tabla de ondas, el de trap y electrónica"),
    ("AUv2/Surge Synth Team", "Surge XT", "Sintetizadores modernos", "sintetizador libre y muy completo"),
    ("AUv2/Digital Suburban", "Dexed", "Sintetizadores modernos", "clon del DX7"),
    ("AUv2/Full Bucket Music", "Ragnarok2", "Sintetizadores modernos", "sintetizador de tabla de ondas"),
    ("AUv2/Steinberg", "HALion Sonic", "Bibliotecas de sonidos", "sampler con sonidos de todo tipo"),
    ("AUv2/Native Instruments", "Kontakt 8", "Bibliotecas de sonidos", "sampler: carga bibliotecas de NI y de terceros"),
    ("AUv2/Plogue Art et Technologie", "sforzando", "Bibliotecas de sonidos", "lector de bibliotecas SFZ"),
    ("AUv2/Echo Sound Works", "ESW Vinyl Guitar 2", "Bibliotecas de sonidos", "guitarra con textura de vinilo"),
]

_GRUPOS_BIBLIOTECA = {
    "piano": [("Pianos de cola", lambda n: n.startswith("Piano - ") and "Vertical" not in n),
              ("Pianos verticales", lambda n: n.startswith("Piano - Vertical")),
              ("Eléctricos", lambda n: n.startswith("Teclado - ") and "Clave" not in n),
              ("Claves", lambda n: n.startswith("Teclado - Clave")),
              ("General MIDI", lambda n: n.startswith("GM "))],
    "bajo": [("Bajos eléctricos", lambda n: n.startswith("Bajo - ")), ("Contrabajos", lambda n: n.startswith("Contrabajo")),
             ("General MIDI", lambda n: n.startswith("GM "))],
    "organo": [("Órganos de iglesia", lambda n: n.startswith(("Organo - Iglesia", "Organo - Tubos", "Organo - Renacentista", "Aeolus"))),
               ("Órganos de club", lambda n: n.startswith("Organo - Organo")),
               ("General MIDI", lambda n: n.startswith("GM "))],
    "sinte": [("Sintetizadores y mellotron", lambda n: n.startswith("Sinte - ")), ("General MIDI (leads, pads y efectos)", lambda n: n.startswith("GM "))],
    "cuerdas": [("Cuerdas y arpas", lambda n: n.startswith(("Cuerdas - ", "VCSL - ", "Extra - "))), ("General MIDI", lambda n: n.startswith("GM "))],
    "mundo": [("Instrumentos del mundo", lambda n: True)],
    "bateria": [("Kits electrónicos", lambda n: any(k in n for k in ("TR-808", "TR-909", "Electronic", "Moog", "Retro"))),
                ("Kits acústicos", lambda n: True)],
}


def grupos_biblioteca(clave):
    """[(grupo, [nombres])] de una carpeta de «Mis sonidos», en orden y sin repetir."""
    nombres = archivos(clave)
    vistos, salida = set(), []
    for grupo, regla in _GRUPOS_BIBLIOTECA.get(clave, [("Todo", lambda n: True)]):
        lote = [n for n in nombres if n not in vistos and regla(n)]
        vistos.update(lote)
        if lote:
            salida.append((grupo, lote))
    resto = [n for n in nombres if n not in vistos]
    if resto:
        salida.append(("Otros", resto))
    return salida


def archivos(clave):
    """Nombres (sin .adg) de una carpeta de la biblioteca; lista vacía si no existe."""
    ruta = os.path.join(BIBLIOTECA, CARPETAS[clave])
    return sorted(f[:-4] for f in os.listdir(ruta) if f.endswith(".adg")) if os.path.isdir(ruta) else []


def propuestas():
    """Todos los nombres propuestos, por carpeta: lo que el test comprueba contra el disco."""
    return {"piano": [n for _s, n, _d in PIANO_POR_SECCION] + [n for n, _d in OTROS_PIANOS],
            "tono": [n for lista in GUITARRA_POR_PALETA.values() for n, _d in lista]}


def texto():
    out = ["# Instrumentos de tu biblioteca: piano y guitarra", "",
           "Todo sale de `Mis sonidos` en tu User Library de Ableton. Esta lista se reescribe sola con `python3 live/instrumentos.py`.", "",
           "## Un piano por sección (propuesta)", "", "| sección | piano | por qué |", "|---|---|---|"]
    out += ["| %s | %s | %s |" % t for t in PIANO_POR_SECCION]
    out += ["", "Otros para probar: " + "; ".join("%s (%s)" % t for t in OTROS_PIANOS) + ".", "",
            "## Guitarra por paleta (propuesta)", "", "| paleta | tono | para qué |", "|---|---|---|"]
    for paleta, lista in GUITARRA_POR_PALETA.items():
        out += ["| %s | %s | %s |" % (paleta, n, d) for n, d in lista]
    out += ["", "## Preajustes de guitarra inspirados en artistas", "", "Orden de carga: de arriba abajo. Son aproximaciones con lo que tienes, no copias.", ""]
    for pr in PRESETS_GUITARRA:
        out += ["### %s" % pr["artista"], "", pr["idea"] + ".", ""]
        out += ["%d. %s" % (n, nombre) for n, (_t, nombre) in enumerate(pr["cadena"], 1)]
        out += ["", "Lo que falta: " + pr["falta"] + ".", ""]
    for clave, titulo in (("piano", "Todos los pianos y teclados"), ("tono", "Todos los tonos de guitarra"),
                          ("guitarra_teclas", "Guitarras para tocar con las teclas"), ("amp", "Amplificadores"), ("pedal", "Pedales y efectos")):
        nombres = archivos(clave)
        out += ["", "## %s (%d) — carpeta `%s`" % (titulo, len(nombres), CARPETAS[clave]), ""]
        out += ["- " + n for n in nombres] or ["(no se encontró la carpeta en este equipo)"]
    return "\n".join(out) + "\n"


def verificar_en_live():
    """Comprueba con el navegador de Live (sin cargar nada) que cada paso de cada preajuste existe. Devuelve lista de fallos."""
    import puente
    def nombres(ruta):
        x = puente.cmd("get_browser_items_at_path", path=ruta)
        return {i["name"] for i in x.get("items", x)}
    de_carpeta = {c: {n[:-4] if n.endswith(".adg") else n for n in nombres("user_library/Mis sonidos/" + CARPETAS[c])} for c in CARPETAS}
    nativos = nombres("audio_effects")
    fallos = []
    for pr in PRESETS_GUITARRA:
        for tipo, nombre in pr["cadena"]:
            if nombre not in (nativos if tipo == "nativo" else de_carpeta[tipo]):
                fallos.append("%s: «%s» no aparece en el navegador de Live" % (pr["id"], nombre))
    for sec, nombre, _d in PIANO_POR_SECCION:
        if nombre not in de_carpeta["piano"]:
            fallos.append("piano %s: «%s» no aparece en el navegador de Live" % (sec, nombre))
    fallos += sonidos_de_pads_en_live(nombres)
    return fallos


def sonidos_de_pads_en_live(nombres):
    """Genera los WAV que falten en la biblioteca de usuario (los que existen no se tocan) y comprueba que Live los ve."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "sonidos"))
    import generar
    generar.generar(list(generar.CATALOGO), generar.CARPETA_ABLETON, forzar=False)
    import time
    time.sleep(1.5)
    vistos = nombres("user_library/Samples/Pads Lab")
    return ["pad: «%s» no aparece en Samples/Pads Lab" % generar.nombre_archivo(i, seg)
            for i, (_f, seg, *_r) in generar.CATALOGO.items() if generar.nombre_archivo(i, seg) not in vistos]


if __name__ == "__main__":
    if "--verificar" in sys.argv:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        malos = verificar_en_live()
        print("\n".join(malos) if malos else "todo aparece en el navegador de Live")
        sys.exit(1 if malos else 0)
    with open(DESTINO, "w", encoding="utf-8") as f:
        f.write(texto())
    print("escrito", os.path.abspath(DESTINO))
