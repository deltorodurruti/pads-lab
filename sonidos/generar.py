#!/usr/bin/env python3
"""Genera los lazos de los pads: WAV estéreo sin costura (48 kHz, 24 bits), en la tonalidad que elijas.

Idea (de Music for Airports): cada pad es UN lazo largo con su propio largo en segundos (17, 19, 23, 29...).
Como los largos no son múltiplos entre sí, las capas se desfasan y la mezcla casi no se repite.
Cada lazo es exactamente periódico: sus senos tienen un número entero de ciclos en el lazo, los golpes se suman
en círculo (la cola que pasa del final entra por el principio), el ruido sale de una FFT con fases al azar y la
reverberación es una convolución circular. Por eso el final empalma con el principio sin un solo clic.

Todos los sonidos se diseñan en Re menor; `tonos.Transpositor` los lleva a cualquier tonalidad (mayor o menor).

Uso:
  python3 sonidos/generar.py                          # genera todos en Re menor en la carpeta de usuario de Ableton
  python3 sonidos/generar.py coro cristal --tono "fa mayor"
  python3 sonidos/generar.py --salida /tmp/x          # otra carpeta
  python3 sonidos/generar.py --lista                  # muestra el catálogo
Solo usa numpy.
"""
import argparse
import os
import sys
import threading

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tonos  # noqa: E402

SR = 48000                # con 48 kHz los largos de Eno (23,5; 25,875; 29,9375 s) caen en un número entero de muestras
CARPETA_ABLETON = os.path.expanduser("~/Music/Ableton/User Library/Samples/Pads Lab")
REPETICIONES = 2          # el WAV repite el lazo N veces: la cola de la envolvente sigue sonando sin cortarse
T0 = tonos.NEUTRO         # Re menor: la tonalidad en que está escrito cada diseño


# ---------------------------------------------------------------- utilidades de síntesis
def _rng(nombre, semilla=0):
    """Generador reproducible por nombre: el mismo sonido sale siempre igual."""
    return np.random.default_rng([semilla] + [ord(c) for c in nombre])


def muestras(seg):
    """Número de muestras de un lazo. Si seg*SR no es entero el lazo no sería periódico y se oiría el empalme."""
    n = seg * SR
    if abs(n - round(n)) > 1e-6:
        raise ValueError("%s s no da un número entero de muestras a %d Hz" % (seg, SR))
    return int(round(n))


def _tiempo(seg):
    return np.arange(muestras(seg)) / SR


def _paneo(x, pan):
    """(n,) -> (2, n) con paneo de potencia constante; pan de -1 (izquierda) a 1 (derecha), escalar o arreglo."""
    return np.array([np.cos((pan + 1) * np.pi / 4) * x, np.sin((pan + 1) * np.pi / 4) * x])


def _ciclos(hz, seg):
    """Frecuencia más cercana con un número entero de ciclos en el lazo (mínimo un ciclo)."""
    return max(1, round(hz * seg)) / seg


def senos(seg, frecuencias, amplitudes, rng, respiracion=0.35, deriva_cents=0.0, ancho=0.6):
    """Suma de senos exactamente periódicos en `seg` segundos, cada uno con su respiración y deriva. Devuelve (2, n).
    Para parciales inarmónicos (campanas, cristal); las voces armónicas van más rápido con `voz`."""
    n = muestras(seg)
    t = np.arange(n) / SR
    salida = np.zeros((2, n))
    for f, a in zip(frecuencias, amplitudes):
        fq = round(f * seg) / seg
        m = int(rng.integers(2, 10))
        fase_env = rng.uniform(0, 2 * np.pi)
        fase = 2 * np.pi * fq * t + rng.uniform(0, 2 * np.pi)
        if deriva_cents:
            m2 = int(rng.integers(2, 8))
            delta_f = fq * (2 ** (deriva_cents / 1200.0) - 1.0)
            fase = fase + (delta_f * seg / m2) * np.sin(2 * np.pi * m2 * t / seg + rng.uniform(0, 2 * np.pi))
        s = a * np.sin(fase)
        if respiracion:
            s *= 1.0 + respiracion * np.sin(2 * np.pi * m * t / seg + fase_env)
        salida += _paneo(s, rng.uniform(-ancho, ancho))
    return salida


def vaiven(seg, rng, cents, hz):
    """Desvío de afinación compartido (wow de cinta, vibrato): integral en segundos de una oscilación de `cents`.
    Se suma a la fase de cada voz como 2π·f·desvío, así todas las voces se mueven juntas."""
    t = _tiempo(seg)
    m = max(1, round(hz * seg))
    d = 2 ** (cents / 1200.0) - 1.0
    return -d * seg / (2 * np.pi * m) * np.cos(2 * np.pi * m * t / seg + rng.uniform(0, 2 * np.pi))


def voz(seg, f0, pesos, rng, respiracion=0.0, deriva_cents=0.0, pan=0.0, desvio=None, bandas=0.0, grupos=None, techo=16000.0):
    """Voz armónica: f0 y sus armónicos k·f0 con `pesos[k-1]`. Comparten la deriva de afinación, como una voz o una
    cuerda reales, y se calculan con sin(kθ) = 2·cosθ·sin((k-1)θ) - sin((k-2)θ): un seno por voz, no uno por armónico.

    desvio: arreglo de `vaiven` (wow o vibrato) que mueve toda la voz.
    bandas: cada banda de armónicos (1-2, 3-6, 7 en adelante) respira por su cuenta: el timbre se mueve.
    grupos: [(k_desde, k_hasta, envolvente)] multiplica esos armónicos (filtro que se abre, por ejemplo).
    Devuelve (2, n)."""
    t = _tiempo(seg)
    fq = round(f0 * seg) / seg
    fase = 2 * np.pi * fq * t + rng.uniform(0, 2 * np.pi)
    if deriva_cents:
        m2 = int(rng.integers(2, 8))
        delta_f = fq * (2 ** (deriva_cents / 1200.0) - 1.0)
        fase += (delta_f * seg / m2) * np.sin(2 * np.pi * m2 * t / seg + rng.uniform(0, 2 * np.pi))
    if desvio is not None:
        fase += 2 * np.pi * fq * desvio
    tramos = [(1, 2), (3, 6), (7, 10 ** 6)]
    sumas = [np.zeros_like(t) for _ in tramos]
    extra = [(a, b, e, np.zeros_like(t)) for a, b, e in (grupos or [])]
    s_ant, s = np.zeros_like(t), np.sin(fase)
    c2 = 2.0 * np.cos(fase)
    for k, w in enumerate(pesos, start=1):
        if k * fq >= techo:
            break
        if k > 1:
            s_ant, s = s, c2 * s - s_ant
        if not w:
            continue
        destino = next((acc for a, b, _e, acc in extra if a <= k <= b), None)
        if destino is None:
            destino = sumas[next(i for i, (a, b) in enumerate(tramos) if a <= k <= b)]
        destino += w * s
    for (a, b), acc in zip(tramos, sumas):
        if bandas:
            m = int(rng.integers(2, 9))
            acc *= 1.0 + bandas * np.sin(2 * np.pi * m * t / seg + rng.uniform(0, 2 * np.pi))
    total = sum(sumas) + sum(acc * e for _a, _b, e, acc in extra)
    if respiracion:
        m = int(rng.integers(2, 10))
        total *= 1.0 + respiracion * np.sin(2 * np.pi * m * t / seg + rng.uniform(0, 2 * np.pi))
    return _paneo(total, pan)


def sierra(k_max, inclinacion=1.0, corte_k=None):
    """Pesos de una onda de sierra suavizada: 1/k^inclinación, con un paso bajo en el armónico `corte_k`."""
    k = np.arange(1, k_max + 1, dtype=float)
    p = 1.0 / k ** inclinacion
    return p / (1.0 + (k / corte_k) ** 2) if corte_k else p


def ruido_periodico(seg, rng, magnitud):
    """Ruido estéreo periódico con el espectro `magnitud(f)` (f en Hz). Devuelve (2, n)."""
    n = muestras(seg)
    f = np.fft.rfftfreq(n, 1.0 / SR)
    forma = magnitud(f)
    salida = np.zeros((2, n))
    for c in range(2):
        espectro = forma * np.exp(1j * rng.uniform(0, 2 * np.pi, f.size))
        espectro[0] = 0.0
        x = np.fft.irfft(espectro, n)
        salida[c] = x / (np.max(np.abs(x)) + 1e-12)
    return salida


