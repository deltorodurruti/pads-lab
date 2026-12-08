import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "live"))
import pads_libres as pl  # noqa: E402

SONIDOS = [{"id": "s%d" % i, "nombre": "sonido %d" % i, "categoria": "Golpes" if i == 7 else "Fondos",
            "modo": "golpe" if i == 7 else "bucle", "ruta": "/tmp/s%d.wav" % i, "fuente": "x"} for i in range(9)]
ELECCION = [{"id": "s%d" % i} for i in range(8)]
BASE = {"tracks": ["PAD 1 - Eno", "PULSO"], "lengths": [32.0, 32.0],
        "parts": [{"name": "PAD %d" % i, "group": 0, "scenes": [[], []]} for i in range(8)]
        + [{"name": "PULSO - x", "group": 1, "scenes": [[[36, 0.0, 0.1, 100, False]]] * 2}]}


class PerfilTest(unittest.TestCase):
    def test_cada_pad_va_a_su_nota_del_rack_en_la_pista_pads_y_el_pulso_se_queda(self):
        p = pl.perfil(BASE, pl.resolver(ELECCION, SONIDOS))
        self.assertEqual(p["tracks"], ["PADS", "PULSO"])
        self.assertEqual([x["pad_note"] for x in p["parts"][:8]], list(range(36, 44)))
        self.assertEqual(p["parts"][8]["group"], 1)
        self.assertNotIn("pad_note", p["parts"][8])

    def test_un_bucle_es_una_nota_que_dura_todo_el_clip_y_un_golpe_suena_a_cada_pulso(self):
        p = pl.perfil(BASE, pl.resolver(ELECCION, SONIDOS))
        self.assertEqual(p["parts"][0]["scenes"][0], [[36, 0.0, pl.LARGO, 100, False]])
        self.assertEqual(len(p["parts"][7]["scenes"][1]), int(pl.LARGO))
        self.assertEqual(p["group_lengths"], {"0": pl.LARGO})

    def test_los_faders_de_pistas_de_pads_viejas_pasan_a_pads_una_sola_vez(self):
        partes = BASE["parts"][:8] + [dict(BASE["parts"][8], group=2)]            # el pulso es el grupo de PULSO
        base = dict(BASE, tracks=["PAD 1 - Eno", "PAD 2 - Eno", "PULSO"], parts=partes,
                    fader_tracks=["PIANO", "PAD 1 - Eno", "PAD 2 - Eno", "PULSO"])
        p = pl.perfil(base, pl.resolver(ELECCION, SONIDOS))
        self.assertEqual(p["fader_tracks"], ["PIANO", "PADS", None, "PULSO"])

    def test_sin_la_pista_del_pulso_en_el_set_el_perfil_queda_solo_con_pads(self):
        p = pl.perfil(BASE, pl.resolver(ELECCION, SONIDOS), pistas=["1-MIDI", "PADS"])
        self.assertEqual(p["tracks"], ["PADS"])
        self.assertEqual(len(p["parts"]), 8)

    def test_todos_los_estilos_tienen_8_pads_y_un_tempo_valido(self):
        for e in pl.ESTILOS:
            self.assertEqual(len(e["pads"]), 8, e["nombre"])
            self.assertTrue(40 <= e["tempo"] <= 200, e["nombre"])

    def test_la_base_no_se_modifica(self):
        antes = json.dumps(BASE, sort_keys=True)
        pl.perfil(BASE, pl.resolver(ELECCION, SONIDOS))
        self.assertEqual(json.dumps(BASE, sort_keys=True), antes)


