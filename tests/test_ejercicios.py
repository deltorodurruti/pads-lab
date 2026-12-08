"""Pruebas de datos/ejercicios.json"""
import json
import os
import unittest


class EjerciciosTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ruta = os.path.join(os.path.dirname(__file__), "..", "datos", "ejercicios.json")
        with open(ruta, encoding="utf-8") as f:
            cls.data = json.load(f)

    def test_estructura_basica(self):
        self.assertIn("piano", self.data)
        self.assertIn("guitarra", self.data)
        self.assertIn("semanas", self.data["piano"])
        self.assertIn("semanas", self.data["guitarra"])

    def test_piano_minimo_12_semanas(self):
        self.assertGreaterEqual(len(self.data["piano"]["semanas"]), 12)

    def test_guitarra_minimo_9_semanas(self):
        self.assertGreaterEqual(len(self.data["guitarra"]["semanas"]), 9)

    def test_cada_semana_tiene_campos_requeridos(self):
        for instrumento in ("piano", "guitarra"):
            for sem in self.data[instrumento]["semanas"]:
                self.assertIn("semana", sem)
                self.assertIn("titulo", sem)
                self.assertIn("ejercicios", sem)
                self.assertIsInstance(sem["ejercicios"], list)
                self.assertGreater(len(sem["ejercicios"]), 0)

    def test_cada_ejercicio_tiene_campos_requeridos(self):
        for instrumento in ("piano", "guitarra"):
            for sem in self.data[instrumento]["semanas"]:
                for ej in sem["ejercicios"]:
                    self.assertIn("num", ej)
                    self.assertIn("nombre", ej)
                    self.assertIn("compases", ej)
                    self.assertIn("tempo", ej)
                    # notas puede ser array vacío para resúmenes semanales
                    self.assertIn("notas", ej)
                    self.assertIsInstance(ej["notas"], list)

    def test_piano_ejercicios_tienen_mano_y_digitaciones(self):
        for sem in self.data["piano"]["semanas"]:
            for ej in sem["ejercicios"]:
                if ej["notas"]:  # solo ejercicios con notas (no resúmenes)
                    self.assertIn("mano", ej)
                    self.assertIn(ej["mano"], ["D", "I", "ambas"])
                    self.assertIn("digitaciones", ej)

    def test_guitarra_ejercicios_tienen_traste_y_cuerdas(self):
        for sem in self.data["guitarra"]["semanas"]:
            for ej in sem["ejercicios"]:
                if ej["notas"]:  # solo ejercicios con notas
                    self.assertIn("traste", ej)
                    self.assertIn("cuerdas", ej)

    def test_semanas_son_progresivas(self):
        for instrumento in ("piano", "guitarra"):
            semanas = [s["semana"] for s in self.data[instrumento]["semanas"]]
            self.assertEqual(semanas, sorted(semanas))
            self.assertEqual(semanas[0], 1)

    def test_notas_son_strings_validos_o_vacios(self):
        for instrumento in ("piano", "guitarra"):
            for sem in self.data[instrumento]["semanas"]:
                for ej in sem["ejercicios"]:
                    for nota in ej["notas"]:
                        self.assertIsInstance(nota, str)
                        # formato esperado: nota + octava (ej: C4, Eb4) o patrón de acorde
                        # aceptar también strings vacíos en resúmenes


if __name__ == "__main__":
    unittest.main()