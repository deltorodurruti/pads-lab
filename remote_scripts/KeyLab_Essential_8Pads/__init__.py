import json
import os
import time
from functools import partial
from Live.Clip import MidiNoteSpecification
from _Framework.ControlSurface import ControlSurface
from _Framework.ButtonElement import ButtonElement
from _Framework.SliderElement import SliderElement
from .protocolo import (CONNECTION_MESSAGE, REQUEST_PROGRAM_MESSAGE, DISCONNECTION_MESSAGE, LED_HEADER,
                   PAD_ID_TO_SYSEX_ID, PROGRAM_HEADER, DAW_PROGRAM_BYTE, SYSEX_END)
from . import perillas

PAD_NOTES = (40, 41, 42, 43, 36, 37, 38, 39)
# Canal MIDI de los pads (0 a 15). De fabrica el KeyLab los manda por el canal 10 (indice 9);
# en modo DAW algunas unidades usan el 11 (indice 10): se atienden ambos.
PAD_CHANNELS = (9, 10)
# En modo DAW el KeyLab manda cada pad dos veces seguidas (canales 10 y 11): se ignora el segundo.
DEBOUNCE_SECONDS = 0.15
# Los botones de seccion (Rewind/Fast-forward) y el de autoarreglo (Loop) se ignoran si se repiten antes de esto.
NAV_DEBOUNCE_SECONDS = 0.25
# Sin modo DAW los pads suenan pero no muestran colores. Si el teclado no lo confirma, se le vuelve
# a preguntar su programa cada PROGRAM_RETRY_SECONDS; confirmado, se revisa cada PROGRAM_CHECK_SECONDS
# por si alguien lo cambio a mano.
PROGRAM_RETRY_SECONDS = 2.0
PROGRAM_CHECK_SECONDS = 15.0
AUTO_ARRANGE_CC = 24
# Boton Tap: enciende o apaga el pulso de fondo (solo en sets con pulso).
PULSE_CC = 23
# Color por pad: (encendido, apagado tenue), cada uno (r, g, b) de 0 a 127.
PAD_COLORS = (
    ((100, 0, 127), (17, 0, 22)),   # 1 celesta: violeta
    ((0, 127, 80), (0, 22, 13)),    # 2 flauta: verde agua
    ((127, 0, 0), (22, 0, 0)),      # 3 cello tema: rojo
    ((127, 50, 0), (22, 8, 0)),     # 4 cello bajo: ambar
    ((60, 127, 0), (10, 22, 0)),    # 5 cello arpegio: lima
    ((127, 20, 90), (22, 3, 15)),   # 6 cello dobles: rosa
    ((20, 80, 127), (3, 14, 22)),   # 7 piano arpegio: azul cielo
    ((127, 100, 0), (22, 17, 0)),   # 8 cuerdas altas: dorado
)


def get_capabilities():
    return {}


def create_instance(c_instance):
    return KeyLab_Essential_8Pads(c_instance)


def pick_eighth_quantization(enum):
    """Busca en el enum de cuantizacion de Live la corchea normal (no tresillo, no compases).
    Los nombres de la API cambian de version en version ("q_eight", "q_8th"...)."""
    names = [n for n in dir(enum) if not n.startswith("_") and ("eight" in n or "8th" in n)
             and "trip" not in n and "bar" not in n]
    return getattr(enum, sorted(names)[0]) if names else None


def pick_no_quantization(enum):
    """Cuantizacion "ninguna" del enum de Live (los nombres cambian entre versiones: q_no_q...)."""
    names = [n for n in dir(enum) if not n.startswith("_") and ("no_q" in n or n.endswith("none"))]
    return getattr(enum, sorted(names)[0]) if names else None


PATTERN_FILES = ("patterns_vrioon.json", "patterns.json")


def pattern_stamp(directory):
    """Fecha de modificacion de cada archivo de patrones (None si no existe): si cambia, hay que recargar."""
    stamp = []
    for filename in PATTERN_FILES:
        path = os.path.join(directory, filename)
        stamp.append(os.path.getmtime(path) if os.path.exists(path) else None)
    return tuple(stamp)


