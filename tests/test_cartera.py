"""Cartera: escalera de estados, capital mínimo y asignación de la estrategia activa."""
import json, time, unittest
from unittest.mock import patch
import test_guardia as base
from trader import db, cartera as CA, observatorio_gmgn as O, piloto as P


class Cartera(unittest.TestCase):
    setUp = base.Guardia.setUp
    tearDown = base.Guardia.tearDown

    def sombra(self, regla='M6', n=30, base=2.0):
        O.preparar(); ahora = int(time.time())
        for i in range(n):
            datos = {'resultado_cotizado_pct': base + (i % 3) * 0.1, 'metodo': 'v2-cantidad-esperada',
                     'mercado': {'breadth': 0.7 if i % 2 else 0.5}}
            db.ex("INSERT INTO gmgn_sombra VALUES(?,?,?,?,?,?,?,?,?)",
                  (f'k{regla}{i}', 'w', 't', regla, ahora, ahora + 1, ahora + 1, 'completa', json.dumps(datos)))

    def test_promociona_a_exploracion_y_elige_activa(self):
        self.sombra('M6', 30, 2.0)
        a = CA.configurar(0.1)
        self.assertEqual(a['estrategias']['M6']['estado'], 'exploracion')
        self.assertEqual(a['activa'], 'M6'); self.assertAlmostEqual(a['ticket'], 0.0322)
        est = CA.estrategia_activa()
        self.assertEqual(est['id'], 'M6'); self.assertIn('conds', est); self.assertIn('vivo', est)

    def test_capital_insuficiente_no_activa(self):
        self.sombra('M6', 30, 2.0)
        a = CA.configurar(0.01)
        self.assertIsNone(a['activa']); self.assertIn('capital', a['motivo'])

    def test_sin_elegibles_no_activa(self):
        a = CA.configurar(0.1)
        self.assertIsNone(a['activa']); self.assertIn('sin estrategias', a['motivo'])

    def test_en_vivo_negativo_retira(self):
        db.poner_ajuste(CA.CLAVE, {'capital_sol': 0.1, 'estrategias': {'M1': {'estado': 'exploracion', 'desde': 1}}})
        ops = [{'est_id': 'M1', 'pnl_confirmado': True, 'pnl_sol': -0.001, 'pnl_pct': -3, 'creada': 10} for _ in range(5)]
        with patch.object(P, '_est', return_value={'ops': ops}):
            a = CA.evaluar()
        self.assertEqual(a['estrategias']['M1']['estado'], 'retirada')
        self.assertIn('negativo', a['estrategias']['M1']['motivo'])

    def test_ticket_tope_con_capital_grande(self):
        self.sombra('M6', 30, 2.0)
        a = CA.configurar(1.0)
        self.assertAlmostEqual(a['ticket'], 0.05)