def filtrar(x, magnitud):
    """Filtro de fase cero por FFT (circular: no rompe el lazo). `magnitud(f)` en Hz."""
    f = np.fft.rfftfreq(x.shape[1], 1.0 / SR)
    return np.fft.irfft(np.fft.rfft(x, axis=1) * magnitud(f), x.shape[1], axis=1)


def paso_bajo(hz, orden=2):
    return lambda f: 1.0 / (1.0 + (f / hz) ** orden)


def modular(x, seg, rng, profundidad=0.5, minimo=2, maximo=9):
    """Multiplica por una envolvente lenta con ciclos enteros por lazo (sigue siendo periódico)."""
    t = np.arange(x.shape[1]) / SR
    m = int(rng.integers(minimo, maximo + 1))
    return x * (1.0 + profundidad * np.sin(2 * np.pi * m * t / seg + rng.uniform(0, 2 * np.pi)))


def reverb_circular(x, rng, t60, mezcla, agudos_hz=6000.0):
    """Reverberación por convolución circular: el lazo conserva su continuidad. mezcla=1 devuelve solo la reverb."""
    n = x.shape[1]
    largo = min(int(t60 * 1.5 * SR), n - 1)
    t = np.arange(largo) / SR
    fr = np.fft.rfftfreq(n, 1.0 / SR)
    amortiguacion = 1.0 / (1.0 + (fr / agudos_hz) ** 2)
    salida = np.empty_like(x)
    comun = rng.standard_normal(largo)
    for c in range(2):
        # 70 % propio de cada canal (ancho) y 30 % común: con pocos tonos puros, dos ruidos independientes pueden salir en
        # contrafase por azar y el sonido se anula al sumarlo en mono (pasó con «halo» en Si bemol mayor)
        ir = (np.sqrt(0.7) * rng.standard_normal(largo) + np.sqrt(0.3) * comun) * np.exp(-6.9078 * t / t60)       # cae 60 dB en t60 s
        humedo = np.fft.irfft(np.fft.rfft(x[c]) * np.fft.rfft(ir, n) * amortiguacion, n)
        humedo *= np.sqrt(np.mean(x[c] ** 2) / (np.mean(humedo ** 2) + 1e-18))
        salida[c] = (1.0 - mezcla) * x[c] + mezcla * humedo
    return salida


def shimmer(seco, octava, rng, t60, mezcla, agudos_hz=8000.0):
    """Reverb con brillo de octava (como el Valhalla Shimmer de Cocteau Twins o Sigur Rós): a la reverb entra
    también la misma música una octava arriba, pero lo seco queda sin ella."""
    humedo = reverb_circular(seco + octava, rng, t60, 1.0, agudos_hz)
    humedo *= np.sqrt(np.mean(seco ** 2) / (np.mean(humedo ** 2) + 1e-18))
    return (1.0 - mezcla) * seco + mezcla * humedo


def normalizar(x, pico_db=-6.0):
    """Quita la continua y deja el pico en `pico_db` (los lazos con notas y silencios no se miden por RMS)."""
    x = x - np.mean(x, axis=1, keepdims=True)
    return x * (10 ** (pico_db / 20.0) / (np.max(np.abs(x)) + 1e-18))


def nota(seg, inicio, ataque, sostenido, caida):
    """Envolvente de una nota cantada dentro del lazo: sube suave, sostiene, cae suave y deja silencio hasta el final."""
    t = _tiempo(seg)
    e = np.zeros_like(t)
    a0, a1 = inicio, inicio + ataque
    c0, c1 = a1 + sostenido, a1 + sostenido + caida
    assert c1 < seg, "la nota no cabe en el lazo"
    m = (t >= a0) & (t < a1)
    e[m] = np.sin(0.5 * np.pi * (t[m] - a0) / ataque) ** 2
    e[(t >= a1) & (t < c0)] = 1.0
    m = (t >= c0) & (t < c1)
    e[m] = np.cos(0.5 * np.pi * (t[m] - c0) / caida) ** 2
    return e


def golpe(seg, inicio, ataque, tau):
    """Envolvente de una nota percutida (campana de cristal): ataque rápido y caída exponencial de constante `tau`."""
    t = _tiempo(seg)
    e = np.zeros_like(t)
    m = (t >= inicio) & (t < inicio + ataque)
    e[m] = np.sin(0.5 * np.pi * (t[m] - inicio) / ataque) ** 2
    m = t >= inicio + ataque
    e[m] = np.exp(-(t[m] - inicio - ataque) / tau)
    e[t > seg - 0.05] *= np.linspace(1.0, 0.0, int((t > seg - 0.05).sum()))      # no llega a 0 de golpe al final
    return e


def _sumar_circular(destino, inicio_s, senal):
    """Suma `senal` (m,) o (2, m) a `destino` (2, n) desde `inicio_s`, enrollando lo que pase del final (aunque dé
    varias vueltas): así una cola más larga que el lazo suena como sonaría al repetirlo."""
    n = destino.shape[1]
    senal = np.atleast_2d(senal)
    idx = (int(round(inicio_s * SR)) + np.arange(senal.shape[1])) % n
    for c in range(2):
        np.add.at(destino[c], idx, senal[min(c, senal.shape[0] - 1)])


def percutido(f0, razones, pesos, taus, rng, ataque=0.003, latido_hz=0.0, techo=17000.0):
    """Un golpe de parciales (campana, barra, cuenco) con caída exponencial propia por parcial. Devuelve (m,).
    latido_hz: cada parcial se dobla con otro corrido unos Hz, que late como en un cuenco o una campana reales."""
    largo = int(min(5.0 * max(taus), 70.0) * SR)
    t = np.arange(largo) / SR
    s = np.zeros(largo)
    for r, w, tau in zip(razones, pesos, taus):
        f = f0 * r
        if f >= techo:
            continue
        caida = np.exp(-t / tau)
        s += w * np.sin(2 * np.pi * f * t + rng.uniform(0, 2 * np.pi)) * caida
        if latido_hz:
            s += 0.8 * w * np.sin(2 * np.pi * (f + latido_hz * r ** 0.5) * t + rng.uniform(0, 2 * np.pi)) * caida
    s *= np.minimum(1.0, t / ataque)
    s[-int(0.05 * SR):] *= np.linspace(1.0, 0.0, int(0.05 * SR))      # la cola se corta a 5 tau: sin escalón al final
    return s


def piano_golpe(f0, rng, dureza=1.0, cuerdas=(-1.2, 1.3)):
    """Una nota de piano: parciales levemente estirados (inarmonicidad de cuerda), dos cuerdas casi al unísono que
    laten, agudos que caen antes que los graves y un martillo blando (dureza baja = más apagado). Devuelve (m,)."""
    B = 0.00035
    k = np.arange(1, 25)
    k = k[k * f0 < 9000]
    razones = k * np.sqrt(1 + B * k ** 2)
    pesos = (1.0 / k ** 1.5) / (1.0 + (k * f0 / (1400.0 * dureza)) ** 2)
    taus = 6.5 * (261.6 / f0) ** 0.45 / (1.0 + 0.35 * (k - 1))
    s = 0
    for cents in cuerdas:
        s = s + percutido(f0 * 2 ** (cents / 1200.0), razones, pesos, taus, rng, ataque=0.004)
    return s


# ---------------------------------------------------------------- los sonidos de Eno
# Cada pad es un lazo con UNA nota y mucho silencio (la cola de la reverberación lo llena), como en Music for Airports 2/1:
# Eno quería «silencio al menos el doble de largo que el sonido» (Tamm, 1988) y largos que no vuelven a coincidir.
def _formante_a(f):
    """Peso espectral de la vocal «a» (formantes 700, 1200 y 2600 Hz). Los formantes no se transponen: son la boca."""
    return (1.0 * np.exp(-0.5 * ((f - 700) / 110) ** 2) + 0.5 * np.exp(-0.5 * ((f - 1200) / 150) ** 2)
            + 0.25 * np.exp(-0.5 * ((f - 2600) / 300) ** 2) + 0.02)