def load_candidates(directory):
    """(perfiles que existen, su sello). ValueError si un JSON esta roto o a medio escribir."""
    stamp = pattern_stamp(directory)
    candidates = []
    for filename in PATTERN_FILES:
        path = os.path.join(directory, filename)
        if os.path.exists(path):
            with open(path) as source:
                candidates.append(json.load(source))
    return candidates, stamp


def clip_length_for(patterns, group, scene):
    """Largo del clip de un grupo (pista de pads) en una seccion.

    Un grupo puede tener su propio largo en "group_lengths" ({"<grupo>": pulsos}); asi varias pistas con lazos de
    largos que no coinciden (23,5; 25,875; 29,9375...) se desfasan entre si, como los lazos de cinta de Eno.
    Sin entrada propia vale el largo de la seccion, como siempre."""
    own = (patterns.get("group_lengths") or {}).get(str(group))
    if own is None:
        return patterns["lengths"][scene]
    if isinstance(own, bool) or not isinstance(own, (int, float)) or own <= 0:
        raise ValueError("group_lengths[%s] debe ser un numero mayor que 0, no %r" % (group, own))
    return float(own)


def is_drum_group(parts, group):
    """Un grupo es de Drum Rack si sus pads dicen en que nota del rack esta su sonido ("pad_note")."""
    return any("pad_note" in part for part in parts if part["group"] == group)


def drum_mutes(parts, states, group):
    """(nota del rack, silenciado) de cada pad del grupo: el pad encendido suena, el apagado se silencia."""
    return [(int(part["pad_note"]), not enabled) for part, enabled in zip(parts, states)
            if part["group"] == group and "pad_note" in part]


def active_notes(parts, states, group, scene):
    return tuple(tuple(note) for part, enabled in zip(parts, states)
                 if enabled and part["group"] == group for note in part["scenes"][scene])



