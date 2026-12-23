# ruff: noqa: E501  (JavaScript del navegador embebido en texto, como en las demás pruebas *_navegador.py)
"""«Pagos por validar» en columnas, en un navegador de verdad: arrastrar una tarjeta a «Rechazados» o a «Validados» abre
la misma confirmación de los botones, «Volver» la devuelve y nada se registra hasta confirmar; lo resuelto no se
arrastra; la vista se recuerda; en el celular no hay columnas.

``TestCapturasDeColumnas``: solo con ``DCASA_CAPTURAS_DIR`` y Playwright de Node; deja ``pagos_columnas_*.png``. Los
comprobantes son dibujos de prueba (``recibo_de_prueba``), nunca uno de verdad."""
import os
import unittest

from odoo import fields
from odoo.tests import tagged

from .test_comprobante_navegador import MUESTRAS, BandejaCase
from .test_linea_del_pedido_navegador import CapturasMixin
from .test_pago_inicio_navegador import INICIO, LA_TARJETA
from .test_resultados_navegador import con_pantalla

# Arrastrar de verdad (los mismos eventos que manda el ratón): tomar la tarjeta, pasar por la columna y soltar.
ARRASTRAR = """
const columna = (clave) => document.querySelector(`.o_dcasa_pagos_columna[data-columna="${clave}"]`);
const tarjeta = (cliente, clave = 'pendiente') => [...columna(clave).querySelectorAll('.o_dcasa_pago, .o_dcasa_pago_resuelto')].find((f) => f.textContent.includes(cliente));
const tomar = async (cliente) => {
    const datos = new DataTransfer();
    const origen = tarjeta(cliente);
    const sigue = origen.dispatchEvent(new DragEvent('dragstart', { bubbles: true, cancelable: true, dataTransfer: datos }));
    await pausa(150);
    return { datos, origen, sigue };
};
const arrastrar = async (cliente, clave) => {
    const { datos, origen, sigue } = await tomar(cliente);
    if (!sigue) { throw new Error('No dejó tomar la tarjeta de ' + cliente); }
    const puede = !columna(clave).dispatchEvent(new DragEvent('dragover', { bubbles: true, cancelable: true, dataTransfer: datos }));
    await pausa(150);
    if (puede) { columna(clave).dispatchEvent(new DragEvent('drop', { bubbles: true, cancelable: true, dataTransfer: datos })); }
    origen.dispatchEvent(new DragEvent('dragend', { bubbles: true, dataTransfer: datos }));
    await pausa(300);
    return puede;
};
(await esperar(() => document.querySelector('.o_dcasa_pagos_ver_columnas'), 'el interruptor de columnas')).click();
await esperar(() => columna('rechazado'), 'las columnas');
"""


