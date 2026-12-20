"""La caja de escribir de la Zona con las herramientas de Conversaciones y la calculadora de envíos (2026-12-18).

* Las respuestas rápidas son LAS MISMAS de Conversaciones (una sola lista), se arman para el cliente y las guardan
  Gerencia de ventas y la persona de la Zona (2026-12-19; ver ``test_ficha_p0``).
* Un archivo propio sale por el WhatsApp oficial con la ventana abierta (por el camino de la Zona) y el doble clic no lo
  manda dos veces; «Citar» viaja con el mensaje.
* Cada camino nuevo que prepara o manda algo al cliente se frena con la Zona en pausa y con «No contactar».
* La nota interna no sale al cliente y avisa a la compañera mencionada.
* El precio del envío que se le manda al cliente es el del motor (y el ITBMS, el del producto del transportista); la
  pantalla no manda montos y nadie le cuela uno a la guardia por el contexto.
"""
import base64
import io

from freezegun import freeze_time
from PIL import Image

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from ..models.caja_api import CLAVE_MONTOS_DEL_ENVIO
from .common import AHORA
from .test_cierre_comun import CierreCase

SALUDO = "Buenos días, soy Hillary de D'CASA. ¿Pudiste ver la cama?"


def png():
    salida = io.BytesIO()
    Image.new('RGB', (4, 4), (19, 64, 177)).save(salida, format='PNG')
    return base64.b64encode(salida.getvalue()).decode()


