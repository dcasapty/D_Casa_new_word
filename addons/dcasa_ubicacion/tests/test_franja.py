"""La franja de confirmar del checkout (acuerdo de las tiendas hermanas, 2026-12-27; docs/UBICACION.md).

Lo que vio el dueño: con el mapa, «Sí, aceptar» quedaba debajo del mapa y del buscador; o se veía el pin o se veía el
botón, casi nunca los dos, y al mover el mapa a mano nada lo traía a la vista. Ahora el orden es buscador → mapa →
franja, la franja va pegada al mapa y existe desde el principio. Aquí se mide en la pantalla, por los tres caminos
(«Mi ubicación», buscar la barriada y mover el mapa a mano) y en cuatro tamaños: el pin y el botón entero se ven A LA
VEZ, entre la cabecera y la barra fija de «Confirmar», sin que el cliente tenga que bajar.
"""
import json
import os
from unittest.mock import patch

from odoo.addons.website_dcasa.tests.chrome_movil import ChromeMovilCase
from odoo.tests import tagged
from odoo.tools import file_open

from .test_auditoria_2_cliente import CLAVE_FALSA, TestNavegadorAuditoria2
from .test_auditoria_cliente import WHATSAPP_TIENDA, _preparar_tabla, _SinClaves

# (ancho, alto, ¿teléfono?): los tamaños del acuerdo. 1366 × 650 es una portátil con las barras del navegador.
TAMANOS = [(320, 640, True), (360, 640, True), (390, 664, True), (1366, 650, False)]

# Lo que se ve: ¿el pin y «Sí, aceptar» caben enteros entre la cabecera fija y la barra fija de abajo?
VER = """
window.ver = () => {
    const caja = (s) => { const e = $(s); const r = e && e.getBoundingClientRect(); return r && r.height ? r : null; };
    let techo = innerHeight;
    for (const b of document.querySelectorAll('[name=website_sale_main_button]')) {
        let e = b;
        while (e && !['fixed', 'sticky'].includes(getComputedStyle(e).position)) e = e.parentElement;
        const r = e && e.getBoundingClientRect();
        if (r && r.height && r.top > innerHeight / 3) techo = Math.min(techo, r.top);
    }
    const cab = $('header#top') && $('header#top').getBoundingClientRect();
    const piso = cab && cab.bottom > 0 && cab.top < innerHeight / 3 ? cab.bottom : 0;
    const dentro = (r) => !!r && r.top >= piso - 1 && r.bottom <= techo + 1;
    return { pin: dentro(caja('.o_dcasa_ubic_pin')), boton: dentro(caja('.o_dcasa_ubic_si')),
             franja: dentro(caja('.o_dcasa_ubic_tarjeta')), mapa: dentro(caja('.o_dcasa_ubic_mapa_marco')),
             encendido: !$('.o_dcasa_ubic_si').disabled,
             // Para leer una falla: [cabecera, barra, mapa arriba, mapa abajo, franja abajo], en px de la pantalla.
             medidas: [piso, techo, ...['.o_dcasa_ubic_mapa_marco', '.o_dcasa_ubic_tarjeta'].flatMap((q) => {
                 const r = caja(q); return r ? [r.top, r.bottom] : [0, 0]; })].map(Math.round),
             aviso: $('.o_dcasa_ubic_aviso').textContent.trim(), zona: $('.o_dcasa_ubic_zona').textContent.trim(),
             precio: $('.o_dcasa_ubic_precio').textContent.trim() };
};
window.listo = () => hasta(() => /Villa/.test($('.o_dcasa_ubic_zona').textContent) && !$('.o_dcasa_ubic_si').disabled);
true;
"""

# El orden de la pantalla y la franja apagada al abrir.
AL_ABRIR = """
(() => {
    const antes = (a, b) => !!($(a).compareDocumentPosition($(b)) & Node.DOCUMENT_POSITION_FOLLOWING);
    const marco = $('.o_dcasa_ubic_mapa_marco').getBoundingClientRect(), franja = $('.o_dcasa_ubic_tarjeta');
    return { orden: [antes('.o_dcasa_ubic_buscar', '.o_dcasa_ubic_mapa_marco'),
                     antes('.o_dcasa_ubic_mapa_marco', '.o_dcasa_ubic_tarjeta')],
             pegada: Math.round(franja.getBoundingClientRect().top - marco.bottom),
             a_la_vista: !!franja.offsetHeight, apagado: $('.o_dcasa_ubic_si').disabled,
             aviso: $('.o_dcasa_ubic_aviso').textContent.trim(), zona_visible: visible('.o_dcasa_ubic_dato_zona'),
             cruce_alto: $('.o_dcasa_ubic_cruce').offsetHeight };
})()
"""

