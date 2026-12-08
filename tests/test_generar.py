"""Pruebas de sonidos/generar.py y verificar.py.  Uso:  cd tests && python3 -W ignore -B -m unittest test_generar"""
import os
import sys
import tempfile
import unittest
import wave

import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "sonidos"))
import generar  # noqa: E402
import verificar  # noqa: E402


class CatalogoTest(unittest.TestCase):
    def test_cada_largo_cae_en_un_numero_entero_de_muestras(self):
        # Si no, el lazo no sería periódico y se oiría el empalme.
        for i, (_f, seg, *_resto) in generar.CATALOGO.items():
            self.assertEqual(seg * generar.SR, round(seg * generar.SR), i)

    def test_los_tres_primeros_largos_son_los_de_eno(self):
        # Eno, charla de 1996: 23 1/2, 25 7/8 y 29 15/16 segundos (Music for Airports 2/1).
        self.assertEqual([generar.CATALOGO[i][1] for i in ("coro", "cuerdas", "cristal")], [23.5, 25.875, 29.9375])

    def test_los_largos_no_se_alinean(self):
        largos = sorted(v[1] for v in generar.CATALOGO.values() if v[4] != "estilo")      # los de estilo van al compás de su tempo
        for i, a in enumerate(largos):
            for b in largos[i + 1:]:
                self.assertGreater(b - a, 0.5)

    def test_nombre_de_archivo(self):
        self.assertEqual(generar.nombre_archivo("coro", 23.5), "coro_23.5s.wav")
        self.assertEqual(generar.nombre_archivo("aire", 20.0), "aire_20s.wav")


class SintesisTest(unittest.TestCase):
    def test_el_mismo_nombre_da_el_mismo_sonido(self):
        a, b = generar.dron(seg=3.0), generar.dron(seg=3.0)
        self.assertTrue(np.array_equal(a, b))

    def test_lazo_sin_costura_estereo_y_sin_continua(self):
        for nombre in ("dron", "aire"):
            funcion = generar.CATALOGO[nombre][0]
            x = funcion(seg=8.0)
            self.assertEqual(x.shape, (2, 8 * generar.SR))
            m = verificar.medir(x)
            self.assertLess(m["costura"], 1.5, nombre)
            self.assertLess(m["dc"], 1e-3, nombre)

    def test_la_nota_deja_silencio_y_el_dron_no(self):
        coro = verificar.medir(generar.coro(seg=9.0))
        dron = verificar.medir(generar.dron(seg=9.0))
        self.assertGreater(coro["silencio_pct"], 10)
        self.assertLess(dron["silencio_pct"], 5)

    def test_una_nota_que_no_cabe_en_el_lazo_se_rechaza(self):
        with self.assertRaises(AssertionError):
            generar.nota(5.0, inicio=0.3, ataque=1.6, sostenido=2.4, caida=2.8)

    def test_wav_de_24_bits_repite_el_lazo(self):
        x = np.stack([np.linspace(-0.5, 0.5, 1000), np.linspace(0.5, -0.5, 1000)])
        with tempfile.TemporaryDirectory() as d:
            ruta = generar.guardar_wav(os.path.join(d, "t.wav"), x, repeticiones=2)
            with wave.open(ruta) as w:
                self.assertEqual((w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()), (2, 3, generar.SR, 2000))
                crudo = w.readframes(2000)
        b = np.frombuffer(crudo, dtype=np.uint8).reshape(-1, 3)
        entero = (b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16)) << 8 >> 8
        izquierdo = entero[0::2] / 8388608.0
        self.assertTrue(np.allclose(izquierdo[:1000], x[0], atol=1e-6))
        self.assertTrue(np.allclose(izquierdo[1000:], x[0], atol=1e-6))


class LargosYArchivosTest(unittest.TestCase):
    def test_un_largo_que_no_da_muestras_enteras_se_rechaza(self):
        self.assertEqual(generar.muestras(23.5), 1128000)
        with self.assertRaises(ValueError):
            generar.muestras(1.00001)

    def test_generar_no_pisa_lo_que_ya_existe_salvo_que_se_pida(self):
        with tempfile.TemporaryDirectory() as d:
            ruta = os.path.join(d, generar.nombre_archivo("dron", generar.CATALOGO["dron"][1]))
            open(ruta, "wb").write(b"no soy un wav")
            generar.generar(["dron"], d, forzar=False)
            self.assertEqual(open(ruta, "rb").read(), b"no soy un wav")


if __name__ == "__main__":
    unittest.main()


class SonidosNotoTest(unittest.TestCase):
    def test_los_cuatro_son_periodicos_secos_y_cumplen_las_medidas(self):
        import verificar
        for i in ("seno", "sub_tic", "lluvia", "nieve"):
            funcion, seg, *_resto = generar.CATALOGO[i]
            x = funcion(seg)
            self.assertEqual(x.shape, (2, generar.muestras(seg)))
            self.assertEqual(verificar.juzgar(i, verificar.medir(x)), [], i)
