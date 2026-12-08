"""Regresion: los pads no sonaban porque el script cambiaba el set dentro de la
callback del boton. Live lo rechaza: "Changes cannot be triggered by
notifications. You will need to defer your response."

Este test simula esa restriccion con stubs de Live. No necesita Live abierto.
Uso: python3 -I test_keylab_deferral.py [ruta_al_script]
"""
import contextlib
import importlib.util
import json
import os
import sys
import types
import unittest

# El script que está junto a estas pruebas (el del repo o el instalado, según desde dónde se corran).
DEFAULT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT_DIR = DEFAULT_DIR
if len(sys.argv) > 1 and os.path.isdir(sys.argv[1]):
    SCRIPT_DIR = sys.argv.pop(1)
# Perfil Vrioon fijo para las pruebas: el instalado lo reescribe Pads Lab cada vez que aplicas pads.
FIXTURE_VRIOON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "patterns_vrioon.json")

STATE = {"in_notification": False}


def guard():
    if STATE["in_notification"]:
        raise RuntimeError(
            "Changes cannot be triggered by notifications. "
            "You will need to defer your response.")


class FakeButton:
    def __init__(self, *args, name=None, **kwargs):
        self.msg_type, self.channel, self.identifier = args[1:4]
        self.name = name
        self.listeners = []

    def add_value_listener(self, callback):
        self.listeners.append(callback)

    def remove_value_listener(self, callback):
        self.listeners.remove(callback)

    def press(self, value=127):
        STATE["in_notification"] = True
        try:
            for callback in list(self.listeners):
                callback(value)
        finally:
            STATE["in_notification"] = False


class FakeSlider(FakeButton):
    def __init__(self, msg_type, channel, identifier, *args, **kwargs):
        self.msg_type, self.channel, self.identifier = msg_type, channel, identifier
        self.name = None
        self.listeners = []

    def connect_to(self, parameter):
        self.parameter = parameter

    def release_parameter(self):
        self.parameter = None


class FakeControlSurface:
    def __init__(self, c_instance):
        self._song = c_instance.song_obj
        self.sent, self.logs, self.scheduled = [], [], []

    def song(self):
        return self._song

    def component_guard(self):
        return contextlib.nullcontext()

    def receive_midi(self, midi_bytes):
        self.passed_to_framework = getattr(self, "passed_to_framework", []) + [tuple(midi_bytes)]

    def build_midi_map(self, midi_map_handle):
        pass

    def _send_midi(self, message):
        self.sent.append(message)

    def log_message(self, *args):
        self.logs.append(" ".join(str(a) for a in args))

    def schedule_message(self, delay_in_ticks, callback, parameter=None):
        self.scheduled.append((delay_in_ticks, callback, parameter))

    def update_display(self):
        pass

    def disconnect(self):
        pass


class FakeNoteSpec:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


class FakeClip:
    def __init__(self, length):
        self.length = length
        self.notes = []
        self.name = ""
        self.looping = False
        self.legato = False
        self.is_playing = False

    def remove_notes_extended(self, **kwargs):
        guard()
        self.notes = []

    def add_new_notes(self, notes):
        guard()
        self.notes = list(notes)


class FakeSlot:
    def __init__(self):
        self.has_clip = False
        self.clip = None
        self.fired = False

    def create_clip(self, length):
        guard()
        self.clip = FakeClip(length)
        self.has_clip = True

    def delete_clip(self):
        guard()
        self.clip = None
        self.has_clip = False

    def fire(self):
        guard()
        self.fired = True
        self.clip.is_playing = True


class FakeTrack:
    def __init__(self, name):
        self.name = name
        self.clip_slots = [FakeSlot() for _ in range(8)]
        self.stopped = 0
        self.pending_stop = False

    def stop_all_clips(self, quantized=True):
        guard()
        self.stopped += 1
        self.pending_stop = quantized
        if not quantized:
            for slot in self.clip_slots:
                if slot.has_clip:
                    slot.clip.is_playing = False

    def next_bar(self):
        if self.pending_stop:
            self.stop_all_clips(quantized=False)


