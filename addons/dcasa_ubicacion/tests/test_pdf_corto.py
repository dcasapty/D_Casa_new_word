"""El comprobante de una compra web a domicilio cabe en UNA hoja con el QR del chofer (el dueño, 2026-12-14).

«Cuando hay una compra web, el PDF que se emite tira 4 o 5 páginas. El diseño está muy bien, pero como se añade el
QR para el chofer, se genera una hoja donde deja mucho espacio en blanco.» El cuadro del chofer (QR de 28 mm) más la
invitación a Google en su propia fila no cabían al pie: la invitación se iba SOLA a una segunda hoja casi en blanco, y
el paquete «Imprimir documentos» (nota de entrega + factura + copia) salía de 5 páginas.

Ahora el QR del chofer mide lo mismo que los demás (22 mm), sus renglones cortos van juntos, la invitación a Google va
en la franja de garantía, cambios y términos, y una factura pagada no repite sus condiciones de pago. Estas pruebas
cuidan que siga así:

* sin wkhtmltopdf (el CI de Odoo no lo tiene): el HTML del comprobante, sin saltos de página forzados y con cada bloque
  en su lugar;
* con wkhtmltopdf (la imagen Docker, una máquina de desarrollo): el PDF real, contando sus páginas con PyPDF2.

Datos inventados (el repositorio es público).
"""
import io
import re
import shutil
from unittest import skipUnless

from lxml import html as lxml_html

from odoo.addons.dcasa_envios.tests.common import importar
from odoo.addons.dcasa_invoice.tests.test_paquete import textos_de_pdf_real
from odoo.addons.dcasa_invoice.wizard.impresion_paquete import CLAVES
from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tools import pdf

from .common import CERCA

INFORME_FACTURA = 'account.account_invoices'
INFORME_ENTREGA = 'stock.action_report_delivery'
# Un salto de página escrito a mano (estilo o clase): ninguno hace falta en estos documentos.
SALTO_FORZADO = re.compile(r'(page-break-(before|after)|break-(before|after))\s*:\s*(always|page|left|right)|'
                           r'class="[^"]*(?<![\w-])(page-break|o_page_break|pagebreak)(?![\w-])', re.I)


def paginas(contenido):
    return len(pdf.PdfFileReader(io.BytesIO(contenido), strict=False).pages)


