"""Pruebas de la tonalidad elegible: tonos.py y la transposición de los lazos de sonidos/generar.py.
Uso:  cd tests && python3 -W ignore -B -m unittest test_tonos"""
import os
import sys
import unittest

import numpy as np

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "sonidos"))
sys.path.insert(0, os.path.join(AQUI, "..", "live"))
import generar  # noqa: E402
import tonos  # noqa: E402
import verificar  # noqa: E402


class LeerTest(unittest.TestCase):
    def test_formas_de_escribir_una_tonalidad(self):
        casos = {"re menor": (2, "menor"), "Re": (2, "menor"), "fa# mayor": (6, "mayor"), "Fa♯ menor": (6, "menor"),
                 "fa sostenido mayor": (6, "mayor"), "fa-sost-mayor": (6, "mayor"), "mib mayor": (3, "mayor"),
                 "mi bemol mayor": (3, "mayor"), "si bemol menor": (10, "menor"), "do sost menor": (1, "menor"), "SOL MAYOR": (7, "mayor")}
        for texto, esperado in casos.items():
            self.assertEqual(tonos.leer(texto), esperado, texto)

    def test_lo_que_no_es_tonalidad_falla(self):
        for malo in ("", "h mayor", "re jazz", "fa##", "mayor", "dorico"):
            with self.assertRaises(ValueError, msg=malo):
                tonos.leer(malo)

    def test_nombre_y_clave_se_leen_de_vuelta(self):
        for pc, modo in tonos.todas():
            self.assertEqual(tonos.leer(tonos.nombre(pc, modo)), (pc, modo))
            self.assertEqual(tonos.leer(tonos.clave(pc, modo)), (pc, modo))
            self.assertNotIn("#", tonos.clave(pc, modo))            # «#» corta la URI del navegador de Live

    def test_los_otros_modos(self):
        casos = {"la dórico": (9, "dorico"), "Mi frigio": (4, "frigio"), "sol mixolidio": (7, "mixolidio"),
                 "fa lidio": (5, "lidio"), "si locrio": (11, "locrio"), "re menor armónico": (2, "armonico"),
                 "re eolico": (2, "menor"), "do jónico": (0, "mayor")}
        for texto, esperado in casos.items():
            self.assertEqual(tonos.leer(texto), esperado, texto)

    def test_cada_modo_da_su_escala(self):
        # intervalos desde la tónica de la escala de Re menor (62..72) movida a cada modo
        esperado = {"menor": [0, 2, 3, 5, 7, 8, 10], "mayor": [0, 2, 4, 5, 7, 9, 11], "dorico": [0, 2, 3, 5, 7, 9, 10],
                    "frigio": [0, 1, 3, 5, 7, 8, 10], "lidio": [0, 2, 4, 6, 7, 9, 11], "mixolidio": [0, 2, 4, 5, 7, 9, 10],
                    "locrio": [0, 1, 3, 5, 6, 8, 10], "armonico": [0, 2, 3, 5, 7, 8, 11]}
        self.assertEqual(set(esperado), set(tonos.MODOS))
        for modo, intervalos in esperado.items():
            t = tonos.Transpositor(2, modo)
            self.assertEqual([t.midi(n) - 62 for n in (62, 64, 65, 67, 69, 70, 72)], intervalos, modo)
            self.assertEqual([round(12 * np.log2(t(146.8324 * 2 ** (n / 12)) / 146.8324)) for n in (0, 2, 3, 5, 7, 8, 10)],
                             intervalos, modo)

    def test_transposicion_sin_graves_inaudibles(self):
        self.assertEqual([tonos.semitonos(pc) for pc in range(12)], [-2, -1, 0, 1, 2, 3, 4, 5, 6, 7, 8, -3])
        graves = [tonos.Transpositor(pc)(36.71) for pc in range(12)]
        self.assertGreater(min(graves), 30.0)                           # el dron siempre se oye


class TranspositorTest(unittest.TestCase):
    def test_re_menor_no_cambia_nada(self):
        for hz in (36.71, 146.83, 349.23, 1046.5):
            self.assertAlmostEqual(tonos.NEUTRO(hz), hz)
        self.assertEqual([tonos.NEUTRO.midi(n) for n in (26, 62, 65, 108)], [26, 62, 65, 108])

    def test_el_modo_mayor_sube_tercera_sexta_y_septima(self):
        t = tonos.de_texto("re mayor")
        self.assertAlmostEqual(t(349.23), 369.99, places=1)       # Fa -> Fa#
        self.assertAlmostEqual(t(233.08), 246.94, places=1)       # Si bemol -> Si
        self.assertAlmostEqual(t(261.63), 277.18, places=1)       # Do -> Do#
        self.assertAlmostEqual(t(220.0), 220.0)                   # La se queda
        self.assertEqual([t.midi(n) for n in (65, 70, 72, 69)], [66, 71, 73, 69])

    def test_otra_tonica_mueve_todo_por_igual(self):
        t = tonos.de_texto("fa menor")
        self.assertAlmostEqual(t(146.83) / 146.83, 2 ** (3 / 12))
        self.assertEqual(t.midi(62), 65)
        self.assertEqual(tonos.de_texto("sol# menor").midi(120), 126)
        self.assertEqual(tonos.de_texto("si bemol menor").midi(124), 127)   # nunca sale del rango MIDI


