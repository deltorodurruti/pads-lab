#!/usr/bin/env python3
"""Pads Lab: una página local que configura Live (pads, teclado, guitarra, faders) para tocar con el KeyLab.

Uso:  python3 app/servidor.py            (abre el navegador en http://127.0.0.1:8795)
Solo escucha en 127.0.0.1, exige un token que solo conoce la página que sirve, y solo ejecuta acciones de una lista fija
(ACCIONES). No necesita Claude: habla con Live por el script AbletonMCP (puerto 9877).
"""
import contextlib
import json
import math
import os
import secrets
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.abspath(os.path.join(AQUI, ".."))
sys.path.insert(0, RAIZ)
from app.jobs import job_queue, set_correr_func  # noqa: E402

sys.path.insert(0, os.path.join(RAIZ, "live"))
sys.path.insert(0, os.path.join(RAIZ, "sonidos"))
import instrumentos  # noqa: E402
import instrumentos_live  # noqa: E402
import pads_libres  # noqa: E402
import puente  # noqa: E402
import teclado_partes  # noqa: E402

PUERTO = 8795
TOKEN = secrets.token_urlsafe(24)
PERFIL = pads_libres.PERFIL
ESCUCHAS = os.path.join(RAIZ, "audio", "previews", "pads")
TIPOS_AUDIO = {".wav": "audio/wav", ".flac": "audio/flac", ".mp3": "audio/mpeg", ".ogg": "audio/ogg"}


def biblioteca_pads():
    """Los sonidos que puede tocar un pad y la elección guardada (o una para empezar)."""
    sonidos = pads_libres.biblioteca()
    try:
        with open(pads_libres.ELECCION, encoding="utf-8") as f:
            eleccion = json.load(f)
        pads_libres.resolver(eleccion, sonidos)
    except (OSError, ValueError):                       # sin guardar, JSON roto o un sonido que ya no está
        eleccion = pads_libres.por_omision(sonidos)
    return {"categorias": list(pads_libres.CATEGORIAS), "eleccion": eleccion, "estilos": pads_libres.estilos(sonidos),
            "sonidos": [{k: v for k, v in x.items() if k != "ruta"} for x in sonidos]}


def sonido_para_escuchar(id_):
    """(bytes, tipo) de un sonido de la biblioteca. Los AIFF se pasan a WAV una vez (el navegador no los toca)."""
    sonido = next((x for x in pads_libres.biblioteca() if x["id"] == id_), None)
    if sonido is None:
        raise ValueError("sonido desconocido")
    ruta = sonido["ruta"]
    ext = os.path.splitext(ruta)[1].lower()
    if ext not in TIPOS_AUDIO:
        os.makedirs(ESCUCHAS, exist_ok=True)
        destino = os.path.join(ESCUCHAS, id_ + ".wav")
        if not os.path.exists(destino):
            import subprocess
            subprocess.run(["afconvert", "-f", "WAVE", "-d", "LEI16", ruta, destino], check=True, capture_output=True, timeout=60)
        ruta, ext = destino, ".wav"
    with open(ruta, "rb") as f:
        return f.read(), TIPOS_AUDIO[ext]


def faders_live():
    """Los 8 faders del KeyLab (pista y volumen leídos de Live) y el noveno, que siempre es el volumen general."""
    with open(PERFIL, encoding="utf-8") as f:
        perfil = json.load(f)
    nombres = list(perfil.get("fader_tracks") or [])[:8]
    nombres += [None] * (8 - len(nombres))
    sesion, pistas, indices = _pistas_live(perfil)
    volumen = {nombre: pistas[i].get("volume") for nombre, i in indices.items()}
    # Los faders 1 a 8 solo pueden mover pistas (el script del KeyLab no enlaza el Master ahí: para eso está el 9)
    faders = [{"indice": i, "pista": n, "valor": volumen.get(n), "ok": n in volumen} for i, n in enumerate(nombres)]
    faders.append({"indice": 8, "pista": "Master", "valor": sesion["master_track"]["volume"], "ok": True, "fijo": True})
    return {"faders": faders, "pistas": [p["name"] for p in pistas]}