def _formante_o(f):
    """Peso espectral de la vocal «o» (formantes 450, 800 y 2400 Hz)."""
    return (1.0 * np.exp(-0.5 * ((f - 450) / 90) ** 2) + 0.45 * np.exp(-0.5 * ((f - 800) / 120) ** 2)
            + 0.12 * np.exp(-0.5 * ((f - 2400) / 300) ** 2) + 0.015)


def _coro(seg, t, nombre, bases, formante, exponente, armonicos, env):
    rng = _rng(nombre)
    x = np.zeros((2, muestras(seg)))
    for base, ganancia in bases:
        for cents in (-7.0, 0.0, 6.0):
            f0 = t(base) * 2 ** (cents / 1200.0)
            k = np.arange(1, armonicos + 1)
            x += voz(seg, f0, ganancia * formante(f0 * k) / k ** exponente, rng, respiracion=0.3, deriva_cents=3.0,
                     pan=rng.uniform(-0.6, 0.6), bandas=0.25)
    return x * env, rng


def coro(seg=23.5, t=T0):
    """Tres voces «ah» sobre La, una sola nota de unos 7 s por lazo."""
    x, rng = _coro(seg, t, "coro", ((220.0, 1.0), (440.0, 0.3)), _formante_a, 0.8, 28, nota(seg, 0.3, 1.6, 2.4, 2.8))
    aire_ = ruido_periodico(seg, rng, lambda f: ((f > 1200) & (f < 5000)) * 1.0 / (1.0 + (f / 3000.0) ** 2))
    x = x + 0.05 * np.sqrt(np.mean(x ** 2)) * aire_ * nota(seg, 0.3, 1.6, 2.4, 2.8)
    return normalizar(reverb_circular(x, rng, t60=7.0, mezcla=0.65))


def voz_baja(seg=28.5, t=T0):
    """Voces graves cantando «oh» sobre Re y La, una nota de unos 9 s."""
    x, rng = _coro(seg, t, "voz_baja", ((73.42, 1.0), (110.0, 0.6), (146.83, 0.5)), _formante_o, 0.7, 36,
                   nota(seg, 0.6, 2.4, 3.6, 3.0))
    return normalizar(reverb_circular(x, rng, t60=8.0, mezcla=0.6))


def cuerdas(seg=25.875, t=T0):
    """Cuerdas sintéticas (a la Solina) sobre Re: entrada lenta de 3 s, una sola nota de unos 11 s."""
    rng = _rng("cuerdas")
    x = np.zeros((2, muestras(seg)))
    for base, ganancia in ((146.83, 1.0), (293.66, 0.7)):
        for cents in (-9.0, 1.0, 8.0):
            f0 = t(base) * 2 ** (cents / 1200.0)
            k = np.arange(1, 36)
            x += voz(seg, f0, ganancia / k / (1.0 + (f0 * k / 2000.0) ** 3), rng, respiracion=0.2, deriva_cents=4.0,
                     pan=rng.uniform(-0.6, 0.6), bandas=0.2)
    arco_ = ruido_periodico(seg, rng, lambda f: ((f > 2000) & (f < 6500)) * 1.0 / (1.0 + (f / 4000.0) ** 2))
    x = (x + 0.03 * np.sqrt(np.mean(x ** 2)) * arco_) * nota(seg, 0.5, 3.2, 3.5, 4.2)
    return normalizar(reverb_circular(x, rng, t60=6.0, mezcla=0.55))


def cristal(seg=29.9375, t=T0):
    """Armónica de cristal sobre Fa (la tercera): una campanada con ataque rápido y cola larguísima."""
    rng = _rng("cristal")
    x = np.zeros((2, muestras(seg)))
    razones = np.array([1.0, 2.002, 3.01, 4.03, 5.41, 6.8])
    pesos = np.array([1.0, 0.5, 0.3, 0.2, 0.12, 0.06])
    for base, ganancia in ((698.46, 1.0), (1046.5, 0.5)):
        for latido in (0.0, 5.0 / seg):          # dos copias separadas por 5 ciclos de batido en el lazo
            x += senos(seg, t(base) * razones + latido, ganancia * pesos, rng, respiracion=0.3, deriva_cents=2.0)
    x = x * golpe(seg, 0.4, 0.08, 3.2)
    return normalizar(reverb_circular(x, rng, t60=10.0, mezcla=0.75, agudos_hz=9000.0))


def aire(seg=20.0, t=T0):
    """Viento afinado en Re, La y Fa: una exhalación de unos 6 s."""
    rng = _rng("aire")
    x = np.zeros((2, muestras(seg)))
    for base, ganancia in ((146.83, 1.0), (220.0, 0.8), (349.23, 0.6)):
        b = t(base)

        def magnitud(f, b=b):
            m = np.zeros_like(f)
            for k in range(1, 40):
                m += np.exp(-0.5 * ((f - b * k) / (0.006 * b * k + 1.0)) ** 2) / k
            return m / (1.0 + (f / 1800.0) ** 2)
        x += ganancia * modular(ruido_periodico(seg, rng, magnitud), seg, rng, 0.5, 2, 9)
    x = x * nota(seg, 0.5, 2.2, 1.8, 2.8)
    return normalizar(reverb_circular(x, rng, t60=7.0, mezcla=0.55))


def dron(seg=31.5, t=T0):
    """Dron grave en Re (este sí es continuo): fundamental, quinta y octava con batidos lentísimos."""
    rng = _rng("dron")
    frecs = [t(36.71), t(36.71) + 0.07, t(73.42), t(73.42) + 0.1, t(110.0), t(146.83), t(220.0)]
    amps = [1.0, 0.8, 0.7, 0.55, 0.3, 0.12, 0.05]
    x = senos(seg, frecs, amps, rng, respiracion=0.25, deriva_cents=1.5, ancho=0.3)
    return normalizar(reverb_circular(x, rng, t60=6.0, mezcla=0.35, agudos_hz=2500.0), pico_db=-9.0)


def armonio(seg=17.0, t=T0):
    """Armonio de lengüetas sobre Re: acorde abierto (Re, La, Re) con armónicos impares, una sola respiración de unos 8 s."""
    rng = _rng("armonio")
    x = np.zeros((2, muestras(seg)))
    for base, ganancia in ((146.83, 1.0), (220.0, 0.7), (293.66, 0.6)):
        for cents in (-5.0, 4.0):
            f0 = t(base) * 2 ** (cents / 1200.0)
            k = np.arange(1, 24)
            peso = np.where(k % 2 == 1, 1.0, 0.35) / k ** 0.9
            x += voz(seg, f0, ganancia * peso / (1.0 + (f0 * k / 2500.0) ** 2), rng, respiracion=0.15, deriva_cents=2.0,
                     pan=rng.uniform(-0.6, 0.6))
    x = x * nota(seg, 0.4, 2.2, 3.0, 3.2)
    return normalizar(reverb_circular(x, rng, t60=4.5, mezcla=0.4, agudos_hz=5000.0))


def campana(seg=35.0, t=T0):
    """Campana grave de bronce: una sola campanada inarmónica sobre Re, con una cola de más de 15 s."""
    rng = _rng("campana")
    tercera = 1.26 if t.tercera_mayor else 1.19        # campana de tercera mayor (las hay fundidas así) para no chocar en mayor, lidio y mixolidio
    razones = np.array([0.5, 1.0, tercera, 1.56, 2.0, 2.47, 2.74, 3.76])
    pesos = np.array([0.6, 1.0, 0.7, 0.5, 0.45, 0.3, 0.2, 0.12])
    x = senos(seg, t(146.83) * razones, pesos, rng, respiracion=0.1, deriva_cents=1.0, ancho=0.5)
    x = x * golpe(seg, 0.5, 0.02, 4.5)
    return normalizar(reverb_circular(x, rng, t60=9.0, mezcla=0.45, agudos_hz=7000.0))


