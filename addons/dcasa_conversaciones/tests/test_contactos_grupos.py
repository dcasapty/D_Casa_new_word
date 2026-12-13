"""Grupos de contactos, tablero y olas de invitación (2026-12-12).

Pedido del dueño: separar a quien compró, cotizó o solo escribió e invitar por olas pequeñas más adelante. Hoy NO se
envía nada:
estas pruebas comprueban el orden, las exclusiones (No contactar, socios, repetidos en olas…) y que no sale ningún
mensaje."""
from datetime import timedelta

from odoo import fields
from odoo.addons.dcasa_socios.tests.common import SociosCommon
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from ..models.contacto_ola import PARAMETRO_TAMANO, TAMANO_DE_FABRICA, TAMANO_MAXIMO
from .common import JuanCase

SIN = {'dcasa_sin_duplicados': True}


class ContactosCase(JuanCase, SociosCommon):

    def ficha(self, nombre, celular=None, correo=None, **extra):
        valores = {'name': nombre, **extra}
        if celular:
            valores['phone'] = celular
        if correo:
            valores['email'] = correo
        return self.env['res.partner'].with_context(**SIN).create(valores)

    def cotizacion(self, ficha, hace_dias=0, estado=None):
        orden = self.env['sale.order'].create({
            'partner_id': ficha.id, 'date_order': fields.Datetime.now() - timedelta(days=hace_dias)})
        if estado:
            orden.write({'state': estado})
        return orden

    def calcular(self):
        return self.env['res.partner']._dcasa_recalcular_grupos()

    def preparar(self, usuario=None, **valores):
        valores.setdefault('tamano', 50)
        asistente = self.env['dcasa.invitacion.ola.asistente'].with_user(usuario or self.env.user).create(valores)
        accion = asistente.action_preparar()
        return self.env['dcasa.invitacion.ola'].with_user(usuario or self.env.user).browse(accion['res_id'])

    def setUp(self):
        super().setUp()
        # Los que SÍ pueden entrar a una ola, en el orden en que deben salir.
        self.compro1 = self.ficha('Cora Compró', '6888-0001', 'cora@x.com')
        self.factura(self.compro1)
        self.compro2 = self.ficha('Carlos Compró', '6888-0002')
        self.factura(self.compro2)
        self.sin_pagar = self.ficha('Samuel Sinpagar', '6888-0006')
        self.factura(self.sin_pagar, pagar=False)
        self.cotizo2 = self.ficha('Quela Cotizó', '6888-0004')
        self.cotizacion(self.cotizo2, hace_dias=2)
        self.cotizo1 = self.ficha('Quino Cotizó', '6888-0003')
        self.cotizacion(self.cotizo1, hace_dias=10)
        self.cancelada = self.ficha('Cande Cancelada', '6888-0005')
        self.cotizacion(self.cancelada, hace_dias=20, estado='cancel')
        self.lead = self.ficha('Lea Lead', '6888-0008')
        self.env['crm.lead'].create({'name': 'Interés de Lea', 'partner_id': self.lead.id})
        conv, _, _ = self.registrar('Hola, ¿tienen camas?', id_externo='50768880007', nombre='Eva Escribió')
        self.escribio = conv.partner_id
        # Nunca entran a una ola.
        self.nadie = self.ficha('Nadia Nadie', '6888-0009')
        self.no_contactar = self.ficha('Nico Nocontactar', '6888-0011')
        self.factura(self.no_contactar)
        self.no_contactar.dcasa_no_contactar = True
        self.socia = self.ficha('Sara Socia', '6888-0012')
        self.factura(self.socia)
        self.socia._dcasa_asegurar_ficha()
        self.socia.write({'dcasa_pin_hash': 'hash-de-prueba', 'dcasa_pin_cambiado_en': fields.Datetime.now()})
        self.empresa = self.ficha('Compradora S.A.', '6888-0014', is_company=True)
        self.factura(self.empresa)
        self.sin_medios = self.ficha('Sin Medios')
        self.cotizacion(self.sin_medios)
        self.archivada = self.ficha('Archi Vada', '6888-0015')
        self.factura(self.archivada)
        self.archivada.active = False
        self.debe = self.ficha('Dani Debe', '6888-0013')
        factura = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': self.debe.id,
            'invoice_date': fields.Date.today() - timedelta(days=60),
            'invoice_date_due': fields.Date.today() - timedelta(days=30),
            'invoice_line_ids': [(0, 0, {'product_id': self.producto.id, 'quantity': 1, 'price_unit': 50.0})]})
        factura.action_post()
        self.entran = [self.compro1, self.compro2, self.sin_pagar, self.cotizo2, self.cotizo1, self.cancelada,
                       self.lead, self.escribio]
        self.calcular()


