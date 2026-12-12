"""Repetidos (2026-12-12): la lista de posibles repetidos con qué tan probable es cada uno, y «Revisar y unir»,
el asistente de Gerencia que muestra qué se va a unir ANTES de tocar nada. Nada se une, se archiva ni se borra solo."""
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged

from ..models.parecidas import llave_nombre
from ..models.revision import historia_de

SIN = {'dcasa_sin_duplicados': True}


@tagged('post_install', '-at_install')
class TestLlaveDeNombre(TransactionCase):

    def test_mismas_palabras_sin_tildes_mayusculas_ni_orden(self):
        self.assertEqual(llave_nombre('María  GÓMEZ'), 'gomez maria')
        self.assertEqual(llave_nombre('gomez, maria'), 'gomez maria')
        self.assertEqual(llave_nombre('Maria M. Gomez'), 'gomez maria')

    def test_una_sola_palabra_o_muy_pocas_letras_no_identifican(self):
        self.assertIsNone(llave_nombre('Ana'))
        self.assertIsNone(llave_nombre('Al Li'))
        self.assertIsNone(llave_nombre(''))
        self.assertIsNone(llave_nombre(False))

    def test_el_campo_guardado_sigue_al_nombre(self):
        ficha = self.env['res.partner'].with_context(**SIN).create({'name': 'Rita Santamaría'})
        self.assertEqual(ficha.dcasa_nombre_llave, 'rita santamaria')
        ficha.name = 'Santamaría, Rita Elena'
        self.assertEqual(ficha.dcasa_nombre_llave, 'elena rita santamaria')


