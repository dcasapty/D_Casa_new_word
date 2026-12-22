"""«Solo interno» (docs/WHATSAPP_INTERNO.md): cada camino que manda por el QR, uno por uno, deja de mandar."""
import re
from pathlib import Path

from freezegun import freeze_time

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import AHORA
from .test_comprobante import ComprobanteCase

ADDONS = Path(__file__).resolve().parents[2]


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestCadaCaminoDelQr(ComprobanteCase):

    def setUp(self):
        super().setUp()
        self.worker = self.configurar_worker()
        self.caso, self.orden, self.factura, self.mensaje = self.preparar()
        self.worker.reset_mock()
        self.ajustes.write({'qr_interno_activo': True, 'qr_solo_interno': True})

    def por_el_qr(self):
        return [c.kwargs['json'] for c in self.worker.call_args_list
                if (c.kwargs.get('json') or {}).get('canal') == 'whatsapp_qr' and '/odoo/estado' not in c.args[1]]

    def test_la_zona_y_sus_herramientas(self):
        """Las herramientas del MCP (enviar_cotizacion_por_qr, …foto…, …pago…, …factura…, escribir_al_cliente) entran
        por estos mismos métodos; se prueban como la persona y como el agente."""
        otra = self.cotizada(self.caso)
        for usuario in (self.persona, self.agente):
            za = self.por_el_mcp(usuario)
            self.soltar(self.caso)
            self.caso.sudo().atiende = 'agente' if usuario == self.agente else 'persona'
            caminos = {
                'mensaje': lambda z=za: z.za_enviar(self.caso.id, 'Hola, ¿sigues interesada?'),
                'programado': lambda z=za: z.za_enviar(self.caso.id, 'Hola otra vez', '2026-12-07T18:00:00Z'),
                'cotización': lambda z=za: z.za_enviar_cotizacion(self.caso.id, otra.id),
                'foto': lambda z=za: z.za_enviar_foto_catalogo(self.caso.id, self.cama.product_tmpl_id.id),
                'pago': lambda z=za: z.za_enviar_pago(self.caso.id, self.orden.id, 'abono'),
                'factura': lambda z=za: z.za_enviar_factura(self.caso.id, self.factura.id),
            }
            for nombre, camino in caminos.items():
                with self.subTest(f'{nombre} · {usuario.name}'), \
                        self.assertRaisesRegex(UserError, 'solo para el equipo'):
                    camino()
        self.assertEqual(self.por_el_qr(), [])

    def test_el_mensaje_dice_que_uses_el_oficial(self):
        with self.assertRaisesRegex(UserError, 'WhatsApp oficial'):
            self.za.za_enviar(self.caso.id, 'Hola, ¿sigues interesada?')
        self.assertIn('WhatsApp oficial', self.za.za_estado()['qr_por_que_no'])

    def test_sofia_la_factura_y_la_ficha(self):
        partner, _conv, _lead = self.cliente('Fuera de la Zona', '61010055')
        Conv = self.Conversacion.with_user(self.vendedora)
        for motivo in ('seguir_qr', 'factura', 'manual'):
            with self.assertRaisesRegex(UserError, 'WhatsApp oficial', msg=motivo):
                Conv._dcasa_iniciar_en_qr(partner, 'Hola', motivo)
        self.assertFalse(self.Sofia._qr_disponible(self.ajustes)[0])
        self.assertEqual(self.por_el_qr(), [])

    def test_lo_que_escribe_odoo_a_nombre_de_juan(self):
        """La ubicación y «hoy te llega» (dcasa_ubicacion)."""
        chat = self.caso.conversacion_id
        self.assertFalse(chat._dcasa_puede_escribir_ya())
        mensaje = chat._dcasa_escribir_como_asistente('Marca tu casa aquí')
        mensaje._enviar()
        self.assertEqual(mensaje.estado_envio, 'fallido')
        self.assertEqual(self.por_el_qr(), [])

    def test_por_el_oficial_la_zona_sigue(self):
        self.caso.conversacion_oficial_id.ultimo_mensaje_cliente = fields.Datetime.now()
        self.caso.invalidate_recordset()
        if not self.caso._za_oficial_para_escribir():
            self.del_cliente(self.caso.conversacion_oficial_id, 'Hola, sigo aquí', minutos=1)
        self.za.za_enviar(self.caso.id, 'Claro, aquí estoy')
        canales = [c.kwargs['json'].get('canal') for c in self.worker.call_args_list if c.kwargs.get('json')]
        self.assertIn('whatsapp_cloud', canales)
        self.assertEqual(self.por_el_qr(), [])

    def test_juan_retoma_los_seguimientos_del_oficial(self):
        self.assertFalse(self.ajustes._zona_atiende_los_seguimientos())

    def test_no_hay_otra_puerta_hacia_el_worker(self):
        """Quien agregue otra ruta que escriba, o le hable al Worker por su cuenta, tiene que pasar por el candado."""
        sueltas = []
        for archivo in ADDONS.glob('*/**/*.py'):
            if '/tests/' in str(archivo) or archivo.name in ('cliente_worker.py', 'wa_solo_interno.py'):
                continue
            if re.search(r"""['"]/odoo/(enviar|plantilla|seguimiento)['"]|/api/enviar""",
                         archivo.read_text(encoding='utf-8')):
                sueltas.append(str(archivo))
        self.assertEqual(sueltas, [])
        cliente = (ADDONS / 'dcasa_conversaciones/models/cliente_worker.py').read_text(encoding='utf-8')
        self.assertEqual(set(re.findall(r"_llamar\('POST', '([^']+)'", cliente)),
                         {'/odoo/enviar', '/odoo/plantilla', '/odoo/seguimiento', '/odoo/estado'} | set(re.findall(
                             r"_llamar\('POST', '(/odoo/(?:revisar|sugerir)[^']*)'", cliente)))
