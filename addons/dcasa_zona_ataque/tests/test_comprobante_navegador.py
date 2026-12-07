"""La bandeja de comprobantes de Caja en un navegador de verdad (Chromium), con la lógica real y datos de prueba.

Aquí vive lo común (``BandejaCase``: seis clientes con su pedido, su factura y el comprobante que mandaron, con imágenes
de recibo dibujadas con PIL) y las capturas: con ``ZA_CAPTURAS_DIR`` (una carpeta) y ``ZA_CAPTURAS_PREFIJO`` («antes» o
«despues») deja las fotos de la bandeja y del comprobante abierto, en computadora (1366) y celular (390), de día y de
noche. Sin esas variables, la prueba de capturas no hace nada.
"""
import io
import os
from datetime import timedelta
from unittest.mock import patch

from freezegun import freeze_time
from PIL import Image, ImageDraw, ImageFont

from odoo import fields
from odoo.tests import HttpCase, tagged

from .common import AHORA
from .test_comprobante import ComprobanteCase
from .test_pantalla_comun import CONTRASTE, ESPERAR
from .test_resultados_navegador import REQUESTS_DE_VERDAD, con_pantalla

RUTA = '/odoo/zona-comprobantes'
TIPOGRAFIA = '/usr/share/fonts/truetype/dejavu/DejaVuSans%s.ttf'


