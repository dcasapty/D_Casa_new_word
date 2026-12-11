"""«Cotización que vence hoy o mañana» como señal explícita en el orden de la cola (pedido de la dueña, 2026-12-11,
tanda 4): sube en la puntuación con un peso que Gerencia cambia en Ajustes de la Zona (1.0 de fábrica, 0 = apagado),
pero NUNCA pasa por encima de quien acaba de contestar ni de lo que ya manda la cola (a quien ya se le escribió y
espera, al final). Reglas puras, el ajuste, el orden de la cola y lo que ven la pantalla, ``ver_caso`` y
``ficha_del_caso``."""
from datetime import date, timedelta
from unittest.mock import patch

from freezegun import freeze_time

from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM
from odoo.addons.dcasa_zona_ataque.models import reglas as R
from odoo.exceptions import ValidationError
from odoo.tests import BaseCase, tagged

from .common import AHORA
from .comun_agentes_za import AgenteZaCase

TEXTO = "Buenos días, soy Hillary de D'CASA. ¿Pudiste ver la cama?"
HOY = date(2026, 12, 7)     # el día de AHORA en Panamá (lunes 10:00 a. m.)


@tagged('post_install', '-at_install')
class TestReglasDeLoQueVencePronto(BaseCase):

    def test_hoy_manana_y_despues(self):
        self.assertEqual(R.vence_pronto(HOY, HOY), 'hoy')
        self.assertEqual(R.vence_pronto(HOY + timedelta(days=1), HOY), 'manana')
        self.assertEqual(R.vence_pronto(HOY + timedelta(days=2), HOY), '', 'pasado mañana todavía no urge')
        self.assertEqual(R.vence_pronto(HOY + timedelta(days=30), HOY), '')

    def test_sin_fecha_o_ya_vencida_no_cuenta(self):
        self.assertEqual(R.vence_pronto(None, HOY), '')
        self.assertEqual(R.vence_pronto(False, HOY), '')
        self.assertEqual(R.vence_pronto(HOY - timedelta(days=1), HOY), '', 'ayer ya venció: no es «por vencer»')

    def test_el_peso_suma_solo_a_quien_vence_pronto(self):
        filas = [{'id': 1, 'valor': 100.0, 'cantidad': 1, 'temperatura': '2', 'vence_pronto': True},
                 {'id': 2, 'valor': 100.0, 'cantidad': 1, 'temperatura': '2', 'vence_pronto': False},
                 {'id': 3, 'valor': 100.0, 'cantidad': 1, 'temperatura': '2'}]
        con = R.puntuaciones(filas, 1.0, 1.0, 1.0)
        self.assertAlmostEqual(con[1] - con[2], 1.0, places=4)
        self.assertEqual(con[2], con[3], 'sin la señal es igual que con la señal en falso')
        sin = R.puntuaciones(filas, 1.0, 1.0, 0.0)
        self.assertEqual(sin[1], sin[2], 'con el peso en cero la señal no cuenta')
        self.assertEqual(R.puntuaciones(filas), sin, 'sin decirlo, tampoco cuenta (las llamadas de antes no cambian)')

    def test_un_frio_que_vence_pronto_le_gana_a_un_caliente_igual_que_no(self):
        filas = [{'id': 1, 'valor': 500.0, 'cantidad': 1, 'temperatura': '1', 'vence_pronto': True},
                 {'id': 2, 'valor': 500.0, 'cantidad': 1, 'temperatura': '3', 'vence_pronto': False}]
        puntos = R.puntuaciones(filas, 1.0, 1.0, R.PESO_VENCE_PRONTO_DE_FABRICA)
        self.assertGreater(puntos[1], puntos[2], 'el escalón de fábrica es claro: pesa más que la temperatura sola')

    def test_el_escalon_de_fabrica_no_es_una_cifra_de_negocio(self):
        self.assertEqual((R.PESO_VENCE_PRONTO_DE_FABRICA, 1.0), (1.0, 1.0), 'la misma escala que los otros dos pesos')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaColaConLoQueVencePronto(AgenteZaCase):

    def setUp(self):
        super().setUp()
        self.gerencia_za = self.Caso.with_user(self.gerente)

    def caso_con_cotizacion(self, nombre, celular, vence_en=None, temperatura=CRM.FRIO, persona=None, precio=None):
        """Un cliente con su caso y una cotización abierta que vence en ``vence_en`` días (``None`` = sin fecha)."""
        partner, conv, lead = self.cliente(nombre, celular, temperatura=temperatura, horas=30)
        orden = self.cotizacion(partner, lead)
        orden.order_line.write({'price_unit': precio or 1000.0})
        orden.validity_date = HOY + timedelta(days=vence_en) if vence_en is not None else False
        return self.pasar(partner, conv, lead, persona=persona or self.persona)

    def ids(self, filtro, usuario=None):
        za = self.Caso.with_user(usuario) if usuario else self.gerencia_za
        return [c['id'] for c in za.za_cola(filtro)['casos']]

    def puntos(self):
        """``{caso.id: puntuación}`` como la calcula la cola: todos los casos juntos (se miden contra lo más alto)."""
        return {c['id']: c['puntuacion'] for c in self.gerencia_za.za_cola('todos')['casos']}

    def poner_peso(self, peso):
        """Cambia el ajuste y limpia lo calculado: dentro de una prueba todo es UNA sola transacción (en producción,
        cada petición empieza de cero)."""
        self.za.peso_vence_pronto = peso
        self.env.invalidate_all()

    # --- la puntuación ---------------------------------------------------------------------------------------------

    def test_hoy_y_manana_suben_y_pasado_manana_o_sin_fecha_no(self):
        hoy = self.caso_con_cotizacion('Vence Hoy', '61019001', vence_en=0)
        manana = self.caso_con_cotizacion('Vence Manana', '61019002', vence_en=1)
        despues = self.caso_con_cotizacion('Vence Despues', '61019003', vence_en=2)
        sin_fecha = self.caso_con_cotizacion('Sin Fecha', '61019004', vence_en=None)
        self.assertEqual((hoy.cotizacion_vence, manana.cotizacion_vence, despues.cotizacion_vence,
                          sin_fecha.cotizacion_vence), ('hoy', 'manana', False, False))
        puntos = self.puntos()
        self.assertEqual(puntos[hoy.id], puntos[manana.id])
        self.assertAlmostEqual(puntos[hoy.id] - puntos[despues.id], 1.0, places=3, msg='el escalón de fábrica: 1.0')
        self.assertEqual(puntos[despues.id], puntos[sin_fecha.id])

    def test_en_la_cola_el_que_vence_pronto_va_arriba_aunque_sea_mas_frio_y_mas_barato(self):
        caliente = self.caso_con_cotizacion('Caliente Normal', '61019011', vence_en=10, temperatura=CRM.CALIENTE)
        urgente = self.caso_con_cotizacion('Frio Que Vence', '61019012', vence_en=1, temperatura=CRM.FRIO)
        self.assertEqual(self.ids('todos'), [urgente.id, caliente.id])
        puntos = self.puntos()
        self.assertGreater(puntos[urgente.id], puntos[caliente.id])

    def test_el_ajuste_en_cero_lo_apaga_y_la_cola_vuelve_a_ser_la_de_antes(self):
        caliente = self.caso_con_cotizacion('Caliente Normal', '61019021', vence_en=10, temperatura=CRM.CALIENTE)
        urgente = self.caso_con_cotizacion('Frio Que Vence', '61019022', vence_en=1, temperatura=CRM.FRIO)
        self.assertEqual(self.ids('todos'), [urgente.id, caliente.id])
        self.poner_peso(0.0)
        self.assertEqual(self.ids('todos'), [caliente.id, urgente.id], 'sin el peso manda solo el valor y el interés')
        puntos = self.puntos()
        self.assertAlmostEqual(puntos[caliente.id] - puntos[urgente.id], 1.0 - 1 / 3, places=3)
        # La fila dice igual que vence mañana: es un dato, el orden es lo que apaga el peso.
        self.assertEqual(urgente.cotizacion_vence, 'manana')

    def test_un_peso_mas_grande_sube_mas(self):
        a = self.caso_con_cotizacion('Hoy Frio', '61019031', vence_en=0, temperatura=CRM.FRIO)
        b = self.caso_con_cotizacion('Caliente Caro', '61019032', vence_en=10, temperatura=CRM.CALIENTE, precio=5000.0)
        self.assertEqual(self.ids('todos'), [b.id, a.id], 'con 1.0 el caliente que cotizó cinco veces más todavía gana')
        self.poner_peso(3.0)
        self.assertEqual(self.ids('todos'), [a.id, b.id])

    def test_nunca_pasa_por_encima_de_quien_acaba_de_contestar(self):
        urgente = self.caso_con_cotizacion('Vence Hoy', '61019041', vence_en=0, temperatura=CRM.CALIENTE, precio=9000.0)
        contesto = self.caso_con_cotizacion('Contesto Ahora', '61019042', vence_en=None, temperatura=CRM.FRIO,
                                            precio=10.0)
        self.Caso.with_user(self.persona).za_enviar(contesto.id, TEXTO)
        self.del_cliente(contesto.conversacion_id, 'Sí, dime', minutos=3)
        self.poner_peso(R.MAX_PESO_VENCE_PRONTO)     # el peso más grande que se deja poner
        puntos = self.puntos()
        self.assertGreater(puntos[urgente.id], puntos[contesto.id] + 5, 'su puntuación es mucho más alta y aun así...')
        for filtro in ('todos', 'mios', 'por_escribir'):
            self.assertEqual(self.ids(filtro, self.persona if filtro == 'mios' else None)[0], contesto.id, filtro)
        self.assertEqual(self.ids('respondieron'), [contesto.id])

    def test_a_quien_ya_se_le_escribio_y_espera_siempre_va_al_final_aunque_su_cotizacion_venza_hoy(self):
        """El punto 3 de la tarea: la lista «Por prioridad» no sube a los que ya tienen su mensaje y no contestaron."""
        escrito = self.caso_con_cotizacion('Ya Escrito Vence Hoy', '61019051', vence_en=0, temperatura=CRM.CALIENTE,
                                           precio=9000.0)
        nuevo = self.caso_con_cotizacion('Nunca Escrito', '61019052', vence_en=None, temperatura=CRM.FRIO, precio=10.0)
        otro = self.caso_con_cotizacion('Otro Nunca Escrito', '61019053', vence_en=1, temperatura=CRM.FRIO, precio=10.0)
        self.Caso.with_user(self.persona).za_enviar(escrito.id, TEXTO)
        puntos = self.puntos()
        self.assertGreater(puntos[escrito.id], puntos[nuevo.id] + 1, 'su puntuación es la más alta')
        for filtro, usuario in (('todos', None), ('mios', self.persona)):
            orden = self.ids(filtro, usuario)
            self.assertEqual(orden[-1], escrito.id, f'{filtro}: el ya escrito, al final')
            self.assertEqual(set(orden[:-1]), {nuevo.id, otro.id}, filtro)
        self.assertEqual(self.ids('por_escribir'), [otro.id, nuevo.id], 'el que vence mañana, antes que el que no')
        self.assertEqual(self.ids('ya_escritos'), [escrito.id])

    def test_el_dia_se_cuenta_en_panama_no_en_utc(self):
        """A las 10 p. m. del lunes en Panamá ya es martes en UTC: una cotización «válida hasta el lunes» vence HOY."""
        caso = self.caso_con_cotizacion('Vence A La Noche', '61019061', vence_en=0)
        with freeze_time('2026-12-08 03:00:00'):     # lunes 22:00 en Panamá
            caso.invalidate_recordset()
            self.assertEqual(caso.cotizacion_vence, 'hoy')
        with freeze_time('2026-12-08 12:00:00'):     # martes 07:00 en Panamá: ya venció (y deja de ser «abierta»)
            caso.invalidate_recordset()
            self.assertFalse(caso.cotizacion_vence)
            self.assertFalse(caso.cotizacion_id)

    def test_una_cotizacion_ya_vencida_no_sube(self):
        caso = self.caso_con_cotizacion('Ya Vencio', '61019071', vence_en=-1)
        self.assertFalse(caso.cotizacion_vence)
        self.assertFalse(caso.cotizacion_id, 'una cotización vencida no cuenta como abierta')

    # --- el ajuste -------------------------------------------------------------------------------------------------

    def test_de_fabrica_el_peso_es_uno_y_se_valida(self):
        self.assertEqual(self.za.peso_vence_pronto, 1.0)
        for malo in (-0.5, R.MAX_PESO_VENCE_PRONTO + 1):
            with self.assertRaises(ValidationError):
                self.za.peso_vence_pronto = malo
        self.za.peso_vence_pronto = 0.0     # apagado: se puede
        self.assertEqual(self.za.peso_vence_pronto, 0.0)

    # --- lo que ven la pantalla y los agentes ----------------------------------------------------------------------

    def test_la_fila_y_la_tarjeta_dicen_cuando_vence(self):
        caso = self.caso_con_cotizacion('Vence Mañana', '61019081', vence_en=1)
        fila = self.Caso.with_user(self.persona).za_cola('mios')['casos'][0]
        self.assertEqual((fila['id'], fila['cotizacion_vence']), (caso.id, 'manana'))
        self.assertEqual(self.Caso.with_user(self.persona).za_tarjeta(caso.id)['cotizacion_vence'], 'manana')
        sin = self.caso_con_cotizacion('Sin Prisa', '61019082', vence_en=20)
        self.assertIsNone(self.Caso.with_user(self.persona).za_tarjeta(sin.id)['cotizacion_vence'])

    def test_ver_caso_y_ficha_del_caso_dicen_cuando_vence(self):
        hoy = self.caso_con_cotizacion('Vence Hoy', '61019091', vence_en=0)
        manana = self.caso_con_cotizacion('Vence Manana', '61019092', vence_en=1)
        despues = self.caso_con_cotizacion('Vence Despues', '61019093', vence_en=5)
        for caso, esperado in ((hoy, 'hoy'), (manana, 'mañana'), (despues, None)):
            ver = self.bien(self.agente_zona, 'ver_caso', {'caso_id': caso.id})
            self.assertEqual(ver['caso']['la_cotizacion_vence'], esperado)
            ficha = self.bien(self.agente_zona, 'ficha_del_caso', {'caso_id': caso.id})['ficha']
            self.assertEqual(ficha['caso']['la_cotizacion_vence'], esperado)
        cola = self.bien(self.agente_zona, 'cola_de_ataque', {'limite': 10})
        self.assertEqual({c['cliente']['nombre']: c['la_cotizacion_vence'] for c in cola['casos']},
                         {'Vence Hoy': 'hoy', 'Vence Manana': 'mañana', 'Vence Despues': None})

    def test_el_orden_de_la_cola_para_un_agente_es_el_mismo(self):
        caliente = self.caso_con_cotizacion('Caliente Normal', '61019101', vence_en=10, temperatura=CRM.CALIENTE)
        urgente = self.caso_con_cotizacion('Frio Que Vence', '61019102', vence_en=0, temperatura=CRM.FRIO)
        cola = self.bien(self.agente_zona, 'cola_de_ataque', {'limite': 10})
        self.assertEqual([c['caso_id'] for c in cola['casos']], [urgente.id, caliente.id])