@tagged('post_install', '-at_install')
class TestGruposDeContactos(ContactosCase):

    def test_cada_ficha_cae_en_su_grupo(self):
        self.assertEqual(self.compro1.dcasa_grupo_contacto, 'compro')
        self.assertEqual(self.compro2.dcasa_grupo_contacto, 'compro')
        self.assertEqual(self.cotizo1.dcasa_grupo_contacto, 'cotizo')
        self.assertEqual(self.cancelada.dcasa_grupo_contacto, 'cotizo', 'una cotización cancelada también es cotizar')
        self.assertEqual(self.sin_pagar.dcasa_grupo_contacto, 'cotizo', 'una factura sin pagar no es compra pagada')
        self.assertEqual(self.escribio.dcasa_grupo_contacto, 'escribio')
        self.assertEqual(self.lead.dcasa_grupo_contacto, 'escribio', 'una oportunidad del CRM también es escribir')
        self.assertEqual(self.nadie.dcasa_grupo_contacto, 'sin_contacto')

    def test_compro_gana_aunque_tambien_cotizo_y_escribio(self):
        self.cotizacion(self.compro1)
        self.env['crm.lead'].create({'name': 'Otra', 'partner_id': self.compro1.id})
        self.calcular()
        self.assertEqual(self.compro1.dcasa_grupo_contacto, 'compro')

    def test_una_factura_pagada_de_otro_no_cuenta(self):
        self.assertNotEqual(self.cotizo1.dcasa_grupo_contacto, 'compro')

    def test_la_direccion_de_entrega_cuenta_para_su_cliente(self):
        direccion = self.ficha('Entrega de Nadia', parent_id=self.nadie.id, type='delivery')
        self.env['crm.lead'].create({'name': 'Desde la dirección', 'partner_id': direccion.id})
        self.calcular()
        self.assertEqual(self.nadie.dcasa_grupo_contacto, 'escribio')
        self.assertFalse(direccion.dcasa_grupo_contacto, 'la dirección no es una ficha')

    def test_usuarios_empleados_empresa_propia_y_archivadas_no_tienen_grupo(self):
        self.assertFalse(self.vendedora.partner_id.dcasa_grupo_contacto)
        self.assertFalse(self.env.company.partner_id.dcasa_grupo_contacto)
        self.assertFalse(self.archivada.dcasa_grupo_contacto)

    def test_socio_es_quien_eligio_su_pin_incluso_si_llega_por_sql(self):
        self.assertTrue(self.socia.dcasa_es_socio)
        self.assertFalse(self.nadie.dcasa_es_socio)
        self.env.cr.execute("UPDATE res_partner SET dcasa_pin_hash = 'x' WHERE id = %s", [self.nadie.id])
        self.nadie.invalidate_recordset()
        self.calcular()
        self.assertTrue(self.nadie.dcasa_es_socio)

    def test_quien_compra_recibe_codigo_solo_pero_no_es_socio_hasta_elegir_su_pin(self):
        self.assertTrue(self.compro1.dcasa_socio_codigo, 'al pagarse su factura recibió su código y sus puntos')
        self.assertFalse(self.compro1.dcasa_es_socio)
        self.assertIn(self.compro1, self.preparar(tamano=50).partner_ids)

    def test_recalcular_dos_veces_no_cambia_nada_la_segunda(self):
        segunda = self.calcular()
        self.assertEqual(segunda['cambiadas'], 0)
        self.assertGreater(segunda['fichas'], 8)

    def test_cambia_de_grupo_cuando_cambia_lo_que_hizo(self):
        self.assertEqual(self.nadie.dcasa_grupo_contacto, 'sin_contacto')
        self.cotizacion(self.nadie)
        self.calcular()
        self.assertEqual(self.nadie.dcasa_grupo_contacto, 'cotizo')
        self.factura(self.nadie)
        self.calcular()
        self.assertEqual(self.nadie.dcasa_grupo_contacto, 'compro')

    def test_la_ultima_actividad_es_la_de_lo_que_lo_puso_en_su_grupo(self):
        self.assertAlmostEqual(
            self.cotizo2.dcasa_ultima_actividad, fields.Datetime.now() - timedelta(days=2), delta=timedelta(minutes=5))
        self.assertFalse(self.nadie.dcasa_ultima_actividad)

    def test_los_grupos_se_filtran_y_agrupan_en_la_lista_de_contactos(self):
        Partner = self.env['res.partner']
        compraron = Partner.search([('dcasa_grupo_contacto', '=', 'compro')])
        self.assertTrue({self.compro1, self.compro2, self.no_contactar, self.socia, self.empresa} <= set(compraron))
        grupos = dict(Partner._read_group([('dcasa_grupo_contacto', '!=', False)], ['dcasa_grupo_contacto'],
                                          ['__count']))
        self.assertGreaterEqual(grupos['compro'], 5)
        self.assertEqual(Partner.search_count([('dcasa_es_socio', '=', True), ('id', '=', self.socia.id)]), 1)

    def test_solo_gerencia_ve_los_campos_de_la_herramienta(self):
        self.assertEqual(self.compro1.with_user(self.gerente).dcasa_grupo_contacto, 'compro')
        with self.assertRaises(AccessError):
            self.compro1.with_user(self.vendedora).dcasa_grupo_contacto  # noqa: B018
        with self.assertRaises(AccessError):
            self.compro1.with_user(self.vendedora).dcasa_ola_invitacion  # noqa: B018

    def test_solo_gerencia_recalcula(self):
        with self.assertRaises(AccessError):
            self.env['res.partner'].with_user(self.vendedora)._dcasa_recalcular_grupos()
        self.assertTrue(self.env['res.partner'].with_user(self.gerente)._dcasa_recalcular_grupos())

    def test_el_cron_recalcula_como_el_sistema(self):
        self.nadie.invalidate_recordset()
        self.cotizacion(self.nadie)
        self.env['res.partner']._cron_recalcular_grupos()
        self.assertEqual(self.nadie.dcasa_grupo_contacto, 'cotizo')


