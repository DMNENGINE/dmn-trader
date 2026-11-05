#!/usr/bin/env python3
"""Alarga 24 h el vencimiento de la guardia del enjambre simulado, para ejecutarlo desde cron.

Solo toca `vence`. La pérdida acumulada y su límite siguen igual, y una guardia detenida
(por pérdida, por error o a mano) no se reactiva. Reiniciar el enjambre no serviría:
cerraría las posiciones y pondría a cero el contador de pérdidas.
"""
import json
import os
import sqlite3
import sys
import time

HORAS = 24
RAIZ = os.path.dirname(os.path.abspath(__file__))
RUTA = os.environ.get('DMN_TRADER_DB') or os.path.join(RAIZ, 'datos', 'trader.db')


def _leer(c):
    fila = c.execute("SELECT valor FROM ajustes WHERE clave='enjambre_guardia'").fetchone()
    return json.loads(fila[0]) if fila else {}


def renovar(ruta=RUTA, intentos=3, espera=2):
    c = sqlite3.connect(ruta, timeout=15)
    try:
        for _ in range(intentos):
            if _leer(c).get('estado') != 'activo':
                return False, 'guardia no activa: no se renueva'
            fin = time.time() + HORAS * 3600
            c.execute("UPDATE ajustes SET valor=json_set(valor,'$.vence',?) "
                      "WHERE clave='enjambre_guardia' AND json_extract(valor,'$.estado')='activo'", (fin,))
            c.commit()
            time.sleep(espera)  # la guardia reescribe este JSON cada segundo y podría pisar el cambio
            if _leer(c).get('vence', 0) >= fin:
                return True, 'vence ' + time.strftime('%Y-%m-%d %H:%M', time.localtime(fin))
        return False, 'no se pudo confirmar la renovacion'
    finally:
        c.close()


if __name__ == '__main__':
    ok, texto = renovar()
    print(time.strftime('%Y-%m-%d %H:%M'), 'renovada:' if ok else 'sin renovar:', texto)
    sys.exit(0 if ok else 1)
