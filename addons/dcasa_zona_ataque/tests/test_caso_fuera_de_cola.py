"""La Zona le escribe a alguien fuera de la cola: se abre su caso en ese momento (decisión de la dueña, 2026-12-20; caso
real: Belkys Nazareth, seguida por Hillary desde Conversaciones sin caso en la Zona)."""
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.tests import tagged

from ..models.caso_por_su_cuenta import DcasaMensajeCasoPorSuCuenta
from .common import AHORA
from .common_medicion import MedicionCase, dia

TEXTO = 'Hola Belkys, ¿pudiste ver la cotización de la cama?'


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestCasoFueraDeLaCola(MedicionCase):

    def sin_caso(self, nombre='Belkys Nazareth', celular='61200001', **kw):
        """Un cliente del WhatsApp oficial (lo atendió Juan) SIN caso en la Zona: ``(partner, conv_oficial)``."""
        partner, conv, _lead = self.cliente(nombre, celular, horas=kw.pop('horas', 5), **kw)
        self.assertFalse(self.casos(partner))
        return partner, conv

    def casos(self, partner):
        return self.Caso.sudo().search([('partner_id', '=', partner.id)])

    def escribe(self, conv, usuario, texto=TEXTO):
        """``usuario`` le escribe al cliente desde Conversaciones (el mismo camino de «Enviar»: queda «por enviar» y
        sale por el Worker)."""
        mensaje = conv.sudo()._crear_mensaje_de_odoo(texto, usuario=usuario)
        mensaje._enviar()
        return mensaje

    def qr_de(self, partner):
        return self.Conversacion._dcasa_conversacion_qr(partner, crear=True)

    # ------------------------------------------------------------------
    # Se abre
    # ------------------------------------------------------------------

    def test_hillary_le_escribe_por_el_oficial_y_se_abre_el_caso_por_su_cuenta(self):
        partner, oficial = self.sin_caso()
        mensaje = self.escribe(oficial, self.persona)
        self.assertEqual(mensaje.estado_envio, 'enviado')
        caso = self.casos(partner)
        self.assertEqual(len(caso), 1)
        self.assertEqual((caso.origen, caso.motivo_ingreso, caso.ingreso_por, caso.persona_id, caso.abierto),
                         ('propio', 'propio', 'persona', self.persona, True))
        self.assertEqual(caso.conversacion_oficial_id, oficial)
        self.assertLess(caso.pasado_en, mensaje.ts, 'el pase queda antes del mensaje: ese mismo mensaje cuenta')
        ingreso = self.Evento.sudo().search([('caso_id', '=', caso.id), ('tipo', '=', 'ingreso')])
        self.assertEqual(ingreso.detalle, 'La Zona le escribió fuera de la cola: se abrió el caso.')
        self.assertEqual(ingreso.usuario_id, self.persona)
        self.assertTrue(self.Ruta.sudo().search_count([('caso_id', '=', caso.id), ('hito', '=', 'consiguio_propio')]))

    def test_la_venta_pagada_despues_cuenta_para_la_zona_por_su_cuenta(self):
        partner, oficial = self.sin_caso('Belkys Pago', '61200002')
        self.escribe(oficial, self.persona)
        caso = self.casos(partner)
        self.factura(partner, 100.0, cobro=dia(3), escribio=False)
        venta = caso.sudo().atribucion_ids
        self.assertEqual(len(venta), 1)
        self.assertEqual((venta.estado, venta.forma, venta.persona_id, venta.neto_centavos),
                         ('activa', 'por_su_cuenta', self.persona, 10000))

    def test_por_el_qr_liga_el_chat_del_qr_y_la_venta_cuenta(self):
        partner, _oficial = self.sin_caso('Por el QR', '61200003', horas=40)
        chat = self.qr_de(partner)
        self.escribe(chat, self.persona)
        caso = self.casos(partner)
        self.assertEqual((len(caso), caso.conversacion_id, caso.conversacion_oficial_id), (1, chat, self.Conversacion))
        self.factura(partner, 100.0, cobro=dia(1), escribio=False)
        self.assertEqual(caso.sudo().atribucion_ids.estado, 'activa')

    def test_un_agente_de_la_zona_tambien_abre_el_caso_y_le_toca_a_una_persona(self):
        partner, oficial = self.sin_caso('Por el Agente', '61200004')
        self.escribe(oficial, self.agente)
        caso = self.casos(partner)
        self.assertEqual((len(caso), caso.origen), (1, 'propio'))
        self.assertIn(caso.persona_id, self.persona | self.persona2)

    # ------------------------------------------------------------------
    # No se abre
    # ------------------------------------------------------------------

    def test_con_el_interruptor_apagado_no_se_abre_nada(self):
        self.za.abrir_caso_fuera_de_cola = False
        partner, oficial = self.sin_caso('Apagado', '61200005')
        mensaje = self.escribe(oficial, self.persona)
        self.assertEqual(mensaje.estado_envio, 'enviado')
        self.assertFalse(self.casos(partner))

    def test_viene_encendido_de_fabrica(self):
        self.assertTrue(self.env['dcasa.za.ajustes']._fields['abrir_caso_fuera_de_cola'].default(self.za))

    def test_una_vendedora_que_no_es_de_la_zona_no_abre_nada(self):
        partner, oficial = self.sin_caso('De la Vendedora', '61200006')
        self.escribe(oficial, self.vendedora)
        self.assertFalse(self.casos(partner))
        self.escribe(oficial, self.gerente)
        self.assertFalse(self.casos(partner), 'Gerencia tampoco es la Zona')

    def test_juan_no_abre_nada(self):
        partner, oficial = self.sin_caso('De Juan', '61200007')
        mensaje = self.Mensaje.sudo().create({
            'conversacion_id': oficial.id, 'id_mensaje': 'juan.fuera.1', 'direccion': 'saliente', 'autor': 'bot',
            'tipo': 'mensaje', 'texto': 'Hola', 'estado_envio': 'por_enviar', 'ts': fields.Datetime.now()})
        mensaje._enviar()
        self.assertFalse(self.casos(partner))

    def test_no_contactar_no_abre_nada(self):
        partner, oficial = self.sin_caso('No Quiere', '61200008')
        partner.sudo().dcasa_no_contactar = True
        self.escribe(oficial, self.persona)
        self.assertFalse(self.casos(partner))

    def test_alguien_del_equipo_no_abre_nada(self):
        equipo = self.vendedora2.partner_id
        equipo.sudo().phone = '+507 6120-0009'
        conv = self.Conversacion.create({'canal': 'whatsapp_cloud', 'id_externo': '50761200009',
                                         'partner_id': equipo.id, 'ultimo_mensaje_cliente': fields.Datetime.now()})
        self.escribe(conv, self.persona)
        self.assertFalse(self.casos(equipo))

    def test_con_un_caso_abierto_se_usa_ese_y_no_se_duplica(self):
        partner, oficial, _lead, caso = self.cliente_de_la_zona('Ya en la Cola', '61200010')
        self.escribe(oficial, self.persona)
        self.assertEqual(self.casos(partner), caso)
        self.assertEqual(caso.origen, 'sofia', 'el caso que ya tenía no cambia de origen')

    def test_el_caso_abierto_sin_ese_chat_lo_liga_para_que_cuente(self):
        partner, oficial = self.sin_caso('Registrado', '61200011')
        caso = self.Caso._abrir(partner, 'propio', origen='propio', ingreso_por='persona', persona=self.persona)
        self.assertFalse(caso.conversacion_oficial_id)
        self.escribe(oficial, self.persona)
        self.assertEqual((self.casos(partner), caso.conversacion_oficial_id), (caso, oficial))

    def test_quien_ya_paso_por_la_zona_y_no_volvio_a_escribir_no_vuelve_a_entrar(self):
        """La regla con la que Sofía no lo vuelve a pasar; cuando el cliente vuelve a escribir, sí."""
        partner, oficial, _lead, caso = self.cliente_de_la_zona('Ya Paso', '61200012')
        caso._terminar('perdido', motivo='otro')
        self.escribe(oficial, self.persona)
        self.assertEqual(self.casos(partner), caso, 'no se abre otro: el cliente no ha vuelto a escribir')
        with freeze_time(fields.Datetime.now() + timedelta(hours=1)):
            self.del_cliente(oficial, 'Hola, ¿todavía tienen la cama?')
            self.escribe(oficial, self.persona, 'Sí, claro')
        nuevos = self.casos(partner) - caso
        self.assertEqual((len(nuevos), nuevos.origen, nuevos.abierto), (1, 'propio', True))

    # ------------------------------------------------------------------
    # Nunca frena el mensaje
    # ------------------------------------------------------------------

    def test_un_error_al_abrir_el_caso_no_frena_el_mensaje(self):
        partner, oficial = self.sin_caso('Con Error', '61200013')
        with patch.object(DcasaMensajeCasoPorSuCuenta, '_za_abrir_caso_fuera_de_cola', side_effect=RuntimeError('x')), \
                self.assertLogs('odoo.addons.dcasa_zona_ataque.models.caso_por_su_cuenta', 'ERROR'):
            mensaje = self.escribe(oficial, self.persona)
        self.assertEqual(mensaje.estado_envio, 'enviado')
        self.assertFalse(self.casos(partner))

    def test_un_error_a_medias_no_deja_un_caso_a_medias(self):
        partner, oficial = self.sin_caso('A Medias', '61200014')
        with patch.object(type(self.Ruta), '_anotar', side_effect=RuntimeError('x')), \
                self.assertLogs('odoo.addons.dcasa_zona_ataque.models.caso_por_su_cuenta', 'ERROR'):
            mensaje = self.escribe(oficial, self.persona)
        self.assertEqual(mensaje.estado_envio, 'enviado')
        self.assertFalse(self.casos(partner), 'el savepoint deshace el caso a medias')
