"""Mandar por el QR la cotización, las fotos, cómo pagar y la factura: con TODOS los frenos (botón rojo, candado de
turno, «No contactar», QR caído, «volvió por el oficial», la guardia de salida que falla cerrado y el doble clic)."""
import base64
import io
from unittest.mock import patch

from freezegun import freeze_time
from PIL import Image

from odoo.addons.dcasa_sofia.tests.test_sofia_qr import SALUD_QR_CAIDO
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from ..models.cierre_api import FORMAS_DE_PAGO
from .common import AHORA
from .test_cierre_comun import CierreCase


def foto_de_prueba():
    imagen = io.BytesIO()
    Image.new('RGB', (40, 30), (200, 20, 20)).save(imagen, 'PNG')
    return base64.b64encode(imagen.getvalue())


class PagosCase(CierreCase):

    def ultimo_envio(self):
        return self.envios()[-1]

    def la_guardia_dice(self, texto=None, ok=True, causa=None):
        """Cambia lo que contesta la guardia de salida: ``texto`` (lo que deja salir) o un «no se pudo revisar»."""
        def guardia(original, canal='whatsapp_qr', precios_ok=None, **kw):
            if not ok:
                return {'ok': False, 'texto': '', 'quitado': [], 'avisos': [], 'causa': causa or 'no_se_pudo_revisar'}
            return {'ok': True, 'texto': texto if texto is not None else original, 'quitado': [], 'avisos': [],
                    'causa': None}
        self.guardia.side_effect = guardia


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestEnviarCotizacion(PagosCase):

    def test_manda_la_cotizacion_en_pdf_por_el_qr_y_la_marca_como_de_la_zona(self):
        partner, conv, lead, caso = self.caso_de_persona()
        orden = self.cotizada(caso)
        resultado = self.za.za_enviar_cotizacion(caso.id)
        self.assertEqual((resultado['enviado'], resultado['ya_estaba']), (True, False))
        envio = self.ultimo_envio()
        self.assertEqual(envio['canal'], 'whatsapp_qr')
        self.assertEqual([a['tipo'] for a in envio['adjuntos']], ['documento'])
        self.assertIn(f'cotización {orden.name}', envio['texto'])
        self.assertIn('Los precios son más ITBMS', envio['texto'])
        self.assertIn("Soy Hillary de D'CASA", envio['texto'], 'el primero se presenta con la vendedora original')
        self.assertNotIn('BAJA', envio['texto'], 'el primero ya no lleva la frase de baja')
        self.assertEqual((orden.state, orden.dcasa_za_caso_id), ('sent', caso))
        self.assertEqual(resultado['orden']['numero'], orden.name)
        caso.invalidate_recordset()
        self.assertEqual((caso.etapa, bool(caso.contactado_en)), ('cotizado', True))
        self.assertTrue(self.eventos(caso, 'primer_mensaje'))
        self.assertTrue(orden.message_ids.filtered(lambda m: 'Enviada en PDF por la Zona' in (m.body or '')))
        mensaje = caso.conversacion_id.mensaje_ids.filtered(lambda m: m.tipo == 'mensaje')
        self.assertEqual(mensaje.adjunto_ids.mapped('mimetype'), ['application/pdf'])

    def test_la_guardia_deja_decir_los_montos_de_la_venta_de_la_zona(self):
        _p, _c, _l, caso = self.caso_de_persona()
        orden = self.cotizada(caso)
        self.za.za_enviar_cotizacion(caso.id)
        montos = self.guardia.call_args.kwargs['precios_ok']
        self.assertIn(f'${orden.amount_total:,.2f}', montos)
        self.assertEqual(self.guardia.call_args.kwargs['autor'], 'persona')
        self.assertTrue(self.guardia.call_args.kwargs['zona']['activo'])

    def test_con_una_cotizacion_de_la_vendedora_manda_la_que_se_diga_y_la_hace_de_la_zona(self):
        partner, _conv, lead, caso = self.caso_de_persona()
        ajena = self.cotizacion(partner, lead)
        self.za.za_enviar_cotizacion(caso.id, ajena.id, 'Mira, esta es la que armó Hillary')
        self.assertEqual(ajena.dcasa_za_caso_id, caso)
        self.assertEqual(ajena.state, 'sent')
        # Es el primer mensaje por el QR: el texto propio también sale con el saludo y la firma (2026-12-19).
        self.assertEqual(self.ultimo_envio()['texto'].split('\n\n')[0],
                         "¡Hola Marta! Soy Hillary de D'CASA. Mira, esta es la que armó Hillary")

    def test_sin_cotizacion_o_sin_nada_que_cobrar_lo_dice(self):
        _p, _c, _l, caso = self.caso_de_persona()
        with self.assertRaisesRegex(UserError, 'no tiene una cotización abierta'):
            self.za.za_enviar_cotizacion(caso.id)
        vacia = self.env['sale.order'].create({'partner_id': caso.partner_id.id, 'dcasa_za_caso_id': caso.id})
        with self.assertRaisesRegex(UserError, 'no tiene nada que cobrar'):
            self.za.za_enviar_cotizacion(caso.id, vacia.id)
        self.assertFalse(self.envios())

    def test_no_manda_la_cotizacion_de_otro_cliente_ni_una_confirmada(self):
        _p, _c, _l, caso = self.caso_de_persona()
        otro, _c2, otro_lead = self.cliente('Otro Cliente', '61010003')[:3]
        ajena = self.cotizacion(otro, otro_lead)
        with self.assertRaisesRegex(UserError, 'no es de'):
            self.za.za_enviar_cotizacion(caso.id, ajena.id)
        confirmada = self.confirmada(self.cotizada(caso))
        with self.assertRaisesRegex(UserError, 'ya no se puede'):
            self.za.za_enviar_cotizacion(caso.id, confirmada.id)
        self.assertFalse(self.envios())

    def test_un_doble_clic_no_la_manda_dos_veces(self):
        _p, _c, _l, caso = self.caso_de_persona()
        self.cotizada(caso)
        self.za.za_enviar_cotizacion(caso.id)
        enviados = len(self.envios())
        repetido = self.za.za_enviar_cotizacion(caso.id)
        self.assertTrue(repetido['ya_estaba'])
        self.assertEqual(len(self.envios()), enviados)

    def test_la_segunda_vez_ya_no_se_presenta_ni_lleva_baja(self):
        _p, _c, _l, caso = self.caso_de_persona()
        self.cotizada(caso)
        self.za.za_enviar_cotizacion(caso.id)
        self.za.za_enviar_cotizacion(caso.id, texto='Te la mando otra vez con el cambio')
        envio = self.ultimo_envio()
        self.assertNotIn('Soy Hillary', envio['texto'])
        self.assertNotIn('BAJA', envio['texto'])
        self.assertEqual(self.env['dcasa.primer.contacto'].search_count([('partner_id', '=', caso.partner_id.id)]), 1)

    def test_el_boton_rojo_corta_el_envio(self):
        _p, _c, _l, caso = self.caso_de_persona()
        self.cotizada(caso)
        self.za.za_pausar()
        with self.assertRaisesRegex(UserError, 'pausada'):
            self.za.za_enviar_cotizacion(caso.id)
        self.assertFalse(self.envios())

    def test_si_la_guardia_de_salida_falla_no_sale_nada_y_la_cotizacion_sigue_en_borrador(self):
        _p, _c, _l, caso = self.caso_de_persona()
        orden = self.cotizada(caso)
        self.la_guardia_dice(ok=False)
        with self.assertRaisesRegex(UserError, 'guardia de salida'):
            self.za.za_enviar_cotizacion(caso.id)
        self.assertFalse(self.envios())
        self.assertEqual(orden.state, 'draft', 'no se marca enviada algo que no salió')
        self.assertFalse(caso.conversacion_id)

    def test_si_la_guardia_contesta_algo_que_no_se_entiende_tampoco_sale(self):
        _p, _c, _l, caso = self.caso_de_persona()
        self.cotizada(caso)
        for respuesta in (None, 'ok', {'ok': True, 'texto': '   '}, {'ok': False, 'texto': 'hola'}, {}):
            self.guardia.side_effect = lambda *a, _r=respuesta, **k: _r
            with self.assertRaises(UserError, msg=repr(respuesta)):
                self.za.za_enviar_cotizacion(caso.id)
        self.assertFalse(self.envios())

    def test_quien_pidio_que_no_le_escriban_no_recibe_nada(self):
        partner, _c, _l, caso = self.caso_de_persona()
        self.cotizada(caso)
        partner.dcasa_no_contactar = True
        with self.assertRaisesRegex(UserError, 'no le escribamos'):
            self.za.za_enviar_cotizacion(caso.id)
        self.assertFalse(self.envios())

    def test_con_el_qr_caido_no_sale(self):
        _p, _c, _l, caso = self.caso_de_persona()
        self.cotizada(caso)
        self.salud.return_value = SALUD_QR_CAIDO
        with self.assertRaises(UserError):
            self.za.za_enviar_cotizacion(caso.id)
        self.assertFalse(self.envios())

    def test_si_volvio_por_el_oficial_la_cotizacion_sale_por_ahi(self):
        """2026-12-17: con la ventana de 24 horas abierta, el material de cierre sale por el oficial (con el permiso de
        la Zona y la guardia de salida), no por el QR."""
        partner, conv, _l, caso = self.caso_de_persona()
        self.cotizada(caso)
        self.za.za_enviar_cotizacion(caso.id)
        self.del_cliente(conv, 'Hola, estoy por aquí otra vez', minutos=5)
        self.env.invalidate_all()
        enviados = len(self.envios())
        resultado = self.za.za_enviar_cotizacion(caso.id, texto='Otro mensaje distinto')
        self.assertEqual(resultado['conversacion_id'], conv.id)
        self.assertEqual(len(self.envios()), enviados + 1)
        self.assertEqual(self.envios()[-1]['canal'], 'whatsapp_cloud')
        mensaje = self.env['dcasa.mensaje'].sudo().browse(resultado['mensaje']['id'])
        self.assertTrue(mensaje.adjunto_ids, 'con su PDF')
        self.assertTrue(mensaje.dcasa_za_oculto, 'ventas no lo ve')

    def test_el_candado_de_turno_y_el_pdf_que_no_se_puede_armar(self):
        _p, _c, _l, caso = self.caso_de_persona()
        orden = self.cotizada(caso)
        self.za.za_tomar(caso.id)
        with self.assertRaisesRegex(UserError, 'Lo atiende'):
            self.Caso.with_user(self.persona2).za_enviar_cotizacion(caso.id)
        with patch('odoo.addons.base.models.ir_actions_report.IrActionsReport._render_qweb_pdf',
                   side_effect=RuntimeError('wkhtmltopdf no está')), \
                self.assertLogs('odoo.addons.dcasa_conversaciones.models.herramientas_juan_cotizacion', 'ERROR'), \
                self.assertRaisesRegex(UserError, 'No pude armar el PDF'):
            self.za.za_enviar_cotizacion(caso.id)
        self.assertFalse(self.envios())
        self.assertEqual(orden.state, 'draft')

    def test_quien_puede_mandarla(self):
        for usuario in (self.agente, self.gerente):
            _p, _c, _l, caso = self.caso_de_persona(f'Cliente {usuario.login}', f'6101{usuario.id % 10000:04d}')
            self.cotizada(caso, usuario=usuario)
            resultado = self.por_el_mcp(usuario).za_enviar_cotizacion(caso.id)
            self.assertTrue(resultado['enviado'], usuario.name)
        _p, _c, _l, caso = self.caso_de_persona('Cliente Cerrado', '61019999')
        for usuario in (self.vendedora, self.caja, self.interno, self.portal):
            with self.assertRaises(AccessError, msg=usuario.name):
                self.Caso.with_user(usuario).za_enviar_cotizacion(caso.id)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestEnviarPago(PagosCase):

    def preparar(self, confirmada=False):
        partner, conv, lead, caso = self.caso_de_persona()
        self.completar_datos(partner)   # el enlace de pago solo sale con los datos completos (2026-12-19)
        orden = self.cotizada(caso)
        if confirmada:
            self.confirmada(orden)
        return partner, caso, orden

    def test_cada_forma_valida_y_las_que_no_existen(self):
        _p, caso, orden = self.preparar()
        for como in ('', 'efectivo', None, 5, 'YAPPY', 'TRANSFERENCIA'):
            with self.assertRaisesRegex(UserError, 'formas de pago'):
                self.za.za_enviar_pago(caso.id, orden.id, como)
        self.assertFalse(self.envios())

    def test_por_el_sitio_web_manda_el_enlace_del_pedido(self):
        _p, caso, orden = self.preparar()
        resultado = self.za.za_enviar_pago(caso.id, orden.id, 'web')
        self.assertEqual(resultado['como'], 'web')
        texto = self.ultimo_envio()['texto']
        self.assertIn(orden.name, texto)
        self.assertIn(f'/my/orders/{orden.id}?access_token=', texto)
        self.assertEqual(orden.dcasa_za_caso_id, caso, 'el pago queda como pago de la Zona')
        self.assertTrue(self.eventos(caso, 'nota').filtered(lambda e: e.datos and e.datos.get('como') == 'web'))

    def test_la_tarjeta_y_yappy_solo_si_estan_habilitados(self):
        _p, caso, orden = self.preparar()
        for como in ('tarjeta', 'yappy'):
            with self.assertRaisesRegex(UserError, 'no está habilitado'):
                self.za.za_enviar_pago(caso.id, orden.id, como)
        self.assertFalse(self.envios())
        proveedor = self.env['payment.provider'].search([], limit=1)
        with patch.object(type(self.Caso), '_za_proveedor_en_linea', return_value=proveedor):
            self.za.za_enviar_pago(caso.id, orden.id, 'tarjeta')
            self.assertIn('pagar con tarjeta', self.ultimo_envio()['texto'])
            self.za.za_enviar_pago(caso.id, orden.id, 'yappy')
            self.assertIn('pagar con Yappy', self.ultimo_envio()['texto'])
            self.assertIn('/my/orders/', self.ultimo_envio()['texto'])

    def test_un_proveedor_solo_se_ofrece_si_esta_listo_y_no_es_solo_para_el_equipo(self):
        Proveedor = type(self.env['payment.provider'])
        self.env['payment.provider'].search([('code', '=', 'custom')], limit=1).state = 'enabled'
        with patch.object(Proveedor, '_dcasa_custom_ofrecible', create=True, return_value=True), \
                patch.object(Proveedor, '_dcasa_custom_solo_para_el_equipo', create=True, return_value=False):
            self.assertTrue(self.Caso._za_proveedor_en_linea('custom'))
        with patch.object(Proveedor, '_dcasa_custom_ofrecible', create=True, return_value=True), \
                patch.object(Proveedor, '_dcasa_custom_solo_para_el_equipo', create=True, return_value=True):
            self.assertFalse(self.Caso._za_proveedor_en_linea('custom'), 'solo para el equipo: al cliente no')
        with patch.object(Proveedor, '_dcasa_custom_ofrecible', create=True, return_value=False):
            self.assertFalse(self.Caso._za_proveedor_en_linea('custom'))
        self.assertFalse(self.Caso._za_proveedor_en_linea('proveedor_que_no_existe'))

    def test_la_transferencia_ya_no_se_ofrece_aunque_la_empresa_tenga_su_cuenta(self):
        """D'CASA ya no recibe transferencias (2026-12-09): se rechaza con su motivo, no sale nada al cliente, no se
        anota nada en el libro y la cuenta de la empresa no aparece en ningún lado."""
        _p, caso, orden = self.preparar()
        banco = self.env['res.bank'].create({'name': 'Banco de Prueba'})
        self.env['res.partner.bank'].create({
            'acc_number': '04-0202-998877', 'partner_id': self.empresa.partner_id.id, 'bank_id': banco.id,
            'acc_holder_name': 'Muebles de Prueba S.A.'})
        notas_antes = len(self.eventos(caso, 'nota'))
        venta_antes = (orden.state, orden.dcasa_za_caso_id, orden.write_date)
        with self.assertRaisesRegex(UserError, "D'CASA ya no recibe transferencias: usa el sitio web, tarjeta, Yappy o "
                                               'abonos.'):
            self.za.za_enviar_pago(caso.id, orden.id, 'transferencia')
        self.assertFalse(self.envios())
        self.assertEqual(len(self.eventos(caso, 'nota')), notas_antes, 'nada en el libro de la Zona')
        orden.invalidate_recordset()
        self.assertEqual((orden.state, orden.dcasa_za_caso_id, orden.write_date), venta_antes, 'la venta no se toca')
        self.assertNotIn('transferencia', FORMAS_DE_PAGO)
        # Ni por la puerta de adentro: el texto de pago no cae en otra forma (p. ej. el abono) por descarte.
        with self.assertRaisesRegex(UserError, 'formas de pago'):
            self.Caso._za_texto_de_pago(orden, 'transferencia')

    def test_tarjeta_y_yappy_apagados_ya_no_mandan_a_transferir(self):
        _p, caso, orden = self.preparar()
        for como in ('tarjeta', 'yappy'):
            with self.assertRaises(UserError) as error:
                self.za.za_enviar_pago(caso.id, orden.id, como)
            # Ya no manda a «los abonos» (2026-12-20): el enlace cobra el total con lo que esté encendido.
            self.assertIn('usa «Enlace de pago»', str(error.exception), como)
            self.assertNotIn('abono', str(error.exception).lower(), como)
            self.assertNotIn('transferencia', str(error.exception).lower(), como)

    def test_si_la_guardia_le_quita_la_cuenta_o_el_enlace_no_se_manda_a_medias(self):
        _p, caso, orden = self.preparar()
        self.la_guardia_dice(texto='Puedes pagar aquí, mándame el comprobante.')
        with self.assertRaisesRegex(UserError, 'no se envió nada'):
            self.za.za_enviar_pago(caso.id, orden.id, 'web')
        self.assertFalse(self.envios())

    def test_abono_dice_la_regla_del_primer_abono_con_el_numero_del_pedido(self):
        _p, caso, orden = self.preparar()
        self.za.za_enviar_pago(caso.id, orden.id, 'abono')
        minimo = f'${orden.currency_id.round(orden.amount_total * 0.5):,.2f}'
        texto = self.ultimo_envio()['texto']
        self.assertIn('al menos la mitad', texto)
        self.assertIn(minimo, texto)
        self.assertIn(minimo, self.guardia.call_args.kwargs['precios_ok'], 'la guardia sabe que esa cifra es de Odoo')
        self.assertIn('comprobante', texto)

    def test_tambien_con_la_venta_ya_confirmada_y_nunca_con_una_ajena_o_vacia(self):
        _p, caso, orden = self.preparar(confirmada=True)
        self.za.za_enviar_pago(caso.id, orden.id, 'web')
        self.assertTrue(self.ultimo_envio())
        otro, _c2, otro_lead = self.cliente('Cliente Ajeno', '61010004')[:3]
        ajena = self.cotizacion(otro, otro_lead)
        with self.assertRaisesRegex(UserError, 'no es de'):
            self.za.za_enviar_pago(caso.id, ajena.id, 'web')
        vacia = self.env['sale.order'].create({'partner_id': caso.partner_id.id})
        with self.assertRaisesRegex(UserError, 'nada que cobrar'):
            self.za.za_enviar_pago(caso.id, vacia.id, 'web')
        cancelada = self.cotizada(self.caso_de_persona('Cancelada', '61010005')[3])
        cancelada.action_cancel()
        with self.assertRaises(UserError):
            self.za.za_enviar_pago(caso.id, cancelada.id, 'web')

    def test_los_frenos_y_un_doble_clic(self):
        _p, caso, orden = self.preparar()
        self.za.za_enviar_pago(caso.id, orden.id, 'web')
        enviados = len(self.envios())
        self.assertTrue(self.za.za_enviar_pago(caso.id, orden.id, 'web')['ya_estaba'])
        self.assertEqual(len(self.envios()), enviados)
        self.za.za_pausar()
        with self.assertRaisesRegex(UserError, 'pausada'):
            self.za.za_enviar_pago(caso.id, orden.id, 'abono')

    def test_un_agente_no_escribe_por_la_api_directa_solo_por_sus_herramientas(self):
        """Revisión de permisos (2026-12-07): mandar el pago, la factura, la cotización, las fotos, cotizar, quitar una
        línea, la ráfaga, proponer un comprobante y cerrar la venta ESCRIBEN: un agente de IA que llama la API directa
        (sin pasar por una herramienta del MCP, que deja su acción en el libro) no puede; y con los agentes pausados,
        tampoco por el MCP."""
        _p, caso, orden = self.preparar()
        self.soltar(caso)
        antes = len(self.envios())
        directo = self.Caso.with_user(self.agente)
        llamadas = (
            lambda c: c.za_enviar_pago(caso.id, orden.id, 'web'),
            lambda c: c.za_enviar_cotizacion(caso.id, orden.id),
            lambda c: c.za_cotizar(caso.id, self.lineas(self.cama)),
            lambda c: c.za_cerrar_venta(caso.id, orden.id),
            lambda c: c.za_rafaga_enviar(caso.id, 'Hola', 'medio'),
        )
        for llamar in llamadas:
            with self.assertRaisesRegex(AccessError, 'por el MCP'), self.env.cr.savepoint():
                llamar(directo)
        self.assertEqual(len(self.envios()), antes, 'no salió nada')
        self.env['brian.agentes'].with_user(self.gerente).poner_pausa(True)
        with self.assertRaisesRegex(AccessError, 'pausados'):
            self.por_el_mcp(self.agente).za_enviar_pago(caso.id, orden.id, 'web')
        # Sus consultas siguen aunque estén pausados
        self.assertTrue(self.Caso.with_user(self.agente).za_tarjeta(caso.id))
        self.env['brian.agentes'].with_user(self.gerente).poner_pausa(False)
        self.assertTrue(self.por_el_mcp(self.agente).za_enviar_pago(caso.id, orden.id, 'web')['enviado'])

    def test_quien_puede_mandarlo(self):
        _p, caso, orden = self.preparar()
        self.soltar(caso)
        self.por_el_mcp(self.agente).za_enviar_pago(caso.id, orden.id, 'web')
        for usuario in (self.vendedora, self.caja, self.interno):
            with self.assertRaises(AccessError, msg=usuario.name):
                self.Caso.with_user(usuario).za_enviar_pago(caso.id, orden.id, 'web')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestEnviarFactura(PagosCase):

    def preparar(self):
        partner, conv, lead, caso = self.caso_de_persona()
        orden = self.confirmada(self.cotizada(caso))
        return partner, caso, orden, self.facturada(orden)

    def test_manda_la_factura_publicada_en_pdf_por_el_qr(self):
        _p, caso, _orden, factura = self.preparar()
        resultado = self.za.za_enviar_factura(caso.id, factura.id)
        self.assertEqual((resultado['enviado'], resultado['factura']['numero']), (True, factura.name))
        envio = self.ultimo_envio()
        self.assertEqual([a['tipo'] for a in envio['adjuntos']], ['documento'])
        self.assertIn(factura.name, envio['texto'])
        self.assertEqual(self.env['dcasa.primer.contacto'].search([('partner_id', '=', caso.partner_id.id)]).motivo,
                         'factura')
        self.assertTrue(factura.message_ids.filtered(lambda m: 'WhatsApp de seguimiento' in (m.body or '')))
        self.assertTrue(self.eventos(caso, 'nota'))
        caso.invalidate_recordset()
        self.assertFalse(caso.contactado_en, 'una factura no es el primer mensaje de seguimiento de la Zona')

    def test_con_texto_propio_y_con_el_chat_ya_abierto(self):
        _p, caso, orden, factura = self.preparar()
        self.za.za_enviar(caso.id, "Buenos días, soy Hillary de D'CASA. ¿Pudiste ver la cama?")
        self.za.za_enviar_factura(caso.id, factura.id, texto='Aquí va tu factura, gracias por tu compra')
        self.assertTrue(self.ultimo_envio()['texto'].startswith('Aquí va tu factura'))

    def test_solo_facturas_publicadas_de_ese_cliente(self):
        partner, caso, _orden, factura = self.preparar()
        otro, _c, otro_lead = self.cliente('Otro Facturado', '61010006')[:3]
        ajena = self.facturada(self.confirmada(self.cotizacion(otro, otro_lead)))
        borrador = self.facturada(self.confirmada(self.cotizada(caso)), publicar=False)
        for factura_id, error in ((ajena.id, 'no es de'), (borrador.id, 'ya publicada'), (999999999, 'ya no existe')):
            with self.assertRaisesRegex(UserError, error):
                self.za.za_enviar_factura(caso.id, factura_id)
        with self.assertRaises(UserError):
            self.za.za_enviar_factura(caso.id, True)
        with self.assertRaises(UserError):
            self.za.za_enviar_factura(caso.id, factura.id, texto=5)
        self.assertFalse(self.envios())

    def test_el_boton_rojo_y_la_guardia_tambien_frenan_la_factura(self):
        _p, caso, _orden, factura = self.preparar()
        self.la_guardia_dice(ok=False)
        with self.assertRaisesRegex(UserError, 'guardia de salida'):
            self.za.za_enviar_factura(caso.id, factura.id)
        self.la_guardia_dice()
        self.za.za_pausar()
        with self.assertRaisesRegex(UserError, 'pausada'):
            self.za.za_enviar_factura(caso.id, factura.id)
        self.assertFalse(self.envios())

    def test_quien_puede_mandarla(self):
        _p, caso, _orden, factura = self.preparar()
        for usuario in (self.vendedora, self.caja):
            with self.assertRaises(AccessError, msg=usuario.name):
                self.Caso.with_user(usuario).za_enviar_factura(caso.id, factura.id)
        self.soltar(caso)
        self.assertTrue(self.Caso.with_user(self.gerente).za_enviar_factura(caso.id, factura.id)['enviado'])


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestEnviarFoto(PagosCase):

    def test_manda_la_foto_del_producto_publicado_con_su_pie(self):
        self.cama.product_tmpl_id.image_1920 = foto_de_prueba()
        _p, _c, _l, caso = self.caso_de_persona()
        resultado = self.za.za_enviar_foto_catalogo(caso.id, self.cama.product_tmpl_id.id)
        self.assertTrue(resultado['enviado'])
        envio = self.ultimo_envio()
        self.assertEqual([a['tipo'] for a in envio['adjuntos']], ['imagen'])
        self.assertIn('$300.00 + ITBMS', envio['texto'], 'el pie dice el precio «+ ITBMS»')
        self.assertIn('Cama Cierre de Prueba', envio['texto'])

    def test_valida_el_producto_y_las_fotos(self):
        _p, _c, _l, caso = self.caso_de_persona()
        self.cama.product_tmpl_id.image_1920 = foto_de_prueba()
        for producto in (0, True, 'x', 99999999):
            with self.assertRaises(UserError, msg=repr(producto)):
                self.za.za_enviar_foto_catalogo(caso.id, producto)
        for fotos in ('principal', [1], list('abcdef'), ['galeria-9999999']):
            with self.assertRaises(UserError, msg=repr(fotos)):
                self.za.za_enviar_foto_catalogo(caso.id, self.cama.product_tmpl_id.id, fotos)
        self.cama.product_tmpl_id.is_published = False
        with self.assertRaisesRegex(UserError, 'ya no está publicado'):
            self.za.za_enviar_foto_catalogo(caso.id, self.cama.product_tmpl_id.id)
        self.assertFalse(self.envios())

    def test_quien_puede_mandarla(self):
        _p, _c, _l, caso = self.caso_de_persona()
        with self.assertRaises(AccessError):
            self.Caso.with_user(self.vendedora).za_enviar_foto_catalogo(caso.id, 1)
