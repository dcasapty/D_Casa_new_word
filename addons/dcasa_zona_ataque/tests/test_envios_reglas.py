"""Las reglas puras de los envíos especiales: la hora de Panamá, el reparto por hora, los mensajes y el pase de la
web."""
from datetime import datetime, time

from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.addons.dcasa_zona_ataque.models import plantilla as P
from odoo.addons.dcasa_zona_ataque.models import rafaga_reglas as RR
from odoo.addons.dcasa_zona_ataque.models import reglas as R
from odoo.addons.dcasa_zona_ataque.models import web_reglas as W
from odoo.tests import BaseCase, tagged

TODO_EL_DIA = H.Horario(time(0, 0), time(23, 59))
OFICINA = H.Horario(time(8, 0), time(17, 0), frozenset({1, 2, 3, 4, 5, 6}))


def utc(texto):
    return datetime.fromisoformat(texto)


@tagged('post_install', '-at_install')
class TestHoraDePanama(BaseCase):

    def test_la_hora_empieza_en_punto_en_el_reloj_de_panama(self):
        # 10:37 a. m. en Panamá = 15:37 UTC
        self.assertEqual(RR.inicio_de_la_hora(utc('2026-12-07 15:37:12'), TODO_EL_DIA), utc('2026-12-07 15:00:00'))
        # 11:59:59 p. m. de Panamá (4:59:59 UTC del día siguiente): sigue siendo la hora de las 11 p. m.
        self.assertEqual(RR.inicio_de_la_hora(utc('2026-12-08 04:59:59'), TODO_EL_DIA), utc('2026-12-08 04:00:00'))
        self.assertEqual(RR.inicio_de_la_hora(utc('2026-12-08 05:00:00'), TODO_EL_DIA), utc('2026-12-08 05:00:00'))


@tagged('post_install', '-at_install')
class TestElPlanDeSalidas(BaseCase):
    AHORA = utc('2026-12-07 15:00:00')   # 10:00 a. m. en Panamá
    HORA = utc('2026-12-07 15:00:00')

    def plan(self, cantidad, limite, usados=None, ahora=None, horario=TODO_EL_DIA, laboral=False):
        return RR.plan_de_salidas(cantidad, ahora or self.AHORA, limite, usados or {}, horario, laboral)

    def test_el_primero_sale_ya_y_el_resto_se_reparte_parejo_dentro_de_la_hora(self):
        self.assertEqual(self.plan(5, 5), [
            (self.HORA, None), (self.HORA, utc('2026-12-07 15:12:00')), (self.HORA, utc('2026-12-07 15:24:00')),
            (self.HORA, utc('2026-12-07 15:36:00')), (self.HORA, utc('2026-12-07 15:48:00'))])

    def test_lo_que_no_cabe_pasa_a_la_hora_siguiente(self):
        plan = self.plan(7, 5)
        self.assertEqual(len(plan), 7)
        self.assertEqual([hora for hora, _c in plan].count(self.HORA), 5)
        siguiente = utc('2026-12-07 16:00:00')
        self.assertEqual(plan[5], (siguiente, utc('2026-12-07 16:00:00')), 'en la hora siguiente nada sale «ya»')
        self.assertEqual(plan[6], (siguiente, utc('2026-12-07 16:12:00')))

    def test_lo_que_ya_se_gasto_en_esa_hora_se_descuenta(self):
        plan = self.plan(3, 5, usados={self.HORA: 3})
        self.assertEqual(plan, [(self.HORA, utc('2026-12-07 15:36:00')), (self.HORA, utc('2026-12-07 15:48:00')),
                                (utc('2026-12-07 16:00:00'), utc('2026-12-07 16:00:00'))],
                         'los lugares que ya se gastaron son los primeros: el siguiente sale a su minuto, no ya')

    def test_con_la_hora_llena_todo_va_a_la_siguiente(self):
        plan = self.plan(2, 5, usados={self.HORA: 5})
        self.assertEqual(plan, [(utc('2026-12-07 16:00:00'), utc('2026-12-07 16:00:00')),
                                (utc('2026-12-07 16:00:00'), utc('2026-12-07 16:12:00'))])

    def test_al_final_de_la_hora_lo_que_ya_paso_no_cuenta(self):
        plan = self.plan(2, 5, ahora=utc('2026-12-07 15:50:00'))
        self.assertEqual([hora for hora, _c in plan], [utc('2026-12-07 16:00:00')] * 2, 'ya no queda lugar en la hora')

    def test_nada_se_programa_en_el_pasado_ni_a_menos_de_2_minutos(self):
        plan = self.plan(3, 20, ahora=utc('2026-12-07 15:00:30'))
        self.assertIsNone(plan[0][1])
        for _hora, cuando in plan[1:]:
            self.assertGreaterEqual(cuando, utc('2026-12-07 15:02:30'))
            self.assertEqual((cuando.second, cuando.microsecond), (0, 0), 'a minuto entero')

    def test_con_horario_laboral_lo_que_sale_fuera_de_horario_espera_a_que_abra(self):
        # domingo 6 de diciembre, 6:00 p. m. en Panamá (23:00 UTC): cerrado hasta el lunes a las 8:00 a. m. (13:00 UTC)
        plan = self.plan(2, 5, ahora=utc('2026-12-06 23:00:00'), horario=OFICINA, laboral=True)
        apertura = utc('2026-12-07 13:00:00')
        self.assertEqual(plan, [(apertura, apertura), (apertura, utc('2026-12-07 13:12:00'))])

    def test_sin_limite_o_sin_nada_que_enviar_no_hay_plan(self):
        self.assertEqual(self.plan(0, 5), [])
        self.assertEqual(self.plan(3, 0), [])

    def test_con_un_limite_alto_nada_se_sale_de_la_hora(self):
        plan = self.plan(100, 100, ahora=utc('2026-12-07 15:00:00'))
        self.assertEqual(len(plan), 100)
        self.assertTrue(all(c is None or c < utc('2026-12-07 16:00:00') for _h, c in plan))

    def test_cuando_vuelve_a_haber_lugar(self):
        ahora = utc('2026-12-07 15:20:00')
        self.assertIsNone(RR.cuando_abre(ahora, TODO_EL_DIA, 5, {self.HORA: 4}))
        self.assertEqual(RR.cuando_abre(ahora, TODO_EL_DIA, 5, {self.HORA: 5}), utc('2026-12-07 16:00:00'))
        lleno = {self.HORA: 5, utc('2026-12-07 16:00:00'): 5}
        self.assertEqual(RR.cuando_abre(ahora, TODO_EL_DIA, 5, lleno), utc('2026-12-07 17:00:00'))


