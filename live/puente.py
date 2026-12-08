#!/usr/bin/env python3
"""Cliente mínimo del puente AbletonMCP (socket 127.0.0.1:9877). Sin dependencias.

Uso como biblioteca:   from puente import cmd ;  cmd("get_session_info")
Uso en terminal:       python3 live/puente.py get_track_info track_index=1
"""
import json
import socket
import sys
import time

HOST, PORT = "127.0.0.1", 9877


class PuenteCerrado(Exception):
    """Live cerrado, puente sin cargar o Live bloqueado por un diálogo modal (pulsar Return en Live)."""


def cmd(tipo, timeout=10, **params):
    try:
        conexion = socket.create_connection((HOST, PORT), timeout=timeout)
    except OSError as error:
        raise PuenteCerrado("sin conexión a %s:%s (Live cerrado o puente no cargado): %s" % (HOST, PORT, error))
    with conexion:
        conexion.sendall(json.dumps({"type": tipo, "params": params}).encode())
        fin = time.monotonic() + timeout
        buffer = b""
        while True:
            restante = fin - time.monotonic()
            if restante <= 0:
                raise PuenteCerrado("Live no responde en %ss (¿diálogo abierto?)" % timeout)
            conexion.settimeout(restante)
            try:
                trozo = conexion.recv(65536)
            except socket.timeout:
                raise PuenteCerrado("Live no responde en %ss (¿diálogo abierto?)" % timeout)
            if not trozo:
                raise PuenteCerrado("el puente cerró la conexión sin responder")
            buffer += trozo
            try:
                respuesta = json.loads(buffer)
            except ValueError:
                continue
            if respuesta.get("status") == "error":
                raise RuntimeError(respuesta.get("message"))
            return respuesta.get("result")


def convertir(texto):
    try:
        return json.loads(texto)
    except ValueError:
        return texto


def main(argumentos):
    if not argumentos:
        print(__doc__)
        return 2
    parametros = {}
    for par in argumentos[1:]:
        clave, _, valor = par.partition("=")
        parametros[clave] = convertir(valor)
    print(json.dumps(cmd(argumentos[0], **parametros), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