class CajaCase(CierreCase):

    def subir(self, caso, usuario=None, nombre='cama.png'):
        return self.Caso.with_user(usuario or self.persona).za_subir_adjunto(caso.id, nombre, png(), 'image/png')[
            'adjunto']

    def con_chat_del_qr(self, nombre='Marta Caja', celular='61020001'):
        """Un cliente al que la Zona ya le escribió por el QR: ``(partner, conv_oficial, caso)``."""
        partner, conv, _lead, caso = self.caso_de_persona(nombre, celular)
        self.za.za_enviar(caso.id, SALUDO)
        return partner, conv, caso

    def con_la_ventana_abierta(self, nombre='Marta Ventana', celular='61020002'):
        """Además, el cliente volvió a escribir por el WhatsApp oficial: la Zona le contesta por ahí."""
        partner, conv, caso = self.con_chat_del_qr(nombre, celular)
        self.del_cliente(conv, 'Hola, ya estoy de vuelta', minutos=5)
        self.assertEqual(caso._za_oficial_para_escribir(), conv.sudo())
        return partner, conv, caso

    def lugar(self, nombre='Costa Inventada'):
        return self.env['dcasa.envio.lugar'].search([('name', '=', nombre)], limit=1)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestRespuestasRapidas(CajaCase):

    def test_son_las_mismas_de_conversaciones_y_se_arman_para_el_cliente(self):
        _p, _c, caso = self.con_chat_del_qr()
        Rapida = self.env['dcasa.respuesta.rapida']
        caja = self.za.za_caja(caso.id)
        de_conversaciones = Rapida.with_user(self.vendedora).lista()
        self.assertTrue(caja['rapidas'])
        self.assertEqual([r['id'] for r in caja['rapidas']], [r['id'] for r in de_conversaciones],
                         'la misma lista, los mismos registros')
        self.assertTrue(caja['puede_guardar_rapidas'], 'la persona las guarda como Gerencia (2026-12-19)')
        armado = self.za.za_texto_rapida(caso.id, '/horario')
        horario = Rapida.sudo().search([('atajo', '=', '/horario')])
        self.assertEqual(armado['texto'], horario._armar(caso.sudo().conversacion_id))
        with self.assertRaisesRegex(UserError, 'No existe'):
            self.za.za_texto_rapida(caso.id, '/no-existe')

    def test_las_guarda_gerencia_y_las_ve_todo_el_equipo_aqui_y_en_conversaciones(self):
        _p, _c, caso = self.con_chat_del_qr()
        with self.assertRaises(AccessError):
            self.Caso.with_user(self.vendedora).za_guardar_rapida('/medidas', 'Te paso las medidas de la cama.')
        gerencia = self.Caso.with_user(self.gerente)
        self.assertTrue(gerencia.za_caja(caso.id)['puede_guardar_rapidas'])
        r = gerencia.za_guardar_rapida('medidas', 'Te paso las medidas de la cama.', 'Medidas')
        self.assertEqual(r['rapida']['atajo'], '/medidas')
        nueva = self.env['dcasa.respuesta.rapida'].browse(r['rapida']['id'])
        self.assertIn(nueva.id, [x['id'] for x in self.env['dcasa.respuesta.rapida'].with_user(self.vendedora).lista()])
        self.assertIn(nueva.id, [x['id'] for x in self.za.za_caja(caso.id)['rapidas']])
        with self.assertRaisesRegex(UserError, 'Ya existe'):
            gerencia.za_guardar_rapida('/medidas', 'Otra')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestArchivosYCita(CajaCase):

    def test_un_archivo_sale_por_el_oficial_con_la_ventana_abierta_y_no_sale_dos_veces(self):
        _p, conv, caso = self.con_la_ventana_abierta()
        adjunto = self.subir(caso)
        antes = len(self.envios())
        res = self.za.za_enviar(caso.id, 'Mira la foto de la cama', adjuntos_ids=[adjunto['id']])
        self.assertTrue(res['enviado'])
        self.assertEqual(res['conversacion_id'], conv.id, 'sale por el WhatsApp oficial')
        mensaje = self.Mensaje.sudo().browse(res['mensaje']['id'])
        self.assertEqual(mensaje.adjunto_ids.ids, [adjunto['id']])
        self.assertTrue(mensaje.dcasa_za_oculto, 'ventas no lo ve: el chat sigue congelado')
        envios = self.envios()[antes:]
        self.assertEqual(len(envios), 1)
        self.assertEqual((envios[0]['canal'], envios[0]['id_externo']), ('whatsapp_cloud', conv.id_externo))
        self.assertTrue(envios[0].get('adjuntos'), 'el archivo viaja con el mensaje')
        self.assertEqual(self.guardia.call_args.args[1], 'whatsapp_cloud', 'el texto pasó por la guardia de salida')
        # El doble clic (o un reintento) no lo manda otra vez.
        otra = self.za.za_enviar(caso.id, 'Mira la foto de la cama', adjuntos_ids=[adjunto['id']])
        self.assertTrue(otra['ya_estaba'])
        self.assertEqual(len(self.envios()), antes + 1)
        # Solo el archivo, sin texto: también sale (por el mismo camino).
        solo = self.za.za_enviar(caso.id, '', adjuntos_ids=[self.subir(caso, nombre='medidas.png')['id']])
        self.assertEqual((solo['conversacion_id'], solo['enviado']), (conv.id, True))

    def test_solo_se_mandan_los_archivos_propios_de_ese_cliente(self):
        _p, _c, caso = self.con_chat_del_qr()
        _p2, _c2, otro = self.con_chat_del_qr('Otra Caja', '61020009')
        ajeno = self.subir(otro)
        with self.assertRaisesRegex(UserError, 'no es de este cliente'):
            self.za.za_enviar(caso.id, 'Hola', adjuntos_ids=[ajeno['id']])
        de_otra = self.subir(caso, usuario=self.gerente)
        with self.assertRaisesRegex(UserError, 'subiste tú'):
            self.za.za_enviar(caso.id, 'Hola', adjuntos_ids=[de_otra['id']])
        with self.assertRaisesRegex(UserError, 'no se puede enviar'):
            self.za.za_subir_adjunto(caso.id, 'virus.exe', base64.b64encode(b'MZ\x90\x00' * 20).decode())
        mio = self.subir(caso)
        self.za.za_descartar_adjunto(mio['id'])
        self.assertFalse(self.env['ir.attachment'].browse(mio['id']).exists())

    def test_el_primer_mensaje_con_un_archivo_lleva_texto(self):
        _p, _c, _l, caso = self.caso_de_persona('Nadia Primera', '61020003')
        with self.assertRaisesRegex(UserError, 'lleva texto'):
            self.za.za_enviar(caso.id, '', adjuntos_ids=[self.subir(caso)['id']])

    def test_citar_un_mensaje_del_cliente(self):
        _p, _c, caso = self.con_chat_del_qr()
        chat = caso.sudo().conversacion_id
        _conv, del_cliente, _creado = self.del_cliente(chat, '¿La tienen en gris?', minutos=1)
        res = self.za.za_enviar(caso.id, 'Sí, la tenemos en gris.', responde_a=del_cliente.id)
        self.assertEqual(res['conversacion_id'], chat.id)
        self.assertEqual(self.Mensaje.sudo().browse(res['mensaje']['id']).cita_id, del_cliente)
        _p2, _c2, otro = self.con_chat_del_qr('Otra Cita', '61020008')
        with self.assertRaisesRegex(UserError, 'Solo se puede citar'):
            self.Caso.with_user(self.persona).za_enviar(otro.id, 'Hola', responde_a=del_cliente.id)
        nuestro = self.Mensaje.sudo().browse(res['mensaje']['id'])
        with self.assertRaisesRegex(UserError, 'Solo se puede citar'):
            self.za.za_enviar(caso.id, 'Hola', responde_a=nuestro.id)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLosFrenosEnCadaCaminoNuevo(CajaCase):

    def test_con_la_zona_en_pausa_y_con_no_contactar_nada_sale(self):
        self.con_tarifa_aprobada()
        partner, conv, caso = self.con_la_ventana_abierta()
        adjunto = self.subir(caso)
        del_cliente = self.Mensaje.sudo().search([('conversacion_id', '=', conv.id), ('autor', '=', 'cliente')],
                                                 order='id desc', limit=1)
        lugar = self.lugar()
        caminos = {
            'un archivo': lambda: self.za.za_enviar(caso.id, 'Hola', adjuntos_ids=[adjunto['id']]),
            'citar': lambda: self.za.za_enviar(caso.id, 'Hola', responde_a=del_cliente.id),
            'subir un archivo': lambda: self.subir(caso),
            'una respuesta rápida': lambda: self.za.za_texto_rapida(caso.id, '/horario'),
            'el precio del envío': lambda: self.za.za_enviar_envio(caso.id, lugar.id),
        }
        antes = len(self.envios())
        ajustes = self.env['dcasa.za.ajustes'].obtener()
        ajustes._pausar(self.persona)
        for nombre, camino in caminos.items():
            with self.assertRaisesRegex(UserError, 'pausada', msg=nombre):
                camino()
        ajustes._reanudar(self.gerente)
        partner.dcasa_no_contactar = True
        for nombre, camino in caminos.items():
            with self.assertRaisesRegex(UserError, 'no le escribamos', msg=nombre):
                camino()
        self.assertEqual(len(self.envios()), antes, 'nada salió')

    def test_la_nota_interna_no_sale_y_avisa_a_la_mencionada(self):
        _p, _c, caso = self.con_chat_del_qr()
        antes = len(self.envios())
        r = self.za.za_nota(caso.id, '@Hillary Gómez llámala mañana', menciones=[self.vendedora.id])
        nota = self.Mensaje.sudo().browse(r['mensaje']['id'])
        self.assertEqual((nota.tipo, nota.direccion, nota.conversacion_id), ('nota', 'interna',
                                                                            caso.sudo().conversacion_id))
        self.assertEqual(nota.mencion_ids, self.vendedora)
        self.assertEqual(r['mencionadas'], 1)
        self.assertEqual(len(self.envios()), antes, 'una nota nunca sale al cliente')
        self.assertTrue(self.eventos(caso, 'nota').filtered(lambda e: 'llámala' in (e.detalle or '')))
        with self.assertRaisesRegex(UserError, 'equipo de ventas'):
            self.za.za_nota(caso.id, 'Hola', menciones=[self.interno.id])
        # Con la Zona en pausa la nota sí se guarda: no le escribe a nadie.
        self.env['dcasa.za.ajustes'].obtener()._pausar(self.persona)
        self.assertTrue(self.za.za_nota(caso.id, 'Sigue en pausa, la llamo luego')['mensaje'])


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElEnvioDesdeLaCaja(CajaCase):

    def test_el_precio_que_se_manda_es_el_del_motor(self):
        self.con_tarifa_aprobada()
        _p, _c, _l, caso = self.caso_de_persona('Rosa Envío', '61020004')
        lugar = self.lugar()
        tarjeta = self.env['brian.herramientas']._j_envio_tarjeta(lugar)
        precio = self.za.za_envio_precio(caso.id, lugar.id)
        self.assertTrue(precio['con_precio'])
        self.assertEqual(precio['envio'], tarjeta['total'], 'el precio sale del motor')
        transportista = self.env['sale.order']._dcasa_envio_transportista()
        impuestos = transportista.product_id.taxes_id.filtered('amount')
        esperado = round(impuestos.compute_all(tarjeta['total'])['total_included'], 2) if impuestos \
            else tarjeta['total']
        self.assertEqual(precio['total_con_itbms'], esperado)
        self.assertIn(precio['total_con_itbms_texto'], precio['texto'])
        res = self.za.za_enviar_envio(caso.id, lugar.id)
        mensaje = self.Mensaje.sudo().browse((res['mensaje'] or {}).get('id'))
        self.assertIn(precio['total_con_itbms_texto'], mensaje.texto)
        self.assertIn(precio['total_con_itbms_texto'], self.guardia.call_args.kwargs['precios_ok'],
                      'la guardia deja pasar ESE monto')
        self.assertEqual(res['envio']['total_con_itbms'], precio['total_con_itbms'])
        self.assertTrue(self.eventos(caso, 'nota').filtered(lambda e: 'precio del envío' in (e.detalle or '')))

    def test_nadie_le_cuela_un_monto_a_la_guardia_por_el_contexto(self):
        _p, _c, _l, caso = self.caso_de_persona('Sara Contexto', '61020005')
        colado = caso.with_context(**{CLAVE_MONTOS_DEL_ENVIO: ['$999.00']})._precios_permitidos_en('Son $999.00')
        self.assertNotIn('$999.00', colado)

    def test_sin_tarifa_aprobada_no_hay_precio(self):
        _p, _c, _l, caso = self.caso_de_persona('Tina Sin Tarifa', '61020006')
        with self.assertRaisesRegex(UserError, 'no está aprobada'):
            self.za.za_envio_precio(caso.id, 1)

    def test_agregar_a_la_cotizacion_es_lo_mismo_que_cerrar_venta(self):
        self.con_tarifa_aprobada()
        _p, _c, _l, caso = self.caso_de_persona('Uma Cotiza', '61020007')
        lugar = self.lugar()
        with self.assertRaisesRegex(UserError, 'Primero arma la cotización'):
            self.za.za_envio_a_la_cotizacion(caso.id, lugar.id)
        orden = self.cotizada(caso)
        self.assertTrue(self.za.za_envio_precio(caso.id, lugar.id)['puede_agregar'])
        datos = self.za.za_envio_a_la_cotizacion(caso.id, lugar.id)
        self.assertTrue(datos['envio']['agregado'])
        envio = orden.order_line.filtered(lambda lin: lin.dcasa_envio_lugar_id == lugar)
        self.assertEqual(envio.price_unit, self.env['brian.herramientas']._j_envio_tarjeta(lugar)['total'])
        self.assertEqual(len(self.envios()), 0, 'sumarlo a la cotización no le escribe al cliente')

    def test_buscar_el_lugar_trae_el_precio_del_motor(self):
        self.con_tarifa_aprobada()
        r = self.za.za_envio_buscar('costa inventada')
        fila = next(f for f in r['resultados'] if f['nombre'] == 'Costa Inventada')
        self.assertEqual(fila['total'], self.env['brian.herramientas']._j_envio_tarjeta(self.lugar())['total'])
        with self.assertRaises(AccessError):
            self.Caso.with_user(self.vendedora).za_envio_buscar('costa')
