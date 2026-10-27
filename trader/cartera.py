"""Cartera: escalera de estrategias y asignación del capital.

Estados: shadow (0 dinero) → exploración (ticket mínimo) → explotación (ticket pleno) → retirada.
Sube solo con evidencia (n, t, mediana, regímenes); baja sola con resultados en vivo malos. El asignador elige,
entre las elegibles, la de mejor cota inferior y fija el ticket. No crea ventaja: distribuye capital cuando existe.
"""
import json, math, statistics, threading, time
from . import db, fabrica as F

CLAVE = 'cartera'
_hilo = None
ESTADOS = ('shadow', 'exploracion', 'explotacion', 'retirada')
TICKET_MINIMO = 0.0322  # medido: coste fijo ≤5 % con la renta actual
REPARTO = {'explotacion': 0.60, 'exploracion': 0.25, 'colchon': 0.15}
MIN = {'shadow_n': 30, 'shadow_t': 2.0, 'shadow_mediana': 1.0, 'regimenes': 1,
       'regimenes_explotacion': 2, 'exploracion_n': 5, 'exploracion_mediana': 0.5, 'explotacion_n': 20, 'decadencia_mediana': 0.0}


def estado():
    base = {'capital_sol': 0.0, 'activa': None, 'ticket': None, 'estrategias': {}, 'metricas': {},
            'actualizado': None, 'motivo': 'sin evaluar'}
    return {**base, **(db.ajuste(CLAVE) or {})}


def _piloto():
    from . import piloto
    return piloto


def _media(xs):
    return sum(xs) / len(xs) if xs else None


def _metricas_shadow():
    """Por regla: n, mediana, t y nº de regímenes con las muestras v2 (método corregido)."""
    try:
        filas = db.q("SELECT regla,datos FROM gmgn_sombra WHERE estado='completa' AND datos LIKE '%v2-cantidad-esperada%'")
    except Exception:
        filas = []
    crudo = {}
    for f in filas:
        try:
            d = json.loads(f['datos'])
        except Exception:
            continue
        x = d.get('resultado_cotizado_pct')
        if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
            continue
        a = crudo.setdefault(f['regla'], {'r': [], 'reg': set(), 'tp': [], 'hold': [], 'gana': 0})
        a['r'].append(x)
        if x > 0:
            a['gana'] += 1
        b = (d.get('mercado') or {}).get('breadth')
        if isinstance(b, (int, float)) and not isinstance(b, bool):
            a['reg'].add('on' if b >= 0.6 else 'off' if b <= 0.4 else 'mixto')
        tp = d.get('resultado_tp_sl_pct')
        if isinstance(tp, (int, float)) and not isinstance(tp, bool):
            a['tp'].append(tp); a['hold'].append(x)
    out = {}
    for k, a in crudo.items():
        r = a['r']; n = len(r); media = _media(r); med = statistics.median(r)
        sd = statistics.stdev(r) if n > 1 else 0.0
        t = (media / (sd / math.sqrt(n))) if sd and n > 1 else (999.0 if media > 0 else -999.0 if n > 1 else None)
        out[k] = {'n': n, 'media': round(media, 2), 'mediana': round(med, 2),
                  't': None if t is None else round(t, 2), 'regimenes': len(a['reg']),
                  'gana_pct': round(100 * a['gana'] / n, 1),
                  'tp_sl_ventaja': round(_media(a['tp']) - _media(a['hold']), 2) if a['tp'] else None}
    return out


def _metricas_live():
    """Por est_id: operaciones cerradas con PnL confirmado y su mediana de %."""
    e = _piloto()._est()
    por = {}
    for o in e.get('ops') or []:
        if not o.get('pnl_confirmado') or o.get('pnl_sol') is None:
            continue
        est = str(o.get('est_id') or '')
        if not est:
            continue
        por.setdefault(est, []).append((o.get('pnl_pct'), float(o.get('pnl_sol') or 0)))
    out = {}
    for k, v in por.items():
        pct = [p for p, _ in v if isinstance(p, (int, float)) and not isinstance(p, bool)]
        out[k] = {'n': len(v), 'pnl_sol': round(sum(p for _, p in v), 9),
                  'mediana_pct': round(statistics.median(pct), 2) if pct else None}
    return out


def _cotas_inferiores(media, sd, n):
    return media - 1.96 * (sd / math.sqrt(n)) if n > 1 else media


def candidatas(limite=12):
    """Reglas que la cartera puede escalar: manuales + las que la fábrica haya metido en el salón."""
    salida = [{**m, 'id': f'M{i + 1}', 'origen': 'manual'} for i, m in enumerate(F.MANUALES)]
    for e in (db.ajuste('fabrica_salon') or []):
        if len(salida) >= limite:
            break
        if isinstance(e, dict) and e.get('id') and e.get('conds') and e.get('hold'):
            salida.append({'id': e['id'], 'nombre': e.get('nombre') or e['id'], 'conds': e['conds'],
                           'sl_k': e.get('sl_k', 3), 'rr': e.get('rr', 2), 'hold': e['hold'], 'origen': 'salon'})
    return salida[:limite]


