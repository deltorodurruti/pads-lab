import os
import sys
import unittest
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "live"))
import instrumentos_live as il  # noqa: E402


class CargarInstrumentoTest(unittest.TestCase):
    def test_mismo_nombre_sin_cambio_no_demuestra_carga(self):
        with mock.patch.object(il, "_dispositivos", return_value=["Pitch", "Piano V3", "Reverb"]), \
             mock.patch.object(il.puente, "cmd") as comando, \
             mock.patch.object(il.time, "monotonic", side_effect=[0.0, 1.0]):
            with self.assertRaises(il.Fallo):
                il._cargar(0, "query:plugin", "Piano V3", limite=0.1, en_lugar=True)
        comando.assert_called_once()


class GuitarraTest(unittest.TestCase):
    def carpeta_con_original(self):
        import tempfile
        carpeta = tempfile.mkdtemp()
        with open(os.path.join(carpeta, "guitarra_original.json"), "w") as f:
            f.write("{}")
        return carpeta

    def test_la_primera_vez_la_cadena_de_hoy_queda_como_la_original(self):
        import json
        import tempfile
        carpeta = tempfile.mkdtemp()
        respuestas = {"get_track_info": {"devices": [{"name": "Amp", "class_name": "AmpDevice"}]},
                      "get_device_parameters": {"parameters": [{"name": "Gain", "value": 0.4}]}}
        receta = il.instrumentos.PRESETS_GUITARRA[0]["id"]
        with mock.patch.object(il, "RESPALDOS", carpeta), mock.patch.object(il, "_pista", return_value=(2, {})), \
                mock.patch.object(il.puente, "cmd", side_effect=lambda nombre, **kw: respuestas[nombre]), \
                mock.patch.object(il, "piezas_guitarra", side_effect=il.Fallo("solo se mira la foto")):
            with self.assertRaises(il.Fallo):
                il.guitarra_aplicar(receta)
        with open(os.path.join(carpeta, "guitarra_original.json")) as f:
            self.assertEqual(json.load(f)["0"]["name"], "Amp")

    def test_sin_la_foto_original_no_se_vacia_la_pista(self):
        """Hallazgo de la revisión: la falta de guitarra_original.json se descubría después de borrar la cadena."""
        receta = il.instrumentos.PRESETS_GUITARRA[0]["id"]
        with mock.patch.object(il, "RESPALDOS", self.carpeta_con_original()), mock.patch.object(il, "uri_de", return_value="query:x"), mock.patch.object(il, "_original", side_effect=FileNotFoundError("falta")), \
                mock.patch.object(il, "_vaciar") as vaciar, mock.patch.object(il, "_pista", return_value=(2, {})):
            with self.assertRaises(FileNotFoundError):
                il.guitarra_aplicar(receta)
            vaciar.assert_not_called()


if __name__ == "__main__":
    unittest.main()