@tagged('post_install', '-at_install')
class TestComprobanteCorto(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        gerencia = new_test_user(cls.env, login='ger_pdf_corto', name='Gerencia PDF',
                                 groups='base.group_user,dcasa_base.group_gerencia')
        importar(cls.env, gerencia)
        cls.env['dcasa.envio.tarifa'].search([], limit=1).with_user(gerencia).action_aprobar()
        # Lo que la tienda tiene encendido: textos de garantía, cambios y términos, el QR de uso interno y Google.
        cls.env.company.write({
            'dcasa_factura_garantia': 'Garantía de fábrica según el producto. Guarda esta factura para un reclamo.',
            'dcasa_factura_cambios': 'Cambios dentro de los primeros días con la mercancía sin uso y en su empaque.',
            'dcasa_factura_terminos': 'La mercancía viaja por cuenta del cliente una vez entregada.',
            'dcasa_mostrar_qr_documentos': True,
            'dcasa_resena_google_url': 'https://g.page/r/CasaDePrueba/review',
        })
        cls.cliente = cls.env['res.partner'].create({
            'name': 'Ana Prueba Web', 'phone': '+507 6123-4567', 'email': 'ana.prueba@example.com',
            'street': 'Calle 5, Casa 12', 'street2': 'Barriada de Prueba', 'city': 'La Chorrera',
            'country_id': cls.env.ref('base.pa').id})
        cls.cliente._dcasa_poner_ubicacion(*CERCA, 'pin', referencia='Portón negro, frente al parque')
        cls.cliente._dcasa_poner_quien_recibe(recibe='Rosa, su mamá', telefono='6999-8888')
        domicilio = cls.env['delivery.carrier'].sudo().search([('dcasa_por_cotizar', '=', True)], limit=1)
        productos = cls.env['product.product'].create([
            {'name': 'Cama King de Prueba', 'list_price': 899, 'type': 'consu', 'default_code': 'PR-0899'},
            {'name': 'Mesa de noche de Prueba', 'list_price': 149, 'type': 'consu', 'default_code': 'PR-0149'},
        ])
        website = cls.env['website'].search([], limit=1)
        cls.orden = cls.env['sale.order'].create({
            'partner_id': cls.cliente.id, 'website_id': website.id, 'carrier_id': domicilio.id,
            'order_line': [(0, 0, {'product_id': producto.id, 'product_uom_qty': 1}) for producto in productos]})
        cls.orden.set_delivery_line(domicilio, 25.0)
        cls.orden.action_confirm()
        cls.factura = cls.orden._create_invoices()
        cls.factura.action_post()
        banco = cls.env['account.journal'].search([('type', '=', 'bank'), ('company_id', '=', cls.env.company.id)],
                                                  limit=1)
        cls.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=cls.factura.ids).create({'journal_id': banco.id})._create_payments()

    def html_del_comprobante(self):
        informe = self.env['ir.actions.report']
        contenido = informe._render_qweb_html(INFORME_FACTURA, self.factura.ids, data={'report_type': 'pdf'})[0]
        return contenido.decode()

    def test_la_compra_es_de_la_web_pagada_y_va_a_domicilio(self):
        self.assertIn(self.factura.payment_state, ('paid', 'in_payment'))
        self.assertTrue(self.factura._dcasa_entrega_para_el_qr(), 'el comprobante lleva el QR del chofer')

    def test_el_comprobante_no_fuerza_saltos_y_cada_bloque_va_en_su_lugar(self):
        texto = self.html_del_comprobante()
        cuerpo = texto[texto.index('<body'):]
        self.assertFalse(SALTO_FORZADO.search(cuerpo), 'un salto de página forzado deja la hoja en blanco')
        arbol = lxml_html.document_fromstring(texto)
        (chofer,) = arbol.xpath("//div[@name='dcasa_chofer']")
        (qr_chofer,) = chofer.xpath('.//img')
        self.assertIn('width: 22mm', qr_chofer.get('style'), 'el QR del chofer mide lo mismo que los demás')
        self.assertIn('Para el chofer', chofer.text_content())
        self.assertIn('Recibe: Rosa, su mamá · Si no contesta: +507 6999-8888', ' '.join(chofer.text_content().split()),
                      'quién recibe y el respaldo van en el mismo renglón')
        # La invitación a Google sale UNA vez, dentro de la franja de garantía, cambios y términos.
        (google,) = arbol.xpath("//table[@name='dcasa_resena_google']")
        self.assertTrue(google.xpath("ancestor::div[@name='dcasa_legales']"), 'la invitación no pide una fila aparte')
        self.assertEqual(len(arbol.xpath("//div[@name='dcasa_qr']")), 1, 'un solo QR de uso interno')
        # Orden: el cuadro del chofer va antes de la franja (no la manda a otra hoja si él no cabe).
        (legales,) = arbol.xpath("//div[@name='dcasa_legales']")
        posiciones = {elemento: indice for indice, elemento in enumerate(arbol.iter())}
        self.assertLess(posiciones[chofer], posiciones[legales])
        # Pagada: las condiciones de pago ya salen en la rejilla («Condiciones») y no se repiten al pie.
        self.assertFalse(arbol.xpath("//span[@id='payment_terms_note_id']"))

    def test_sin_textos_de_garantia_la_invitacion_va_sola_como_antes(self):
        self.env.company.write({'dcasa_factura_garantia': False, 'dcasa_factura_cambios': False,
                                'dcasa_factura_terminos': False})
        arbol = lxml_html.document_fromstring(self.html_del_comprobante())
        self.assertFalse(arbol.xpath("//div[@name='dcasa_legales']"))
        (google,) = arbol.xpath("//table[@name='dcasa_resena_google']")
        self.assertFalse(google.xpath("ancestor::div[@name='dcasa_resena_flotante']"))
        self.assertEqual(len(arbol.xpath("//div[@name='dcasa_qr']")), 1, 'el QR de uso interno va al final, como antes')

    def test_la_nota_de_credito_no_invita_a_google(self):
        nota = self.factura._reverse_moves([{}])
        nota.action_post()
        texto = self.env['ir.actions.report']._render_qweb_html(INFORME_FACTURA, nota.ids)[0].decode()
        self.assertNotIn('dcasa_resena_google', texto)

    @skipUnless(shutil.which('wkhtmltopdf'), 'sin wkhtmltopdf (en el CI de Odoo no está; la prueba del HTML sí corre)')
    def test_el_pdf_real_cabe_en_una_hoja_con_el_qr_del_chofer(self):
        informe = self.env['ir.actions.report'].with_context(force_report_rendering=True)
        comprobante, _tipo = informe._render_qweb_pdf(INFORME_FACTURA, self.factura.ids)
        self.assertEqual(paginas(comprobante), 1, 'una compra web normal: el comprobante en UNA hoja')
        hojas = textos_de_pdf_real(comprobante)
        if hojas is not None:
            for texto in ('Para el chofer', 'GARANTÍA', 'Déjanos tu opinión'):
                self.assertIn(texto, hojas[0])
        entrega, _tipo = informe._render_qweb_pdf(INFORME_ENTREGA, self.orden.picking_ids[:1].ids)
        self.assertEqual(paginas(entrega), 1, 'la nota de entrega con el QR del chofer, en una hoja')
        # «Imprimir documentos» al pagar: nota de entrega + factura + copia de la empresa = 3 hojas (antes, 5).
        paquete, _nombre = self.env['dcasa.impresion.paquete'].with_context(
            force_report_rendering=True)._armar_pdf(self.factura, CLAVES)
        self.assertEqual(paginas(paquete), 3)