def asignar_fader(indice, pista):
    """Cambia qué pista mueve un fader (1 a 8). El teclado relee el perfil solo, sin reiniciar Live."""
    if type(indice) is not int or not 0 <= indice < 8:
        raise ValueError("fader inválido")
    nombres = [puente.cmd("get_track_info", track_index=i)["name"] for i in range(puente.cmd("get_session_info")["track_count"])]
    if pista is not None and pista not in nombres:
        raise ValueError("esa pista no está en el set")
    with open(PERFIL, encoding="utf-8") as f:
        perfil = json.load(f)
    lista = list(perfil.get("fader_tracks") or [])
    lista += [None] * (8 - len(lista))
    lista[indice] = pista
    perfil["fader_tracks"] = lista[:8]
    pads_libres.escribir_perfil(perfil, PERFIL, respaldo="faders")
    return {"indice": indice, "pista": pista}


def _correr_pads_libres(t, datos):
    pads = datos.get("pads")
    pads_libres.resolver(pads)                          # valida antes de tocar Live
    t.resultado = pads_libres.aplicar(pads, log=t.log, tempo=datos.get("tempo"), tono=datos.get("tono"))
    t.log("Listo: aprieta los pads del KeyLab. Cada pad prende o apaga su sonido.")
TECLADO_JSON = os.path.join(AQUI, "data", "teclado.json")
CATALOGO_JSON = os.path.join(AQUI, "data", "instrumentos.json")
MODULOS_JS = ("app.js", "sonidos.js", "teclado-ui.js", "pads-libres.js", "mezcla.js", "guitarra.js")


class LiveOcupado(RuntimeError):
    pass


@contextlib.contextmanager
def live_libre(espera=3.0):
    """Toma Live para una acción corta (tocar, mover un control). Si un trabajo de la cola lo está usando, avisa."""
    if not job_queue.live_lock.acquire(timeout=espera):
        t = job_queue.en_curso
        raise LiveOcupado("Live está ocupado con «%s». Prueba cuando termine." % (t.descripcion if t else "otro cambio"))
    try:
        yield
    finally:
        job_queue.live_lock.release()


def _pistas_live(perfil):
    """(sesión, pistas, {nombre o alias: índice}) leídos de Live una vez."""
    sesion = puente.cmd("get_session_info")
    pistas = [puente.cmd("get_track_info", track_index=i) for i in range(sesion["track_count"])]
    indices = {p["name"]: i for i, p in enumerate(pistas)}
    for alias, nombres in perfil.get("track_aliases", {}).items():
        otro = next((n for n in nombres if n in indices), None)
        if otro is not None and alias not in indices:
            indices[alias] = indices[otro]
    return sesion, pistas, indices


def mover_control_live(tipo, indice, fraccion):
    """Mueve el volumen de un fader (0 a 7 según el perfil; 8 = volumen general) y devuelve lo que Live confirma."""
    if tipo != "fader" or type(indice) is not int or not 0 <= indice <= 8:
        raise ValueError("control inválido")
    if type(fraccion) not in (int, float) or not math.isfinite(fraccion) or not 0 <= fraccion <= 1:
        raise ValueError("valor fuera de rango")
    with open(PERFIL, encoding="utf-8") as f:
        perfil = json.load(f)
    nombres = list(perfil.get("fader_tracks", [])) + [None] * 8
    nombre = "Master" if indice == 8 else nombres[indice]
    if not nombre:
        raise ValueError("fader libre")
    if nombre == "Master":
        puente.cmd("set_master_volume", volume=fraccion)
        return {"tipo": tipo, "indice": indice, "valor": puente.cmd("get_session_info")["master_track"]["volume"]}
    _, _, indices = _pistas_live(perfil)
    if nombre not in indices:
        raise ValueError("pista de fader no disponible: " + nombre)
    ti = indices[nombre]
    puente.cmd("set_track_volume", track_index=ti, volume=fraccion)
    return {"tipo": tipo, "indice": indice, "valor": puente.cmd("get_track_info", track_index=ti)["volume"]}


def estado():
    """Lo que la página lee: si Live responde, el set abierto y su piano, y las recetas de guitarra."""
    guitarra = [{"id": r["id"], "artista": r["artista"], "idea": r["idea"], "falta": r["falta"],
                 "cadena": [{"tipo": t, "nombre": n} for t, n in r["cadena"]]} for r in instrumentos.PRESETS_GUITARRA]
    live = {"conectado": False}
    try:
        s = puente.cmd("get_session_info", timeout=2)
        pistas = [puente.cmd("get_track_info", track_index=i) for i in range(s["track_count"])]
        piano = next((p for p in pistas if p["name"].upper().startswith("PIANO")), None)
        live = {"conectado": True, "pistas": s["track_count"], "tempo": s["tempo"],
                "nombre_set": os.path.basename(s.get("set_path") or "") or "set sin guardar",
                "piano": [piano["name"]] + [d["name"] for d in piano["devices"]] if piano else None}
    except (puente.PuenteCerrado, RuntimeError) as e:
        live["motivo"] = str(e)
    return {"guitarra": guitarra, "live": live}


