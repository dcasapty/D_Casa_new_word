"""«Entradas por mes» de Resultados (pedido del dueño, 2026-12-20: «¿cuántos clientes NUEVOS entran a la Zona cada mes?
Separarlos del acumulado viejo»). La regla está en ``models/resultados_entradas.py``.

Lo que se prueba: la marca nuevo / del acumulado al abrir el caso (la carga del arranque por Sofía, los acumulados en
bloque, un cliente de verdad nuevo, un cliente propio con una oportunidad vieja), que se escribe una vez y la migración
solo llena lo vacío; los grupos de la tabla (nuevos por primera vez por ficha comercial, del acumulado, volvieron), los
contactados, que las ventas solo suman atribuciones ACTIVAS, los meses de Panamá (no de UTC), los permisos de la API y
la herramienta de Brian (quién la ve, que dice lo mismo que la pantalla y su contrato)."""
from datetime import datetime, timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tools import SQL

from ..models import resultados_entradas as E
from .common import AHORA
from .comun_agentes_za import AgenteZaCase
from .test_sofia_bloque_acumulados_zona import AcumuladosZonaCase

HOY = '2027-04-15 15:00:00'   # 10:00 a. m. en Panamá: los meses que se miran (feb. y mar. 2027) ya pasaron


class EntradasCase(AgenteZaCase):

    def ficha(self, nombre, celular, **extra):
        return self.env['res.partner'].create({'name': nombre, 'phone': f'+507 {celular[:4]}-{celular[4:]}', **extra})

    def caso(self, partner, pasado_en, etapa='nuevo', desde=False, lead=False, origen='sofia', texto=False,
             contactado=False):
        """Un caso como lo deja ``_abrir``, pero con la fecha de entrada que pida la prueba."""
        return self.Caso.sudo().create({
            'partner_id': partner.id, 'motivo_ingreso': 'propio' if origen == 'propio' else 'caliente',
            'motivo_texto': texto, 'pasado_en': pasado_en, 'nuevo_en': pasado_en, 'desde': desde,
            'lead_id': lead.id if lead else False, 'origen': origen,
            'ingreso_por': 'persona' if origen == 'propio' else 'sofia', 'etapa': etapa,
            'contactado_en': contactado or False})

    def el_caso(self, partner):
        return self.Caso.sudo().search([('partner_id', '=', partner.id)], order='id desc', limit=1)

    def venta(self, caso, centavos, estado='activa', dia='2027-03-20'):
        return self.env['dcasa.za.atribucion'].sudo().create({
            'caso_id': caso.id, 'partner_id': caso.partner_id.id, 'canal_de_compra': 'tienda', 'pagada_el': dia,
            'neto_centavos': centavos, 'estado': estado, 'name': f'FAC/{caso.id}/{centavos}'})

    def entradas(self, desde='2027-02', hasta='2027-03', usuario=None):
        Caso = self.Caso.with_user(usuario) if usuario else self.Caso.sudo()
        return Caso.za_entradas_por_mes(desde, hasta) if usuario else Caso._za_entradas_por_mes(desde, hasta)

    def mes(self, datos, clave):
        return next(m for m in datos['meses'] if m['mes'] == clave)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestMarcaAlAbrir(EntradasCase):

    def test_la_carga_del_arranque_es_del_acumulado_y_el_cliente_de_ayer_es_nuevo(self):
        """Sofía pasa en la misma revisión a quien no escribía hacía 40 días (el embudo viejo del 2026-12-07) y a
        quien escribió ayer: el primero es del acumulado y el segundo, nuevo, aunque entren el mismo día."""
        viejo, _c, _l = self.cliente('Arranque Viejo', '61031001', horas=24 * 40)
        reciente, _c2, _l2 = self.cliente('Arranque Reciente', '61031002', horas=30)
        self.revisar_y_pasar()
        caso_viejo, caso_reciente = self.el_caso(viejo), self.el_caso(reciente)
        self.assertTrue(caso_viejo and caso_reciente, 'Sofía pasó a los dos')
        self.assertEqual(caso_viejo.dcasa_za_ingreso_tipo, 'acumulado')
        self.assertEqual(caso_reciente.dcasa_za_ingreso_tipo, 'nuevo')

    def test_la_semana_es_el_borde(self):
        ahora = fields.Datetime.now()
        justo = self.caso(self.ficha('Borde Seis', '61031003'), ahora, desde=ahora - timedelta(days=6, hours=23))
        pasado = self.caso(self.ficha('Borde Ocho', '61031004'), ahora, desde=ahora - timedelta(days=8))
        self.assertEqual((justo.dcasa_za_ingreso_tipo, pasado.dcasa_za_ingreso_tipo), ('nuevo', 'acumulado'))

    def test_sin_ventana_mira_cuando_nacio_la_oportunidad_y_sin_nada_es_nuevo(self):
        partner = self.ficha('Web Vieja', '61031005')
        lead = self.env['crm.lead'].create({'name': 'Formulario web', 'partner_id': partner.id})
        self.env.cr.execute(SQL('UPDATE crm_lead SET create_date = %s WHERE id = %s',
                                fields.Datetime.now() - timedelta(days=60), lead.id))
        lead.invalidate_recordset(['create_date'])
        self.assertEqual(self.caso(partner, fields.Datetime.now(), lead=lead).dcasa_za_ingreso_tipo, 'acumulado')
        self.assertEqual(self.caso(self.ficha('Carrito Solo', '61031006'), fields.Datetime.now())
                         .dcasa_za_ingreso_tipo, 'nuevo')

    def test_el_cliente_propio_es_nuevo_aunque_su_oportunidad_sea_vieja(self):
        partner = self.ficha('Propio Viejo', '61031007')
        lead = self.env['crm.lead'].create({'name': 'Vieja', 'partner_id': partner.id})
        self.env.cr.execute(SQL('UPDATE crm_lead SET create_date = %s WHERE id = %s',
                                fields.Datetime.now() - timedelta(days=90), lead.id))
        caso = self.caso(partner, fields.Datetime.now(), lead=lead, origen='propio')
        self.assertEqual(caso.dcasa_za_ingreso_tipo, 'nuevo')

    def test_quien_abre_puede_decirlo_y_la_marca_no_cambia_despues(self):
        Caso = self.Caso.sudo().with_context(dcasa_za_ingreso_tipo='acumulado')
        caso = Caso.create({'partner_id': self.ficha('Marcado', '61031008').id, 'motivo_ingreso': 'caliente',
                            'pasado_en': fields.Datetime.now()})
        self.assertEqual(caso.dcasa_za_ingreso_tipo, 'acumulado', 'aunque por la fecha sería nuevo')
        self.assertEqual(self.Caso.browse()._za_marcar_ingreso(), 0, 'lo ya marcado no se vuelve a tocar')
        self.assertEqual(caso.dcasa_za_ingreso_tipo, 'acumulado')

    def test_la_migracion_llena_lo_vacio_con_la_misma_regla(self):
        ahora = fields.Datetime.now()
        bloque = self.caso(self.ficha('Bloque Viejo', '61031009'), ahora,
                           texto='Asignar en bloque (acumulados): nadie le dio seguimiento; lo pasó Gerente.')
        viejo = self.caso(self.ficha('Mig Viejo', '61031010'), ahora, desde=ahora - timedelta(days=30))
        nuevo = self.caso(self.ficha('Mig Nuevo', '61031011'), ahora, desde=ahora - timedelta(hours=2))
        self.assertEqual(bloque.dcasa_za_ingreso_tipo, 'acumulado', 'el texto de «acumulados» ya lo reconoce')
        casos = bloque | viejo | nuevo
        self.env.cr.execute(SQL('UPDATE dcasa_za_caso SET dcasa_za_ingreso_tipo = NULL WHERE id = ANY(%s)', casos.ids))
        casos.invalidate_recordset()
        self.assertGreaterEqual(self.Caso.browse()._za_marcar_ingreso(), 3)
        self.assertEqual(casos.mapped('dcasa_za_ingreso_tipo'), ['acumulado', 'acumulado', 'nuevo'])


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestAcumuladosEnBloqueMarcados(AcumuladosZonaCase):

    def test_los_acumulados_en_bloque_son_del_acumulado_aunque_hayan_escrito_hace_poco(self):
        partner, _conv, _lead = self.huerfano('Bloque Reciente', '61032001')
        self.env.cr.execute(SQL('UPDATE dcasa_conversacion SET ultimo_mensaje_cliente = %s WHERE partner_id = %s',
                                fields.Datetime.now() - timedelta(hours=30), partner.id))
        self.env['dcasa.conversacion'].invalidate_model()
        self.acum(aplicar=True)
        caso = self.el_caso(partner)
        self.assertTrue(caso, 'entró a la Zona')
        self.assertEqual(caso.dcasa_za_ingreso_tipo, 'acumulado', 'lo marca la herramienta, no la fecha')