def recibo_de_prueba(monto, referencia, cuando, remitente, forma='Transferencia'):
    """Un recibo de pago CREÍBLE (de mentira, sin logos de nadie) como la captura de pantalla que manda un cliente."""
    ancho, alto = 720, 1180

    def letra(tamano, negrita=False):
        return ImageFont.truetype(TIPOGRAFIA % ('-Bold' if negrita else ''), tamano)
    imagen = Image.new('RGB', (ancho, alto), (244, 246, 250))
    dibujo = ImageDraw.Draw(imagen)
    dibujo.rectangle([0, 0, ancho, 150], fill=(31, 44, 74))
    dibujo.text((44, 56), 'Comprobante de pago', font=letra(40, True), fill=(255, 255, 255))
    dibujo.ellipse([ancho // 2 - 70, 210, ancho // 2 + 70, 350], fill=(36, 160, 98))
    dibujo.line([(ancho // 2 - 34, 282), (ancho // 2 - 8, 310), (ancho // 2 + 38, 250)], fill=(255, 255, 255), width=14)
    dibujo.text((ancho // 2, 405), 'Pago exitoso', font=letra(40, True), fill=(30, 40, 60), anchor='mm')
    dibujo.text((ancho // 2, 495), f'$ {monto:,.2f}', font=letra(70, True), fill=(20, 30, 50), anchor='mm')
    y = 610
    for etiqueta, valor in (('Para', "D'CASA PANAMÁ"), ('De', remitente), ('Medio', forma), ('Fecha', cuando),
                            ('Referencia', referencia)):
        dibujo.text((60, y), etiqueta, font=letra(28), fill=(110, 120, 140))
        dibujo.text((ancho - 60, y), valor, font=letra(30, True), fill=(30, 40, 60), anchor='ra')
        dibujo.line([(60, y + 60), (ancho - 60, y + 60)], fill=(220, 224, 232), width=2)
        y += 88
    salida = io.BytesIO()
    imagen.save(salida, 'JPEG', quality=88)
    return salida.getvalue()


# cliente, celular, producto, cantidad, forma, minutos esperando, estado, propuesta del agente
MUESTRAS = (
    ('Marta Quintero', '61020001', 'cama', 1, 'yappy', 6, 'pendiente', None),
    ('Rogelio Batista', '61020002', 'sala', 1, 'transferencia', 38, 'pendiente',
     ('cuadra', 'El monto y la fecha coinciden con el pedido.')),
    ('Yaneth Cedeño', '61020003', 'colchon', 2, 'yappy', 135, 'pendiente',
     ('no_cuadra', 'En la foto la referencia aparece cortada.')),
    ('Abdiel Castillo', '61020004', 'comedor', 1, None, 1560, 'pendiente', None),
    ('Ixchel Moreno', '61020005', 'escritorio', 1, 'yappy', 300, 'validado', None),
    ('Luis Arosemena', '61020006', 'cama', 1, 'otra', 420, 'rechazado', None),
)
MOTIVO = 'El monto no coincide con el pedido'


class BandejaCase(HttpCase, ComprobanteCase):
    """Seis comprobantes creíbles (cuatro por validar, uno validado y uno rechazado) y a Caja lista para abrirlos."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        def producto(codigo, nombre, precio):
            return cls.env['product.product'].create({
                'name': nombre, 'default_code': codigo, 'type': 'consu', 'is_storable': False, 'list_price': precio,
                'taxes_id': [(6, 0, cls.itbms.ids)], 'invoice_policy': 'order', 'sale_ok': True, 'is_published': True})
        cls.catalogo = {
            'cama': producto('CMP-CAMA', 'CAMA KING TUCSON', 349.99),
            'sala': producto('CMP-SALA', 'JUEGO DE SALA ESQUINERO MILÁN', 899.0),
            'colchon': producto('CMP-COL', 'COLCHÓN ORTOPÉDICO QUEEN', 289.0),
            'comedor': producto('CMP-COM', 'COMEDOR 6 SILLAS ROMA', 599.0),
            'escritorio': producto('CMP-ESC', 'ESCRITORIO NÓRDICO', 129.99),
        }
        cls.persona.name = 'Pamela Ríos'
        cls.caja.name = 'Rebeca Arias'
        cls.agente.name = 'Hark (agente de IA)'

    def setUp(self):
        super().setUp()
        self.recibo_actual = {}

    # ------------------------------------------------------------------
    # Los datos
    # ------------------------------------------------------------------

    def del_cliente_con_comprobante(self, caso, texto='Ya pagué, aquí está el comprobante', nombre='comprobante.jpg'):
        """Igual que el de siempre pero con un recibo creíble: el monto del pedido (o el que diga ``recibo_actual``)."""
        orden = self.env['sale.order'].search([('dcasa_za_caso_id', '=', caso.id)], order='id desc', limit=1)
        datos = {'monto': orden.amount_total, 'referencia': f'{caso.id * 7919 % 100000:05d}-{orden.id * 31 % 1000:03d}',
                 'cuando': '06/12/2026 10:42 a. m.', 'remitente': caso.partner_id.name.upper(),
                 **self.recibo_actual}
        adjunto = self.env['ir.attachment'].create({
            'name': nombre, 'raw': recibo_de_prueba(**datos), 'mimetype': 'image/jpeg'})
        return self.Mensaje.create({
            'conversacion_id': caso.conversacion_id.id, 'id_mensaje': f'wamid.bandeja.{adjunto.id}',
            'direccion': 'entrante', 'autor': 'cliente', 'tipo': 'mensaje', 'texto': texto,
            'estado_envio': 'recibido', 'ts': fields.Datetime.now(), 'adjunto_ids': [(6, 0, adjunto.ids)]})

    def preparar(self, facturada=True, producto='cama', cantidad=1, **kw):
        partner, conv, lead, caso = self.caso_de_persona(**kw)
        orden = self.confirmada(self.cotizada(caso, (self.catalogo[producto], cantidad)))
        factura = self.facturada(orden) if facturada else self.env['account.move']
        self.za.za_enviar(caso.id, "Buenos días, soy Hillary de D'CASA. ¿Pudiste ver la cama?")
        mensaje = self.del_cliente_con_comprobante(caso)
        return caso, orden, factura, mensaje

    def rechaza_caja(self, comprobante, motivo=MOTIVO):
        accion = comprobante.with_user(self.caja).action_rechazar()
        self.env['dcasa.za.comprobante.rechazar'].with_user(self.caja).with_context(
            **accion['context']).create({'motivo': motivo}).action_confirmar()

    def sembrar_bandeja(self):
        """Los seis comprobantes. Devuelve ``{cliente: comprobante}``. Todo se arma con el reloj congelado (las ventas y los
        envíos lo necesitan) y al final las horas de espera se ponen contra el reloj de verdad."""
        comprobantes = {}
        with freeze_time(AHORA):
            for cliente, celular, producto, cantidad, forma, _minutos, estado, propuesta in MUESTRAS:
                self.recibo_actual = {'forma': 'Yappy' if forma == 'yappy' else 'Transferencia'}
                if propuesta and propuesta[0] == 'no_cuadra':
                    self.recibo_actual['monto'] = 100.0
                caso, orden, _factura, mensaje = self.preparar(
                    nombre=cliente, celular=celular, producto=producto, cantidad=cantidad)
                comprobante = self.a_caja(caso, mensaje, orden, forma)
                if propuesta:
                    self.Caso.with_user(self.agente).za_proponer_comprobante(comprobante.id, propuesta[0] == 'cuadra',
                                                                             propuesta[1])
                if estado == 'validado':
                    self.valida_caja(comprobante)
                elif estado == 'rechazado':
                    self.rechaza_caja(comprobante)
                self.soltar(caso)
                comprobantes[cliente] = comprobante
        ahora = fields.Datetime.now()
        for cliente, _celular, _producto, _cantidad, _forma, minutos, estado, _propuesta in MUESTRAS:
            comprobante = comprobantes[cliente].sudo()
            llego = ahora - timedelta(minutes=minutos)
            valores = {'enviado_en': llego}
            if estado != 'pendiente':
                valores['resuelto_en'] = llego + timedelta(minutes=7)
            comprobante.write(valores)
        self.env.flush_all()
        self.env.invalidate_all()
        return comprobantes

    # ------------------------------------------------------------------
    # El navegador
    # ------------------------------------------------------------------

    def navegar(self, codigo, login=None, cookies=None, ruta=RUTA, timeout=150, **kw):
        """Corre ``codigo`` (JavaScript) con ``ruta`` abierta como ``login`` (Caja por omisión); cualquier error o
        ``console.error`` hace fallar la prueba. ``requests`` de verdad solo mientras corre Chromium."""
        self.env.cr.flush()
        envoltura = ('(async () => {\n' + codigo + '\nconsole.log("test successful");\n})()'
                     '.catch((e) => console.error(e.stack || e.message || e));')
        with patch('requests.get', REQUESTS_DE_VERDAD['get']), patch('requests.post', REQUESTS_DE_VERDAD['post']), \
                patch('requests.request', REQUESTS_DE_VERDAD['request']):
            return self.browser_js(ruta, ESPERAR + CONTRASTE + envoltura, ready='odoo.isReady',
                                   login=login or self.caja.login, timeout=timeout, cookies=cookies, **kw)


ESPERAR_LA_BANDEJA = """
await esperar(() => document.querySelector('.o_kanban_view .o_za_cmp_card, .o_list_view .o_data_row'), 'la bandeja');
await esperar(() => [...document.images].every((i) => i.complete), 'las imágenes', 30000);
await pausa(400);
"""
ESPERAR_EL_COMPROBANTE = """
await esperar(() => document.querySelector('.o_form_view .o_form_sheet'), 'el comprobante');
await esperar(() => [...document.images].every((i) => i.complete), 'las imágenes', 30000);
await pausa(400);
"""


@tagged('post_install', '-at_install')
class TestCapturasDeLaBandeja(BandejaCase):
    """Deja las fotos de la bandeja. Sin ``ZA_CAPTURAS_DIR`` no hace nada (no cuenta como prueba de nada)."""

    def test_capturas(self):
        carpeta = os.environ.get('ZA_CAPTURAS_DIR')
        if not carpeta:
            self.skipTest('Sin ZA_CAPTURAS_DIR: no se hacen capturas.')
        prefijo = os.environ.get('ZA_CAPTURAS_PREFIJO', 'despues')
        comprobantes = self.sembrar_bandeja()
        abierto = comprobantes['Yaneth Cedeño']
        validar = 'document.querySelector(".o_za_cmp_validar, .o_form_statusbar button[name=action_validar]")'
        for tema, cookies in (('claro', None), ('noche', {'color_scheme': 'dark'})):
            for nombre, ancho, alto, movil in (('escritorio_1366', 1366, 860, False), ('celular_390', 390, 844, True)):
                with con_pantalla(f'{prefijo}_bandeja_{nombre}_{tema}', ancho, alto, movil=movil):
                    self.navegar(ESPERAR_LA_BANDEJA, cookies=cookies)
                with con_pantalla(f'{prefijo}_comprobante_{nombre}_{tema}', ancho, alto, movil=movil):
                    self.navegar(ESPERAR_EL_COMPROBANTE, cookies=cookies, ruta=f'{RUTA}/{abierto.id}')
        with con_pantalla(f'{prefijo}_validar_escritorio_1366_claro', 1366, 860):
            self.navegar(ESPERAR_EL_COMPROBANTE + f"""
                const boton = {validar};
                boton.click();
                await esperar(() => document.querySelector('.o_dialog .modal-body'), 'el asistente de Validar');
                await pausa(500);
            """, ruta=f'{RUTA}/{abierto.id}')
