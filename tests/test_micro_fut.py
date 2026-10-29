"""Tiro único de futuros: ticks fijos, riesgo calculado y validación de la config."""
import unittest
from types import SimpleNamespace
import test_guardia as base
from trader import piloto_fut as F


class MicroFut(unittest.TestCase):
    setUp = base.Guardia.setUp
    tearDown = base.Guardia.tearDown

    def test_cfg_micro_valida(self):
        c = F.poner_cfg({'micro': True, 'micro_sl_ticks': 20, 'micro_tp_ticks': 60, 'micro_max_ops': 1})
        self.assertTrue(c['micro']); self.assertEqual(c['micro_sl_ticks'], 20); self.assertEqual(c['micro_tp_ticks'], 60)

    def test_rechaza_ticks_invalidos(self):
        with self.assertRaises(ValueError):
            F.poner_cfg({'micro_sl_ticks': 0})
        with self.assertRaises(ValueError):
            F.poner_cfg({'micro_tp_ticks': 1})
        with self.assertRaises(ValueError):
            F.poner_cfg({'micro_max_ops': 9})

    def test_micro_senal_usa_ticks_fijos_y_su_riesgo(self):
        ff = SimpleNamespace(FUT={'MES 12-26': {'tick': 0.25, 'pv': 5.0}}, COMISION=2.5)
        c = {**F.DEFECTO, 'micro_sl_ticks': 20, 'micro_tp_ticks': 60}
        x = F._micro_senal({'inst': 'MES 12-26', 'sl_ticks': 999, 'tp_ticks': 999}, c, ff)
        self.assertEqual(x['sl_ticks'], 20); self.assertEqual(x['tp_ticks'], 60)
        self.assertAlmostEqual(x['riesgo_usd'], 20 * 0.25 * 5 + 2.5 + 0.25 * 5)

    def test_micro_senal_sin_ficha_no_inventa(self):
        with self.assertRaises(ValueError):
            F._micro_senal({'inst': 'DESCONOCIDO'}, {**F.DEFECTO}, SimpleNamespace(FUT={}, COMISION=2.5))
