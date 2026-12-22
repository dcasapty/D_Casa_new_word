"""Las funciones de la pantalla de la Zona en un navegador de verdad (Chromium), con la API y el Worker de Juan FALSO.

* Cerrar venta: buscar con el precio «+ ITBMS» y las existencias reales, agregar, cambiar la cantidad, quitar, el descuento
  solo con tope (y el error del servidor), el envío, mandar la cotización, cómo pagar y la factura por el QR, el
  comprobante a Caja (y su estado, sin imagen) y «Cerrar venta a mano» solo con el pago ya confirmado.
* Nuevo cliente: la ventana corta y los errores del servidor.
* Sugerir: tres versiones que rellenan la caja, el error claro (nada inventado) y no pisar lo que ya se escribió.
* Ráfaga y Lote de hoy: lo del servidor tal cual (apagada, el tope por hora, la confirmación en pantalla, el resultado).
* Resultados de la persona: sus cifras, sin nada de las vendedoras, y la comisión sin configurar sin un 0 engañoso.
"""
import re
from unittest.mock import patch

from odoo import api, fields
from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.addons.dcasa_envios.tests.common import importar
from odoo.tests import new_test_user, tagged

from .test_comprobante import jpeg_de_prueba
from .test_pantalla_comun import CUERPO_SUGERIR, GERENTE, PantallaCase

RENDER = 'odoo.addons.base.models.ir_actions_report.IrActionsReport._render_qweb_pdf'
PDF = (b'%PDF-1.4 documento de prueba', 'pdf')

# Ayudas del navegador para las funciones (se suman a las de ``test_pantalla_comun``).
FUNCIONES = """
const clic = async (selector, texto) => {
    // (un botón apagado, p. ej. mientras el servidor trabaja, no se toca: se espera a que se prenda)
    const el = await esperar(() => { const e = aqui(selector, texto); return e && !e.disabled && e; }, 'el botón ' + selector + (texto ? ' «' + texto + '»' : ''));
    el.click();
    await pausa(120);
};
const rpcs = [];
const fetchOriginal = window.fetch.bind(window);
window.fetch = (url, opciones) => { rpcs.push([String(url), opciones && opciones.body ? String(opciones.body) : '']); return fetchOriginal(url, opciones); };
const llamadasA = (metodo) => rpcs.filter(([url]) => url.includes('/' + metodo));
const abrirCierre = async (nombre, casoId) => {
    if (casoId) {   // un caso que ya se cerró no está en la cola: se abre por su id
        await esperar(() => za() && !za().cargando, 'la pantalla lista');
        za().abrir(casoId);
        await esperar(() => texto(document.querySelector('.o_za_detalle h2')).includes(nombre) && document.querySelector('.o_za_chat') && !document.querySelector('.o_za_detalle .o_za_esqueleto'), 'el detalle de ' + nombre);
    } else {
        await abrir(nombre);
    }
    await clic('.o_za_funcion_caso[data-funcion=cerrar_venta]');
    await esperar(() => document.querySelector('.o_za_cv'), 'el panel de cerrar venta');
};
const poner = async (el, valor, evento = 'input') => {
    el.focus();
    el.value = valor;
    el.dispatchEvent(new Event(evento, { bubbles: true }));
    await pausa(80);
};
const buscarProducto = async (palabra) => {
    await poner(document.querySelector('.o_za_cv_busqueda_texto'), palabra);
    return esperar(() => aqui('.o_za_cv_producto', palabra), 'el producto «' + palabra + '»');
};
const cargando = () => document.querySelector('.o_za_cv .fa-spin');
"""