# Camino 1: «Mi ubicación» con un GPS bueno. «Confirmar» sigue de largo (cuenta como el sí).
MI_UBICACION = """
(async () => {
    await llenar();
    gps(10);
    $('.o_dcasa_ubic_gps').scrollIntoView();
    $('.o_dcasa_ubic_gps').click();
    await listo();
    await esperar(900);   // el desplazamiento suave
    const s = { ve: ver() };
    // Sin el número de casa a propósito: «Confirmar» da el «sí» y se queda pidiendo la casa (no manda el formulario).
    confirmarOdoo();
    s.confirmar = [$('[name=dcasa_ubic_confirmada]').value, $('.o_dcasa_ubic_falta_tarjeta').textContent];
    return s;
})()
"""

# Camino 2: buscar la barriada (la franja dice qué falta, apagada), mover el mapa y «Confirmar» sin el sí: pregunta
# UNA vez, con la zona y el envío a la vista; el segundo «Confirmar» cuenta como el sí.
BUSCAR_Y_MOVER = """
(async () => {
    await llenar();
    const m = window.mapaFalso;
    const buscar = $('.o_dcasa_ubic_buscar');
    buscar.scrollIntoView();
    buscar.value = 'Villa';
    buscar.dispatchEvent(new Event('input', { bubbles: true }));
    await hasta(() => !!$('.o_dcasa_ubic_opcion'));
    $('.o_dcasa_ubic_opcion').click();
    await esperar(1200);
    const s = { buscada: ver() };
    // «Confirmar» con la barriada sin mover: lo que falta sale ARRIBA del mapa (la flecha, hacia abajo).
    confirmarOdoo();
    await esperar(900);
    const falta = $('.o_dcasa_ubic_falta_punto');
    s.falta_arriba = [falta.textContent, falta.getBoundingClientRect().bottom
                      <= $('.o_dcasa_ubic_mapa_marco').getBoundingClientRect().top, ver().pin];
    // Al mover el mapa ese aviso se quita: el mapa no salta bajo el dedo.
    const arriba = () => $('.o_dcasa_ubic_mapa_marco').getBoundingClientRect().top;
    const y0 = arriba();
    m.arrastrar(0.0002, 0.0002);
    await esperar(300);
    s.salto = [visible('.o_dcasa_ubic_falta_punto'), Math.round(arriba() - y0)];
    await listo();
    await esperar(900);
    s.movida = ver();
    confirmarOdoo();   // sin el número de casa: el segundo «Confirmar» no manda el formulario
    await esperar(900);
    s.pregunta = [$('[name=dcasa_ubic_confirmada]').value, $('.o_dcasa_ubic_falta_tarjeta').textContent, ver()];
    confirmarOdoo();
    s.segunda = $('[name=dcasa_ubic_confirmada]').value;
    return s;
})()
"""

# Camino 3: mover el mapa a mano, con el mapa a media pantalla (la franja queda tapada por abajo). Durante el arrastre
# la página no se mueve; al llegar la zona baja lo justo.
A_MANO = """
(async () => {
    await llenar();
    const m = window.mapaFalso;
    const marco = $('.o_dcasa_ubic_mapa_marco').getBoundingClientRect();
    window.scrollBy({ top: marco.top - innerHeight * 0.45, behavior: 'instant' });
    await esperar(300);
    const y0 = scrollY;
    m.disparar('dragstart');
    m.setZoom(18);
    m.arrastrar(8.9012 - m.c.lat(), -79.8013 - m.c.lng());
    await esperar(350);
    const s = { durante: Math.round(scrollY - y0) };
    await listo();
    await esperar(900);
    s.ve = ver();
    s.bajo = Math.round(scrollY - y0);
    return s;
})()
"""

# Sin mapa (sin clave de Google), la barriada buscada vale, avisando que es aproximada: es la franja MÁS ALTA (el aviso
# se suma a la zona, el precio y el botón). Tiene que caber entera entre la cabecera y la barra fija.
APROXIMADO = """
(async () => {
    await llenar();
    const buscar = $('.o_dcasa_ubic_buscar');
    buscar.scrollIntoView();
    buscar.value = 'Villa';
    buscar.dispatchEvent(new Event('input', { bubbles: true }));
    await hasta(() => !!$('.o_dcasa_ubic_opcion'));
    $('.o_dcasa_ubic_opcion').click();
    await listo();
    await esperar(900);
    return ver();
})()
"""

