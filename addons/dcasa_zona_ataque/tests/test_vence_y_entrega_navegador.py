"""El detalle del caso en la pantalla de la Zona (Chromium de verdad) dice cuándo vence la cotización y cómo va la
entrega del último pedido (tanda 4, 2026-12-11): dos filas de texto en la lista de datos que ya existía, sin estilos
nuevos."""
from datetime import timedelta
from unittest.mock import patch

from odoo.tests import tagged

from .test_pantalla_comun import PantallaCase

ENTREGA = {
    'pedido': 'S99999', 'estado': 'en_camino', 'titulo': 'En camino', 'texto': 'Tu pedido ya va hacia tu casa.',
    'fecha': '', 'como_salio': '', 'hay_que_escribir': False,
    'partes': [{'nombre': 'Entrega 1 de 2', 'estado': 'entregada', 'titulo': 'Entregada el 10 dic 2026'},
               {'nombre': 'Entrega 2 de 2', 'estado': 'en_camino', 'titulo': 'En camino'}],
}


@tagged('post_install', '-at_install')
class TestElDetalleDiceCuandoVenceYComoVaLaEntrega(PantallaCase):

    def datos_del_detalle(self):
        return """
            const filas = () => [...document.querySelectorAll('.o_za_detalle .o_za_datos dt')];
            const dato = (titulo) => {
                const dt = filas().find((e) => texto(e) === titulo);
                return dt ? texto(dt.nextElementSibling) : null;
            };
        """

    def test_la_cotizacion_que_vence_y_la_entrega_salen_en_el_detalle(self):
        caso = self.cliente('Vence Pantalla', cotizar=True, persona=self.persona)
        orden = caso.sudo().cotizacion_id or self.env['sale.order'].sudo().search(
            [('partner_id', '=', caso.partner_id.id)], limit=1)
        orden.validity_date = self.env['dcasa.reparto']._hoy() + timedelta(days=1)
        with patch.object(type(self.env['dcasa.za.caso']), '_za_entrega_visible', lambda caso: ENTREGA):
            self.navegador(self.datos_del_detalle() + """
                await esperar(() => tarjetas().length === 1, 'la tarjeta');
                await abrir('Vence Pantalla');
                document.querySelector('.o_za_ficha_datos').click();   // 👤: la ficha del cliente
                await esperar(() => dato('Su cotización'), 'la fila de la cotización');
                if (dato('Su cotización') !== 'Vence mañana') {
                    throw new Error('La cotización dice: ' + dato('Su cotización'));
                }
                const entrega = await esperar(() => dato('Su última entrega'), 'la fila de la entrega');
                const partes = ['En camino', 'pedido S99999', 'Entrega 1 de 2: Entregada el 10 dic 2026',
                    'Entrega 2 de 2: En camino'];
                for (const parte of partes) {
                    if (!entrega.includes(parte)) { throw new Error('Falta «' + parte + '» en: ' + entrega); }
                }
                document.querySelector('.o_za_ficha_historial').open = true;
                if (contraste(document.querySelector('.o_za_datos dd')) < 4.5) { throw new Error('Se lee mal'); }
                sinScrollDeLado('el detalle');
                sinErrores();
            """)

    def test_sin_vencimiento_ni_entrega_las_filas_no_salen(self):
        caso = self.cliente('Sin Prisa Pantalla', cotizar=True, persona=self.persona)
        orden = self.env['sale.order'].sudo().search([('partner_id', '=', caso.partner_id.id)], limit=1)
        orden.validity_date = self.env['dcasa.reparto']._hoy() + timedelta(days=20)
        self.navegador(self.datos_del_detalle() + """
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            await abrir('Sin Prisa Pantalla');
                document.querySelector('.o_za_ficha_datos').click();   // 👤: la ficha del cliente
            await esperar(() => dato('Puntuación en la cola') !== null, 'los datos');
            if (dato('Puntuación en la cola') === null) { throw new Error('No cargó el detalle'); }
            if (dato('Su cotización') !== null) { throw new Error('No debía salir «Su cotización»'); }
            if (dato('Su última entrega') !== null) { throw new Error('No debía salir «Su última entrega»'); }
            sinErrores();
        """)
