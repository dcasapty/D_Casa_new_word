"""Registrar a un cliente propio de la Zona: la ficha marcada, el caso «lo consiguió por su cuenta» y sus frenos."""
from freezegun import freeze_time

from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from .common import AHORA
from .common_envios import EnviosCase

CELULAR = '6200-1919'


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestRegistrarClientePropio(EnviosCase):

    def registrar(self, celular=CELULAR, usuario=None, **kw):
        return self.Caso.with_user(usuario or self.persona).za_registrar_cliente(celular, **kw)

    def test_crea_la_ficha_la_marca_y_abre_el_caso_por_su_cuenta(self):
        res = self.registrar(nombre='  Rosa   Gómez ', nota='Me la presentó su cuñada')
        caso = self.Caso.browse(res['caso_id'])
        ficha = caso.partner_id
        self.assertTrue(res['ok'] and res['ficha_nueva'])
        self.assertEqual((ficha.name, ficha.phone, ficha.dcasa_creado_por), ('Rosa Gómez', '+507 6200-1919', 'zona'))
        self.assertTrue(ficha.dcasa_za_cliente_propio)
        self.assertEqual((caso.origen, caso.motivo_ingreso, caso.ingreso_por, caso.etapa),
                         ('propio', 'propio', 'persona', 'nuevo'))
        self.assertEqual((caso.persona_id, caso.motivo_texto, caso.abierto), (self.persona, 'Me la presentó su cuñada',
                                                                              True))
        self.assertFalse(caso.lead_id or caso.conversacion_oficial_id, 'nunca pasó por Juan ni por una vendedora')
        self.assertEqual(res['caso']['id'], caso.id, 'devuelve la tarjeta del caso')

    def test_en_la_ruta_queda_que_lo_consiguio_por_su_cuenta_y_no_el_recorrido(self):
        caso = self.Caso.browse(self.registrar()['caso_id'])
        hitos = self.Ruta.search([('caso_id', '=', caso.id)]).mapped('hito')
        self.assertEqual(sorted(hitos), ['consiguio_propio', 'entro_zona'])
        for hito_del_recorrido in ('llego_juan', 'paso_vendedora', 'vencio_ventana'):
            self.assertNotIn(hito_del_recorrido, hitos)
        propio = self.Ruta.search([('caso_id', '=', caso.id), ('hito', '=', 'consiguio_propio')])
        self.assertEqual((propio.usuario_id, propio.partner_id), (self.persona, caso.partner_id))
        tarjeta = self.Caso.with_user(self.persona).za_tarjeta(caso.id)
        self.assertIn('La Zona lo consiguió por su cuenta', [r['hito_nombre'] for r in tarjeta['ruta']])

    def test_queda_en_el_libro_con_quien_lo_registro(self):
        caso = self.Caso.browse(self.registrar()['caso_id'])
        ingreso = self.Evento.search([('caso_id', '=', caso.id), ('tipo', '=', 'ingreso')])
        self.assertEqual((ingreso.usuario_id, ingreso.canal), (self.persona, 'pantalla'))
        self.assertEqual(ingreso.datos['origen'], 'propio')

    def test_el_celular_se_escribe_de_cualquier_forma_y_la_ficha_no_se_duplica(self):
        existente = self.Partner.create({'name': 'Rosa Vieja', 'phone': '+507 6200-1919'})
        for escrito in ('62001919', '6200-1919', '+507 6200 1919', '507 6200-1919', '00507 62001919'):
            with self.subTest(escrito=escrito):
                res = self.registrar(escrito, nombre='Otro Nombre')
                caso = self.Caso.browse(res['caso_id'])
                self.assertEqual((caso.partner_id, res['ficha_nueva']), (existente, False))
                self.assertEqual(self.Partner.search_count([('phone', 'like', '6200')]), 1)
                self.assertEqual(existente.name, 'Rosa Vieja', 'una ficha que ya existe no se renombra')
                self.assertTrue(existente.dcasa_za_cliente_propio)
                caso.sudo()._terminar('perdido', motivo='otro')   # para registrar la siguiente escritura

    def test_celular_repetido_no_abre_dos_casos_del_mismo_cliente(self):
        primero = self.Caso.browse(self.registrar()['caso_id'])
        with self.assertRaisesRegex(UserError, 'ya está en la cola'):
            self.registrar('+507 62001919')
        with self.assertRaisesRegex(UserError, 'ya está en la cola'):
            self.registrar(CELULAR, usuario=self.persona2)
        self.assertEqual(self.Caso.sudo().search_count([('partner_id', '=', primero.partner_id.id),
                                                        ('abierto', '=', True)]), 1)
        # cerrado el caso, la misma persona puede volver a registrarlo: misma ficha, caso nuevo
        primero.sudo()._terminar('perdido', motivo='no_le_interesa')
        otra_vez = self.Caso.browse(self.registrar()['caso_id'])
        self.assertEqual((otra_vez.partner_id, otra_vez == primero), (primero.partner_id, False))

    def test_un_cliente_que_ya_esta_en_la_cola_por_sofia_no_se_registra_otra_vez(self):
        partner, _conv, _lead, caso = self.cliente_de_la_zona('Marta Zona', '61005001')
        with self.assertRaisesRegex(UserError, 'ya está en la cola'):
            self.registrar('6100-5001')
        self.assertEqual(self.Caso.sudo().search_count([('partner_id', '=', partner.id), ('abierto', '=', True)]), 1)
        self.assertEqual(caso.origen, 'sofia')

    def test_un_empleado_no_es_un_cliente(self):
        self.vendedora.partner_id.phone = '+507 6100-2002'
        with self.assertRaisesRegex(UserError, 'alguien del equipo'):
            self.registrar('6100-2002')
        self.assertFalse(self.Caso.sudo().search([('partner_id', '=', self.vendedora.partner_id.id)]))

    def test_quien_pidio_que_no_le_escribamos_no_se_registra(self):
        partner = self.Partner.create({'name': 'No Quiere', 'phone': '+507 6100-2003', 'dcasa_no_contactar': True})
        with self.assertRaisesRegex(UserError, 'pidió que no le escribamos'):
            self.registrar('6100-2003')
        self.assertFalse(partner.dcasa_za_cliente_propio)
        self.assertFalse(self.Caso.sudo().search([('partner_id', '=', partner.id)]))

    def test_una_ficha_archivada_no_se_registra(self):
        partner = self.Partner.create({'name': 'Archivada', 'phone': '+507 6100-2004'})
        partner.active = False
        with self.assertRaisesRegex(UserError, 'archivada'):
            self.registrar('6100-2004')

    def test_quien_esta_hablando_ahora_con_juan_o_una_vendedora_no_se_registra(self):
        # su ventana de 24 horas está abierta
        partner, _conv, _lead = self.cliente('Activa Ahora', '61002005', horas=2)
        with self.assertRaisesRegex(UserError, 'Juan o con una vendedora'):
            self.registrar('6100-2005')
        self.assertFalse(self.Caso.sudo().search([('partner_id', '=', partner.id)]))

    def test_un_celular_mal_escrito_o_vacio_da_un_error_claro(self):
        for celular in ('', '   ', '12345', 'abc', '6026-19', None, 6026, True, 'x' * 60):
            with self.subTest(celular=celular), self.assertRaises(UserError):
                self.registrar(celular)
        for argumentos in ({'nombre': 5}, {'nota': ['a']}):
            with self.subTest(argumentos=argumentos), self.assertRaises(UserError):
                self.registrar(**argumentos)
        self.assertFalse(self.Partner.search([('phone', 'like', '6200')]))

    def test_sin_nombre_la_ficha_lleva_el_nombre_provisional_del_chat(self):
        ficha = self.Caso.browse(self.registrar()['caso_id']).partner_id
        self.assertEqual(ficha.name, 'WhatsApp (QR) +507 6200-1919')

    def test_el_primer_mensaje_sale_por_el_qr_y_el_libro_dice_quien_lo_registro(self):
        caso = self.Caso.browse(self.registrar(nombre='Rosa Gómez')['caso_id'])
        res = self.Caso.with_user(self.persona).za_enviar(caso.id, "Hola Rosa, soy de D'CASA. ¿Te ayudo con tu cama?")
        self.assertTrue(res['enviado'])
        envio = self.envios()[-1]
        self.assertEqual((envio['canal'], envio['id_externo']), ('whatsapp_qr', '50762001919'))
        asiento = self.env['dcasa.primer.contacto'].search([('partner_id', '=', caso.partner_id.id)])
        self.assertEqual((asiento.motivo, asiento.usuario_id), ('zona', self.persona))
        self.assertIn('registró como cliente propio', asiento.base_legal)
        self.assertIn(self.persona.name, asiento.base_legal)

    def test_gerencia_tambien_registra_y_le_toca_a_alguien_por_turno(self):
        caso = self.Caso.browse(self.registrar(usuario=self.gerente)['caso_id'])
        self.assertEqual((caso.ingreso_por, caso.origen), ('gerencia', 'propio'))
        self.assertIn(caso.persona_id, self.persona | self.persona2)
        self.assertEqual(self.Evento.search([('caso_id', '=', caso.id), ('tipo', '=', 'ingreso')]).usuario_id,
                         self.gerente)

    def test_quien_puede_registrar(self):
        for usuario in (self.vendedora, self.caja, self.interno_sin_ventas, self.portal_de_prueba, self.agente):
            with self.subTest(usuario=usuario.name), self.assertRaises(AccessError):
                self.registrar(usuario=usuario)
        self.assertFalse(self.Partner.search([('phone', 'like', '6200')]), 'nadie sin permiso deja una ficha')
        for usuario in (self.persona, self.gerente, self.admin):
            with self.subTest(usuario=usuario.name):
                celular = f'6200-{usuario.id % 10000:04d}'
                self.assertTrue(self.registrar(celular, usuario=usuario)['ok'])

    def test_la_marca_de_la_ficha_la_ven_la_zona_y_gerencia_no_las_vendedoras(self):
        ficha = self.Caso.browse(self.registrar()['caso_id']).partner_id
        for usuario in (self.persona, self.gerente, self.admin):
            self.assertTrue(ficha.with_user(usuario).dcasa_za_cliente_propio, usuario.name)
        for usuario in (self.vendedora, self.caja, self.interno_sin_ventas):
            propia = ficha.with_user(usuario)
            with self.assertRaises(AccessError, msg=usuario.name):
                self.assertIsNotNone(propia.dcasa_za_cliente_propio)
            with self.assertRaises(AccessError, msg=usuario.name):
                propia.read(['dcasa_za_cliente_propio'])
            with self.assertRaises(AccessError, msg=usuario.name):
                self.Partner.with_user(usuario).search([('dcasa_za_cliente_propio', '=', True)])
            with self.assertRaises(AccessError, msg=usuario.name):
                propia.write({'dcasa_za_cliente_propio': False})
        self.assertEqual(ficha.with_user(self.vendedora).read(['name'])[0]['name'], ficha.name, 'la ficha sí la ve')

    def test_la_ficha_del_cliente_muestra_la_marca_a_la_zona_y_no_rompe_la_vista_de_la_vendedora(self):
        Partner = self.env['res.partner']
        for usuario in (self.persona, self.gerente):
            vista = Partner.with_user(usuario).get_view(view_type='form')['arch']
            self.assertIn('dcasa_za_cliente_propio', vista, usuario.name)
        for usuario in (self.vendedora, self.caja):
            vista = Partner.with_user(usuario).get_view(view_type='form')['arch']
            self.assertNotIn('dcasa_za_cliente_propio', vista, usuario.name)

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.interno_sin_ventas = new_test_user(cls.env, login='za_interno_propio', name='Interno',
                                               groups='base.group_user')
        cls.portal_de_prueba = new_test_user(cls.env, login='za_portal_propio', name='Portal',
                                             groups='base.group_portal')
