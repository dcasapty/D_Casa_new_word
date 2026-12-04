"""Auditoría del 2026-12-03, lo de Juan: dice lo que el socio PUEDE USAR cuando no es su saldo, sus reglas hablan de las
misiones con las cifras de puntos.json, y el PIN que el cliente escribió no se queda legible en el historial."""
import copy
from datetime import timedelta

from odoo import fields
from odoo.addons.dcasa_socios.models import reglas as R
from odoo.tests import BaseCase, tagged

from ..models.herramientas_juan import MARCA_PIN_RETIRADO
from ..models.reglas_clientes import redactar
from .test_herramientas import HerramientasCase

PIN = '482915'


@tagged('post_install', '-at_install')
class TestJuanLoQuePuedeUsar(HerramientasCase):

    def setUp(self):
        super().setUp()
        self.ficha = self.conv.partner_id
        self.ficha._dcasa_asegurar_ficha()
        self.ficha._dcasa_guardar_pin(PIN)

    def saldo(self, pin=PIN):
        return self.salida('saldo_puntos', {'celular': '6123-4567', 'pin': pin})

    def registrar(self, texto='Hola', **kw):
        """Lo que el cliente acaba de escribir (el PIN se busca en lo reciente, no en todo el historial)."""
        kw.setdefault('ts', fields.Datetime.now())
        return super().registrar(texto, **kw)

    def test_con_puntos_de_misiones_sin_compra_dice_cuantos_puede_usar(self):
        Mov = self.env['dcasa.movimiento']
        Mov._asentar(self.ficha, 'mision', 250, 'socio', mision='registro', motivo='Misión de prueba')
        Mov._asentar(self.ficha, 'ajuste', 300, 'sistema', motivo='Saldo de prueba')
        datos = self.saldo()
        self.assertEqual((datos['puntos'], datos['puntos_que_puede_usar']), (550, 300))
        self.assertEqual(datos['puntos_que_puede_usar_texto'], '300 puntos')
        self.assertIn('primera compra', datos['nota'])

    def test_cuando_puede_usar_todo_no_se_dice_nada_mas(self):
        self.env['dcasa.movimiento']._asentar(self.ficha, 'ajuste', 1500, 'sistema', motivo='Saldo de prueba')
        datos = self.saldo()
        self.assertEqual(datos['puntos'], 1500)
        self.assertNotIn('puntos_que_puede_usar', datos)
        self.assertNotIn('nota', datos)

    # --- El PIN no se queda legible -------------------------------------------------------------------

    def test_el_pin_suelto_que_escribio_el_cliente_se_retira_del_historial(self):
        _conv, mensaje, _creado = self.registrar(PIN)
        _conv, otro, _creado = self.registrar(f'es {PIN}, gracias')
        self.assertTrue(self.saldo()['verificado'])
        self.assertEqual(mensaje.texto, MARCA_PIN_RETIRADO)
        self.assertEqual(otro.texto, f'es {MARCA_PIN_RETIRADO}, gracias')
        self.assertNotIn(PIN, ' '.join(self.conv.mensaje_ids.mapped('texto')))

    def test_tambien_si_el_pin_no_era_el_bueno(self):
        _conv, mensaje, _creado = self.registrar('593026')
        self.assertFalse(self.saldo(pin='593026')['verificado'])
        self.assertEqual(mensaje.texto, MARCA_PIN_RETIRADO)

    def test_no_toca_celulares_montos_ni_numeros_de_pedido(self):
        textos = (f'mi celular es 6123-4567 y el otro 6{PIN}1', f'pagué ${PIN} y {PIN}.50 con el pedido S{PIN}',
                  f'factura INV/2026/{PIN} y la {PIN}-2')
        mensajes = [self.registrar(texto)[1] for texto in textos]
        self.saldo()
        self.assertEqual([m.texto for m in mensajes], list(textos))

    def test_el_pin_escrito_con_espacios_guiones_o_puntos_tambien_se_retira(self):
        """Revisión 2026-12-04: «mi pin es 482 915» y «482-915» quedaban legibles: se buscaba «482915» pegado."""
        escritos = ('mi pin es 482 915', '482-915', 'mi pin de socio de dcasa es 48.29.15', 'es el 4829 15, gracias',
                    '4 8 2 9 1 5', PIN)
        mensajes = [self.registrar(texto)[1] for texto in escritos]
        self.assertTrue(self.saldo()['verificado'])
        self.assertEqual([m.texto for m in mensajes],
                         [f'mi pin es {MARCA_PIN_RETIRADO}', MARCA_PIN_RETIRADO,
                          f'mi pin de socio de dcasa es {MARCA_PIN_RETIRADO}', f'es el {MARCA_PIN_RETIRADO}, gracias',
                          MARCA_PIN_RETIRADO, MARCA_PIN_RETIRADO])
        self.assertNotRegex(' '.join(self.conv.mensaje_ids.mapped('texto')), r'482[ \-.]?9|48[ .\-]?29')

    def test_con_separadores_tampoco_toca_celulares_montos_ni_otros_numeros(self):
        textos = ('mi celular es 6123 4567 y el otro 6123-4567', f'pagué ${PIN[:3]} {PIN[3:]} y {PIN[:3]} {PIN[3:]}.50',
                  f'el pedido S{PIN[:3]} {PIN[3:]} y la {PIN[:3]} {PIN[3:]}-2', f'el número {PIN[:4]} {PIN[4:]}7',
                  f'factura INV/2026/{PIN[:3]} {PIN[3:]}')
        mensajes = [self.registrar(texto)[1] for texto in textos]
        self.saldo()
        self.assertEqual([m.texto for m in mensajes], list(textos))

    def test_acepta_el_pin_que_el_modelo_pasa_con_separadores(self):
        _conv, mensaje, _creado = self.registrar('482 915')
        self.saldo(pin='482-915')
        self.assertEqual(mensaje.texto, MARCA_PIN_RETIRADO)

    def test_nunca_tapa_el_celular_de_la_conversacion(self):
        _conv, mensaje, _creado = self.registrar('mi número es 50761234567 o 61234567')
        self.salida('saldo_puntos', {'celular': '6123-4567', 'pin': '61234567'})
        self.assertEqual(mensaje.texto, 'mi número es 50761234567 o 61234567')

    def test_solo_mira_lo_reciente(self):
        _conv, viejo, _creado = self.registrar(PIN, ts=fields.Datetime.now() - timedelta(days=3))
        self.saldo()
        self.assertEqual(viejo.texto, PIN, 'Un número de hace días no se toca')

    def test_no_toca_las_otras_conversaciones(self):
        otra, ajeno, _creado = self.registrar(PIN, id_externo='50765550101')
        self.assertNotEqual(otra, self.conv)
        self.saldo()
        self.assertEqual(ajeno.texto, PIN)