@tagged('post_install', '-at_install')
class TestTableroDeContactos(ContactosCase):

    def fila(self, grupo):
        self.env['res.partner'].flush_model()
        self.env['dcasa.contacto.tablero'].invalidate_model()  # su id sale del grupo: sin esto se lee lo viejo
        return self.env['dcasa.contacto.tablero'].search([('grupo', '=', grupo)])

    def test_cuenta_por_grupo_y_el_total(self):
        compro = self.fila('compro')
        self.assertGreaterEqual(compro.total, 5)
        self.assertEqual(compro.socios, 1, 'Sara Socia')
        self.assertGreaterEqual(compro.sin_reclamar, 4, 'quien compra tiene código y puntos sin haber elegido su PIN')
        self.assertGreaterEqual(compro.no_contactar, 1, 'Nico')
        self.assertEqual(self.fila('sin_contacto').total >= 1, True)
        total = self.fila('total')
        grupos = sum(self.fila(g).total for g in ('compro', 'cotizo', 'escribio', 'sin_contacto'))
        self.assertEqual(total.total, grupos)
        self.assertEqual(total.socios + total.no_socios, total.total)

    def test_disponibles_es_lo_que_entraria_a_una_ola(self):
        total = self.fila('total')
        self.assertEqual(total.disponibles, len(self.entran))
        self.assertEqual(self.fila('compro').disponibles, 2)
        self.assertEqual(self.fila('sin_contacto').disponibles, 0)
        ola = self.preparar(tamano=3)
        self.assertEqual(self.fila('total').disponibles, len(self.entran) - 3)
        self.assertEqual(self.fila('total').invitados, ola.cantidad)

    def test_no_muestra_nombres_ni_datos_de_nadie(self):
        campos = self.env['dcasa.contacto.tablero']._fields
        self.assertFalse([n for n, c in campos.items() if c.comodel_name == 'res.partner'])
        self.assertFalse({'name', 'phone', 'email'} & set(campos))

    def test_dice_cuando_se_calculo(self):
        self.assertTrue(self.fila('total').calculado_en)

    def test_gerencia_recalcula_con_el_boton_y_la_vendedora_ni_lo_ve(self):
        accion = self.env['dcasa.contacto.tablero'].with_user(self.gerente).action_recalcular()
        self.assertEqual(accion['params']['type'], 'success')
        with self.assertRaises(AccessError):
            self.env['dcasa.contacto.tablero'].with_user(self.vendedora).search([])
        with self.assertRaises(AccessError):
            self.env['dcasa.contacto.tablero'].with_user(self.vendedora).action_recalcular()

    def test_ver_las_fichas_del_grupo_abre_los_contactos(self):
        accion = self.fila('cotizo').with_user(self.gerente).action_ver_fichas()
        self.assertEqual(accion['res_model'], 'res.partner')
        self.assertIn(('dcasa_grupo_contacto', '=', 'cotizo'), accion['domain'])