class LazosTest(unittest.TestCase):
    def pico_grave(self, x):
        f = np.fft.rfftfreq(x.shape[1], 1.0 / generar.SR)
        e = np.abs(np.fft.rfft(x.mean(axis=0)))
        m = (f > 20) & (f < 60)
        return f[m][np.argmax(e[m])]

    def test_el_dron_cae_en_la_tonica_elegida(self):
        for texto, hz in (("re menor", 36.71), ("fa mayor", 43.65), ("sol# menor", 51.91)):
            self.assertAlmostEqual(self.pico_grave(generar.dron(31.5, t=tonos.de_texto(texto))), hz, delta=0.2, msg=texto)

    def test_en_mayor_suena_fa_sostenido_y_no_fa(self):
        f = np.fft.rfftfreq(muestras := generar.muestras(20.0), 1.0 / generar.SR)
        def energia(x, hz):
            return np.abs(np.fft.rfft(x.mean(axis=0)))[(f > hz - 3) & (f < hz + 3)].sum()
        menor, mayor = generar.aire(20.0), generar.aire(20.0, t=tonos.de_texto("re mayor"))
        self.assertEqual(menor.shape[1], muestras)
        self.assertGreater(energia(menor, 349.23), 20 * energia(menor, 369.99))
        self.assertGreater(energia(mayor, 369.99), 20 * energia(mayor, 349.23))

    def test_transpuesto_sigue_sin_costura(self):
        for i in ("voces_cortadas", "cuenco", "motor"):
            m = verificar.medir(generar.sintetizar(i, tonos.de_texto("si bemol mayor")))
            self.assertLess(m["costura"], 1.5, i)

    def test_halo_en_si_bemol_mayor_no_se_cancela_en_mono(self):
        # con reverb de ruido independiente por canal salía en contrafase (-0,33): ahora la reverb comparte un 30 %
        m = verificar.medir(generar.sintetizar("halo", tonos.de_texto("si bemol mayor")))
        self.assertGreater(m["correlacion_lr"], -0.2)

    def test_archivo_lleva_la_tonalidad(self):
        self.assertEqual(generar.nombre_archivo("coro", 23.5, tonos.de_texto("fa# mayor").clave), "coro_23.5s_fa-sost-mayor.wav")


class SonidosNuevosTest(unittest.TestCase):
    def test_los_rapidos_cumplen_las_medidas(self):
        for i in ("voces_cortadas", "halo", "cuenco", "orbita", "motor", "sombra", "lluvia_burial"):
            self.assertEqual(verificar.juzgar(i, verificar.medir(generar.sintetizar(i))), [], i)

    def test_ninguno_sin_artista_ni_familia(self):
        for i, v in generar.CATALOGO.items():
            self.assertIn(i, generar.ARTISTA)
            self.assertIn(v[4], generar.FAMILIAS)

    def test_no_quedan_arpegios_en_el_catalogo(self):
        self.assertNotIn("arpegio_synth", generar.CATALOGO)


class CatalogoCompletoTest(unittest.TestCase):
    def test_todo_el_catalogo_cumple_las_medidas(self):
        # Lento (unos 2 minutos), a propósito: un cambio en la síntesis compartida (voz, reverb) puede romper un sonido
        # que ninguna otra prueba mira. Así se escapó una vez el zumbido oscuro casi mono.
        for i in generar.CATALOGO:
            self.assertEqual(verificar.juzgar(i, verificar.medir(generar.sintetizar(i))), [], i)


class RevisionAdversarialTest(unittest.TestCase):
    """Regresiones de la revisión adversarial del 30-nov (Antigravity)."""

    def test_campana_en_mayor_trae_tercera_mayor(self):
        f = np.fft.rfftfreq(generar.muestras(35.0), 1.0 / generar.SR)
        def energia(x, hz):
            return np.abs(np.fft.rfft(x.mean(axis=0)))[(f > hz - 1.5) & (f < hz + 1.5)].sum()
        mayor = generar.campana(35.0, t=tonos.de_texto("re mayor"))
        self.assertGreater(energia(mayor, 146.83 * 1.26), 5 * energia(mayor, 146.83 * 1.19))

    def test_tonalidades_extremas_sin_costura_ni_contrafase(self):
        for texto in ("si bemol mayor", "si menor"):
            t = tonos.de_texto(texto)
            for i in ("halo", "cuenco", "orbita", "voces_cortadas", "sombra", "campana_tubular"):
                m = verificar.medir(generar.sintetizar(i, t))
                self.assertLess(m["costura"], 1.5, (texto, i))
                self.assertGreater(m["correlacion_lr"], -0.2, (texto, i))
                self.assertLessEqual(m["pico_db"], -4.0, (texto, i))

    def test_dos_escrituras_simultaneas_del_mismo_wav_no_se_pisan(self):
        import tempfile
        import threading
        import wave
        x = generar.voces_cortadas(16.0)
        errores = []
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = os.path.join(carpeta, "v.wav")
            def escribir():
                try:
                    generar.guardar_wav(ruta, x)
                except Exception as e:          # noqa: BLE001 - la prueba quiere ver cualquier choque
                    errores.append(e)
            hilos = [threading.Thread(target=escribir) for _ in range(4)]
            [h.start() for h in hilos]
            [h.join() for h in hilos]
            self.assertEqual(errores, [])
            with wave.open(ruta) as w:
                self.assertEqual(w.getnframes(), 2 * generar.muestras(16.0))
            self.assertEqual(os.listdir(carpeta), ["v.wav"])


if __name__ == "__main__":
    unittest.main()
