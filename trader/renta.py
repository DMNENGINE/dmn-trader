"""Renta de cuentas de token: detectar las vacías y cerrarlas para recuperar el SOL retenido.

Cerrar una cuenta SPL vacía devuelve su renta al dueño. Es una transacción firmada, así que este módulo **no**
hace nada sin una clave local: la wallet de GMGN firma en el servidor y la clave no está en el PC. Sin
`DMN_SOLANA_KEY` solo detecta y explica; con ella, firma y envía. Nunca imprime ni registra la clave.
"""
import argparse, base64, json, os, time, urllib.request

TOKEN_PROGRAM = 'TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA'
ALF = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'
TABLA = 'renta_cierres'
MAXIMO_POR_ENVIO = 8


class RentaError(Exception):
    pass


class SinClave(RentaError):
    pass


def b58decode(texto):
    n = 0
    for ch in texto:
        n = n * 58 + ALF.index(ch)
    cuerpo = n.to_bytes((n.bit_length() + 7) // 8, 'big') if n else b''
    return b'\x00' * (len(texto) - len(texto.lstrip('1'))) + cuerpo


def b58encode(datos):
    n = int.from_bytes(datos, 'big')
    salida = ''
    while n:
        n, r = divmod(n, 58)
        salida = ALF[r] + salida
    return '1' * (len(datos) - len(datos.lstrip(b'\x00'))) + (salida or '')


def _shortvec(n):
    out = b''
    while True:
        b, n = n & 0x7f, n >> 7
        if n:
            out += bytes([b | 0x80])
        else:
            return out + bytes([b])


def _rpc(metodo, parametros, url=None):
    url = url or os.environ.get('DMN_SOLANA_RPC_URL', 'https://api.mainnet-beta.solana.com')
    req = urllib.request.Request(url, data=json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': metodo, 'params': parametros}, allow_nan=False).encode(),
                                 headers={'Content-Type': 'application/json'}, method='POST')
    with urllib.request.urlopen(req, timeout=20) as r:
        datos = json.loads(r.read(2_000_001))
    if datos.get('error'):
        raise RentaError(str(datos['error'].get('message') or 'RPC rechazó la petición')[:200])
    return datos.get('result')


def _clave():
    """Devuelve (privada, dirección) desde DMN_SOLANA_KEY: JSON de 64 bytes, base58 o PEM. Nunca se registra."""
    ruta = os.environ.get('DMN_SOLANA_KEY')
    if not ruta or not os.path.exists(ruta):
        raise SinClave('no hay clave local de la wallet (DMN_SOLANA_KEY): GMGN firma en su servidor, así que el PC no '
                       'puede cerrar cuentas. Exporta la clave a un archivo FUERA del repo y define DMN_SOLANA_KEY, '
                       'o cierra las cuentas desde Phantom/Solflare («cerrar cuenta»).')
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    crudo = open(ruta, 'r', encoding='utf-8').read().strip()
    if crudo.startswith('['):
        secreto = bytes(json.loads(crudo))
    elif crudo.startswith('-----BEGIN'):
        from cryptography.hazmat.primitives.serialization import load_pem_private_key
        secreto = load_pem_private_key(crudo.encode(), password=None).private_bytes_raw()
    else:
        secreto = b58decode(crudo)
    if len(secreto) == 64:
        secreto = secreto[:32]
    if len(secreto) != 32:
        raise SinClave('la clave no tiene 32 o 64 bytes')
    priv = Ed25519PrivateKey.from_private_bytes(secreto)
    return priv, b58encode(priv.public_key().public_bytes_raw())


def detectar(wallet):
    """Cuentas de token vacías de la wallet, con su renta. Solo lectura."""
    if not isinstance(wallet, str) or not wallet:
        raise RentaError('wallet ausente')
    r = _rpc('getTokenAccountsByOwner', [wallet, {'programId': TOKEN_PROGRAM}, {'encoding': 'jsonParsed', 'commitment': 'finalized'}])
    if not isinstance(r, dict) or not isinstance(r.get('value'), list):
        raise RentaError('respuesta de cuentas incompleta')
    vacias = []
    for fila in r['value']:
        try:
            info = fila['account']['data']['parsed']['info']
            if info.get('owner') != wallet or info.get('mint') is None:
                continue  # nunca se toca una cuenta de otro propietario

            cantidad = int(info['tokenAmount']['amount'])
            lamports = int(fila['account']['lamports'])
            cuenta = fila['pubkey']
        except (KeyError, TypeError, ValueError):
            raise RentaError('cuenta de token fuera de ámbito') from None
        if not isinstance(cuenta, str) or not cuenta:
            raise RentaError('cuenta sin dirección')
        if cantidad == 0 and lamports > 0:
            vacias.append({'cuenta': cuenta, 'mint': info['mint'], 'lamports': lamports})
    return vacias


def _mensaje(pagador, cuentas, blockhash):
    claves = [pagador] + cuentas + [TOKEN_PROGRAM]
    partes = [bytes([1, 0, 1]), _shortvec(len(claves))]
    partes += [b58decode(k) for k in claves]
    partes += [blockhash, _shortvec(len(cuentas))]
    for i in range(len(cuentas)):
        # CloseAccount: [cuenta, destino, dueño]; programa = última clave (solo lectura).
        partes += [bytes([len(claves) - 1]), _shortvec(3), bytes([1 + i, 0, 0]), _shortvec(1), b'\x09']
    return b''.join(partes)


def _transaccion(priv, pagador, cuentas, blockhash):
    mensaje = _mensaje(pagador, cuentas, blockhash)
    firma = priv.sign(mensaje)
    if len(firma) != 64:
        raise RentaError('firma con longitud inesperada')
    return _shortvec(1) + firma + mensaje


def cerrar(wallet, confirmar=False, maximo=MAXIMO_POR_ENVIO, url=None):
    """Sin confirmar devuelve el plan. Con confirmar firma y envía (requiere DMN_SOLANA_KEY y que coincida la wallet)."""
    vacias = detectar(wallet)
    plan = {'wallet': wallet, 'cuentas': vacias, 'recuperable_sol': round(sum(x['lamports'] for x in vacias) / 1e9, 9)}
    if not confirmar or not vacias:
        return {**plan, 'enviado': False}
    priv, direccion = _clave()
    if direccion != wallet:
        raise SinClave(f'la clave local es de {direccion}, no de {wallet}: no se firma')
    if not isinstance(maximo, int) or maximo < 1 or maximo > MAXIMO_POR_ENVIO:
        raise RentaError(f'maximo debe estar entre 1 y {MAXIMO_POR_ENVIO}')
    resultados = []
    for i in range(0, len(vacias), maximo):
        lote = vacias[i:i + maximo]
        blockhash = b58decode(_rpc('getLatestBlockhash', [{'commitment': 'finalized'}])['value']['blockhash'])
        tx = base64.b64encode(_transaccion(priv, wallet, [x['cuenta'] for x in lote], blockhash)).decode()
        try:
            firma = _rpc('sendTransaction', [tx, {'encoding': 'base64', 'skipPreflight': False, 'preflightCommitment': 'confirmed', 'maxRetries': 3}], url)
            estado = 'enviada'
            for _ in range(20):
                st = (_rpc('getSignatureStatuses', [[firma], {'searchTransactionHistory': True}], url) or {}).get('value')
                if isinstance(st, list) and st and st[0]:
                    if st[0].get('err'):
                        estado = 'fallida'
                    elif st[0].get('confirmationStatus') in ('confirmed', 'finalized'):
                        estado = 'confirmada'
                        break
                time.sleep(1.5)
            resultados.append({'firma': firma, 'cuentas': [x['cuenta'] for x in lote], 'lamports': sum(x['lamports'] for x in lote), 'estado': estado})
        except Exception as ex:
            resultados.append({'firma': None, 'cuentas': [x['cuenta'] for x in lote], 'lamports': sum(x['lamports'] for x in lote), 'estado': 'error', 'error': str(ex)[:200]})
    _anotar(wallet, resultados)
    return {**plan, 'enviado': True, 'resultados': resultados}


def _anotar(wallet, resultados):
    try:
        from . import db
        db.ex(f'CREATE TABLE IF NOT EXISTS {TABLA} (firma TEXT PRIMARY KEY,wallet TEXT,cuentas TEXT,lamports INTEGER,ts INTEGER,estado TEXT)')
        for r in resultados:
            if not r.get('firma'):
                continue
            db.ex(f'INSERT OR IGNORE INTO {TABLA} VALUES(?,?,?,?,?,?)', (r['firma'], wallet, ','.join(r['cuentas']), int(r['lamports']), int(time.time()), r['estado']))
    except Exception:
        pass


def informe():
    try:
        from . import db
        db.ex(f'CREATE TABLE IF NOT EXISTS {TABLA} (firma TEXT PRIMARY KEY,wallet TEXT,cuentas TEXT,lamports INTEGER,ts INTEGER,estado TEXT)')
        filas = db.q(f"SELECT * FROM {TABLA} WHERE estado='confirmada'")
        return {'cierres': len(filas), 'recuperado_sol': round(sum(int(x['lamports']) for x in filas) / 1e9, 9)}
    except Exception:
        return {'cierres': 0, 'recuperado_sol': 0.0}


def main():
    ap = argparse.ArgumentParser(description='Detecta y cierra cuentas de token vacías para recuperar la renta.')
    ap.add_argument('wallet')
    ap.add_argument('--cerrar', action='store_true', help='firma y envía (sin esto solo muestra el plan)')
    ap.add_argument('--si', action='store_true', help='confirmación explícita para firmar')
    ap.add_argument('--maximo', type=int, default=MAXIMO_POR_ENVIO)
    args = ap.parse_args()
    try:
        r = cerrar(args.wallet, confirmar=args.cerrar and args.si, maximo=args.maximo)
    except RentaError as ex:
        print('ERROR:', ex)
        return 1
    print(json.dumps(r, indent=1, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