# ---------------------------------------------------------------- ambient cálido (Boards of Canada, Harold Budd)
def casete(seg=18.0, t=T0):
    """Acorde de casete (Boards of Canada): Re menor con novena en sierras suaves, con el «wow» de una cinta gastada
    que desafina todo el acorde a la vez, siseo y agudos apagados."""
    rng = _rng("casete")
    wow = vaiven(seg, rng, 14.0, 0.45) + vaiven(seg, rng, 2.0, 5.5)              # vaivén lento y temblor de motor
    x = np.zeros((2, muestras(seg)))
    for base, g in ((146.83, 1.0), (220.0, 0.8), (261.63, 0.6), (349.23, 0.55), (659.26, 0.3)):
        for cents in (-6.0, 5.0):
            x += voz(seg, t(base) * 2 ** (cents / 1200.0), g * sierra(40, 1.3, 9), rng, deriva_cents=2.0,
                     pan=rng.uniform(-0.5, 0.5), desvio=wow, bandas=0.15)
    x = filtrar(x * nota(seg, 0.4, 1.4, 6.0, 4.0), paso_bajo(2600.0, 3))
    siseo = ruido_periodico(seg, rng, lambda f: ((f > 2500) & (f < 10000)) * 1.0)
    x = x + 0.012 * np.max(np.abs(x)) * siseo
    return normalizar(reverb_circular(x, rng, t60=3.5, mezcla=0.35, agudos_hz=4500.0))


def piano_budd(seg=30.75, t=T0):
    """Piano en niebla (Harold Budd con Eno, The Pearl): un acorde blando de Re con novena y, más tarde, el sexto
    grado, con el pedal pisado y mucha reverberación."""
    rng = _rng("piano_budd")
    x = np.zeros((2, muestras(seg)))
    for inicio, notas in ((0.3, ((293.66, -0.3, 1.0), (440.0, 0.25, 0.7), (659.26, 0.05, 0.45))),
                          (14.0, ((233.08, -0.35, 0.85), (349.23, 0.3, 0.6), (523.25, 0.0, 0.4)))):
        for f, pan, g in notas:
            _sumar_circular(x, inicio + rng.uniform(0, 0.03), _paneo(g * piano_golpe(t(f), rng, dureza=0.8), pan))
    return normalizar(reverb_circular(x, rng, t60=8.0, mezcla=0.55, agudos_hz=5000.0))


# ---------------------------------------------------------------- cine y sintes (Vangelis, Jóhann Jóhannsson)
def cs80(seg=32.25, t=T0):
    """Bronces CS-80 (Vangelis, Blade Runner): acorde de Re menor en sierras dobles, el filtro se abre lento después
    del ataque y el vibrato entra tarde, como con la presión de tecla del CS-80."""
    rng = _rng("cs80")
    env = nota(seg, 0.5, 1.8, 7.0, 5.0)
    filtro = 0.25 + 0.75 * nota(seg, 0.8, 3.2, 3.0, 6.0)
    vib_env = nota(seg, 3.2, 2.0, 3.6, 3.0)
    x = np.zeros((2, muestras(seg)))
    for base, g in ((146.83, 1.0), (174.61, 0.75), (220.0, 0.8), (293.66, 0.6)):
        for cents in (-7.0, 7.0):
            vib = vaiven(seg, rng, 11.0, 5.2) * vib_env
            x += voz(seg, t(base) * 2 ** (cents / 1200.0), g * sierra(60, 1.0, 26), rng, deriva_cents=3.0,
                     pan=rng.uniform(-0.6, 0.6), desvio=vib, grupos=[(4, 12, filtro), (13, 60, filtro ** 2.5)])
    return normalizar(reverb_circular(x * env, rng, t60=6.5, mezcla=0.5, agudos_hz=7000.0))


def cello_lento(seg=34.0, t=T0):
    """Cuerdas graves (Jóhann Jóhannsson): cellos y violas sul tasto en Re menor abierto, entrada de 5 s, vibrato lento
    y el roce del arco."""
    rng = _rng("cello_lento")
    x = np.zeros((2, muestras(seg)))
    for base, g in ((73.42, 1.0), (110.0, 0.75), (174.61, 0.55)):
        for cents in (-8.0, 0.0, 7.0):
            f0 = t(base) * 2 ** (cents / 1200.0)
            k = np.arange(1, 50)
            x += voz(seg, f0, g * sierra(49, 1.1) / (1.0 + (f0 * k / 900.0) ** 2), rng, deriva_cents=4.0,
                     pan=rng.uniform(-0.55, 0.55), desvio=vaiven(seg, rng, 6.0, 4.6), bandas=0.2)
    roce = ruido_periodico(seg, rng, lambda f: ((f > 900) & (f < 4000)) * 1.0)
    env = nota(seg, 0.6, 5.0, 8.0, 6.0)
    x = (x + 0.02 * np.max(np.abs(x)) * roce) * env
    return normalizar(reverb_circular(x, rng, t60=5.5, mezcla=0.45, agudos_hz=4000.0))


def cuerda_inversa(seg=24.5, t=T0):
    """Cuerda invertida: un acorde de cuerdas que crece hacia el final y una reverb al revés que lo anticipa, como
    una cinta dada vuelta."""
    rng = _rng("cuerda_inversa")
    tt = _tiempo(seg)
    x = np.zeros((2, tt.size))
    for base, g in ((146.83, 1.0), (220.0, 0.8), (293.66, 0.6), (349.23, 0.5)):
        x += voz(seg, t(base), g * sierra(40, 1.0, 14), rng, deriva_cents=3.0, pan=rng.uniform(-0.6, 0.6), bandas=0.15)
    t0, largo = 6.0, 6.5
    env = np.where((tt >= t0) & (tt < t0 + largo), ((tt - t0) / largo) ** 2.5, 0.0)
    corte = (tt >= t0 + largo) & (tt < t0 + largo + 0.08)
    env[corte] = np.cos(0.5 * np.pi * (tt[corte] - t0 - largo) / 0.08) ** 2
    x = x * env
    al_reves = reverb_circular(x[:, ::-1].copy(), rng, t60=5.0, mezcla=1.0, agudos_hz=5000.0)[:, ::-1]
    return normalizar(0.6 * x + al_reves)


# ---------------------------------------------------------------- etéreo (Sigur Rós, Cocteau Twins, Slowdive)
def arco(seg=36.5, t=T0):
    """Guitarra con arco (Jónsi, Sigur Rós): Re y La que crecen con el pedal de volumen, y una reverb de octava arriba."""
    rng = _rng("arco")
    seco = np.zeros((2, muestras(seg)))
    octava = np.zeros_like(seco)
    for base, g in ((146.83, 1.0), (220.0, 0.8), (293.66, 0.55), (329.63, 0.2)):
        for cents in (-4.0, 4.0):
            f0 = t(base) * 2 ** (cents / 1200.0)
            pan = rng.uniform(-0.6, 0.6)
            seco += voz(seg, f0, g * sierra(40, 1.2, 16), rng, deriva_cents=5.0, pan=pan, bandas=0.25)
            octava += voz(seg, 2 * f0, 0.35 * g * sierra(12, 1.6), rng, deriva_cents=5.0, pan=-pan)
    env = nota(seg, 0.5, 4.0, 6.0, 7.0)
    return normalizar(shimmer(filtrar(seco * env, paso_bajo(3200.0, 2)), octava * env, rng, t60=9.0, mezcla=0.6))


def halo(seg=39.0, t=T0):
    """Halo (Cocteau Twins, Slowdive): un acorde de Re menor con novena casi sin armónicos que florece despacio,
    nota por nota con su propio ataque, en una reverb larguísima con brillo de octava."""
    rng = _rng("halo")
    seco = np.zeros((2, muestras(seg)))
    octava = np.zeros_like(seco)
    for (base, g), ataque in zip(((293.66, 1.0), (349.23, 0.7), (440.0, 0.8), (523.25, 0.5), (659.26, 0.45)), (2.0, 3.0, 2.5, 4.0, 5.0)):
        env = nota(seg, 0.5, ataque, 9.0 - ataque, 7.0)
        pan = rng.uniform(-0.7, 0.7)
        seco += voz(seg, t(base), g * np.array([1.0, 0.25, 0.08, 0.03]), rng, respiracion=0.2, deriva_cents=4.0, pan=pan) * env
        octava += voz(seg, 2 * t(base), 0.4 * g * np.array([1.0, 0.1]), rng, deriva_cents=4.0, pan=-pan) * env
    return normalizar(shimmer(seco, octava, rng, t60=12.0, mezcla=0.8, agudos_hz=9000.0))


