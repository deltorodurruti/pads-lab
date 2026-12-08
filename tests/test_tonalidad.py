import os
import shutil
import sys
import tempfile
import unittest

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "live"))
import tonalidad as tn  # noqa: E402

PADS_LAB = os.path.expanduser("~/Music/Ableton/User Library/Samples/Pads Lab")
RE_MENOR = (2, "menor")


class NombreTest(unittest.TestCase):
    def test_lee_el_tono_de_los_nombres_de_los_paquetes(self):
        casos = {
            "99Sounds x Monosounds - Soul Vocals 01 Gm 140 BPM.wav": (7, "menor"),
            "99Sounds x Monosounds - Stuttered Vox - 120 BPM - 013 - A min.wav": (9, "menor"),
            "Monosounds Too Hot Cmaj 105BPM.wav": (0, "mayor"),
            "Brass Loop - 012 - 140BPM - Dmin.wav": (2, "menor"),
            "Piano Warped G Minor.aif": (7, "menor"),
            "Synth C#m 90.wav": (1, "menor"),
            "99Sounds x Monosounds - PAD 5 - C.wav": (0, None),
            "min_kick_05_C#.wav": (1, None),
            "cs80_32.25s_re-menor.wav": (2, "menor"),
            "x_fa-sost-mayor.wav": (6, "mayor"),
        }
        for nombre, esperado in casos.items():
            self.assertEqual(tn.por_nombre(nombre), esperado, nombre)

    def test_sin_tono_en_el_nombre_no_inventa(self):
        for nombre in ("Cinema Pad.wav", "Minor Eleven Pad.wav", "Major Pentatonic Pad.wav", "I am here.wav",
                       "Emotional Strings.wav", "Rain and Train.aif", "Am I Dreaming.wav",
                       "Piano Loop A.wav", "Strings Part B.wav", "Soul A.wav"):
            self.assertIsNone(tn.por_nombre(nombre), nombre)


class SemitonosTest(unittest.TestCase):
    def test_lo_minimo_y_la_relativa_mayor_no_se_mueve(self):
        self.assertEqual(tn.semitonos((2, "menor"), RE_MENOR), 0)
        self.assertEqual(tn.semitonos((5, "mayor"), RE_MENOR), 0)      # Fa mayor ya suena en Re menor
        self.assertEqual(tn.semitonos((0, None), RE_MENOR), 2)          # una nota Do sube a Re
        self.assertEqual(tn.semitonos((9, "menor"), RE_MENOR), 5)       # La menor -> Re menor: +5, no -7
        self.assertEqual(tn.semitonos((7, "menor"), RE_MENOR), -5)
        self.assertEqual(tn.semitonos((2, "menor"), (5, "mayor")), 0)
        for t in range(12):
            for modo in ("mayor", "menor", None):
                self.assertTrue(-6 <= tn.semitonos((t, modo), (4, "menor")) <= 5)


class AudioTest(unittest.TestCase):
    """Con audio de verdad: un sonido del generador, sin el tono en el nombre, y un ruido."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    @unittest.skipUnless(os.path.exists(os.path.join(PADS_LAB, "cs80_32.25s_re-menor.wav")), "falta el sonido generado")
    def test_un_acorde_en_re_menor_se_reconoce_escuchandolo(self):
        ruta = os.path.join(self.tmp, "sin nombre.wav")
        shutil.copy(os.path.join(PADS_LAB, "cs80_32.25s_re-menor.wav"), ruta)
        self.assertEqual(tn.ajuste(ruta, RE_MENOR), 0)
        self.assertEqual(tn.ajuste(ruta, (4, "menor")), 2)          # a Mi menor: un tono arriba
        self.assertEqual(tn.ajuste(ruta, (11, "menor")), -3)        # a Si menor: tres semitonos abajo

    def test_el_nombre_manda_sobre_el_audio(self):
        ruta = os.path.join(self.tmp, "ruido Gm.wav")
        self.assertEqual(tn.ajuste(ruta, RE_MENOR), -5)              # ni lo abre: el nombre ya dice Sol menor

    def test_un_ruido_no_tiene_tono(self):
        rng = np.random.default_rng(1)
        c = tn.croma(rng.standard_normal(48000 * 4), 48000)
        self.assertLess(tn.por_croma(c)[2], tn.CLARIDAD_MINIMA)


class TonosDeLaPaginaTest(unittest.TestCase):
    def test_cada_tono_del_selector_lo_entiende_el_servidor(self):
        import re
        import pads_libres
        with open(os.path.join(os.path.dirname(__file__), "..", "app", "pads-libres.js"), encoding="utf-8") as f:
            notas = re.findall(r'\["([a-z#]+)", "', f.read().split("const NOTAS")[1].split(";")[0])
        self.assertEqual(len(notas), 12)
        for pc, nota in enumerate(notas):
            for modo in ("menor", "mayor"):
                self.assertEqual(pads_libres.destino("%s %s" % (nota, modo)), (pc, modo))


if __name__ == "__main__":
    unittest.main()