class FuncionesCase(PantallaCase):
    """Productos con existencias, Caja, Gerencia y lo necesario para cobrar (como ``CierreCase``, pero con navegador)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.empresa = cls.env.ref('base.main_company')
        cls.itbms = cls.empresa.account_sale_tax_id
        ubicacion = cls.env['stock.warehouse'].search([('company_id', '=', cls.empresa.id)], limit=1).lot_stock_id

        def producto(codigo, nombre, precio, existencias=None):
            variante = cls.env['product.product'].create({
                'name': nombre, 'default_code': codigo, 'type': 'consu', 'is_storable': existencias is not None,
                'list_price': precio, 'taxes_id': [(6, 0, cls.itbms.ids)], 'invoice_policy': 'order',
                'sale_ok': True, 'is_published': True})
            if existencias:
                cls.env['stock.quant'].with_context(inventory_mode=True).create({
                    'product_id': variante.id, 'location_id': ubicacion.id,
                    'inventory_quantity': existencias})._apply_inventory()
            return variante

        cls.cama = producto('ZU-CAMA', 'CAMA UI DE PRUEBA', 300.0, existencias=5)
        cls.colchon = producto('ZU-COL', 'COLCHON UI DE PRUEBA', 200.0, existencias=2)
        cls.agotado = producto('ZU-AGO', 'MESA UI AGOTADA', 80.0, existencias=0)
        cls.libre = producto('ZU-SIN', 'LAMPARA UI SIN CONTROL', 50.0)
        cls.producto.invoice_policy = 'order'
        cls.caja = new_test_user(cls.env, login='za_ui_caja', name='Caja Prueba',
                                 groups='base.group_user,dcasa_base.group_caja')
        cls.gerencia = new_test_user(cls.env, login='za_ui_gerencia', name='Gerencia Prueba',
                                     groups='base.group_user,dcasa_base.group_gerencia')
        cls.diario = cls.env['account.journal'].search([('type', 'in', ('bank', 'cash'))], limit=1)
        cls.za_ajustes = cls.env['dcasa.za.ajustes'].obtener()

    def setUp(self):
        super().setUp()
        # «Lote» solo sale con el envío masivo encendido (apagado de fábrica, decisión del dueño 2026-12-18).
        self.env['ir.config_parameter'].sudo().set_param('dcasa_zona_ataque.envio_masivo_encendido', '1')
        parche = patch(RENDER, return_value=PDF)   # el PDF se simula: no hace falta wkhtmltopdf
        parche.start()
        self.addCleanup(parche.stop)
        # El cupo de envíos por hora es un contador global: cada prueba empieza con la hora limpia (se deshace al terminar).
        self.env.cr.execute('DELETE FROM dcasa_za_cupo')
        self.env['dcasa.za.cupo'].invalidate_model()
        # El envío masivo solo sale en horario laboral: con el reloj de verdad una corrida de noche programaría todo.
        # Se abre todo el día, todos los días, para que la prueba no dependa de la hora en que se corre.
        self.env['dcasa.juan.ajustes'].obtener().sudo().write({
            'horario_inicio': 0.0, 'horario_fin': 23.98, 'dia_domingo': True, 'dia_lunes': True, 'dia_martes': True,
            'dia_miercoles': True, 'dia_jueves': True, 'dia_viernes': True, 'dia_sabado': True})

    def con_tope(self, porcentaje):
        self.za_ajustes.descuento_max_pct = porcentaje

    def caso_con_chat(self, nombre, **kw):
        """Un cliente de la persona con el chat del QR ya abierto (ella le escribió primero)."""
        caso = self.cliente(nombre, persona=self.persona, **kw)
        self.la_zona_escribe(caso)
        return caso

    def orden_de(self, caso):
        return self.env['sale.order'].sudo().search([('dcasa_za_caso_id', '=', caso.id)], order='id desc', limit=1)

    def cotizada(self, caso, *productos):
        """La cotización de la Zona; retira en la tienda si hay ese método (como ``CierreCase.cotizada``): sin decir
        cómo se entrega no va el comprobante a Caja ni sale el enlace de pago (2026-12-18 y 2026-12-19)."""
        datos = self.Caso.with_user(self.persona).za_cotizar(
            caso.id, [{'producto_id': p.id, 'cantidad': 1} for p in (productos or (self.cama,))])
        orden = self.env['sale.order'].browse(datos['id'])
        retiro = self.Caso._za_metodo_retiro()
        if retiro:
            orden.sudo().carrier_id = retiro
        return orden

    def confirmada_y_facturada(self, orden):
        orden.sudo().action_confirm()
        factura = orden.sudo()._create_invoices()
        factura.action_post()
        return factura

    def cobra_caja(self, factura):
        asistente = self.env['account.payment.register'].with_user(self.caja).with_context(
            active_model='account.move', active_ids=factura.ids).create({
                'amount': factura.amount_residual, 'journal_id': self.diario.id, 'payment_date': self.hoy_de_panama()})
        return asistente._create_payments()

    def hoy_de_panama(self):
        """El día de hoy en Panamá (Caja anota los cobros con ese día; el reloj del servidor es UTC)."""
        horario = self.env['dcasa.juan.ajustes'].obtener().horario()
        return H.a_local(fields.Datetime.now(), horario).date()

    def con_tarifa_aprobada(self):
        importar(self.env, self.gerencia)
        self.env['dcasa.envio.tarifa'].search([], limit=1).with_user(self.gerencia).action_aprobar()

    def con_cuenta_bancaria(self):
        self.env['res.partner.bank'].create({'acc_number': '0000-PRUEBA', 'partner_id': self.empresa.partner_id.id})

    def del_cliente_con_comprobante(self, caso, texto='Ya pagué, te mando el comprobante'):
        adjunto = self.env['ir.attachment'].create({'name': 'comprobante.jpg', 'raw': jpeg_de_prueba(), 'mimetype': 'image/jpeg'})
        return self.Mensaje.create({
            'conversacion_id': caso.conversacion_id.id, 'id_mensaje': f'wamid.ui.{adjunto.id}', 'direccion': 'entrante',
            'autor': 'cliente', 'tipo': 'mensaje', 'texto': texto, 'estado_envio': 'recibido',
            'ts': fields.Datetime.now(), 'adjunto_ids': [(6, 0, adjunto.ids)]})

    def valida_caja(self, comprobante):
        accion = comprobante.with_user(self.caja).action_validar()
        self.env['dcasa.za.comprobante.validar'].with_user(self.caja).with_context(**accion['context']).create({
            'diario_id': self.diario.id}).action_confirmar()

    def js(self, codigo, **kw):
        self.navegador(FUNCIONES + codigo, **kw)


@tagged('post_install', '-at_install')
class TestCerrarVentaEnElNavegador(FuncionesCase):

    def test_busca_agrega_cambia_la_cantidad_y_quita_con_el_precio_del_catalogo_y_sin_descuento_si_no_hay_tope(self):
        caso = self.caso_con_chat('Rosa Cierra')
        self.js("""
            await abrirCierre('Rosa Cierra');
            // Al lado del chat, y diciendo claro que solo Caja valida
            const lado = document.querySelector('.o_za_lado').getBoundingClientRect();
            const chat = document.querySelector('.o_za_detalle_cuerpo').getBoundingClientRect();
            if (lado.left < chat.right - 1) { throw new Error('El panel debía quedar al lado del chat'); }
            if (!texto(document.querySelector('.o_za_cv_regla')).includes('solo Caja')) { throw new Error('Falta decir que solo Caja valida'); }
            if (aqui('.o_za_cv button', 'Validar') || aqui('.o_za_cv button', 'Confirmar el pago')) { throw new Error('La persona no valida pagos'); }
            // Buscar: precio «+ ITBMS» y existencias reales
            const fila = await buscarProducto('CAMA UI');
            if (!texto(fila.querySelector('.o_za_cv_precio')).includes('$300.00 + ITBMS')) { throw new Error('Precio: ' + texto(fila)); }
            if (!texto(fila.querySelector('.o_za_cv_stock')).includes('5 libres')) { throw new Error('Existencias: ' + texto(fila)); }
            const agotado = await buscarProducto('MESA UI');
            if (!texto(agotado.querySelector('.o_za_cv_stock')).includes('Agotado')) { throw new Error('Agotado: ' + texto(agotado)); }
            const libre = await buscarProducto('LAMPARA UI');
            if (!texto(libre.querySelector('.o_za_cv_stock')).includes('Sin control de inventario')) { throw new Error('Sin control: ' + texto(libre)); }
            // Sin tope no se ofrece el campo de descuento, ni al buscar ni en la línea
            if (document.querySelector('.o_za_cv_descuento_nuevo')) { throw new Error('Sin tope no debe haber campo de descuento'); }
            if (!texto(document.querySelector('.o_za_cv_sin_descuento')).includes('no autorizó')) { throw new Error('Falta decir que no hay descuento'); }
            // Agregar
            (await buscarProducto('CAMA UI')).querySelector('.o_za_cv_agregar_boton').click();
            await esperar(() => document.querySelector('.o_za_cv_linea[data-linea]') && !cargando(), 'la línea de la cotización');
            if (document.querySelector('.o_za_cv_descuento_linea')) { throw new Error('Sin tope no debe haber campo de descuento'); }
            const linea = document.querySelector('.o_za_cv_linea[data-linea]');
            if (!texto(linea).includes('CAMA UI DE PRUEBA') || !texto(linea.querySelector('.o_za_cv_subtotal')).includes('$300.00')) { throw new Error('Línea: ' + texto(linea)); }
            // Cambiar la cantidad: el servidor rehace la cuenta
            await poner(linea.querySelector('.o_za_cv_cantidad_linea'), '3', 'change');
            await esperar(() => texto(document.querySelector('.o_za_cv_subtotal')).includes('$900.00') && !cargando(), 'la cuenta con 3');
            if (!texto(document.querySelector('.o_za_cv_total')).includes('Total con ITBMS')) { throw new Error('Falta el total con ITBMS'); }
            // Nunca viaja un precio escrito en pantalla
            for (const [, cuerpo] of llamadasA('za_cotizar')) {
                if (/price|precio|importe/.test(cuerpo)) { throw new Error('Salió un precio en za_cotizar: ' + cuerpo); }
            }
            // Quitar
            await clic('.o_za_cv_quitar');
            await esperar(() => !document.querySelector('.o_za_cv_linea[data-linea]') && document.querySelector('.o_za_cv_vacia'), 'que quede vacía');
            sinErrores();
        """, timeout=240)
        orden = self.orden_de(caso)
        self.assertTrue(orden)
        self.assertFalse(orden.order_line)

    def test_el_descuento_se_ofrece_solo_con_tope_y_el_error_del_servidor_se_muestra_en_espanol(self):
        caso = self.caso_con_chat('Dora Descuento')
        self.con_tope(10)
        self.js("""
            await abrirCierre('Dora Descuento');
            const fila = await buscarProducto('CAMA UI');
            const descuento = fila.querySelector('.o_za_cv_descuento_nuevo');
            if (!descuento) { throw new Error('Con tope debía haber un campo de descuento'); }
            if (descuento.max !== '10') { throw new Error('El campo debía limitarse al tope: ' + descuento.max); }
            // Más del tope: el servidor lo rechaza y la pantalla muestra su texto
            await poner(descuento, '15');
            fila.querySelector('.o_za_cv_agregar_boton').click();
            await esperar(() => document.querySelector('.o_za_cv_error'), 'el error del tope');
            if (!texto(document.querySelector('.o_za_cv_error')).includes('descuento máximo de la Zona es 10 %')) { throw new Error('Error: ' + texto(document.querySelector('.o_za_cv_error'))); }
            if (document.querySelector('.o_za_cv_linea[data-linea]')) { throw new Error('No debía agregarse con un descuento fuera del tope'); }
            // Dentro del tope: queda en la línea
            await poner(descuento, '5');
            fila.querySelector('.o_za_cv_agregar_boton').click();
            await esperar(() => document.querySelector('.o_za_cv_linea[data-linea]') && !cargando(), 'la línea con descuento');
            const enLinea = document.querySelector('.o_za_cv_descuento_linea');
            if (!enLinea || enLinea.value !== '5') { throw new Error('El descuento debía verse en la línea: ' + (enLinea && enLinea.value)); }
            if (document.querySelector('.o_za_cv_error')) { throw new Error('El error viejo debía irse al agregar bien'); }
            // Cambiarlo a más del tope en la línea: error y la línea sigue igual
            await poner(enLinea, '12', 'change');
            await esperar(() => document.querySelector('.o_za_cv_error'), 'el error del tope en la línea');
            sinErrores();
        """, timeout=240)
        orden = self.orden_de(caso)
        self.assertEqual(orden.order_line.mapped('discount'), [5.0])

    def test_el_envio_dice_lo_que_falta_y_cotiza_cuando_el_lugar_esta_claro(self):
        caso = self.caso_con_chat('Eva Envio')
        self.cotizada(caso)
        self.js("""
            await abrirCierre('Eva Envio');
            await esperar(() => document.querySelector('.o_za_cv_linea[data-linea]'), 'la cotización ya armada (viene de la ficha)');
            // Sin tarifa aprobada por Gerencia: se dice y la cotización queda igual
            await poner(document.querySelector('.o_za_cv_lugar'), 'Costa Inventada');
            await clic('.o_za_cv_cotizar_envio');
            await esperar(() => document.querySelector('.o_za_cv_envio_resultado'), 'lo que dice el servidor del envío');
            if (!texto(document.querySelector('.o_za_cv_envio_resultado')).includes('no está aprobada por Gerencia')) { throw new Error('Envío: ' + texto(document.querySelector('.o_za_cv_envio_resultado'))); }
            if (!document.querySelector('.o_za_cv_envio_resultado').classList.contains('o_falta')) { throw new Error('Debía verse como algo que falta'); }
        """, timeout=240)
        self.con_tarifa_aprobada()
        self.js("""
            await abrirCierre('Eva Envio');
            // Un lugar que no está en la tabla: el servidor lo dice y ofrece parecidos
            await poner(document.querySelector('.o_za_cv_lugar'), 'Atlantida Perdida');
            await clic('.o_za_cv_cotizar_envio');
            await esperar(() => document.querySelector('.o_za_cv_envio_resultado.o_falta'), 'que no encuentre el lugar');
            // Varios lugares con ese nombre: se elige uno con un toque
            await poner(document.querySelector('.o_za_cv_lugar'), 'ensayo');
            await clic('.o_za_cv_cotizar_envio');
            await esperar(() => document.querySelectorAll('.o_za_cv_opcion').length > 1, 'las opciones de lugar');
            // Un lugar claro: el envío se suma a la cotización con su precio
            await poner(document.querySelector('.o_za_cv_lugar'), 'Costa Inventada');
            await clic('.o_za_cv_cotizar_envio');
            await esperar(() => document.querySelector('.o_za_cv_envio_resultado.o_agregado'), 'el envío agregado');
            await esperar(() => document.querySelector('.o_za_cv_envio_linea'), 'la línea del envío');
            // Quitar el envío
            await clic('.o_za_cv_quitar_envio');
            await esperar(() => !document.querySelector('.o_za_cv_envio_linea'), 'que se quite el envío');
            sinErrores();
        """, timeout=240)

    def test_manda_la_cotizacion_como_pagar_y_la_factura_por_el_qr_y_dice_claro_lo_que_no_esta_habilitado(self):
        caso = self.caso_con_chat('Gina Manda')
        # Con sus datos completos: el enlace de pago solo sale así (2026-12-19).
        caso.partner_id.sudo().write({'vat': '8-111-2222', 'street': 'Calle 1, Barriada El Prado',
                                      'street2': 'Casa 3', 'city': 'La Chorrera'})
        orden = self.cotizada(caso)
        self.con_cuenta_bancaria()
        self.js("""
            await abrirCierre('Gina Manda');
            await esperar(() => document.querySelector('.o_za_cv_linea[data-linea]'), 'la cotización ya armada');
            // La cotización por el QR: el mensaje queda en el chat
            await clic('.o_za_cv_mandar_cotizacion');
            await esperar(() => document.querySelector('.o_za_cv_exito') && !cargando(), 'el aviso de que salió');
            await esperar(() => aqui('.o_za_msg', 'Aquí tienes tu cotización'), 'la cotización en el chat');
            // Las formas de pago: sitio, tarjeta, Yappy y abonos. Transferencia ya no (D'CASA ya no la recibe), aunque
            // la empresa tenga su cuenta cargada.
            const formas = [...document.querySelectorAll('.o_za_cv_pago')].map((b) => b.dataset.forma).join();
            if (formas !== 'web,tarjeta,yappy,abono') { throw new Error('Las formas de pago: ' + formas); }
            if (aqui('.o_za_cv_pagos button', 'Transferencia')) { throw new Error('No debía haber botón de Transferencia'); }
            // Pagar en el sitio sale; tarjeta y Yappy no están habilitados todavía: el error claro
            await clic('.o_za_cv_pago[data-forma=web]');
            await esperar(() => aqui('.o_za_msg', 'pagarlo directo en nuestro sitio'), 'el enlace de pago en el chat');
            await clic('.o_za_cv_pago[data-forma=tarjeta]');
            await esperar(() => document.querySelector('.o_za_cv_pago[data-forma=tarjeta]').disabled, 'que la tarjeta se apague');
            // (el botón también se apaga mientras el servidor contesta: el motivo sale después)
            const motivo = texto(await esperar(() => document.querySelector('.o_za_cv_no_disponibles'), 'el motivo'));
            if (!motivo.includes('no está habilitado todavía')) { throw new Error('Falta el motivo: ' + motivo); }
            if (/transferencia/i.test(motivo)) { throw new Error('El motivo ya no manda a transferir: ' + motivo); }
            if (document.querySelector('.o_za_cv_pago[data-forma=web]').disabled) { throw new Error('Una forma que sí sale no se apaga'); }
            sinErrores();
        """, timeout=240)
        envios = [e['texto'] for e in self.envios_al_worker()]
        self.assertTrue(any('cotización' in t for t in envios), envios)
        self.assertFalse(any('0000-PRUEBA' in t or 'transferencia' in t.lower() for t in envios),
                         'ningún dato de transferencia sale al cliente')
        orden.invalidate_recordset()
        self.assertEqual(orden.state, 'sent')
        factura = self.confirmada_y_facturada(orden)
        self.js("""
            await abrirCierre('Gina Manda');
            // La factura publicada se manda con un toque
            await clic('.o_za_cv_factura');
            await esperar(() => aqui('.o_za_msg', 'actura'), 'la factura en el chat');
            sinErrores();
        """, timeout=240)
        self.assertTrue(any(factura.name in e['texto'] or 'actura' in e['texto'] for e in self.envios_al_worker()))

    def test_una_zona_sin_tarifa_avisa_en_la_pantalla_antes_de_decir_como_pagar(self):
        caso = self.caso_con_chat('Gina Sin Tarifa')
        caso.partner_id.sudo().write({'vat': '8-111-2222', 'street': 'Calle 1, Barriada El Prado',
                                      'street2': 'Casa 3', 'city': 'La Chorrera'})
        self.cotizada(caso)
        reglas = type(self.env['dcasa.enlace.pago'])
        with patch.object(reglas, '_aviso_sin_tarifa', lambda self_, orden: 'Este envío se cotiza aparte.'):
            self.js("""
                await abrirCierre('Gina Sin Tarifa');
                await clic('.o_za_cv_pago[data-forma=web]');
                const aviso = await esperar(() => document.querySelector('.o_za_cv_sin_tarifa'), 'el aviso');
                if (!texto(aviso).includes('se cotiza aparte')) { throw new Error('Aviso: ' + texto(aviso)); }
                if (document.querySelector('.o_za_cv_exito')) { throw new Error('No debía decir que salió'); }
                await clic('.o_za_cv_no_mandar');
                if (document.querySelector('.o_za_cv_sin_tarifa')) { throw new Error('No se fue el aviso'); }
                sinErrores();
            """, timeout=240)
            self.assertFalse([e for e in self.envios_al_worker() if 'pagarlo directo' in e['texto']], 'no salió nada')
            self.js("""
                await abrirCierre('Gina Sin Tarifa');
                await clic('.o_za_cv_pago[data-forma=web]');
                await clic('.o_za_cv_mandar_asi');
                await esperar(() => aqui('.o_za_msg', 'pagarlo directo en nuestro sitio'), 'ya leído, sí sale');
                sinErrores();
            """, timeout=240)

    def test_el_comprobante_se_manda_a_caja_con_el_pedido_y_su_estado_se_ve_sin_la_imagen(self):
        caso = self.caso_con_chat('Hilda Comprobante')
        orden = self.confirmada_y_facturada_de(caso)
        mensaje = self.del_cliente_con_comprobante(caso)
        self.js("""
            await abrirCierre('Hilda Comprobante');
            // El mensaje con la foto trae su botón; la imagen no se repite en ningún otro lado
            const boton = await esperar(() => document.querySelector('.o_za_mandar_comprobante'), 'el botón de mandar a Caja');
            if (!texto(boton).includes('Mandar a Caja')) { throw new Error('Botón: ' + texto(boton)); }
            boton.click();
            const formulario = await esperar(() => document.querySelector('.o_za_comprobante_caja'), 'el recuadro para mandar a Caja');
            if (formulario.querySelector('.o_za_comprobante_orden') || !/S\\d+/.test(texto(formulario))) { throw new Error('Con un solo pedido se dice cuál, sin elegir: ' + texto(formulario)); }
            if (document.querySelector('.o_za_mandar_comprobante')) { throw new Error('El botón no se repite con el recuadro abierto'); }
            formulario.querySelector('.o_dcf_forma[data-forma=transferencia]').click();
            await clic('.o_za_comprobante_mandar');
            await esperar(() => !document.querySelector('.o_za_comprobante_caja'), 'que se cierre el recuadro');
            const estado = await esperar(() => document.querySelector('.o_za_msg_comprobante .o_za_comprobante_estado'), 'el estado del comprobante');
            if (!texto(estado).includes('Por validar') || !texto(estado).includes('lo valida Caja, no tú')) { throw new Error('Estado: ' + texto(estado)); }
            if (document.querySelector('.o_za_mandar_comprobante')) { throw new Error('Ya no debía ofrecerse mandarlo otra vez'); }
            // En el panel también, sin imagen
            const enPanel = await esperar(() => document.querySelector('.o_za_cv_comprobante'), 'el comprobante en el panel');
            if (!texto(enPanel).includes('Por validar') || enPanel.querySelector('img')) { throw new Error('Panel: ' + texto(enPanel)); }
            // La franja del pedido (rediseño de Hillary): el pago por validar y bodega esperando
            const linea = await esperar(() => document.querySelector('.o_dce'), 'la línea del pedido');
            if (!texto(linea).startsWith('Pedido S')) { throw new Error('Línea: ' + texto(linea)); }
            linea.querySelector('.o_dce_pasos').click();
            const franja = await esperar(() => document.querySelector('.o_dce_panel .o_za_franja'), 'el detalle del pedido');
            if (franja.querySelector('.o_za_paso_pago').dataset.estado !== 'por_validar' || !texto(franja).includes('Por validar')) { throw new Error('Pago: ' + texto(franja)); }
            if (franja.querySelector('.o_za_paso_bodega').dataset.estado !== 'espera' || franja.querySelector('.o_za_avisar_bodega')) { throw new Error('Bodega espera el pago: ' + texto(franja)); }
            sinErrores();
        """, timeout=240)
        comprobante = self.env['dcasa.za.comprobante'].sudo().search([('caso_id', '=', caso.id)])
        self.assertEqual((comprobante.estado, comprobante.orden_id, comprobante.mensaje_id, comprobante.forma),
                         ('pendiente', orden, mensaje, 'transferencia'))
        self.valida_caja(comprobante)
        self.js("""
            await abrirCierre('Hilda Comprobante', CASO);
            const estado = await esperar(() => document.querySelector('.o_za_msg_comprobante .o_za_comprobante_estado'), 'el estado');
            if (!texto(estado).includes('Validado')) { throw new Error('Debía decir Validado: ' + texto(estado)); }
            // La venta ya pasó a ventas: el panel lo dice y no deja mandar el comprobante otra vez
            if (document.querySelector('.o_za_mandar_comprobante')) { throw new Error('Un comprobante validado no se manda otra vez'); }
            // La franja: pagado por Caja y bodega avisada sola (o por avisar, si la venta no tiene salida que alistar)
            await clic('.o_dce_pasos');
            const franja = await esperar(() => document.querySelector('.o_za_franja .o_za_paso_pago[data-estado=pagado]') && document.querySelector('.o_za_franja'), 'el pago en la franja');
            if (!texto(franja.querySelector('.o_za_paso_pago')).includes('Pagado')) { throw new Error('Pago: ' + texto(franja)); }
            if (franja.querySelector('.o_za_paso_bodega').dataset.estado === 'espera') { throw new Error('Bodega ya no espera: ' + texto(franja)); }
            const avisar = franja.querySelector('.o_za_avisar_bodega');
            if (avisar) {
                avisar.click();
                await esperar(() => document.querySelector('.o_za_franja_avisada'), 'que diga que bodega tiene la nota');
            }
            sinErrores();
        """.replace('CASO', str(caso.id)), timeout=240)

    def confirmada_y_facturada_de(self, caso):
        orden = self.cotizada(caso)
        self.confirmada_y_facturada(orden)
        return orden

    def test_con_varios_pedidos_se_elige_a_cual_va_el_comprobante(self):
        caso = self.caso_con_chat('Ines Dos Pedidos')
        primera = self.cotizada(caso)
        primera.sudo().action_confirm()
        self.env['sale.order'].sudo().create({
            'partner_id': caso.partner_id.id, 'dcasa_za_caso_id': caso.id,
            'order_line': [(0, 0, {'product_id': self.colchon.id, 'product_uom_qty': 1})]})
        self.del_cliente_con_comprobante(caso)
        self.js("""
            await abrir('Ines Dos Pedidos');
            await clic('.o_za_mandar_comprobante');
            const select = await esperar(() => document.querySelector('.o_za_comprobante_orden'), 'el selector de pedido');
            if (select.options.length !== 2) { throw new Error('Con dos pedidos se elige: ' + select.options.length); }
            sinErrores();
        """, timeout=240)

    def test_sin_pago_no_hay_cerrar_a_mano_y_con_el_pago_de_caja_se_cierra_sola(self):
        partner, _conv, lead = self.cliente_con_lead('Julia A Mano')
        caso = self.Caso.search([('partner_id', '=', partner.id)])
        self.la_zona_escribe(caso)
        ajena = self.env['sale.order'].sudo().search([('partner_id', '=', partner.id)], limit=1)
        ajena.action_confirm()
        factura = ajena._create_invoices()
        factura.action_post()
        self.js("""
            await abrirCierre('Julia A Mano');
            await esperar(() => document.querySelector('.o_za_cv_pago_caja'), 'la sección de pago');
            if (document.querySelector('.o_za_cv_cerrar_mano')) { throw new Error('Sin pago confirmado no hay cerrar a mano'); }
            sinErrores();
        """, timeout=240)
        # Desde el 2026-12-18 (#170) el pago de Caja cierra solo la venta de un cliente con caso abierto: ya no hace falta
        # «Cerrar a mano». La ficha (se abre por su id: el caso ya no está en la cola) no lo ofrece y la franja dice «Pagado».
        self.cobra_caja(factura)
        self.js("""
            await abrirCierre('Julia A Mano', CASO);
            await esperar(() => document.querySelector('.o_za_cv_pago_caja'), 'la sección de pago');
            if (document.querySelector('.o_za_cv_cerrar_mano')) { throw new Error('Ya cerrada por el pago: no hay cerrar a mano'); }
            await clic('.o_dce_pasos');
            await esperar(() => document.querySelector('.o_za_franja .o_za_paso_pago[data-estado=pagado]'), 'el pago en la franja');
            sinErrores();
        """.replace('CASO', str(caso.id)), timeout=240)
        ajena.invalidate_recordset()
        self.assertTrue(ajena.dcasa_za_cerrada_en)

    def cliente_con_lead(self, nombre):
        """Un cliente de la persona con una cotización de una vendedora (no de la Zona), como en ``cliente(cotizar=True)``."""
        caso = self.cliente(nombre, persona=self.persona, cotizar=True)
        return caso.partner_id, caso.conversacion_oficial_id, caso.lead_id


@tagged('post_install', '-at_install')
class TestNuevoClienteEnElNavegador(FuncionesCase):

    def test_la_ventana_corta_registra_al_cliente_lo_abre_y_muestra_los_errores_del_servidor(self):
        existente = self.cliente('Ya Esta En Cola', persona=self.persona2)
        no_contactar = self.cliente('No Escribirle', persona=self.persona, no_contactar=True)
        self.cliente('Para Que Haya Cola', persona=self.persona)
        celular_existente = existente.partner_id.phone
        self.js("""
            await esperar(() => tarjetas().length >= 1, 'la cola');
            await atajo('nuevo_cliente');
            await clic('.o_za_atajo[data-funcion=nuevo_cliente]');
            const panel = await esperar(() => document.querySelector('.o_za_panel_modal'), 'la ventana corta');
            const r = panel.getBoundingClientRect();
            if (r.width > 520 || r.height > window.innerHeight - 20) { throw new Error('Debía ser una ventana corta: ' + r.width + 'x' + r.height); }
            if (!document.querySelector('.o_za_velo')) { throw new Error('Falta el fondo de la ventana'); }
            if (document.activeElement !== document.querySelector('.o_za_nc_celular')) { throw new Error('El foco debía estar en el celular'); }
            // Sin celular no se puede registrar
            if (!document.querySelector('.o_za_nc_registrar').disabled) { throw new Error('Sin celular el botón debía estar apagado'); }
            // Uno que ya está en la cola de otra persona: el error del servidor, en español
            await poner(document.querySelector('.o_za_nc_celular'), '__EXISTENTE__');
            await clic('.o_za_nc_registrar');
            const error = await esperar(() => document.querySelector('.o_za_nc_error'), 'el error de que ya está en la cola');
            if (!texto(error).includes('ya está en la cola de la Zona')) { throw new Error('Error: ' + texto(error)); }
            // Uno que pidió que no le escribamos
            await poner(document.querySelector('.o_za_nc_celular'), '__NO_CONTACTAR__');
            await clic('.o_za_nc_registrar');
            await esperar(() => texto(document.querySelector('.o_za_nc_error')).includes('pidió que no le escribamos'), 'el error de No contactar');
            // El celular de alguien que no existe: queda registrado y se abre su caso
            await poner(document.querySelector('.o_za_nc_celular'), '6000-1234');
            await poner(document.querySelector('.o_za_nc_nombre'), 'Rosa Pinilla');
            await poner(document.querySelector('.o_za_nc_nota'), 'La conocí en la feria');
            await clic('.o_za_nc_registrar');
            await esperar(() => !document.querySelector('.o_za_panel_modal'), 'que se cierre la ventana');
            await esperar(() => texto(document.querySelector('.o_za_detalle h2')).includes('Rosa Pinilla'), 'el caso abierto de Rosa');
            sinErrores();
        """.replace('__EXISTENTE__', celular_existente).replace('__NO_CONTACTAR__', no_contactar.partner_id.phone),
               timeout=240)
        nuevo = self.Caso.sudo().search([('partner_id.name', '=', 'Rosa Pinilla')])
        self.assertEqual((nuevo.origen, nuevo.persona_id), ('propio', self.persona))
        self.assertTrue(nuevo.partner_id.dcasa_za_cliente_propio)

    def test_un_empleado_no_se_registra_y_el_error_se_ve(self):
        empleado = self.env['res.users'].sudo().browse(self.vendedora.id)
        empleado.partner_id.phone = '+507 6055-0001'
        self.cliente('Para Que Haya Cola 2', persona=self.persona)
        self.js("""
            await esperar(() => tarjetas().length >= 1, 'la cola');
            await atajo('nuevo_cliente');
            await clic('.o_za_atajo[data-funcion=nuevo_cliente]');
            await esperar(() => document.querySelector('.o_za_nc_celular'), 'el celular');
            await poner(document.querySelector('.o_za_nc_celular'), '6055-0001');
            await clic('.o_za_nc_registrar');
            const error = await esperar(() => document.querySelector('.o_za_nc_error'), 'el error');
            if (!texto(error).includes('alguien del equipo')) { throw new Error('Error: ' + texto(error)); }
            sinErrores();
        """, timeout=240)


@tagged('post_install', '-at_install')
class TestSugerirEnElNavegador(FuncionesCase):

    def test_tres_versiones_rellenan_la_caja_y_no_pisan_lo_que_ya_se_escribio(self):
        caso = self.caso_con_chat('Karen Sugiere')
        self.el_cliente_contesta(caso, 'Hola! Sí me interesa la cama', minutos=2)
        self.js("""
            await abrir('Karen Sugiere');
            await clic('.o_za_funcion_caja_boton[data-funcion=tres_versiones]');
            await esperar(() => document.querySelectorAll('.o_za_version').length === 3, 'las tres versiones');
            const nombres = [...document.querySelectorAll('.o_za_version_nombre')].map(texto).join(',');
            if (nombres !== 'Suave,Medio,Directo') { throw new Error('Las tres, en orden: ' + nombres); }
            const caja = document.querySelector('#o_za_texto');
            // Cada versión rellena la caja (editable) y no se envía nada
            await clic('.o_za_version[data-tono=medio]');
            if (!caja.value.includes('Con gusto te ayudo a cerrarla')) { throw new Error('La caja: ' + caja.value); }
            if (caja.disabled) { throw new Error('La caja debía poder editarse'); }
            if (!document.querySelector('.o_za_version[data-tono=medio].o_activa')) { throw new Error('Falta marcar la elegida'); }
            await clic('.o_za_version[data-tono=directo]');
            if (!caja.value.includes('Te la separo hoy')) { throw new Error('La caja (directo): ' + caja.value); }
            // La persona la edita y luego pide otra versión: se le pregunta antes de pisar lo suyo
            await poner(caja, caja.value + ' Y mañana te llamo.');
            await clic('.o_za_version[data-tono=suave]');
            await esperar(() => document.querySelector('.o_za_confirmar_aqui'), 'la pregunta de si se cambia');
            if (!caja.value.includes('mañana te llamo')) { throw new Error('No debía pisarse sin preguntar'); }
            await clic('.o_za_no_reemplazar');
            if (!caja.value.includes('mañana te llamo')) { throw new Error('Con «No» se queda lo suyo'); }
            await clic('.o_za_version[data-tono=suave]');
            await clic('.o_za_reemplazar');
            if (!caja.value.includes('sin apuro')) { throw new Error('Con «Sí» se cambia: ' + caja.value); }
            sinErrores();
        """, timeout=240)
        self.assertEqual(len(self.envios_al_worker()), 1, 'solo salió el primer mensaje: las versiones no envían nada')
        self.assertEqual(len([j for _m, r, j in self.llamadas if r == '/odoo/sugerir']), 1, 'una sola llamada a Juan')

    def test_la_fila_de_sugerencias_pide_un_tono_y_lo_pone_en_la_caja_sin_enviar(self):
        """«Sugerencias: Suave · Medio · Directo» (rediseño del 2026-12-14): un tono pide a Juan con ese tono, pone esa
        versión en la caja en vista compacta y los otros tonos ya no vuelven a llamar a Juan."""
        caso = self.caso_con_chat('Kira Tonos')
        self.el_cliente_contesta(caso, 'Hola! Sí me interesa la cama', minutos=2)
        # El ORM del navegador no pasa por ``fetch``: el tono pedido se mira en el servidor.
        Caso = type(self.env['dcasa.za.caso'])
        original = Caso.za_sugerencias
        tonos = []

        @api.model
        def espia(registro, caso_id, tono=None):
            tonos.append(tono)
            return original(registro, caso_id, tono=tono)

        self.patch(Caso, 'za_sugerencias', espia)
        self.js("""
            await abrir('Kira Tonos');
            const nombres = [...document.querySelectorAll('.o_za_tonos .o_za_tono')].map(texto).join(',');
            if (nombres !== 'Suave,Medio,Directo') { throw new Error('La fila de tonos: ' + nombres); }
            if (!texto(document.querySelector('.o_za_tonos')).startsWith('Sugerencias:')) { throw new Error('Falta el rótulo «Sugerencias:»'); }
            const caja = document.querySelector('#o_za_texto');
            await clic('.o_za_tono[data-tono=directo]');
            await esperar(() => caja.value.includes('Te la separo hoy'), 'la versión directa en la caja');
            if (document.querySelector('.o_za_version')) { throw new Error('Desde un tono la vista es compacta (sin las tres tarjetas)'); }
            if (!document.querySelector('.o_za_tono[data-tono=directo].o_activa')) { throw new Error('Falta marcar el tono pedido'); }
            await clic('.o_za_tono[data-tono=suave]');
            await esperar(() => caja.value.includes('sin apuro'), 'la versión suave en la caja');
            // «Sugerir» muestra las tres sin volver a pedirlas
            await clic('.o_za_funcion_caja_boton[data-funcion=tres_versiones]');
            await esperar(() => document.querySelectorAll('.o_za_version').length === 3, 'las tres versiones');
            sinErrores();
        """, timeout=240)
        self.assertEqual(tonos, ['directo'], 'una sola pedida a Juan, con el tono elegido; cambiar de tono o «Sugerir» no vuelve a pedir')
        self.assertEqual(len(self.envios_al_worker()), 1, 'solo salió el primer mensaje: las sugerencias no envían nada')
        self.assertEqual(len([j for _m, r, j in self.llamadas if r == '/odoo/sugerir']), 1, 'una sola llamada a Juan')

    def test_si_juan_no_contesta_se_dice_claro_no_se_inventa_nada_y_se_puede_reintentar(self):
        caso = self.caso_con_chat('Laura Sin Juan')
        self.el_cliente_contesta(caso, 'Hola', minutos=1)
        intentos = []

        def juan():   # la primera vez no contesta; la segunda sí
            intentos.append(1)
            return {'ok': False, 'causa': 'tardo'} if len(intentos) == 1 else CUERPO_SUGERIR
        self.cuerpo_sugerir = juan
        self.js("""
            await abrir('Laura Sin Juan');
            await clic('.o_za_funcion_caja_boton[data-funcion=tres_versiones]');
            const error = await esperar(() => document.querySelector('.o_za_versiones_error'), 'el aviso de que no llegaron');
            if (!texto(error).includes('tardó')) { throw new Error('Error: ' + texto(error)); }
            if (document.querySelector('.o_za_version')) { throw new Error('No se inventa ninguna versión'); }
            if (document.querySelector('#o_za_texto').value) { throw new Error('La caja debía quedar como estaba'); }
            const reintentar = document.querySelector('.o_za_reintentar_versiones');
            if (!reintentar) { throw new Error('Falta «Intentar otra vez»'); }
            // Juan vuelve a contestar y el reintento trae las tres
            reintentar.click();
            await esperar(() => document.querySelectorAll('.o_za_version').length === 3, 'las tres versiones en el segundo intento');
            if (document.querySelector('.o_za_versiones_error')) { throw new Error('El aviso viejo debía irse'); }
            sinErrores();
        """, timeout=240)
        self.assertEqual(len(intentos), 2)

    def test_sin_mensajes_del_cliente_no_hay_nada_que_sugerir_y_se_dice(self):
        caso = self.cliente('Mario Callado', persona=self.persona, con_oficial=False)
        self.la_zona_escribe(caso)
        self.js("""
            await abrir('Mario Callado');
            await clic('.o_za_funcion_caja_boton[data-funcion=tres_versiones]');
            const error = await esperar(() => document.querySelector('.o_za_versiones_error'), 'el aviso');
            if (document.querySelector('.o_za_version')) { throw new Error('No se inventa ninguna versión'); }
            if (!texto(error)) { throw new Error('El aviso estaba vacío'); }
            sinErrores();
        """, timeout=240)



@tagged('post_install', '-at_install')
class TestRafagaEnElNavegador(FuncionesCase):

    def test_apagada_sin_tope_por_hora_no_se_ofrece(self):
        # Sin «Clientes por hora» la ráfaga no sale ni arriba ni en la barra del celular (rediseño de Hillary, 2026-12-19)
        self.za_ajustes.rafaga_por_hora = 0
        self.cliente('Nadie Aun', persona=self.persona)
        self.js("""
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            await esperar(() => za().funciones.some((f) => f.id === 'resultados'), 'las funciones');
            if (za().funciones.some((f) => f.id === 'rafaga')) { throw new Error('Apagada no se ofrece'); }
            if (document.querySelector('.o_za_atajo[data-funcion=rafaga], .o_za_nav_item[data-nav=rafaga]')) { throw new Error('Sobra el botón de la ráfaga'); }
            sinErrores();
        """, timeout=240)

    def test_un_toque_por_cliente_con_posicion_contexto_y_tope_por_hora(self):
        self.za_ajustes.rafaga_por_hora = 2
        self.cliente('Alma Primera', persona=self.persona, horas=30)
        self.cliente('Beto Segundo', persona=self.persona, horas=31)
        self.cliente('Cata Tercera', persona=self.persona, horas=32)
        self.js("""
            await esperar(() => tarjetas().length === 3, 'las tres tarjetas');
            await atajo('rafaga');
            await clic('.o_za_atajo[data-funcion=rafaga]');
            await esperar(() => document.querySelector('.o_za_rafaga_cliente'), 'el primer cliente');
            if (!texto(document.querySelector('.o_za_rafaga_posicion')).includes('1 de 20')) { throw new Error('Posición: ' + texto(document.querySelector('.o_za_rafaga_posicion'))); }
            if (!texto(document.querySelector('.o_za_rafaga_hora')).includes('0 de 2')) { throw new Error('La hora: ' + texto(document.querySelector('.o_za_rafaga_hora'))); }
            const nombre = texto(document.querySelector('.o_za_rafaga_nombre'));
            const caja = document.querySelector('.o_za_rafaga_texto');
            if (!caja.value.includes('Con gusto te ayudo a cerrarla')) { throw new Error('Debía venir la versión Medio: ' + caja.value); }
            if (!texto(document.querySelector('.o_za_rafaga_tono')).includes('Medio')) { throw new Error('Falta el tono'); }
            // Editarlo lo vuelve «propio»
            await poner(caja, caja.value + ' Cualquier cosa me dices.');
            if (!texto(document.querySelector('.o_za_rafaga_tono')).includes('Escrito por ti')) { throw new Error('Debía ser propio'); }
            await clic('.o_za_rafaga_enviar');
            await esperar(() => {
                const c = document.querySelector('.o_za_rafaga_cliente');
                return c && !c.classList.contains('o_cargando') && texto(document.querySelector('.o_za_rafaga_posicion')).includes('2 de 20');
            }, 'el siguiente cliente (2 de 20)');
            if (!texto(document.querySelector('.o_za_rafaga_posicion')).includes('2 de 20')) { throw new Error('Posición 2: ' + texto(document.querySelector('.o_za_rafaga_posicion'))); }
            if (texto(document.querySelector('.o_za_rafaga_nombre')) === nombre) { throw new Error('Debía ser otro cliente'); }
            // Saltar: no vuelve en esta tanda
            await clic('.o_za_rafaga_saltar');
            await esperar(() => texto(document.querySelector('.o_za_rafaga_pie')).includes('Llevas 1 enviado y 1 saltado'), 'la cuenta');
            // Segundo envío: con el tope de 2 llenado, el aviso dice a qué hora se sigue
            await clic('.o_za_rafaga_enviar');
            const aviso = await esperar(() => document.querySelector('.o_za_rafaga_aviso'), 'el aviso del tope');
            if (!texto(aviso).includes('Llegaste al tope de 2 clientes por hora')) { throw new Error('Tope: ' + texto(aviso)); }
            // Terminar la tanda: resumen
            await clic('.o_za_rafaga_terminar');
            const fin = await esperar(() => document.querySelector('.o_za_rafaga_fin'), 'el resumen');
            if (!texto(fin).includes('Enviaste 2 mensajes')) { throw new Error('Resumen: ' + texto(fin)); }
            sinErrores();
        """, timeout=240)
        textos = [e['texto'] for e in self.envios_al_worker()]
        self.assertTrue(any('Cualquier cosa me dices.' in t for t in textos), textos)
        eventos = self.env['dcasa.za.evento'].sudo().search([('tipo', '=', 'rafaga')])
        tonos = sorted(re.findall(r'«(\w+)»', ' '.join(eventos.mapped('detalle'))))
        self.assertEqual(tonos, ['medio', 'propio'], 'el editado sale como propio y el otro con su tono')

    def test_si_juan_no_escribe_el_mensaje_se_dice_y_no_se_inventa_uno(self):
        self.za_ajustes.rafaga_por_hora = 5
        self.cliente('Dani Sin IA', persona=self.persona, horas=30)
        self.cuerpo_sugerir = {'ok': False, 'causa': 'tardo'}
        # el primer mensaje cae a la plantilla de Gerencia: sin plantilla, el aviso del servidor y la caja vacía
        self.js("""
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            await atajo('rafaga');
            await clic('.o_za_atajo[data-funcion=rafaga]');
            await esperar(() => document.querySelector('.o_za_rafaga_cliente'), 'el cliente');
            const caja = document.querySelector('.o_za_rafaga_texto');
            const aviso = document.querySelector('.o_za_rafaga_sin_sugerencia, .o_za_rafaga_plantilla');
            if (!aviso || !texto(aviso)) { throw new Error('Falta decir que la IA no escribió'); }
            // Nada inventado: o es el texto de siempre con el nombre del cliente o la caja vacía
            if (document.querySelector('.o_za_rafaga_sin_sugerencia') && caja.value) { throw new Error('Con error no se inventa un mensaje: ' + caja.value); }
            if (document.querySelector('.o_za_rafaga_sin_sugerencia') && !document.querySelector('.o_za_rafaga_enviar').disabled) { throw new Error('Sin texto no se envía'); }
            sinErrores();
        """, timeout=240)


@tagged('post_install', '-at_install')
class TestLoteEnElNavegador(FuncionesCase):

    def arma_el_lote(self, cuantos=3, tope=60):
        """La lista que arma Sofía para la persona (con el tope de ahora; el de la aprobación puede ser otro).

        60 por hora = un lugar cada minuto: el primero de la lista sale ya a cualquier hora en que se corra la prueba
        (con 50 hay huecos entre lugar y lugar y, si cae en uno, el primero queda programado)."""
        self.za_ajustes.rafaga_por_hora = 60
        for n in range(cuantos):
            self.cliente(f'Lote Cliente {n + 1}', persona=self.persona, horas=30 + n)
        lotes = self.env['dcasa.za.lote']._armar(persona=self.persona, origen='sofia')
        self.assertTrue(lotes)
        self.za_ajustes.rafaga_por_hora = tope
        return lotes[:1]

    def test_el_banner_dice_cuantos_y_la_vista_previa_trae_el_mensaje_exacto_y_se_puede_quitar_uno(self):
        lote = self.arma_el_lote()
        textos = {lin.partner_id.display_name: lin._texto_final() for lin in lote.linea_ids}
        self.assertEqual(len(textos), 3)
        self.js("""
            await esperar(() => tarjetas().length === 3, 'las tarjetas');
            // El lote es una etiqueta chica a la derecha de la barra (rediseño del 2026-12-14)
            const banner = await esperar(() => document.querySelector('.o_za_barra .o_za_lote_chip'), 'la etiqueta del lote');
            if (!texto(banner).includes('Sofía armó el lote de hoy: 3 clientes')) { throw new Error('Etiqueta: ' + texto(banner)); }
            if (!texto(banner.querySelector('.o_za_lote_chip_texto')).startsWith('Lote: 3')) { throw new Error('Etiqueta corta: ' + texto(banner)); }
            await clic('.o_za_lote_chip');
            await esperar(() => document.querySelectorAll('.o_za_lote_fila').length === 3, 'los tres renglones');
            if (document.querySelector('.o_za_lote_chip')) { throw new Error('Con el panel abierto la etiqueta sobra'); }
            // El mensaje EXACTO de cada cliente (sin frase de baja), y a qué hora sale
            const fila = document.querySelector('.o_za_lote_fila');
            if (texto(fila.querySelector('.o_za_lote_mensaje')).includes('BAJA')) { throw new Error('Sobra la frase de baja: ' + texto(fila)); }
            if (!texto(fila).includes('Sale')) { throw new Error('Falta cuándo sale: ' + texto(fila)); }
            // Quitar a uno
            await clic('.o_za_lote_quitar');
            await esperar(() => document.querySelector('.o_za_lote_fila.o_quitada'), 'el renglón quitado');
            await esperar(() => texto(document.querySelector('.o_za_lote_conteos')).includes('1 quitado'), 'la cuenta de quitados');
            sinErrores();
        """, timeout=240)
        self.assertEqual(sorted(lote.linea_ids.mapped('estado')), ['borrador', 'borrador', 'quitada'])

    def test_aprobar_pide_confirmar_en_la_pantalla_sin_confirm_manda_y_se_ven_los_resultados(self):
        lote = self.arma_el_lote(cuantos=2)
        self.js("""
            window.confirm = () => { throw new Error('No se usa confirm() del navegador'); };
            await esperar(() => tarjetas().length === 2, 'las tarjetas');
            await atajo('lote');
            await clic('.o_za_atajo[data-funcion=lote]');
            await esperar(() => document.querySelectorAll('.o_za_lote_fila').length === 2, 'los renglones');
            await clic('.o_za_lote_aprobar');
            const confirmar = await esperar(() => document.querySelector('.o_za_lote_confirmar'), 'la confirmación en pantalla');
            if (!texto(confirmar).includes('Vas a aprobar 2 mensajes')) { throw new Error('Confirmación: ' + texto(confirmar)); }
            // Primero «No»: no sale nada
            await clic('.o_za_lote_no');
            await esperar(() => !document.querySelector('.o_za_lote_confirmar'), 'que se cierre la pregunta');
            await clic('.o_za_lote_aprobar');
            await clic('.o_za_lote_si_aprobar');
            await esperar(() => document.querySelector('.o_za_lote_enviando'), 'el aviso de que está aprobando');
            const progreso = await esperar(() => document.querySelector('.o_za_lote_progreso'), 'lo que pasó al aprobar');
            // Solo el primero sale al momento; el otro se reparte dentro de la hora (programado unos minutos después)
            if (!/1 enviado, 1 programado/.test(texto(progreso))) { throw new Error('Progreso: ' + texto(progreso)); }
            await esperar(() => document.querySelectorAll('.o_za_lote_fila.o_enviada').length === 1 && document.querySelectorAll('.o_za_lote_fila.o_programada').length === 1, 'un renglón enviado y uno programado');
            if (document.querySelector('.o_za_lote_aprobar')) { throw new Error('Ya aprobada no se vuelve a aprobar'); }
            // Resultados: nadie ha contestado todavía, pero ya salió uno
            await clic('.o_za_lote_ver_resultados');
            await esperar(() => document.querySelector('.o_za_lote_cifras'), 'las cifras');
            if (!texto(document.querySelector('.o_za_lote_cifras li')).includes('1')) { throw new Error('Enviados: ' + texto(document.querySelector('.o_za_lote_cifras'))); }
            sinErrores();
        """, timeout=240)
        self.assertEqual(sorted(lote.linea_ids.mapped('estado')), ['enviada', 'programada'])
        self.assertEqual(len(self.envios_al_worker()), 1, 'el programado todavía no sale: lo despacha el reloj')

    def test_lo_que_no_cabe_por_hora_queda_programado_y_dice_cuando(self):
        lote = self.arma_el_lote(cuantos=3, tope=1)
        self.js("""
            await esperar(() => tarjetas().length === 3, 'las tarjetas');
            await atajo('lote');
            await clic('.o_za_atajo[data-funcion=lote]');
            await esperar(() => document.querySelectorAll('.o_za_lote_fila').length === 3, 'los renglones');
            if (!texto(document.querySelector('.o_za_lote_plan')).includes('Límite: 1 cliente por hora')) { throw new Error('Plan: ' + texto(document.querySelector('.o_za_lote_plan'))); }
            await clic('.o_za_lote_aprobar');
            await clic('.o_za_lote_si_aprobar');
            const progreso = await esperar(() => document.querySelector('.o_za_lote_progreso'), 'el resultado');
            // Con 1 por hora el único lugar de cada hora es el minuto 0: si ya pasó, hasta el primero queda programado.
            // Qué pasa depende de la hora a la que se corre la prueba, pero nunca salen más de 1 y los demás esperan.
            const cuenta = /Listo: (\\d+) enviados?, (\\d+) programados?/.exec(texto(progreso));
            if (!cuenta || +cuenta[1] > 1 || +cuenta[1] + +cuenta[2] !== 3) { throw new Error('Progreso: ' + texto(progreso)); }
            const programados = +cuenta[2];
            await esperar(() => document.querySelectorAll('.o_za_lote_fila.o_programada').length === programados, 'los programados');
            if (!texto(document.querySelector('.o_za_lote_fila.o_programada .o_za_lote_sale')).includes('Sale el')) { throw new Error('Falta cuándo sale'); }
            sinErrores();
        """, timeout=240)
        self.assertIn(sorted(lote.linea_ids.mapped('estado')),
                      [['enviada', 'programada', 'programada'], ['programada', 'programada', 'programada']])

    def test_hoy_no_descarta_la_lista_con_confirmacion_y_sin_tope_no_se_aprueba(self):
        self.arma_el_lote(cuantos=2)
        self.js("""
            await esperar(() => tarjetas().length === 2, 'las tarjetas');
            await atajo('lote');
            await clic('.o_za_atajo[data-funcion=lote]');
            await esperar(() => document.querySelectorAll('.o_za_lote_fila').length === 2, 'los renglones');
            await clic('.o_za_lote_descartar');
            await esperar(() => document.querySelector('.o_za_lote_confirmar'), 'la confirmación');
            await clic('.o_za_lote_si_descartar');
            await esperar(() => texto(document.querySelector('.o_za_lote_estado')).includes('Descartada'), 'que quede descartada');
            if (document.querySelector('.o_za_lote_aprobar') || document.querySelector('.o_za_lote_quitar')) { throw new Error('Descartada no se aprueba ni se edita'); }
            sinErrores();
        """, timeout=240)
        self.assertFalse(self.envios_al_worker())

    def test_sin_tope_por_hora_no_se_aprueba_y_gerencia_ve_la_lista_pero_no_la_aprueba(self):
        self.arma_el_lote(cuantos=1, tope=0)   # armada con tope y aprobada sin él: sin tope nadie inventa una cifra
        self.js("""
            await esperar(() => tarjetas().length === 1, 'la tarjeta');
            await atajo('lote');
            await clic('.o_za_atajo[data-funcion=lote]');
            await esperar(() => document.querySelector('.o_za_lote_fila'), 'el renglón');
            if (document.querySelector('.o_za_lote_aprobar')) { throw new Error('Sin tope no se aprueba'); }
            if (!texto(document.querySelector('.o_za_lote_motivo')).includes('clientes por hora')) { throw new Error('Falta el motivo: ' + texto(document.querySelector('.o_za_lote'))); }
            sinErrores();
        """, timeout=240)
        self.za_ajustes.rafaga_por_hora = 60
        self.js("""
            await verTodos();
            await esperar(() => tarjetas().length >= 1, 'la cola de Gerencia');
            await atajo('lote');
            await clic('.o_za_atajo[data-funcion=lote]');
            await esperar(() => document.querySelector('.o_za_lote_fila'), 'el renglón (Gerencia ve la lista)');
            if (document.querySelector('.o_za_lote_aprobar')) { throw new Error('Gerencia no aprueba'); }
            if (!texto(document.querySelector('.o_za_lote_motivo')).includes('solo la persona de la Zona')) { throw new Error('Motivo: ' + texto(document.querySelector('.o_za_lote_motivo'))); }
            sinErrores();
        """, login=GERENTE, timeout=240)

    def test_sin_lista_se_le_puede_pedir_a_sofia_que_la_arme(self):
        self.za_ajustes.rafaga_por_hora = 60
        for n in range(2):
            self.cliente(f'Pedida {n + 1}', persona=self.persona, horas=30 + n)
        self.js("""
            await esperar(() => tarjetas().length === 2, 'las tarjetas');
            if (document.querySelector('.o_za_lote_chip')) { throw new Error('Sin lista no hay etiqueta del lote'); }
            await atajo('lote');
            await clic('.o_za_atajo[data-funcion=lote]');
            await esperar(() => document.querySelector('.o_za_lote_vacio'), 'el aviso de que no hay lista');
            await clic('.o_za_lote_armar');
            await esperar(() => document.querySelectorAll('.o_za_lote_fila').length === 2, 'la lista armada');
            sinErrores();
        """, timeout=240)


@tagged('post_install', '-at_install')
class TestMisResultadosEnElNavegador(FuncionesCase):

    def test_la_pestana_muestra_sus_cifras_sin_las_de_las_vendedoras_y_la_comision_sin_configurar_no_es_un_cero(self):
        self.js("""
            await esperar(() => document.querySelector('.o_za_pestana[data-funcion=resultados]'), 'la pestaña');
            await clic('.o_za_pestana[data-funcion=resultados]');
            await esperar(() => document.querySelector('.o_za_mr_estrellas'), 'los tres números');
            const estrellas = [...document.querySelectorAll('.o_za_mr_estrella h3')].map(texto).join('|');
            if (estrellas !== 'Lo que vendiste|Tasa de cierre|Lo que recuperaste') { throw new Error('Los tres números: ' + estrellas); }
            // Sin cifras de comisión: se dice, no hay un «$0.00» que engañe
            const comision = document.querySelector('.o_za_mr_comision');
            if (!texto(comision).includes('Gerencia aún no configura la comisión')) { throw new Error('Comisión: ' + texto(comision)); }
            if (/[$][0-9]/.test(texto(comision))) { throw new Error('No debía haber montos de comisión: ' + texto(comision)); }
            // Sin clientes en el periodo la tasa no se puede calcular: es «—», no «0 %»
            if (texto(document.querySelector('.o_za_mr_tasa .o_za_mr_cifra')) !== '—') { throw new Error('Debía ser «—»: ' + texto(document.querySelector('.o_za_mr_tasa .o_za_mr_cifra'))); }
            // Nada de las vendedoras
            if (aqui('.o_za_mis_resultados', 'Hillary')) { throw new Error('No debía verse una vendedora'); }
            // El periodo cambia lo que se pide
            await clic('.o_za_mr_periodo', '7 días');
            await esperar(() => texto(document.querySelector('.o_za_mr_cabeza .o_za_ayuda')).length > 0 && !document.querySelector('.o_za_cargando'), 'el periodo');
            sinErrores();
        """, timeout=240)

    def test_con_una_venta_cobrada_se_ven_su_venta_y_lo_vendido_y_se_abre_el_cliente(self):
        caso = self.caso_con_chat('Nora Vendida')
        orden = self.cotizada(caso)
        factura = self.confirmada_y_facturada(orden)
        self.cobra_caja(factura)
        self.js("""
            await esperar(() => document.querySelector('.o_za_pestana[data-funcion=resultados]'), 'la pestaña');
            await clic('.o_za_pestana[data-funcion=resultados]');
            await esperar(() => document.querySelector('.o_za_mr_venta'), 'su venta');
            const venta = document.querySelector('.o_za_mr_venta');
            if (!texto(venta).includes('Nora Vendida')) { throw new Error('Venta: ' + texto(venta)); }
            if (!texto(document.querySelector('.o_za_mr_vendido .o_za_mr_cifra')).includes('$300.00')) { throw new Error('Vendido: ' + texto(document.querySelector('.o_za_mr_vendido'))); }
            // Por qué esa venta cuenta para la comisión, con sus palabras.
            if (!/Cuenta porque: \\S+/.test(texto(venta))) { throw new Error('No dice por qué cuenta: ' + texto(venta)); }
            // Se puede abrir el cliente desde la venta
            await clic('.o_za_mr_cliente');
            await esperar(() => texto(document.querySelector('.o_za_detalle h2')).includes('Nora Vendida'), 'el cliente de la venta');
            sinErrores();
        """, timeout=240)

    def test_gerencia_que_no_es_persona_ve_los_resultados_de_toda_la_zona(self):
        # Desde el 2026-12-18 (#170) Gerencia y administración ven aquí los resultados de toda la Zona.
        self.cliente('Para Que Haya Cola', persona=self.persona)
        self.js("""
            await verTodos();
            await esperar(() => tarjetas().length >= 1, 'la cola');
            await clic('.o_za_pestana[data-funcion=resultados]');
            await esperar(() => texto(document.querySelector('.o_za_mr_cabeza h2')) === 'Resultados de toda la Zona', 'los resultados de toda la Zona');
            if (document.querySelector('.o_za_mr_sin_persona')) { throw new Error('Ya no se le manda a otra pantalla'); }
            sinErrores();
        """, login=GERENTE, timeout=240)


@tagged('post_install', '-at_install')
class TestLasSeisFunciones(FuncionesCase):

    def test_la_persona_ve_sus_funciones_cada_una_en_su_lugar(self):
        self.cliente('Para Que Haya Cola', persona=self.persona)
        self.js("""
            await esperar(() => tarjetas().length === 1, 'la cola');
            // (``mandar_chofer`` la enchufa dcasa_choferes cuando está instalado: no es una de las seis de la Zona)
            const ids = za().funciones.map((f) => f.id).filter((id) => id !== 'mandar_chofer' && id !== 'mis_pedidos').sort().join();
            // «Nuevo cliente» y «Ráfaga» ya no están en la pantalla (pedido del dueño, 2026-12-20); el servidor las conserva.
            const esperadas = ['cerrar_venta', 'lote', 'resultados', 'tres_versiones'].join();
            if (ids !== esperadas) { throw new Error('Funciones: ' + ids); }
            for (const id of ['nuevo_cliente', 'rafaga']) {
                if (document.querySelector('[data-funcion=' + id + ']')) { throw new Error('Sobra el botón ' + id); }
                if (!za().estado.funciones.includes(id === 'rafaga' ? 'za_rafaga_siguiente' : 'za_registrar_cliente')) { throw new Error('El servidor conserva ' + id); }
            }
            if (!document.querySelector('.o_za_atajo[data-funcion=lote]')) { throw new Error('Falta «Lote de hoy»'); }
            if (!document.querySelector('.o_za_pestana[data-funcion=resultados]')) { throw new Error('Falta la pestaña'); }
            await abrir('Para Que Haya Cola');
            if (!document.querySelector('.o_za_funcion_caso[data-funcion=cerrar_venta]')) { throw new Error('Falta Cerrar venta'); }
            if (!document.querySelector('.o_za_funcion_caja_boton[data-funcion=tres_versiones]')) { throw new Error('Falta Sugerir'); }
            if (!texto(document.querySelector('.o_za_funcion_caja_boton[data-funcion=tres_versiones]')).includes('Sugerir')) { throw new Error('El botón se llama Sugerir'); }
            sinErrores();
        """, timeout=240)
