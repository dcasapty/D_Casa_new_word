"""Sofía y el WhatsApp de seguimiento (decisión de la dueña, 2026-12-02; ver ``seguimiento_qr.py`` en Conversaciones).

Pasadas las 24 horas de Meta, en vez de «Llámalo», Sofía propone seguir al cliente caliente (o tibio con una cotización
abierta o un apartado) por el número del QR, con todos los frenos del servidor: encendido y conectado, nunca a quien
pidió que no le escribamos, una sola vez si no contestó y no más de los primeros mensajes que quedan hoy (los calientes
primero). Si algo de eso falta, «Llámalo» como siempre.

Sin reloj congelado: el libro de primeros mensajes se fecha con la hora de la base (``create_date``), no con la de
Python; el horario se pone de todo el día para no depender de la hora a la que corran las pruebas.
"""
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo import fields
from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM
from odoo.addons.dcasa_conversaciones.tests.common import JuanCase
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools.convert import convert_file

SALUD_QR = {'ok': True, 'canales': {'whatsapp_qr': {'activo': True, 'configurado': True, 'conectado': True}}}
SALUD_QR_CAIDO = {'ok': True, 'canales': {'whatsapp_qr': {'activo': True, 'configurado': True, 'conectado': False}}}
DIAS = ('dia_domingo', 'dia_lunes', 'dia_martes', 'dia_miercoles', 'dia_jueves', 'dia_viernes', 'dia_sabado')


