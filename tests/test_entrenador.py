"""Entrenador: no toca nada con posición abierta y deja registro de candidatas cuando está plano."""
import time, unittest
from unittest.mock import patch
import test_guardia as base
from trader import db, entrenador as EN, piloto as P, fabrica as F


class Entrenador(unittest.TestCase):
    setUp = base.Guardia.setUp
    tearDown = base.Guardia.tearDown

    def test_con_orden_abierta_no_investiga(self):
        with patch.object(P, '_est', return_value={'orden': {'id': 'x'}}):
            a = EN.turno()
        self.assertEqual(a['estado'], 'operando')
        self.assertEqual(a['acciones'], [])

    def test_plano_cuenta_salon_y_candidatas(self):
        db.poner_ajuste('fabrica_salon', [{'id': 'G1', 'conds': [['atr', '>', 1]], 'hold': 12, 'sl_k': 3, 'rr': 2}])
        with patch.object(P, '_est', return_value={}), patch.object(EN, '_vivo', return_value=True), \
                patch.object(F, '_ultimo', {'evo': time.time()}):
            a = EN.turno()
        self.assertEqual(a['estado'], 'investigando')
        self.assertEqual(a['salon'], 1)
        self.assertEqual(a['candidatas'], 10)  # 9 manuales + 1 del salón

    def test_estado_por_defecto(self):
        self.assertEqual(EN.estado()['estado'], 'sin_rondas')