def _escribir_atomico(ruta, texto):
    """Escribe a un temporal y reemplaza: un GET concurrente nunca lee el archivo a medias."""
    tmp = ruta + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(texto)
    os.replace(tmp, ruta)


def _uso_pista(nombre):
    n = (nombre or "").upper()
    if "GLITCH" in n or n.startswith("PULSO") or n == pads_libres.PISTA:
        return "pads"
    return "teclas" if n.startswith("PIANO") else "libre"


def _piano_por_defecto():
    try:
        with open(CATALOGO_JSON, encoding="utf-8") as f:
            catalogo = json.load(f)
    except (OSError, json.JSONDecodeError):
        return None
    # Solo sonidos de Ableton, nada de plugins de pago. «El alemán» = Steinway (Hamburgo), un rack nativo.
    clave = "piano_piano___steinway_b_de_cola"
    return clave if clave in catalogo else None


def _leer_teclado():
    try:
        with open(TECLADO_JSON, encoding="utf-8") as f:
            guardado = json.load(f)
    except (OSError, json.JSONDecodeError):
        return None
    return guardado if isinstance(guardado, dict) else None


def _estado_teclado_por_defecto(pistas):
    piano = next((p["nombre"] for p in pistas if p["uso"] == "teclas"), None)
    return {"modo": "una", "corte": 60, "parteA": {"pista": piano, "sonido": _piano_por_defecto()}, "parteB": None}


def partes_teclado():
    """Pistas del set, para qué se usan y el estado del teclado guardado. Sin Live responde igual, con pistas vacías."""
    pistas, live, aviso = [], False, None
    try:
        sesion = puente.cmd("get_session_info", timeout=2)
        for i in range(sesion.get("track_count", 0)):
            info = puente.cmd("get_track_info", track_index=i, timeout=2)
            pistas.append({"indice": i, "nombre": info.get("name"), "midi": bool(info.get("is_midi_track")),
                           "dispositivos": [d.get("name") for d in info.get("devices", [])], "uso": _uso_pista(info.get("name"))})
        live = True
    except (puente.PuenteCerrado, RuntimeError, OSError):
        pistas = []
    guardado = _leer_teclado()
    estado = {k: v for k, v in guardado.items() if k != "fotos"} if guardado else _estado_teclado_por_defecto(pistas)
    if live and guardado:
        nombres = {p["nombre"] for p in pistas}
        partes = [estado.get("parteA"), estado.get("parteB")]
        faltan = [p.get("pista") for p in partes if isinstance(p, dict) and p.get("pista") not in nombres]
        if faltan:
            aviso = "La pista «%s» ya no está en el set: el teclado vuelve a una parte." % "», «".join(map(str, faltan))
            parte_a = estado.get("parteA") if isinstance(estado.get("parteA"), dict) and estado["parteA"].get("pista") in nombres \
                else _estado_teclado_por_defecto(pistas)["parteA"]
            estado = {**estado, "modo": "una", "parteA": parte_a, "parteB": None}
    return {"estado": estado, "pistas": pistas, "live": live, "aviso": aviso, "puede_deshacer": bool(guardado and guardado.get("fotos"))}


def _correr_teclado(t, datos):
    estado = {k: datos.get(k) for k in ("modo", "corte", "parteA", "parteB")}
    estado["forzar"] = bool(datos.get("forzar"))
    t.log("Armando el teclado (%s)…" % estado["modo"])
    resultado = teclado_partes.aplicar(estado, log=t.log)
    del estado["forzar"]
    _escribir_atomico(TECLADO_JSON, json.dumps({**estado, "fotos": resultado.get("fotos", [])}, ensure_ascii=False, indent=2))
    t.resultado = resultado


