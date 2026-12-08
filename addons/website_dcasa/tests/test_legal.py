"""Páginas legales: existen, están enlazadas en el pie y dicen lo que el sistema hace de verdad."""
from odoo.tests import HttpCase, tagged

RUC = '155779346-2-2026 DV7'


@tagged('post_install', '-at_install')
class TestPaginasLegales(HttpCase):

    def test_privacidad(self):
        respuesta = self.url_open('/privacidad')
        self.assertEqual(respuesta.status_code, 200)
        html = respuesta.text
        self.assertIn('Política de privacidad', html)
        self.assertIn(RUC, html)
        self.assertIn('Ley 81 de 2019', html)
        # El uso de IA con entrenamiento (Meta «-contributor») tiene que estar dicho en claro.
        self.assertIn('id="inteligencia-artificial"', html)
        self.assertIn('Meta puede usar ese contenido para entrenar', html)
        # Juan (el asistente que contesta a los clientes) usa el modelo «contributor» desde el 2026-11-03: la política
        # lo nombra a él, no solo a Brian, y dice que sus conversaciones pueden entrenar a Meta (Ley 81 de 2019).
        self.assertIn('te contesta primero <strong>Juan</strong>', html)
        self.assertRegex(html, r'tanto tus\s+conversaciones con Juan')
        self.assertRegex(html, r'notas de voz\s+y lee las fotos')
        self.assertIn('id="cookies"', html)

    def test_privacidad_dice_lo_de_meta_y_no_lo_contrario(self):
        """Anuncios y medición con Meta (2026-12-05): la sección existe (la compuerta de dcasa_meta_eventos la exige
        para encender el píxel y las ventas) y la política ya no dice que no hay cookies de publicidad."""
        html = ' '.join(self.url_open('/privacidad').text.split())
        self.assertIn('id="privacidad-meta"', html)
        self.assertIn('Anuncios y medición con Meta', html)
        self.assertIn('Si marcas la casilla', html)
        self.assertIn('Tu consentimiento, con fecha registrada', html)
        self.assertIn('info@dcasapty.com', html)
        self.assertNotIn('No usamos cookies de publicidad', html)
        self.assertIn('Solo si las aceptas en el aviso de cookies', html)

    def test_terminos(self):
        respuesta = self.url_open('/terminos')
        self.assertEqual(respuesta.status_code, 200)
        html = respuesta.text
        self.assertIn('Términos y condiciones', html)
        self.assertIn(RUC, html)
        self.assertIn('no incluyen el ITBMS', html)
        self.assertIn('href="/privacidad#inteligencia-artificial"', html)
        self.assertIn('href="/socios/terminos"', html)

    def test_pie_enlaza_paginas_legales_y_ruc(self):
        html = self.url_open('/').text
        self.assertIn('href="/privacidad"', html)
        self.assertIn('href="/terminos"', html)
        self.assertIn(f'RUC {RUC}', html)