class EstilosTest(unittest.TestCase):
    def test_un_estilo_se_arma_por_el_comienzo_del_nombre_y_sin_los_8_no_aparece(self):
        sonidos = [dict(SONIDOS[0], id="h%d" % i, nombre=n) for i, n in enumerate(
            ["Dirty Herbie Chords 73 bpm", "Underwater Synth Progression", "Phasersynth F 80 bpm", "Noise Tape Floor",
             "Slow Hop 80 bpm", "Break Phenom 84 bpm", "Shaker Ambient 80 bpm", "Vinyl Dirt 1"])]
        e = pl.estilos(sonidos)
        self.assertEqual([x["nombre"] for x in e], ["Homeshake (lo-fi de dormitorio)"])
        self.assertEqual([p["id"] for p in e[0]["pads"]], ["h%d" % i for i in range(8)])
        self.assertEqual(e[0]["tempo"], 84)
        self.assertEqual(pl.estilos(sonidos[:7]), [])

    @unittest.skipUnless(os.path.exists(os.path.join(pl.MUESTRAS, "Pads Lab", "cs80_32.25s_re-menor.wav")),
                         "faltan los sonidos generados (python3 sonidos/generar.py)")
    def test_los_fondos_largos_se_arman_con_la_biblioteca_real_y_van_primero(self):
        nombres = [e["nombre"] for e in pl.estilos(pl.biblioteca())]
        pegasus = ["Vangelis (Project Pegasus)", "Cine oscuro (Project Pegasus)"]
        if os.path.isdir(os.path.join(pl.MUESTRAS, "Pads Lab", "Descargas", "99Sounds Project Pegasus")):
            self.assertEqual(nombres[:2], pegasus)
        self.assertEqual([n for n in nombres if n not in pegasus][:2],
                         ["Fondos de cine (Vangelis)", "Fondos con piano y flauta"])

    def test_la_perilla_1_sube_y_baja_la_velocidad_y_las_viejas_se_quitan(self):
        base = dict(BASE, knobs=[{"targets": [{"track": "PADS 1-4 - Glitch", "device": "Drift", "param": "LP Freq"}]}] * 8)
        knobs = pl.perfil(base, pl.resolver(ELECCION, SONIDOS))["knobs"]
        self.assertEqual(len(knobs), 1)
        self.assertEqual(knobs[0]["targets"], [{"song": "tempo", "bpm": [60, 160]}])

    def test_el_tempo_del_estilo_va_al_perfil(self):
        self.assertEqual(pl.perfil(dict(BASE, tempo=60), pl.resolver(ELECCION, SONIDOS), 84)["tempo"], 84)
        self.assertEqual(pl.perfil(dict(BASE, tempo=60), pl.resolver(ELECCION, SONIDOS))["tempo"], 60)


class ResolverTest(unittest.TestCase):
    def test_rechaza_menos_de_8_pads_un_id_desconocido_y_un_modo_raro(self):
        with self.assertRaises(ValueError):
            pl.resolver(ELECCION[:7], SONIDOS)
        with self.assertRaises(ValueError):
            pl.resolver(ELECCION[:7] + [{"id": "nada"}], SONIDOS)
        with self.assertRaises(ValueError):
            pl.resolver(ELECCION[:7] + [{"id": "s7", "modo": "arpegio"}], SONIDOS)

    def test_el_modo_elegido_manda_sobre_el_de_la_biblioteca(self):
        pads = pl.resolver(ELECCION[:7] + [{"id": "s7", "modo": "bucle"}], SONIDOS)
        self.assertEqual(pads[7]["modo"], "bucle")

    def test_las_descargas_se_ordenan_por_el_nombre(self):
        self.assertEqual(pl.categoria_por_nombre("ambi_drone.flac"), "Fondos")
        self.assertEqual(pl.categoria_por_nombre("loop_amen.flac"), "Ritmos")
        self.assertEqual(pl.categoria_por_nombre("drum_snare_hard.flac"), "Golpes")
        self.assertEqual(pl.categoria_por_nombre("misc_burp.flac"), "Efectos")
        # lo que se baja de Freesound o Looperman: flautas, pianos y cuerdas son fondos; con bpm, ritmos
        self.assertEqual(pl.categoria_por_nombre("Flute Long C.mp3"), "Fondos")
        self.assertEqual(pl.categoria_por_nombre("looperman-l-123-sad-piano-90bpm.wav"), "Fondos")
        self.assertEqual(pl.categoria_por_nombre("Strings/cinematic swell.ogg"), "Fondos")
        self.assertEqual(pl.categoria_por_nombre("Drums 92bpm dusty.wav"), "Ritmos")
        self.assertTrue({".mp3", ".ogg"} <= set(pl.EXTENSIONES))
        # el nombre del archivo manda sobre las carpetas del paquete
        self.assertEqual(pl.categoria_por_nombre("Music Loops/Drum Oneshots/Kicks/Monosounds - Kick - 010 - G.wav"), "Golpes")
        self.assertEqual(pl.categoria_por_nombre("Project Pegasus/Instruments/Didgeridoo.wav"), "Fondos")
        self.assertEqual(pl.categoria_por_nombre("Bass City/Samples/Korg Poly-800/Juicy/Juicy-a2.wav"), "Golpes")
        # por comienzo de palabra, no por pedazos
        self.assertEqual(pl.categoria_por_nombre("Sharp Snare 01.wav"), "Golpes")
        self.assertEqual(pl.categoria_por_nombre("Chat Room Noise.wav"), "Efectos")
        self.assertEqual(pl.categoria_por_nombre("Spade Lead Hit.wav"), "Fondos")             # «lead»
        self.assertEqual(pl.categoria_por_nombre("bd_haus.flac"), "Golpes")
        self.assertEqual(pl.categoria_por_nombre("Hihat Closed.wav"), "Golpes")

    def test_por_omision_da_8_pads_sin_repetir_familia(self):
        sonidos = SONIDOS + [dict(SONIDOS[0], id="dup", nombre="sonido 0 bis")]
        elegidos = pl.por_omision(sonidos)
        self.assertEqual(len(elegidos), 8)
        self.assertNotIn("dup", [e["id"] for e in elegidos[:5]])


class AplicarTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.perfil = os.path.join(self.dir, "patterns_vrioon.json")
        with open(self.perfil, "w") as f:
            json.dump(BASE, f)
        self.cmds = []
        self.transpuesto = lambda kw: kw["transpose"]
        self.ajuste = mock.Mock(return_value=3)

    def falso(self, pistas, leido=None):
        def cmd(nombre, **kw):
            self.cmds.append((nombre, kw))
            if nombre == "get_session_info":
                return {"track_count": len(pistas)}
            if nombre == "get_track_info":
                return {"name": pistas[kw["track_index"]], "is_midi_track": True, "devices": [{"name": "x"}, {"name": "y"}],
                        "clip_slots": [{"has_clip": True}, {"has_clip": False}]}
            if nombre == "search_browser":
                return {"matches": [{"name": "otro.wav", "uri": "u:otro"}, {"name": kw["query"] + ".wav", "uri": "u:" + kw["query"]}]}
            if nombre == "drum_pad_setup":
                return {"file": leido(kw["note"]) if leido else "/tmp/s%d.wav" % (kw["note"] - 36),
                        "transpose": self.transpuesto(kw)}
            return {}
        return cmd

    def aplicar(self, pistas, leido=None, tono=None):
        with mock.patch.object(pl, "PERFIL", self.perfil), mock.patch.object(pl, "biblioteca", return_value=SONIDOS), \
                mock.patch.object(pl, "ELECCION", os.path.join(self.dir, "pads_libres.json")), \
                mock.patch.object(pl.tonalidad, "ajuste", self.ajuste), \
                mock.patch.object(pl.puente, "cmd", side_effect=self.falso(pistas, leido)):
            return pl.aplicar(ELECCION, log=lambda *_: None, tono=tono)

    def test_los_fondos_se_afinan_al_tono_elegido_y_los_golpes_no(self):
        self.aplicar(["PADS"], tono="mi menor")
        afinados = [kw["transpose"] for n, kw in self.cmds if n == "drum_pad_setup"]
        self.assertEqual(afinados, [3] * 7 + [0])                       # el pad 8 es un golpe
        self.ajuste.assert_any_call("/tmp/s0.wav", (4, "menor"), "sonido 0")

    def test_sin_tono_se_afina_a_re_menor(self):
        self.aplicar(["PADS"])
        self.assertEqual(self.ajuste.call_args[0][1], (2, "menor"))

    def test_un_tono_que_no_es_mayor_ni_menor_se_rechaza_antes_de_tocar_live(self):
        for tono in ("re dórico", "cualquier cosa", 5):
            with self.assertRaises(ValueError):
                self.aplicar(["PADS"], tono=tono)
        self.assertEqual(self.cmds, [])

    def test_si_live_no_deja_el_pad_afinado_avisa_y_sigue_con_los_demas(self):
        self.transpuesto = lambda kw: 0.0
        avisos = []
        with mock.patch.object(pl, "PERFIL", self.perfil), mock.patch.object(pl, "biblioteca", return_value=SONIDOS), \
                mock.patch.object(pl, "ELECCION", os.path.join(self.dir, "pads_libres.json")), \
                mock.patch.object(pl.tonalidad, "ajuste", self.ajuste), \
                mock.patch.object(pl.puente, "cmd", side_effect=self.falso(["PADS"])):
            pl.aplicar(ELECCION, log=avisos.append)
        self.assertEqual(len([a for a in avisos if "no quedó afinado" in a]), 7)
        self.assertTrue(os.path.exists(os.path.join(self.dir, "pads_libres.json")))      # se terminó de aplicar

    def test_un_archivo_que_no_se_puede_escuchar_queda_sin_afinar(self):
        self.ajuste.side_effect = ValueError("no es un WAV")
        self.aplicar(["PADS"])
        self.assertEqual({kw["transpose"] for n, kw in self.cmds if n == "drum_pad_setup"}, {0})

    def test_crea_la_pista_pads_carga_los_8_y_escribe_el_perfil_con_respaldo(self):
        r = self.aplicar(["GUITARRA", "PULSO"])
        self.assertEqual(r["pista"], 2)
        self.assertIn(("set_track_name", {"track_index": 2, "name": "PADS"}), self.cmds)
        cargas = [kw for n, kw in self.cmds if n == "drum_pad_load"]
        self.assertEqual([c["note"] for c in cargas], list(range(36, 44)))
        self.assertEqual(cargas[0]["item_uri"], "u:s0")                    # el archivo exacto, no el primero que aparece
        with open(self.perfil) as f:
            self.assertEqual(json.load(f)["tracks"], ["PADS", "PULSO"])
        self.assertTrue(any(n.startswith("patterns_vrioon.json.bak-antes-padslibres-") for n in os.listdir(self.dir)))
        with open(os.path.join(self.dir, "pads_libres.json")) as f:
            self.assertEqual([p["id"] for p in json.load(f)], ["s%d" % i for i in range(8)])

    def test_un_tempo_raro_se_rechaza_antes_de_tocar_live(self):
        with mock.patch.object(pl, "PERFIL", self.perfil), mock.patch.object(pl, "biblioteca", return_value=SONIDOS), \
                mock.patch.object(pl.puente, "cmd", side_effect=self.falso(["PADS"])):
            with self.assertRaises(ValueError):
                pl.aplicar(ELECCION, log=lambda *_: None, tempo=500)
        self.assertEqual(self.cmds, [])

    def test_usa_la_pista_pads_que_ya_existe(self):
        self.aplicar(["PADS", "PULSO"])
        self.assertNotIn("create_midi_track", [n for n, _ in self.cmds])

    def test_con_8_pistas_y_sin_pads_no_toca_nada(self):
        with self.assertRaisesRegex(RuntimeError, "8 pistas"):
            self.aplicar(["P%d" % i for i in range(8)])
        self.assertNotIn("drum_pad_load", [n for n, _ in self.cmds])

    def test_con_8_pistas_reusa_la_primera_pista_de_pads_vieja_vaciada(self):
        r = self.aplicar(["GUITARRA", "PAD 1 - Eno", "PULSO", "P3", "P4", "P5", "P6", "P7"])
        self.assertEqual(r["pista"], 1)
        hechos = [(n, kw) for n, kw in self.cmds if n in ("delete_clip", "delete_device", "set_track_name")]
        self.assertEqual(hechos, [("delete_clip", {"track_index": 1, "clip_index": 0}),
                                  ("delete_device", {"track_index": 1, "device_index": 1}),
                                  ("delete_device", {"track_index": 1, "device_index": 0}),
                                  ("set_track_name", {"track_index": 1, "name": "PADS"})])
        self.assertNotIn("create_midi_track", [n for n, _ in self.cmds])

    def test_si_live_deja_otro_archivo_en_un_pad_falla_y_no_escribe_el_perfil(self):
        with self.assertRaisesRegex(RuntimeError, "pad 3"):
            self.aplicar(["PADS"], leido=lambda nota: "/tmp/otro.wav" if nota == 38 else "/tmp/s%d.wav" % (nota - 36))
        with open(self.perfil) as f:
            self.assertEqual(json.load(f)["tracks"], BASE["tracks"])
        self.assertFalse(os.path.exists(os.path.join(self.dir, "pads_libres.json")))


if __name__ == "__main__":
    unittest.main()
