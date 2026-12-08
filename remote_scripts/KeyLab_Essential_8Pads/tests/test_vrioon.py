"""Pruebas del perfil Vrioon (set Sakamoto / Alva Noto): seleccion de patrones por set,
pulso con el boton Tap, colores por seccion, ajustes de dispositivos y efectos por seccion.
Uso: python3 -I -m unittest test_vrioon   (desde la carpeta tests)"""
import json
import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(__file__))
import test_keylab_deferral as base  # noqa: E402

SCRIPT_DIR = base.SCRIPT_DIR


class FakeParam:
    def __init__(self, name, value, low=0.0, high=1.0):
        self.name, self.value, self.min, self.max = name, value, low, high


class FakeDevice:
    def __init__(self, name, params):
        self.name = name
        self.parameters = params


class FakeMixer:
    def __init__(self):
        self.sends = [FakeParam("A", 0.0), FakeParam("B", 0.0)]
        self.volume = FakeParam("Volume", 0.85)


def add_mixer(track):
    track.mixer_device = FakeMixer()
    track.devices = []
    return track


class VrioonTest(base.PadDeferralTest):
    """Hereda el montaje, pero con las pistas del set Vrioon."""

    @classmethod
    def setUpClass(cls):
        cls.mod = base.load_script()
        import shutil, tempfile
        cls.carpeta = tempfile.mkdtemp()
        shutil.copy(base.FIXTURE_VRIOON, os.path.join(cls.carpeta, "patterns_vrioon.json"))
        shutil.copy(os.path.join(os.path.dirname(base.FIXTURE_VRIOON), "patterns.json"), os.path.join(cls.carpeta, "patterns.json"))
        cls.mod.__file__ = os.path.join(cls.carpeta, "__init__.py")     # el script lee sus perfiles de su carpeta
        with open(base.FIXTURE_VRIOON) as source:
            cls.patterns = json.load(source)

    def setUp(self):
        base.STATE["in_notification"] = False
        self._real_time = self.mod.time
        ticks = iter(range(1000, 10 ** 6))
        self.mod.time = types.SimpleNamespace(monotonic=lambda: float(next(ticks)))
        names = list(self.patterns["tracks"]) + [self.patterns["piano_track"], self.patterns["guitar_track"]]
        self.song = base.FakeSong(names)
        for track in self.song.tracks:
            add_mixer(track)
        self.song.return_tracks = [add_mixer(base.FakeTrack("A Reverb")), add_mixer(base.FakeTrack("B Delay"))]
        self.script = self.mod.KeyLab_Essential_8Pads(types.SimpleNamespace(song_obj=self.song))

    # Los tests heredados de la clase base no aplican a este perfil: se omiten aqui, ya corren con patterns.json.
    for _name in [n for n in dir(base.PadDeferralTest) if n.startswith("test_")]:
        locals()[_name] = None
    del _name

    def button(self, cc):
        return [b for b, _ in self.script._controls_callbacks if b.identifier == cc][0]

    def test_profile_is_chosen_by_the_tracks_of_the_set(self):
        self.assertTrue(self.script._matching_set())
        self.assertEqual(self.script._patterns["tempo"], 60)

    def test_old_set_keeps_its_own_patterns(self):
        old = base.FakeSong(["PADS - Cellos", "PADS - Viento", "PADS - Arpa", "PADS - Campanas", "PIANO - Teclas", "Guitarra"])
        script = self.mod.KeyLab_Essential_8Pads(types.SimpleNamespace(song_obj=old))
        self.assertTrue(script._matching_set())
        self.assertEqual(script._patterns["tempo"], 66)

    def test_renamed_piano_and_the_pads_lab_names_bind_the_set(self):
        # Regresion 2026-11-24: una copia renombro el piano y los pads quedaron mudos y en blanco porque el set no se reconocia.
        # Con el diseño de pads-lab las pistas de pads tienen nombre propio y el piano se encuentra por su alias.
        names = ["PIANO - Sakamoto Intimo", "PAD 1 - Eno", "GUITARRA - Scarlett Entrada 1",
                 "PADS 5-8 - Glitch", "PULSO", "PAD 4 - Eno", "PAD 2 - Eno", "PAD 3 - Eno"]
        song = base.FakeSong(names)
        for track in song.tracks:
            add_mixer(track)
        song.return_tracks = [add_mixer(base.FakeTrack("A Reverb")), add_mixer(base.FakeTrack("B Delay"))]
        script = self.mod.KeyLab_Essential_8Pads(types.SimpleNamespace(song_obj=song))
        self.assertTrue(script._matching_set())
        self.assertEqual(script._patterns["tempo"], 60)
        self.assertEqual(script._track("PIANO - Intimo").name, "PIANO - Sakamoto Intimo")

    def test_the_names_before_pads_lab_do_not_bind_the_new_profile(self):
        # Un set con las pistas viejas (Cello, Halo, Piano preparado...) no debe enlazarse con un perfil que no es suyo.
        names = ["PIANO - Sakamoto Intimo", "PIANO - Preparado", "GUITARRA - Scarlett Entrada 1",
                 "NOTO - Clic y ruido", "PULSO", "NOTO - Seno y sub (Constante)",
                 "PAD - Eno Dron (Cello / Cuerdas)", "PAD - Eno Shimmer (Halo)"]
        song = base.FakeSong(names)
        script = self.mod.KeyLab_Essential_8Pads(types.SimpleNamespace(song_obj=song))
        self.assertFalse(script._matching_set())
    def test_unknown_set_matches_nothing(self):
        other = base.FakeSong(["Audio 1", "MIDI 2"])
        script = self.mod.KeyLab_Essential_8Pads(types.SimpleNamespace(song_obj=other))
        self.assertFalse(script._matching_set())

    def test_tap_button_toggles_the_pulse_and_builds_its_clip(self):
        self.button(23).press()
        base.run_scheduled(self.script)
        self.assertTrue(self.script._pad_states[8])
        track = [t for t in self.song.tracks if t.name == "PULSO"][0]
        self.assertTrue(track.clip_slots[0].clip.is_playing)
        self.assertEqual(len(track.clip_slots[0].clip.notes), 64)
        self.button(23).press()
        base.run_scheduled(self.script)
        self.assertFalse(self.script._pad_states[8])
        self.assertGreaterEqual(track.stopped, 1)

    def test_changing_section_keeps_the_pulse_and_applies_the_recipe(self):
        self.button(23).press()
        base.run_scheduled(self.script)
        self.song.view.selected_scene = self.song.scenes[3]
        base.run_scheduled(self.script)
        self.assertTrue(self.script._pad_states[8])
        recipe = self.patterns["sections"][3]["recipe"]
        self.assertEqual(self.script._pad_states[:8], [i in recipe for i in range(8)])

    def test_pad_colors_follow_the_section(self):
        self.script._current_section = 0
        first = [self.script._pad_color(i, True) for i in range(8)]
        self.script._current_section = 3
        fourth = [self.script._pad_color(i, True) for i in range(8)]
        self.assertNotEqual(first, fourth)
        for i in range(8):
            for section in range(6):
                self.script._current_section = section
                on, off = self.script._pad_color(i, True), self.script._pad_color(i, False)
                self.assertTrue(all(0 <= v <= 127 for v in on + off))
                self.assertLess(max(off), max(on))

    def test_device_setup_sets_factory_values_once(self):
        # El mecanismo sigue vigente aunque este perfil ya no traiga ajustes: se prueba con una entrada de ejemplo.
        self.script._matching_set()
        entry = {"track": "PIANO - Intimo", "device": "Pitch", "marker": ["Lowest", 0], "set": {"Lowest": 41, "Range": 50}}
        self.script._patterns = dict(self.script._patterns, device_setup=[entry])
        track = self.script._track("PIANO - Intimo")
        pitch = FakeDevice("Pitch", [FakeParam("Lowest", 0, 0, 127), FakeParam("Range", 127, 0, 127)])
        track.devices = [pitch]
        self.script._apply_device_setup()
        self.assertEqual((pitch.parameters[0].value, pitch.parameters[1].value), (41, 50))
        pitch.parameters[0].value = 55   # ajuste manual del usuario: no se pisa
        self.script._apply_device_setup()
        self.assertEqual(pitch.parameters[0].value, 55)

    def test_the_profile_leaves_the_whole_keyboard_to_the_piano(self):
        # Cello y Halo dejaron de ser teclas (ahora son los pads 2 y 3): no hay zonas ni ajustes de Pitch en el perfil.
        self.assertEqual(self.patterns["key_tracks"], [])
        self.assertEqual(self.patterns["device_setup"], [])
    def test_section_fx_sets_sends_and_return_devices(self):
        reverb = FakeDevice("Reverb", [FakeParam("Decay Time", 0.5, 0.2, 10.0)])
        delay = FakeDevice("Delay", [FakeParam("Feedback", 0.1, 0.0, 0.9)])
        self.song.return_tracks[0].devices = [reverb]
        self.song.return_tracks[1].devices = [delay]
        self.script._apply_section_fx(3)
        fx = self.patterns["section_fx"]
        piano = [t for t in self.song.tracks if t.name == "PIANO - Intimo"][0]
        self.assertAlmostEqual(piano.mixer_device.sends[0].value, fx["send_a"][3])
        self.assertAlmostEqual(piano.mixer_device.sends[1].value, fx["send_b"][3])
        self.assertAlmostEqual(reverb.parameters[0].value, 0.2 + 9.8 * fx["decay"][3])
        self.assertAlmostEqual(delay.parameters[0].value, 0.9 * fx["feedback"][3])

    def test_selftest_presses_each_pad_the_real_way_and_reports_latency(self):
        for track in self.song.tracks:
            track.output_meter_left = track.output_meter_right = 0.25
        self.song.stop_all_clips = lambda quantized=True: None
        self.script._matching_set()
        self.script._bound_set, self.script._bound_patterns = True, self.script._patterns   # sin reenlazar el set
        self.script._selftest = {"n": -1, "window": 10, "pads": {}}
        for _ in range(9 * 10 + 2):
            self.script.update_display()
            base.run_scheduled(self.script)
        self.assertIsNone(self.script._selftest)
        lines = [line for line in self.script.logs if "SELFTEST PAD" in line]
        self.assertEqual(len(lines), 9)
        self.assertTrue(all("latencia" in line and "ms" in line for line in lines), lines)
        self.assertFalse(any(self.script._pad_states))

    def test_pad_press_restarts_its_clip_even_when_another_pad_is_already_playing(self):
        self.script._pad_callbacks[0][0].press()          # pad 1
        base.run_scheduled(self.script)
        track = self.song.tracks[self.patterns["parts"][0]["group"]]
        clip = track.clip_slots[0].clip
        self.assertFalse(clip.legato, "debe arrancar desde el inicio, no en fase")
        slot = track.clip_slots[0]
        slot.fired = False
        self.script._pad_callbacks[0][0].press()          # lo apaga: no queda ningun pad en el grupo
        base.run_scheduled(self.script)
        self.script._pad_callbacks[0][0].press()          # lo vuelve a encender con el clip aun sonando
        slot.clip.is_playing = True
        base.run_scheduled(self.script)
        self.assertTrue(slot.fired, "se relanza aunque el clip ya estuviera sonando")

    def test_launch_quantization_none_is_picked_from_the_enum(self):
        enum = types.SimpleNamespace(q_no_q=0, q_bar=4, q_8th=9)
        self.assertEqual(self.mod.pick_no_quantization(enum), 0)
        self.assertIsNone(self.mod.pick_no_quantization(types.SimpleNamespace(q_bar=4)))
        self.assertEqual(self.patterns["quantization"], "none")

    def test_every_pad_has_a_note_at_the_start_of_its_clip(self):
        # Con arranque inmediato, cada pad debe sonar al primer instante: nota en el tiempo 0 de cada seccion.
        for part in self.patterns["parts"]:
            for scene in part["scenes"]:
                self.assertTrue(any(start < 0.01 for _, start, *_ in scene), part["name"])

    def test_every_part_fits_its_section(self):
        for part in self.patterns["parts"]:
            self.assertEqual(len(part["scenes"]), len(self.patterns["sections"]))
            for si, scene in enumerate(part["scenes"]):
                self.assertTrue(scene, part["name"])
                largo = self.mod.clip_length_for(self.patterns, part["group"], si)
                for pitch, start, dur, vel, _ in scene:
                    self.assertLessEqual(start + dur, largo + 1e-9, "%s se sale de su clip de %s pulsos" % (part["name"], largo))
                    self.assertTrue(1 <= vel <= 127)



if __name__ == "__main__":
    unittest.main()
