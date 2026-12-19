"""El COMMIT real no destruye ningún savepoint de la Zona.

Fuera de pruebas, ``transaccion.confirmar()`` (que llaman ``mensaje._enviar()``, ``enviar_respuesta`` y el primer
mensaje por el QR) es un ``COMMIT`` de verdad, y un COMMIT destruye los savepoints abiertos: al salir de su ``with``
revienta el ``RELEASE``. Dentro de una prueba ``confirmar()`` no hace nada, y por eso las pruebas normales no lo ven.
Aquí se simula con ``commit_de_verdad`` (``test_cierre_comun.py``): lo que MANDA algo por el QR confirma, pero solo con
CERO savepoints abiertos; lo que corre dentro del pago o de un savepoint (el cierre de la venta, los avisos, el
comprobante) no confirma ni deshace nada.
"""
from unittest.mock import patch

from freezegun import freeze_time
from psycopg2.errors import InvalidSavepointSpecification

from odoo.addons.dcasa_conversaciones.models import transaccion
from odoo.tests import tagged

from .common import AHORA
from .test_cierre import CierreDeVentaCase
from .test_cierre_pagos import foto_de_prueba
from .test_comprobante import ComprobanteCase


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElSimuladorDelCommit(CierreDeVentaCase):

    def test_un_commit_con_un_savepoint_abierto_revienta_al_cerrarse_como_en_produccion(self):
        revento = False
        with self.commit_de_verdad() as simulador:
            transaccion.confirmar(self.env)
            try:
                with self.env.cr.savepoint():
                    transaccion.confirmar(self.env)
            except InvalidSavepointSpecification:
                revento = True
            transaccion.deshacer(self.env)
        self.assertTrue(revento, 'el savepoint que vivió un COMMIT no se puede soltar')
        self.assertEqual(simulador.commits, [0, 1])
        self.assertEqual(simulador.rollbacks, [0])

    def test_fuera_del_simulador_confirmar_y_deshacer_no_hacen_nada(self):
        transaccion.confirmar(self.env)
        transaccion.deshacer(self.env)
        with self.env.cr.savepoint():
            transaccion.confirmar(self.env)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestEnviarPorElQrConfirmaSinSavepointsAbiertos(CierreDeVentaCase):
    """Cotización, pago, fotos y factura: el primer mensaje (``_dcasa_iniciar_en_qr``) y los que siguen
    (``_crear_mensaje_de_odoo`` + ``_enviar``) confirman antes de hablar con el Worker, y ahí no hay savepoint."""

    def sin_savepoints(self, simulador, que):
        self.assertTrue(simulador.commits, f'{que}: salió por el QR, así que confirmó (si no, la simulación no muerde)')
        self.assertEqual([n for n in simulador.commits if n], [], f'{que}: confirmó con un savepoint abierto')
        self.assertEqual(simulador.rollbacks, [], f'{que}: no tiene por qué deshacer nada')

    def test_la_cotizacion_el_pago_la_foto_y_la_factura(self):
        self.cama.product_tmpl_id.image_1920 = foto_de_prueba()
        partner, _c, _l, caso = self.caso_de_persona()
        self.completar_datos(partner)   # el enlace de pago pide los datos completos
        orden = self.cotizada(caso)
        antes = len(self.envios())
        with self.commit_de_verdad() as simulador:   # el primer mensaje
            self.assertTrue(self.za.za_enviar_cotizacion(caso.id)['enviado'])
        self.sin_savepoints(simulador, 'za_enviar_cotizacion (primer mensaje)')
        with self.commit_de_verdad() as simulador:   # ya con el chat abierto
            self.assertTrue(self.za.za_enviar_pago(caso.id, orden.id, 'web')['enviado'])
        self.sin_savepoints(simulador, 'za_enviar_pago')
        with self.commit_de_verdad() as simulador:
            self.assertTrue(self.za.za_enviar_foto_catalogo(caso.id, self.cama.product_tmpl_id.id)['enviado'])
        self.sin_savepoints(simulador, 'za_enviar_foto_catalogo')
        self.confirmada(orden)
        factura = self.facturada(orden)
        with self.commit_de_verdad() as simulador:
            self.assertTrue(self.za.za_enviar_factura(caso.id, factura.id)['enviado'])
        self.sin_savepoints(simulador, 'za_enviar_factura')
        self.assertEqual(len(self.envios()) - antes, 4, 'las cuatro cosas salieron por el Worker')

    def test_lo_mismo_con_los_metodos_que_usan_las_herramientas_mcp(self):
        """Los ``_za_*`` de las herramientas MCP (con la acción de Brian) y la factura como PRIMER mensaje."""
        partner, _c, _l, caso = self.caso_de_persona()
        self.completar_datos(partner)   # el enlace de pago pide los datos completos
        orden = self.confirmada(self.cotizada(caso))
        factura = self.facturada(orden)
        Caso = self.env['dcasa.za.caso']
        with self.commit_de_verdad() as simulador:
            resultado = Caso._za_enviar_factura(caso.id, factura.id, None, self.persona)
        self.assertTrue(resultado['enviado'])
        self.sin_savepoints(simulador, '_za_enviar_factura (primer mensaje)')
        with self.commit_de_verdad() as simulador:
            resultado = Caso._za_enviar_pago(caso.id, orden.id, 'web', self.persona)
        self.assertTrue(resultado['enviado'])
        self.sin_savepoints(simulador, '_za_enviar_pago')
        borrador = self.cotizada(caso)   # otra cotización (la anterior ya está confirmada)
        with self.commit_de_verdad() as simulador:
            resultado = Caso._za_enviar_cotizacion(caso.id, borrador.id, None, self.persona)
        self.assertTrue(resultado['enviado'])
        self.sin_savepoints(simulador, '_za_enviar_cotizacion')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElCierreNoConfirmaNiDeshaceNada(CierreDeVentaCase):
    """Lo que corre DENTRO del pago (``cierre_pago`` abre un savepoint) o de un savepoint propio no puede llegar a
    ``confirmar()``, ``deshacer()``, ``commit`` ni ``rollback``: un COMMIT aquí rompería el pago mismo."""

    def nada(self, simulador, que):
        self.assertEqual((simulador.commits, simulador.rollbacks), ([], []), f'{que} confirmó o deshizo algo')

    def test_al_confirmar_caja_el_pago_el_cierre_la_entrega_y_los_avisos_no_confirman_nada(self):
        self.telegram(self.persona, self.vendedora, self.vendedora2, self.caja)
        caso, orden, factura = self.venta_pagada_por_caja(pagar=False)
        envios = len(self.envios())
        with self.commit_de_verdad() as simulador:
            self.cobra_caja(factura)
        self.nada(simulador, 'el cierre de la venta')
        self.assertEqual(self.estado(caso), 'cerrado', 'el cierre sí corrió (la simulación no lo esquivó)')
        self.assertTrue(caso.entrega_id)
        self.assertTrue(orden.dcasa_za_cerrada_en)
        self.assertIn(factura.payment_state, ('paid', 'in_payment'))
        self.assertEqual(len(self.envios()), envios, 'el cierre no le escribe al cliente: eso lo hace la vendedora')

    def test_cerrar_la_venta_a_mano(self):
        partner, _conv, lead, caso = self.caso_de_persona()
        ajena = self.confirmada(self.cotizacion(partner, lead))
        self.cobra_caja_sin_que_la_zona_lo_vea(self.facturada(ajena))
        with self.commit_de_verdad() as simulador:
            resultado = self.za.za_cerrar_venta(caso.id, ajena.id)
        self.nada(simulador, 'za_cerrar_venta')
        self.assertTrue(resultado['cerrado'])

    def test_un_error_del_cierre_con_el_simulador_tampoco_deshace_el_pago(self):
        """Un fallo del cierre corre dentro del savepoint de ``cierre_pago``: se descarta ese savepoint y nada más."""
        caso, _orden, factura = self.venta_pagada_por_caja(pagar=False)
        with self.commit_de_verdad() as simulador, \
                patch.object(type(caso), '_za_elegir_vendedora', side_effect=RuntimeError('sin reparto')), \
                self.assertLogs('odoo.addons.dcasa_zona_ataque.models.cierre_caso', 'ERROR'):
            self.cobra_caja(factura)
        self.nada(simulador, 'el cierre con la entrega rota')
        self.assertIn(factura.payment_state, ('paid', 'in_payment'))
        self.assertEqual(self.estado(caso), 'cerrado')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElComprobanteNoConfirmaNiDeshaceNada(ComprobanteCase):
    """Mandar el comprobante a Caja (el aviso y la tarea corren en savepoints), validarlo (el pago y el cierre) y
    rechazarlo (el aviso a la persona) no confirman ni deshacen nada."""

    def nada(self, simulador, que):
        self.assertEqual((simulador.commits, simulador.rollbacks), ([], []), f'{que} confirmó o deshizo algo')

    def test_mandar_validar_y_rechazar_el_comprobante(self):
        self.telegram(self.persona, self.caja)
        caso, orden, factura, mensaje = self.preparar()
        with self.commit_de_verdad() as simulador:
            validable = self.a_caja(caso, mensaje, orden)
        self.nada(simulador, 'za_enviar_comprobante_a_caja')
        with self.commit_de_verdad() as simulador:
            self.valida_caja(validable)
        self.nada(simulador, 'validar el comprobante (el pago y el cierre de la venta)')
        self.assertEqual(validable.estado, 'validado')
        self.assertEqual(self.estado(caso), 'cerrado')
        # y rechazar, con otra venta
        caso2, orden2, _f2, mensaje2 = self.preparar(celular='61010088', nombre='Otra Marta')
        rechazable = self.a_caja(caso2, mensaje2, orden2)
        with self.commit_de_verdad() as simulador:
            accion = rechazable.with_user(self.caja).action_rechazar()
            self.env['dcasa.za.comprobante.rechazar'].with_user(self.caja).with_context(
                **accion['context']).create({'motivo': 'No es de este pedido'}).action_confirmar()
        self.nada(simulador, 'rechazar el comprobante')
        self.assertEqual(rechazable.estado, 'rechazado')
        self.assertIn(factura.payment_state, ('paid', 'in_payment'))

    def estado(self, caso):
        caso.invalidate_recordset()
        return caso.etapa
