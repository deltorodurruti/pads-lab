import os
import sqlite3
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "audio"))
import diagnostico_mic as dm  # noqa: E402

AUDIO = {"SPAudioDataType": [{"_items": [
    {"_name": "Built-in Output", "coreaudio_device_output": 2},
    {"_name": "USB Advanced Audio Device", "coreaudio_device_input": 2, "coreaudio_device_srate": 48000,
     "coreaudio_device_manufacturer": "C-Media Electronics Inc.", "coreaudio_device_transport": "coreaudio_device_type_usb"},
    {"_name": "Scarlett 4i4 USB", "coreaudio_device_input": 6, "coreaudio_default_audio_input_device": "spaudio_yes"},
]}]}
USB = {"SPUSBDataType": [{"_name": "hub", "_items": [
    {"_name": "USB Advanced Audio Device", "vendor_id": "0x0d8c  (C-MEDIA ELECTRONICS INC.)", "product_id": "0x016c"}]}]}


class DiagnosticoMicTest(unittest.TestCase):
    def test_entradas_ignora_salidas_y_marca_la_por_defecto(self):
        lista = dm.entradas(AUDIO)
        self.assertEqual([d["nombre"] for d in lista], ["USB Advanced Audio Device", "Scarlett 4i4 USB"])
        self.assertTrue(lista[0]["usb"])
        self.assertTrue(lista[1]["por_defecto"])

    def test_detecta_el_cmedia_generico_anidado_en_un_hub(self):
        self.assertTrue(dm.usb_cmedia_generico(USB))
        self.assertFalse(dm.usb_cmedia_generico({"SPUSBDataType": [{"vendor_id": "0x1235", "product_id": "0x8212"}]}))

    def test_sin_permiso_no_se_confunde_con_cuelgue(self):
        err = "Failed to create AV capture input device: Cannot use USB Advanced Audio Device"
        self.assertEqual(dm.clasificar_captura(None, err, True), "sin_permiso")
        self.assertEqual(dm.clasificar_captura(None, "", True), "no_responde")
        self.assertEqual(dm.clasificar_captura(0, "", False), "ok")
        self.assertEqual(dm.clasificar_captura(1, "otro", False), "error")

    def test_lee_niveles_de_volumedetect(self):
        err = "[Parsed_volumedetect_0] mean_volume: -36.5 dB\n[Parsed_volumedetect_0] max_volume: -17.5 dB"
        self.assertEqual(dm.leer_db(err, "mean_volume"), -36.5)
        self.assertEqual(dm.leer_db(err, "max_volume"), -17.5)
        self.assertEqual(dm.leer_db("max_volume: -inf dB", "max_volume"), float("-inf"))
        self.assertIsNone(dm.leer_db("nada", "max_volume"))

    def test_veredicto_con_la_medicion_real_del_30_nov(self):
        consejos = " ".join(dm.veredicto({"pico": -17.5, "promedio": -36.5, "piso": -34.0, "graves": -50.0, "medios": -59.6}))
        self.assertIn("Ruido de fondo", consejos)
        self.assertIn("Zumbido", consejos)

    def test_veredicto_silencio_saturacion_y_limpio(self):
        self.assertIn("silencio", dm.veredicto({"pico": float("-inf")})[0])
        saturado = dm.veredicto({"pico": -0.2, "promedio": -20, "piso": -10})
        self.assertEqual(saturado, ["Satura: baja la rueda de ganancia de abajo."])
        self.assertEqual(dm.veredicto({"pico": -6, "promedio": -30, "piso": -62, "graves": -70, "medios": -65}), ["Señal limpia."])

    def test_permiso_terminal_lee_tcc_y_tolera_base_ilegible(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = os.path.join(tmp, "TCC.db")
            con = sqlite3.connect(ruta)
            con.execute("create table access (service text, client text, auth_value int)")
            con.execute("insert into access values ('kTCCServiceMicrophone', 'com.apple.Terminal', 0)")
            con.execute("insert into access values ('kTCCServiceMicrophone', 'com.ableton.live', 2)")
            con.commit()
            con.close()
            self.assertEqual(dm.permiso_terminal(ruta), "no")
            self.assertEqual(dm.permiso_terminal(ruta, "com.ableton.live"), "si")
            self.assertEqual(dm.permiso_terminal(ruta, "otra.app"), "desconocido")
            self.assertEqual(dm.permiso_terminal(os.path.join(tmp, "no_existe.db")), "desconocido")


if __name__ == "__main__":
    unittest.main()