def _correr_teclado_deshacer(t):
    guardado = _leer_teclado() or {}
    fotos = guardado.get("fotos")
    if not fotos:
        raise ValueError("no hay un cambio del teclado que deshacer")
    t.log("Volviendo el teclado a como estaba…")
    teclado_partes.deshacer(fotos, log=t.log)
    del guardado["fotos"]
    _escribir_atomico(TECLADO_JSON, json.dumps(guardado, ensure_ascii=False, indent=2))
    t.resultado = {"mensaje": "teclado restaurado"}


def _correr_guitarra(t, datos):
    if datos.get("id") not in {r["id"] for r in instrumentos.PRESETS_GUITARRA}:
        raise ValueError("esa receta no existe")
    t.log("Armando la receta «%s»: se vacía la cadena y se cargan las piezas en orden." % datos["id"])
    t.resultado = {"dispositivos": instrumentos_live.guitarra_aplicar(datos["id"])}


def _correr_guitarra_original(t, datos):
    t.log("Volviendo al tono Durutti Column con Erosion, Delay y Reverb como estaban…")
    t.resultado = {"dispositivos": instrumentos_live.guitarra_original()}


def _correr_ejercicio(t, datos):
    instrumento, semana, ejercicio = datos.get("instrumento"), datos.get("semana"), datos.get("ejercicio")
    if instrumento not in ("piano", "guitarra"):
        raise ValueError("instrumento debe ser 'piano' o 'guitarra'")
    if type(semana) is not int or type(ejercicio) is not int:
        raise ValueError("semana y ejercicio deben ser enteros")
    t.log("Creando clip MIDI: %s semana %d ejercicio %d" % (instrumento, semana, ejercicio))
    t.resultado = {"dispositivos": instrumentos_live.crear_clip_ejercicio(instrumento, semana, ejercicio)}


# tipo de trabajo -> (descripción para la cola, función). Lo que no está aquí se rechaza.
ACCIONES = {
    "pads_libres": (lambda d: "Sonidos de los pads", _correr_pads_libres),
    "guitarra": (lambda d: "Receta de guitarra %s" % d.get("id"), _correr_guitarra),
    "guitarra_original": (lambda d: "Volver a la guitarra original", _correr_guitarra_original),
    "teclado": (lambda d: "Teclado: %s" % d.get("modo"), _correr_teclado),
    "teclado_deshacer": (lambda d: "Deshacer el teclado", lambda t, d: _correr_teclado_deshacer(t)),
    "ejercicio": (lambda d: "Ejercicio en Live", _correr_ejercicio),
}


def _correr(t, datos):
    if datos.get("tipo") not in ACCIONES:
        raise ValueError("acción desconocida")
    ACCIONES[datos["tipo"]][1](t, datos)


def lanzar(datos):
    if not isinstance(datos, dict) or datos.get("tipo") not in ACCIONES:
        raise ValueError("acción desconocida")
    job_id = job_queue.enqueue({**datos, "descripcion": ACCIONES[datos["tipo"]][0](datos)})
    t = job_queue.get(job_id, timeout=1.0)
    if t is None:
        raise RuntimeError("no se pudo leer el trabajo recién puesto en cola")
    return t


