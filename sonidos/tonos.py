"""Tonalidades: todos los sonidos se diseñan en Re menor y se mueven a la tonalidad que elijas al generarlos.

Se transpone de -3 a +8 semitonos desde Re: así el dron nunca baja de Si0 (31 Hz; con -5 caía a 27,5 Hz, que casi no
se oye en parlantes comunes) y lo más agudo no pasa de unos 15 kHz.
Los demás modos mueven medio tono algunos grados de la escala menor (eólica) de Re: el mayor sube la tercera (Fa),
la sexta (Si bemol) y la séptima (Do); el dórico solo la sexta; el frigio baja la segunda (Mi), etc.
"""
import math
import re

NOMBRES = ["Do", "Do♯", "Re", "Mi♭", "Mi", "Fa", "Fa♯", "Sol", "La♭", "La", "Si♭", "Si"]
CLAVES = ["do", "do-sost", "re", "mi-bemol", "mi", "fa", "fa-sost", "sol", "la-bemol", "la", "si-bemol", "si"]
# modo -> (nombre, {semitono desde Re de la escala menor: cuánto se mueve}, escala de Live, tercera mayor)
_MODOS = {
    "menor": ("menor", {}, "Minor", False),
    "mayor": ("mayor", {3: 1, 8: 1, 10: 1}, "Major", True),
    "dorico": ("dórico", {8: 1}, "Dorian", False),
    "frigio": ("frigio", {2: -1}, "Phrygian", False),
    "lidio": ("lidio", {3: 1, 5: 1, 8: 1, 10: 1}, "Lydian", True),
    "mixolidio": ("mixolidio", {3: 1, 8: 1}, "Mixolydian", True),
    "locrio": ("locrio", {2: -1, 7: -1}, "Locrian", False),
    "armonico": ("menor armónico", {10: 1}, "Harmonic Minor", False),
}
MODOS = tuple(_MODOS)
_ALIAS_MODO = {"eolico": "menor", "jonico": "mayor", "menor armonico": "armonico", "armonica": "armonico",
               "menor armonica": "armonico"}
POR_DEFECTO = "re menor"
RE3 = 146.8324                                    # Re3 en Hz: la referencia de todos los diseños
GRADOS_MENORES = tuple(_MODOS["mayor"][1])          # semitonos desde Re: Fa, Si bemol y Do

# alias de escritura: «fa#», «fa sostenido», «mib», «mi bemol», «sib»…
_ALTERACION = [(r"\s*(#|♯|sost(enido)?)$", 1), (r"\s*(♭|bemol|b)$", -1)]
_BASE = {"do": 0, "re": 2, "mi": 4, "fa": 5, "sol": 7, "la": 9, "si": 11}


_SIN_TILDE = str.maketrans("áéíóú", "aeiou")


def leer(texto):
    """«Fa♯ menor», «fa-sost-mayor», «mib mayor», «re dórico» -> (clase de altura 0-11, modo). ValueError si no se entiende."""
    t = texto.strip().lower().replace("-", " ").replace("_", " ")
    t = re.sub(r"\s+", " ", t.translate(_SIN_TILDE))
    modo = "menor"
    for m in sorted(list(MODOS) + list(_ALIAS_MODO), key=len, reverse=True):     # «menor armónico» antes que «menor»
        if t.endswith(" " + m) or t == m:
            modo, t = _ALIAS_MODO.get(m, m), t[: -len(m)].strip()
            break
    if t.endswith(" sost"):
        t = t[:-5] + "#"
    for patron, delta in _ALTERACION:
        m = re.search(patron, t)
        base = t[: m.start()].strip() if m else None
        if m and base in _BASE:
            return (_BASE[base] + delta) % 12, modo
    if t in _BASE:
        return _BASE[t], modo
    raise ValueError("no entiendo la tonalidad «%s» (por ejemplo: re menor, fa# mayor, la dórico, mi frigio)" % texto)


MIN_ST, MAX_ST = -3, 8


def semitonos(pc):
    """Distancia desde Re, entre -3 (Si) y +8 (Si bemol)."""
    s = (pc - 2) % 12
    return s - 12 if s > MAX_ST else s


def nombre(pc, modo):
    return "%s %s" % (NOMBRES[pc], _MODOS[modo][0])


def escala_live(modo):
    return _MODOS[modo][2]


def clave(pc, modo):
    """Para nombres de archivo y URIs de Live: sin «#», que corta la URI."""
    return "%s-%s" % (CLAVES[pc], modo)


def todas():
    """Todas las tonalidades (12 notas por modo), menores primero (es lo que más se usa en ambient)."""
    return [(pc, m) for m in MODOS for pc in range(12)]


class Transpositor:
    """t(hz) mueve una nota diseñada en Re menor a la tonalidad elegida; t.midi(n) hace lo mismo con una nota MIDI.
    Solo se aplica a notas fundamentales: los parciales inarmónicos se calculan después, multiplicando."""

    def __init__(self, pc=2, modo="menor"):
        if modo not in MODOS:
            raise ValueError("modo «%s»: debe ser uno de %s" % (modo, ", ".join(MODOS)))
        self.pc, self.modo = pc % 12, modo
        self.st = semitonos(self.pc)
        self.tercera_mayor = _MODOS[modo][3]

    def _sube(self, grado):
        """Cuánto se mueve (-1, 0 o +1) un grado de la escala menor de Re en este modo."""
        return _MODOS[self.modo][1].get(grado % 12, 0)

    def __call__(self, hz):
        s = 12.0 * math.log2(hz / RE3)
        r = round(s)
        if abs(s - r) < 0.3:                               # tolera las voces desafinadas unos centésimos
            hz *= 2.0 ** (self._sube(r) / 12.0)
        return hz * 2.0 ** (self.st / 12.0)

    def midi(self, n):
        return max(0, min(127, n + self.st + self._sube(n - 2)))

    @property
    def clave(self):
        return clave(self.pc, self.modo)

    @property
    def nombre(self):
        return nombre(self.pc, self.modo)


def de_texto(texto):
    return Transpositor(*leer(texto))


NEUTRO = Transpositor()
