"""Sobre de capital para operar solo en modo aprendizaje, con topes duros y supervisor.

No crea ventaja: acota el daño mientras el bot hace sus primeras operaciones reales y recoge datos. El supervisor
apaga el piloto al llegar al número de operaciones, a la pérdida máxima o cuando el saldo no cubre otra entrada.
"""
import threading, time
from . import db

CLAVE = 'autonomia'
_hilo = None

DEFECTO = {'activo': False, 'modo': 'aprendizaje', 'capital_sol': 0.0, 'perdida_max_sol': 0.0, 'tope_ops': 2,
           'tope_coste_fijo_pct': 20.0, 'inicio': 0, 'parado': None, 'motivo': None, 'ops': 0, 'pnl_sol': 0.0,
           'saldo': None, 'abierta': False, 'wallet': None}


def estado():
    return {**DEFECTO, **(db.ajuste(CLAVE) or {})}


def _piloto():
    from . import piloto
    return piloto


def activar(capital_sol=None, perdida_max_sol=None, tope_ops=2):
    """Enciende el piloto con un sobre acotado. Sin capital verificable no activa nada."""
    P = _piloto()
    saldo, wallet = None, None
    try:
        saldo, wallet = P._saldo()
    except Exception:
        saldo = P._est().get('saldo')
    capital = float(capital_sol if capital_sol is not None else (saldo or 0.0))
    if not (capital > 0):
        raise ValueError('capital no verificable: no se activa')
    perdida = float(perdida_max_sol if perdida_max_sol is not None else capital)
    if not (0 < perdida <= capital):
        raise ValueError('perdida_max_sol debe estar entre 0 y el capital')
    ticket = 0.01 if capital < 0.05 else round(min(0.05, capital * 0.2), 3)
    reserva = round(min(0.005, capital / 3), 5)
    if capital < ticket + reserva:
        raise ValueError(f'el capital {capital:.4f} SOL no cubre {ticket} + reserva {reserva}: no se activa')
    tope = max(1, int(tope_ops))
    P.poner_cfg({'activo': True, 'por_op_sol': ticket, 'perdida_max_sol': perdida, 'reserva_sol': reserva,
                 'max_ops_dia': tope, 'coste_fijo_max_pct': 20.0, 'permitir_sin_validacion': True, 'fuente': 'perfiles'})
    a = {**DEFECTO, 'activo': True, 'capital_sol': round(capital, 9), 'perdida_max_sol': round(perdida, 9),
         'tope_ops': tope, 'tope_coste_fijo_pct': 20.0, 'inicio': int(time.time()), 'parado': None, 'motivo': None,
         'saldo': round(capital, 9), 'wallet': wallet}
    db.poner_ajuste(CLAVE, a)
    arrancar()
    return a


def pausar(motivo='orden manual'):
    a = estado()
    a.update({'activo': False, 'parado': int(time.time()), 'motivo': str(motivo)[:160]})
    db.poner_ajuste(CLAVE, a)
    try:
        # Al terminar el experimento se vuelve al modo estricto: nada de comprar sin validación.
        _piloto().poner_cfg({'activo': False, 'permitir_sin_validacion': False, 'coste_fijo_max_pct': 5.0})
    except Exception:
        pass
    return a


def revisar():
    """Un ciclo del supervisor: cuenta operaciones, mide P&L confirmado y apaga si toca."""
    a = estado()
    if not a.get('activo'):
        return a
    P = _piloto()
    try:
        e, c = P._est(), P.cfg()
        desde = int(a.get('inicio') or 0)
        ops = [o for o in e.get('ops') or [] if int(o.get('creada') or 0) >= desde and o.get('resultado') != 'no_entro']
        pnl = round(sum(float(o.get('pnl_sol') or 0) for o in ops if o.get('pnl_confirmado')), 9)
        a.update({'ops': len(ops), 'pnl_sol': pnl, 'saldo': e.get('saldo'), 'abierta': bool(e.get('orden'))})
        if not e.get('orden') and len(ops) >= int(a['tope_ops']):
            return pausar(f"tope de operaciones del experimento alcanzado ({a['tope_ops']})")
        if pnl <= -float(a['perdida_max_sol']):
            return pausar('pérdida máxima del experimento alcanzada')
        if isinstance(a.get('saldo'), (int, float)) and a['saldo'] < c['por_op_sol'] + c['reserva_sol']:
            return pausar('saldo insuficiente para otra operación')
        db.poner_ajuste(CLAVE, a)
    except Exception as ex:
        a['error'] = str(ex)[:120]
        db.poner_ajuste(CLAVE, a)
    return a


def _bucle():
    while True:
        try:
            revisar()
        except Exception:
            pass
        time.sleep(30)


def arrancar():
    global _hilo
    if _hilo and _hilo.is_alive():
        return
    _hilo = threading.Thread(target=_bucle, daemon=True, name='autonomia')
    _hilo.start()