@tagged('post_install', '-at_install')
class TestPagosEnColumnasEnElNavegador(BandejaCase):

    def setUp(self):
        super().setUp()
        self.comprobantes = self.sembrar_bandeja(MUESTRAS[:2])
        self.env['dcasa.za.ajustes'].obtener().write({
            'pagos_inicio_activo': True, 'pagos_diario_yappy_id': self.diario.id,
            'pagos_diario_transferencia_id': self.diario.id})

    def test_arrastrar_es_tocar_el_boton(self):
        with con_pantalla('pagos_columnas_prueba', 1366, 900):
            self.navegar(LA_TARJETA + ARRASTRAR + """
                if (sessionStorage.getItem('dcasa_pagos_vista') !== 'columnas') { throw new Error('No recordó la vista'); }
                if (!tarjeta('Marta Quintero').draggable) { throw new Error('La tarjeta que espera se arrastra'); }

                // Mientras se arrastra, las dos columnas de destino dicen qué pasa al soltar; «Por validar» no recibe.
                const { datos, origen } = await tomar('Marta Quintero');
                if (!document.querySelector('.o_dcasa_pagos_arrastrando') || !visible(columna('validado').querySelector('.o_dcasa_pagos_pista'))) {
                    throw new Error('No marcó dónde se puede soltar');
                }
                if (!columna('pendiente').dispatchEvent(new DragEvent('dragover', { bubbles: true, cancelable: true, dataTransfer: datos }))) {
                    throw new Error('«Por validar» no recibe tarjetas');
                }
                origen.dispatchEvent(new DragEvent('dragend', { bubbles: true, dataTransfer: datos }));
                await pausa(200);

                // A «Rechazados»: pide el motivo, igual que «No entró». «Volver» la devuelve y no cambia nada.
                if (!(await arrastrar('Marta Quintero', 'rechazado'))) { throw new Error('No dejó soltar en Rechazados'); }
                let soltada = await esperar(() => columna('rechazado').querySelector('.o_dcasa_pago_soltada'), 'la tarjeta soltada');
                if (!soltada.querySelector('.o_dcasa_pago_motivos .btn') || !soltada.querySelector('.o_dcasa_pago_otro input')) {
                    throw new Error('Al soltar en Rechazados pide el motivo');
                }
                if (tarjeta('Marta Quintero')) { throw new Error('Mientras se confirma, no está en dos columnas'); }
                aqui('.o_dcasa_pago_soltada .btn', 'Volver').click();
                await esperar(() => tarjeta('Marta Quintero') && !document.querySelector('.o_dcasa_pago_soltada'), 'que vuelva a Por validar');

                // A «Validados»: la misma confirmación de «Sí entró». Al confirmar queda en la columna.
                await arrastrar('Marta Quintero', 'validado');
                soltada = await esperar(() => columna('validado').querySelector('.o_dcasa_pago_soltada'), 'la tarjeta soltada');
                if (!texto(soltada).includes('Se registra el pago completo')) { throw new Error('Falta la confirmación'); }
                soltada.querySelector('.o_dcasa_pago_registrar').click();
                const validada = await esperar(() => !document.querySelector('.o_dcasa_pago_soltada') && tarjeta('Marta Quintero', 'validado'), 'la tarjeta en Validados');
                if (!validada.classList.contains('o_dcasa_pago_resuelto')) { throw new Error('Quedó a medias'); }

                // Lo validado no se arrastra (no hay cómo tomarlo) y la columna lo dice.
                if (validada.draggable) { throw new Error('Un validado no se arrastra'); }
                if (!texto(columna('validado')).includes('deshacer un pago se hace en Odoo')) { throw new Error('Falta decir por qué'); }
                if (tarjeta('Marta Quintero') || !tarjeta('Rogelio Batista')) { throw new Error('Por validar quedó mal'); }

                // Los botones de siempre siguen en cada tarjeta, y la lista también.
                if (!tarjeta('Rogelio Batista').querySelector('.o_dcasa_pago_si')) { throw new Error('Faltan los botones'); }
                document.querySelector('.o_dcasa_pagos_ver_lista').click();
                await esperar(() => document.querySelector('.o_dcasa_pagos ul > li.o_dcasa_pago') && !columna('validado'), 'la lista');
            """, ruta=INICIO)
        marta, rogelio = self.comprobantes['Marta Quintero'], self.comprobantes['Rogelio Batista']
        self.env.invalidate_all()
        self.assertEqual((marta.estado, marta.resuelto_canal, marta.resuelto_por, bool(marta.pago_id)),
                         ('validado', 'inicio', self.caja, True))
        self.assertEqual((rogelio.estado, bool(rogelio.pago_id)), ('pendiente', False))

    def test_lo_que_no_se_contesta_no_se_arrastra(self):
        """Lo que mandó uno mismo y lo que se resuelve en Odoo: ni se toma ni el servidor lo dejaría."""
        marta, rogelio = self.comprobantes['Marta Quintero'], self.comprobantes['Rogelio Batista']
        marta.sudo().enviado_por = self.caja
        rogelio.sudo()._dejar_a_mano('ya hay otro comprobante que puede ser de esta misma transferencia.')
        with con_pantalla('', 1366, 900):
            self.navegar(LA_TARJETA + ARRASTRAR + """
                for (const cliente of ['Marta Quintero', 'Rogelio Batista']) {
                    if (tarjeta(cliente).draggable) { throw new Error('No se arrastra: ' + cliente); }
                    if ((await tomar(cliente)).sigue) { throw new Error('No se toma: ' + cliente); }
                    if (document.querySelector('.o_dcasa_pagos_arrastrando')) { throw new Error('Quedó arrastrando'); }
                }
            """, ruta=INICIO)
        self.env.invalidate_all()
        self.assertEqual((marta.estado, rogelio.estado), ('pendiente', 'pendiente'))

    def test_en_el_celular_la_lista_de_siempre(self):
        with con_pantalla('', 390, 844, movil=True):
            self.navegar(LA_TARJETA + """
                sessionStorage.setItem('dcasa_pagos_vista', 'columnas');
                if (document.querySelector('.o_dcasa_pagos_vista, .o_dcasa_pagos_columnas')) {
                    throw new Error('En el celular no hay columnas');
                }
                if (!fila('Marta Quintero').querySelector('.o_dcasa_pago_si') || fila('Marta Quintero').draggable) {
                    throw new Error('En el celular, los botones de siempre');
                }
            """, ruta=INICIO)


# cliente, celular, producto, cantidad, forma, minutos esperando, estado, propuesta
DE_EJEMPLO = (
    ('Rosa Muestra', '61020011', 'cama', 1, 'yappy', 42, 'pendiente', None),
    ('Elena Ejemplo', '61020012', 'colchon', 1, 'yappy', 12, 'pendiente', None),
    ('Pedro Prueba', '61020013', 'escritorio', 1, 'transferencia', 7, 'pendiente', None),
    ('Ana Demostración', '61020014', 'comedor', 1, 'yappy', 25, 'validado', None),
    ('Luis Ensayo', '61020015', 'sala', 1, 'transferencia', 30, 'rechazado', None),
)


@tagged('post_install', '-at_install')
@unittest.skipUnless(os.environ.get('DCASA_CAPTURAS_DIR'), 'solo para sacar capturas a mano')
class TestCapturasDeColumnas(CapturasMixin, BandejaCase):
    PREFIJO = 'pagos_columnas_'

    def setUp(self):
        super().setUp()
        self.comprobantes = self.sembrar_bandeja(DE_EJEMPLO)
        self.env['dcasa.za.ajustes'].obtener().write({
            'pagos_inicio_activo': True, 'pagos_diario_yappy_id': self.diario.id,
            'pagos_diario_transferencia_id': self.diario.id})
        self.comprobantes['Pedro Prueba'].sudo()._dejar_a_mano(
            'ya hay otro comprobante que puede ser de esta misma transferencia.')
        for cliente in ('Ana Demostración', 'Luis Ensayo'):      # resueltos hoy, hace un momento
            self.comprobantes[cliente].sudo().resuelto_en = fields.Datetime.now()

    def test_capturas(self):
        caja = self.caja.login
        columnas = [['ver', '.o_dcasa_pago'], ['.o_dcasa_pagos_ver_columnas', None], ['ver', '.o_dcasa_pagos_columnas']]
        for tema, luz in (('claro', 'light'), ('oscuro', 'dark')):
            self.capturar(INICIO, f'1366_{tema}', (1366, 1500, False), luz, columnas, caja, '.o_dcasa_pagos')
            self.capturar(INICIO, f'celular_390_{tema}', (390, 1700, True), luz, [['ver', '.o_dcasa_pago']], caja,
                          '.o_dcasa_pagos')
