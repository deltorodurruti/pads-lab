"""Pads con un sonido propio cada uno en el Drum Rack de una pista (Pads Lab, 2026-12-08).
Uso: python3 -I -m unittest test_drum_pads   (desde la carpeta tests)"""
import copy
import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(__file__))
import test_keylab_deferral as base  # noqa: E402
import test_vrioon as vrioon  # noqa: E402


class FakeRack:
    can_have_drum_pads = True

    def __init__(self):
        self.drum_pads = [types.SimpleNamespace(mute=False) for _ in range(128)]


def drum_patterns(source):
    p = copy.deepcopy(source)
    largo = 64.0
    p["tracks"] = ["PADS", "PULSO"]
    pulso = p["parts"][8] if len(p["parts"]) > 8 else \
        {"name": "PULSO - Tick", "group": 1, "scenes": [[[36, 0.0, 0.1, 100, False]] for _ in p["lengths"]]}
    p["parts"] = [{"name": "PAD %d - Sonido" % (i + 1), "group": 0, "pad_note": 36 + i,
                   "scenes": [[[36 + i, 0.0, largo, 100, False]] for _ in p["lengths"]]} for i in range(8)]
    pulso["group"] = 1
    p["parts"].append(pulso)
    p["group_lengths"] = {"0": largo}
    return p


class DrumPadsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = base.load_script()
        with open(base.FIXTURE_VRIOON) as source:
            cls.patterns = drum_patterns(__import__("json").load(source))

    def setUp(self):
        base.STATE["in_notification"] = False
        self._real_time = self.mod.time
        ticks = iter(range(1000, 10 ** 6))
        self.mod.time = types.SimpleNamespace(monotonic=lambda: float(next(ticks)))
        self.song = base.FakeSong(["PADS", "PULSO", self.patterns["piano_track"], self.patterns["guitar_track"]])
        for track in self.song.tracks:
            vrioon.add_mixer(track)
        self.rack = FakeRack()
        self.pads_track = self.song.tracks[0]
        self.pads_track.devices = [self.rack]
        self.song.return_tracks = [vrioon.add_mixer(base.FakeTrack("A Reverb"))]
        self.script = self.mod.KeyLab_Essential_8Pads(types.SimpleNamespace(song_obj=self.song))
        self.script._candidates = [self.patterns]
        self.script._patterns = self.patterns

    def tearDown(self):
        self.mod.time = self._real_time

    def press(self, pad):
        self.script.receive_midi((153, self.mod.PAD_NOTES[pad], 100))
        base.run_scheduled(self.script)

    def test_the_first_pad_starts_the_clip_with_every_sound_and_only_its_own_unmuted(self):
        self.press(0)
        clip = self.pads_track.clip_slots[0].clip
        self.assertTrue(clip.is_playing)
        self.assertEqual(sorted(n.pitch for n in clip.notes), list(range(36, 44)))
        self.assertFalse(self.rack.drum_pads[36].mute)
        self.assertTrue(all(self.rack.drum_pads[n].mute for n in range(37, 44)))

    def test_a_second_pad_only_unmutes_without_rewriting_or_refiring_the_clip(self):
        self.press(0)
        slot = self.pads_track.clip_slots[0]
        clip, fired = slot.clip, slot.fired
        clip.add_new_notes = lambda notes: self.fail("no debe reescribir las notas")
        self.press(1)
        self.assertIs(slot.clip, clip)
        self.assertEqual(slot.fired, fired)
        self.assertFalse(self.rack.drum_pads[37].mute)

    def test_turning_every_pad_off_stops_the_track_and_mutes_all(self):
        self.press(0)
        self.press(0)
        self.assertGreaterEqual(self.pads_track.stopped, 1)
        self.assertTrue(all(self.rack.drum_pads[n].mute for n in range(36, 44)))

    def escribir_perfil(self, perfil):
        import json, os, tempfile
        if not hasattr(self, "dir"):
            self.dir = tempfile.mkdtemp()
            self.script._pattern_dir = self.dir
        ruta = os.path.join(self.dir, "patterns_vrioon.json")
        with open(ruta, "w") as f:
            json.dump(perfil, f)
        os.utime(ruta, (1, len(os.listdir(self.dir)) + id(perfil) % 1000))   # sello distinto en cada escritura
        self.script._next_reload_check = 0.0

    def test_changing_only_a_fader_keeps_the_pads_playing_and_rebinds_the_faders(self):
        self.escribir_perfil(self.patterns)
        self.script._pattern_stamp = None
        self.script._reload_if_changed()
        self.press(0)
        stopped = self.pads_track.stopped
        otro = dict(self.patterns, fader_tracks=["PADS", None, None, None, None, None, None, None])
        self.escribir_perfil(otro)
        self.script._reload_if_changed()
        self.assertTrue(self.script._pad_states[0], "el pad sigue encendido")
        self.assertEqual(self.pads_track.stopped, stopped, "no se calla la pista")
        self.assertIs(self.script._faders[0].parameter, self.pads_track.mixer_device.volume)
        self.assertIsNone(self.script._faders[1].parameter, "un fader sin pista queda suelto")

    def test_a_profile_without_auto_arrange_never_switches_pads_on_a_section_change(self):
        self.script._patterns = dict(self.patterns, auto_arrange=False)
        self.script._candidates = [self.script._patterns]
        self.script._current_section = 0
        self.song.view.selected_scene = self.song.scenes[1]
        self.script._enter_section()
        self.assertFalse(any(self.script._pad_states[:8]))

    def test_the_old_note_mode_is_untouched_for_groups_without_pad_note(self):
        self.assertFalse(self.mod.is_drum_group(self.patterns["parts"], 1))
        self.assertTrue(self.mod.is_drum_group(self.patterns["parts"], 0))



class PerfilInicialTest(unittest.TestCase):
    """Una instalación nueva: el perfil que trae el repo enlaza un set con solo la pista PADS."""

    def test_el_perfil_inicial_enlaza_la_pista_pads_y_sus_pads_suenan(self):
        import json
        mod = base.load_script()
        with open(os.path.join(base.SCRIPT_DIR, "patterns_vrioon.json")) as f:
            perfil = json.load(f)
        song = base.FakeSong(["PADS"])
        vrioon.add_mixer(song.tracks[0])
        rack = FakeRack()
        song.tracks[0].devices = [rack]
        song.return_tracks = []
        song.master_track = vrioon.add_mixer(base.FakeTrack("Master"))
        script = mod.KeyLab_Essential_8Pads(types.SimpleNamespace(song_obj=song))
        import shutil
        import tempfile
        script._pattern_dir = tempfile.mkdtemp()                 # como en Live: solo el perfil inicial junto al script
        shutil.copy(os.path.join(base.SCRIPT_DIR, "patterns_vrioon.json"), script._pattern_dir)
        script._pattern_stamp = None
        script._next_reload_check = 0.0
        script.update_display()                                  # el tick de Live: relee el perfil y enlaza el set
        self.assertEqual(script._patterns["tracks"], perfil["tracks"])
        self.assertTrue(script._bound_set)
        base.STATE["in_notification"] = False
        script.receive_midi((153, mod.PAD_NOTES[2], 100))
        base.run_scheduled(script)
        self.assertTrue(song.tracks[0].clip_slots[0].clip.is_playing)
        self.assertFalse(rack.drum_pads[38].mute)
        self.assertTrue(rack.drum_pads[36].mute)
        self.assertIs(script._faders[0].parameter, song.tracks[0].mixer_device.volume)


if __name__ == "__main__":
    unittest.main()
