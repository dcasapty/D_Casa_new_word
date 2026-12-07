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

from odoo import api, fields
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
MUESTRAS_CORTAS = (MUESTRAS[0], MUESTRAS[2], MUESTRAS[4], MUESTRAS[5])   # dos por validar, uno validado, uno rechazado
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

    def sembrar_bandeja(self, muestras=MUESTRAS):
        """Los comprobantes de ``muestras`` (los seis, por omisión). Devuelve ``{cliente: comprobante}``. Todo se arma con el reloj congelado (las ventas y los
        envíos lo necesitan) y al final las horas de espera se ponen contra el reloj de verdad."""
        comprobantes = {}
        with freeze_time(AHORA):
            for cliente, celular, producto, cantidad, forma, _minutos, estado, propuesta in muestras:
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
        for cliente, _celular, _producto, _cantidad, _forma, minutos, estado, _propuesta in muestras:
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
await esperar(() => [...document.images].filter((i) => i.getBoundingClientRect().top < window.innerHeight).every((i) => i.complete), 'las imágenes que se ven', 30000);
await pausa(400);
"""
ESPERAR_EL_COMPROBANTE = """
await esperar(() => document.querySelector('.o_form_view .o_form_sheet'), 'el comprobante');
await esperar(() => [...document.images].filter((i) => i.getBoundingClientRect().top < window.innerHeight).every((i) => i.complete), 'las imágenes que se ven', 30000);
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


# ------------------------------------------------------------------------------------------------------------------------
# Lo que se mide en el navegador
# ------------------------------------------------------------------------------------------------------------------------
# Cada texto de estos, mientras se ve, tiene que leerse (AA: 4.5 para lo normal y 3 para lo grande).
LEIBLE_BANDEJA = """
const LEIBLES_BANDEJA = [
    ['.o_za_cmp_cliente', 4.5], ['.o_za_cmp_pedido', 4.5], ['.o_za_cmp_monto', 3], ['.o_za_cmp_rotulo', 4.5],
    ['.o_za_cmp_chip', 4.5], ['.o_za_cmp_espera', 4.5], ['.o_za_cmp_quien', 4.5], ['.o_za_cmp_validar', 4.5],
    ['.o_za_cmp_rechazar', 4.5], ['.o_kanban_header .o_column_title', 4.5],
];
"""
LEIBLE_COMPROBANTE = """
const LEIBLES_COMPROBANTE = [
    ['.o_za_cmp_cliente', 3], ['.o_za_cmp_sub', 4.5], ['.o_za_cmp_rotulo', 4.5], ['.o_za_cmp_monto', 3],
    ['.o_za_cmp_dato', 4.5], ['.o_za_cmp_chip', 4.5], ['.o_za_cmp_nota', 4.5], ['.o_za_cmp_quien', 4.5],
    ['.o_za_cmp_aviso', 4.5], ['.o_za_cmp_validar', 4.5], ['.o_za_cmp_rechazar', 4.5], ['.o_za_cmp_enlace', 4.5],
];
"""
# La marca: sin degradados ni sombras; el amarillo de la marca nunca sobre claro; tarjetas blancas de borde fino.
MARCA = """
const revisarMarca = (raiz) => {
    const amarillo = 'rgb(254, 208, 15)';
    let vistos = 0;
    for (const el of document.querySelectorAll(raiz + ', ' + raiz + ' *')) {
        if (!visible(el)) { continue; }
        vistos++;
        const e = getComputedStyle(el);
        if (e.backgroundImage.includes('gradient')) { throw new Error('Degradado en ' + el.className); }
        if (el.matches('[class*="o_za_cmp"]') && e.boxShadow !== 'none') {
            throw new Error('Sombra en ' + el.className + ': ' + e.boxShadow);
        }
        if (e.backgroundColor === amarillo || e.color === amarillo) {
            if (luz(fondoDe(el.parentElement)) > 0.5) { throw new Error('Amarillo sobre fondo claro: ' + el.className); }
        }
    }
    if (vistos < 20) { throw new Error('Se revisaron muy pocos elementos: ' + vistos); }
};
"""
BANDEJA = ESPERAR_LA_BANDEJA + LEIBLE_BANDEJA + MARCA
COMPROBANTE = ESPERAR_EL_COMPROBANTE + LEIBLE_COMPROBANTE + MARCA