class KeyLab_Essential_8Pads(ControlSurface):
    def __init__(self, c_instance):
        super().__init__(c_instance)
        self._pad_states = [False] * 9   # 8 pads + el pulso de fondo
        self._drum_signatures = {}       # grupo -> notas que ya tiene su clip (para no reescribirlo en cada pad)
        self._last_press = [0.0] * 8
        self._last_nav = 0.0
        self._current_section = None
        self._auto_arrange = True
        self._pad_callbacks = []
        self._controls_callbacks = []
        self._bound_set = False
        # Varios sets: se usa el primer archivo de patrones cuyas pistas existen en el set abierto.
        self._pattern_dir = os.path.dirname(__file__)
        self._candidates, self._pattern_stamp = load_candidates(self._pattern_dir)
        self._next_reload_check = 0.0
        self._patterns = self._candidates[-1]
        self._bound_patterns = None
        self._selftest = None
        with self.component_guard():
            for index in range(8):
                button = ButtonElement(True, 0, 10, PAD_NOTES[index], name="Part_%d" % (index + 1))
                callback = partial(self._pad_pressed, index)
                button.add_value_listener(callback)
                self._pad_callbacks.append((button, callback))
            controls = [(20, self._stop), (21, self._play),
                        (self._patterns.get("section_prev_cc", 25), self._section_prev),
                        (self._patterns.get("section_next_cc", 26), self._section_next),
                        (AUTO_ARRANGE_CC, self._toggle_auto_arrange), (PULSE_CC, self._toggle_pulse)]
            for cc, callback in controls:
                button = ButtonElement(True, 1, 0, cc)
                button.add_value_listener(callback)
                self._controls_callbacks.append((button, callback))
            self._faders = [SliderElement(1, 0, 105 + i) for i in range(8)]
            self._master_fader = SliderElement(1, 0, 113)
            # Perillas 1-8: sin esto no movian nada (el script no las conectaba). Mapa en el perfil, clave "knobs".
            self._knob_targets = [[] for _ in perillas.KNOB_CCS]
            self._knob_callbacks = []
            for index, cc in enumerate(perillas.KNOB_CCS):
                knob = SliderElement(1, 0, cc)
                callback = partial(self._knob_moved, index)
                knob.add_value_listener(callback)
                self._knob_callbacks.append((knob, callback))
        self.song().view.add_selected_scene_listener(self._pad_scene_changed)
        self._daw_confirmed = False
        self._last_program_request = time.monotonic()
        self._send_midi(CONNECTION_MESSAGE)
        self._send_midi(REQUEST_PROGRAM_MESSAGE)
        self._matching_set()   # elige los patrones del set abierto antes de encender los LEDs
        for index in range(8):
            self._light(index)
        self.log_message("8 PADS READY v3: DAW top 1-4 / bottom 5-8, no pending stops")

    def _pad_color(self, index, on):
        # Color propio de cada pad, teñido con el color de la seccion para saber en cual se esta.
        colors = self._patterns.get("pad_colors") or PAD_COLORS
        base = colors[index][0 if on else 1]
        tints = self._patterns.get("section_colors")
        if tints and self._current_section is not None:
            tint = tints[min(self._current_section, len(tints) - 1)]
            weight = 0.35 if on else 0.25
            base = tuple(b * (1 - weight) + (c if on else c * 0.17) * weight for b, c in zip(base, tint))
        return tuple(max(0, min(127, int(v))) for v in base)

    def _light(self, index):
        color = self._pad_color(index, self._pad_states[index]) + (32,)
        self._send_midi(LED_HEADER + (PAD_ID_TO_SYSEX_ID[PAD_NOTES[index]],) + color + (SYSEX_END,))

    def _pad_pressed(self, index, value):
        if not value or not self._matching_set():
            return
        now = time.monotonic()
        if now - self._last_press[index] < DEBOUNCE_SECONDS:
            return
        self._last_press[index] = now
        self._pad_states[index] = not self._pad_states[index]
        self._light(index)
        self._defer(self._refresh_pad_group, self._patterns["parts"][index]["group"])
        self.log_message("PAD %d %s" % (index + 1, "ON" if self._pad_states[index] else "OFF"))

    def build_midi_map(self, midi_map_handle):
        super().build_midi_map(midi_map_handle)
        import Live
        for channel in PAD_CHANNELS:
            for note in PAD_NOTES:
                try:
                    Live.MidiMap.forward_midi_note(self._c_instance.handle(), midi_map_handle, channel, note)
                except Exception as error:
                    self.log_message("forward_midi_note fallo ch=%s nota=%s: %r" % (channel, note, error))

    def receive_midi(self, midi_bytes):
        # Atiende los pads directamente (canal 10 de fabrica o 11 en DAW), sin depender del mapa del ButtonElement.
        try:
            status = midi_bytes[0]
            header = len(PROGRAM_HEADER)
            if tuple(midi_bytes[:header]) == PROGRAM_HEADER and len(midi_bytes) > header:
                self._program_reported(midi_bytes[header])
                return
            if len(midi_bytes) == 3 and (status & 0xF0) == 0x90 and (status & 0x0F) in PAD_CHANNELS and midi_bytes[1] in PAD_NOTES:
                if midi_bytes[2] > 0:
                    self._pad_pressed(PAD_NOTES.index(midi_bytes[1]), midi_bytes[2])
                return
        except Exception as error:
            self.log_message("receive_midi error: %r" % (error,))
        return super().receive_midi(midi_bytes)

    def _program_reported(self, program):
        # El teclado informa su programa: solo en el de DAW obedece a los LEDs y manda los pads por el canal 11.
        self._daw_confirmed = program == DAW_PROGRAM_BYTE
        if program != DAW_PROGRAM_BYTE:
            self.log_message("KeyLab en programa %d: cambiando al de DAW (%d)" % (program, DAW_PROGRAM_BYTE))
            self._send_midi(PROGRAM_HEADER + (DAW_PROGRAM_BYTE, SYSEX_END))
            self._send_midi(REQUEST_PROGRAM_MESSAGE)
        else:
            for index in range(8):
                self._light(index)

    def _defer(self, function, *args):
        # Live no permite cambiar el set (compas, clips, notas, play/stop) dentro de
        # una notificacion como la callback de un pad: lanza "Changes cannot be
        # triggered by notifications". Se difiere al siguiente tick.
        self.schedule_message(1, lambda *_: function(*args))

    def _stop(self, value):
        if value:
            self._pad_states = [False] * 9
            for index in range(8):
                self._light(index)
            self._defer(self._stop_everything)

    def _stop_everything(self):
        self.song().stop_all_clips(False)
        self._drum_signatures = {}
        self.song().stop_playing()

    def _play(self, value):
        if value:
            self._defer(self._start_playing)

    def _start_playing(self):
        self.song().start_playing()

    def _nav_allowed(self):
        now = time.monotonic()
        if now - self._last_nav < NAV_DEBOUNCE_SECONDS:
            return False
        self._last_nav = now
        return True

    def _section_prev(self, value):
        if value and self._matching_set() and self._nav_allowed():
            self._defer(self._go_section, -1)

    def _section_next(self, value):
        if value and self._matching_set() and self._nav_allowed():
            self._defer(self._go_section, 1)

    def _toggle_auto_arrange(self, value):
        if value and self._nav_allowed():
            self._auto_arrange = not self._auto_arrange
            self.log_message("AUTOARREGLO %s" % ("ON" if self._auto_arrange else "OFF"))

    def _toggle_pulse(self, value):
        if not value or not self._matching_set() or len(self._patterns["parts"]) < 9 or not self._nav_allowed():
            return
        self._pad_states[8] = not self._pad_states[8]
        self.log_message("PULSO %s" % ("ON" if self._pad_states[8] else "OFF"))
        self._defer(self._refresh_pad_group, self._patterns["parts"][8]["group"])

    def _section(self):
        # La escena seleccionada es la seccion; las escenas sobrantes cuentan como la ultima.
        song = self.song()
        selected = list(song.scenes).index(song.view.selected_scene)
        return min(selected, len(self._patterns["lengths"]) - 1)

    def _go_section(self, delta):
        song = self.song()
        wanted = max(0, min(len(self._patterns["lengths"]) - 1, self._section() + delta))
        if wanted != self._section() and wanted < len(song.scenes):
            song.view.selected_scene = song.scenes[wanted]

    def _name_scenes(self):
        # Escenas con el nombre de su seccion (solo las que estan en blanco).
        try:
            for scene, section in zip(self.song().scenes, self._patterns["sections"]):
                if not scene.name:
                    scene.name = section["name"]
        except Exception as error:
            self.log_message("SCENES error: %r" % (error,))

    def _selftest_step(self):
        # Autoprueba (solo si existe ~/.keylab_selftest): aprieta cada pad por el camino real, uno tras otro,
        # y mide cuanto tarda su pista en dar sonido y que nivel alcanza.
        test = self._selftest
        test["n"] += 1
        n, window = test["n"], test["window"]
        parts = self._patterns["parts"]
        if n < 0:
            return
        index, tick = divmod(n, window)
        if index >= len(parts):
            for number, (latency, level) in sorted(test["pads"].items()):
                self.log_message("SELFTEST PAD %d %-28s latencia %s nivel maximo %.3f" % (
                    number + 1, parts[number]["name"], "%d ms" % latency if latency is not None else "sin sonido", level))
            self._selftest = None
            self._pad_states = [False] * 9
            for pad in range(8):
                self._light(pad)
            self._stop_everything()
            return
        track = self._track(self._patterns["tracks"][parts[index]["group"]])
        if tick == 0:
            self._pad_states = [False] * 9
            self._stop_everything()
            test["pads"][index] = (None, 0.0)
        elif tick == window // 2:
            test["pressed"] = time.monotonic()
            self._last_press = [0.0] * 8
            self._last_nav = 0.0
            if index < 8:
                self._pad_pressed(index, 127)
            else:
                self._toggle_pulse(127)
        elif tick > window // 2:
            level = max(track.output_meter_left, track.output_meter_right)
            latency, best = test["pads"][index]
            if latency is None and level > 0.03:
                latency = (time.monotonic() - test["pressed"]) * 1000
            test["pads"][index] = (latency, max(best, level))

    def _check_program(self):
        now = time.monotonic()
        wait = PROGRAM_CHECK_SECONDS if self._daw_confirmed else PROGRAM_RETRY_SECONDS
        if now - self._last_program_request >= wait:
            self._last_program_request = now
            self._send_midi(REQUEST_PROGRAM_MESSAGE)

    def update_display(self):
        super().update_display()
        try:
            self._check_program()
        except Exception as error:
            self.log_message("PROGRAM error: %r" % (error,))
        if self._selftest is not None:
            try:
                self._selftest_step()
            except Exception as error:
                self.log_message("SELFTEST error: %r" % (error,))
                self._selftest = None
        try:
            self._reload_if_changed()
        except Exception as error:
            self.log_message("RELOAD error: %r" % (error,))
        matching = self._matching_set()
        if matching and (not self._bound_set or self._bound_patterns is not self._patterns):
            self._bound_patterns = self._patterns
            self._bind_faders()
            self._setup_routing()
            self._tune_reverbs()
            self._set_launch_quantization()
            self._prepare_guitar()
            self._set_scale()
            self._set_tempo()
            self._apply_device_setup()
            self._master_fader.connect_to(self.song().master_track.mixer_device.volume)
            self._name_scenes()
            self._current_section = 0   # al abrir no se arranca ninguna receta
            self.song().view.selected_scene = self.song().scenes[0]
            for index in range(8):
                self._light(index)
            self._apply_section_fx(0)
            self._bind_knobs()
            flag = os.path.expanduser("~/.keylab_selftest")
            if os.path.exists(flag):
                os.remove(flag)
                self._selftest = {"n": -30, "window": 80, "pads": {}}   # 3 s de espera; 8 s por pad
                self.log_message("SELFTEST iniciado")
            self.log_message("8 PADS SET BOUND: piano and guitar ready")
        self._bound_set = matching

    def _bind_faders(self):
        # Cada fader mueve el volumen de su pista; uno sin pista (o con una que no esta en el set) queda suelto.
        names = self._patterns.get("fader_tracks") or (
            list(self._patterns["tracks"]) + [self._patterns["piano_track"], self._patterns["guitar_track"]])
        names = list(names) + [None] * len(self._faders)
        for fader, name in zip(self._faders, names):
            track = self._track(name) if name else None
            if track is not None:
                fader.connect_to(track.mixer_device.volume)
            else:
                fader.release_parameter()

    def _track(self, name, patterns=None):
        # Las pistas se buscan por nombre: el orden en el set puede cambiar.
        # Si una copia del set renombro la pista, "track_aliases" del perfil da los otros nombres.
        patterns = patterns if patterns is not None else self._patterns
        aliases = (patterns or {}).get("track_aliases", {}).get(name, [])
        for wanted in [name] + list(aliases):
            for track in self.song().tracks:
                if track.name == wanted:
                    return track
        return None

    def _reload_if_changed(self):
        # El Estudio reescribe el perfil al aplicar pads: se recarga aqui, sin cerrar ni reabrir el set.
        now = time.monotonic()
        if now < self._next_reload_check:
            return
        self._next_reload_check = now + 1.0
        if pattern_stamp(self._pattern_dir) == self._pattern_stamp:
            return
        try:
            candidates, stamp = load_candidates(self._pattern_dir)
        except ValueError:
            return                                  # archivo a medio escribir: se intenta en el siguiente segundo
        old = self._patterns
        sin_faders = lambda p: {k: v for k, v in p.items() if k != "fader_tracks"}
        new = next((c for c in candidates if sin_faders(c) == sin_faders(old)), None)
        if new is not None:
            # Solo cambiaron los faders (la pantalla Faders): se reenlazan sin callar lo que suena.
            self._candidates, self._pattern_stamp, self._patterns = candidates, stamp, new
            self._bound_patterns = new
            self._bind_faders()
            self.log_message("FADERS RELOADED")
            return
        for name in old.get("tracks", []):          # lo que tocaban los pads viejos se calla
            track = self._track(name, old)
            if track is not None:
                track.stop_all_clips(False)
        self._pad_states = [False] * len(self._pad_states)
        self._candidates, self._pattern_stamp = candidates, stamp
        self._drum_signatures = {}
        self._patterns = candidates[-1]
        self._bound_patterns = None                 # update_display vuelve a enlazar faders, escenas y luces
        self.log_message("PATTERNS RELOADED")

    def _matching_set(self):
        for patterns in self._candidates:
            if all(self._track(name, patterns) is not None for name in patterns["tracks"]):
                self._patterns = patterns
                return True
        return False

    def _setup_routing(self):
        # Piano: solo canal 1 (los pads van por el 10 y no deben sonar en el piano).
        # Guitarra: entrada 1 de la interfaz, monitor activado.
        # Pistas de pads: sin armar, para que no reciban las teclas.
        try:
            for name in self._patterns["tracks"]:
                track = self._track(name)
                if track is not None and track.arm:
                    track.arm = False
            piano = self._track(self._patterns["piano_track"])
            if piano is not None:
                self._set_routing(piano, "input_routing_channel", "Ch. 1")
                piano.arm = True
            for name in self._patterns.get("key_tracks", []):
                key_track = self._track(name)
                if key_track is not None:
                    self._set_routing(key_track, "input_routing_channel", "Ch. 1")
                    key_track.arm = True
            guitar = self._track(self._patterns["guitar_track"])
            if guitar is not None:
                self._set_routing(guitar, "input_routing_type", "Ext. In")
                self._set_routing(guitar, "input_routing_channel", "1")
                guitar.current_monitoring_state = 0
                guitar.arm = True
        except Exception as error:
            self.log_message("ROUTING error: %r" % (error,))

    def _prepare_guitar(self):
        track = self._track(self._patterns["guitar_track"])
        if track is None:
            return
        try:
            present = [d.name for d in track.devices]
            wanted = [name for name in self._patterns.get("guitar_order", []) if name in present]
            for position, name in enumerate(wanted):
                devices = list(track.devices)
                found = [d for d in devices if d.name == name][0]
                if devices[position] is not found:
                    self.song().move_device(found, track, position)
            for device in track.devices:
                recipe = self._patterns.get("guitar_fx", {}).get(device.name)
                if recipe is None:
                    continue
                params = {p.name: p for p in device.parameters}
                marker, factory = recipe["marker"]
                if abs(params[marker].value - factory) > 1e-3:
                    continue
                for name, value in recipe["set"].items():
                    params[name].value = value
        except Exception as error:
            self.log_message("GUITAR error: %r" % (error,))

    def _set_tempo(self):
        try:
            song = self.song()
            if "tempo" in self._patterns and abs(song.tempo - 120.0) < 1e-6:
                song.tempo = self._patterns["tempo"]
        except Exception as error:
            self.log_message("TEMPO error: %r" % (error,))

    def _apply_device_setup(self):
        # Ajustes de dispositivos (rango de teclas, sinte de seno...) solo si siguen en el valor de fabrica.
        for entry in self._patterns.get("device_setup", []):
            try:
                track = self._track(entry["track"])
                if track is None:
                    continue
                for device in track.devices:
                    if device.name != entry["device"]:
                        continue
                    params = {p.name: p for p in device.parameters}
                    marker, factory = entry["marker"]
                    if abs(params[marker].value - factory) > 1e-3:
                        break
                    for name, value in entry["set"].items():
                        params[name].value = max(params[name].min, min(params[name].max, value))
                    break
            except Exception as error:
                self.log_message("SETUP error %s: %r" % (entry.get("track"), error))

    def _apply_section_fx(self, section):
        # Lo que cambia por seccion: envios a reverb y delay, cola de la reverb y realimentacion del delay.
        fx = self._patterns.get("section_fx")
        if not fx:
            return
        try:
            for name in fx["tracks"]:
                track = self._track(name)
                if track is None:
                    continue
                for send, key in zip(track.mixer_device.sends, ("send_a", "send_b")):
                    send.value = send.min + (send.max - send.min) * fx[key][section]
            for returned in self.song().return_tracks:
                for device in returned.devices:
                    wanted = {"Reverb": ("Decay Time", "decay"), "Delay": ("Feedback", "feedback"),
                              "Echo": ("Feedback", "feedback")}.get(device.name)
                    if wanted is None:
                        continue
                    params = {p.name: p for p in device.parameters}
                    if wanted[0] in params:
                        param = params[wanted[0]]
                        param.value = param.min + (param.max - param.min) * fx[wanted[1]][section]
        except Exception as error:
            self.log_message("SECTION FX error: %r" % (error,))

    def _set_scale(self):
        # Escala de Live en La menor (solo si sigue en el valor de fabrica Do mayor).
        try:
            song = self.song()
            if song.root_note == 0 and song.scale_name == "Major":
                song.root_note = self._patterns["root_note"]
                song.scale_name = self._patterns["scale_name"]
        except Exception as error:
            self.log_message("SCALE error: %r" % (error,))

    def _set_launch_quantization(self):
        # Con la cuantizacion de Live en 1 compas los pads tardaban hasta 3 s en sonar. Los clips
        # usan legato, asi que entran en fase aunque se lancen fuera de compas.
        try:
            import Live
            if self._patterns.get("quantization") == "none":
                wanted = pick_no_quantization(Live.Song.Quantization)
            else:
                wanted = pick_eighth_quantization(Live.Song.Quantization)
            if wanted is None:
                self.log_message("QUANTIZATION: sin corchea en %s" % ([n for n in dir(Live.Song.Quantization) if not n.startswith("_")],))
                return
            self.song().clip_trigger_quantization = wanted
        except Exception as error:
            self.log_message("QUANTIZATION error: %r" % (error,))

    def _tune_reverbs(self):
        # Solo toca reverbs que siguen en el valor de fabrica (mezcla 55 %): respeta ajustes manuales.
        try:
            for name, (decay, wet) in self._patterns.get("reverbs", {}).items():
                track = self._track(name)
                if track is None:
                    continue
                for device in track.devices:
                    if device.name != "Reverb":
                        continue
                    params = {p.name: p for p in device.parameters}
                    dry_wet, decay_time = params["Dry/Wet"], params["Decay Time"]
                    if abs(dry_wet.value - 0.55) < 1e-3:
                        dry_wet.value = dry_wet.min + (dry_wet.max - dry_wet.min) * wet
                        decay_time.value = decay_time.min + (decay_time.max - decay_time.min) * decay
        except Exception as error:
            self.log_message("REVERB error: %r" % (error,))

    def _set_routing(self, track, attribute, wanted):
        available = getattr(track, "available_" + attribute + "s")
        current = getattr(track, attribute)
        if current.display_name == wanted:
            return
        for option in available:
            if option.display_name == wanted:
                setattr(track, attribute, option)
                return
        self.log_message("ROUTING: %s no ofrece %r (hay %s)" % (
            track.name, wanted, [o.display_name for o in available]))

    def _pad_scene_changed(self):
        if self._matching_set():
            self._defer(self._enter_section)

    def _enter_section(self):
        section = self._section()
        changed = section != self._current_section
        self._current_section = section
        if changed and self._auto_arrange and self._patterns.get("auto_arrange", True):
            recipe = self._patterns["sections"][section]["recipe"]
            self._pad_states = [index in recipe for index in range(8)] + self._pad_states[8:]
        if changed:
            for index in range(8):
                self._light(index)
            self._apply_section_fx(section)
        for group in range(len(self._patterns["tracks"])):
            self._refresh_pad_group(group, section_change=changed)
        self.log_message("SECCION %s" % self._patterns["sections"][section]["name"])

    def _refresh_drum_group(self, group):
        # Pista con Drum Rack: el clip lleva siempre las notas de todos los pads y cada pad se prende o se apaga
        # quitando el silencio de su sonido en el rack. Asi lo que ya suena sigue en fase y el pad entra al instante.
        song = self.song()
        scene = self._section()
        parts = self._patterns["parts"]
        track = self._track(self._patterns["tracks"][group])
        if track is None:
            return
        rack = next((d for d in getattr(track, "devices", []) if getattr(d, "can_have_drum_pads", False)), None)
        if rack is not None:
            for note, mute in drum_mutes(parts, self._pad_states, group):
                if rack.drum_pads[note].mute != mute:
                    rack.drum_pads[note].mute = mute
        if not any(on for part, on in zip(parts, self._pad_states) if part["group"] == group):
            track.stop_all_clips(False)
            self._drum_signatures.pop(group, None)
            return
        slot = track.clip_slots[scene]
        notes = active_notes(parts, [True] * len(parts), group, scene)
        wanted_length = clip_length_for(self._patterns, group, scene)
        if slot.has_clip and abs(slot.clip.length - wanted_length) > 1e-6:
            slot.delete_clip()
        if not slot.has_clip:
            slot.create_clip(wanted_length)
            self._drum_signatures.pop(group, None)
        clip = slot.clip
        signature = (scene, wanted_length, notes)
        if self._drum_signatures.get(group) != signature:
            clip.remove_notes_extended(from_time=0.0, from_pitch=0, time_span=clip.length, pitch_span=128)
            clip.add_new_notes(tuple(MidiNoteSpecification(pitch=pitch, start_time=start, duration=duration,
                                                           velocity=velocity, mute=mute)
                                     for pitch, start, duration, velocity, mute in notes))
            clip.looping = True
            clip.name = track.name
            self._drum_signatures[group] = signature
        if not clip.is_playing:
            slot.fire()
        if not song.is_playing:
            song.start_playing()

    def _refresh_pad_group(self, group, section_change=False):
        song = self.song()
        if is_drum_group(self._patterns["parts"], group):
            self._refresh_drum_group(group)
            return
        scene = self._section()
        notes = active_notes(self._patterns["parts"], self._pad_states, group, scene)
        track = self._track(self._patterns["tracks"][group])
        if track is None:
            return
        slot = track.clip_slots[scene]
        if not notes:
            track.stop_all_clips(False)
            return
        song.signature_numerator = self._patterns["numerators"][scene]
        song.signature_denominator = 4
        wanted_length = clip_length_for(self._patterns, group, scene)
        if slot.has_clip and abs(slot.clip.length - wanted_length) > 1e-6:
            # Un clip guardado con otro largo (de una version anterior) se vuelve a crear:
            # si no, la seccion queda con silencio al final del bucle.
            slot.delete_clip()
        if not slot.has_clip:
            slot.create_clip(wanted_length)
        clip = slot.clip
        new_notes = tuple(MidiNoteSpecification(pitch=pitch, start_time=start,
                          duration=duration, velocity=velocity, mute=mute)
                          for pitch, start, duration, velocity, mute in notes)
        clip.remove_notes_extended(from_time=0.0, from_pitch=0,
                                   time_span=clip.length, pitch_span=128)
        clip.add_new_notes(new_notes)
        clip.looping = True
        # Al cambiar de seccion el clip nuevo arranca desde su inicio; al encender o apagar pads
        # dentro de una seccion entra en fase (legato) con lo que ya suena.
        restart = self._patterns.get("restart_on_press", False)
        clip.legato = False if restart else not section_change
        clip.name = " + ".join(part["name"].split(" - ", 1)[1] for part, on in zip(self._patterns["parts"], self._pad_states) if on and part["group"] == group)
        if restart or not clip.is_playing:
            slot.fire()   # al apretar un pad el clip arranca desde su inicio, sin esperar a su siguiente nota
        if not song.is_playing:
            song.start_playing()

    def _bind_knobs(self):
        try:
            self._knob_targets = perillas.resolver(
                self._patterns, self._track, list(getattr(self.song(), "return_tracks", [])), self.song())
            self.log_message("KNOBS: %s" % [len(t) for t in self._knob_targets])
        except Exception as error:
            self._knob_targets = [[] for _ in perillas.KNOB_CCS]
            self.log_message("KNOBS error: %r" % (error,))

    def _knob_moved(self, index, value):
        # Mover un parametro desde la callback MIDI es un cambio al set: se difiere como los pads.
        if self._knob_targets[index]:
            self._defer(perillas.aplicar, self._knob_targets[index], value)

    def disconnect(self):
        for button, callback in self._pad_callbacks + self._controls_callbacks + self._knob_callbacks:
            button.remove_value_listener(callback)
        view = self.song().view
        if view.selected_scene_has_listener(self._pad_scene_changed):
            view.remove_selected_scene_listener(self._pad_scene_changed)
        self._send_midi(DISCONNECTION_MESSAGE)
        super().disconnect()
