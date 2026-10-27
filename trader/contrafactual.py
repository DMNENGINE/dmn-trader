"""Puntuación de cada filtro: qué habría pasado con lo que el bot vetó o descartó.

Cada veto guarda token, precio y hora; a los 30/60/120 min se busca el precio y se calcula el retorno. Así un filtro
(APOLO, el filtro de seguridad, el umbral) deja de ser una opinión: si veta y lo vetado cae, suma; si veta y lo vetado
sube, cuesta dinero. Solo lee precios; no compra ni vende.
"""
import json, math, time
from . import db

HORIZONTES = (30, 60, 120)
TABLA = 'gmgn_contrafactual'
_cache = {'ts': 0, 'dias': None, 'v': None}


def preparar():
    db.ex(f'CREATE TABLE IF NOT EXISTS {TABLA} (clave TEXT PRIMARY KEY,ts INTEGER NOT NULL,token TEXT NOT NULL,'
         'regla TEXT,origen TEXT NOT NULL,motivo TEXT,precio REAL NOT NULL,estado TEXT NOT NULL,datos TEXT NOT NULL)')
    db.ex(f'CREATE INDEX IF NOT EXISTS ix_contrafactual_ts ON {TABLA}(ts)')


def registrar(token, precio, regla='', motivo='', origen='veto_ia', ts=None):
    """Una muestra por token, origen y bloque de 5 min. Precio no verificable = no se registra (no se inventa)."""
    if not isinstance(token, str) or not token:
        return None
    if isinstance(precio, bool) or not isinstance(precio, (int, float)) or not math.isfinite(precio) or precio <= 0:
        return None
    ts = int(ts or time.time())
    clave = f'{origen}:{token}:{ts // 300}'
    datos = {'precios': {}, 'retornos': {}}
    try:
        preparar()
        db.ex(f'INSERT OR IGNORE INTO {TABLA} VALUES(?,?,?,?,?,?,?,?,?)',
              (clave, ts, token, str(regla or '')[:100], str(origen or 'veto_ia')[:40], str(motivo or '')[:160],
               float(precio), 'pendiente', json.dumps(datos, allow_nan=False)))
    except Exception:
        return None  # la instrumentación nunca debe tumbar al piloto
    return clave


def _precio(token, objetivo, ahora):
    """Precio en el objetivo: el actual si se llega a tiempo; si no, la foto histórica más cercana (±20 min)."""
    if ahora - objetivo <= 900:
        try:
            from . import onchain
            p = float(onchain._api('/v1/token/info', chain='sol', address=token)['price']['price'])
            if math.isfinite(p) and p > 0:
                return p
        except Exception:
            pass
    try:
        fila = db.uno('SELECT precio FROM fab_muestras WHERE token=? AND precio>0 AND ts BETWEEN ? AND ? '
                      'ORDER BY ABS(ts-?) LIMIT 1', (token, objetivo - 1200, objetivo + 1200, objetivo))
    except Exception:
        fila = None
    if fila and isinstance(fila['precio'], (int, float)) and fila['precio'] > 0:
        return float(fila['precio'])
    return None


def procesar(maximo=2):
    """Completa los horizontes vencidos. Si no hay precio verificable, se queda pendiente y se reintenta."""
    preparar()
    ahora = int(time.time())
    filas = db.q(f"SELECT * FROM {TABLA} WHERE estado IN ('pendiente','parcial') AND ts<=? ORDER BY ts LIMIT ?",
                 (ahora - HORIZONTES[0] * 60, maximo))
    for fila in filas:
        datos = json.loads(fila['datos'])
        cambiado = False
        for h in HORIZONTES:
            if str(h) in datos['precios']:
                continue
            objetivo = fila['ts'] + h * 60
            if objetivo > ahora:
                continue
            precio = _precio(fila['token'], objetivo, ahora)
            if precio is None:
                continue
            datos['precios'][str(h)] = precio
            datos['retornos'][str(h)] = round((precio / fila['precio'] - 1) * 100, 2)
            cambiado = True
        faltan = [h for h in HORIZONTES if str(h) not in datos['precios']]
        estado = 'completo' if not faltan else ('parcial' if datos['precios'] else 'pendiente')
        if not datos['precios'] and ahora - fila['ts'] > HORIZONTES[-1] * 60 + 3600:
            estado = 'sin_precio'
        if cambiado or estado != fila['estado']:
            db.ex(f'UPDATE {TABLA} SET estado=?,datos=? WHERE clave=?', (estado, json.dumps(datos, allow_nan=False), fila['clave']))


def _mediana(xs):
    xs = sorted(xs)
    return xs[len(xs) // 2] if xs else None


def informe(dias=7):
    """Tabla por filtro y horizonte. Para un veto, mediana negativa = acertó; positiva = costó dinero."""
    ahora = int(time.time())
    if _cache['v'] is not None and _cache['dias'] == dias and ahora - _cache['ts'] < 60:
        return _cache['v']
    preparar()
    filas = db.q(f'SELECT * FROM {TABLA} WHERE ts>=? ORDER BY ts', (ahora - dias * 86400,))
    grupos = {}
    for fila in filas:
        datos = json.loads(fila['datos'])
        for h, ret in (datos.get('retornos') or {}).items():
            if not isinstance(ret, (int, float)) or not math.isfinite(ret):
                continue
            grupos.setdefault((fila['origen'], fila['regla'] or '', int(h)), []).append(ret)
    salida = []
    for (origen, regla, h), valores in sorted(grupos.items()):
        n = len(valores)
        med = _mediana(valores)
        media = sum(valores) / n
        sube = 100 * sum(1 for x in valores if x > 0) / n
        if origen.startswith('veto'):
            veredicto = 'util' if n >= 30 and med <= -1 else 'contraproducente' if n >= 30 and med >= 1 else 'sin_concluir'
        else:
            veredicto = 'deja_pasar_buenos' if n >= 30 and med >= 1 else 'filtra_bien' if n >= 30 and med <= -1 else 'sin_concluir'
        salida.append({'origen': origen, 'regla': regla, 'horizonte': h, 'n': n, 'media': round(media, 2),
                       'mediana': round(med, 2), 'sube_pct': round(sube, 1),
                       'baja10_pct': round(100 * sum(1 for x in valores if x <= -10) / n, 1),
                       'sube20_pct': round(100 * sum(1 for x in valores if x >= 20) / n, 1), 'veredicto': veredicto})
    # Resumen por origen (todos los horizontes mezclados no sirve; se usa el de 60 min como referencia).
    resumen = []
    for origen in sorted({x['origen'] for x in salida}):
        fila = next((x for x in salida if x['origen'] == origen and x['horizonte'] == 60), None)
        if fila:
            resumen.append({**fila})
    out = {'dias': dias, 'muestras': len(filas), 'por_filtro': salida, 'resumen_60': resumen,
           'concluyentes': sum(1 for x in salida if x['veredicto'] != 'sin_concluir')}
    _cache.update({'ts': ahora, 'dias': dias, 'v': out})
    return out
