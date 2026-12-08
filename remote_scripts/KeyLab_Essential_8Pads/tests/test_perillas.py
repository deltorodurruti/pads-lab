"""Perillas 1-8 (CC 96-103): antes el script no las conectaba y no movian nada."""
import importlib.util
import json
import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(__file__))
import test_keylab_deferral as base  # noqa: E402

SCRIPT_DIR = base.SCRIPT_DIR
spec = importlib.util.spec_from_file_location("perillas", os.path.join(SCRIPT_DIR, "perillas.py"))
perillas = importlib.util.module_from_spec(spec)
spec.loader.exec_module(perillas)


class Param:
    def __init__(self, name, lo=0.0, hi=1.0):
        self.name, self.min, self.max, self._value, self.is_enabled = name, lo, hi, lo, True

    @property
    def value(self):
        return self._value

    @value.setter
    def value(self, v):
        base.guard()   # Live no deja cambiar parametros dentro de la notificacion MIDI
        self._value = v


def dev(name, *params):
    return types.SimpleNamespace(name=name, parameters=list(params))


def track(name, devices=(), sends=2):
    mixer = types.SimpleNamespace(sends=[Param("Send %d" % i) for i in range(sends)])
    return types.SimpleNamespace(name=name, devices=list(devices), mixer_device=mixer)


class ResolverTest(unittest.TestCase):
    def setUp(self):
        self.glitch = track("G", [dev("Fracture", Param("Dry/Wet"))])
        self.pad = track("P")
        self.ret = track("A-Reverb", [dev("Reverb", Param("Decay Time", 200.0, 60000.0))])
        tracks = {"G": self.glitch, "P": self.pad}
        perfil = {"knobs": [
            {"targets": [{"track": "P", "send": 0, "range": [0, 0.8]},
                         {"track": "NO EXISTE", "send": 0}]},
            {"targets": [{"track": "G", "device": "Fracture", "param": "Dry/Wet"}]},
            {"targets": [{"return": "A-Reverb", "device": "Reverb", "param": "Decay Time",
                          "range": [0.5, 1.0]}]},
            {"targets": [{"track": "G", "device": "Fracture", "param": "Falta"}]},
        ]}
        self.mapa = perillas.resolver(perfil, tracks.get, [self.ret])

    def test_ocho_perillas_y_lo_inexistente_se_omite(self):
        self.assertEqual([len(m) for m in self.mapa], [1, 1, 1, 0, 0, 0, 0, 0])

    def test_rango_parcial_y_extremos(self):
        perillas.aplicar(self.mapa[0], 127)
        self.assertAlmostEqual(self.pad.mixer_device.sends[0].value, 0.8)
        perillas.aplicar(self.mapa[2], 0)
        self.assertAlmostEqual(self.ret.devices[0].parameters[0].value, 200.0 + 59800.0 * 0.5)
        perillas.aplicar(self.mapa[1], 200)   # fuera de rango se recorta
        self.assertEqual(self.glitch.devices[0].parameters[0].value, 1.0)

    def test_perfil_sin_perillas(self):
        self.assertEqual(perillas.resolver({}, {}.get, []), [[] for _ in range(8)])

    def test_perilla_de_velocidad_mueve_el_tempo_en_bpm_enteros(self):
        cancion = types.SimpleNamespace(tempo=90.0)
        mapa = perillas.resolver({"knobs": [{"targets": [{"song": "tempo", "bpm": [60, 160]}]}]}, {}.get, [], cancion)
        for cc, bpm in ((0, 60), (127, 160), (64, 110)):
            perillas.aplicar(mapa[0], cc)
            self.assertEqual(cancion.tempo, bpm)

    def test_un_objetivo_mal_escrito_no_apaga_las_demas_perillas(self):
        cancion = types.SimpleNamespace(tempo=90.0)
        mapa = perillas.resolver({"knobs": [{"targets": [{"song": "tempo", "bpm": [60]}]},
                                            {"targets": [{"song": "tempo", "bpm": [60, 160]}]}]}, {}.get, [], cancion)
        self.assertEqual([len(m) for m in mapa[:2]], [0, 1])

    def test_sin_cancion_la_perilla_de_velocidad_se_omite(self):
        mapa = perillas.resolver({"knobs": [{"targets": [{"song": "tempo", "bpm": [60, 160]}]}]}, {}.get, [])
        self.assertEqual(mapa[0], [])


class ScriptKnobTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = base.load_script()

    def setUp(self):
        base.STATE["in_notification"] = False
        with open(os.path.join(os.path.dirname(base.FIXTURE_VRIOON), "patterns.json")) as source:
            names = list(json.load(source)["tracks"]) + ["Piano - TOCAR", "Guitarra"]
        self.script = self.mod.KeyLab_Essential_8Pads(types.SimpleNamespace(song_obj=base.FakeSong(names)))

    def test_las_ocho_perillas_escuchan_cc_96_a_103(self):
        ccs = [knob.identifier for knob, _ in self.script._knob_callbacks]
        self.assertEqual(ccs, list(range(96, 104)))

    def test_mover_perilla_cambia_el_parametro_diferido(self):
        p = Param("Dry/Wet")
        self.script._knob_targets[4] = [(p, 0.0, 1.0)]
        knob = self.script._knob_callbacks[4][0]
        knob.press(64)   # dentro de la notificacion: si no se difiere, guard() revienta
        base.run_scheduled(self.script)
        self.assertAlmostEqual(p.value, 64 / 127.0)

    def test_el_script_conecta_la_perilla_de_velocidad_a_la_cancion(self):
        self.script.song().tempo = 90.0
        self.script._patterns["knobs"] = [{"targets": [{"song": "tempo", "bpm": [60, 160]}]}]
        self.script._bind_knobs()
        knob = self.script._knob_callbacks[0][0]
        knob.press(127)
        base.run_scheduled(self.script)
        self.assertEqual(self.script.song().tempo, 160)

    def test_perilla_sin_destino_no_hace_nada(self):
        self.script._knob_callbacks[0][0].press(100)
        self.assertEqual(self.script.scheduled, [])


if __name__ == "__main__":
    unittest.main()
