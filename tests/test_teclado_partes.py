"""Pruebas aisladas del aplicador de partes del teclado.

El falso de Live conserva el estado de las pistas y registra cada comando; no
abre el puente real ni escribe en la biblioteca de Ableton.
"""
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "live"))
import puente  # noqa: E402
import instrumentos_live  # noqa: E402
import teclado_partes  # noqa: E402


def sonido_catalogo(origen, modelo=None):
    with open(os.path.join(os.path.dirname(__file__), "..", "app", "data", "instrumentos.json"), encoding="utf-8") as f:
        catalogo = json.load(f)
    return next(x for x in catalogo.values() if x.get("origen") == origen and modelo in (None, x.get("modelo")))


class LiveFalso:
    def __init__(self, nombres=None, midi=None, dispositivos=None, set_path="copia.als"):
        self.nombres = nombres or ["PIANO", "OTRA", "PULSO"]
        self.midi = midi if midi is not None else [True] * len(self.nombres)
        self.dispositivos = dispositivos or [[{"name": "Piano viejo", "class_name": "InstrumentDevice"}],
                                             [{"name": "Pad", "class_name": "InstrumentDevice"}],
                                             [{"name": "Drum Rack", "class_name": "DrumGroupDevice"}]]
        self.params = {}
        self.log = []
        self.set_path = set_path
        self._tmp = None

    def __call__(self, comando, **k):
        self.log.append((comando, dict(k)))
        if comando == "get_session_info":
            return {"set_path": self.set_path, "track_count": len(self.nombres)}
        if comando == "get_track_info":
            i = k["track_index"]
            return {"name": self.nombres[i], "is_midi_track": self.midi[i],
                    "devices": list(self.dispositivos[i])}
        if comando == "get_track_routing":
            return {"monitoring": 0, "input_routing_type": "KeyLab_Essential_8Pads Input (KL Essential 61 mk3 (MIDI))",
                    "available_input_routing_types": [{"display_name": "KeyLab_Essential_8Pads Input (KL Essential 61 mk3 (MIDI))"}]}
        if comando == "get_browser_items_at_path":
            return {"items": [{"name": "Analog Lab V", "uri": "query:plugin:Analog Lab V"},
                               {"name": "Piano - Intimo (lo-fi).adg", "uri": "query:user:Piano"}]}
        if comando == "load_browser_item":
            i = k["track_index"]
            if "MidiFx#Pitch" in k["item_uri"]:
                self.dispositivos[i].insert(0, {"name": "Pitch", "class_name": "MidiPitcher"})
            else:
                nuevo = {"name": "Analog Lab V", "class_name": "PluginDevice"}
                # Live cambia el instrumento en su lugar y conserva los efectos MIDI y de audio.
                pos = next((j for j, d in enumerate(self.dispositivos[i])
                            if d.get("class_name") == "InstrumentDevice" or d.get("class_name") == "PluginDevice"), None)
                if pos is None:
                    self.dispositivos[i].append(nuevo)
                else:
                    self.dispositivos[i][pos] = nuevo
            return {}
        if comando == "get_device_parameters":
            i, d = k["track_index"], k["device_index"]
            name = self.dispositivos[i][d]["name"]
            values = self.params.setdefault((i, d), {"Lowest": 0, "Range": 127, "Mode": 0})
            return {"parameters": [{"name": n, "value": v, "min": 0, "max": 127} for n, v in values.items()]}
        if comando == "set_device_parameter":
            self.params.setdefault((k["track_index"], k["device_index"]), {})[k["parameter"]] = k["value"]
            return {}
        if comando == "set_track_routing":
            return {}
        if comando == "set_track_monitoring":
            return {}
        if comando == "search_browser":
            return {"matches": []}
        if comando == "delete_device":
            del self.dispositivos[k["track_index"]][k["device_index"]]
            return {}
        raise AssertionError("comando inesperado: " + comando)


class TecladoPartesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.piano = sonido_catalogo("plugin_auv2", "Analog Lab V")
        self.estado = {"modo": "dividir", "corte": 60,
                       "parteA": {"pista": "PIANO", "sonido": self.piano["id"]},
                       "parteB": {"pista": "OTRA", "sonido": self.piano["id"]}}

    def tearDown(self):
        self.tmp.cleanup()

    def test_la_pista_de_los_pads_nunca_es_una_parte_del_teclado(self):
        pistas = [{"name": "PADS", "is_midi_track": True}, {"name": "1-MIDI", "is_midi_track": True}]
        for estado in ({"modo": "una", "corte": 60, "parteA": {"pista": "PADS", "sonido": "x"}, "parteB": None},
                       {"modo": "dividir", "corte": 60, "parteA": {"pista": "1-MIDI", "sonido": "x"}, "parteB": {"pista": "PADS", "sonido": "y"}}):
            with self.assertRaisesRegex(ValueError, "pads"):
                teclado_partes.validar(estado, pistas, forzar=True)

    def test_rangos_dividir_en_60(self):
        self.assertEqual(teclado_partes.rangos("dividir", 60), ((0, 59), (60, 67)))

    def test_rangos_superponer_pasan_todo(self):
        self.assertEqual(teclado_partes.rangos("superponer", 60), ((0, 127), (0, 127)))

    def test_rangos_una_parte(self):
        self.assertEqual(teclado_partes.rangos("una", 60), ((0, 127), None))

    def test_corte_acepta_bordes_y_rechaza_fuera_o_no_entero(self):
        pistas = [{"name": "PIANO", "is_midi_track": True, "devices": []}]
        for corte in (37, 96):
            estado = {"modo": "una", "corte": corte,
                      "parteA": {"pista": "PIANO", "sonido": self.piano["id"]}, "parteB": None}
            teclado_partes.validar(estado, pistas)
        for corte in (36, 35, 97, 60.0, True):
            estado = {**self.estado, "modo": "una", "corte": corte, "parteB": None}
            with self.assertRaisesRegex(ValueError, "corte"):
                teclado_partes.validar(estado, pistas)

    def test_parte_b_no_puede_repetir_ser_no_midi_o_usar_pads(self):
        pistas = [{"name": "PIANO", "is_midi_track": True, "devices": []},
                  {"name": "PULSO", "is_midi_track": True, "devices": []},
                  {"name": "AUDIO", "is_midi_track": False, "devices": []}]
        for nombre, midi in (("PIANO", True), ("PULSO", True), ("AUDIO", False)):
            estado = {**self.estado, "parteB": {**self.estado["parteB"], "pista": nombre}}
            pistas[1]["name"], pistas[1]["is_midi_track"] = nombre, midi
            with self.assertRaises(ValueError):
                teclado_partes.validar(estado, pistas)
        estado = {**self.estado, "parteB": {**self.estado["parteB"], "pista": "PULSO"}}
        pistas[1].update(name="PULSO", is_midi_track=True)
        teclado_partes.validar(estado, pistas, forzar=True)

    def test_pista_guardada_que_ya_no_existe_se_rechaza_sin_tocar_live(self):
        pistas = [{"name": "PIANO", "is_midi_track": True, "devices": []}]
        with self.assertRaisesRegex(ValueError, "no existe"):
            teclado_partes.validar(self.estado, pistas)

    def test_aplicar_registra_foto_carga_pitch_parametros_ruteo_y_monitoreo_en_orden(self):
        live = LiveFalso()
        with patch.object(puente, "cmd", side_effect=live), patch.object(instrumentos_live, "RESPALDOS", self.tmp.name):
            resultado = teclado_partes.aplicar(self.estado, log=lambda _: None)
        nombres = [x[0] for x in live.log]
        foto = nombres.index("get_device_parameters")
        carga = nombres.index("load_browser_item")
        pitch = [i for i, x in enumerate(live.log) if x[0] == "load_browser_item" and "Pitch" in str(x[1])][0]
        param = nombres.index("set_device_parameter")
        ruteo = nombres.index("set_track_routing")
        monitor = nombres.index("set_track_monitoring")
        self.assertLess(foto, carga)
        self.assertLess(carga, pitch)
        self.assertLess(pitch, param)
        self.assertLess(param, ruteo)
        self.assertLess(ruteo, monitor)
        self.assertEqual(resultado["partes"][0]["lowest"], 0)
        self.assertEqual(resultado["partes"][1]["range"], 67)

    def test_pitch_en_otra_posicion_avisa_y_no_se_duplica(self):
        live = LiveFalso(dispositivos=[[{"name": "Instrumento", "class_name": "InstrumentDevice"},
                                        {"name": "Pitch", "class_name": "MidiPitcher"}],
                                       [{"name": "Instrumento", "class_name": "InstrumentDevice"}],
                                       [{"name": "Drum", "class_name": "DrumGroupDevice"}]])
        avisos = []
        with patch.object(puente, "cmd", side_effect=live), patch.object(instrumentos_live, "RESPALDOS", self.tmp.name):
            teclado_partes.aplicar(self.estado, log=avisos.append)
        self.assertEqual(sum(d["name"] == "Pitch" for d in live.dispositivos[0]), 1)
        self.assertTrue(any("posición" in x for x in avisos))

    def test_live_cerrado_da_error_claro_y_un_set_sin_guardar_se_acepta(self):
        with patch.object(puente, "cmd", side_effect=puente.PuenteCerrado("Live cerrado")):
            with self.assertRaisesRegex(puente.PuenteCerrado, "Live cerrado"):
                teclado_partes.aplicar(self.estado)
        # Se puede tocar cualquier set: uno sin guardar ya no se rechaza antes de empezar
        with patch.object(puente, "cmd", side_effect=LiveFalso(set_path="")), patch.object(instrumentos_live, "RESPALDOS", self.tmp.name):
            teclado_partes.aplicar(self.estado, log=lambda _: None)

    def test_aplicar_falla_si_la_lectura_de_pitch_no_coincide(self):
        class LiveNoGuarda(LiveFalso):
            def __call__(self, comando, **k):
                if comando == "set_device_parameter" and k["parameter"] == "Range":
                    self.log.append((comando, dict(k)))
                    return {}
                return super().__call__(comando, **k)

        live = LiveNoGuarda()
        with patch.object(puente, "cmd", side_effect=live), patch.object(instrumentos_live, "RESPALDOS", self.tmp.name):
            with self.assertRaisesRegex(RuntimeError, "parámetros de Pitch"):
                teclado_partes.aplicar(self.estado)

    def test_deshacer_borra_solo_lo_anadido_y_restaura_parametros_sin_undo(self):
        live = LiveFalso()
        with patch.object(puente, "cmd", side_effect=live), patch.object(instrumentos_live, "RESPALDOS", self.tmp.name):
            teclado_partes.aplicar(self.estado, log=lambda _: None)
            with self.assertRaisesRegex(RuntimeError, "Pad"):
                teclado_partes.deshacer(log=lambda _: None)
        self.assertNotIn("undo", [x[0] for x in live.log])

    def test_carga_en_lugar_si_falla_vacia_y_reintenta_al_final(self):
        fallo = instrumentos_live.Fallo("no entra en lugar")
        with patch.object(teclado_partes, "_catalogo", return_value={"x": {"origen": "plugin_vst3", "modelo": "Analog Lab V", "ruta_plugin": "Arturia"}}), \
             patch.object(teclado_partes, "_sonido_uri", return_value="uri"), \
             patch.object(teclado_partes, "_cargar", side_effect=[fallo, None]) as cargar, \
             patch.object(teclado_partes.cadena, "vaciar_pista") as vaciar, \
             patch.object(puente, "cmd", return_value={"devices": [{"name": "Otro"}]}):     # nunca el Live real
            teclado_partes._cargar_sonido({"sonido": "x"}, 2, None, lambda _: None)
        self.assertEqual(cargar.call_args_list[0].kwargs["en_lugar"], True)
        self.assertEqual(cargar.call_args_list[1].kwargs["en_lugar"], False)
        vaciar.assert_called_once_with(2)

    def test_los_pianos_de_la_biblioteca_cargan_desde_la_carpeta_de_pianos(self):
        catalogo = {"a": {"origen": "piano_otro", "modelo": "Piano - Yamaha CF3 Maestro"},
                    "b": {"origen": "piano_propuesta", "modelo": "Piano - Intimo (lo-fi)"},
                    "c": {"origen": "guitarra_paleta", "modelo": "Durutti Column - limpio Roland JC"}}
        with patch.object(teclado_partes, "_catalogo", return_value=catalogo), \
                patch.object(teclado_partes, "uri_de", side_effect=lambda tipo, nombre: "uri:%s:%s" % (tipo, nombre)):
            self.assertEqual(teclado_partes._sonido_uri("a"), "uri:piano:Piano - Yamaha CF3 Maestro")
            self.assertEqual(teclado_partes._sonido_uri("b"), "uri:piano:Piano - Intimo (lo-fi)")
            with self.assertRaises(ValueError):
                teclado_partes._sonido_uri("c")

    def test_un_lazo_se_genera_en_la_tonalidad_pedida(self):
        item = {"id": "coro", "nombre": "Coro", "origen": "pad_lazo"}
        with patch.object(teclado_partes, "_catalogo", return_value={"coro": item}), \
             patch.object(teclado_partes.generar, "generar", return_value={"coro": "/tmp/coro.wav"}) as generar_mock:
            uri = teclado_partes._sonido_uri("coro", tono="fa mayor")
        generar_mock.assert_called_once()
        self.assertEqual(generar_mock.call_args.kwargs["tono"].pc, 5)
        self.assertIn("coro.wav", uri)

    def test_glitch_carga_los_tres_en_orden(self):
        item = {"nombre": "Glitch", "origen": "pad_glitch"}
        with patch.object(teclado_partes, "_catalogo", return_value={"g": item}), \
             patch.object(teclado_partes.cadena, "vaciar_pista"), \
             patch.object(teclado_partes.cadena, "cargar") as cargar, \
             patch.object(teclado_partes.cadena, "fijar"):
            teclado_partes._cargar_sonido({"sonido": "g"}, 1, None, lambda _: None)
        self.assertEqual([x.args[2] for x in cargar.call_args_list], ["Drift", "Hysteresis", "Fracture"])

    def _con_pista(self, dispositivos):
        live = LiveFalso(nombres=["PIANO"], dispositivos=[[{"name": n, "class_name": c} for n, c in dispositivos]])
        return live

    def test_el_mismo_sonido_no_se_vuelve_a_cargar_ni_borra_efectos(self):
        live = self._con_pista([("Pitch", "MidiPitcher"), ("Piano - Steinway B de cola", "InstrumentGroupDevice"), ("Reverb", "Reverb")])
        cat = {"s": {"origen": "ableton_user_library", "nombre": "Piano - Steinway B de cola", "modelo": "Piano - Steinway B de cola"}}
        with patch.object(puente, "cmd", side_effect=live), patch.object(teclado_partes, "_catalogo", return_value=cat), \
                patch.object(teclado_partes, "_cargar") as cargar, patch.object(teclado_partes.cadena, "vaciar_pista") as vaciar:
            teclado_partes._cargar_sonido({"sonido": "s"}, 0, None, lambda _: None)
        cargar.assert_not_called()
        vaciar.assert_not_called()

    def test_cambiar_un_glitch_por_otro_instrumento_limpia_sus_efectos(self):
        live = self._con_pista([("Pitch", "MidiPitcher"), ("Drift", "Drift"), ("Hysteresis", "AuPluginDevice"), ("Fracture", "AuPluginDevice")])
        cat = {"f": {"origen": "ableton_user_library", "nombre": "Flauta", "modelo": "Flauta"}}
        with patch.object(puente, "cmd", side_effect=live), patch.object(teclado_partes, "_catalogo", return_value=cat), \
                patch.object(teclado_partes, "_sonido_uri", return_value="uri:flauta"), \
                patch.object(teclado_partes, "_cargar") as cargar, patch.object(teclado_partes.cadena, "vaciar_pista") as vaciar:
            teclado_partes._cargar_sonido({"sonido": "f"}, 0, None, lambda _: None)
        vaciar.assert_called_once_with(0)
        cargar.assert_called_once_with(0, "uri:flauta", "Flauta", en_lugar=False)

    def _foto(self, dispositivos):
        ruta = os.path.join(self.tmp.name, "foto.json")
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump({str(i): {"name": n, "class": c, "params": [{"name": "P", "value": i}]} for i, (n, c) in enumerate(dispositivos)}, f)
        return [{"pista": "PIANO", "indice": 0, "ruta": ruta}]

    def test_deshacer_reconstruye_la_cadena_entera_de_la_foto(self):
        live = self._con_pista([("Pitch", "MidiPitcher"), ("Flauta", "InstrumentGroupDevice"), ("Hysteresis", "AuPluginDevice")])
        original = [("Pitch", "MidiPitcher"), ("Drift", "Drift"), ("Hysteresis", "AuPluginDevice"), ("Fracture", "AuPluginDevice"),
                    ("Channel EQ", "ChannelEq"), ("flauta_cinta_14s", "OriginalSimpler")]
        fotos = self._foto(original)

        def cmd(comando, **k):
            if comando == "search_browser":
                tabla = {"Channel EQ": ("Channel EQ", "query:AudioFx#Channel%20EQ"), "flauta_cinta_14s": ("flauta_cinta_14s.wav", "query:UserLibrary#Samples:x.wav")}
                n, uri = tabla.get(k["query"], (None, None))
                return {"matches": [{"name": n, "uri": uri}] if n else []}
            if comando == "get_track_info" and cargas:
                return {"name": "PIANO", "devices": [{"name": n} for n, _ in original]}
            return live(comando, **k)
        cargas = []
        restaurados = []
        with patch.object(puente, "cmd", side_effect=cmd), patch.object(teclado_partes, "_catalogo", return_value={}), \
                patch.object(teclado_partes, "_cargar", side_effect=lambda i, uri, nombre, en_lugar: cargas.append((uri, nombre, en_lugar))), \
                patch.object(teclado_partes.cadena, "vaciar_pista") as vaciar, \
                patch.object(teclado_partes, "_restaurar_parametros", side_effect=lambda p, i, ps: restaurados.append((i, ps[0]["value"]))):
            teclado_partes.deshacer(fotos, log=lambda _: None)
        vaciar.assert_called_once_with(0)
        self.assertEqual(cargas, [("query:MidiFx#Pitch", "Pitch", False), (teclado_partes.cadena.URI_DRIFT, "Drift", False),
                                  (teclado_partes.cadena.URI_HYSTERESIS, "Hysteresis", False),
                                  (teclado_partes.cadena.URI_FRACTURE, "Fracture", False),
                                  ("query:AudioFx#Channel%20EQ", "Channel EQ", False),
                                  ("query:UserLibrary#Samples:x.wav", "flauta_cinta_14s", False)])
        self.assertEqual(restaurados, [(i, i) for i in range(6)])
        self.assertNotIn("undo", [x[0] for x in live.log])

    def test_deshacer_no_toca_nada_si_un_dispositivo_no_se_puede_encontrar(self):
        live = self._con_pista([("Pitch", "MidiPitcher"), ("Flauta", "InstrumentGroupDevice")])
        fotos = self._foto([("Pitch", "MidiPitcher"), ("Cosa rara", "InstrumentGroupDevice")])
        with patch.object(puente, "cmd", side_effect=live), patch.object(teclado_partes, "_catalogo", return_value={}), \
                patch.object(teclado_partes, "_cargar") as cargar, patch.object(teclado_partes.cadena, "vaciar_pista") as vaciar:
            with self.assertRaisesRegex(RuntimeError, "Cosa rara"):
                teclado_partes.deshacer(fotos, log=lambda _: None)
        vaciar.assert_not_called()
        cargar.assert_not_called()


if __name__ == "__main__":
    unittest.main()
