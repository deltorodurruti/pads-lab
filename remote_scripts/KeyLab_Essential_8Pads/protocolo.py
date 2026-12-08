"""Mensajes SysEx del KeyLab Essential mk3 que usa este script (fabricante Arturia: 00 20 6B).

Solo lo necesario: entrar y salir del modo DAW, pedir y leer el programa activo, y prender los LED de los pads.
Son los mismos bytes que manda el script de fábrica de Live para este teclado; aquí se escriben aparte para no
copiar ese script.
"""
SYSEX_START, SYSEX_END = 0xF0, 0xF7
CABECERA = (SYSEX_START, 0x00, 0x20, 0x6B, 0x7F, 0x42)

LED_HEADER = CABECERA + (4, 1, 22)                    # + id del LED, rojo, verde, azul, fin
PROGRAM_HEADER = CABECERA + (33, 17, 64, 2, 0)        # respuesta del teclado: + número de programa, fin
REQUEST_PROGRAM_MESSAGE = CABECERA + (1, 17, 64, 2, SYSEX_END)
DAW_PROGRAM_BYTE = 1                                  # el programa «DAW»: los pads mandan notas y aceptan colores
CONNECTION_MESSAGE = CABECERA + (2, 15, 64, 90, 1, SYSEX_END)
DISCONNECTION_MESSAGE = CABECERA + (2, 15, 64, 90, 0, SYSEX_END)

# Nota de cada pad (banco A: 36-43, banco B: 44-51) -> id de su LED. Cada fila de 4 pads va al revés en el LED.
PAD_ID_TO_SYSEX_ID = {nota: led for fila, leds in ((range(36, 40), 32), (range(40, 44), 28),
                                                   (range(44, 48), 40), (range(48, 52), 36))
                      for nota, led in zip(fila, range(leds, leds + 4))}
