"""Verdad de costes: la sombra vende lo que compra, la entrada paga la ruta real y el ticket mínimo se calcula."""
import json,time,unittest
from unittest.mock import patch
import test_guardia as base
from trader import db,observatorio_gmgn as O,mercado_gmgn as M,piloto as P,rpc_lectura as R,fabrica as F
from trader.presupuesto_gmgn import EntradaNoEnviada


class CostesReales(unittest.TestCase):
    setUp=base.Guardia.setUp
    tearDown=base.Guardia.tearDown

    def candidato(self):return {'est_id':'M1','token':'token','hold':1,'precio':1,'tp':20,'sl':10}
    def cfg(self):return dict(P.DEFECTO)

    def test_sombra_vende_la_cantidad_que_compra(self):
        with patch.object(M,'cotizar',side_effect=[{'esperado':1100,'minimo':1000,'ts':time.monotonic()},{'esperado':11000000,'minimo':10900000,'ts':time.monotonic()}]):
            O.evaluar_senal('wallet',self.candidato(),self.cfg())
        row=db.uno('SELECT * FROM gmgn_sombra')
        with patch.object(O.time,'time',return_value=row['vence']+1),patch.object(M,'cotizar',return_value={'esperado':11000000,'minimo':10900000}) as venta:
            O.completar()
        self.assertEqual(venta.call_args.args[3],1100)  # la cantidad comprada, no el mínimo con deslizamiento
        d=json.loads(db.uno('SELECT datos FROM gmgn_sombra')['datos'])
        self.assertEqual(d['metodo'],'v2-cantidad-esperada')
        self.assertAlmostEqual(d['resultado_cotizado_pct'],10)
        self.assertAlmostEqual(d['resultado_minimo_pct'],9)

    def test_informe_no_mezcla_la_media_vieja_corregida_con_la_sesgada(self):
        O.preparar();ahora=int(time.time())
        db.ex("INSERT INTO gmgn_sombra VALUES('v1','w','t','M1',?,?,?,'completa',?)",(ahora,ahora+1,ahora+1,json.dumps({'resultado_cotizado_pct':-10.0,'importe_lamports':'10000000'})))
        db.ex("INSERT INTO gmgn_sombra VALUES('v2','w','t2','M1',?,?,?,'completa',?)",(ahora,ahora+1,ahora+1,json.dumps({'resultado_cotizado_pct':1.0,'resultado_minimo_pct':-9.0,'metodo':'v2-cantidad-esperada'})))
        i=O.informe()
        self.assertEqual(i['sombra_v1'],1);self.assertEqual(i['sombra_v2'],1)
        self.assertAlmostEqual(i['media_cotizada_pct'],1.0)
        self.assertAlmostEqual(i['media_cotizada_pct_legacy'],-10.0)

    def test_entrada_rechaza_ruta_que_se_come_el_margen(self):
        e={'saldo_inicio':.1}
        coche={'minimo':9000000,'esperado':9000000,'ts':time.monotonic()}
        with patch.object(P,'_autorizar_entrada',return_value=self.cfg()),patch.object(P,'_tokens',return_value=0),patch.object(M,'cotizar',side_effect=[{'minimo':1000,'esperado':1100,'ts':time.monotonic()},coche]),patch.object(P.real,'_cli') as cli,self.assertRaises(EntradaNoEnviada):
            M.abrir(e,'wallet',{**self.candidato(),'precio':1},1)
        cli.assert_not_called();self.assertNotIn('intencion_entrada',e)

    def test_entrada_acepta_ruta_barata(self):
        e={'saldo_inicio':.1}
        with patch.object(P,'cfg',return_value={**self.cfg(),'activo':True}),patch.object(P,'_saldo',return_value=(.1,'wallet')),patch.object(P,'_tokens',return_value=0),patch.object(M,'cotizar',side_effect=[{'minimo':1000,'esperado':1100,'ts':time.monotonic()},{'minimo':9900000,'esperado':9950000,'ts':time.monotonic()}]),patch.object(P.real,'_cli',return_value={'order_id':'swap-id'}):
            oid,_,_,_=M.abrir(e,'wallet',{**self.candidato(),'precio':1},1)
        self.assertEqual(oid,'swap-id');self.assertAlmostEqual(e['orden']['coste_ruta_pct'],0.5)

    def test_paso_se_niega_a_operar_si_el_coste_fijo_se_come_el_ticket(self):
        e={'saldo_inicio':.1,'saldo':.1,'ops':[]}
        with patch.object(P,'cfg',return_value={'activo':True,'por_op_sol':0.01,'perdida_max_sol':.008,'reserva_sol':.005,'max_ops_dia':6,'pausa_stops_h':3,'coste_fijo_max_pct':5.0}),patch.object(P,'_est',return_value=e),patch.object(P,'_saldo',return_value=(.1,'wallet')),patch.object(P,'_ult',{'smart':0,'scan':0}),patch.object(P.time,'time',return_value=10000),patch.object(M,'abrir') as abrir:
            cf=P.coste_fijo(P.cfg())
            P.paso()
        abrir.assert_not_called();self.assertIn('coste fijo',e['motivo'])
        self.assertEqual(cf['pct_del_ticket'],20.9)

    def test_paso_bloquea_fuente_sin_ventaja_validada(self):
        e={'saldo_inicio':1.0,'saldo':1.0,'ops':[]}
        cfg={'activo':True,'por_op_sol':0.1,'perdida_max_sol':.05,'reserva_sol':.005,'max_ops_dia':6,'pausa_stops_h':3,'coste_fijo_max_pct':5.0,'fuente':'perfiles'}
        with patch.object(P,'cfg',return_value=cfg),patch.object(P,'_est',return_value=e),patch.object(P,'_saldo',return_value=(1.0,'wallet')),patch.object(P,'_ult',{'smart':0,'scan':0}),patch.object(P.time,'time',return_value=10000),patch.object(M,'abrir') as abrir:
            P.paso()
        abrir.assert_not_called();self.assertIn('ventaja validada',e['motivo'])

    def test_ticket_minimo_sale_del_coste_fijo_y_del_tope(self):
        c={**self.cfg(),'por_op_sol':0.1,'coste_fijo_max_pct':5.0}
        cf=P.coste_fijo(c)
        self.assertAlmostEqual(cf['ticket_minimo_sol'],round(cf['fijo_sol']/0.05,4))
        self.assertLess(cf['pct_del_ticket'],5.0)

    def test_cuentas_vacias_suman_renta_recuperable(self):
        respuesta={'context':{'slot':1},'value':[
            {'pubkey':'a','account':{'lamports':1488440,'data':{'parsed':{'info':{'owner':'w','mint':'m1','tokenAmount':{'amount':'0'}}}}}},
            {'pubkey':'b','account':{'lamports':2039280,'data':{'parsed':{'info':{'owner':'w','mint':'m2','tokenAmount':{'amount':'7'}}}}}}]}
        with patch.object(R,'consultar',return_value=respuesta):r=R.cuentas_token('w')
        self.assertEqual(r['cuentas'],2);self.assertEqual(r['vacias'],1)
        self.assertAlmostEqual(r['recuperable_sol'],0.00148844)

    def test_costes_calcula_minimo_viable_solo_con_ida_y_vuelta_cerrada(self):
        from trader import contabilidad_gmgn as C
        C.preparar()
        datos_entrada={'delta_token_atomico':'100','delta_lamports':'-12005000','comision_red_lamports':'5000','renta_cuentas_lamports':'2000000','esperado_atomico':'100'}
        datos_salida={'delta_token_atomico':'-100','delta_lamports':'11000000','comision_red_lamports':'5000','renta_cuentas_lamports':'0','esperado_atomico':'100'}
        db.ex("INSERT INTO gmgn_libro VALUES('w','op','t',?,1)",(json.dumps({'wallet':'w','id_entrada':'op','token':'t','cerrada':1,'resultado':'salida'}),))
        db.ex("INSERT INTO gmgn_recibos(firma,wallet,operacion,rol,estado,datos) VALUES('f1','w','op','entrada','verificado',?)",(json.dumps(datos_entrada),))
        db.ex("INSERT INTO gmgn_recibos(firma,wallet,operacion,rol,estado,datos) VALUES('f2','w','op','salida','verificado',?)",(json.dumps(datos_salida),))
        c=O.costes()
        self.assertEqual(c['operaciones_con_recibos_cerradas'],1)
        self.assertIsNotNone(c['importe_minimo_viable_sol']);self.assertGreater(c['importe_minimo_viable_sol'],c['importe_minimo_sin_renta_sol'] or 0)
        self.assertAlmostEqual(c['coste_fijo_por_operacion_sol'],(2*5000+20000+2000000)/1e9)

    def test_coherencia_avisa_si_el_freno_no_aguanta_ni_un_stop(self):
        c={**self.cfg(),'por_op_sol':0.0322,'perdida_max_sol':0.008}
        self.assertAlmostEqual(P.coherencia(c)['stops_antes_de_apagar'],1.2)
        self.assertEqual(P.coherencia({**c,'por_op_sol':0.01})['stops_antes_de_apagar'],4.0)

    def test_promocion_exige_significacion_no_solo_media(self):
        ruidoso=[(i,2.0 if i%2 else -2.0) for i in range(30)]
        self.assertLess(F.stats(ruidoso)['t'],2)
        self.assertEqual(F.stats([(i,2.0) for i in range(30)])['t'],999.0)
