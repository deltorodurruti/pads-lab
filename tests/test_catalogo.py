"""Pruebas del catálogo ordenado app/data/instrumentos.json."""
import json
import os
import sys
import unittest

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(RAIZ, "app", "data"))
sys.path.insert(0, os.path.join(RAIZ, "live"))
sys.path.insert(0, os.path.join(RAIZ, "sonidos"))
import generate_instrumentos_json as gen  # noqa: E402
import generar  # noqa: E402


BANCOS_VALIDOS = ("Mis sonidos", "Arturia", "Guitarra", "Plugins", "Pads Lab")
DESTINOS_VALIDOS = ("teclas", "guitarra", "bateria")


class CatalogoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ruta_json = os.path.join(RAIZ, "app", "data", "instrumentos.json")
        with open(cls.ruta_json, encoding="utf-8") as f:
            cls.data = json.load(f)

        cls.ruta_antes = os.path.join(
            RAIZ, "respaldos", "antes-fase-A-20261207", "instrumentos.antes.json"
        )
        with open(cls.ruta_antes, encoding="utf-8") as f:
            # los instrumentos de Arturia de pago salieron del catálogo a propósito (2026-12-08): solo queda Analog Lab V
            cls.antes = {k: v for k, v in json.load(f).items()
                         if "arturia" not in k or "analog_lab_v" in k and "vst3" not in k}

    def test_no_hay_categorias_duplicadas_por_mayusculas(self):
        tipos_presentes = {v.get("tipo") for v in self.data.values()}
        self.assertEqual(tipos_presentes, set(gen.TIPOS))
        lower_tipos = {t.lower() for t in tipos_presentes}
        self.assertEqual(len(lower_tipos), len(tipos_presentes))

    def test_todo_sonido_tiene_tipo_banco_y_destino(self):
        for sid, entrada in self.data.items():
            with self.subTest(id=sid):
                self.assertIn(entrada.get("tipo"), gen.TIPOS)
                self.assertIn(entrada.get("banco"), BANCOS_VALIDOS)
                self.assertIn(entrada.get("destino"), DESTINOS_VALIDOS)
                destinos = entrada.get("destinos")
                self.assertIsInstance(destinos, list)
                self.assertTrue(len(destinos) >= 1)
                for dest in destinos:
                    self.assertIn(dest, DESTINOS_VALIDOS)

        analog = next(e for k, e in self.data.items() if "analog_lab_v" in k)
        self.assertEqual(analog["banco"], "Arturia")
        self.assertEqual(analog["destino"], "teclas")
        self.assertFalse([k for k in self.data if "arturia" in k and "analog_lab_v" not in k], "Arturia de pago fuera")

    def test_501_sonidos_se_conservan(self):
        self.assertGreater(len(self.data), 501)
        self.assertTrue(set(self.antes.keys()).issubset(set(self.data.keys())))

    def test_los_ids_no_cambian(self):
        self.assertTrue(set(self.antes.keys()).issubset(set(self.data.keys())))
        for sid, viejo in self.antes.items():
            nuevo = self.data[sid]
            for campo in viejo:
                self.assertIn(campo, nuevo, f"Falta campo {campo} en {sid}")

    def test_generador_determinista(self):
        primera = json.dumps(gen.build_catalog(), ensure_ascii=False, indent=2)
        segunda = json.dumps(gen.build_catalog(), ensure_ascii=False, indent=2)
        self.assertEqual(primera, segunda)

    def test_los_lazos_de_pad_estan_en_el_catalogo(self):
        lazos = [v for v in self.data.values() if v.get("origen") == "pad_lazo"]
        self.assertEqual(len(lazos), len(generar.CATALOGO))
        for lazo_id in generar.CATALOGO:
            sid = f"pad_lazo_{lazo_id}"
            self.assertIn(sid, self.data)
            entrada = self.data[sid]
            self.assertEqual(entrada.get("origen"), "pad_lazo")
            self.assertEqual(entrada.get("tipo"), "Pads")
            self.assertEqual(entrada.get("banco"), "Pads Lab")
            self.assertEqual(entrada.get("destino"), "teclas")
            self.assertIn("teclas", entrada.get("destinos", []))
            self.assertEqual(entrada.get("fabricante"), "Pads Lab")
            self.assertEqual(entrada.get("categoria"), "Pads")

    def test_hay_una_entrada_pad_glitch(self):
        self.assertIn("pad_glitch", self.data)
        entrada = self.data["pad_glitch"]
        self.assertEqual(entrada.get("origen"), "pad_glitch")
        self.assertEqual(entrada.get("nombre"), "Glitch: Drift + Hysteresis + Fracture")
        self.assertEqual(entrada.get("tipo"), "Pads")
        self.assertEqual(entrada.get("banco"), "Pads Lab")
        self.assertEqual(entrada.get("destino"), "teclas")
        self.assertEqual(entrada.get("destinos"), ["teclas"])

    def test_las_baterias_se_pueden_mandar_al_teclado_y_a_pulso(self):
        baterias = [v for v in self.data.values() if v.get("tipo") == "Batería"]
        self.assertEqual(len(baterias), 29)
        for entrada in baterias:
            destinos = entrada.get("destinos", [])
            self.assertIn("teclas", destinos)
            self.assertIn("bateria", destinos)


    def test_vientos_percusion_y_efectos_estan_en_el_catalogo(self):
        tipos = {}
        for v in self.data.values():
            tipos.setdefault(v["tipo"], []).append(v)
        for tipo, carpeta in (("Vientos", "10 Vientos y bronces"), ("Percusión", "12 Percusión y mallets"),
                              ("Efectos", "15 Efectos de sonido y otros")):
            self.assertIn(tipo, gen.TIPOS)
            self.assertTrue(tipos.get(tipo), tipo)
            self.assertTrue(all(v["ruta_carpeta"] == carpeta and v["destinos"] == ["teclas"] for v in tipos[tipo]), tipo)


if __name__ == "__main__":
    unittest.main()
