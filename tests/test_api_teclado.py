import io
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "app"))
import servidor  # noqa: E402

PISTAS = [
    {"name": "PIANO - Sakamoto Intimo", "is_midi_track": True, "devices": [{"name": "Pitch"}, {"name": "Piano V3"}]},
    {"name": "PAD 1 - Eno", "is_midi_track": True, "devices": []},
    {"name": "GUITARRA", "is_midi_track": False, "devices": []},
    {"name": "PADS 5-8 - Glitch", "is_midi_track": True, "devices": [{"name": "Drift"}]},
    {"name": "PULSO", "is_midi_track": True, "devices": [{"name": "Bateria - Retro"}]},
]


def live_falso(pistas=PISTAS):
    def cmd(nombre, timeout=10, **p):
        if nombre == "get_session_info":
            return {"track_count": len(pistas), "set_path": "/copia.als"}
        if nombre == "get_track_info":
            return pistas[p["track_index"]]
        raise AssertionError("comando inesperado: %s" % nombre)
    return cmd


def sin_live(nombre, timeout=10, **p):
    raise servidor.puente.PuenteCerrado("Live cerrado")


class Trabajo:
    def __init__(self):
        self.lineas, self.resultado = [], None

    def log(self, texto):
        self.lineas.append(texto)


class ApiTecladoTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.ruta = os.path.join(self.dir.name, "teclado.json")
        self.p = patch.object(servidor, "TECLADO_JSON", self.ruta)
        self.p.start()

    def tearDown(self):
        self.p.stop()
        self.dir.cleanup()

    def guardar(self, obj):
        with open(self.ruta, "w", encoding="utf-8") as f:
            json.dump(obj, f)

    def test_get_partes_marca_las_pistas_de_los_pads(self):
        with patch.object(servidor.puente, "cmd", live_falso()):
            r = servidor.partes_teclado()
        self.assertTrue(r["live"])
        uso = {p["nombre"]: p["uso"] for p in r["pistas"]}
        self.assertEqual(uso, {"PIANO - Sakamoto Intimo": "teclas", "PAD 1 - Eno": "libre", "GUITARRA": "libre",
                               "PADS 5-8 - Glitch": "pads", "PULSO": "pads"})
        self.assertEqual(r["pistas"][0], {"indice": 0, "nombre": "PIANO - Sakamoto Intimo", "midi": True,
                                          "dispositivos": ["Pitch", "Piano V3"], "uso": "teclas"})
        self.assertFalse(r["pistas"][2]["midi"])
        self.assertEqual(r["estado"]["parteA"]["pista"], "PIANO - Sakamoto Intimo")

    def test_get_partes_sin_live_devuelve_estado_por_defecto(self):
        with patch.object(servidor.puente, "cmd", sin_live):
            r = servidor.partes_teclado()
        self.assertEqual(r["pistas"], [])
        self.assertFalse(r["live"])
        self.assertEqual(r["estado"], {"modo": "una", "corte": 60,
                                       "parteA": {"pista": None, "sonido": "piano_piano___steinway_b_de_cola"}, "parteB": None})

    def test_estado_guardado_con_pista_inexistente_vuelve_a_una_parte_sin_borrar_el_archivo(self):
        guardado = {"modo": "dividir", "corte": 60, "parteA": {"pista": "PIANO - Sakamoto Intimo", "sonido": "x"},
                    "parteB": {"pista": "PAD 9 - Borrada", "sonido": "y"}}
        self.guardar(guardado)
        with patch.object(servidor.puente, "cmd", live_falso()):
            r = servidor.partes_teclado()
        self.assertEqual(r["estado"]["modo"], "una")
        self.assertIsNone(r["estado"]["parteB"])
        self.assertEqual(r["estado"]["parteA"], guardado["parteA"])
        self.assertIn("PAD 9 - Borrada", r["aviso"])
        with open(self.ruta, encoding="utf-8") as f:
            self.assertEqual(json.load(f), guardado)

    def test_el_estado_solo_se_guarda_si_aplicar_termina(self):
        datos = {"tipo": "teclado", "modo": "dividir", "corte": 60, "forzar": False,
                 "parteA": {"pista": "PIANO - Sakamoto Intimo", "sonido": "plugin_vst3_arturia_piano_v3"},
                 "parteB": {"pista": "PAD 1 - Eno", "sonido": "pad_glitch"}}
        with patch.object(servidor.puente, "cmd", live_falso()), \
                patch.object(servidor.teclado_partes, "aplicar", side_effect=RuntimeError("Live falló")):
            with self.assertRaises(RuntimeError):
                servidor._correr(Trabajo(), datos)
        self.assertFalse(os.path.exists(self.ruta))
        fotos = [{"pista": "PIANO - Sakamoto Intimo", "indice": 0, "ruta": "/f0.json"}]
        aplicar = Mock(return_value={"partes": [], "fotos": fotos})
        with patch.object(servidor.puente, "cmd", live_falso()), \
                patch.object(servidor.teclado_partes, "aplicar", aplicar):
            servidor._correr(Trabajo(), datos)
        estado = aplicar.call_args.args[0]
        self.assertNotIn("tipo", estado)
        self.assertNotIn("descripcion", estado)
        with open(self.ruta, encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"modo": "dividir", "corte": 60, "parteA": datos["parteA"],
                                            "parteB": datos["parteB"], "fotos": fotos})

    def test_deshacer_usa_las_fotos_guardadas(self):
        fotos = [{"pista": "PAD 1 - Eno", "indice": 1, "ruta": "/f1.json"}]
        self.guardar({"modo": "una", "corte": 60, "parteA": {"pista": "PAD 1 - Eno", "sonido": "x"}, "parteB": None, "fotos": fotos})
        deshacer = Mock()
        with patch.object(servidor.puente, "cmd", live_falso()), \
                patch.object(servidor.teclado_partes, "deshacer", deshacer):
            servidor._correr(Trabajo(), {"tipo": "teclado_deshacer"})
        self.assertEqual(deshacer.call_args.args[0], fotos)
        with open(self.ruta, encoding="utf-8") as f:
            self.assertNotIn("fotos", json.load(f))
        with patch.object(servidor.puente, "cmd", live_falso()):
            with self.assertRaises(ValueError):
                servidor._correr(Trabajo(), {"tipo": "teclado_deshacer"})

    def _get(self, ruta):
        h = object.__new__(servidor.Manejador)
        h.path = ruta
        h.headers = {"Host": "127.0.0.1:%d" % servidor.PUERTO}
        h.wfile = io.BytesIO()
        h.send_response, h.send_header, h.end_headers = Mock(), Mock(), Mock()
        h._json = Mock()
        h.do_GET()
        return h

    def test_se_sirven_los_modulos_js_de_la_lista_y_nada_mas(self):
        self.assertEqual(servidor.MODULOS_JS, ("app.js", "sonidos.js", "teclado-ui.js", "pads-libres.js", "mezcla.js", "guitarra.js"))
        h = self._get("/app.js")
        h.send_response.assert_called_once_with(200)
        self.assertIn(("Content-Type", "application/javascript; charset=utf-8"), [c.args for c in h.send_header.call_args_list])
        self.assertTrue(h.wfile.getvalue())
        with tempfile.TemporaryDirectory() as d:
            for nombre in ("sonidos.js", "otro.js"):
                with open(os.path.join(d, nombre), "w") as f:
                    f.write("export {};")
            with patch.object(servidor, "AQUI", d):
                h = self._get("/sonidos.js")
                h.send_response.assert_called_once_with(200)
                self.assertEqual(h.wfile.getvalue(), b"export {};")
                for ruta in ("/otro.js", "/teclado-ui.js", "/../servidor.py", "/servidor.py"):
                    h = self._get(ruta)
                    h.send_response.assert_not_called()
                    self.assertIn(h._json.call_args.args[0], (403, 404))


if __name__ == "__main__":
    unittest.main()
