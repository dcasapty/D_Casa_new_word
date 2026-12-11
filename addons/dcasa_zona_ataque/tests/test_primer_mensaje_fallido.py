"""Un primer mensaje «fallido» no cuenta como intento (pedido de la dueña, 2026-12-10): el WhatsApp de seguimiento
llegó a su tope de personas nuevas del día, los mensajes salieron «fallidos» y los casos quedaron «Contactado», sin
poder intentarlo otra vez ni aparecer entre los que hay que escribir."""
from freezegun import freeze_time

from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM
from odoo.addons.dcasa_conversaciones.tests.common import respuesta_http
from odoo.tests import tagged

from .common import AHORA, ZaCase
from .test_api import TEXTO

TOPE = 'puente /api/enviar → 429 {"ok":false,"limite":"frios","detalle":"tope de 15 personas nuevas por día"}'


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestUnPrimerMensajeFallidoNoCuenta(ZaCase):

    def setUp(self):
        super().setUp()
        p, c, le = self.cliente('Fallo Primero', '61009201', temperatura=CRM.CALIENTE, horas=30)
        self.caso = self.pasar(p, c, le, persona=self.persona)
        self.za = self.Caso.with_user(self.persona)
        self.gerencia_za = self.Caso.with_user(self.gerente)
        self.ok = self.worker.side_effect

    def fallar(self):
        self.worker.side_effect = lambda *a, **k: respuesta_http({'ok': False, 'error': TOPE}, 502)

    def estados(self):
        return self.caso.sudo().conversacion_id.mensaje_ids.filtered(
            lambda m: m.direccion == 'saliente').mapped('estado_envio')

    def test_si_el_tope_lo_frena_el_caso_sigue_nuevo_y_se_puede_intentar_otra_vez(self):
        self.fallar()
        self.za.za_enviar(self.caso.id, TEXTO)
        self.assertEqual(self.estados(), ['fallido'])
        caso = self.caso.sudo()
        self.assertEqual((caso.etapa, bool(caso.contactado_en)), ('nuevo', False))
        self.assertTrue(self.Evento.search([('caso_id', '=', caso.id), ('detalle', 'ilike', 'no cuenta como intento')]))
        # No es «ya escrito»: sigue entre los que se trabajan.
        self.assertIn(caso.id, [c['id'] for c in self.gerencia_za.za_cola('por_escribir')['casos']])
        self.assertNotIn(caso.id, [c['id'] for c in self.gerencia_za.za_cola('ya_escritos')['casos']])
        # Al día siguiente (el puente ya deja): sale y ahora sí cuenta.
        self.worker.side_effect = self.ok
        self.za.za_enviar(self.caso.id, TEXTO + ' Otra vez.')
        self.assertEqual(sorted(self.estados()), ['enviado', 'fallido'])
        self.assertEqual(caso.etapa, 'contactado')
        self.assertIn(caso.id, [c['id'] for c in self.gerencia_za.za_cola('ya_escritos')['casos']])

    def test_un_mensaje_que_si_salio_sigue_contando(self):
        self.za.za_enviar(self.caso.id, TEXTO)
        self.assertEqual(self.estados(), ['enviado'])
        self.assertEqual(self.caso.sudo().etapa, 'contactado')

    def test_los_que_ya_habian_quedado_contactado_con_un_fallido_vuelven_a_nuevo(self):
        """El arreglo de datos: lo que quedó así antes de este cambio."""
        self.za.za_enviar(self.caso.id, TEXTO)
        caso = self.caso.sudo()
        caso.conversacion_id.mensaje_ids.filtered(lambda m: m.direccion == 'saliente').sudo().write(
            {'estado_envio': 'fallido'})
        self.assertEqual(caso.etapa, 'contactado')
        self.assertEqual(self.Caso._za_reabrir_primeros_fallidos(), 1)
        self.assertEqual((caso.etapa, bool(caso.contactado_en)), ('nuevo', False))
        self.assertEqual(self.Caso._za_reabrir_primeros_fallidos(), 0, 'una segunda corrida no cambia nada')

    def test_el_arreglo_no_toca_a_quien_contesto_ni_a_quien_si_recibio_algo(self):
        self.za.za_enviar(self.caso.id, TEXTO)
        caso = self.caso.sudo()
        self.del_cliente(caso.conversacion_id, 'Sí, dime', minutos=3)
        caso.conversacion_id.mensaje_ids.filtered(lambda m: m.direccion == 'saliente').sudo().write(
            {'estado_envio': 'fallido'})
        self.assertEqual(self.Caso._za_reabrir_primeros_fallidos(), 0, 'el cliente escribió: ya hay conversación')
        self.assertNotEqual(caso.etapa, 'nuevo')