# ---------------------------------------------------------------- electrónica oscura (Burial, Aphex Twin)
def lluvia_burial(seg=37.5, t=T0):
    """Lluvia de Burial: lluvia de ciudad y crujido de vinilo sobre un acorde menor apagado, como oído desde otra pieza."""
    rng = _rng("lluvia_burial")
    n = muestras(seg)
    lluvia_ = ruido_periodico(seg, rng, lambda f: (f > 150) / (1.0 + (f / 2500.0) ** 2) / np.sqrt(np.maximum(f, 1.0) / 150.0))
    gotas = np.zeros((2, n))
    for _ in range(int(seg * 9)):
        m = int(0.012 * SR)
        g = _ruido_alto(m, rng, 2500.0) * np.exp(-np.arange(m) / SR / 0.003) * float(rng.uniform(0.2, 1.0))
        _sumar_circular(gotas, float(rng.uniform(0, seg)), _paneo(g, float(rng.uniform(-0.9, 0.9))))
    crujido = np.zeros((2, n))
    for _ in range(int(seg * 6)):
        m = int(0.004 * SR)
        r = _ruido_alto(m, rng, 1500.0) * np.exp(-np.arange(m) / SR / 0.0007) * float(rng.uniform(0.2, 1.0))
        _sumar_circular(crujido, float(rng.uniform(0, seg)), _paneo(r, float(rng.uniform(-0.4, 0.4))))
    acorde = np.zeros((2, n))
    for base, g in ((146.83, 1.0), (174.61, 0.7), (220.0, 0.7), (261.63, 0.45)):
        acorde += voz(seg, t(base), g * sierra(20, 1.4), rng, respiracion=0.45, deriva_cents=6.0, pan=rng.uniform(-0.5, 0.5))
    acorde = filtrar(acorde, paso_bajo(650.0, 4))
    rms = lambda y: np.sqrt(np.mean(y ** 2)) + 1e-18   # noqa: E731
    ruido_ = filtrar(lluvia_ / rms(lluvia_) * 0.5 + gotas / rms(gotas) * 0.2 + crujido / rms(crujido) * 0.1, paso_bajo(3500.0, 2))
    x = ruido_ / rms(ruido_) * 0.45 + acorde / rms(acorde) * 0.75          # oída desde otra pieza: sin agudos
    return normalizar(reverb_circular(x, rng, t60=2.5, mezcla=0.25, agudos_hz=4000.0))


def voces_cortadas(seg=16.0, t=T0):
    """Voces cortadas (Burial): sílabas «ah» agudas, cortas e irregulares, en Re y La, con la afinación que se mece."""
    rng = _rng("voces_cortadas")
    tt = _tiempo(seg)
    x = np.zeros((2, tt.size))
    cortes = {587.33: [(0.25, 0.5), (1.05, 0.25), (5.6, 0.35), (9.1, 1.3)], 440.0: [(2.3, 1.2), (6.15, 0.3), (12.4, 0.9)]}
    for base, trozos in cortes.items():
        compuerta = np.zeros_like(tt)
        for inicio, dur in trozos:
            compuerta += nota(seg, inicio, 0.02, dur, 0.18)
        f0 = t(base)
        k = np.arange(1, 30)
        mecer = vaiven(seg, rng, 9.0, 0.9)
        x += voz(seg, f0, _formante_a(f0 * k / 1.25) / k ** 0.6, rng, deriva_cents=6.0, pan=rng.uniform(-0.4, 0.4),
                 desvio=mecer) * compuerta
    x = filtrar(x, paso_bajo(5000.0, 2))
    return normalizar(reverb_circular(x, rng, t60=4.0, mezcla=0.5, agudos_hz=6000.0))


def sombra(seg=41.0, t=T0):
    """Sombra (Aphex Twin, Selected Ambient Works II): Re y La muy graves y apagados, con batidos lentísimos, que
    aparecen y se van en una sala enorme."""
    rng = _rng("sombra")
    x = np.zeros((2, muestras(seg)))
    for base, g in ((73.42, 1.0), (110.0, 0.7), (146.83, 0.45), (174.61, 0.18)):
        for cents in (-3.5, 3.5):
            x += voz(seg, t(base) * 2 ** (cents / 1200.0), g * np.array([1.0, 0.35, 0.18, 0.08, 0.05]), rng,
                     respiracion=0.3, deriva_cents=2.0, pan=rng.uniform(-0.5, 0.5))
    x = filtrar(x * nota(seg, 1.0, 6.0, 14.0, 9.0), paso_bajo(700.0, 3))
    return normalizar(reverb_circular(x, rng, t60=8.0, mezcla=0.55, agudos_hz=2500.0), pico_db=-7.0)


# ---------------------------------------------------------------- campanas
def orbita(seg=21.0, t=T0):
    """Cristal orbital: campanas de metal (Re, La y Mi agudos) golpeadas juntas, que giran de un oído al otro."""
    rng = _rng("orbita")
    n = muestras(seg)
    tt = np.arange(n) / SR
    razones, pesos, taus = [1.0, 2.756, 5.404, 8.933], [1.0, 0.45, 0.22, 0.1], [5.0, 2.4, 1.1, 0.5]
    x = np.zeros((2, n))
    for inicio, notas in ((0.2, (587.33, 880.0, 1318.5)), (10.5, (880.0, 1174.66))):
        for f in notas:
            capa = np.zeros((2, n))
            _sumar_circular(capa, inicio, percutido(t(f), razones, pesos, taus, rng, latido_hz=1.2))
            giro = np.sin(2 * np.pi * int(rng.integers(2, 5)) * tt / seg + rng.uniform(0, 2 * np.pi)) * 0.85
            x += _paneo(capa[0], giro)
    return normalizar(reverb_circular(x, rng, t60=7.0, mezcla=0.55, agudos_hz=8000.0))


def campana_tubular(seg=43.5, t=T0):
    """Campana tubular de orquesta: Re y, mucho después, La. Los parciales de un tubo (9, 25, 49, 81, 121, 169) dan
    la nota que se oye en los tres de arriba."""
    rng = _rng("campana_tubular")
    razones = np.array([9, 25, 49, 81, 121, 169]) / 40.5
    pesos, taus = [0.12, 0.3, 0.55, 1.0, 0.7, 0.45], [9.0, 7.0, 5.5, 4.5, 3.0, 2.0]
    x = np.zeros((2, muestras(seg)))
    for inicio, f, pan in ((0.3, 293.66, -0.25), (21.0, 220.0, 0.3)):
        _sumar_circular(x, inicio, _paneo(percutido(t(f), razones, pesos, taus, rng, ataque=0.002, latido_hz=0.7), pan))
    return normalizar(reverb_circular(x, rng, t60=6.0, mezcla=0.4, agudos_hz=7000.0))


def cuenco(seg=45.0, t=T0):
    """Cuenco tibetano en La: un golpe suave y parciales (1; 2,71; 5,15; 8,17) que laten lento mientras se apagan."""
    rng = _rng("cuenco")
    x = np.zeros((2, muestras(seg)))
    for pan in (-0.5, 0.5):                     # dos golpes con fases propias por lado: ancho sin cancelarse en mono
        golpe_ = percutido(t(220.0), [1.0, 2.71, 5.15, 8.17], [1.0, 0.6, 0.32, 0.14], [8.0, 5.0, 3.0, 1.8], rng,
                           ataque=0.008, latido_hz=1.1)
        _sumar_circular(x, 0.4, _paneo(golpe_, pan))
    return normalizar(reverb_circular(x, rng, t60=5.0, mezcla=0.35, agudos_hz=6000.0))


# ---------------------------------------------------------------- los sonidos «a lo Alva Noto» (secos, digitales, casi sin reverberación)
# Carsten Nicolai trabaja con senos puros, clics y pulsos de graves: nada de colas largas, el silencio es parte de la pieza.
def _rafaga_tono(seg, inicios, frecuencia, dur, rng, pan=0.0, ataque=0.002):
    """Pitidos cortos de un seno con frecuencia de ciclos enteros en el lazo. `inicios` en segundos. Devuelve (2, n)."""
    tt = _tiempo(seg)
    onda = np.sin(2 * np.pi * _ciclos(frecuencia, seg) * tt)
    env = np.zeros_like(tt)
    for t0 in inicios:
        m = (tt >= t0) & (tt < t0 + dur)
        local = (tt[m] - t0) / dur
        env[m] = np.minimum(1.0, (tt[m] - t0) / ataque) * (1.0 - local) ** 2
    return _paneo(onda * env, pan)