@tagged('post_install', '-at_install')
class TestLosMensajesDelEnvioMasivo(BaseCase):

    def test_solo_acepta_las_claves_que_ese_mensaje_siempre_tiene(self):
        self.assertEqual(P.claves_desconocidas('Hola {nombre}, soy {firma}: {producto}', 'masivo_interes'), [])
        self.assertEqual(P.claves_desconocidas('Hola {Nombre} {apartado}', 'masivo_interes'), ['Nombre', 'apartado'])
        self.assertEqual(P.claves_desconocidas('{cotizacion}', 'masivo_apartado'), ['cotizacion'])
        self.assertEqual(P.claves_desconocidas('{apartado} {vence}', 'masivo_apartado'), [])

    def test_la_firma_es_la_de_la_vendedora_o_la_del_equipo(self):
        self.assertEqual(P.firma_para_el_texto('Hillary Gómez', 'Hillary'), "Hillary de D'CASA")
        self.assertEqual(P.firma_para_el_texto('', "el equipo de D'CASA"), "del equipo de D'CASA")

    def test_el_producto_es_el_primero_de_la_cotizacion_y_nunca_trae_cifras(self):
        self.assertEqual(P.producto_de(['Cama Queen Luxor']), 'Cama Queen Luxor')
        self.assertEqual(P.producto_de(['Cama Queen Luxor', 'Mesa de noche']), 'Cama Queen Luxor y otro producto')
        self.assertEqual(P.producto_de(['Cama Luxor', 'Mesa', 'Silla']), 'Cama Luxor y 2 más')
        self.assertEqual(P.producto_de(['Cama King 6877']), 'Cama King 6877', 'el modelo del catálogo sí se dice')
        self.assertEqual(P.producto_de(['Sofá $899']), P.PRODUCTO_POR_DEFECTO, 'un precio en el nombre no se dice')
        self.assertEqual(P.producto_de([], 'sofá de 599'), P.PRODUCTO_POR_DEFECTO,
                         'lo que escribió el cliente sí se filtra')
        self.assertEqual(P.producto_de([], 'colchón queen'), 'colchón queen')
        self.assertEqual(P.producto_de([], ''), P.PRODUCTO_POR_DEFECTO)


@tagged('post_install', '-at_install')
class TestElPaseDeLaWebSinChat(BaseCase):

    def decidir(self, **kw):
        valores = {'horas_sin_movimiento': 30, 'tiene_apartado': False, 'tiene_carrito': False,
                   'tiene_cotizacion': False, 'senales': [], 'lo_atiende_una_vendedora': False}
        return W.decidir_pase_web(**{**valores, **kw})

    def test_antes_de_un_dia_sin_movimiento_todavia_no(self):
        self.assertEqual(self.decidir(horas_sin_movimiento=23.9, tiene_carrito=True)[0], R.ESPERAR)
        self.assertEqual(self.decidir(horas_sin_movimiento=24, tiene_carrito=True)[0], R.PASAR)

    def test_si_una_vendedora_lo_trae_se_le_deja(self):
        self.assertEqual(self.decidir(tiene_carrito=True, lo_atiende_una_vendedora=True)[0], R.ESPERAR)

    def test_pasa_con_apartado_carrito_cotizacion_o_senales(self):
        self.assertEqual(self.decidir(tiene_apartado=True)[:2], (R.PASAR, 'apartado'))
        self.assertEqual(self.decidir(tiene_carrito=True)[:2], (R.PASAR, 'apartado'))
        self.assertEqual(self.decidir(tiene_cotizacion=True)[:2], (R.PASAR, 'cotizacion'))
        decision, motivo, por_que = self.decidir(senales=[('precio', 'Pidió precio o cotización')])
        self.assertEqual((decision, motivo), (R.PASAR, 'intencion'))
        self.assertIn('pidió precio', por_que)

    def test_sin_nada_que_diga_que_quiere_comprar_se_descarta_con_su_porque(self):
        decision, motivo, por_que = self.decidir()
        self.assertEqual((decision, motivo), (R.DESCARTAR, ''))
        self.assertIn('no mostró intención de compra', por_que)
