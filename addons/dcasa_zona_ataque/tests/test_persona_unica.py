"""Varias cuentas, UNA persona de la Zona (2026-12-20: «todos los usuarios de Hillary son el mismo»): los resultados
suman bajo la principal (ventas, embudo, cotizaciones, esfuerzo y comisión), el libro no se reescribe, «Anotar pago»
le paga a la principal una sola vez, la herramienta ``unir_cuentas_de_la_zona`` simula, aplica, no adivina y pide el
permiso, y «Respondió» cuenta también lo que el cliente escribió por el WhatsApp oficial."""
from freezegun import freeze_time

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import new_test_user, tagged

from .common import AHORA
from .common_medicion import MedicionCase, dia
from .test_resultados_cotizaciones import fechar

HERRAMIENTA = 'unir_cuentas_de_la_zona'


class PersonaUnicaCase(MedicionCase):
    """Pamela (``persona``) trabaja también con «Pamela Zona» (login ``za_pamela_hark``, otra persona de la Zona con el
    mismo nombre) y con el «Agente Hark» (su agente de IA, que firma como ella)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.hark = new_test_user(cls.env, login='za_pamela_hark', name='Pamela Zona',
                                 groups='base.group_user,dcasa_zona_ataque.group_za_persona')

    def unir(self):
        (self.hark | self.agente).sudo().write({'dcasa_za_cuenta_de_id': self.persona.id})

    def resultados(self, desde=None, hasta=None):
        return self.Caso.with_user(self.gerente).za_resultados(desde or str(dia(-1)), hasta or str(dia(5)))

    def ids_de(self, filas):
        return sorted(f['usuario']['id'] for f in filas if f['usuario'])


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestUnaSolaPersona(PersonaUnicaCase):

    def test_el_esfuerzo_sale_en_una_sola_fila(self):
        self.unir()
        self.env['dcasa.za.sesion'].sudo().create([
            {'usuario_id': self.persona.id, 'dia': dia(0), 'mensajes': 10, 'segundos_conectada': 3600},
            {'usuario_id': self.hark.id, 'dia': dia(0), 'mensajes': 5, 'segundos_conectada': 1800},
            {'usuario_id': self.agente.id, 'dia': dia(-1), 'mensajes': 7, 'segundos_conectada': 0},
            {'usuario_id': self.persona2.id, 'dia': dia(0), 'mensajes': 3, 'segundos_conectada': 600}])
        esfuerzo = self.resultados()['esfuerzo']
        self.assertEqual(self.ids_de(esfuerzo['por_persona']), sorted([self.persona.id, self.persona2.id]),
                         'ni la otra cuenta ni el agente salen aparte')
        pamela = next(f for f in esfuerzo['por_persona'] if f['usuario']['id'] == self.persona.id)
        self.assertEqual((pamela['mensajes'], pamela['horas_conectada'], pamela['dias_activos']), (22, 1.5, 2),
                         'el día 0 con dos cuentas es UN día activo')
        self.assertEqual(esfuerzo['mensajes'], 25)
        dia0 = [d for d in esfuerzo['detalle'] if d['usuario']['id'] == self.persona.id and d['dia'] == str(dia(0))]
        self.assertEqual([(d['mensajes'], d['horas_conectada']) for d in dia0], [(15, 1.5)])
        mios = self.Caso.with_user(self.hark).za_mis_resultados()
        self.assertEqual((mios['persona']['id'], mios['esfuerzo']['mensajes']), (self.persona.id, 22),
                         'entrando con la otra cuenta ve lo de la persona entera')

    def test_las_cotizaciones_de_sus_cuentas_y_su_agente_son_suyas(self):
        self.unir()
        for nombre, precio, creo, vendedora in (('De Pamela', 100.0, self.persona, self.persona),
                                                ('De la otra cuenta', 50.0, self.hark, self.hark),
                                                ('Del agente', 30.0, self.agente, self.persona2),
                                                ('De Pilar', 20.0, self.persona2, self.persona2)):
            orden = self.env['sale.order'].with_user(creo).sudo().create({
                'partner_id': self.Partner.create({'name': nombre}).id, 'user_id': vendedora.id,
                'dcasa_za_armada': True, 'origin': 'Zona de Ataque',
                'order_line': [(0, 0, {'product_id': self.cama.id, 'product_uom_qty': 1, 'price_unit': precio})]})
            fechar(orden, AHORA)
        bloque = self.resultados()['cotizaciones_zona']
        por = {f['usuario']['id']: f['cotizaciones'] for f in bloque['por_persona']}
        self.assertEqual(por, {self.persona.id: {'cuantas': 3, 'monto': 180.0},
                               self.persona2.id: {'cuantas': 1, 'monto': 20.0}},
                         'lo que armó su agente es de ella aunque el cliente fuera de Pilar')
        mias = self.Caso.with_user(self.persona).za_mis_resultados()['cotizaciones_zona']
        self.assertEqual(mias['cotizaciones'], {'cuantas': 3, 'monto': 180.0})

    def test_las_ventas_y_el_embudo_de_la_otra_cuenta_son_suyos(self):
        partner, _c, _l, caso = self.caso_nuevo('Cliente de Hark', '61700001', persona=self.hark)
        self.zona_escribe_el(caso, AHORA, usuario=self.hark)
        self.factura(partner, 100.0, cobro=dia(0))
        self.unir()
        filas = self.resultados()['ventas']['filas']
        self.assertEqual([f['persona']['id'] for f in filas], [self.persona.id])
        mios = self.Caso.with_user(self.persona).za_mis_resultados()
        self.assertEqual(mios['estrellas']['vendido']['monto'], 100.0)
        self.assertEqual(mios['estrellas']['tasa_cierre']['pasados'], 1)

    def test_una_venta_cuyo_ultimo_mensaje_lo_escribio_su_agente_es_de_ella(self):
        self.unir()
        self.cifras(tienda=5.0)
        partner, _c, _l, caso = self.caso_nuevo('Cliente de Pilar', '61700002', persona=self.persona2)
        self.la_zona_le_escribio(caso, usuario=self.agente)
        self.factura(partner, 100.0, cobro=dia(1))
        venta = caso.sudo().atribucion_ids
        self.assertEqual(venta.persona_id, self.persona)
        self.assertEqual(self.Libro.sudo().search([('atribucion_id', '=', venta.id)]).usuario_id, self.persona)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaComisionDeUnaPersona(PersonaUnicaCase):
    """Antes de unirlas, la otra cuenta ganó $10 y Pamela $5 (dos asientos, cada uno con su usuario)."""

    def setUp(self):
        super().setUp()
        self.cifras(tienda=5.0)
        partner, _c, _l, _caso = self.caso_nuevo('Venta de Hark', '61700011', persona=self.hark)
        self.factura(partner, 200.0, cobro=dia(1))
        partner, _c, _l, _caso = self.caso_nuevo('Venta de Pamela', '61700012', persona=self.persona)
        self.factura(partner, 100.0, cobro=dia(1))
        self.asientos = self.Libro.sudo().search([])
        self.antes = sorted((a.id, a.usuario_id.id, a.tipo, a.centavos) for a in self.asientos)
        self.assertEqual(sorted(a[1:] for a in self.antes),
                         sorted([(self.hark.id, 'tienda', 1000), (self.persona.id, 'tienda', 500)]))
        self.unir()

    def test_una_fila_con_todo_lo_que_se_le_debe(self):
        comision = self.resultados()['comision']
        self.assertNotIn(self.hark.id, self.ids_de(comision['personas']))
        self.assertNotIn(self.agente.id, self.ids_de(comision['personas']))
        pamela = next(f for f in comision['personas'] if f['usuario']['id'] == self.persona.id)
        self.assertEqual((pamela['devengado'], pamela['pagado'], pamela['pendiente']), (15.0, 0.0, 15.0))
        self.assertEqual(comision['pendiente'], 15.0, 'el total no cambia: solo se agrupa')
        mios = self.Caso.with_user(self.hark).za_mis_resultados()
        self.assertEqual((mios['comision']['pendiente'], mios['comision']['hoy']), (15.0, 15.0),
                         'lo de hoy también suma lo de la otra cuenta')

    def test_el_pago_va_a_la_principal_cubre_la_suma_y_se_paga_una_sola_vez(self):
        za = self.Caso.with_user(self.gerente)
        with self.assertRaises(UserError):
            za.za_registrar_pago(self.persona.id, 15.01, 'Más de lo que se le debe')
        saldo = za.za_registrar_pago(self.hark.id, 15.0, 'Todo')   # por la otra cuenta: le paga a la persona
        self.assertEqual((saldo['usuario']['id'], saldo['pendiente'], saldo['pagado']), (self.persona.id, 0.0, 15.0))
        pago = self.Libro.sudo().search([('tipo', '=', 'pago')])
        self.assertEqual((pago.usuario_id, pago.centavos), (self.persona, -1500))
        with self.assertRaises(UserError):
            za.za_registrar_pago(self.persona.id, 1.0, 'Otra vez')
        with self.assertRaises(UserError):
            za.za_registrar_pago(self.hark.id, 1.0, 'Otra vez, por la otra cuenta')
        self.assertEqual(self.resultados()['comision']['pendiente'], 0.0)

    def test_el_libro_no_se_reescribe(self):
        self.Caso.with_user(self.gerente).za_registrar_pago(self.persona.id, 5.0, 'Adelanto')
        despues = sorted((a.id, a.usuario_id.id, a.tipo, a.centavos) for a in self.asientos.exists())
        self.assertEqual(despues, self.antes, 'cada asiento viejo sigue con su usuario y su cifra')

    def test_un_ajuste_por_la_otra_cuenta_va_a_la_persona(self):
        saldo = self.Caso.with_user(self.gerente).za_ajustar_comision(self.hark.id, -2.0, 'Corrección')
        self.assertEqual((saldo['usuario']['id'], saldo['pendiente']), (self.persona.id, 13.0))


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestQuienUneLasCuentas(PersonaUnicaCase):

    def test_solo_gerencia_o_un_administrador(self):
        for usuario in (self.persona, self.vendedora):
            with self.assertRaises(AccessError):
                self.hark.with_user(usuario).write({'dcasa_za_cuenta_de_id': self.persona.id})
            with self.assertRaises(AccessError):
                self.za.with_user(usuario)._za_aplicar_cuentas([(1, self.hark.id, {
                    'dcasa_za_cuenta_de_id': self.persona.id})])
        self.assertFalse(self.hark.dcasa_za_cuenta_de_id)

    def test_la_lista_de_los_ajustes_solo_cambia_la_cuenta(self):
        ajustes = self.za.with_user(self.gerente)
        ajustes.write({'cuentas_unidas_ids': [(1, self.hark.id, {'dcasa_za_cuenta_de_id': self.persona.id,
                                                                  'name': 'Otro nombre'})]})
        self.assertEqual((self.hark.dcasa_za_cuenta_de_id, self.hark.name), (self.persona, 'Pamela Zona'))
        self.assertEqual(ajustes.cuentas_unidas_ids, self.hark)
        ajustes.write({'cuentas_unidas_ids': [(3, self.hark.id)]})
        self.assertFalse(self.hark.dcasa_za_cuenta_de_id)

    def test_un_solo_nivel_y_nunca_a_si_misma(self):
        with self.assertRaises(ValidationError):
            self.hark.sudo().dcasa_za_cuenta_de_id = self.hark
        self.hark.sudo().dcasa_za_cuenta_de_id = self.persona
        with self.assertRaises(ValidationError):
            self.agente.sudo().dcasa_za_cuenta_de_id = self.hark
        with self.assertRaises(ValidationError):
            self.persona.sudo().dcasa_za_cuenta_de_id = self.persona2


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaHerramienta(PersonaUnicaCase):

    def correr(self, usuario, **argumentos):
        return self.env['brian.herramientas'].with_user(usuario).ejecutar(HERRAMIENTA, argumentos)

    def test_esta_declarada_para_gerencia(self):
        spec = self.env['brian.herramientas']._todas()[HERRAMIENTA]
        self.assertEqual((spec['nivel'], spec['categoria']), ('construccion', 'usuarios'))
        self.assertLess(len(spec['descripcion']), 260)
        self.assertLessEqual(len(spec['parametros']), 5)

    def test_simula_y_luego_aplica(self):
        simulado = self.correr(self.gerente, principal='za_persona', cuentas='za_pamela_hark, za_agente')
        self.assertTrue(simulado['ok'], simulado)
        datos = simulado['datos']
        self.assertFalse(datos['aplicado'])
        self.assertEqual(sorted(c['login'] for c in datos['cuentas']), ['za_agente', 'za_pamela_hark'])
        self.assertFalse((self.hark | self.agente).mapped('dcasa_za_cuenta_de_id'), 'simular no cambia nada')
        aplicado = self.correr(self.gerente, principal='za_persona', cuentas='za_pamela_hark, za_agente',
                               confirmar=True)['datos']
        self.assertTrue(aplicado['aplicado'])
        self.assertEqual((self.hark | self.agente).mapped('dcasa_za_cuenta_de_id'), self.persona)
        self.assertEqual(sorted(c['login'] for c in aplicado['cuentas_de_la_persona_ahora']),
                         ['za_agente', 'za_pamela_hark'])
        quitado = self.correr(self.gerente, principal='za_persona', cuentas='za_agente', quitar=True,
                              confirmar=True)['datos']
        self.assertTrue(quitado['aplicado'])
        self.assertFalse(self.agente.dcasa_za_cuenta_de_id)
        self.assertEqual(self.hark.dcasa_za_cuenta_de_id, self.persona)

    def test_no_adivina_con_nombres_repetidos(self):
        datos = self.correr(self.admin, principal='Pamela Zona', cuentas='Pamela Zona, za_agente',
                            confirmar=True)['datos']
        self.assertFalse(datos['aplicado'])
        self.assertIsNone(datos['principal'])
        principal = next(a for a in datos['ambiguas'] if a['para'] == 'principal')
        self.assertEqual(sorted(c['login'] for c in principal['candidatos']), ['za_pamela_hark', 'za_persona'])
        self.assertFalse(self.agente.dcasa_za_cuenta_de_id, 'con una duda no se une ninguna')
        datos = self.correr(self.gerente, principal='za_persona', cuentas='No Existe', confirmar=True)['datos']
        self.assertFalse(datos['aplicado'])
        self.assertEqual(datos['ambiguas'][0]['candidatos'], [])

    def test_quien_no_es_gerencia_no_la_usa(self):
        for usuario in (self.persona, self.vendedora, self.agente):
            resultado = self.correr(usuario, principal='za_persona', cuentas='za_pamela_hark', confirmar=True)
            self.assertFalse(resultado['ok'], usuario.login)
        self.assertFalse(self.hark.dcasa_za_cuenta_de_id)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestRespondioPorCualquierChat(PersonaUnicaCase):

    def embudo(self):
        pasos = {p['clave']: p['cuantos'] for p in self.resultados(str(dia(0)), str(dia(0)))['embudo']['pasos']}
        return pasos['escribio'], pasos['respondio']

    def test_cuenta_lo_que_contesto_por_el_oficial_despues_del_primer_mensaje(self):
        _p, oficial, _l, caso = self.caso_nuevo('Contesta por el oficial', '61700021')
        self.del_cliente(oficial, 'Te escribí antes', minutos=-30)   # antes de que la Zona le escribiera: no cuenta
        self.zona_escribe_el(caso, AHORA)
        self.assertEqual(self.embudo(), (1, 0))
        self.del_cliente(oficial, 'Sí, me interesa', minutos=5)
        self.assertEqual(self.embudo(), (1, 1))
        self.assertFalse(caso.respondio_en, 'por el oficial no se marca en el caso: lo cuenta el embudo')

    def test_cuenta_la_respuesta_a_una_plantilla_oficial(self):
        _p, oficial, _l, caso = self.caso_nuevo('Contesta la plantilla', '61700022')
        self.Mensaje.sudo().create({
            'conversacion_id': oficial.id, 'id_mensaje': 'za.persona.plantilla', 'direccion': 'saliente',
            'autor': 'vendedora', 'tipo': 'mensaje', 'texto': 'Hola, soy Pamela de D\'CASA', 'estado_envio': 'enviado',
            'ts': AHORA, 'usuario_id': self.persona.id})
        caso.sudo().write({'contactado_en': AHORA, 'etapa': 'contactado'})
        self.assertEqual(self.embudo(), (1, 0))
        self.del_cliente(oficial, 'Hola, ¿todavía la tienen?', minutos=10)
        self.assertEqual(self.embudo(), (1, 1))

    def test_por_el_qr_sigue_contando(self):
        _p, _o, _l, caso = self.caso_nuevo('Contesta por el QR', '61700023')
        self.zona_escribe_el(caso, AHORA, responde=True)
        self.assertEqual(self.embudo(), (1, 1))