@tagged('post_install', '-at_install')
@freeze_time(HOY)
class TestEntradasPorMes(EntradasCase):

    def test_nuevos_acumulado_y_volvieron_por_mes_con_contactados_y_ventas(self):
        feb, mar = datetime(2027, 2, 10, 15), datetime(2027, 3, 10, 15)
        # Febrero: un cliente nuevo (después vuelve en marzo) y uno del acumulado.
        ida = self.ficha('Vuelve Luego', '61033001')
        primero = self.caso(ida, feb, etapa='perdido', desde=feb - timedelta(days=1), contactado=feb)
        acum = self.caso(self.ficha('Acum Feb', '61033002'), feb, desde=feb - timedelta(days=45))
        # Marzo: dos nuevos (uno contactado y con ventas), el que volvió y otro de la misma empresa que uno de febrero.
        empresa = self.ficha('Muebles SA', '61033003', is_company=True)
        self.caso(empresa, feb, etapa='perdido', desde=feb - timedelta(hours=5))
        contacto = self.ficha('Ana de Muebles SA', '61033004', parent_id=empresa.id)
        self.caso(contacto, mar, desde=mar - timedelta(hours=5))
        n1 = self.caso(self.ficha('Nuevo Uno', '61033005'), mar, desde=mar - timedelta(hours=3), contactado=mar)
        self.caso(self.ficha('Nuevo Dos', '61033006'), mar, desde=mar - timedelta(days=2))
        volvio = self.caso(ida, mar, desde=mar - timedelta(hours=1), contactado=mar)
        self.venta(n1, 15000)
        self.venta(n1, 5050)
        self.venta(n1, 99999, estado='anulada')
        self.venta(n1, 77777, estado='sin_mensaje')
        self.venta(volvio, 2000)
        self.venta(acum, 1000)
        self.venta(primero, 500, estado='anulada')
        datos = self.entradas()
        self.assertEqual([m['mes'] for m in datos['meses']], ['2027-03', '2027-02'], 'el más nuevo arriba')
        febrero, marzo = self.mes(datos, '2027-02'), self.mes(datos, '2027-03')
        self.assertEqual(febrero['nombre'], 'febrero 2027')
        self.assertEqual(
            {g: (febrero[g]['casos'], febrero[g]['contactados'], febrero[g]['ventas'], febrero[g]['monto'])
             for g in ('nuevos', 'acumulado', 'volvieron')},
            {'nuevos': (2, 1, 0, 0.0), 'acumulado': (1, 0, 1, 10.0), 'volvieron': (0, 0, 0, 0.0)})
        self.assertEqual(
            {g: (marzo[g]['casos'], marzo[g]['contactados'], marzo[g]['ventas'], marzo[g]['monto'])
             for g in ('nuevos', 'acumulado', 'volvieron')},
            # el contacto de Muebles SA es de la misma ficha comercial que entró en febrero: volvió
            {'nuevos': (2, 1, 2, 200.5), 'acumulado': (0, 0, 0, 0.0), 'volvieron': (2, 1, 1, 20.0)})
        self.assertEqual(marzo['nuevos']['pct_contactados'], 50.0)
        self.assertEqual((marzo['total']['casos'], marzo['total']['monto']), (4, 220.5))
        self.assertEqual((datos['total']['nuevos']['casos'], datos['total']['total']['casos']), (4, 7))
        self.assertEqual(datos['total']['total']['monto'], 230.5, 'solo atribuciones activas')

    def test_los_meses_son_de_panama(self):
        # 31 de marzo a las 10 p. m. en Panamá (1 de abril a las 3 a. m. en UTC): es de marzo.
        self.caso(self.ficha('Fin De Mes', '61034001'), datetime(2027, 4, 1, 3), desde=datetime(2027, 3, 31, 1))
        # 1 de febrero a las 0:30 de Panamá: es de febrero, no de enero.
        self.caso(self.ficha('Inicio De Mes', '61034002'), datetime(2027, 2, 1, 5, 30),
                  desde=datetime(2027, 1, 31, 5))
        datos = self.entradas('2027-01', '2027-04')
        self.assertEqual({m['mes']: m['nuevos']['casos'] for m in datos['meses']},
                         {'2027-04': 0, '2027-03': 1, '2027-02': 1, '2027-01': 0})

    def test_sin_meses_va_desde_el_primer_caso_hasta_hoy_y_valida(self):
        self.caso(self.ficha('El Primero', '61035001'), datetime(2027, 2, 3, 15))
        datos = self.Caso.sudo()._za_entradas_por_mes()
        self.assertEqual(datos['hasta_mes'], '2027-04')
        self.assertLessEqual(datos['desde_mes'], '2027-02')
        for malo in ('2027-13', '27-03', '2027/03', 202703):
            with self.assertRaises(UserError):
                self.Caso.sudo()._za_entradas_por_mes(malo)
        with self.assertRaises(UserError):
            self.Caso.sudo()._za_entradas_por_mes('2027-03', '2027-02')
        with self.assertRaises(UserError):
            self.Caso.sudo()._za_entradas_por_mes('2020-01', '2027-03')

    def test_la_api_es_solo_de_gerencia(self):
        self.caso(self.ficha('Permisos', '61036001'), datetime(2027, 3, 5, 15))
        self.assertEqual(self.entradas(usuario=self.gerente)['meses'], self.entradas()['meses'])
        self.assertTrue(self.entradas(usuario=self.admin)['meses'])
        for usuario in (self.persona, self.agente, self.vendedora, self.caja):
            with self.assertRaises(AccessError):
                self.entradas(usuario=usuario)


