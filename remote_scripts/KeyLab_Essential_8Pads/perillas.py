"""Perillas 1-8 del KeyLab (CC 96-103, canal 1 en el programa DAW) -> parametros del set.

El mapa vive en el perfil (clave "knobs"). Cada perilla mueve uno o varios objetivos:
  {"track": nombre, "send": 0|1}                         envio A (reverb) o B (delay) de una pista
  {"track": nombre, "device": nombre, "param": nombre}   parametro de un dispositivo de la pista
  {"return": nombre, "device": nombre, "param": nombre}  parametro en una pista de retorno
  {"song": "tempo", "bpm": [lo, hi]}                      velocidad de la cancion
"range": [lo, hi] es la fraccion del rango del parametro que recorre la perilla (0..1).
Sin dependencias de Live: se prueba con objetos falsos.
"""

KNOB_CCS = tuple(range(96, 104))


def _por_nombre(items, nombre):
    for item in items:
        if item.name == nombre:
            return item
    return None


class _Tempo(object):
    """El tempo de la cancion visto como un parametro: la perilla recorre [lo, hi] bpm en numeros enteros."""

    def __init__(self, cancion, lo, hi):
        self._cancion, self.min, self.max = cancion, float(lo), float(hi)

    @property
    def value(self):
        return self._cancion.tempo

    @value.setter
    def value(self, bpm):
        self._cancion.tempo = float(round(bpm))


def _parametro(objetivo, buscar_pista, retornos, cancion=None):
    if objetivo.get("song") == "tempo":
        return _Tempo(cancion, *objetivo.get("bpm", [60, 160])) if cancion is not None else None
    if "return" in objetivo:
        pista = _por_nombre(retornos, objetivo["return"])
    else:
        pista = buscar_pista(objetivo["track"])
    if pista is None:
        return None
    if "send" in objetivo:
        envios = pista.mixer_device.sends
        return envios[objetivo["send"]] if objetivo["send"] < len(envios) else None
    dispositivo = _por_nombre(pista.devices, objetivo["device"])
    if dispositivo is None:
        return None
    return _por_nombre(dispositivo.parameters, objetivo["param"])


def resolver(perfil, buscar_pista, retornos, cancion=None):
    """Lista de 8 listas [(parametro, lo, hi)]; lo que no existe en el set se omite."""
    mapa = []
    for perilla in (perfil.get("knobs") or [])[:len(KNOB_CCS)]:
        destinos = []
        for objetivo in perilla.get("targets", []):
            try:                                     # un objetivo mal escrito se salta sin apagar las demás perillas
                parametro = _parametro(objetivo, buscar_pista, retornos, cancion)
                lo, hi = objetivo.get("range", [0.0, 1.0])
            except (KeyError, TypeError, ValueError, IndexError):
                continue
            if parametro is not None:
                destinos.append((parametro, lo, hi))
        mapa.append(destinos)
    return mapa + [[] for _ in range(len(KNOB_CCS) - len(mapa))]


def valor(parametro, lo, hi, cc):
    """CC 0..127 -> valor del parametro dentro de [lo, hi] de su rango."""
    fraccion = lo + (hi - lo) * max(0, min(127, cc)) / 127.0
    return parametro.min + (parametro.max - parametro.min) * fraccion


def aplicar(destinos, cc):
    for parametro, lo, hi in destinos:
        if getattr(parametro, "is_enabled", True):
            parametro.value = valor(parametro, lo, hi, cc)