@tagged('post_install', '-at_install')
class TestOlasDeInvitacion(ContactosCase):

    def test_el_orden_es_compro_cotizo_escribio_y_los_mas_recientes_primero(self):
        ola = self.preparar(tamano=2)
        self.assertEqual(ola.partner_ids, self.compro1 + self.compro2)
        ola.motivo_deshacer = 'prueba del orden'
        ola.action_deshacer()
        ola = self.preparar(tamano=4)
        self.assertEqual(ola.partner_ids, self.compro1 + self.compro2 + self.sin_pagar + self.cotizo2)
        self.assertEqual((ola.cantidad_compro, ola.cantidad_cotizo, ola.cantidad_escribio), (2, 2, 0))
        ola.motivo_deshacer = 'otra vez'
        ola.action_deshacer()
        ola = self.preparar(tamano=50)
        self.assertEqual(ola.partner_ids, sum(self.entran, self.env['res.partner']))
        self.assertEqual((ola.cantidad_compro, ola.cantidad_cotizo, ola.cantidad_escribio), (2, 4, 2))
        self.assertEqual(ola.cantidad, 8)

    def test_nunca_entran_no_contactar_socios_empresas_archivadas_ni_sin_medios(self):
        ola = self.preparar(tamano=1000)
        for ficha in (self.no_contactar, self.socia, self.empresa, self.sin_medios, self.archivada, self.nadie,
                      self.debe):
            self.assertFalse(ficha.dcasa_ola_invitacion, ficha.name)
            self.assertNotIn(ficha, ola.partner_ids)

    def test_un_socio_suspendido_tampoco_entra(self):
        self.env.cr.execute("UPDATE res_partner SET dcasa_socio_estado = 'suspendido' WHERE id = %s", [self.compro2.id])
        self.compro2.invalidate_recordset()
        ola = self.preparar(tamano=1000)
        self.assertNotIn(self.compro2, ola.partner_ids)
        self.assertIn(self.compro1, ola.partner_ids)

    def test_las_empresas_y_los_que_deben_entran_solo_si_se_pide(self):
        ola = self.preparar(tamano=1000, con_empresas=True, sin_deuda=False)
        self.assertIn(self.empresa, ola.partner_ids)
        self.assertIn(self.debe, ola.partner_ids)
        self.assertNotIn(self.no_contactar, ola.partner_ids, 'No contactar no se salta nunca')
        self.assertNotIn(self.socia, ola.partner_ids)

    def test_la_factura_de_hoy_en_panama_no_es_deuda_vencida_aunque_en_utc_ya_sea_manana(self):
        """De 7 p. m. a medianoche de Panamá ya es mañana en UTC: manda la fecha de Panamá (con la de UTC, a esas horas,
        quien acababa de comprar a crédito quedaba fuera como si debiera)."""
        hoy = fields.Date.context_today(self.env['res.partner'].with_context(tz='America/Panama'))
        de_hoy = self.ficha('Hilda Hoy', '6888-0021')
        de_ayer = self.ficha('Yago Ayer', '6888-0022')
        for ficha, vence in ((de_hoy, hoy), (de_ayer, hoy - timedelta(days=1))):
            self.env['account.move'].create({
                'move_type': 'out_invoice', 'partner_id': ficha.id, 'invoice_date': vence, 'invoice_date_due': vence,
                'invoice_line_ids': [(0, 0, {'product_id': self.producto.id, 'quantity': 1, 'price_unit': 50.0})],
            }).action_post()
        self.calcular()
        ola = self.preparar(tamano=1000)
        self.assertIn(de_hoy, ola.partner_ids, 'vence hoy en Panamá: todavía no está vencida')
        self.assertNotIn(de_ayer, ola.partner_ids, 'venció ayer en Panamá: sí debe')

    def test_no_se_repite_a_los_ya_invitados(self):
        primera = self.preparar(tamano=3)
        segunda = self.preparar(tamano=3)
        self.assertFalse(primera.partner_ids & segunda.partner_ids)
        self.assertEqual(segunda.numero, primera.numero + 1)
        self.assertEqual(segunda.name, f'Ola {segunda.numero}')
        tercera = self.preparar(tamano=1000)
        self.assertEqual(len(primera.partner_ids | segunda.partner_ids | tercera.partner_ids), len(self.entran))
        with self.assertRaisesRegex(UserError, 'No hay a quién invitar'):
            self.preparar(tamano=10)

    def test_solo_los_grupos_elegidos(self):
        ola = self.preparar(tamano=50, con_compro=False, con_cotizo=False)
        self.assertEqual(ola.partner_ids, self.lead + self.escribio)
        with self.assertRaisesRegex(UserError, 'al menos un grupo'):
            self.preparar(con_compro=False, con_cotizo=False, con_escribio=False)

    def test_deshacer_pide_motivo_libera_las_fichas_y_no_borra_la_ola(self):
        ola = self.preparar(tamano=3)
        fichas = ola.partner_ids
        with self.assertRaisesRegex(UserError, 'Escribe por qué'):
            ola.action_deshacer()
        ola.motivo_deshacer = 'me equivoqué de tamaño'
        ola.action_deshacer()
        self.assertEqual(ola.estado, 'deshecha')
        self.assertTrue(ola.deshecha_en)
        self.assertEqual(ola.deshecha_por_id, self.env.user)
        self.assertFalse(ola.partner_ids)
        self.assertFalse(fichas.mapped('dcasa_ola_invitacion'))
        with self.assertRaisesRegex(UserError, 'ya está deshecha'):
            ola.action_deshacer()
        # Quedan libres para otra ola, y el número de la deshecha no se reutiliza.
        nueva = self.preparar(tamano=3)
        self.assertEqual(nueva.partner_ids, fichas)
        self.assertEqual(nueva.numero, ola.numero + 1)

    def test_una_ola_no_se_edita_ni_se_borra(self):
        ola = self.preparar(tamano=2)
        ola.nota = 'primera prueba'
        self.assertEqual(ola.nota, 'primera prueba')
        with self.assertRaises(UserError):
            ola.with_user(self.gerente).write({'cantidad': 99})
        with self.assertRaises(UserError):
            ola.unlink()

    def test_no_envia_nada(self):
        correos = self.env['mail.mail'].search_count([])
        mensajes = self.env['dcasa.mensaje'].search_count([])
        envios = self.env['dcasa.whatsapp.envio'].search_count([])
        notas = self.env['mail.message'].search_count([('model', '=', 'res.partner')])
        self.configurar_worker().reset_mock()
        ola = self.preparar(tamano=1000)
        self.assertTrue(ola.cantidad)
        self.assertEqual(self.env['mail.mail'].search_count([]), correos)
        self.assertEqual(self.env['dcasa.mensaje'].search_count([]), mensajes)
        self.assertEqual(self.env['dcasa.whatsapp.envio'].search_count([]), envios)
        self.assertEqual(self.env['mail.message'].search_count([('model', '=', 'res.partner')]), notas)

    def test_si_despues_pide_no_contactar_la_ola_lo_dice_y_no_lo_invita(self):
        ola = self.preparar(tamano=3)
        self.assertEqual(ola.invitables, 3)
        self.compro1.dcasa_no_contactar = True
        ola.invalidate_recordset()
        self.assertEqual(ola.invitables, 2)
        self.assertNotIn(self.compro1, ola._invitables())

    def test_el_tamano_va_de_1_a_el_tope_y_se_puede_guardar_como_el_de_siempre(self):
        for malo in (0, -5, TAMANO_MAXIMO + 1):
            with self.assertRaisesRegex(UserError, 'va de 1 a'):
                self.preparar(tamano=malo)
        self.assertEqual(self.env['dcasa.invitacion.ola.asistente'].create({}).tamano, TAMANO_DE_FABRICA)
        self.preparar(tamano=7, guardar_tamano=True)
        self.assertEqual(self.env['ir.config_parameter'].sudo().get_param(PARAMETRO_TAMANO), '7')
        self.assertEqual(self.env['dcasa.invitacion.ola.asistente'].create({}).tamano, 7)
        self.env['ir.config_parameter'].sudo().set_param(PARAMETRO_TAMANO, 'no es un número')
        self.assertEqual(self.env['dcasa.invitacion.ola.asistente'].create({}).tamano, TAMANO_DE_FABRICA)

    def test_el_asistente_dice_que_entraria_antes_de_marcar(self):
        asistente = self.env['dcasa.invitacion.ola.asistente'].create({'tamano': 3})
        self.assertIn('2 compraron', asistente.entrarian)
        self.assertIn('1 cotizaron', asistente.entrarian)
        self.assertEqual(self.env['res.partner'].search_count([('dcasa_ola_invitacion', '!=', False)]), 0)

    def test_solo_gerencia_prepara_y_deshace(self):
        with self.assertRaises(AccessError):
            self.preparar(usuario=self.vendedora)
        with self.assertRaises(AccessError):
            self.preparar(usuario=self.interno)
        ola = self.preparar(usuario=self.gerente, tamano=2)
        self.assertEqual(ola.cantidad, 2)
        with self.assertRaises(AccessError):
            self.env['dcasa.invitacion.ola'].with_user(self.vendedora).search([])
        ola.motivo_deshacer = 'prueba'
        ola.with_user(self.gerente).action_deshacer()
        self.assertEqual(ola.estado, 'deshecha')

    def test_el_marcado_no_deja_el_tamano_pasarse_aunque_haya_mas(self):
        ola = self.preparar(tamano=5)
        self.assertEqual(ola.cantidad, 5)
        self.assertEqual(self.env['res.partner'].search_count([('dcasa_ola_invitacion', '=', ola.id)]), 5)

    def test_una_ficha_unida_conserva_la_marca_de_su_ola(self):
        """La fusión de contactos copia los datos propios de D'CASA a la ficha que queda si no los tenía."""
        ola = self.preparar(tamano=2)
        marcada = ola.partner_ids[0]
        otra = self.ficha('Otra Ficha', '6888-0090', 'unidas@x.com')
        marcada.with_context(**SIN).email = 'unidas@x.com'
        self.env['base.partner.merge.automatic.wizard'].create({
            'partner_ids': [(6, 0, (marcada + otra).ids)], 'dst_partner_id': otra.id}).action_merge()
        self.assertFalse(marcada.exists())
        self.assertEqual(otra.dcasa_ola_invitacion, ola)