@tagged('post_install', '-at_install')
@freeze_time(HOY)
class TestHerramientaEntradasPorMes(EntradasCase):

    def test_quien_la_ve(self):
        self.assertIn(E.CLAVE_CONTEXTO, self.Caso._fields)
        for usuario in (self.gerente, self.admin, self.agente_gerencia):
            self.assertIn('zona_entradas_por_mes', self.nombres(usuario), usuario.login)
        for usuario in (self.agente_zona, self.agente, self.persona, self.vendedora, self.persona_con_llave):
            self.assertNotIn('zona_entradas_por_mes', self.nombres(usuario), usuario.login)
            self.assertFalse(self.correr(usuario, 'zona_entradas_por_mes').get('ok'), usuario.login)

    def test_dice_lo_mismo_que_la_pantalla_y_cumple_el_contrato(self):
        n = self.caso(self.ficha('Herr Nuevo', '61037001'), datetime(2027, 3, 5, 15), contactado=datetime(2027, 3, 6))
        self.venta(n, 12345)
        self.caso(self.ficha('Herr Acum', '61037002'), datetime(2027, 3, 5, 15), desde=datetime(2027, 1, 2))
        argumentos = {'desde_mes': '2027-02', 'hasta_mes': '2027-03'}
        for usuario in (self.gerente, self.agente_gerencia):
            datos = self.bien(usuario, 'zona_entradas_por_mes', argumentos)
            self.assertEqual(datos['meses'], self.entradas()['meses'])
        marzo = self.mes(datos, '2027-03')
        self.assertEqual((marzo['nuevos']['casos'], marzo['nuevos']['contactados'], marzo['nuevos']['monto'],
                          marzo['acumulado']['casos']), (1, 1, 123.45, 1))
        self.assertNotIn('61037001', str(datos), 'ni celulares ni nombres: solo cuentas')
        self.assertIn('AAAA-MM', self.mal(self.gerente, 'zona_entradas_por_mes', {'desde_mes': 'marzo'}))
        spec = self.env['brian.herramientas']._todas()['zona_entradas_por_mes']
        self.assertLessEqual(len(spec['parametros']), 5)
        self.assertLess(len(spec['descripcion']), 260)
        self.assertEqual((spec['nivel'], spec['agentes']), ('lectura', True))