class RepetidosCase(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Partner = cls.env['res.partner'].with_context(**SIN)
        cls.Duplicado = cls.env['dcasa.contacto.duplicado']
        cls.Limpieza = cls.env['dcasa.contacto.limpieza']
        cls.gerencia = new_test_user(cls.env, login='ger_repetidos', name='Gerencia Repetidos',
                                     groups='base.group_user,dcasa_base.group_gerencia')
        cls.vendedora = new_test_user(cls.env, login='vend_repetidos', name='Vendedora Repetidos',
                                      groups='base.group_user,dcasa_base.group_vendedora')

    def fila(self, tipo, valor):
        self.env['res.partner'].flush_model()
        self.Duplicado.invalidate_model()  # el id de la fila sale del dato: sin esto se lee lo viejo de la memoria
        return self.Duplicado.search([('tipo', '=', tipo), ('valor', '=', valor)])


@tagged('post_install', '-at_install')
class TestPosiblesRepetidos(RepetidosCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        P = cls.Partner
        # El mismo celular escrito de tres maneras y el mismo nombre: casi seguro.
        cls.l1 = P.create({'name': 'Lucía Fernández', 'phone': '+507 6777-0001'})
        cls.l2 = P.create({'name': 'LUCIA  FERNANDEZ', 'phone': '507 6777 0001'})
        # El mismo celular y otro nombre (puede ser de la familia): probable.
        cls.m1 = P.create({'name': 'Pedro Quintero', 'phone': '6777-0002'})
        cls.m2 = P.create({'name': 'Carmen Quintero', 'phone': '00507-6777-0002'})
        # El mismo correo con mayúsculas.
        cls.e1 = P.create({'name': 'Rubén Solís', 'email': 'ruben.solis@x.com'})
        cls.e2 = P.create({'name': 'Ruben Solis', 'email': 'RUBEN.SOLIS@X.COM'})
        # El mismo nombre con celulares distintos: por revisar; si a una le falta el celular: probable.
        cls.n1 = P.create({'name': 'Marta Beltrán', 'phone': '6777-0010'})
        cls.n2 = P.create({'name': 'Beltran Marta', 'phone': '6777-0011'})
        cls.s1 = P.create({'name': 'Sonia Aguirre', 'phone': '6777-0020'})
        cls.s2 = P.create({'name': 'Sonia Aguirre'})
        # Una sola palabra no identifica a nadie, ni dos fichas sin ningún dato.
        cls.u1 = P.create({'name': 'Ana'})
        cls.u2 = P.create({'name': 'Ana'})
        # Una dirección de entrega con el nombre de su cliente no es un repetido.
        cls.cliente = P.create({'name': 'Hugo Palma', 'phone': '6777-0040'})
        P.create({'name': 'Hugo Palma', 'parent_id': cls.cliente.id, 'type': 'delivery'})
        # Un nombre muy común con demasiadas fichas es gente distinta, no un repetido.
        for i in range(6):
            P.create({'name': 'María González', 'phone': f'6777-01{i:02d}'})
        # Una empresa y una persona que comparten el correo.
        cls.empresa = P.create({'name': 'Muebles del Oeste', 'is_company': True, 'email': 'oeste@x.com'})
        cls.persona = P.create({'name': 'Jorge Oeste', 'email': 'oeste@x.com'})
        # Una archivada con el mismo celular también cuenta (el candado la sigue contando).
        cls.o1 = P.create({'name': 'Olga Pinzón', 'phone': '6777-0030'})
        cls.o2 = P.create({'name': 'Olga Pinzón', 'phone': '6777-0030', 'active': False})

    def test_celular_igual_y_nombre_igual_es_casi_seguro(self):
        fila = self.fila('celular', 'pa:67770001')
        self.assertEqual(fila.cantidad, 2)
        self.assertEqual(fila.confianza, 'alta')
        self.assertEqual(set(map(int, fila.ids_fichas.split(','))), set((self.l1 + self.l2).ids))

    def test_el_mismo_nombre_y_celular_no_sale_dos_veces(self):
        """El grupo de nombre con las mismas fichas que uno de celular no se repite: sale solo el de celular."""
        self.assertFalse(self.fila('nombre', 'fernandez lucia'))

    def test_celular_igual_con_otro_nombre_es_probable(self):
        fila = self.fila('celular', 'pa:67770002')
        self.assertEqual(fila.cantidad, 2)
        self.assertEqual(fila.confianza, 'media')

    def test_el_correo_se_compara_sin_mayusculas(self):
        fila = self.fila('correo', 'ruben.solis@x.com')
        self.assertEqual(fila.cantidad, 2)
        self.assertEqual(fila.confianza, 'alta')

    def test_nombre_parecido_con_celulares_distintos_es_por_revisar(self):
        fila = self.fila('nombre', 'beltran marta')
        self.assertEqual(fila.cantidad, 2)
        self.assertEqual(fila.confianza, 'baja')

    def test_nombre_parecido_y_a_una_le_falta_el_celular_es_probable(self):
        fila = self.fila('nombre', 'aguirre sonia')
        self.assertEqual(fila.cantidad, 2)
        self.assertEqual(fila.confianza, 'media')

    def test_lo_que_no_identifica_no_sale(self):
        self.assertFalse(self.Duplicado.search([('valor', '=', 'ana')]))
        self.assertFalse(self.Duplicado.search([('nombres', 'ilike', 'Hugo Palma'), ('tipo', '=', 'nombre')]),
                         'una dirección de entrega no repite a su cliente')
        self.assertFalse(self.fila('nombre', 'gonzalez maria'), 'seis fichas con un nombre común: gente distinta')

    def test_empresa_y_persona_con_el_mismo_correo_salen_como_probable(self):
        fila = self.fila('correo', 'oeste@x.com')
        self.assertEqual(fila.cantidad, 2)
        self.assertEqual(fila.confianza, 'media')

    def test_las_archivadas_cuentan_para_celular_pero_no_para_nombre(self):
        self.assertEqual(self.fila('celular', 'pa:67770030').cantidad, 2)
        self.assertFalse(self.fila('nombre', 'olga pinzon'))

    def test_las_mas_probables_salen_primero(self):
        filas = self.Duplicado.search([('valor', 'in', ['pa:67770001', 'pa:67770002', 'beltran marta'])])
        self.assertEqual(filas.mapped('confianza'), ['alta', 'media', 'baja'])

    def test_mirar_la_lista_no_une_ni_borra_nada(self):
        antes = self.env['res.partner'].with_context(active_test=False).search_count([])
        filas = self.Duplicado.search([])
        self.assertTrue(filas)
        filas[:1].action_ver()
        despues = self.env['res.partner'].with_context(active_test=False).search_count([])
        self.assertEqual(antes, despues)
        self.assertFalse(self.Limpieza.search([]), 'la lista no escribe nada en el historial')

    def test_solo_gerencia_ve_la_lista_y_el_historial(self):
        self.assertTrue(self.Duplicado.with_user(self.gerencia).search([('tipo', '=', 'nombre')]))
        for modelo in ('dcasa.contacto.duplicado', 'dcasa.contacto.limpieza'):
            with self.assertRaises(AccessError):
                self.env[modelo].with_user(self.vendedora).search([])


@tagged('post_install', '-at_install')
class TestRevisarYUnir(RepetidosCase):

    def setUp(self):
        super().setUp()
        P = self.Partner
        self.a = P.create({'name': 'Rosa Revisada', 'phone': '+507 6666-0001', 'email': 'rosa.rev@x.com'})
        self.b = P.create({'name': 'rosa revisada', 'phone': '6666-0001', 'email': 'rosa.rev@x.com'})
        self.env.cr.execute("UPDATE res_partner SET create_date = create_date - interval '30 days' WHERE id = %s",
                            [self.a.id])
        self.a.invalidate_recordset(['create_date'])
        self.fila_ab = self.fila('celular', 'pa:66660001')

    def abrir(self, fila=None, usuario=None):
        fila = (fila or self.fila_ab).with_user(usuario or self.gerencia)
        accion = fila.action_fusionar()
        self.assertEqual(accion['res_model'], 'dcasa.contacto.revision')
        return self.env['dcasa.contacto.revision'].with_user(usuario or self.gerencia).browse(accion['res_id'])

    def test_ensena_que_se_va_a_unir_sin_tocar_nada(self):
        antes = self.env['res.partner'].with_context(active_test=False).search_count([])
        revision = self.abrir()
        self.assertEqual(revision.partner_ids, self.a + self.b)
        self.assertEqual(revision.dst_partner_id, self.a, 'por defecto queda la activa más vieja, como en Odoo')
        html = revision.resumen_html
        self.assertIn('Se queda con todo lo de las otras', html)
        self.assertIn('Se une a la que queda', html)
        self.assertIn('Rosa Revisada', html)
        self.assertFalse(revision.hay_problema)
        self.assertEqual(self.env['res.partner'].with_context(active_test=False).search_count([]), antes)
        self.assertFalse(self.Limpieza.search([]))

    def test_cuenta_lo_que_tiene_cada_ficha(self):
        self.env['sale.order'].create({'partner_id': self.a.id})
        self.env['sale.order'].create({'partner_id': self.a.id})
        self.env['crm.lead'].create({'name': 'Interés', 'partner_id': self.a.id})
        historia = historia_de(self.env, self.a + self.b)
        self.assertEqual(historia[self.a.id]['pedidos'], 2)
        self.assertEqual(historia[self.a.id]['oportunidades'], 1)
        self.assertEqual(historia[self.b.id]['pedidos'], 0)

    def test_unir_usa_el_fusionador_de_odoo_y_deja_su_rastro(self):
        revision = self.abrir()
        destino = revision.dst_partner_id
        sobrante = (self.a + self.b) - destino
        resultado = revision.action_unir()
        self.assertEqual(resultado['params']['type'], 'success')
        self.assertFalse(sobrante.exists(), 'el fusionador de Odoo pasa todo y quita la que se une')
        self.assertTrue(destino.exists())
        rastro = self.Limpieza.search([('decision', '=', 'fusionada')])
        self.assertEqual(len(rastro), 1)
        self.assertEqual(rastro.ficha_id, destino)
        self.assertEqual(rastro.tipo, 'celular')
        self.assertIn(f'ficha {destino.id}', rastro.detalle)
        self.assertFalse(self.fila('celular', 'pa:66660001'), 'ya no está repetido')

    def test_dos_socios_no_se_unen_y_no_cambia_nada(self):
        c = self.Partner.create({'name': 'Socia Uno', 'phone': '6666-0011', 'email': 'dos.socios@x.com'})
        d = self.Partner.create({'name': 'Socia Dos', 'phone': '6666-0012', 'email': 'dos.socios@x.com'})
        c._dcasa_asegurar_ficha()
        d._dcasa_asegurar_ficha()
        revision = self.abrir(self.fila('correo', 'dos.socios@x.com'))
        self.assertTrue(revision.hay_problema)
        self.assertIn('código de socios', revision.resumen_html)
        with self.assertRaisesRegex(UserError, 'código de socios'):
            revision.action_unir()
        self.assertEqual((c + d).exists(), c + d)
        self.assertFalse(self.Limpieza.search([]))

    def test_correos_distintos_solo_el_administrador_une(self):
        self.b.with_context(**SIN).email = 'otro.correo@x.com'
        revision = self.abrir()
        self.assertTrue(revision.hay_problema)
        with self.assertRaisesRegex(UserError, 'administrador'):
            revision.action_unir()
        self.assertEqual((self.a + self.b).exists(), self.a + self.b)

    def test_archivar_pide_motivo_y_no_borra(self):
        revision = self.abrir()
        destino = revision.dst_partner_id
        sobrante = (self.a + self.b) - destino
        with self.assertRaisesRegex(UserError, 'motivo'):
            revision.action_archivar()
        revision.motivo = 'Misma persona; la otra la creó el chat'
        revision.action_archivar()
        self.assertTrue(sobrante.exists())
        self.assertFalse(sobrante.active)
        self.assertTrue(destino.active)
        rastro = self.Limpieza.search([('decision', '=', 'archivada')])
        self.assertEqual(rastro.motivo, 'Misma persona; la otra la creó el chat')
        self.assertIn('archivada', sobrante.message_ids.mapped('body')[0].lower())
        self.assertFalse(self.fila('celular', 'pa:66660001'), 'ya está resuelto: no sigue saliendo')

    def test_no_se_archiva_una_ficha_con_historia_o_en_el_programa(self):
        revision = self.abrir()
        sobrante = (self.a + self.b) - revision.dst_partner_id
        self.env['sale.order'].create({'partner_id': sobrante.id})
        revision.motivo = 'prueba'
        revision.invalidate_recordset()
        with self.assertRaisesRegex(UserError, 'tiene historia'):
            revision.action_archivar()
        self.assertTrue(sobrante.active)
        self.assertFalse(self.Limpieza.search([]))

    def test_no_son_la_misma_persona_oculta_el_grupo_hasta_que_cambia(self):
        revision = self.abrir()
        with self.assertRaisesRegex(UserError, 'motivo'):
            revision.action_no_son_iguales()
        revision.motivo = 'Son madre e hija'
        revision.action_no_son_iguales()
        self.assertEqual((self.a + self.b).exists(), self.a + self.b, 'no se une ni se archiva nada')
        self.assertFalse(self.fila('celular', 'pa:66660001'))
        # Si aparece otra ficha con el mismo dato, el grupo es otro y vuelve a salir.
        self.Partner.create({'name': 'Rosa R.', 'phone': '+507 6666 0001'})
        fila = self.fila('celular', 'pa:66660001')
        self.assertEqual(fila.cantidad, 3)

    def test_con_mas_de_tres_se_preparan_tres(self):
        for i in range(3):
            self.Partner.create({'name': f'Muchas Fichas {i}', 'email': 'muchas.fichas@x.com'})
        self.Partner.create({'name': 'Muchas Fichas 4', 'email': 'MUCHAS.FICHAS@x.com'})
        revision = self.abrir(self.fila('correo', 'muchas.fichas@x.com'))
        self.assertEqual(len(revision.partner_ids), 3)
        self.assertIn('lo comparten 4 fichas', revision.resumen_html)

    def test_si_ya_no_hay_dos_avisa(self):
        self.b.with_context(**SIN).phone = '6666-0099'
        with self.assertRaisesRegex(UserError, 'Ya no quedan dos fichas'):
            self.fila_ab.with_user(self.gerencia).action_fusionar()

    def test_la_vendedora_no_abre_el_asistente(self):
        with self.assertRaises(AccessError):
            self.env['dcasa.contacto.revision'].with_user(self.vendedora)._abrir('celular', 'x', self.a + self.b)

    def test_el_historial_no_se_edita_ni_se_borra(self):
        revision = self.abrir()
        revision.motivo = 'prueba'
        revision.action_no_son_iguales()
        fila = self.Limpieza.search([])
        with self.assertRaises(UserError):
            fila.write({'motivo': 'otro'})
        with self.assertRaises(UserError):
            fila.sudo().unlink()