class FakeScene:
    def __init__(self, index):
        self.index = index
        self.name = ""


class FakeView:
    def __init__(self, scene):
        self._scene = scene
        self.listeners = []

    @property
    def selected_scene(self):
        return self._scene

    @selected_scene.setter
    def selected_scene(self, scene):
        self._scene = scene
        STATE["in_notification"] = True      # como en Live: el listener es una notificacion
        try:
            for callback in list(self.listeners):
                callback()
        finally:
            STATE["in_notification"] = False

    def add_selected_scene_listener(self, callback):
        self.listeners.append(callback)

    def selected_scene_has_listener(self, callback):
        return callback in self.listeners

    def remove_selected_scene_listener(self, callback):
        self.listeners.remove(callback)


class FakeSong:
    def __init__(self, track_names):
        self.tracks = [FakeTrack(n) for n in track_names]
        self.scenes = [FakeScene(i) for i in range(8)]
        self.view = FakeView(self.scenes[0])
        self._num, self._den = 4, 4
        self.playing = False
        self.stopped_all = False

    @property
    def signature_numerator(self):
        return self._num

    @signature_numerator.setter
    def signature_numerator(self, value):
        guard()
        self._num = value

    @property
    def signature_denominator(self):
        return self._den

    @signature_denominator.setter
    def signature_denominator(self, value):
        guard()
        self._den = value

    def stop_all_clips(self, quantized=True):
        guard()
        self.stopped_all = True
        for track in self.tracks:
            track.stop_all_clips(quantized=quantized)

    def stop_playing(self):
        guard()
        self.playing = False

    def start_playing(self):
        guard()
        self.playing = True

    @property
    def is_playing(self):
        return self.playing


def install_stubs():
    def module(name, **attrs):
        mod = types.ModuleType(name)
        mod.__dict__.update(attrs)
        sys.modules[name] = mod
        return mod

    module("Live")
    module("Live.Clip", MidiNoteSpecification=FakeNoteSpec)
    module("_Framework")
    module("_Framework.ControlSurface", ControlSurface=FakeControlSurface)
    module("_Framework.ButtonElement", ButtonElement=FakeButton)
    module("_Framework.SliderElement", SliderElement=FakeSlider)
    module("ableton")
    module("ableton.v3")
    module("ableton.v3.control_surface")
    module("ableton.v3.control_surface.midi", SYSEX_START=240, SYSEX_END=247)


def load_script():
    """El script del repo copiado a una carpeta temporal con el perfil de prueba (patterns.json) como único perfil:
    el patterns_vrioon.json que está junto al script es el inicial de una instalación nueva, no el de las pruebas."""
    install_stubs()
    import shutil
    import tempfile
    carpeta = tempfile.mkdtemp()
    for nombre in os.listdir(SCRIPT_DIR):
        if nombre.endswith(".py"):
            shutil.copy(os.path.join(SCRIPT_DIR, nombre), carpeta)
    shutil.copy(os.path.join(os.path.dirname(FIXTURE_VRIOON), "patterns.json"), carpeta)
    spec = importlib.util.spec_from_file_location(
        "KeyLab_Essential_8Pads", os.path.join(carpeta, "__init__.py"),
        submodule_search_locations=[carpeta])
    mod = importlib.util.module_from_spec(spec)
    sys.modules["KeyLab_Essential_8Pads"] = mod
    spec.loader.exec_module(mod)
    return mod


def run_scheduled(instance):
    """Ejecuta lo diferido como lo haria Live en el siguiente tick,
    fuera de cualquier notificacion."""
    while instance.scheduled:
        _, callback, parameter = instance.scheduled.pop(0)
        STATE["in_notification"] = False
        callback() if parameter is None else callback(parameter)


class PadDeferralTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_script()
        with open(os.path.join(os.path.dirname(FIXTURE_VRIOON), "patterns.json")) as source:
            cls.patterns = json.load(source)

    def setUp(self):
        STATE["in_notification"] = False
        # Reloj falso: cada lectura avanza 1 s, asi dos pulsaciones de prueba no se toman por rebote.
        self._real_time = self.mod.time
        ticks = iter(range(1000, 10 ** 6))
        self.mod.time = types.SimpleNamespace(monotonic=lambda: float(next(ticks)))
        names = list(self.patterns["tracks"]) + ["Piano - TOCAR", "Guitarra"]
        self.song = FakeSong(names)
        self.script = self.mod.KeyLab_Essential_8Pads(
            types.SimpleNamespace(song_obj=self.song))

    def tearDown(self):
        self.mod.time = self._real_time

    def test_double_message_from_one_physical_press_toggles_once(self):
        # En modo DAW el KeyLab manda cada pad por los canales 10 y 11 a la vez.
        self.mod.time = types.SimpleNamespace(monotonic=lambda: 500.0)
        self.script.receive_midi((153, 40, 100))
        self.script.receive_midi((154, 40, 100))
        run_scheduled(self.script)
        self.assertTrue(self.script._pad_states[0], "debe quedar encendido, no ON y OFF")

    def test_each_pad_has_its_own_on_and_off_color(self):
        on = [self.mod.PAD_COLORS[i][0] for i in range(8)]
        off = [self.mod.PAD_COLORS[i][1] for i in range(8)]
        self.assertEqual(len(set(on)), 8)
        self.assertEqual(len(set(off)), 8)
        for bright, dim in zip(on, off):
            self.assertTrue(all(0 <= v <= 127 for v in bright + dim))
            self.assertLess(max(dim), max(bright))

    def test_non_daw_program_is_switched_to_daw(self):
        before = len(self.script.sent) if hasattr(self.script, "sent") else 0
        header = self.mod.PROGRAM_HEADER
        self.script.receive_midi(header + (0, 247))
        sent = [m for m in getattr(self.script, "sent", [])][before:]
        self.assertIn(header + (1, 247), [tuple(m) for m in sent])

    def test_program_is_asked_again_until_the_keyboard_confirms_daw(self):
        # Regresion 2026-11-24: el pedido de programa del arranque se perdio, el teclado quedo en el
        # programa 2 y los pads sonaban sin colores. Se repite el pedido hasta que conteste DAW.
        request = tuple(self.mod.REQUEST_PROGRAM_MESSAGE)
        self.script._matching_set = lambda: False   # aqui solo importa el modo del teclado, no el set
        clock = [5000.0]
        self.mod.time = types.SimpleNamespace(monotonic=lambda: clock[0])

        def asks_after(seconds):
            self.script.sent.clear()
            clock[0] += seconds
            self.script.update_display()
            return request in [tuple(m) for m in self.script.sent]

        self.assertTrue(asks_after(3), "sin respuesta debe volver a preguntar")
        self.assertFalse(asks_after(0.5), "no debe preguntar en cada refresco")
        self.assertTrue(asks_after(3))
        self.script.receive_midi(self.mod.PROGRAM_HEADER + (1, 247))
        self.assertFalse(asks_after(3), "con DAW confirmado espera mas")
        self.assertTrue(asks_after(20), "igual revisa de vez en cuando por si se cambio de programa a mano")
        self.script.receive_midi(self.mod.PROGRAM_HEADER + (2, 247))
        self.assertTrue(asks_after(3), "si el teclado salio de DAW vuelve a insistir")

    def test_pad_press_inside_notification_builds_the_part(self):
        pad = self.script._pad_callbacks[0][0]
        pad.press()  # sin el arreglo: RuntimeError, igual que en Live
        run_scheduled(self.script)
        group = self.patterns["parts"][0]["group"]
        slot = self.song.tracks[group].clip_slots[0]
        self.assertTrue(slot.has_clip, "el pad debe crear el clip")
        self.assertTrue(slot.clip.notes, "el clip debe tener notas")
        self.assertTrue(slot.fired, "el clip debe lanzarse")
        self.assertEqual(self.song.signature_numerator,
                         self.patterns["numerators"][0])

    def test_real_keylab_daw_channel_11_reaches_all_eight_parts(self):
        # Capturado del KeyLab en DAW: Note On 154 (canal 11), notas 36 a 43.
        for index in range(8):
            with self.subTest(pad=index + 1):
                status, pitch, velocity = 154, (40, 41, 42, 43, 36, 37, 38, 39)[index], 57
                targets = [button for button, _ in self.script._pad_callbacks
                           if button.msg_type == 0
                           and button.channel == status & 15
                           and button.identifier == pitch]
                self.assertEqual(len(targets), 1,
                                 "el mensaje fisico debe llegar al pad")
                self.assertEqual(targets[0].name, "Part_%d" % (index + 1))
                targets[0].press(velocity)
                run_scheduled(self.script)
                group = self.patterns["parts"][index]["group"]
                slot = self.song.tracks[group].clip_slots[0]
                self.assertTrue(slot.fired)
                expected = self.mod.active_notes(
                    self.patterns["parts"], self.script._pad_states, group, 0)
                actual = tuple((n.pitch, n.start_time, n.duration, n.velocity,
                                n.mute) for n in slot.clip.notes)
                self.assertEqual(actual, expected)

    def test_real_keylab_factory_channel_10_reaches_all_eight_parts(self):
        # Capturado del KeyLab de fabrica (Arturia, sin DAW): Note On 153 (canal 10),
        # notas 40 a 43 y 36 a 39. Live entrega estos bytes a receive_midi.
        for index in range(8):
            with self.subTest(pad=index + 1):
                pitch = (40, 41, 42, 43, 36, 37, 38, 39)[index]
                self.script.receive_midi((153, pitch, 93))
                run_scheduled(self.script)
                self.assertTrue(self.script._pad_states[index])
                group = self.patterns["parts"][index]["group"]
                slot = self.song.tracks[group].clip_slots[0]
                self.assertTrue(slot.fired)
                expected = self.mod.active_notes(
                    self.patterns["parts"], self.script._pad_states, group, 0)
                actual = tuple((n.pitch, n.start_time, n.duration, n.velocity,
                                n.mute) for n in slot.clip.notes)
                self.assertEqual(actual, expected)

    def test_note_off_and_other_channels_do_not_toggle_pads(self):
        self.script.receive_midi((137, 40, 0))   # Note Off canal 10
        self.script.receive_midi((144, 40, 90))  # canal 1: teclas, no pads
        run_scheduled(self.script)
        self.assertFalse(any(self.script._pad_states))
        self.assertEqual(len(self.script.passed_to_framework), 2)

    def test_pads_find_their_track_by_name_when_set_is_reordered(self):
        names = ["Guitarra", "Piano"] + list(self.patterns["tracks"])
        song = FakeSong(names)
        script = self.mod.KeyLab_Essential_8Pads(types.SimpleNamespace(song_obj=song))
        script.receive_midi((153, 40, 100))  # pad 1 por el canal de fabrica
        run_scheduled(script)
        group = self.patterns["parts"][0]["group"]
        target = [t for t in song.tracks if t.name == self.patterns["tracks"][group]][0]
        self.assertTrue(target.clip_slots[0].fired)
        self.assertFalse(song.tracks[group].clip_slots[0].fired
                         if song.tracks[group] is not target else False)

    def test_guitar_chain_is_reordered_and_tuned_once(self):
        def device(name, wet):
            params = [types.SimpleNamespace(name=n, value=v) for n, v in
                      [("Dry/Wet", wet), ("Threshold", 0.85), ("Ratio", 0.75), ("Makeup", 0.0),
                       ("Rate", 0.4), ("Amount", 0.5), ("Feedback", 0.52)]]
            return types.SimpleNamespace(name=name, parameters=params)
        names = list(self.patterns["tracks"]) + [self.patterns["guitar_track"]]
        song = FakeSong(names)
        guitar = song.tracks[-1]
        guitar.devices = [device("Compressor", 1.0), device("Reverb", 0.55),
                          device("Chorus-Ensemble", 0.5), device("Delay", 0.5)]

        def move_device(dev, track, position):
            track.devices.remove(dev)
            track.devices.insert(position, dev)
        song.move_device = move_device
        script = self.mod.KeyLab_Essential_8Pads(types.SimpleNamespace(song_obj=song))
        script._prepare_guitar()
        self.assertEqual([d.name for d in guitar.devices],
                         ["Compressor", "Chorus-Ensemble", "Delay", "Reverb"])
        comp = {p.name: p.value for p in guitar.devices[0].parameters}
        self.assertEqual(comp["Threshold"], 0.6)
        self.assertEqual(comp["Dry/Wet"], 0.9)
        guitar.devices[0].parameters[1].value = 0.3       # ajuste manual del usuario
        script._prepare_guitar()
        self.assertEqual(guitar.devices[0].parameters[1].value, 0.3, "no debe pisar ajustes manuales")

    def test_eighth_quantization_is_found_by_name(self):
        enum = types.SimpleNamespace(q_no_q=0, q_bar=4, q_quarter=7, q_quarter_triplet=8,
                                     q_eight=9, q_eight_triplet=10, q_sixtenth=11)
        self.assertEqual(self.mod.pick_eighth_quantization(enum), 9)
        self.assertIsNone(self.mod.pick_eighth_quantization(types.SimpleNamespace(q_bar=4)))

    def _button(self, cc):
        return [b for b, _ in self.script._controls_callbacks if b.identifier == cc][0]

    def test_next_section_applies_recipe_and_starts_the_new_scene(self):
        self._button(self.patterns["section_next_cc"]).press()
        run_scheduled(self.script)
        self.assertIs(self.song.view.selected_scene, self.song.scenes[1])
        recipe = self.patterns["sections"][1]["recipe"]
        self.assertEqual([i for i, on in enumerate(self.script._pad_states) if on], sorted(recipe))
        for group in set(self.patterns["parts"][i]["group"] for i in recipe):
            slot = self.song.tracks[group].clip_slots[1]
            self.assertTrue(slot.fired, "el clip de la seccion nueva debe lanzarse")
            self.assertFalse(slot.clip.legato, "una seccion nueva arranca desde su inicio")
            self.assertEqual(slot.clip.length, self.patterns["lengths"][1])

    def test_previous_button_at_first_section_stays_and_next_stops_at_last(self):
        self._button(self.patterns["section_prev_cc"]).press()
        run_scheduled(self.script)
        self.assertIs(self.song.view.selected_scene, self.song.scenes[0])
        nxt = self._button(self.patterns["section_next_cc"])
        for _ in range(len(self.patterns["lengths"]) + 3):
            nxt.press()
            run_scheduled(self.script)
        self.assertIs(self.song.view.selected_scene,
                      self.song.scenes[len(self.patterns["lengths"]) - 1])

    def test_toggling_auto_arrange_keeps_the_pads_you_set(self):
        self.script._pad_states[7] = True
        self._button(self.mod.AUTO_ARRANGE_CC).press()   # autoarreglo apagado
        self._button(self.patterns["section_next_cc"]).press()
        run_scheduled(self.script)
        self.assertTrue(self.script._pad_states[7])
        self.assertEqual(sum(self.script._pad_states), 1)

    def test_scene_beyond_the_sections_counts_as_the_last_one(self):
        self.song.view.selected_scene = self.song.scenes[7]
        run_scheduled(self.script)
        self.assertEqual(self.script._section(), len(self.patterns["lengths"]) - 1)

    def test_repeated_navigation_message_moves_only_one_section(self):
        self.mod.time = types.SimpleNamespace(monotonic=lambda: 500.0)
        nxt = self._button(self.patterns["section_next_cc"])
        nxt.press()
        nxt.press()
        run_scheduled(self.script)
        self.assertIs(self.song.view.selected_scene, self.song.scenes[1])

    def test_sections_have_a_recipe_and_every_part_has_notes_in_every_section(self):
        n = len(self.patterns["lengths"])
        self.assertEqual(len(self.patterns["sections"]), n)
        for part in self.patterns["parts"]:
            self.assertEqual(len(part["scenes"]), n)
            for notes in part["scenes"]:
                self.assertTrue(notes)
        for section in self.patterns["sections"]:
            self.assertTrue(section["recipe"])
            self.assertTrue(all(0 <= i < 8 for i in section["recipe"]))

    def test_pad_scene_names_follow_the_sections(self):
        self.script._name_scenes()
        self.assertEqual(self.song.scenes[0].name, self.patterns["sections"][0]["name"])
        self.assertEqual(self.song.scenes[n_last := len(self.patterns["sections"]) - 1].name,
                         self.patterns["sections"][n_last]["name"])
        self.assertEqual(self.song.scenes[7].name, "")

    def test_saved_clip_with_a_stale_length_is_recreated_with_the_section_length(self):
        group = self.patterns["parts"][0]["group"]
        old = self.song.tracks[group].clip_slots[0]
        old.create_clip(32)                      # clip guardado con el largo de una version anterior
        self.assertNotEqual(32, self.patterns["lengths"][0])
        self.script._pad_callbacks[0][0].press()
        run_scheduled(self.script)
        self.assertEqual(old.clip.length, self.patterns["lengths"][0])
        self.assertTrue(old.clip.notes)

    def _set_group_lengths(self, lengths):
        # update_display vuelve a elegir el perfil entre los candidatos: hay que ponerlo en los candidatos, no en _patterns.
        for candidate in self.script._candidates:
            candidate["group_lengths"] = lengths
        self.script._patterns = self.script._candidates[0]

    def test_group_with_its_own_length_gets_a_clip_of_that_length(self):
        group = self.patterns["parts"][0]["group"]
        other = next(i for i, part in enumerate(self.patterns["parts"]) if part["group"] != group)
        other_group = self.patterns["parts"][other]["group"]
        self._set_group_lengths({str(group): 17.5})
        self.script._pad_callbacks[0][0].press()
        run_scheduled(self.script)
        self.assertEqual(self.song.tracks[group].clip_slots[0].clip.length, 17.5)
        self.script._pad_callbacks[other][0].press()
        run_scheduled(self.script)
        self.assertEqual(self.song.tracks[other_group].clip_slots[0].clip.length, self.patterns["lengths"][0],
                         "un grupo sin largo propio sigue con el largo de la seccion")

    def test_clip_saved_with_the_section_length_is_recreated_with_the_group_length(self):
        group = self.patterns["parts"][0]["group"]
        old = self.song.tracks[group].clip_slots[0]
        old.create_clip(self.patterns["lengths"][0])
        self._set_group_lengths({str(group): 23.5})
        self.script._pad_callbacks[0][0].press()
        run_scheduled(self.script)
        self.assertEqual(old.clip.length, 23.5)
        self.assertTrue(old.clip.notes)

    def test_clip_length_for_rejects_invalid_group_lengths(self):
        base = {"lengths": [32.0, 32.0]}
        self.assertEqual(self.mod.clip_length_for(base, 0, 1), 32.0)
        self.assertEqual(self.mod.clip_length_for(dict(base, group_lengths={}), 0, 1), 32.0)
        self.assertEqual(self.mod.clip_length_for(dict(base, group_lengths={"1": 29}), 1, 0), 29.0)
        self.assertEqual(self.mod.clip_length_for(dict(base, group_lengths={"1": 29}), 0, 0), 32.0)
        for invalid in (0, -3, "17", True, [17]):
            with self.assertRaises(ValueError, msg=repr(invalid)):
                self.mod.clip_length_for(dict(base, group_lengths={"0": invalid}), 0, 0)

    def test_every_pad_makes_sound_in_the_first_beat_of_every_section(self):
        # Un pad recien encendido no debe quedar en silencio varios segundos.
        for si, length in enumerate(self.patterns["lengths"]):
            for part in self.patterns["parts"]:
                first = min(note[1] for note in part["scenes"][si])
                self.assertLessEqual(first, 1.0, "%s tarda en sonar en la seccion %d" % (part["name"], si))

    def test_pad_starts_transport_when_song_is_stopped(self):
        self.assertFalse(self.song.is_playing)
        self.script._pad_callbacks[0][0].press()
        run_scheduled(self.script)
        self.assertTrue(self.song.is_playing,
                        "un pad encendido debe poner en marcha el arreglo")

    def test_pad_toggle_off_stops_the_group(self):
        pad = self.script._pad_callbacks[0][0]
        pad.press()
        run_scheduled(self.script)
        pad.press()
        run_scheduled(self.script)
        group = self.patterns["parts"][0]["group"]
        self.assertGreaterEqual(self.song.tracks[group].stopped, 1)

    def test_reusing_instrument_does_not_stop_the_new_part_at_next_bar(self):
        # Dos pads de un mismo grupo (misma pista): se enciende A, se apaga A y se enciende B.
        group = max(set(p["group"] for p in self.patterns["parts"]),
                    key=lambda g: sum(p["group"] == g for p in self.patterns["parts"]))
        first, second = [i for i, p in enumerate(self.patterns["parts"]) if p["group"] == group][:2]
        for index in (first, first, second):
            self.script._pad_callbacks[index][0].press()
            run_scheduled(self.script)
        track = self.song.tracks[group]
        track.next_bar()
        self.assertTrue(track.clip_slots[0].clip.is_playing,
                        "la parada del primer pad no debe cortar la parte nueva del mismo grupo")

    def test_stop_and_play_buttons_inside_notification(self):
        stop, play = [b for b, _ in self.script._controls_callbacks][:2]
        play.press()
        run_scheduled(self.script)
        self.assertTrue(self.song.playing)
        stop.press()
        run_scheduled(self.script)
        self.assertTrue(self.song.stopped_all)
        self.assertFalse(self.song.playing)

    def test_scene_change_listener_inside_notification(self):
        STATE["in_notification"] = True
        try:
            self.script._pad_scene_changed()
        finally:
            STATE["in_notification"] = False
        run_scheduled(self.script)


