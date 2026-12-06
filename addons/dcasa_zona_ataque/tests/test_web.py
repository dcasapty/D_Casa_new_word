"""El pase a la Zona de los clientes de la web que no tienen chat: formularios, carritos y apartados con su celular."""
from datetime import datetime, timedelta

from freezegun import freeze_time

from odoo.tests import tagged

from .common import AHORA
from .common_envios import EnviosCase

PRECIO = 'Hola, ¿cuánto cuesta la cama king y hacen envíos?'


class WebCase(EnviosCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Lead = cls.env['crm.lead']
        cls.Orden = cls.env['sale.order']
        cls.Propuesta = cls.env['dcasa.sofia.propuesta']

    def fechar(self, registro, horas, campo='create_date'):
        """Le pone a ``registro`` la fecha de hace ``horas`` (el reloj congelado no cambia ``create_date`` ni
        ``write_date``: esas las pone la base con su hora)."""
        momento = datetime.fromisoformat(AHORA) - timedelta(hours=horas)
        self.env.flush_all()   # (lo que el ORM aún no escribió volvería a poner la fecha de ahora)
        self.env.cr.execute(f'UPDATE {registro._table} SET {campo} = %s WHERE id = %s', [momento, registro.id])
        registro.invalidate_recordset([campo])
        return registro

    def lead_web(self, descripcion=PRECIO, telefono='+507 6100-3001', horas=30, **extra):
        """Un formulario del sitio: una oportunidad con el medio «website», sin ninguna conversación."""
        medio = self.env['utm.medium']._fetch_or_create_utm_medium('website')
        valores = {'name': 'Contacto desde el sitio', 'type': 'opportunity', 'contact_name': 'Rosa Web',
                   'phone': telefono, 'email_from': 'rosa.web@example.com', 'description': f'<p>{descripcion}</p>',
                   'medium_id': medio.id, **extra}
        return self.fechar(self.Lead.create(valores), horas)

    def caso_de_lead(self, lead):
        return self.Caso.sudo().search([('lead_id', '=', lead.id)])

    def propuestas_de(self, **dominio):
        return self.Propuesta.sudo().search([('tipo', '=', 'pasar_za')] + [(k, '=', v) for k, v in dominio.items()])

    def con_sitio_web(self):
        if 'website_id' not in self.Orden._fields:
            self.skipTest('Sin website_sale no hay carritos.')
        return self.env['website'].search([], limit=1)

    def carrito(self, partner, horas=30, website=None, **extra):
        website = website or self.con_sitio_web()
        orden = self.Orden.create({
            'partner_id': partner.id, 'website_id': website.id,
            'order_line': [(0, 0, {'product_id': self.producto.id, 'product_uom_qty': 1})], **extra})
        return self.fechar(orden, horas, 'write_date')

    def cliente_web(self, nombre='Cliente Carrito', telefono='+507 6100-3006'):
        return self.Partner.create({'name': nombre, 'phone': telefono})


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestFormularioSinChat(WebCase):

    def test_un_formulario_con_intencion_de_compra_pasa_solo_y_no_manda_ningun_mensaje(self):
        lead = self.lead_web()
        self.revisar_y_pasar()
        caso = self.caso_de_lead(lead)
        self.assertTrue(caso.abierto)
        self.assertEqual((caso.motivo_ingreso, caso.origen, caso.ingreso_por, caso.etapa),
                         ('intencion', 'sofia', 'sofia', 'nuevo'))
        self.assertIn('muestra intención de compra', caso.motivo_texto)
        self.assertFalse(caso.conversacion_oficial_id or caso.conversacion_id, 'nunca escribió por WhatsApp')
        ficha = caso.partner_id
        self.assertEqual((ficha.name, ficha.phone, ficha.email, ficha.dcasa_creado_por),
                         ('Rosa Web', '+507 6100-3001', 'rosa.web@example.com', 'zona'))
        self.assertEqual(lead.sudo().dcasa_za_caso_id, caso)
        self.assertEqual(self.Ruta.search([('caso_id', '=', caso.id)]).mapped('hito'), ['entro_zona'],
                         'no llegó por Juan ni pasó a una vendedora')
        propuesta = self.propuestas_de(lead_id=lead.id)
        self.assertEqual((propuesta.estado, propuesta.cola, propuesta.accion, propuesta.conversacion_id),
                         ('aplicada', 'ataque', 'pasar_za', self.env['dcasa.conversacion']))
        self.assertEqual(propuesta.partner_id, ficha)
        self.assertIn('intención de compra', propuesta.motivo)
        self.assertEqual(self.envios(), [], 'pasar a la Zona no manda nada')
        notas = self.Evento.search([('caso_id', '=', caso.id), ('tipo', '=', 'nota')])
        self.assertIn('sitio web sin chat', notas.detalle)
        self.assertEqual(self.Evento.search([('caso_id', '=', caso.id), ('tipo', '=', 'ingreso')]).canal, 'sofia')

    def test_el_primer_mensaje_sale_por_el_qr_como_los_demas_con_su_base_legal(self):
        lead = self.lead_web()
        self.revisar_y_pasar()
        caso = self.caso_de_lead(lead)
        res = self.Caso.with_user(self.persona).za_enviar(caso.id, "Hola Rosa, soy del equipo de D'CASA. ¿Te ayudo?")
        self.assertTrue(res['enviado'])
        envio = self.envios()[-1]
        self.assertEqual((envio['canal'], envio['id_externo']), ('whatsapp_qr', '50761003001'))
        self.assertIn('responde BAJA', envio['texto'])
        asiento = self.env['dcasa.primer.contacto'].search([('partner_id', '=', caso.partner_id.id)])
        self.assertIn('sitio web de D\'CASA', asiento.base_legal)
        self.assertEqual(caso.etapa, 'contactado')

    def test_pasa_con_una_ficha_que_ya_existia_sin_duplicarla(self):
        ficha = self.Partner.create({'name': 'Rosa Antigua', 'phone': '+507 6100-3001'})
        lead = self.lead_web()
        self.revisar_y_pasar()
        caso = self.caso_de_lead(lead)
        self.assertEqual(caso.partner_id, ficha)
        self.assertEqual(self.Partner.search_count([('phone', 'like', '6100-3001')]), 1)

    def test_con_la_ficha_del_formulario_ya_puesta_pasa_con_esa_ficha(self):
        ficha = self.Partner.create({'name': 'Rosa Ficha', 'phone': '+507 6100-3002'})
        lead = self.lead_web(telefono='', partner_id=ficha.id)
        self.revisar_y_pasar()
        self.assertEqual(self.caso_de_lead(lead).partner_id, ficha)

    def test_antes_de_un_dia_sin_movimiento_todavia_no(self):
        lead = self.lead_web(horas=10)
        self.revisar_y_pasar()
        self.assertFalse(self.caso_de_lead(lead))
        self.assertFalse(self.propuestas_de(lead_id=lead.id))
        with freeze_time(datetime.fromisoformat(AHORA) + timedelta(hours=15)):   # ya pasaron 25 horas
            self.revisar_y_pasar()
            self.assertTrue(self.caso_de_lead(lead))

    def test_sin_intencion_de_compra_se_descarta_con_su_porque_y_no_se_repite(self):
        lead = self.lead_web(descripcion='Hola, solo quería saludar')
        self.revisar_y_pasar()
        self.assertFalse(self.caso_de_lead(lead))
        propuesta = self.propuestas_de(lead_id=lead.id)
        self.assertEqual((propuesta.estado, propuesta.accion, propuesta.cola), ('descartada', 'descartar_za', 'ataque'))
        self.assertIn('no mostró intención de compra', propuesta.motivo)
        self.assertFalse(self.Partner.search([('phone', 'like', '6100-3001')]), 'ni se crea la ficha')
        self.revisar_y_pasar()
        self.assertEqual(len(self.propuestas_de(lead_id=lead.id)), 1, 'lo ya decidido no se vuelve a decidir')

    def test_las_senales_que_agrega_gerencia_tambien_cuentan(self):
        lead = self.lead_web(descripcion='¿Aceptan tarjeta?')
        self.revisar_y_pasar()
        self.assertFalse(self.caso_de_lead(lead))
        self.za.senales_extra = 'aceptan tarjeta'
        lead2 = self.lead_web(descripcion='¿Aceptan tarjeta?', telefono='+507 6100-3007')
        self.revisar_y_pasar()
        self.assertTrue(self.caso_de_lead(lead2))

    def test_una_cotizacion_abierta_cuenta_como_intencion(self):
        ficha = self.Partner.create({'name': 'Rosa Cotiza', 'phone': '+507 6100-3008'})
        lead = self.lead_web(descripcion='Hola', telefono='', partner_id=ficha.id)
        self.cotizacion(ficha, lead)
        self.revisar_y_pasar()
        caso = self.caso_de_lead(lead)
        self.assertEqual((caso.motivo_ingreso, caso.cotizacion_id.partner_id), ('cotizacion', ficha))

    def test_sin_un_celular_de_verdad_no_pasa_ni_se_anota(self):
        for telefono in ('', '234-5678', 'no tengo'):
            with self.subTest(telefono=telefono):
                lead = self.lead_web(telefono=telefono)
                self.revisar_y_pasar()
                self.assertFalse(self.caso_de_lead(lead))
                self.assertFalse(self.propuestas_de(lead_id=lead.id))

    def test_a_quien_pidio_que_no_lo_contacten_y_a_los_empleados_nunca(self):
        no_quiere = self.Partner.create({'name': 'No Quiere', 'phone': '+507 6100-3003', 'dcasa_no_contactar': True})
        self.vendedora.partner_id.phone = '+507 6100-3004'
        lead_no = self.lead_web(telefono='', partner_id=no_quiere.id)
        lead_empleada = self.lead_web(telefono='+507 6100-3004')
        self.revisar_y_pasar()
        self.assertFalse(self.caso_de_lead(lead_no) or self.caso_de_lead(lead_empleada))
        self.assertEqual(self.Partner.search_count([('phone', 'like', '6100-3004')]), 1, 'no se crea otra ficha')
        self.assertFalse(self.propuestas_de(lead_id=lead_empleada.id))

    def test_el_que_ya_habla_con_juan_no_es_de_la_web_sin_chat(self):
        ficha = self.Partner.create({'name': 'Con Chat', 'phone': '+507 6100-3005'})
        self.Conversacion.create({'canal': 'whatsapp_cloud', 'id_externo': '50761003005', 'partner_id': ficha.id})
        lead = self.lead_web(telefono='', partner_id=ficha.id)
        self.revisar_y_pasar()
        self.assertFalse(self.caso_de_lead(lead))

    def test_si_una_vendedora_lo_trae_en_sus_pendientes_se_le_deja(self):
        lead = self.lead_web()
        lead.activity_schedule('mail.mail_activity_data_todo', summary='Llamar al cliente', user_id=self.vendedora.id)
        self.revisar_y_pasar()
        self.assertFalse(self.caso_de_lead(lead))
        self.assertFalse(self.propuestas_de(lead_id=lead.id))

    def test_no_pasa_a_quien_no_viene_del_sitio_web(self):
        medio = self.env['utm.medium'].create({'name': 'Referido'})
        lead = self.lead_web(medium_id=medio.id)
        self.revisar_y_pasar()
        self.assertFalse(self.caso_de_lead(lead))

    def test_sin_personas_en_la_zona_nadie_pasa(self):
        lead = self.lead_web()
        (self.persona | self.persona2).write({'active': False})
        self.revisar_y_pasar()
        self.assertFalse(self.caso_de_lead(lead))
        self.assertFalse(self.propuestas_de(lead_id=lead.id))

    def test_a_los_muy_viejos_no_los_pasa_si_gerencia_puso_un_limite_de_dias(self):
        self.za.dias_atras_maximo = 3
        viejo = self.lead_web(horas=24 * 6)
        reciente = self.lead_web(horas=30, telefono='+507 6100-3009')
        self.revisar_y_pasar()
        self.assertFalse(self.caso_de_lead(viejo))
        self.assertTrue(self.caso_de_lead(reciente))

    def test_una_oportunidad_cerrada_o_con_un_caso_ya_no_se_pasa_otra_vez(self):
        lead = self.lead_web()
        self.revisar_y_pasar()
        caso = self.caso_de_lead(lead)
        caso.sudo()._terminar('perdido', motivo='otro')
        self.revisar_y_pasar()
        self.assertEqual(self.Caso.sudo().search_count([('lead_id', '=', lead.id)]), 1)
        perdida = self.lead_web(telefono='+507 6100-3010')
        perdida.action_set_lost()
        self.revisar_y_pasar()
        self.assertFalse(self.caso_de_lead(perdida))

    def test_la_cola_y_el_envio_masivo_lo_ven_como_a_los_demas(self):
        lead = self.lead_web()
        self.revisar_y_pasar()
        caso = self.caso_de_lead(lead)
        cola = self.Caso.with_user(self.gerente).za_cola('todos')
        self.assertIn(caso.id, [c['id'] for c in cola['casos']])
        self.arma_la_lista()
        linea = self.env['dcasa.za.lote.linea'].sudo().search([('caso_id', '=', caso.id)])
        self.assertTrue(linea.texto.startswith("Hola Rosa, soy del equipo de D'CASA."), linea.texto)

    def arma_la_lista(self):
        self.Sofia.sudo()._despues_de_la_manana(None)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestCarritosYApartadosSinChat(WebCase):

    def test_un_carrito_sin_completar_pasa_con_su_cotizacion_a_la_vista(self):
        ficha = self.cliente_web()
        carrito = self.carrito(ficha)
        self.revisar_y_pasar()
        caso = self.Caso.sudo().search([('partner_id', '=', ficha.id)])
        self.assertEqual((caso.motivo_ingreso, caso.cotizacion_id, caso.abierto), ('apartado', carrito, True))
        self.assertFalse(caso.lead_id)
        propuesta = self.propuestas_de(orden_id=carrito.id)
        self.assertEqual((propuesta.estado, propuesta.cola), ('aplicada', 'ataque'))
        self.assertIn('carrito sin completar', propuesta.motivo)
        self.assertEqual(self.envios(), [])

    def test_su_primer_mensaje_dice_que_dejo_su_telefono_en_el_sitio(self):
        ficha = self.cliente_web()
        self.carrito(ficha)
        self.revisar_y_pasar()
        caso = self.Caso.sudo().search([('partner_id', '=', ficha.id)])
        self.Caso.with_user(self.persona).za_enviar(
            caso.id, "Hola, soy del equipo de D'CASA. ¿Te ayudo con tu carrito?")
        asiento = self.env['dcasa.primer.contacto'].search([('partner_id', '=', ficha.id)])
        self.assertIn('sitio web', asiento.base_legal)

    def test_un_carrito_de_hace_menos_de_un_dia_o_de_un_visitante_sin_cuenta_no_pasa(self):
        website = self.con_sitio_web()
        reciente = self.carrito(self.cliente_web('Reciente', '+507 6100-3011'), horas=5)
        publico = self.carrito(website.user_id.partner_id, website=website)
        sin_telefono = self.carrito(self.Partner.create({'name': 'Sin Telefono'}))
        self.revisar_y_pasar()
        for orden in (reciente, publico, sin_telefono):
            self.assertFalse(self.propuestas_de(orden_id=orden.id), orden.partner_id.name)
        clientes = (reciente | publico | sin_telefono).partner_id
        self.assertFalse(self.Caso.sudo().search([('partner_id', 'in', clientes.ids)]))

    def test_un_carrito_vacio_o_ya_confirmado_no_pasa(self):
        confirmada = self.carrito(self.cliente_web('Confirmada', '+507 6100-3012'))
        confirmada.write({'state': 'sale'})
        vacio = self.fechar(self.Orden.create({'partner_id': self.cliente_web('Vacio', '+507 6100-3015').id,
                                               'website_id': self.con_sitio_web().id}), 30, 'write_date')
        self.revisar_y_pasar()
        self.assertFalse(self.propuestas_de(orden_id=confirmada.id) or self.propuestas_de(orden_id=vacio.id))
        self.assertFalse(self.Caso.sudo().search([('partner_id', 'in', (confirmada | vacio).partner_id.ids)]))

    def test_un_apartado_sin_cobrar_pasa(self):
        website = self.con_sitio_web()
        if 'dcasa_apartado_vence' not in self.Orden._fields:
            self.skipTest('Sin website_dcasa no hay apartados.')
        ficha = self.cliente_web('Con Apartado', '+507 6100-3013')
        apartado = self.carrito(ficha, website=website)
        apartado.write({'state': 'sent', 'dcasa_apartado_vence': self.env['dcasa.reparto']._hoy() + timedelta(days=5)})
        self.fechar(apartado, 30, 'write_date')
        self.revisar_y_pasar()
        caso = self.Caso.sudo().search([('partner_id', '=', ficha.id)])
        self.assertEqual((caso.motivo_ingreso, caso.apartado_id), ('apartado', apartado))
        self.assertIn('apartado sin completar', self.propuestas_de(orden_id=apartado.id).motivo)

    def test_el_mismo_cliente_con_formulario_y_carrito_es_un_solo_caso(self):
        ficha = self.cliente_web('Doble Entrada', '+507 6100-3014')
        self.lead_web(telefono='', partner_id=ficha.id)
        self.carrito(ficha)
        self.revisar_y_pasar()
        self.assertEqual(self.Caso.sudo().search_count([('partner_id', '=', ficha.id), ('abierto', '=', True)]), 1)