# Las flechas: el buscador quedó ARRIBA del aviso (que ahora vive en la franja). «Busca tu barriada» apunta arriba.
FLECHAS = """
(async () => {
    await llenar();
    const s = { buscador_arriba: !!($('.o_dcasa_ubic_buscar').compareDocumentPosition($('.o_dcasa_ubic_aviso'))
                                   & Node.DOCUMENT_POSITION_FOLLOWING) };
    sinPermiso();
    $('.o_dcasa_ubic_gps').click();
    await esperar(200);
    s.sin_permiso = $('.o_dcasa_ubic_aviso').textContent;
    return s;
})()
"""


@tagged('post_install', '-at_install')
class TestFranjaDeConfirmar(_SinClaves, ChromeMovilCase):

    abrir_checkout = TestNavegadorAuditoria2.abrir_checkout

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        _preparar_tabla(cls.env, 'ger_franja_nav')
        cls.producto = cls.env['product.product'].create({
            'name': 'Caja de la franja', 'list_price': 20, 'type': 'consu', 'sale_ok': True, 'is_published': True})
        cls.env['website'].search([]).write({'dcasa_whatsapp_number': WHATSAPP_TIENDA})
        cls.carrito = json.dumps({'product_template_id': cls.producto.product_tmpl_id.id,
                                  'product_id': cls.producto.id, 'quantity': 1})

    def _recorrer(self, camino, tamano, antes=None, con_mapa=True):
        """Abre el checkout con el mapa de mentira en ese tamaño (o sin mapa: sin la clave de Google) y corre el camino.
        Devuelve lo que midió."""
        ancho, alto, telefono = tamano
        clave = {'GOOGLE_MAPS_CLAVE_NAVEGADOR': CLAVE_FALSA} if con_mapa else {}
        with patch.dict(os.environ, clave), self._chrome_movil(ancho) as browser:
            browser._websocket_request('Emulation.setDeviceMetricsOverride', params={
                'width': ancho, 'height': alto, 'deviceScaleFactor': 2 if telefono else 1, 'mobile': telefono})
            browser._websocket_request('Emulation.setTouchEmulationEnabled', params={'enabled': telefono})
            self.abrir_checkout(browser, mapa_falso=con_mapa)
            self.assertTrue(self._evaluar(browser, VER))
            previo = self._evaluar(browser, antes) if antes else None
            return previo, self._evaluar(browser, camino)

    def assertSeVenLosDos(self, ve, donde):
        self.assertTrue(ve['pin'], f'{donde}: el pin, a la vista (ni bajo la cabecera ni bajo la barra fija)')
        self.assertTrue(ve['boton'], f'{donde}: «Sí, aceptar» entero, sin bajar la página')
        self.assertTrue(ve['encendido'], f'{donde}: con la zona y el precio, el botón se enciende')
        self.assertTrue(ve['mapa'] and ve['franja'],
                        f'{donde}: el mapa y la franja caben JUNTOS entre la cabecera y la barra fija {ve["medidas"]}')
        self.assertIn('Villa', ve['zona'], f'{donde}: la franja dice la zona')
        self.assertIn('Envío', ve['precio'], f'{donde}: y el precio del envío')

    def test_1_la_franja_existe_desde_el_principio_apagada_y_pegada_al_mapa(self):
        abrir, _ = self._recorrer('true', TAMANOS[2], antes=AL_ABRIR)
        self.assertEqual(abrir['orden'], [True, True], 'buscador → mapa → franja')
        self.assertLessEqual(abs(abrir['pegada']), 1, 'la franja va pegada al borde de abajo del mapa')
        self.assertTrue(abrir['a_la_vista'], 'existe desde el principio (no aparece de golpe)')
        self.assertTrue(abrir['apagado'])
        self.assertEqual(abrir['aviso'], '📍 Toca «Mi ubicación» o busca tu barriada',
                         'apagada, dice por dónde empezar')
        self.assertFalse(abrir['zona_visible'], 'sin punto no hay zona ni precio que mostrar')
        self.assertEqual(abrir['cruce_alto'], 0, 'el aviso de cruce vacío no ocupa sitio')

    def test_2_mi_ubicacion_pin_y_boton_a_la_vez(self):
        for tamano in TAMANOS:
            with self.subTest(tamano=tamano):
                _, r = self._recorrer(MI_UBICACION, tamano)
                self.assertSeVenLosDos(r['ve'], f'«Mi ubicación» a {tamano[0]}×{tamano[1]}')
                self.assertEqual(r['confirmar'], ['1', ''], 'con la ubicación exacta, «Confirmar» sigue de largo')

    def test_3_buscar_y_mover_pregunta_una_sola_vez(self):
        for tamano in TAMANOS:
            with self.subTest(tamano=tamano):
                _, r = self._recorrer(BUSCAR_Y_MOVER, tamano)
                donde = f'buscar y mover a {tamano[0]}×{tamano[1]}'
                self.assertTrue(r['buscada']['pin'] and r['buscada']['franja'],
                                f'{donde}: tras buscar, el pin y la franja')
                self.assertFalse(r['buscada']['encendido'], 'la barriada no es la puerta: apagado hasta mover el mapa')
                self.assertEqual(r['buscada']['aviso'], '👆 Ahora mueve el mapa hasta tu puerta',
                                 'la franja dice qué falta')
                self.assertEqual(r['falta_arriba'], ['👇 Ahora mueve el mapa hasta tu puerta', True, True],
                                 f'{donde}: sin mover, qué falta, encima del mapa y con el pin a la vista')
                self.assertEqual(r['salto'], [False, 0], f'{donde}: el aviso se quita y el mapa no salta')
                self.assertSeVenLosDos(r['movida'], donde)
                confirmada, falta, ve = r['pregunta']
                self.assertEqual(confirmada, '', 'un punto puesto a mano y sin el sí: «Confirmar» pregunta')
                self.assertEqual(falta, '👆 ¿Es aquí? Mira la zona y el envío, y toca «Sí, aceptar»')
                self.assertTrue(ve['boton'], f'{donde}: la pregunta, con el botón a la vista')
                self.assertEqual(r['segunda'], '1', 'pregunta UNA vez: el segundo «Confirmar» cuenta como el sí')

    def test_4_mover_a_mano_no_mueve_la_pagina_y_al_llegar_la_zona_baja_lo_justo(self):
        for tamano in TAMANOS:
            with self.subTest(tamano=tamano):
                _, r = self._recorrer(A_MANO, tamano)
                self.assertEqual(r['durante'], 0, 'mientras arrastra el mapa, la página no se mueve')
                self.assertGreater(r['bajo'], 0, 'el botón quedó tapado: al llegar la zona, baja')
                self.assertSeVenLosDos(r['ve'], f'a mano a {tamano[0]}×{tamano[1]}')

    def test_5_lo_mas_alto_cabe_a_320_aviso_de_aproximado_zona_precio_y_boton(self):
        for tamano in (TAMANOS[0], TAMANOS[2]):
            with self.subTest(tamano=tamano):
                _, ve = self._recorrer(APROXIMADO, tamano, con_mapa=False)
                donde = f'sin mapa, punto aproximado a {tamano[0]}×{tamano[1]}'
                self.assertTrue(ve['aviso'].startswith('📍 Es aproximado'), f'{donde}: {ve["aviso"]}')
                self.assertIn('Villa', ve['zona'])
                self.assertIn('Envío', ve['precio'])
                self.assertTrue(ve['encendido'], f'{donde}: sin mapa la barriada vale')
                self.assertTrue(ve['franja'], f'{donde}: el aviso, la zona, el precio y el botón caben juntos, '
                                              'entre la cabecera y la barra fija')
                self.assertTrue(ve['boton'], f'{donde}: «Sí, aceptar» entero')

    def test_6_las_flechas_apuntan_al_buscador_que_ahora_va_arriba(self):
        _, r = self._recorrer(FLECHAS, TAMANOS[2], con_mapa=False)
        self.assertTrue(r['buscador_arriba'], 'el buscador va antes que el aviso de la franja')
        self.assertEqual(r['sin_permiso'], '🔒 Sin permiso de ubicación: busca tu barriada aquí arriba 👆')
        # En el archivo del mapa y en el del checkout no queda un «busca… 👇» fijo: la flecha depende de dónde va el
        # aviso (en /u el aviso sigue ENCIMA del buscador y conserva la 👇).
        with file_open('dcasa_ubicacion/static/src/lib/mapa_entrega.js') as f:
            mapa = f.read()
        with file_open('dcasa_ubicacion/static/src/interactions/checkout_ubicacion.js') as f:
            checkout = f.read()
        self.assertNotRegex(mapa, r'barriada[^"\n]*👇"', 'las flechas del mapa salen de «buscadorArriba»')
        self.assertNotRegex(checkout, r'[Bb]usca[^"\n]*👇', 'en el checkout el buscador va arriba del aviso')
        self.assertIn('buscadorArriba: true', checkout)
