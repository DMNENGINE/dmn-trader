"""Instrumentación: contrafactual de filtros, trayectoria TP/SL, régimen y coste medido por recibo."""
import json, time, unittest
from unittest.mock import patch
import test_guardia as base
from trader import db, contrafactual as CF, observatorio_gmgn as O, piloto as P, fabrica as F, contabilidad_gmgn as C, mercado_gmgn as M


class Instrumentacion(unittest.TestCase):
    setUp = base.Guardia.setUp
    tearDown = base.Guardia.tearDown

    def setUp_fab(self):
        F.preparar()

    def test_contrafactual_puntua_los_tres_horizontes(self):
        self.setUp_fab(); ts = int(time.time()) - 7200
        CF.registrar('tok', 1.0, regla='apolo-moderado', origen='veto_ia', ts=ts)
        for minutos, precio in ((30, 1.0), (60, 1.1), (120, 0.9)):
            db.ex("INSERT INTO fab_muestras(ts,token,simbolo,origen,precio,f) VALUES(?,?,?,?,?,?)",
                  (ts + minutos * 60 + 20, 'tok', 'T', 'vivo', precio, '{}'))
        with patch.object(CF.time, 'time', return_value=ts + 7300):
            CF.procesar()
        datos = json.loads(db.uno('SELECT datos FROM gmgn_contrafactual')['datos'])
        self.assertAlmostEqual(datos['retornos']['30'], 0.0)
        self.assertAlmostEqual(datos['retornos']['60'], 10.0)
        self.assertAlmostEqual(datos['retornos']['120'], -10.0)
        self.assertEqual(db.uno('SELECT estado FROM gmgn_contrafactual')['estado'], 'completo')

    def test_contrafactual_sin_precio_no_inventa(self):
        ts = int(time.time()) - 12000
        CF.registrar('tok', 1.0, origen='veto_ia', ts=ts)
        with patch.object(CF.time, 'time', return_value=int(time.time()) + 10):
            CF.procesar()
        self.assertEqual(db.uno('SELECT estado FROM gmgn_contrafactual')['estado'], 'sin_precio')
        self.assertEqual(json.loads(db.uno('SELECT datos FROM gmgn_contrafactual')['datos'])['retornos'], {})

    def test_veto_de_perfiles_se_registra_para_puntuarse(self):
        e = {'ultimo_scan': {}, 'ops': []}
        c = {'ia': True, 'por_op_sol': 0.01}
        cand = [{'simbolo': 'T', 'token': 'tok', 'precio': 1.0, 'liquidez': 50000, 'volumen_1h': 100000,
                 'cambio_5m': 1, 'cambio_1h': 2, 'rug': 0.1, 'top10': 0.2, 'edad_h': 2}]
        with patch.object(P, 'candidatas_perfil', return_value=cand), patch.object(P, '_contexto', return_value={}), \
                patch.object(P, '_apolo', return_value={'decision': 'veto', 'confianza': 0.9, 'motivo': 'no'}), \
                patch.object(P, '_comprar_apolo') as comprar:
            self.assertIsNone(P._probar_perfil(e, c, 'w', set(), 'moderado'))
        comprar.assert_not_called()
        fila = db.uno("SELECT * FROM gmgn_contrafactual WHERE origen='veto_ia'")
        self.assertIsNotNone(fila); self.assertEqual(fila['token'], 'tok'); self.assertEqual(fila['precio'], 1.0)

    def _sombra(self, precio=1.0, camino=None):
        self.setUp_fab()
        cand = {'est_id': 'M1', 'token': 'token', 'hold': 1, 'precio': precio, 'tp': 20, 'sl': 10}
        with patch.object(M, 'cotizar', side_effect=[{'esperado': 1100, 'minimo': 1000, 'ts': time.monotonic()},
                                                     {'esperado': 9900000, 'minimo': 9800000, 'ts': time.monotonic()}]):
            O.evaluar_senal('wallet', cand, dict(P.DEFECTO))
        row = db.uno('SELECT * FROM gmgn_sombra')
        for minutos, p in (camino or []):
            db.ex("INSERT INTO fab_muestras(ts,token,simbolo,origen,precio,f) VALUES(?,?,?,?,?,?)",
                  (row['creada'] + minutos * 60, 'token', 'T', 'vivo', p, '{}'))
        with patch.object(O.time, 'time', return_value=row['vence'] + 1), \
                patch.object(M, 'cotizar', return_value={'esperado': 11000000, 'minimo': 10900000}):
            O.completar()
        return json.loads(db.uno('SELECT datos FROM gmgn_sombra')['datos'])

    def test_sombra_con_trayectoria_marca_tp(self):
        d = self._sombra(camino=[(1, 1.25)])
        self.assertEqual(d['salida_tp_sl'], 'tp'); self.assertAlmostEqual(d['resultado_tp_sl_pct'], 20)

    def test_sombra_con_trayectoria_marca_sl(self):
        d = self._sombra(camino=[(1, 0.85)])
        self.assertEqual(d['salida_tp_sl'], 'sl'); self.assertAlmostEqual(d['resultado_tp_sl_pct'], -10)

    def test_regimen_se_guarda_en_la_senal(self):
        db.poner_ajuste('fab_regimen', {'ts': int(time.time()), 'ch1h': 1.2, 'breadth': 0.7, 'n': 120})
        cand = {'est_id': 'M1', 'token': 'token', 'hold': 1, 'precio': 1, 'tp': 20, 'sl': 10}
        with patch.object(M, 'cotizar', side_effect=[{'esperado': 1100, 'minimo': 1000, 'ts': time.monotonic()},
                                                     {'esperado': 9900000, 'minimo': 9800000, 'ts': time.monotonic()}]):
            O.evaluar_senal('wallet', cand, dict(P.DEFECTO))
        d = json.loads(db.uno('SELECT datos FROM gmgn_sombra')['datos'])
        self.assertEqual(d['mercado']['breadth'], 0.7)

    def test_resumen_mide_deslizamiento_gas_y_renta(self):
        C.preparar()
        o = {'wallet': 'w', 'id_entrada': 'op', 'token': 't'}
        db.ex("INSERT INTO gmgn_libro VALUES('w','op','t',?,NULL)", (json.dumps({'wallet': 'w', 'id_entrada': 'op', 'token': 't'}),))
        entrada = {'delta_token_atomico': '99', 'delta_lamports': '-12005000', 'comision_red_lamports': '5000',
                   'renta_cuentas_lamports': '2000000', 'esperado_atomico': '100'}
        db.ex("INSERT INTO gmgn_recibos(firma,wallet,operacion,rol,estado,datos) VALUES('f1','w','op','entrada','verificado',?)", (json.dumps(entrada),))
        r = C.resumen(o)
        self.assertAlmostEqual(r['slippage_entrada_pct'], -1.0)
        self.assertAlmostEqual(r['gas_sol'], 0.000005)
        self.assertAlmostEqual(r['renta_sol'], 0.002)

    def test_informe_contrafactual_agrega_y_veredicta(self):
        CF._cache.update({'ts': 0, 'dias': None, 'v': None})
        CF.preparar(); ahora = int(time.time())
        for i in range(35):
            datos = json.dumps({'precios': {'60': 1.0}, 'retornos': {'60': -5.0}})
            db.ex("INSERT INTO gmgn_contrafactual VALUES(?,?,?,?,?,?,?,?,?)",
                  (f'k{i}', ahora - 100, f't{i}', 'apolo-moderado', 'veto_ia', '', 1.0, 'completo', datos))
        out = CF.informe(7)
        fila = next(x for x in out['por_filtro'] if x['regla'] == 'apolo-moderado' and x['horizonte'] == 60)
        self.assertEqual(fila['n'], 35); self.assertAlmostEqual(fila['mediana'], -5.0); self.assertEqual(fila['veredicto'], 'util')
