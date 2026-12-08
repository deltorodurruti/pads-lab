import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "live"))
import revisar_scripts as rs  # noqa: E402


class RevisarScriptsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.fuente = os.path.join(self.tmp.name, "repo")
        self.destino = os.path.join(self.tmp.name, "live")
        for rel, texto in (("AbletonMCP/__init__.py", "bueno"), ("KeyLab/__init__.py", "teclado"), ("KeyLab/tests/test_x.py", "prueba"),
                           ("KeyLab/patterns.json", "{}")):
            os.makedirs(os.path.dirname(os.path.join(self.fuente, rel)), exist_ok=True)
            with open(os.path.join(self.fuente, rel), "w") as f:
                f.write(texto)

    def tearDown(self):
        self.tmp.cleanup()

    def leer(self, rel):
        with open(os.path.join(self.destino, rel)) as f:
            return f.read()

    def test_un_script_reemplazado_se_respalda_y_se_repone_y_las_pruebas_no_se_instalan(self):
        os.makedirs(os.path.join(self.destino, "AbletonMCP"))
        with open(os.path.join(self.destino, "AbletonMCP", "__init__.py"), "w") as f:
            f.write("el del plugin")
        repuestos = rs.revisar(self.fuente, self.destino, log=lambda *_: None)
        self.assertEqual(sorted(repuestos), ["AbletonMCP/__init__.py", "KeyLab/__init__.py", "KeyLab/patterns.json"])
        self.assertEqual(self.leer("AbletonMCP/__init__.py"), "bueno")
        respaldos = [n for n in os.listdir(os.path.join(self.destino, "AbletonMCP")) if ".reemplazado-" in n]
        self.assertEqual(len(respaldos), 1)
        self.assertFalse(os.path.exists(os.path.join(self.destino, "KeyLab", "tests")))

    def test_un_perfil_que_ya_existe_no_se_pisa(self):
        os.makedirs(os.path.join(self.destino, "KeyLab"))
        with open(os.path.join(self.destino, "KeyLab", "patterns.json"), "w") as f:
            f.write('{"el": "de la app"}')
        rs.revisar(self.fuente, self.destino, log=lambda *_: None)
        self.assertEqual(self.leer("KeyLab/patterns.json"), '{"el": "de la app"}')

    def test_si_todo_coincide_no_toca_nada(self):
        rs.revisar(self.fuente, self.destino, log=lambda *_: None)
        self.assertEqual(rs.revisar(self.fuente, self.destino, log=lambda *_: None), [])

    def test_la_copia_del_repo_es_la_que_esta_instalada_hoy(self):
        # Si esto falla, alguien cambió un script en Live o en el repo sin copiarlo al otro lado.
        for rel in rs.archivos():
            instalado = os.path.join(rs.DESTINO, rel)
            if os.path.isfile(instalado):
                with open(instalado, "rb") as a, open(os.path.join(rs.FUENTE, rel), "rb") as b:
                    self.assertEqual(a.read(), b.read(), rel)


if __name__ == "__main__":
    unittest.main()