class PatternReloadTest(unittest.TestCase):
    # Reusa el arranque de PadDeferralTest sin heredar (heredar correria de nuevo todas sus pruebas).
    @classmethod
    def setUpClass(cls):
        PadDeferralTest.setUpClass.__func__(cls)

    def setUp(self):
        PadDeferralTest.setUp(self)

    def tearDown(self):
        PadDeferralTest.tearDown(self)

    def test_a_rewritten_profile_is_reloaded_without_restarting_live(self):
        import copy, tempfile
        with tempfile.TemporaryDirectory() as d:
            nuevo = copy.deepcopy(self.patterns)
            nuevo["lengths"] = [x + 4 for x in nuevo["lengths"]]
            with open(os.path.join(d, "patterns.json"), "w") as f:
                json.dump(nuevo, f)
            self.script._pad_callbacks[0][0].press()
            run_scheduled(self.script)
            self.script._pattern_dir = d
            self.script._next_reload_check = 0.0
            self.script._reload_if_changed()
            self.assertEqual(self.script._patterns["lengths"], nuevo["lengths"])
            self.assertFalse(any(self.script._pad_states))
            self.script._reload_if_changed()     # sin cambios en disco no vuelve a recargar
            self.assertEqual(self.script._patterns["lengths"], nuevo["lengths"])

    def test_a_half_written_profile_keeps_the_current_one(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "patterns.json"), "w") as f:
                f.write('{"tracks": [')
            antes = self.script._patterns
            self.script._pattern_dir = d
            self.script._next_reload_check = 0.0
            self.script._reload_if_changed()
            self.assertIs(self.script._patterns, antes)


if __name__ == "__main__":
    unittest.main(verbosity=2)