def evaluar():
    """Recalcula estados y elige la estrategia activa. No activa el piloto ni gasta dinero."""
    from . import piloto as P
    sombra, vivo = _metricas_shadow(), _metricas_live()
    previo = estado()
    estrategias = {}
    for m in candidatas(20):
        key = m['id']
        ms, ml = sombra.get(key) or {}, vivo.get(key) or {}
        e = dict((previo.get('estrategias') or {}).get(key) or {'estado': 'shadow', 'desde': int(time.time())})
        if e['estado'] == 'shadow':
            if (ms.get('n', 0) >= MIN['shadow_n'] and (ms.get('t') or 0) >= MIN['shadow_t']
                    and (ms.get('mediana') or 0) >= MIN['shadow_mediana'] and ms.get('regimenes', 0) >= MIN['regimenes']):
                e = {'estado': 'exploracion', 'desde': int(time.time()), 'motivo': 'pasó la sombra'}
        elif e['estado'] == 'exploracion':
            if ml.get('n', 0) >= MIN['exploracion_n'] and (ml.get('mediana_pct') is None or ml['mediana_pct'] < 0):
                e = {'estado': 'retirada', 'desde': int(time.time()), 'motivo': 'en vivo negativo'}
            elif ml.get('n', 0) >= MIN['exploracion_n'] and (ml.get('mediana_pct') or 0) >= MIN['exploracion_mediana'] \
                    and (ms.get('regimenes') or 0) >= MIN['regimenes_explotacion']:
                e = {'estado': 'explotacion', 'desde': int(time.time()), 'motivo': 'en vivo positivo y 2 regímenes'}
        elif e['estado'] == 'explotacion':
            if ml.get('n', 0) >= MIN['explotacion_n'] and (ml.get('mediana_pct') or 0) < MIN['decadencia_mediana']:
                e = {'estado': 'retirada', 'desde': int(time.time()), 'motivo': 'decadencia en vivo'}
        e.update({'n_shadow': ms.get('n', 0), 'mediana_shadow': ms.get('mediana'), 't_shadow': ms.get('t'),
                  'regimenes': ms.get('regimenes', 0), 'gana_shadow': ms.get('gana_pct'),
                  'n_live': ml.get('n', 0), 'mediana_live': ml.get('mediana_pct'), 'pnl_live': ml.get('pnl_sol')})
        estrategias[key] = e
    elegibles = {k: e for k, e in estrategias.items() if e['estado'] in ('exploracion', 'explotacion')}
    activa, ticket = None, None
    if elegibles:
        def score(item):
            k, e = item
            base = e.get('mediana_live') if (e.get('n_live') or 0) >= MIN['exploracion_n'] else e.get('mediana_shadow')
            n = e.get('n_live') if (e.get('n_live') or 0) >= MIN['exploracion_n'] else e.get('n_shadow')
            return (base or -999) * math.sqrt(max(1, n or 1))
        activa = max(elegibles.items(), key=score)[0]
        cap = float(previo.get('capital_sol') or 0)
        if cap >= TICKET_MINIMO + 0.005:
            ticket = round(min(0.05, max(TICKET_MINIMO, cap * 0.3)), 4)
        else:
            activa = None
    salida = {'capital_sol': previo.get('capital_sol') or 0.0, 'activa': activa, 'ticket': ticket,
              'estrategias': estrategias, 'metricas': sombra, 'actualizado': int(time.time()),
              'motivo': ('sin estrategias elegibles' if not elegibles else
                         f'capital insuficiente para un ticket de {TICKET_MINIMO} SOL' if not activa else 'lista')}
    db.poner_ajuste(CLAVE, salida)
    return salida


def configurar(capital_sol):
    capital = float(capital_sol)
    if not math.isfinite(capital) or capital < 0:
        raise ValueError('capital invalido')
    a = estado(); a['capital_sol'] = round(capital, 9)
    db.poner_ajuste(CLAVE, a)
    return evaluar()


def estrategia_activa():
    """Regla lista para `fabrica.senales_ahora`, con sus métricas en `vivo`."""
    a = estado(); aid = a.get('activa')
    if not aid:
        return None
    for m in candidatas(20):
        if m['id'] != aid:
            continue
        e = (a.get('estrategias') or {}).get(aid) or {}
        n = e.get('n_live') if (e.get('n_live') or 0) >= MIN['exploracion_n'] else e.get('n_shadow')
        med = e.get('mediana_live') if (e.get('n_live') or 0) >= MIN['exploracion_n'] else e.get('mediana_shadow')
        return {**m, 'nombre': m.get('nombre') or aid,
                'vivo': {'n': int(n or 0), 'medio': float(med or 0), 'gana_pct': float(e.get('gana_shadow') or 0)}}
    return None


def resumen():
    a = estado()
    return {'capital_sol': a.get('capital_sol'), 'activa': a.get('activa'), 'ticket': a.get('ticket'),
            'motivo': a.get('motivo'), 'actualizado': a.get('actualizado'),
            'estrategias': [{'id': k, **v} for k, v in sorted((a.get('estrategias') or {}).items())]}


def _bucle():
    while True:
        try:
            evaluar()
        except Exception:
            pass
        time.sleep(300)


def arrancar():
    global _hilo
    if _hilo and _hilo.is_alive():
        return
    _hilo = threading.Thread(target=_bucle, daemon=True, name='cartera')
    _hilo.start()
