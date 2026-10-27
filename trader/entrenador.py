"""Entrenador: cuando el bot está plano, vigila la investigación y mantiene viva la fábrica.

No inventa reglas ni apuesta: asegura que la fábrica y el laboratorio sigan corriendo, cuenta las candidatas del
salón y deja un registro de cada ronda. La investigación de verdad la hacen `fabrica` y `laboratorio_ia`; esto es
el vigilante que impide que se paren en silencio cuando no hay operaciones.
"""
import threading, time
from . import db

CLAVE = 'entrenador'
_hilo = None
_lock = threading.Lock()


def estado():
    return {'ts': None, 'estado': 'sin_rondas', 'acciones': [], 'candidatas': 0, 'salon': 0,
            **(db.ajuste(CLAVE) or {})}


def _vivo(modulo):
    h = getattr(modulo, '_hilo', None)
    hilo = h.get('t') if isinstance(h, dict) else h
    return bool(hilo and hilo.is_alive())


def turno():
    """Una ronda: si hay posición abierta no toca nada; si está plano, comprueba y registra."""
    from . import piloto as P, fabrica, laboratorio_ia, cartera
    e = P._est()
    a = {'ts': int(time.time()), 'estado': 'operando' if (e.get('orden') or e.get('intencion_entrada')) else 'investigando',
         'acciones': [], 'candidatas': 0, 'salon': 0}
    if a['estado'] == 'operando':
        db.poner_ajuste(CLAVE, a)
        return a
    for nombre, modulo in (('fabrica', fabrica), ('laboratorio', laboratorio_ia)):
        if not _vivo(modulo):
            try:
                modulo.arrancar(); a['acciones'].append(nombre + ' reiniciado')
            except Exception:
                a['acciones'].append(nombre + ' no arranca')
    try:
        salon = db.ajuste('fabrica_salon') or []
        a['salon'] = len(salon)
        a['candidatas'] = len(cartera.candidatas(20))
    except Exception:
        pass
    # Si la evolución lleva más de 2 h parada con el bot plano, se empuja una ronda (la fábrica la hace cada 30 min;
    # esto es una recuperación, no una segunda programación).
    try:
        evo = float(fabrica._ultimo.get('evo') or 0)
        # Con evo=0 la fábrica acaba de arrancar y ya evoluciona sola: no se duplica.
        if evo and time.time() - evo > 7200 and _lock.acquire(blocking=False):
            def empujar():
                try:
                    fabrica.evolucionar()
                except Exception:
                    pass
                finally:
                    _lock.release()
            threading.Thread(target=empujar, daemon=True, name='entrenador-evo').start()
            a['acciones'].append('evolución empujada')
    except Exception:
        pass
    db.poner_ajuste(CLAVE, a)
    return a


def _bucle():
    while True:
        try:
            turno()
        except Exception:
            pass
        time.sleep(600)


def arrancar():
    global _hilo
    if _hilo and _hilo.is_alive():
        return
    _hilo = threading.Thread(target=_bucle, daemon=True, name='entrenador')
    _hilo.start()