@tagged('post_install', '-at_install')
class TestBrianLeeLosGrupos(ContactosCase):
    """Brian (y el MCP) lee los mismos conteos del tablero, solo Gerencia, sin nombres y sin enviar nada."""

    def brian(self, usuario, argumentos=None):
        return self.env['brian.herramientas'].with_user(usuario).ejecutar('grupos_de_contactos', argumentos or {})

    def test_gerencia_la_ve_y_es_de_lectura(self):
        catalogo = {e['name']: e for e in self.env['brian.herramientas'].with_user(self.gerente).catalogo()}
        self.assertEqual(catalogo['grupos_de_contactos']['nivel'], 'lectura')
        for usuario in (self.vendedora, self.interno):
            visibles = {e['name'] for e in self.env['brian.herramientas'].with_user(usuario).catalogo()}
            self.assertNotIn('grupos_de_contactos', visibles)

    def test_devuelve_los_conteos_del_tablero_sin_datos_de_nadie(self):
        ola = self.preparar(tamano=3, nota='la primera')
        respuesta = self.brian(self.gerente)
        self.assertTrue(respuesta['ok'], respuesta)
        datos = respuesta['datos']
        self.assertEqual(datos['grupos']['Compró']['disponibles_para_invitar'], 0)
        self.assertEqual(datos['grupos']['Todas las fichas']['ya_en_una_ola'], 3)
        self.assertEqual(datos['grupos']['Compró']['ya_son_socios'], 1)
        self.assertEqual(datos['ultimas_olas'][0]['ola'], ola.name)
        self.assertEqual(datos['ultimas_olas'][0]['fichas'], 3)
        texto = str(datos)
        for dato in ('Cora', '6888-0001', 'cora@x.com', 'Nico'):
            self.assertNotIn(dato, texto)
        self.assertIn('no se ha enviado ningún mensaje', datos['importante'])

    def test_la_vendedora_no_puede_correrla(self):
        respuesta = self.brian(self.vendedora)
        self.assertFalse(respuesta['ok'])