def seno(seg=27.0, t=T0):
    """Dos senos puros muy agudos (Re y La) con un batido lento, que entran y salen en tres ráfagas largas. Todo seco."""
    rng = _rng("seno")
    x = senos(seg, [t(1174.66), t(1174.66) + 3.0 / seg * 4, t(1760.0)], [1.0, 0.8, 0.5], rng, respiracion=0.0, ancho=0.7)
    puertas = nota(seg, 1.0, 0.05, 3.0, 0.05) + nota(seg, 9.5, 0.05, 1.5, 0.05) + nota(seg, 17.0, 0.05, 4.5, 0.05)
    return normalizar(x * np.minimum(puertas, 1.0), pico_db=-6.0)


def sub_tic(seg=22.0, t=T0):
    """Un seno grave en Re que late en pulsos secos de 90 ms, con un patrón que no cae en rejilla regular."""
    rng = _rng("sub_tic")
    inicios = [0.0, 1.5, 3.0, 4.5, 6.75, 7.5, 9.0, 12.0, 13.5, 15.0, 15.75, 18.0, 19.5, 21.0]
    x = _rafaga_tono(seg, inicios, t(36.71), 0.55, rng, pan=0.0, ataque=0.004)
    x += 0.35 * _rafaga_tono(seg, inicios, t(73.42), 0.25, rng, pan=0.0, ataque=0.004)
    return normalizar(x, pico_db=-6.0)


def lluvia(seg=33.0, t=T0):
    """Pitidos de 4 a 12 ms entre 2 y 9 kHz, dispersos y panoramizados: lluvia digital, sin cola."""
    rng = _rng("lluvia")
    x = np.zeros((2, muestras(seg)))
    for _ in range(95):
        f = float(rng.choice([2349.3, 2637.0, 3520.0, 4698.6, 5274.0, 7040.0, 9397.3]))      # Re, Mi y La agudos
        x += float(rng.uniform(0.3, 1.0)) * _rafaga_tono(seg, [float(rng.uniform(0.2, seg - 0.3))], t(f), float(rng.uniform(0.004, 0.012)),
                                                          rng, pan=float(rng.uniform(-0.9, 0.9)), ataque=0.0008)
    return normalizar(x, pico_db=-6.0)


def nieve(seg=19.0, t=T0):
    """Estática fina entre 6 y 14 kHz en ráfagas cortas y suaves, como interferencia de un aparato lejano (sin altura)."""
    rng = _rng("nieve")
    base = ruido_periodico(seg, rng, lambda f: ((f > 6000) & (f < 14000)) * 1.0)
    tt = _tiempo(seg)
    puerta = np.zeros_like(tt)
    for t0, dur in ((0.5, 0.35), (2.0, 0.12), (2.4, 0.12), (6.0, 0.8), (9.5, 0.2), (9.9, 0.2), (10.3, 0.2), (14.0, 1.2), (17.2, 0.08)):
        m = (tt >= t0) & (tt < t0 + dur)
        puerta[m] = np.sin(np.pi * (tt[m] - t0) / dur) ** 2
    return normalizar(base * puerta, pico_db=-6.0)


# ---------------------------------------------------------------- sonidos de «estilos» (trap, hip hop, rock, electrónica...)
# Todos son lazos periódicos: lo que suena al final de un golpe se enrolla al principio (suma circular), así el empalme no se oye.
def _ruido_alto(m, rng, desde_hz):
    """Ruido blanco de m muestras filtrado por encima de `desde_hz` (para charles y gotas)."""
    x = rng.standard_normal(m)
    esp = np.fft.rfft(x)
    f = np.fft.rfftfreq(m, 1.0 / SR)
    esp *= 1.0 / (1.0 + (desde_hz / np.maximum(f, 1.0)) ** 4)
    return np.fft.irfft(esp, m)


def bajo808(seg=6.4, t=T0):
    """Bajo 808 de trap (150 bpm, 16 pulsos): seno grave con caída de tono rápida, cola larga y saturación."""
    rng = _rng("bajo808")
    x = np.zeros((2, muestras(seg)))
    pulso = 60.0 / 150.0
    notas = [(0, 36.71, 2.0), (1.5, 36.71, 1.0), (4, 43.65, 2.0), (6.5, 32.70, 1.5), (8, 36.71, 2.0), (9.5, 36.71, 1.0), (12, 55.0, 1.5), (14.5, 36.71, 1.0)]
    for pulsos, f0, largo in notas:
        tt = np.arange(int(min(largo * pulso * 2.2, seg * 0.9) * SR)) / SR
        f = t(f0) * (1.0 + 2.0 * np.exp(-tt / 0.035))                         # caída de tono al principio del golpe
        fase = 2 * np.pi * np.cumsum(f) / SR
        env = np.minimum(1.0, tt / 0.004) * np.exp(-tt / (0.55 * largo * pulso))
        _sumar_circular(x, pulsos * pulso, np.tanh(2.5 * np.sin(fase) * env) * 0.9)
    return normalizar(x, pico_db=-6.0)


def hats_trap(seg=6.4, t=T0):
    """Charles de trap (150 bpm, 16 pulsos): corcheas con ráfagas rápidas al final de cada compás y algún charles abierto."""
    rng = _rng("hats_trap")
    x = np.zeros((2, muestras(seg)))
    pulso = 60.0 / 150.0
    for corchea in range(32):
        t0 = corchea * pulso / 2
        vel = 1.0 if corchea % 2 == 0 else 0.55
        golpes = [t0 + k * pulso / 12 for k in range(6)] if corchea % 8 == 7 else [t0]
        for g in golpes:
            m = int(0.05 * SR)
            r = _ruido_alto(m, rng, 7000.0) * np.exp(-np.arange(m) / SR / 0.012) * vel * float(rng.uniform(0.7, 1.0))
            _sumar_circular(x, g, _paneo(r, float(rng.uniform(-0.3, 0.3))))
    for corchea in (5, 13, 21):                                            # charles abierto
        m = int(0.25 * SR)
        _sumar_circular(x, corchea * pulso / 2, _ruido_alto(m, rng, 6000.0) * np.exp(-np.arange(m) / SR / 0.07) * 0.7)
    return normalizar(x, pico_db=-6.0)


def bajo_hiphop(seg=5.0, t=T0):
    """Bajo profundo de hip hop boom bap (96 bpm, 8 pulsos): notas redondas y cortas con un toque de armónicos."""
    rng = _rng("bajo_hiphop")
    x = np.zeros((2, muestras(seg)))
    pulso = 60.0 / 96.0
    for pulsos, f0 in [(0, 36.71), (2.5, 43.65), (3.0, 36.71), (4.0, 32.70), (6.5, 36.71), (7.0, 41.20)]:
        tt = np.arange(int(0.9 * SR)) / SR
        f = t(f0)
        env = np.minimum(1.0, tt / 0.006) * np.exp(-tt / 0.28)
        s_ = (np.sin(2 * np.pi * f * tt) + 0.35 * np.sin(2 * np.pi * 2 * f * tt) + 0.15 * np.sin(2 * np.pi * 3 * f * tt)) * env
        _sumar_circular(x, pulsos * pulso, np.tanh(1.6 * s_))
    return normalizar(x, pico_db=-6.0)


def motor(seg=4.0, t=T0):
    """Motor de bajo (electro, 120 bpm, 8 pulsos): una sierra grave en Re con el filtro que se cierra en cada nota,
    sincopada; nada de arpegio, se queda en la tónica, la quinta y la séptima."""
    rng = _rng("motor")
    x = np.zeros((2, muestras(seg)))
    pulso = 0.5
    for pulsos, f0, largo in [(0, 73.42, 1.0), (1.5, 73.42, 0.5), (2.5, 146.83, 0.4), (3.5, 110.0, 0.5), (4, 73.42, 1.0), (5.5, 130.81, 0.4), (7, 110.0, 0.8)]:
        f = t(f0)
        tt = np.arange(int(largo * pulso * SR + 0.08 * SR)) / SR
        s_ = np.zeros_like(tt)
        for k in range(1, int(5000 / f)):
            s_ += np.sin(2 * np.pi * k * f * tt) / k * np.exp(-tt * (2.0 + 1.6 * k))         # filtro que se cierra
        env = np.minimum(1.0, tt / 0.004) * np.minimum(1.0, np.maximum(0.0, (largo * pulso + 0.08 - tt) / 0.08))
        _sumar_circular(x, pulsos * pulso, _paneo(np.tanh(1.4 * s_ * env), float(rng.uniform(-0.15, 0.15))))
    return normalizar(reverb_circular(x, rng, t60=0.8, mezcla=0.12), pico_db=-6.0)


