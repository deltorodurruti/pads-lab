# pads-lab

Una página local para tocar con **Ableton Live** y un **Arturia KeyLab Essential 61 mk3** sin pelear con Live. En la pantalla eliges qué suena en cada pad, qué instrumento tocan las teclas y qué sonido tiene la guitarra, y un botón lo aplica. Después tocas con el teclado: la pantalla solo configura.

No necesita Claude ni ningún servicio en internet. Solo Python, Live con dos scripts propios (incluidos aquí) y el teclado.

## La idea

Tocar como en un estudio pequeño, sin mirar la pantalla:

- **Los pads arman el fondo.** Cada uno de los 8 pads prende o apaga una capa de sonido que queda sonando: un pad de cine al estilo Vangelis, cuerdas, un coro, un dron, una lluvia. Se pueden prender varios juntos; la atmósfera se arma y se desarma con los dedos mientras tocas encima.
- **Las teclas tocan encima.** Un piano, un Rhodes, un sinte (por ejemplo Analog Lab V). El teclado se puede usar entero, dividir en dos sonidos (izquierda y derecha) o superponer dos.
- **La guitarra entra por la interfaz de audio** (una Scarlett) con una receta de efectos de Live.
- **Todo calza.** Los fondos de los pads se afinan solos al tono que elijas: no chocan entre ellos, y si tocas en ese tono, tampoco contigo.
- **Elegir es fácil y no encierra.** Un estilo llena los 8 pads de un clic (Vangelis, Cine oscuro, Homeshake, Chillhop, Dub…), pero cualquier pad se cambia por separado o se «fija» para que el próximo estilo no lo toque.
- **Sonidos gratis de verdad.** Además de los de Live y los que genera `sonidos/generar.py`, todo lo que bajes (99Sounds, Looperman, Freesound) va a `~/Music/Ableton/User Library/Samples/Pads Lab/Descargas` y aparece solo, ordenado en Fondos, Ritmos, Golpes o Efectos.

## El teclado: qué hace cada control

El script pasa el KeyLab solo al programa **DAW**, que es el que muestra los colores de los pads.

| control | qué hace |
|---|---|
| Pads 1-8 (banco A) | prenden y apagan su sonido; encendido = color fuerte, apagado = tenue |
| Teclas | tocan la pista armada (Parte A y, si divides o superpones, Parte B) |
| Faders 1-8 | volumen de la pista que elijas en la pestaña Faders |
| Fader 9 | volumen general (Master) |
| Perilla 1 | velocidad: de 60 a 160 bpm |
| Perillas 2-8 | libres (ver «Para cosas más grandes») |
| Play / Stop | arrancar; Stop apaga todos los pads |
| Rewind / Fast-forward, Loop, Tap | solo hacen algo en perfiles con secciones o con pulso de fondo (ver «Para cosas más grandes»); con los pads no se usan |

## Qué hace falta

- macOS (usa `afconvert` y `osascript`), Ableton Live 12 (probado con Live 12 Lite) y Python 3 con numpy.
- El teclado conectado por USB. La guitarra, si la usas, en una pista de audio cuyo nombre empiece con `GUITARRA`.
- Si cambias o tienes otro script AbletonMCP instalado, el lanzador lo reemplaza por el de este repo (deja una copia `.reemplazado-<fecha>` al lado).

## Cómo se usa

1. Corre `./abrir-pads-lab.sh`. La primera vez copia los dos scripts a `~/Music/Ableton/User Library/Remote Scripts/` (con un perfil inicial para el teclado) y abre la página en http://127.0.0.1:8795.
2. Abre (o reinicia) Live y, en Preferencias → Link, Tempo y MIDI, elige como superficies de control `AbletonMCP` y `KeyLab_Essential_8Pads`, con el KeyLab como entrada y salida. Live solo lee los scripts al arrancar.
3. Pestaña **Pads**: elige un estilo o un sonido por pad, el tono, y **Aplicar a los pads**. Si no existe, crea la pista `PADS` con un Drum Rack.
4. Pestaña **Teclado**: elige la pista y el sonido de cada parte y **Aplicar al teclado**.
5. Toca. Los sonidos de los estilos que vienen de descargas (Project Pegasus, Music Loops) solo aparecen si bajaste esos paquetes; los generados se crean con `python3 sonidos/generar.py`.

## Cómo funciona por dentro

```
página (app/*.js) ──HTTP con token──> app/servidor.py ──JSON por 127.0.0.1:9877──> AbletonMCP (dentro de Live)
                                            │
                                            └── escribe el perfil ──> KeyLab_Essential_8Pads (dentro de Live) <── MIDI ── KeyLab
```

