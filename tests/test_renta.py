"""Renta: detección y transacción CloseAccount. No toca la red ni claves reales."""
import base64, json, os, tempfile, unittest
from unittest.mock import patch
import test_guardia as base
from trader import renta as R


def _par():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    priv = Ed25519PrivateKey.generate()
    return priv, R.b58encode(priv.public_key().public_bytes_raw())


def _fichero(priv):
    ruta = os.path.join(tempfile.mkdtemp(prefix='dmn-key-'), 'key.json')
    open(ruta, 'w').write(json.dumps(list(priv.private_bytes_raw())))
    return ruta


CUENTAS = {'value': [
    {'pubkey': 'c1', 'account': {'lamports': 1488440, 'data': {'parsed': {'info': {'owner': 'w', 'mint': 'm1', 'tokenAmount': {'amount': '0'}}}}}},
    {'pubkey': 'c2', 'account': {'lamports': 2039280, 'data': {'parsed': {'info': {'owner': 'w', 'mint': 'm2', 'tokenAmount': {'amount': '5'}}}}}},
    {'pubkey': 'c3', 'account': {'lamports': 2039280, 'data': {'parsed': {'info': {'owner': 'otro', 'mint': 'm3', 'tokenAmount': {'amount': '0'}}}}}},
]}


class Renta(unittest.TestCase):
    setUp = base.Guardia.setUp
    tearDown = base.Guardia.tearDown

    def test_solo_vacias_y_del_dueno(self):
        with patch.object(R, '_rpc', return_value=CUENTAS):
            vacias = R.detectar('w')
        self.assertEqual([x['cuenta'] for x in vacias], ['c1'])
        self.assertEqual(vacias[0]['lamports'], 1488440)

    def test_sin_clave_no_firma(self):
        with patch.object(R, 'detectar', return_value=[{'cuenta': 'c1', 'mint': 'm1', 'lamports': 1488440}]), \
                patch.dict(os.environ, {'DMN_SOLANA_KEY': ''}):
            with self.assertRaises(R.SinClave):
                R.cerrar('w', confirmar=True)
            self.assertFalse(R.cerrar('w')['enviado'])

    def test_clave_de_otra_wallet_no_firma(self):
        priv, direccion = _par()
        with patch.object(R, 'detectar', return_value=[{'cuenta': 'c1', 'mint': 'm1', 'lamports': 1488440}]), \
                patch.dict(os.environ, {'DMN_SOLANA_KEY': _fichero(priv)}):
            with self.assertRaises(R.SinClave):
                R.cerrar('otra-wallet', confirmar=True)

    def test_transaccion_closeaccount_bien_formada(self):
        priv, direccion = _par()
        blockhash = b'\x01' * 32
        tx = R._transaccion(priv, direccion, ['cuenta1'], blockhash)
        self.assertEqual(tx[0], 1)
        firma, mensaje = tx[1:65], tx[65:]
        self.assertEqual(len(firma), 64)
        self.assertEqual(mensaje[:3], bytes([1, 0, 1]))
        self.assertIn(R.b58decode(R.TOKEN_PROGRAM), mensaje)
        self.assertIn(R.b58decode(direccion), mensaje)
        self.assertIn(R.b58decode('cuenta1'), mensaje)
        self.assertTrue(mensaje.endswith(b'\x01\x09'))  # data: largo 1, instrucción 9 (CloseAccount)

    def test_b58_ida_y_vuelta(self):
        for crudo in (b'\x00' * 32, b'\x01' * 32, bytes(range(32))):
            self.assertEqual(R.b58decode(R.b58encode(crudo)), crudo)

    def test_cerrar_envia_una_sola_firma_y_confirma(self):
        priv, direccion = _par()
        llamadas = []
        def rpc(metodo, params, url=None):
            llamadas.append((metodo, params))
            if metodo == 'getLatestBlockhash':
                return {'value': {'blockhash': R.b58encode(b'\x02' * 32)}}
            if metodo == 'sendTransaction':
                return 'firma-' + 'x' * 80
            if metodo == 'getSignatureStatuses':
                return {'value': [{'confirmationStatus': 'confirmed', 'err': None}]}
            raise AssertionError(metodo)
        with patch.object(R, 'detectar', return_value=[{'cuenta': 'c1', 'mint': 'm1', 'lamports': 1488440}]), \
                patch.object(R, '_rpc', side_effect=rpc), \
                patch.dict(os.environ, {'DMN_SOLANA_KEY': _fichero(priv)}):
            out = R.cerrar(direccion, confirmar=True)
        self.assertTrue(out['enviado'])
        self.assertEqual(out['resultados'][0]['estado'], 'confirmada')
        envio = next(p for m, p in llamadas if m == 'sendTransaction')
        crudo = base64.b64decode(envio[0])
        self.assertEqual(crudo[0], 1)
        self.assertEqual(len(crudo[1:65]), 64)

    def test_paso_reclama_renta_si_esta_autorizado(self):
        from trader import piloto as P
        e = {'saldo_inicio': 1.0, 'saldo': 1.0, 'ops': []}
        cfg = {'activo': True, 'por_op_sol': 0.1, 'perdida_max_sol': 0.05, 'reserva_sol': 0.005, 'max_ops_dia': 6,
               'pausa_stops_h': 3, 'coste_fijo_max_pct': 5.0, 'fuente': 'fabrica', 'cerrar_cuentas': True}
        with patch.object(P, 'cfg', return_value=cfg), patch.object(P, '_est', return_value=e), \
                patch.object(P, '_saldo', return_value=(1.0, 'w')), patch.object(P, '_ult', {'smart': 10000, 'scan': 10000}), \
                patch.object(P.time, 'time', return_value=10000), patch.object(P, '_log'), \
                patch.dict(os.environ, {'DMN_SOLANA_KEY': 'x'}), \
                patch.object(R, 'cerrar', return_value={'enviado': True, 'cuentas': ['c1'], 'recuperable_sol': 0.001}) as cerrar:
            P.paso()
        cerrar.assert_called_once()
        self.assertEqual(e['renta_cierre_ts'], 10000)