def polvo_vinilo(seg=8.0, t=T0):
    """Crujido de vinilo: chasquidos diminutos dispersos sobre un siseo muy suave (sin altura)."""
    rng = _rng("polvo_vinilo")
    x = np.zeros((2, muestras(seg)))
    for _ in range(int(seg * 14)):
        m = int(0.004 * SR)
        r = _ruido_alto(m, rng, 1500.0) * np.exp(-np.arange(m) / SR / 0.0007) * float(rng.uniform(0.2, 1.0))
        _sumar_circular(x, float(rng.uniform(0, seg)), np.array([r * float(rng.uniform(0.3, 1.0)), r * float(rng.uniform(0.3, 1.0))]))
    siseo = ruido_periodico(seg, rng, lambda f: ((f > 2000) & (f < 9000)) * 1.0 / (1.0 + (f / 5000.0) ** 2))
    x = x / (np.max(np.abs(x)) + 1e-12) + 0.04 * siseo
    return normalizar(x, pico_db=-6.0)


def drone_oscuro(seg=16.0, t=T0):
    """Zumbido oscuro y saturado en Re (para trap y metal): graves desafinados, armónicos que se rompen, tremolo lento."""
    rng = _rng("drone_oscuro")
    x = np.zeros((2, muestras(seg)))
    for (f0, g), pan in zip(((36.71, 1.0), (36.71 * 1.004, 0.8), (73.42, 0.7), (110.0, 0.45), (146.83, 0.3)), (-0.2, 0.2, -0.75, 0.75, 0.0)):
        x += g * voz(seg, t(f0), sierra(13), rng, respiracion=0.2, deriva_cents=6.0, pan=pan, bandas=0.3)       # armónicos abiertos a los lados
    x = np.tanh(3.0 * x / (np.max(np.abs(x)) + 1e-12))
    x = filtrar(x, paso_bajo(1800.0))
    return normalizar(modular(x, seg, rng, 0.35, 3, 7), pico_db=-9.0)


def flauta_cinta(seg=14.0, t=T0):
    """Flautas de cinta tipo mellotron (psicodelia de los 60): Re con su quinta, vibrato lento y ruido de cinta."""
    rng = _rng("flauta_cinta")
    x = np.zeros((2, muestras(seg)))
    for f0, g in ((293.66, 1.0), (293.66 * 1.006, 0.8), (440.0, 0.35)):
        x += g * voz(seg, t(f0), [1.0, 0.28, 0.12, 0.05, 0.03, 0.02, 0.01], rng, respiracion=0.25, deriva_cents=18.0,
                     pan=rng.uniform(-0.7, 0.7))
    soplo = ruido_periodico(seg, rng, lambda f: ((f > 2500) & (f < 7000)) * 1.0)
    x = (x + 0.03 * np.sqrt(np.mean(x ** 2)) * soplo) * nota(seg, 0.4, 1.4, 5.2, 3.6)
    return normalizar(reverb_circular(x, rng, t60=3.5, mezcla=0.3, agudos_hz=4500.0), pico_db=-6.0)