class Manejador(BaseHTTPRequestHandler):
    server_version = "EstudioPads"

    def log_message(self, *a):          # silencio: la terminal solo muestra lo importante
        pass

    def _host_ok(self):
        return self.headers.get("Host", "") in ("127.0.0.1:%d" % PUERTO, "localhost:%d" % PUERTO)

    def _json(self, codigo, obj):
        cuerpo = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(cuerpo)

    def _autorizado(self):
        return self._host_ok() and secrets.compare_digest(self.headers.get("X-Token", ""), TOKEN)

    def _leer_json_cuerpo(self, max_bytes):
        try:
            largo = int(self.headers.get("Content-Length", "0") or 0)
        except ValueError:
            raise ValueError("Content-Length inválido")
        if largo <= 0 or largo > max_bytes:
            raise ValueError("cuerpo inválido")
        return json.loads(self.rfile.read(largo))

    def _bytes(self, cuerpo, tipo, cache=False, extra=()):
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        if not cache:
            self.send_header("Cache-Control", "no-store")
        for clave, valor in extra:
            self.send_header(clave, valor)
        self.end_headers()
        self.wfile.write(cuerpo)

    def _json_de_disco(self, ruta):
        try:
            with open(ruta, encoding="utf-8") as f:
                return self._json(200, json.load(f))
        except (OSError, json.JSONDecodeError) as e:
            return self._json(500, {"error": "no se pudo leer %s: %s" % (os.path.basename(ruta), e)})

    def do_GET(self):
        if not self._host_ok():
            return self._json(403, {"error": "host no permitido"})
        if self.path == "/favicon.ico":                         # sin icono: que el navegador no anote un 403
            self.send_response(204)
            self.end_headers()
            return
        if self.path in ("/", "/index.html"):
            with open(os.path.join(AQUI, "index.html"), encoding="utf-8") as f:
                cuerpo = f.read().replace("__TOKEN__", TOKEN).encode()
            return self._bytes(cuerpo, "text/html; charset=utf-8", extra=[("Content-Security-Policy",
                "default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; script-src-elem 'self' 'unsafe-inline'; "
                "connect-src 'self'; media-src 'self' blob:; img-src 'self' data:;")])
        modulo = self.path[1:]
        if modulo in MODULOS_JS and os.path.isfile(os.path.join(AQUI, modulo)):
            with open(os.path.join(AQUI, modulo), "rb") as f:
                return self._bytes(f.read(), "application/javascript; charset=utf-8")
        if not self._autorizado():
            return self._json(403, {"error": "sin token"})
        ruta = urlsplit(self.path)
        consulta = {k: v[0] for k, v in parse_qs(ruta.query).items()}
        if ruta.path == "/api/faders":
            try:
                with live_libre():
                    return self._json(200, faders_live())
            except (puente.PuenteCerrado, RuntimeError, OSError, KeyError, ValueError) as e:
                return self._json(503, {"error": "Live no responde: %s" % e})
        if ruta.path == "/api/pads/biblioteca":
            return self._json(200, biblioteca_pads())
        if ruta.path == "/api/pads/escuchar":
            try:
                cuerpo, tipo = sonido_para_escuchar(consulta.get("id", ""))
            except ValueError as e:
                return self._json(400, {"error": str(e)})
            except Exception as e:                        # afconvert falló o el archivo no se lee
                return self._json(500, {"error": "no se pudo preparar el sonido: %s" % e})
            return self._bytes(cuerpo, tipo)
        if self.path == "/api/estado":
            return self._json(200, estado())
        if self.path == "/api/teclado/partes":
            return self._json(200, partes_teclado())
        if self.path == "/api/ejercicios":
            return self._json_de_disco(os.path.join(RAIZ, "datos", "ejercicios.json"))
        if self.path == "/api/instrumentos":
            return self._json_de_disco(CATALOGO_JSON)
        if self.path.startswith("/api/trabajo/"):
            t = job_queue.get(self.path.rsplit("/", 1)[1], timeout=0.1)
            return self._json(200, t.como_json()) if t else self._json(404, {"error": "no existe"})
        self._json(404, {"error": "no existe"})

    def do_POST(self):
        if not self._autorizado():
            return self._json(403, {"error": "sin token"})
        if self.path in ("/api/faders", "/api/control"):
            try:
                datos = self._leer_json_cuerpo(4096)
                with live_libre():
                    if self.path == "/api/faders":
                        return self._json(200, asignar_fader(datos.get("indice"), datos.get("pista")))
                    return self._json(200, mover_control_live(datos.get("tipo"), datos.get("indice"), datos.get("valor")))
            except (puente.PuenteCerrado, ValueError, KeyError, OSError, RuntimeError, TypeError) as e:
                return self._json(400, {"error": str(e)})
        if self.path != "/api/trabajo":
            return self._json(404, {"error": "no existe"})
        try:
            t = lanzar(self._leer_json_cuerpo(1024 * 1024))
            self._json(202, t.como_json())
        except (ValueError, KeyError) as e:
            self._json(400, {"error": "petición inválida: %s" % e})
        except RuntimeError as e:
            self._json(409, {"error": str(e)})


def main():
    try:
        servidor = ThreadingHTTPServer(("127.0.0.1", PUERTO), Manejador)
    except OSError:
        print("El puerto %d ya está en uso: probablemente el estudio ya está abierto en http://127.0.0.1:%d" % (PUERTO, PUERTO))
        webbrowser.open("http://127.0.0.1:%d" % PUERTO)
        return 1

    set_correr_func(_correr)

    print("Estudio de pads en http://127.0.0.1:%d  (Ctrl+C para cerrarlo)" % PUERTO)
    threading.Timer(0.8, lambda: webbrowser.open("http://127.0.0.1:%d" % PUERTO)).start()
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        print("\nCerrado.")
        job_queue.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
