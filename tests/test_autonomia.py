"""Sobre de aprendizaje: activación acotada y supervisor que apaga al llegar a los topes."""
import time, unittest
from unittest.mock import patch
import test_guardia as base
from trader import db, autonomia as AU, piloto as P


class Autonomia(unittest.TestCase):
    setUp = base.Guardia.setUp
    tearDown = base.Guardia.tearDown

    def test_activar_escribe_limites_y_no_crea_ventaja(self):
        with patch.object(P, '_saldo', return_value=(0.02, 'w')), patch.object(P, 'poner_cfg') as cfg, \
                patch.object(AU, 'arrancar') as arrancar:
            a = AU.activar(tope_ops=2)
        cfg.assert_called_once()
        escrito = cfg.call_args.args[0]
        self.assertTrue(escrito['activo']); self.assertEqual(escrito['por_op_sol'], 0.01)
        self.assertEqual(escrito['perdida_max_sol'], 0.02); self.assertEqual(escrito['coste_fijo_max_pct'], 20.0)
        self.assertTrue(escrito['permitir_sin_validacion']); self.assertEqual(escrito['fuente'], 'perfiles')
        self.assertEqual(escrito['max_ops_dia'], 2)
        self.assertTrue(a['activo']); self.assertEqual(a['tope_ops'], 2); self.assertEqual(a['wallet'], 'w')
        arrancar.assert_called_once()

    def test_activar_sin_capital_no_hace_nada(self):
        with patch.object(P, '_saldo', side_effect=TimeoutError), patch.object(P, '_est', return_value={'saldo': 0.001}), \
                patch.object(P, 'poner_cfg') as cfg:
            with self.assertRaises(ValueError):
                AU.activar()
        cfg.assert_not_called()

    def _estado(self, **kw):
        db.poner_ajuste(AU.CLAVE, {**AU.DEFECTO, 'activo': True, 'inicio': 1, 'tope_ops': 2,
                                   'perdida_max_sol': 0.02, 'capital_sol': 0.02, **kw})

    def test_supervisor_pausa_al_llegar_al_tope(self):
        self._estado(tope_ops=1)
        e = {'ops': [{'creada': 10, 'resultado': 'salida', 'pnl_confirmado': True, 'pnl_sol': 0.001}], 'orden': None, 'saldo': 0.02}
        with patch.object(P, '_est', return_value=e), patch.object(P, 'cfg', return_value={'por_op_sol': 0.01, 'reserva_sol': 0.005}), \
                patch.object(P, 'poner_cfg') as cfg:
            a = AU.revisar()
        self.assertFalse(a['activo']); self.assertIn('tope', a['motivo'])
        cfg.assert_called_once()
        self.assertFalse(cfg.call_args.args[0]['permitir_sin_validacion'])

    def test_supervisor_pausa_por_perdida(self):
        self._estado(tope_ops=9, perdida_max_sol=0.02)
        e = {'ops': [{'creada': 10, 'resultado': 'sl', 'pnl_confirmado': True, 'pnl_sol': -0.03}], 'orden': None, 'saldo': 0.01}
        with patch.object(P, '_est', return_value=e), patch.object(P, 'cfg', return_value={'por_op_sol': 0.01, 'reserva_sol': 0.005}), \
                patch.object(P, 'poner_cfg'):
            a = AU.revisar()
        self.assertFalse(a['activo']); self.assertIn('pérdida', a['motivo'])

    def test_supervisor_no_pausa_con_orden_abierta(self):
        self._estado(tope_ops=1)
        e = {'ops': [{'creada': 10, 'resultado': 'salida', 'pnl_confirmado': True, 'pnl_sol': 0.001}], 'orden': {'id': 'x'}, 'saldo': 0.02}
        with patch.object(P, '_est', return_value=e), patch.object(P, 'cfg', return_value={'por_op_sol': 0.01, 'reserva_sol': 0.005}), \
                patch.object(P, 'poner_cfg') as cfg:
            a = AU.revisar()
        self.assertTrue(a['activo']); cfg.assert_not_called()

    def test_estado_por_defecto_esta_apagado(self):
        a = AU.estado(); self.assertFalse(a['activo']); self.assertEqual(a['modo'], 'aprendizaje')