@tagged('post_install', '-at_install')
class TestLaBandejaEnElNavegador(BandejaCase):

    def setUp(self):
        super().setUp()
        self.comprobantes = self.sembrar_bandeja(MUESTRAS_CORTAS)

    def test_la_bandeja_se_pinta_con_tarjetas_por_estado_y_miniaturas_de_verdad(self):
        self.navegar(BANDEJA + """
            sinErrores();
            const grupos = [...document.querySelectorAll('.o_kanban_group')];
            const titulo = (g) => texto(g.querySelector('.o_kanban_header')).toLowerCase();
            if (grupos.length !== 3 || !titulo(grupos[0]).includes('por validar') || !titulo(grupos[1]).includes('validado')
                    || !titulo(grupos[2]).includes('rechazado')) {
                throw new Error('Las columnas no van por validar, validado, rechazado: ' + grupos.map(titulo));
            }
            const cuantas = grupos.map((g) => g.querySelectorAll('.o_za_cmp_card').length);
            if (cuantas.join() !== '2,1,1') { throw new Error('Tarjetas por columna: ' + cuantas); }
            // Lo que dice cada tarjeta por validar
            const marta = aqui('.o_za_cmp_card', 'Marta Quintero');
            const dicho = texto(marta);
            for (const esperado of ['Pedido S', 'Esperado', '$ 374,49', 'Yappy', 'Lleva 6 min esperando',
                                    'Lo mandó Pamela Ríos']) {
                if (!dicho.includes(esperado)) { throw new Error('A la tarjeta de Marta le falta «' + esperado + '»: ' + dicho); }
            }
            const yaneth = aqui('.o_za_cmp_card', 'Yaneth Cedeño');
            if (!texto(yaneth).includes('El agente dice: No cuadra') || !yaneth.querySelector('.o_za_cmp_espera.o_larga')) {
                throw new Error('Yaneth debía traer lo del agente y la espera larga en ámbar: ' + texto(yaneth));
            }
            if (marta.querySelector('.o_za_cmp_espera.o_larga')) { throw new Error('Los 6 minutos no son espera larga'); }
            // Botones claros y cómodos solo en lo que se puede resolver
            if (document.querySelectorAll('.o_za_cmp_validar').length !== 2 || document.querySelectorAll('.o_za_cmp_rechazar').length !== 2) {
                throw new Error('Validar y Rechazar solo van en lo por validar');
            }
            for (const boton of document.querySelectorAll('.o_za_cmp_validar, .o_za_cmp_rechazar')) {
                if (boton.getBoundingClientRect().height < 44) { throw new Error('Un botón mide menos de 44 px'); }
            }
            // Las miniaturas se pidieron por /web/image (con los permisos de Caja) y SE PINTARON: sin enlaces públicos
            const fotos = [...document.querySelectorAll('.o_za_cmp_miniatura')];
            if (fotos.length !== 4) { throw new Error('Debía haber 4 miniaturas: ' + fotos.length); }
            for (const foto of fotos) {
                if (!foto.complete || foto.naturalWidth < 50) { throw new Error('La miniatura no se pintó'); }
                const url = new URL(foto.currentSrc);
                if (!url.pathname.startsWith('/web/image/dcasa.za.comprobante/') || url.search.includes('token')
                        || url.pathname.includes('ir.attachment')) {
                    throw new Error('La miniatura no sale del campo con permisos: ' + foto.currentSrc);
                }
            }
            // El diseño: hueso de fondo, tarjetas blancas de borde fino y esquinas de 16 px, nada de sombras
            const fondo = getComputedStyle(document.querySelector('.o_za_cmp_kanban .o_kanban_renderer')).backgroundColor;
            if (fondo !== 'rgb(246, 245, 242)') { throw new Error('El fondo no es el hueso de la marca: ' + fondo); }
            const e = getComputedStyle(marta);
            if (e.backgroundColor !== 'rgb(255, 255, 255)' || e.borderTopWidth !== '1px' || e.borderTopLeftRadius !== '16px') {
                throw new Error('La tarjeta no es blanca de borde fino y 16 px: ' + e.backgroundColor + ' ' + e.borderTopWidth + ' ' + e.borderTopLeftRadius);
            }
            if (!getComputedStyle(marta.querySelector('.o_za_cmp_monto')).fontVariantNumeric.includes('tabular-nums')) {
                throw new Error('Los montos van con tabular-nums');
            }
            const leidos = leible(LEIBLES_BANDEJA);
            if (leidos < 20) { throw new Error('Se revisaron muy pocos textos: ' + leidos); }
            revisarMarca('.o_za_cmp_kanban');
            sinScrollDeLado('la bandeja');
            const mala = document.body.textContent.match(/remate|CORRE|undefined|NaN/);
            if (mala) { throw new Error('Texto que sobra: ' + mala[0]); }
        """)

    def test_abrir_un_comprobante_pone_la_imagen_grande_al_lado_del_resumen(self):
        yaneth = self.comprobantes['Yaneth Cedeño']
        self.navegar(COMPROBANTE + """
            sinErrores();
            const imagen = document.querySelector('.o_za_cmp_imagen img');
            if (!imagen || !imagen.complete || imagen.naturalWidth < 100) { throw new Error('La imagen no se pintó'); }
            const caja = imagen.getBoundingClientRect();
            if (caja.height < 450) { throw new Error('La imagen debía verse grande: ' + caja.height + ' px de alto'); }
            const resumen = document.querySelector('.o_za_cmp_col_resumen').getBoundingClientRect();
            if (caja.right > resumen.left || Math.abs(caja.top - resumen.top) > 120) {
                throw new Error('La imagen debía ir AL LADO del resumen: imagen ' + JSON.stringify(caja) + ' resumen ' + JSON.stringify(resumen));
            }
            const dicho = texto(document.querySelector('.o_za_cmp_col_resumen'));
            for (const esperado of ['Por validar', 'Lleva 2 h 15 min esperando', 'YANETH', 'Monto esperado', '$ 618,46',
                                    'Cómo dijo que pagó', 'Yappy', 'Pamela Ríos', 'El agente dice: no cuadra',
                                    'En la foto la referencia aparece cortada.', 'Hark (agente de IA)',
                                    'Solo Caja confirma el pago']) {
                if (!dicho.toUpperCase().includes(esperado.toUpperCase())) { throw new Error('Al resumen le falta «' + esperado + '»: ' + dicho); }
            }
            for (const clase of ['.o_za_cmp_validar', '.o_za_cmp_rechazar', '.o_za_cmp_enlace']) {
                const b = document.querySelector(clase);
                if (!visible(b) || b.getBoundingClientRect().height < 44) { throw new Error('Falta o es chico el botón ' + clase); }
            }
            if (!getComputedStyle(document.querySelector('.o_za_cmp_monto')).fontVariantNumeric.includes('tabular-nums')) {
                throw new Error('El monto va con tabular-nums');
            }
            leible(LEIBLES_COMPROBANTE);
            revisarMarca('.o_za_cmp_form');
            sinScrollDeLado('el comprobante');
        """, ruta=f'{RUTA}/{yaneth.id}')

    def test_validar_desde_la_tarjeta_registra_el_pago_de_verdad(self):
        marta = self.comprobantes['Marta Quintero']
        total = marta.monto_esperado
        Asistente = type(self.env['dcasa.za.comprobante.validar'])
        default_get = Asistente.default_get

        def con_diario(modelo, campos):
            return {**default_get(modelo, campos), 'diario_id': self.diario.id}
        with patch.object(Asistente, 'default_get', api.model(con_diario)):
            self.navegar_y_validar()
        self.env.invalidate_all()
        self.assertEqual((marta.estado, marta.resuelto_por, marta.monto_pagado), ('validado', self.caja, total))
        self.assertEqual(marta.pago_id.create_uid, self.caja, 'el pago lo registró Caja con «Pagar» de siempre')
        self.assertIn(marta.factura_id.payment_state, ('paid', 'in_payment'))
        self.assertEqual(marta.caso_id.etapa, 'cerrado', 'al confirmarse el pago, la venta vuelve al panel de ventas')

    def navegar_y_validar(self):
        self.navegar(BANDEJA + """
            const tarjeta = aqui('.o_za_cmp_card', 'Marta Quintero');
            tarjeta.querySelector('.o_za_cmp_validar').click();
            await esperar(() => document.querySelector('.o_dialog .o_za_cmp_dialogo'), 'el asistente de Validar');
            const diario = await esperar(() => {
                const campo = document.querySelector('.o_dialog .o_field_widget[name="diario_id"] input');
                return campo && campo.value ? campo : null;
            }, 'el diario puesto en el asistente');
            const boton = document.querySelector('.o_dialog .modal-footer .o_za_cmp_validar');
            if (boton.getBoundingClientRect().height < 44) { throw new Error('El botón del asistente es chico'); }
            boton.click();
            await esperar(() => !document.querySelector('.o_dialog'), 'que se cierre el asistente');
            await esperar(() => !aqui('.o_kanban_group:nth-child(1) .o_za_cmp_card', 'Marta Quintero'),
                          'que Marta salga de «Por validar»');
            await esperar(() => aqui('.o_kanban_group:nth-child(2) .o_za_cmp_card', 'Marta Quintero'),
                          'que Marta aparezca en «Validado»');
            sinErrores();
        """)

    def test_rechazar_desde_el_comprobante_pide_el_motivo_y_no_cobra_nada(self):
        yaneth = self.comprobantes['Yaneth Cedeño']
        self.navegar(COMPROBANTE + """
            document.querySelector('.o_za_cmp_rechazar').click();
            const motivo = await esperar(() => document.querySelector('.o_dialog .o_za_cmp_dialogo input'),
                                         'el campo del motivo');
            motivo.focus();
            motivo.value = 'La referencia no coincide, por favor manda otro.';
            motivo.dispatchEvent(new Event('input', { bubbles: true }));
            motivo.dispatchEvent(new Event('change', { bubbles: true }));
            await pausa(200);
            const boton = document.querySelector('.o_dialog .modal-footer .o_za_cmp_rechazar_solido');
            if (boton.getBoundingClientRect().height < 44) { throw new Error('El botón del asistente es chico'); }
            boton.click();
            await esperar(() => !document.querySelector('.o_dialog'), 'que se cierre el asistente');
            await esperar(() => document.querySelector('.o_za_cmp_chip.o_rechazado:not(.o_invisible)'), 'el estado «Rechazado»');
            await esperar(() => !document.querySelector('.o_za_cmp_validar'), 'que desaparezcan los botones');
            sinErrores();
        """, ruta=f'{RUTA}/{yaneth.id}')
        self.env.invalidate_all()
        self.assertEqual((yaneth.estado, yaneth.resuelto_por), ('rechazado', self.caja))
        self.assertEqual(yaneth.motivo_rechazo, 'La referencia no coincide, por favor manda otro.')
        self.assertEqual(yaneth.factura_id.payment_state, 'not_paid', 'rechazar no registra ningún pago')
        self.assertFalse(yaneth.pago_id)