class SofiaQrCase(JuanCase):
    """Los datos y las ayudas de las pruebas del WhatsApp de seguimiento (las usa también ``test_sofia_auditoria``)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Sofia = cls.env['dcasa.sofia']
        cls.Propuesta = cls.env['dcasa.sofia.propuesta']
        cls.Libro = cls.env['dcasa.primer.contacto']
        cls.producto = cls.env['product.product'].create({'name': 'Cama de prueba Sofía QR', 'list_price': 300.0})

    def setUp(self):
        super().setUp()
        # Todo el día, todos los días: lo que se prueba aquí no depende de la hora (el horario se prueba aparte).
        self.ajustes.write({'horario_inicio': 0.0, 'horario_fin': 23.99, 'qr_seguimiento_activo': True,
                            'qr_minutos_entre_primeros': 0, 'qr_primeros_por_dia': 10, 'qr_dias_sin_repetir': 30,
                            **dict.fromkeys(DIAS, True)})
        if 'horario_fin_domingo' in self.ajustes._fields:
            self.ajustes.horario_fin_domingo = 0.0
        self.worker = self.configurar_worker()
        parche = patch.object(type(self.env['dcasa.juan.cliente']), 'salud', return_value=SALUD_QR)
        self.salud = parche.start()
        self.addCleanup(parche.stop)

    # ------------------------------------------------------------------
    # Datos de prueba
    # ------------------------------------------------------------------

    def cliente(self, nombre, celular, temperatura=CRM.CALIENTE, canal='whatsapp_cloud', horas=30, estado='bot',
                autor='bot', asignada=None, interes='sofá gris'):
        """Un cliente del WhatsApp oficial con su oportunidad; su último mensaje fue hace ``horas`` (30: Meta ya no
        deja escribirle). ``celular``: 8 dígitos de Panamá."""
        ahora = fields.Datetime.now()
        partner = self.Partner.create({'name': nombre, 'phone': f'+507 {celular[:4]}-{celular[4:]}',
                                       'email': f'{celular}@example.com'})
        ultimo = ahora - timedelta(hours=horas)
        conv = self.Conversacion.create({
            'canal': canal, 'id_externo': f'507{celular}' if canal == 'whatsapp_cloud' else f'psid{celular}',
            'partner_id': partner.id, 'estado': estado, 'ultimo_mensaje_cliente': ultimo,
            'ultimo_mensaje_autor': autor, 'ultima_actividad': ultimo,
            'asignada_a': asignada.id if asignada else False})
        lead = self.env['crm.lead'].with_context(dcasa_auto=True).create({
            'name': f'WhatsApp (API oficial): {interes}', 'type': 'opportunity', 'partner_id': partner.id,
            'user_id': self.vendedora.id, 'dcasa_temperatura': temperatura,
            'dcasa_temperatura_motivo': 'pidió cotización'})
        conv.oportunidad_id = lead
        conv.seguimiento_proximo = False
        return partner, conv, lead

    def cotizacion(self, partner, lead, **valores):
        return self.env['sale.order'].create({
            'partner_id': partner.id, 'opportunity_id': lead.id, 'user_id': self.vendedora.id,
            'order_line': [(0, 0, {'product_id': self.producto.id, 'product_uom_qty': 1})], **valores})

    def revisar(self):
        return self.Sofia.sudo()._analizar('boton')

    def propuestas(self, **dominio):
        return self.Propuesta.sudo().search(
            [('estado', '=', 'pendiente')] + [(campo, '=', valor) for campo, valor in dominio.items()])

    def fila(self, propuesta, usuario=None):
        return next(f for f in self.Sofia.with_user(usuario or self.vendedora).panel()['propuestas']
                    if f['id'] == propuesta.id)

    def envios(self):
        return [c.kwargs['json'] for c in self.worker.call_args_list if c.args[1].endswith('/odoo/enviar')]

    def aplicar(self, propuesta, usuario=None, texto=None):
        texto = texto if texto is not None else self.Sofia._texto(propuesta, usuario or self.vendedora)
        return self.Sofia.with_user(usuario or self.vendedora).aplicar(propuesta.id, 'seguir_qr', texto=texto)


@tagged('post_install', '-at_install')
class TestSofiaQr(SofiaQrCase):

    # ------------------------------------------------------------------
    # Lo que propone
    # ------------------------------------------------------------------

    def test_al_caliente_pasadas_las_24_horas_le_propone_seguirlo_por_el_qr_en_vez_de_llamarlo(self):
        partner, conv, lead = self.cliente('Marta Seguimiento', '61004001')
        otro, _conv2, _lead2 = self.cliente('Rita Seguimiento', '61004002')
        self.revisar()
        self.assertEqual(self.salud.call_count, 1, 'al Worker se le pregunta una sola vez por revisión')
        propuesta = self.propuestas(partner_id=partner.id)
        self.assertEqual(len(propuesta), 1, 'un solo mensaje por cliente por revisión')
        self.assertEqual((propuesta.tipo, propuesta.plantilla), ('seguir_qr', 'seguir_qr_interes'))
        self.assertEqual((propuesta.conversacion_id, propuesta.lead_id, propuesta.usuario_id),
                         (conv, lead, self.vendedora))
        self.assertEqual(propuesta.prioridad, 3)
        self.assertFalse(propuesta.pide_datos, 'el primer mensaje por el otro número no pide datos')
        self.assertIn('WhatsApp de seguimiento', propuesta.motivo)
        self.assertEqual(self.propuestas(partner_id=otro.id).tipo, 'seguir_qr')
        self.assertFalse(self.propuestas(tipo='llamar'))
        texto = self.Sofia._texto(propuesta, self.vendedora)
        self.assertTrue(texto.startswith("¡Hola Marta! Soy Vendedora de D'CASA."), texto)
        self.assertIn('por el otro número ya no me deja contestarte', texto)
        self.assertIn('sofá gris', texto)
        self.assertNotIn('BAJA', texto, 'se ve lo que de verdad sale: sin frase de baja')
        self.assertNotIn('$', texto)
        self.assertNotIn('{', texto)
        fila = self.fila(propuesta)
        self.assertEqual(fila['acciones'], ['seguir_qr', 'tarea'])
        self.assertEqual(fila['aviso'], '', 'su canal está cerrado a propósito: no es un aviso')
        self.assertEqual(fila['mensaje'], texto)

    def test_tibio_solo_con_una_cotizacion_abierta_o_un_apartado(self):
        sin_nada, _c1, _l1 = self.cliente('Tibio Sin Nada', '61004011', temperatura=CRM.TIBIO)
        con_cotizacion, _c2, lead2 = self.cliente('Tibio Cotiza', '61004012', temperatura=CRM.TIBIO)
        orden = self.cotizacion(con_cotizacion, lead2)
        con_apartado, _c3, lead3 = self.cliente('Tibio Aparta', '61004013', temperatura=CRM.TIBIO)
        apartado = self.cotizacion(con_apartado, lead3)
        vence = self.env['dcasa.reparto']._hoy() + timedelta(days=5)
        apartado.write({'state': 'sent', 'dcasa_apartado_vence': vence})
        self.revisar()
        self.assertEqual(self.propuestas(partner_id=sin_nada.id).tipo, 'llamar')
        cotiza = self.propuestas(partner_id=con_cotizacion.id)
        self.assertEqual((cotiza.tipo, cotiza.plantilla, cotiza.prioridad), ('seguir_qr', 'seguir_qr_cotizacion', 2))
        self.assertIn(orden.name, self.Sofia._texto(cotiza, self.vendedora))
        aparta = self.propuestas(partner_id=con_apartado.id)
        self.assertEqual((aparta.tipo, aparta.plantilla), ('seguir_qr', 'seguir_qr_apartado'))
        texto = self.Sofia._texto(aparta, self.vendedora)
        self.assertIn(apartado.name, texto)
        self.assertIn(vence.strftime('%d/%m/%Y'), texto)
        self.assertNotIn('$', texto, 'nunca un monto')

    def test_sin_el_qr_o_sin_poder_escribirle_sigue_llamarlo_como_siempre(self):
        partner, _conv, _lead = self.cliente('Pedro Llamar', '61004021')
        casos = (
            ('apagado', lambda: self.ajustes.write({'qr_seguimiento_activo': False})),
            ('desconectado', lambda: setattr(self.salud, 'return_value', SALUD_QR_CAIDO)),
            ('el Worker falla', lambda: setattr(self.salud, 'side_effect', RuntimeError('caído'))),
        )
        for nombre, preparar in casos:
            with self.subTest(caso=nombre):
                preparar()
                self.revisar()
                propuesta = self.propuestas(partner_id=partner.id)
                self.assertEqual(propuesta.tipo, 'llamar')
                self.assertNotIn('WhatsApp de seguimiento', propuesta.motivo, 'igual que antes')
                self.ajustes.qr_seguimiento_activo = True
                self.salud.side_effect = None
                self.salud.return_value = SALUD_QR
        self.assertFalse(self.envios())
        # Con el QR de vuelta, el mismo cliente sí (la prueba no pasaba por otra razón).
        self.revisar()
        self.assertEqual(self.propuestas(partner_id=partner.id).tipo, 'seguir_qr')

    def test_frio_messenger_o_quien_pidio_que_no_nunca_por_el_qr(self):
        frio, conv_frio, lead_frio = self.cliente('Frio Vence', '61004031', temperatura=CRM.FRIO)
        orden = self.cotizacion(frio, lead_frio)
        orden.validity_date = self.env['dcasa.reparto']._hoy()   # su cotización vence: el recordatorio ya no entra
        messenger, _c2, _l2 = self.cliente('Caliente Messenger', '61004032', canal='messenger')
        no_quiere, _c3, _l3 = self.cliente('No Quiere', '61004033')
        no_quiere.dcasa_no_contactar = True
        self.revisar()
        self.assertEqual(self.propuestas(partner_id=frio.id).tipo, 'llamar')
        self.assertEqual(self.propuestas(partner_id=messenger.id).tipo, 'llamar',
                         'a quien escribió por Messenger no se le salta a WhatsApp')
        self.assertFalse(self.propuestas(partner_id=no_quiere.id), 'a quien pidió que no, nada (como siempre)')
        self.assertFalse(self.propuestas(tipo='seguir_qr'))

    def test_si_ya_le_escribimos_primero_y_no_contesto_llamarlo_dice_por_que(self):
        partner, _conv, _lead = self.cliente('Ya Escrita', '61004041')
        self.Conversacion.with_user(self.vendedora)._dcasa_iniciar_en_qr(partner, "Hola, soy Ana de D'CASA.", 'manual')
        self.revisar()
        propuesta = self.propuestas(partner_id=partner.id)
        self.assertEqual(propuesta.tipo, 'llamar')
        self.assertIn('No se le escribe por el WhatsApp de seguimiento', propuesta.motivo)
        self.assertIn('no ha contestado', propuesta.motivo)

    def test_el_tope_del_dia_los_calientes_primero_y_los_demas_a_llamar(self):
        caliente, _c1, _l1 = self.cliente('Caliente Primero', '61004051')
        tibio, _c2, lead2 = self.cliente('Tibio Despues', '61004052', temperatura=CRM.TIBIO)
        self.cotizacion(tibio, lead2)
        # Uno ya salió hoy (desde la ficha de otro cliente): con un tope de 2, queda uno.
        ya, _c3, _l3 = self.cliente('Ya Salio Hoy', '61004053', temperatura=CRM.FRIO)
        self.Conversacion.with_user(self.vendedora)._dcasa_iniciar_en_qr(ya, "Hola, soy Ana de D'CASA.", 'manual')
        self.ajustes.qr_primeros_por_dia = 2
        self.revisar()
        self.assertEqual(self.propuestas(partner_id=caliente.id).tipo, 'seguir_qr', 'el caliente primero')
        llamar = self.propuestas(partner_id=tibio.id)
        self.assertEqual(llamar.tipo, 'llamar')
        self.assertIn('Hoy ya no quedan primeros mensajes', llamar.motivo)
        # Sin cupo, nadie.
        self.ajustes.qr_primeros_por_dia = 1
        self.revisar()
        self.assertFalse(self.propuestas(tipo='seguir_qr'))
        self.assertEqual(self.propuestas(partner_id=caliente.id).tipo, 'llamar')

    def test_con_el_tope_en_cero_no_hay_tope_y_nadie_pasa_a_llamarlo_por_eso(self):
        """``qr_primeros_por_dia = 0`` es SIN TOPE (como en el libro de primeros mensajes): el cupo no se acaba."""
        a, _c1, _l1 = self.cliente('Sin Tope Uno', '61004055')
        b, _c2, lead2 = self.cliente('Sin Tope Dos', '61004056', temperatura=CRM.TIBIO)
        self.cotizacion(b, lead2)
        ya, _c3, _l3 = self.cliente('Ya Salio Sin Tope', '61004057', temperatura=CRM.FRIO)
        self.Conversacion.with_user(self.vendedora)._dcasa_iniciar_en_qr(ya, "Hola, soy Ana de D'CASA.", 'manual')
        self.ajustes.qr_primeros_por_dia = 0
        cupo = self.env['dcasa.sofia']._cupo_qr_de_hoy({
            'ajustes': self.ajustes, 'ahora': fields.Datetime.now(), 'hoy': self.env['dcasa.reparto']._hoy()})
        self.assertGreater(cupo, 10 ** 6)
        self.revisar()
        self.assertEqual(self.propuestas(partner_id=a.id).tipo, 'seguir_qr')
        self.assertEqual(self.propuestas(partner_id=b.id).tipo, 'seguir_qr')
        self.assertFalse([p for p in self.propuestas(tipo='llamar') if 'tope de 0' in (p.motivo or '')])

    def test_si_nadie_lo_necesita_no_se_le_pregunta_al_worker(self):
        self.cliente('Tibio Sin Nada Dos', '61004061', temperatura=CRM.FRIO)
        self.revisar()
        self.salud.assert_not_called()

    def test_en_el_chat_del_qr_que_abrimos_y_no_contesto_no_se_insiste(self):
        """Ni «contestar», ni «su cotización vence», ni «escribirle» en el chat del QR donde le escribimos primero y
        nunca contestó: sería insistir dos veces."""
        partner, oficial, lead = self.cliente('Sin Respuesta', '61004071')
        orden = self.cotizacion(partner, lead)
        orden.validity_date = self.env['dcasa.reparto']._hoy()
        ahora = fields.Datetime.now()
        qr = self.Conversacion.create({
            'canal': 'whatsapp_qr', 'id_externo': '50761004071', 'partner_id': partner.id, 'estado': 'humano',
            'dcasa_iniciada_por': 'equipo', 'dcasa_viene_de_id': oficial.id, 'ultima_actividad': ahora,
            'ultimo_mensaje_autor': 'vendedora', 'asignada_a': self.vendedora.id, 'oportunidad_id': lead.id,
            'traspaso_sin_atender_desde': ahora - timedelta(hours=3)})
        asiento = self.Libro.sudo().create({
            'partner_id': partner.id, 'conversacion_id': qr.id, 'origen_id': oficial.id,
            'usuario_id': self.vendedora.id, 'motivo': 'seguir_qr', 'base_legal': 'Nos escribió por WhatsApp.',
            'celular': '50761004071', 'texto': "Hola, soy Vendedora de D'CASA."})
        # El asiento cuenta porque su mensaje salió (uno que falló o se canceló no frenaría nada).
        self.Mensaje.create({
            'conversacion_id': qr.id, 'id_mensaje': 'sofia.qr.1', 'direccion': 'saliente', 'autor': 'vendedora',
            'tipo': 'mensaje', 'texto': "Hola, soy Vendedora de D'CASA.", 'ts': ahora, 'estado_envio': 'enviado',
            'usuario_id': self.vendedora.id, 'dcasa_primer_contacto_id': asiento.id})
        self.revisar()
        self.assertFalse(self.Propuesta.sudo().search([('conversacion_id', '=', qr.id)]))
        propuesta = self.propuestas(partner_id=partner.id)
        self.assertEqual((propuesta.tipo, propuesta.conversacion_id), ('llamar', oficial))
        self.assertIn('no ha contestado', propuesta.motivo)
        # Cuando contesta por ahí, es una conversación como cualquiera.
        qr.write({'ultimo_mensaje_cliente': ahora - timedelta(hours=3), 'ultimo_mensaje_autor': 'cliente'})
        self.revisar()
        self.assertTrue(self.Propuesta.sudo().search([('conversacion_id', '=', qr.id), ('estado', '=', 'pendiente')]))

    # ------------------------------------------------------------------
    # Aprobar
    # ------------------------------------------------------------------

    def test_aprobar_le_escribe_por_el_qr_queda_en_el_libro_y_abre_ese_chat(self):
        partner, oficial, lead = self.cliente('Ana Aprobada', '61004081', estado='humano', autor='cliente',
                                              asignada=self.vendedora)
        self.revisar()
        propuesta = self.propuestas(partner_id=partner.id)
        self.assertEqual(propuesta.tipo, 'seguir_qr', 'esperaba respuesta por el oficial y ya no se puede')
        resultado = self.aplicar(propuesta)
        self.assertEqual(resultado['resultado'], 'Enviado por el WhatsApp de seguimiento.')
        qr = self.Conversacion.browse(resultado['conversacion_id'])
        self.assertEqual(resultado['accion']['params'], {'conversacion_id': qr.id})
        self.assertEqual((qr.canal, qr.id_externo, qr.partner_id), ('whatsapp_qr', '50761004081', partner))
        self.assertEqual((qr.dcasa_iniciada_por, qr.dcasa_viene_de_id, qr.oportunidad_id), ('equipo', oficial, lead))
        envio, = self.envios()
        self.assertEqual((envio['canal'], envio['id_externo']), ('whatsapp_qr', '50761004081'))
        self.assertEqual(envio['texto'].count('BAJA'), 0, 'ya no lleva la frase de baja')
        libro = self.Libro.search([('partner_id', '=', partner.id)])
        self.assertEqual((len(libro), libro.motivo, libro.usuario_id, libro.origen_id),
                         (1, 'seguir_qr', self.vendedora, oficial))
        self.assertEqual((propuesta.estado, propuesta.accion, propuesta.resuelta_por),
                         ('aplicada', 'seguir_qr', self.vendedora))
        # La revisión siguiente no le propone nada más hoy: ni otro mensaje ni «Llámalo».
        self.revisar()
        self.assertFalse(self.propuestas(partner_id=partner.id))
        # Al día siguiente, si no contestó, «Llámalo», con el porqué (y nunca otro primer mensaje en esos días).
        with freeze_time(fields.Datetime.now() + timedelta(hours=25)):
            self.revisar()
            llamar = self.propuestas(partner_id=partner.id)
        self.assertEqual(llamar.tipo, 'llamar')
        self.assertIn('no ha contestado', llamar.motivo)

    def test_un_doble_clic_no_le_escribe_dos_veces(self):
        partner, _conv, _lead = self.cliente('Doble Clic QR', '61004091')
        self.revisar()
        propuesta = self.propuestas(partner_id=partner.id)
        self.aplicar(propuesta)
        segunda = self.aplicar(propuesta)
        self.assertTrue(segunda['ya_estaba'])
        self.assertEqual(len(self.envios()), 1)
        self.assertEqual(self.Libro.search_count([('partner_id', '=', partner.id)]), 1)
        with self.assertRaises(UserError):   # otra persona: ya se resolvió
            self.aplicar(propuesta, usuario=self.gerente)
        self.assertEqual(len(self.envios()), 1)

    def test_al_aprobar_revisa_otra_vez(self):
        volvio, oficial, _l1 = self.cliente('Volvio A Escribir', '61004101')
        no_quiere, _c2, _l2 = self.cliente('Ya No Quiere', '61004102')
        self.revisar()
        p_volvio = self.propuestas(partner_id=volvio.id)
        p_no_quiere = self.propuestas(partner_id=no_quiere.id)
        self.assertEqual((p_volvio.tipo, p_no_quiere.tipo), ('seguir_qr', 'seguir_qr'))
        oficial.ultimo_mensaje_cliente = fields.Datetime.now() - timedelta(minutes=20)
        no_quiere.dcasa_no_contactar = True
        for propuesta, motivo in ((p_volvio, 'Volvió a escribir'), (p_no_quiere, 'no lo contacten')):
            with self.subTest(motivo=motivo):
                resultado = self.aplicar(propuesta)
                self.assertTrue(resultado['ya_no_hace_falta'])
                self.assertIn(motivo, resultado['resultado'])
                self.assertEqual(propuesta.estado, 'vencida')
        self.assertFalse(self.envios())
        self.assertFalse(self.Libro.search_count([]))

    def test_con_el_qr_caido_la_tarjeta_dice_por_que_y_no_ofrece_enviar(self):
        partner, _conv, lead = self.cliente('Qr Caido', '61004111')
        self.revisar()
        propuesta = self.propuestas(partner_id=partner.id)
        self.salud.return_value = SALUD_QR_CAIDO
        fila = self.fila(propuesta)
        self.assertEqual(fila['acciones'], ['tarea'])
        self.assertIn('no está conectado', fila['aviso'])
        with self.assertRaisesRegex(UserError, 'no está conectado'):
            self.aplicar(propuesta)
        self.assertEqual(propuesta.estado, 'pendiente')
        self.assertFalse(self.envios())
        # La tarea sí (con el mensaje que proponía Sofía en la nota).
        self.Sofia.with_user(self.vendedora).aplicar(propuesta.id, 'tarea', texto='Hola, ¿seguimos?')
        self.assertEqual(len(lead.activity_ids), 1)
        self.assertEqual(propuesta.accion, 'tarea')

    def test_descartado_vuelve_a_los_dias_de_lo_descartado_y_no_a_los_del_seguimiento(self):
        """Los «días sin volver a escribirle primero» (30) son solo para cuando el mensaje SALIÓ por el QR (lo dice el
        libro). Descartar la tarjeta la esconde los días de «lo descartado no vuelve en» (7), como a las demás
        (auditoría, 2026-12-03); mientras tanto, «Llámalo»."""
        partner, _conv, _lead = self.cliente('Descarta Qr', '61004121')
        self.revisar()
        self.Sofia.with_user(self.vendedora).descartar(self.propuestas(partner_id=partner.id).id)
        ahora = fields.Datetime.now()
        for dias, tipo in ((3, 'llamar'), (8, 'seguir_qr')):
            with self.subTest(dias=dias), freeze_time(ahora + timedelta(days=dias)):
                self.revisar()
                self.assertEqual(self.propuestas(partner_id=partner.id).tipo, tipo)

    def test_con_cero_dias_sin_repetir_sofia_sigue_proponiendo_con_su_propio_criterio(self):
        """«Días sin volver a escribirle primero» = 0 es «sin espera» (2026-12-11): Sofía no se rompe ni se queda sin
        criterio (usa sus 30 de siempre para no repetir lo que ya salió por el QR) y la aprobación sale."""
        partner, _conv, _lead = self.cliente('Cero Dias Qr', '61004122')
        self.ajustes.qr_dias_sin_repetir = 0
        self.revisar()
        propuesta = self.propuestas(partner_id=partner.id)
        self.assertEqual(propuesta.tipo, 'seguir_qr')
        self.aplicar(propuesta)
        self.assertEqual(len(self.envios()), 1)
        self.revisar()
        self.assertFalse(self.propuestas(partner_id=partner.id), 'ya salió por el QR: no se le propone lo mismo hoy')

    # ------------------------------------------------------------------
    # Las plantillas nuevas
    # ------------------------------------------------------------------

    def test_las_plantillas_nuevas_se_crean_al_actualizar_sin_pisar_las_que_cambio_gerencia(self):
        cambiada = self.env.ref('dcasa_sofia.plantilla_seguimiento_interes')
        cambiada.texto = 'Hola {nombre}, soy {vendedora}.'
        self.env.ref('dcasa_sofia.plantilla_seguir_qr_apartado').unlink()
        convert_file(self.env, 'dcasa_sofia', 'data/plantillas.xml', {}, mode='update')
        nueva = self.env.ref('dcasa_sofia.plantilla_seguir_qr_apartado', raise_if_not_found=False)
        self.assertTrue(nueva, 'un registro nuevo se crea al actualizar aunque el archivo sea noupdate')
        self.assertEqual(nueva.clave, 'seguir_qr_apartado')
        self.assertEqual(cambiada.texto, 'Hola {nombre}, soy {vendedora}.')
        for clave in ('seguir_qr_cotizacion', 'seguir_qr_apartado', 'seguir_qr_interes'):
            texto = self.env['dcasa.sofia.plantilla']._textos()[clave]
            self.assertIn("D'CASA", texto)
            self.assertIn('{vendedora}', texto)
            self.assertIn('por el otro número', texto)
            self.assertNotRegex(texto.lower(), r'remate|corre|\$|precio')
