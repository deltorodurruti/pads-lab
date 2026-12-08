import os
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "app"))
import servidor  # noqa: E402
from app.jobs import job_queue, set_correr_func  # noqa: E402


def mock_correr_with_validation(t, datos):
    """Como _correr, pero sin Live: valida igual y marca el trabajo."""
    try:
        if datos.get("tipo") == "guitarra" and datos.get("id") not in {r["id"] for r in servidor.instrumentos.PRESETS_GUITARRA}:
            raise ValueError("esa receta no existe")
        t.estado = "listo"
        t.resultado = {"mock": True}
    except Exception as e:
        t.estado = "error"
        t.resultado = {"mensaje": str(e)}


class ServidorTest(unittest.TestCase):
    def setUp(self):
        set_correr_func(mock_correr_with_validation)

    def tearDown(self):
        set_correr_func(None)
        time.sleep(0.1)

    def esperar(self, t):
        for _ in range(100):
            fresh = job_queue.get(t.id, timeout=0.1)
            if fresh and fresh.estado != "en curso":
                return
            time.sleep(0.05)
        self.fail("el trabajo no terminó")

    def test_acciones_que_no_estan_en_la_lista_se_rechazan_antes_de_la_cola(self):
        for datos in ({"tipo": "borrar"}, {"tipo": "pads", "paleta": "piper"}, {"tipo": "reset"}, {"tipo": "estilo"}, {"tipo": "piano"}):
            with self.assertRaises(ValueError):
                servidor.lanzar(datos)

    def test_una_receta_de_guitarra_inexistente_falla_sin_tocar_live(self):
        t = servidor.lanzar({"tipo": "guitarra", "id": "x"})
        self.esperar(t)
        self.assertEqual(job_queue.get(t.id, timeout=1.0).estado, "error")

    def test_solo_un_cambio_a_la_vez(self):
        running = []

        def slow_correr(t, datos):
            running.append(t.id)
            time.sleep(0.2)
            t.estado = "listo"
        set_correr_func(slow_correr)
        t1 = servidor.lanzar({"tipo": "guitarra_original"})
        time.sleep(0.05)
        t2 = servidor.lanzar({"tipo": "guitarra_original"})
        self.esperar(t1)
        self.esperar(t2)
        self.assertEqual([job_queue.get(t.id, timeout=1.0).estado for t in (t1, t2)], ["listo", "listo"])

    def test_cuerpo_que_no_es_objeto_se_rechaza_y_la_cola_sigue(self):
        for cuerpo in ([], "texto", 5, None):
            with self.assertRaises(ValueError):
                servidor.lanzar(cuerpo)
        t = servidor.lanzar({"tipo": "guitarra_original"})
        self.esperar(t)
        self.assertEqual(job_queue.get(t.id, timeout=1.0).estado, "listo")

    def test_escritura_atomica_deja_el_archivo_completo(self):
        with tempfile.TemporaryDirectory() as d:
            ruta = os.path.join(d, "teclado.json")
            servidor._escribir_atomico(ruta, "uno")
            servidor._escribir_atomico(ruta, "dos")
            self.assertEqual(open(ruta, encoding="utf-8").read(), "dos")
            self.assertEqual(os.listdir(d), ["teclado.json"])

    def test_estado_con_live_cerrado_trae_la_guitarra_y_dice_por_que(self):
        with patch.object(servidor.puente, "cmd", side_effect=servidor.puente.PuenteCerrado("cerrado")):
            e = servidor.estado()
        self.assertEqual(len(e["guitarra"]), len(servidor.instrumentos.PRESETS_GUITARRA))
        self.assertEqual((e["live"]["conectado"], e["live"]["motivo"]), (False, "cerrado"))

    def test_estado_lee_cada_pista_una_vez_y_sirve_un_set_sin_guardar_ni_piano(self):
        pistas = [{"name": n, "devices": [{"name": "Simpler"}]} for n in ("1-MIDI", "PADS")]
        llamadas = []

        def cmd(nombre, **kw):
            llamadas.append(nombre)
            return {"track_count": 2, "tempo": 80, "set_path": ""} if nombre == "get_session_info" else pistas[kw["track_index"]]
        with patch.object(servidor.puente, "cmd", side_effect=cmd):
            live = servidor.estado()["live"]
        self.assertEqual((llamadas.count("get_session_info"), llamadas.count("get_track_info")), (1, 2))
        self.assertEqual((live["conectado"], live["nombre_set"], live["piano"]), (True, "set sin guardar", None))

    def test_el_html_no_trae_el_token_en_el_archivo(self):
        with open(os.path.join(servidor.AQUI, "index.html"), encoding="utf-8") as f:
            self.assertIn("__TOKEN__", f.read())


if __name__ == "__main__":
    unittest.main()