@tagged('post_install', '-at_install')
class TestLaBandejaEnElCelular(BandejaCase):
    """A 390 y a 360 px: una columna, la imagen arriba, los botones fijos abajo, todo tocable y sin scroll de lado."""

    def setUp(self):
        super().setUp()
        self.comprobantes = self.sembrar_bandeja(MUESTRAS_CORTAS)

    def codigo_de_la_bandeja(self):
        return BANDEJA + """
            await pausa(800);
            sinErrores();
            sinScrollDeLado('la bandeja');
            const tarjetas = [...document.querySelectorAll('.o_za_cmp_card')];
            if (tarjetas.length < 4) { throw new Error('Faltan tarjetas: ' + tarjetas.length); }
            const ancho = window.innerWidth;
            for (const t of tarjetas) {
                const c = t.getBoundingClientRect();
                if (c.left < 0 || c.right > ancho + 1 || c.width < ancho - 48) {
                    throw new Error('La tarjeta no es de una sola columna a lo ancho: ' + JSON.stringify(c));
                }
            }
            const izquierdas = new Set(tarjetas.map((t) => Math.round(t.getBoundingClientRect().left)));
            if (izquierdas.size !== 1) { throw new Error('Hay más de una columna: ' + [...izquierdas]); }
            for (const b of document.querySelectorAll('.o_za_cmp_validar, .o_za_cmp_rechazar')) {
                const c = b.getBoundingClientRect();
                if (c.height < 44 || c.right > ancho + 1) { throw new Error('Un botón es chico o se sale: ' + JSON.stringify(c)); }
            }
            const contenedor = document.querySelector('.o_za_cmp_kanban .o_kanban_renderer');
            if (contenedor.scrollWidth > contenedor.clientWidth + 1) { throw new Error('La bandeja se desliza de lado'); }
            leible(LEIBLES_BANDEJA);
            revisarMarca('.o_za_cmp_kanban');
        """

    def codigo_del_comprobante(self):
        return COMPROBANTE + """
            await pausa(800);
            sinErrores();
            sinScrollDeLado('el comprobante');
            const ancho = window.innerWidth;
            const imagen = document.querySelector('.o_za_cmp_imagen img').getBoundingClientRect();
            const resumen = document.querySelector('.o_za_cmp_col_resumen').getBoundingClientRect();
            if (imagen.bottom > resumen.top + 2 || imagen.width < ancho * 0.6) {
                throw new Error('En el celular la imagen va arriba y grande: ' + JSON.stringify(imagen));
            }
            const barra = document.querySelector('.o_za_cmp_acciones');
            const c = barra.getBoundingClientRect();
            if (getComputedStyle(barra).position !== 'fixed' || Math.abs(c.bottom - window.innerHeight) > 1) {
                throw new Error('Los botones debían ir fijos abajo: ' + getComputedStyle(barra).position + ' ' + c.bottom + ' / ' + window.innerHeight);
            }
            for (const b of barra.querySelectorAll('button')) {
                const k = b.getBoundingClientRect();
                if (k.height < 44 || k.left < 0 || k.right > ancho + 1) { throw new Error('Un botón es chico o se sale: ' + JSON.stringify(k)); }
            }
            // la barra no tapa lo último: al final de la página queda aire para llegar hasta lo de abajo
            const aviso = document.querySelector('.o_za_cmp_aviso');
            for (let p = aviso.parentElement; p; p = p.parentElement) {
                if (p.scrollHeight > p.clientHeight + 1) { p.scrollTop = 1e6; }
            }
            await pausa(300);
            if (aviso.getBoundingClientRect().bottom > c.top + 1) {
                throw new Error('La barra de botones tapa el aviso: ' + aviso.getBoundingClientRect().bottom + ' > ' + c.top);
            }
            leible(LEIBLES_COMPROBANTE);
            revisarMarca('.o_za_cmp_form');
        """

    def test_a_390_y_a_360_de_dia_y_de_noche(self):
        yaneth = self.comprobantes['Yaneth Cedeño']
        for ancho in (390, 360):
            for cookies in (None, {'color_scheme': 'dark'}):
                with con_pantalla(None, ancho, 800, movil=True):
                    self.navegar(self.codigo_de_la_bandeja(), cookies=cookies)
                with con_pantalla(None, ancho, 800, movil=True):
                    self.navegar(self.codigo_del_comprobante(), cookies=cookies, ruta=f'{RUTA}/{yaneth.id}')


