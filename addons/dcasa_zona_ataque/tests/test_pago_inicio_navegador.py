"""«Pagos por validar» del Inicio en un navegador de verdad: los tres botones y lo que se resuelve en Odoo. Con
``ZA_CAPTURAS_DIR`` deja las fotos."""
from odoo.tests import tagged

from .test_comprobante_navegador import MUESTRAS, BandejaCase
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
