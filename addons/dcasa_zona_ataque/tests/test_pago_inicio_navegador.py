"""«Pagos por validar» del Inicio en un navegador de verdad: los tres botones y lo que se resuelve en Odoo. Con
``ZA_CAPTURAS_DIR`` deja las fotos.

``TestCapturasDeCaja``: solo con ``DCASA_CAPTURAS_DIR`` y Playwright de Node; deja ``wa_interno_inicio_*.png`` y
``caja_*.png``."""
import os
import unittest

from odoo.tests import tagged

from .test_comprobante_navegador import MUESTRAS, RUTA, BandejaCase
from .test_linea_del_pedido_navegador import CapturasMixin
from .test_resultados_navegador import con_pantalla

INICIO = '/odoo/action-dcasa_interfaz.action_dcasa_inicio'
LA_TARJETA = """
await esperar(() => document.querySelector('.o_dcasa_pago'), 'los pagos por validar');
const fila = (cliente) => [...document.querySelectorAll('.o_dcasa_pago')].find((f) => f.textContent.includes(cliente));
document.querySelector('.o_dcasa_pagos').scrollIntoView();
await pausa(300);
"""


@tagged('post_install', '-at_install')
class TestPagosPorValidarEnElNavegador(BandejaCase):

    def setUp(self):
        super().setUp()
        self.comprobantes = self.sembrar_bandeja(MUESTRAS[:2])
        self.env['dcasa.za.ajustes'].obtener().write({
            'pagos_inicio_activo': True, 'pagos_diario_yappy_id': self.diario.id,
            'pagos_diario_transferencia_id': self.diario.id})

    def test_entro_otro_monto_lo_deja_para_odoo(self):
        with con_pantalla('pagos_inicio_celular', 390, 844, movil=True):
            self.navegar(LA_TARJETA + """
                for (const boton of fila('Rogelio Batista').querySelectorAll('.o_dcasa_pago_acciones .btn')) {
                    const caja = boton.getBoundingClientRect();
                    if (caja.height < 44 || caja.right > window.innerWidth) {
                        throw new Error('No cabe: ' + boton.textContent);
                    }
                }
                fila('Marta Quintero').querySelector('.o_dcasa_pago_otro_monto').click();
                (await esperar(() => document.querySelector('.o_dcasa_pago_dejar'), 'la explicación')).click();
                await esperar(() => fila('Marta Quintero').textContent.includes('Se resuelve en Odoo'), 'el motivo');
                if (fila('Marta Quintero').querySelector('.o_dcasa_pago_si, .o_dcasa_pago_no')) {
                    throw new Error('Ya no se contesta con un toque');
                }
                if (!fila('Marta Quintero').querySelector('.o_dcasa_pago_abrir')) { throw new Error('Falta «Abrir»'); }
                if (!fila('Rogelio Batista').querySelector('.o_dcasa_pago_si')) {
                    throw new Error('El otro sigue igual');
                }
            """, ruta=INICIO)
        marta = self.comprobantes['Marta Quintero']
        marta.invalidate_recordset()
        self.assertEqual((marta.estado, marta.a_mano, bool(marta.pago_id)), ('pendiente', True, False))
        with con_pantalla('pago_a_mano_en_odoo', 1366, 860):
            self.navegar("""
                await esperar(() => document.querySelector('button[name=action_ya_registrado]'), 'el botón');
                if (!document.body.textContent.includes('Revísalo antes de registrar')) {
                    throw new Error('Falta el motivo');
                }
            """, ruta=f'/odoo/zona-comprobantes/{marta.id}')


# cliente, celular, producto, cantidad, forma, minutos esperando, estado, propuesta
DE_EJEMPLO = (
    ('Rosa Muestra', '61020011', 'cama', 1, 'yappy', 42, 'pendiente', None),
    ('Elena Ejemplo', '61020012', 'colchon', 1, 'yappy', 12, 'pendiente', None),
    ('Pedro Prueba', '61020013', 'escritorio', 1, 'transferencia', 7, 'pendiente', None),
)


@tagged('post_install', '-at_install')
@unittest.skipUnless(os.environ.get('DCASA_CAPTURAS_DIR'), 'solo para sacar capturas a mano')
class TestCapturasDeCaja(CapturasMixin, BandejaCase):

    def setUp(self):
        super().setUp()
        self.comprobantes = self.sembrar_bandeja(DE_EJEMPLO)
        self.env['dcasa.za.ajustes'].obtener().write({
            'pagos_inicio_activo': True, 'pagos_diario_yappy_id': self.diario.id,
            'pagos_diario_transferencia_id': self.diario.id})
        self.comprobantes['Elena Ejemplo'].sudo().desde = 'conversaciones'
        self.pedro = self.comprobantes['Pedro Prueba']
        self.pedro.sudo()._dejar_a_mano(
            'ya hay otro comprobante que puede ser de esta misma transferencia.')

    def test_capturas(self):
        caja = self.caja.login
        no = [['ver', '.o_dcasa_pago'], ['.o_dcasa_pago .o_dcasa_pago_no', None], ['ver', '.o_dcasa_pago_respuesta']]
        for tema, luz in (('claro', 'light'), ('oscuro', 'dark')):
            for nombre, vista in (('escritorio', (1280, 1500, False)), ('telefono', (390, 1700, True))):
                for que, pasos in (('', [['ver', '.o_dcasa_pago']]), ('no_entro_', no)):
                    self.capturar(INICIO, f'wa_interno_inicio_{que}{nombre}_{tema}', vista, luz, pasos, caja,
                                  '.o_dcasa_pagos')
        self.capturar(f'{RUTA}/{self.pedro.id}', 'caja_ya_registrado_claro', (1440, 1100, False), 'light',
                      [['ver', 'button[name=action_ya_registrado]']], caja)
        self.capturar(RUTA, 'caja_origen_claro', (1440, 1450, False), 'light', [['ver', '.o_za_cmp_desde']], caja)