- **Pads:** cada pad es una cadena del Drum Rack de la pista `PADS` (notas 36-43) con un Simpler en bucle o en golpe. El clip de la pista tiene todas las notas; el script del teclado prende o apaga cada pad silenciando su cadena, sin cortar a los demás.
- **Perfil:** `patterns_vrioon.json` (junto al script del teclado) dice qué pista mueve cada fader, qué hace cada perilla y qué nota tiene cada pad. El repo trae uno inicial (solo la pista `PADS`); la app lo reescribe al aplicar, siempre con respaldo, y el script lo relee solo.
- **Tono:** `live/tonalidad.py` lee el tono del nombre del archivo o lo calcula escuchando (croma y perfiles de Krumhansl), y la app mueve el `Transpose` del Simpler de cada fondo.

| ruta | para qué |
|---|---|
| `app/servidor.py` | servidor local (solo 127.0.0.1, con token): biblioteca, escucha previa, faders, trabajos que tocan Live de a uno |
| `app/*.js`, `app/index.html` | la página: Pads, Teclado, Sonidos, Guitarra, Faders, Ejercicios |
| `live/pads_libres.py` | biblioteca de sonidos, estilos, perfil del teclado y aplicar los 8 pads |
| `live/tonalidad.py` | tono de un sonido y cuántos semitonos moverlo |
| `live/teclado_partes.py`, `live/instrumentos*.py`, `live/cadena.py` | instrumentos de las teclas y recetas de guitarra |
| `live/revisar_scripts.py` | repone los scripts de Live desde `remote_scripts/` si alguien los cambió |
| `remote_scripts/KeyLab_Essential_8Pads/` | script del teclado: pads, faders, perillas, botones; `protocolo.py` tiene los bytes SysEx |
| `remote_scripts/AbletonMCP/` | puente con Live (licencia MIT, ver su `LICENSE`), con comandos propios para el Drum Rack |
| `sonidos/` | generador de lazos con numpy y teoría de tonalidades |

## Para cosas más grandes

Todo lo que sigue se hace tocando un archivo y su prueba, sin rehacer nada:

- **Más estilos:** una entrada en `ESTILOS` de `live/pads_libres.py` (8 comienzos de nombre y un tempo).
- **Las perillas 2-8:** cada perilla tiene una lista de objetivos; acepta `{"track": pista, "send": 0}` (reverb de una pista), `{"track": pista, "device": nombre, "param": nombre}` (cualquier parámetro), `{"return": nombre, …}` y `{"song": "tempo"}`. Se agregan en `PERILLAS` de `live/pads_libres.py`.
- **16 pads:** el teclado tiene un banco B (notas 44-51, ya en `protocolo.py`). Hace falta escucharlo en el script y llevar `NOTA_BASE`/el Drum Rack a 16 cadenas.
- **Más de 8 pistas:** Live Lite corta en 8. Con Live Standard o Suite el mismo código sirve para separar los pads en pistas con sus propios efectos.
- **Otro teclado MIDI:** el script solo conoce los CC y los bytes SysEx del KeyLab (`protocolo.py` y las constantes de `__init__.py`). Otro controlador es otro `protocolo.py` y otros números de CC.
- **Escenas y secciones:** el script sabe recorrer `sections` del perfil (cada una con su receta de pads) con Rewind/Fast-forward y el autoarreglo con Loop. La app hoy escribe una sola sección y `auto_arrange: false`, para que cada pad lo decida quien toca; un perfil con varias secciones vuelve a activarlo.
- **Sonidos propios:** una función en `sonidos/generar.py` o un archivo en `Descargas`; con el tono en el nombre («Am», «Cmaj») la afinación es exacta.

## Pruebas

```bash
python3 -B -m unittest discover -s tests                     # unos 2 minutos
node --test tests/test_frontend_*.cjs
cd remote_scripts/KeyLab_Essential_8Pads/tests && python3 -B -m unittest test_perillas test_drum_pads test_keylab_deferral test_vrioon
```

## Lo que no está verificado

- Cómo **suena**: las pruebas miden que cada pad quede cargado, afinado y conectado; el oído lo pones tú.
- La afinación escuchando acierta en la mayoría de los sonidos con acordes; con campanas y notas sueltas puede errar. Los que traen el tono en el nombre son exactos.
- Solo se probó con Live 12 Lite en macOS y un KeyLab Essential 61 mk3.

## Licencia

MIT (ver `LICENSE`). El puente `remote_scripts/AbletonMCP` es de sus autores, también con licencia MIT (`remote_scripts/AbletonMCP/LICENSE`).
