"""API de los pads con cualquier sonido y de los faders (2026-12-08). Live y el perfil real nunca se tocan."""
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "app"))
sys.path.insert(0, os.path.join(AQUI, "..", "live"))
import servidor  # noqa: E402


def live_falso(pistas, master=0.8):
    llamadas = []

    def cmd(nombre, **kw):
        llamadas.append((nombre, kw))
        if nombre == "get_session_info":
            return {"track_count": len(pistas), "master_track": {"volume": master}}
        if nombre == "get_track_info":
            nombre_pista, volumen = pistas[kw["track_index"]]
            return {"name": nombre_pista, "volume": volumen}
        raise AssertionError(nombre)
    cmd.llamadas = llamadas
    return cmd


class FadersTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.perfil = os.path.join(self.dir.name, "patterns_vrioon.json")
        with open(self.perfil, "w") as f:
            json.dump({"fader_tracks": ["PIANO", "PADS", "Ya no existe", "Master"], "track_aliases": {"PIANO": ["Piano viejo"]}}, f)

    def tearDown(self):
        self.dir.cleanup()

    def test_nueve_faders_con_su_pista_y_volumen_real_y_el_noveno_es_el_general(self):
        with patch.object(servidor, "PERFIL", self.perfil), \
                patch.object(servidor.puente, "cmd", side_effect=live_falso([("Piano viejo", 0.5), ("PADS", 0.7)])):
            r = servidor.faders_live()
        f = r["faders"]
        self.assertEqual(len(f), 9)
        self.assertEqual((f[0]["pista"], f[0]["valor"], f[0]["ok"]), ("PIANO", 0.5, True))       # por el alias
        self.assertEqual(f[1]["valor"], 0.7)
        self.assertEqual((f[2]["ok"], f[2]["valor"]), (False, None))                             # no se inventa
        self.assertEqual((f[3]["pista"], f[3]["ok"]), ("Master", False))   # el fader físico 4 no mueve el Master
        self.assertEqual((f[4]["pista"], f[4]["ok"]), (None, False))
        self.assertTrue(f[8]["fijo"])
        self.assertEqual(f[8]["valor"], 0.8)
        self.assertEqual(r["pistas"], ["Piano viejo", "PADS"])

    def test_asignar_un_fader_escribe_el_perfil_con_respaldo(self):
        with patch.object(servidor, "PERFIL", self.perfil), \
                patch.object(servidor.puente, "cmd", side_effect=live_falso([("GUITARRA", 0.5)])):
            servidor.asignar_fader(5, "GUITARRA")
        with open(self.perfil) as f:
            self.assertEqual(json.load(f)["fader_tracks"], ["PIANO", "PADS", "Ya no existe", "Master", None, "GUITARRA", None, None])
        self.assertEqual(len([n for n in os.listdir(self.dir.name) if ".bak-" in n]), 1)

    def test_asignar_rechaza_una_pista_que_no_esta_y_un_fader_fuera_de_rango(self):
        with patch.object(servidor, "PERFIL", self.perfil), \
                patch.object(servidor.puente, "cmd", side_effect=live_falso([("GUITARRA", 0.5)])):
            with self.assertRaises(ValueError):
                servidor.asignar_fader(0, "Inventada")
            with self.assertRaises(ValueError):
                servidor.asignar_fader(8, "GUITARRA")
        with open(self.perfil) as f:
            self.assertEqual(json.load(f)["fader_tracks"][0], "PIANO")

    def test_el_fader_9_mueve_el_volumen_general(self):
        movidos = []

        def cmd(nombre, **kw):
            if nombre == "set_master_volume":
                movidos.append(kw["volume"])
                return {}
            return {"master_track": {"volume": movidos[-1] if movidos else 0.5}, "track_count": 0}
        with patch.object(servidor, "PERFIL", self.perfil), patch.object(servidor.puente, "cmd", side_effect=cmd):
            r = servidor.mover_control_live("fader", 8, 0.3)
        self.assertEqual((movidos, r["valor"]), ([0.3], 0.3))

    def test_mover_una_perilla_ya_no_existe(self):
        with self.assertRaises(ValueError):
            servidor.mover_control_live("knob", 0, 0.5)


class PadsLibresApiTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        d = self.dir.name
        self.wav = os.path.join(d, "lluvia.wav")
        with open(self.wav, "wb") as f:
            f.write(b"RIFF....WAVE")
        self.sonidos = [{"id": "s%d" % i, "nombre": "s%d" % i, "categoria": "Fondos", "modo": "bucle",
                         "ruta": self.wav, "fuente": "x"} for i in range(8)]
        self.guardado = os.path.join(d, "pads_libres.json")

    def tearDown(self):
        self.dir.cleanup()

    def parches(self):
        return (patch.object(servidor.pads_libres, "biblioteca", return_value=self.sonidos),
                patch.object(servidor.pads_libres, "ELECCION", self.guardado))

    def test_la_biblioteca_no_muestra_rutas_y_sin_guardado_propone_8_pads(self):
        a, b = self.parches()
        with a, b:
            r = servidor.biblioteca_pads()
        self.assertEqual(len(r["eleccion"]), 8)
        self.assertNotIn("ruta", r["sonidos"][0])

    def test_escuchar_solo_entrega_sonidos_de_la_biblioteca(self):
        a, b = self.parches()
        with a, b:
            cuerpo, tipo = servidor.sonido_para_escuchar("s0")
            self.assertEqual((cuerpo, tipo), (b"RIFF....WAVE", "audio/wav"))
            with self.assertRaises(ValueError):
                servidor.sonido_para_escuchar("../../etc/passwd")


if __name__ == "__main__":
    unittest.main()