@tagged('post_install', '-at_install')
class TestReglasDeMisionesParaClientes(BaseCase):

    def setUp(self):
        super().setUp()
        self.reglas = R.cargar_reglas()

    def test_explica_las_misiones_con_las_cifras_de_puntos_json(self):
        resultado = redactar(self.reglas)
        texto = ' '.join(resultado['resumen'])
        for clave, puntos in R.misiones_activas(self.reglas).items():
            self.assertEqual(resultado['cifras'][f'mision_{clave}'], puntos)
            self.assertIn(f'{R.como_puntos(puntos)} puntos', texto)
        self.assertIn('después de tu primera compra que sume puntos', texto)
        self.assertNotIn('Registrarte no da puntos', texto, 'Con la misión de registrarse encendida, mentiría')

    def test_una_mision_apagada_no_se_menciona(self):
        sin = copy.deepcopy(self.reglas)
        sin['misiones']['resena']['puntos'] = None
        sin['misiones']['registro']['puntos'] = None
        resultado = redactar(sin)
        texto = ' '.join(resultado['resumen'])
        self.assertNotIn('opinión', texto)
        self.assertNotIn('mision_resena', resultado['cifras'])
        self.assertIn('Registrarte no da puntos', texto)
        self.assertIn('completar tus datos', texto)

    def test_la_espera_apagada_no_es_una_cifra_pendiente_y_encendida_se_dice(self):
        self.assertIsNone(self.reglas['misiones']['candado']['diasDeEsperaTrasLaPrimeraCompra'])
        self.assertEqual(redactar(self.reglas)['pendientes'], [])
        self.assertNotIn('esperan', ' '.join(redactar(self.reglas)['resumen']))
        con = copy.deepcopy(self.reglas)
        con['misiones']['candado']['diasDeEsperaTrasLaPrimeraCompra'] = 30
        self.assertIn('esperan 30 días', ' '.join(redactar(con)['resumen']))