# id -> (función, largo del lazo en segundos, nombre, descripción de una línea, familia, tags[])
# tags: cualidades de timbre para buscar por "cómo suena"
CATALOGO = {
    "coro": (coro, 23.5, "Coro de cinta", "Una nota «ah» de tres voces que vuelve cada 23,5 s, el primer largo que Eno cita para Music for Airports 2/1.", "eno", ["aire", "vocal", "largo", "con_cola", "suave", "armonico"]),
    "cuerdas": (cuerdas, 25.875, "Cuerdas lejanas", "Una nota de cuerdas sintéticas que entra despacio y vuelve cada 25,875 s (el segundo largo que cita Eno).", "eno", ["cuerdas", "largo", "con_cola", "suave", "envolvente", "calido"]),
    "cristal": (cristal, 29.9375, "Armónica de cristal", "Una campanada de cristal con cola de 10 s que vuelve cada 29,9375 s (el tercer largo que cita Eno).", "eno", ["brillante", "percussivo", "largo", "con_cola", "campana", "agudo"]),
    "aire": (aire, 20.0, "Viento afinado", "Una exhalación que solo suena en los armónicos del acorde, cada 20 s.", "eno", ["aire", "vocal", "medio", "con_cola", "suave", "etereo"]),
    "dron": (dron, 31.5, "Dron grave", "Fundamental, quinta y octava graves, continuo, con batidos casi imperceptibles.", "eno", ["grave", "continuo", "largo", "sin_cola", "profundo", "hipnotico"]),
    "armonio": (armonio, 17.0, "Armonio", "Un acorde abierto de armonio, una respiración de unos 8 s cada 17 s.", "eno", ["organico", "vocal", "medio", "con_cola", "calido", "armonico"]),
    "voz_baja": (voz_baja, 28.5, "Voces graves", "Voces graves cantando «oh», una nota de unos 9 s cada 28,5 s.", "eno", ["vocal", "grave", "largo", "con_cola", "profundo", "oscuro"]),
    "casete": (casete, 18.0, "Acorde de casete", "Acorde menor con novena en sierras suaves y el vaivén de una cinta gastada.", "calido", ["vintage", "calido", "medio", "con_cola", "wow", "nostalgico"]),
    "piano_budd": (piano_budd, 30.75, "Piano en niebla", "Dos acordes de piano blando con el pedal pisado y mucha reverb.", "calido", ["piano", "suave", "largo", "con_cola", "reverb", "calido"]),
    "cs80": (cs80, 32.25, "Bronces CS-80", "Acorde de sierras dobles: el filtro se abre lento y el vibrato llega tarde.", "cine", ["brillante", "metalico", "largo", "con_cola", "potente", "cinematico"]),
    "cello_lento": (cello_lento, 34.0, "Cellos lentos", "Cellos y violas graves que entran en 5 s, con vibrato lento y roce de arco.", "cine", ["cuerdas", "grave", "largo", "con_cola", "expresivo", "emotivo"]),
    "cuerda_inversa": (cuerda_inversa, 24.5, "Cuerda invertida", "Un acorde de cuerdas que crece hacia el corte, con la reverb dada vuelta.", "cine", ["cuerdas", "experimental", "medio", "con_cola", "reverso", "etereo"]),
    "arco": (arco, 36.5, "Guitarra con arco", "Tónica y quinta que crecen con el pedal de volumen, con reverb de octava arriba.", "etereo", ["guitarra", "arco", "largo", "con_cola", "octava", "etereo"]),
    "halo": (halo, 39.0, "Halo", "Un acorde con novena que florece nota por nota en una reverb larguísima.", "etereo", ["brillante", "largo", "con_cola", "reverb", "octava", "flotante"]),
    "lluvia_burial": (lluvia_burial, 37.5, "Lluvia de ciudad", "Lluvia y crujido de vinilo sobre un acorde menor apagado.", "oscuro", ["textura", "ruido", "largo", "con_cola", "gritty", "atmosferico"]),
    "voces_cortadas": (voces_cortadas, 16.0, "Voces cortadas", "Sílabas «ah» agudas, cortas e irregulares, con la afinación que se mece.", "oscuro", ["vocal", "percussivo", "corto", "sin_cola", "chopped", "agudo"]),
    "sombra": (sombra, 41.0, "Sombra", "Graves apagados con batidos lentísimos que aparecen y se van en una sala enorme.", "oscuro", ["grave", "experimental", "largo", "con_cola", "profundo", "misterioso"]),
    "campana": (campana, 35.0, "Campana grave", "Una campanada de bronce con cola de más de 15 s, cada 35 s.", "campana", ["campana", "grave", "largo", "con_cola", "metalico", "resonante"]),
    "campana_tubular": (campana_tubular, 43.5, "Campana tubular", "Dos campanadas de tubo de orquesta, la tónica y luego la quinta.", "campana", ["campana", "agudo", "largo", "con_cola", "metalico", "orquestal"]),
    "cuenco": (cuenco, 45.0, "Cuenco tibetano", "Un golpe suave de cuenco cuyos parciales laten mientras se apagan.", "campana", ["campana", "meditativo", "largo", "con_cola", "latido", "suave"]),
    "orbita": (orbita, 21.0, "Cristal orbital", "Campanas de metal golpeadas juntas que giran de un oído al otro.", "campana", ["campana", "estereo", "medio", "con_cola", "movimiento", "brillante"]),
    "seno": (seno, 27.0, "Seno puro", "Dos senos agudos con batido lento, en tres ráfagas largas y secas.", "noto", ["seco", "brillante", "largo", "sin_cola", "puro", "minimal"]),
    "sub_tic": (sub_tic, 22.0, "Sub con pulso", "Un seno grave que late en pulsos secos de patrón irregular.", "noto", ["seco", "grave", "medio", "sin_cola", "pulso", "ritmico"]),
    "lluvia": (lluvia, 33.0, "Lluvia digital", "Pitidos muy cortos y agudos, dispersos por el estéreo, sin cola.", "noto", ["seco", "agudo", "largo", "sin_cola", "disperso", "digital"]),
    "nieve": (nieve, 19.0, "Estática fina", "Interferencia agudísima en ráfagas breves y suaves.", "noto", ["seco", "agudo", "corto", "sin_cola", "ruido", "textura"]),
    "bajo808": (bajo808, 6.4, "Bajo 808", "Bajo 808 de trap a 150 bpm: grave, largo y saturado.", "estilo", ["grave", "pesado", "percussivo", "con_cola", "saturado", "trap"]),
    "hats_trap": (hats_trap, 6.4, "Charles de trap", "Charles de trap a 150 bpm con ráfagas rápidas.", "estilo", ["percussivo", "agudo", "corto", "sin_cola", "rapido", "trap"]),
    "bajo_hiphop": (bajo_hiphop, 5.0, "Bajo de hip hop", "Bajo profundo de boom bap a 96 bpm, redondo y corto.", "estilo", ["grave", "redondo", "corto", "sin_cola", "boom_bap", "groove"]),
    "motor": (motor, 4.0, "Motor de bajo", "Sierra grave sincopada a 120 bpm con el filtro que se cierra en cada nota.", "estilo", ["grave", "sincopado", "corto", "sin_cola", "filtro", "electro"]),
    "polvo_vinilo": (polvo_vinilo, 8.0, "Polvo de vinilo", "Crujido de disco viejo para dar textura al hip hop.", "estilo", ["textura", "ruido", "corto", "sin_cola", "vintage", "lofi"]),
    "drone_oscuro": (drone_oscuro, 16.0, "Zumbido oscuro", "Zumbido grave y saturado, para trap y metal.", "estilo", ["grave", "saturado", "medio", "con_cola", "oscuro", "pesado"]),
    "flauta_cinta": (flauta_cinta, 14.0, "Flautas de cinta", "Una nota de flautas tipo mellotron, de los 60.", "estilo", ["vintage", "melodico", "corto", "con_cola", "mellotron", "psicodelico"]),
}
# De quién sale la idea de cada sonido (se muestra en el Estudio)
ARTISTA = {
    "coro": "Brian Eno", "cuerdas": "Brian Eno", "cristal": "Brian Eno", "aire": "Brian Eno", "dron": "Brian Eno",
    "armonio": "música sacra", "voz_baja": "Brian Eno", "casete": "Boards of Canada", "piano_budd": "Harold Budd",
    "cs80": "Vangelis", "cello_lento": "Jóhann Jóhannsson", "cuerda_inversa": "Pink Floyd, Meddle", "arco": "Sigur Rós",
    "halo": "Cocteau Twins, Slowdive", "lluvia_burial": "Burial", "voces_cortadas": "Burial", "sombra": "Aphex Twin",
    "campana": "Arvo Pärt", "campana_tubular": "Mike Oldfield", "cuenco": "cuencos del Himalaya", "orbita": "Pink Floyd, Piper",
    "seno": "Alva Noto", "sub_tic": "Alva Noto", "lluvia": "Alva Noto", "nieve": "Alva Noto",
    "bajo808": "Ghostemane", "hats_trap": "trap", "bajo_hiphop": "Cypress Hill", "motor": "electro",
    "polvo_vinilo": "lofi", "drone_oscuro": "nu metal", "flauta_cinta": "The Beatles",
}
FAMILIAS = {"eno": "Eno y ambient", "calido": "Ambient cálido", "cine": "Cine y sintes", "etereo": "Etéreo",
            "oscuro": "Electrónica oscura", "campana": "Campanas", "noto": "Alva Noto", "estilo": "Con pulso"}


# ---------------------------------------------------------------- archivo
def guardar_wav(ruta, x, repeticiones=REPETICIONES, bits=24):
    """WAV estéreo con el lazo repetido para que las colas de los pads no se corten. Escribe a un temporal y lo
    renombra: Live o el Estudio nunca leen un archivo a medias."""
    import wave
    datos = np.tile(x, (1, repeticiones))
    if bits == 24:
        enteros = np.clip(np.round(datos * (2 ** 23 - 1)), -(2 ** 23), 2 ** 23 - 1).astype("<i4")
        crudo = enteros.T.reshape(-1).view(np.uint8).reshape(-1, 4)[:, :3].tobytes()    # 3 bytes little endian, L R L R
    else:
        crudo = np.clip(np.round(datos * 32767), -32768, 32767).astype("<i2").T.reshape(-1).tobytes()
    temporal = "%s.%d-%d.tmp" % (ruta, os.getpid(), threading.get_ident())   # dos procesos pueden generar el mismo sonido a la vez
    with wave.open(temporal, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(bits // 8)
        w.setframerate(SR)
        w.writeframes(crudo)
    os.replace(temporal, ruta)
    return ruta


def nombre_archivo(i, seg, clave=None):
    """«coro_23.5s.wav»; con tonalidad, «coro_23.5s_fa-sost-menor.wav»."""
    return "%s_%gs%s.wav" % (i, seg, "_" + clave if clave else "")


def sintetizar(i, tono=T0):
    """El lazo (2, n) del sonido `i` en la tonalidad `tono` (un tonos.Transpositor)."""
    funcion, seg, *_ = CATALOGO[i]
    return funcion(seg, t=tono)


def generar(ids, salida, forzar=True, tono=T0):
    """Crea los WAV en la tonalidad `tono`. Con forzar=False no toca los que ya existen (Live puede tenerlos cargados)."""
    os.makedirs(salida, exist_ok=True)
    rutas = {}
    for i in ids:
        ruta = os.path.join(salida, nombre_archivo(i, CATALOGO[i][1], tono.clave))
        rutas[i] = ruta if (os.path.exists(ruta) and not forzar) else guardar_wav(ruta, sintetizar(i, tono))
    return rutas


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ids", nargs="*", help="sonidos a generar (por defecto, todos)")
    ap.add_argument("--salida", default=CARPETA_ABLETON)
    ap.add_argument("--tono", default=tonos.POR_DEFECTO, help="tonalidad, por ejemplo «fa# mayor» (por defecto: re menor)")
    ap.add_argument("--lista", action="store_true")
    a = ap.parse_args(argv)
    if a.lista:
        for i, (_f, seg, nombre, desc, fam, _tags) in CATALOGO.items():
            print("%-15s %-20s lazo %7.4g s  [%s · %s]  %s" % (i, nombre, seg, FAMILIAS[fam], ARTISTA[i], desc))
        return 0
    desconocidos = [i for i in a.ids if i not in CATALOGO]
    if desconocidos:
        print("no existe: %s (hay: %s)" % (", ".join(desconocidos), ", ".join(CATALOGO)), file=sys.stderr)
        return 2
    try:
        tono = tonos.de_texto(a.tono)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    for i, ruta in generar(a.ids or list(CATALOGO), a.salida, tono=tono).items():
        print("%-15s -> %s" % (i, ruta))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