@tagged('post_install', '-at_install')
class TestLaBandejaDeNoche(BandejaCase):

    def test_de_noche_es_azul_medianoche_y_se_lee_con_contraste_AA(self):
        comprobantes = self.sembrar_bandeja(MUESTRAS_CORTAS)
        yaneth = comprobantes['Yaneth Cedeño']
        self.navegar(BANDEJA + """
            sinErrores();
            const fondo = getComputedStyle(document.querySelector('.o_za_cmp_kanban .o_kanban_renderer')).backgroundColor;
            if (fondo !== 'rgb(19, 26, 42)') { throw new Error('El fondo de noche no es el medianoche: ' + fondo); }
            const tarjeta = getComputedStyle(document.querySelector('.o_za_cmp_card')).backgroundColor;
            if (tarjeta !== 'rgb(27, 35, 54)') { throw new Error('La tarjeta de noche no es un tono más claro: ' + tarjeta); }
            leible(LEIBLES_BANDEJA);
            revisarMarca('.o_za_cmp_kanban');
            sinScrollDeLado('la bandeja');
        """, cookies={'color_scheme': 'dark'})
        self.navegar(COMPROBANTE + """
            sinErrores();
            const tarjeta = getComputedStyle(document.querySelector('.o_za_cmp_tarjeta')).backgroundColor;
            if (tarjeta !== 'rgb(27, 35, 54)') { throw new Error('La tarjeta de noche no es la esperada: ' + tarjeta); }
            leible(LEIBLES_COMPROBANTE);
            revisarMarca('.o_za_cmp_form');
        """, cookies={'color_scheme': 'dark'}, ruta=f'{RUTA}/{yaneth.id}')