ENTREGA_DE_PRUEBA = {
    'pedido': 'S99999', 'estado': 'en_camino', 'titulo': 'En camino', 'texto': 'Tu pedido ya va hacia tu casa.',
    'fecha': '', 'partes': [], 'como_salio': '', 'hay_que_escribir': False,
}


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElGanchoDeLaEntregaVisible(AgenteZaCase):
    """La Zona no depende de los choferes: trae el gancho ``_za_entrega_visible`` (vacío) y ``dcasa_choferes`` lo llena.
    Aquí se prueba que lo que el gancho devuelva llega a la pantalla (``za_tarjeta``), a ``ver_caso`` y a
    ``ficha_del_caso``, y que sin entrega todo sigue igual. La lectura de verdad se prueba en ``dcasa_choferes``."""

    def setUp(self):
        super().setUp()
        self.partner, self.oficial, self.lead, self.caso = self.caso_de('Marta Entrega', '61019501')

    def con_entrega(self, dato=ENTREGA_DE_PRUEBA):
        return patch.object(type(self.env['dcasa.za.caso']), '_za_entrega_visible', lambda caso: dato)

    def test_sin_entrega_el_caso_se_ve_como_siempre(self):
        tarjeta = self.Caso.with_user(self.persona).za_tarjeta(self.caso.id)
        self.assertIsNone(tarjeta['entrega'])
        ver = self.bien(self.agente_zona, 'ver_caso', {'caso_id': self.caso.id})
        self.assertIsNone(ver['caso']['entrega_del_ultimo_pedido'])
        ficha = self.bien(self.agente_zona, 'ficha_del_caso', {'caso_id': self.caso.id})['ficha']
        self.assertIsNone(ficha['entrega_del_ultimo_pedido'])

    def test_la_cola_no_carga_la_entrega_de_cada_fila(self):
        """La lista se pide seguido: la entrega solo viaja en el detalle (tarjeta, ver_caso y ficha)."""
        with self.con_entrega():
            fila = self.Caso.with_user(self.persona).za_cola('mios')['casos'][0]
            self.assertNotIn('entrega', fila)
            cola = self.bien(self.agente_zona, 'cola_de_ataque', {'limite': 5})
            self.assertNotIn('entrega_del_ultimo_pedido', cola['casos'][0])

    def test_lo_que_trae_el_gancho_llega_a_la_pantalla_y_a_los_agentes(self):
        with self.con_entrega():
            tarjeta = self.Caso.with_user(self.persona).za_tarjeta(self.caso.id)
            self.assertEqual(tarjeta['entrega'], ENTREGA_DE_PRUEBA)
            ver = self.bien(self.agente_zona, 'ver_caso', {'caso_id': self.caso.id})
            self.assertEqual(ver['caso']['entrega_del_ultimo_pedido'], ENTREGA_DE_PRUEBA)
            ficha = self.bien(self.agente_zona, 'ficha_del_caso', {'caso_id': self.caso.id})['ficha']
            self.assertEqual(ficha['entrega_del_ultimo_pedido'], ENTREGA_DE_PRUEBA)
