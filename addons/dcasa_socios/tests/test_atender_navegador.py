"""«Atender a un socio» y el enlace del PIN en el navegador de verdad (2026-12-03).

* La vendedora abre la pantalla, busca por el celular, ve la tarjeta y abre «¿Cómo se lo mandas?»: el WhatsApp ni se
  le ofrece (se le explica qué hacer) y el código para dictar le sale apagado; ambos son de Gerencia. Gerencia sí
  prepara el WhatsApp. La pantalla baja con scroll.
* El cliente abre el enlace: su secreto va después del «#», la página lo lee, lo manda con un POST y lo quita de la
  dirección; después elige su PIN y entra.
"""
import os
import re
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from odoo import fields
from odoo.tests import HttpCase, tagged

from ..models import reglas as R
from .test_atender import usuario

PIN = '482915'
PIN_NUEVO = '739164'
ESPERAR = """
    const esperar = async (fn, que, intentos = 200) => {
        for (let i = 0; i < intentos; i++) {
            const r = fn();
            if (r) { return r; }
            await new Promise((ok) => setTimeout(ok, 100));
        }
        throw new Error('No apareció: ' + que);
    };
    const sinErrores = () => {
        const error = document.querySelector('.o_error_dialog');
        if (error) { throw new Error('Salió un error: ' + error.textContent.trim().slice(0, 300)); }
    };
"""


@tagged('post_install', '-at_install')
class TestAtenderEnElNavegador(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendedora = usuario(cls.env, 'navegador_vendedora', 'dcasa_base.group_vendedora')
        cls.gerencia = usuario(cls.env, 'navegador_gerencia', 'dcasa_base.group_gerencia')
        cls.socia = cls.env['res.partner'].create({'name': 'Nadia Navegador Paz', 'phone': '6700-1001'})
        cls.socia._dcasa_asegurar_ficha()

    def setUp(self):
        super().setUp()
        patcher = patch.dict(os.environ, {'DCASA_PIN_PEPPER': 'pimienta-de-prueba'})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.socia.write({'dcasa_terminos_version': R.VERSION_TERMINOS,
                          'dcasa_terminos_aceptados_en': fields.Datetime.now()})
        self.socia._dcasa_guardar_pin(PIN)

    def _buscar_y_abrir_el_acceso(self):
        """El principio de los dos recorridos: la pantalla baja con scroll, se busca por el celular, la tarjeta dice lo
        que debe y se abre «¿Cómo se lo mandas?»."""
        return ESPERAR + """
            const pantalla = await esperar(() => document.querySelector('.o_action.o_dcasa_atender'), 'la pantalla');
            const desborde = getComputedStyle(pantalla).overflowY;
            if (!['auto', 'scroll'].includes(desborde)) {
                throw new Error('La pantalla no baja con scroll: overflow-y ' + desborde);
            }
            const celular = document.querySelector('#o_da_celular');
            celular.value = '+507 6700 1001';
            celular.dispatchEvent(new Event('input', { bubbles: true }));
            document.querySelector('.o_da_boton_buscar').click();
            const ficha = await esperar(() => document.querySelector('.o_da_ficha'), 'la tarjeta de la socia');
            sinErrores();
            const texto = ficha.textContent;
            const debe = ['Nadia Navegador Paz', '6700-1001', 'En el programa', 'Tiene PIN', 'Puntos que puede usar'];
            for (const trozo of debe) {
                if (!texto.includes(trozo)) { throw new Error('En la tarjeta falta: ' + trozo); }
            }
            if (/\\b482915\\b/.test(document.body.textContent)) { throw new Error('Se ve un PIN'); }
            for (const boton of ficha.querySelectorAll('.o_da_boton')) {
                if (boton.getBoundingClientRect().height < 44) { throw new Error('Botón chico: ' + boton.textContent); }
            }
            ficha.querySelector('button[data-accion="acceso"]').click();
            const dialogo = await esperar(() => document.querySelector('.o_dcasa_dar_acceso'), 'la ventana de acceso');
            if (!dialogo.querySelector('.o_da_canal[data-canal="correo"]').disabled) {
                throw new Error('Sin correo en la ficha, «Por correo» sale apagado');
            }
        """

    def test_la_vendedora_no_ve_el_whatsapp_y_se_le_explica_que_hacer(self):
        codigo = '(async () => {' + self._buscar_y_abrir_el_acceso() + """
            if (dialogo.querySelector('.o_da_canal[data-canal="whatsapp"]')) {
                throw new Error('El WhatsApp es solo de Gerencia: a la vendedora no se le ofrece');
            }
            if (!dialogo.querySelector('.o_da_canal[data-canal="codigo"]').disabled) {
                throw new Error('El código para dictar es solo de Gerencia: a la vendedora le sale apagado');
            }
            const aviso = dialogo.querySelector('[data-aviso="sin-whatsapp"]');
            if (!aviso) { throw new Error('No se le explica qué hacer sin WhatsApp'); }
            const debeDecir = ['Pídele a Gerencia', 'dcasapty.com/mi-cuenta', '¿Olvidaste tu PIN?',
                               'correo verificado'];
            for (const trozo of debeDecir) {
                if (!aviso.textContent.includes(trozo)) { throw new Error('En la explicación falta: ' + trozo); }
            }
            document.querySelector('button[data-accion="cerrar"]').click();
            await esperar(() => !document.querySelector('.o_dcasa_dar_acceso'), 'que se cierre la ventana');
            sinErrores();
            console.log('test successful');
        })();"""
        self.browser_js('/odoo/atender-socio', codigo, login='navegador_vendedora', timeout=120)
        self.socia.invalidate_recordset()
        self.assertFalse(self.socia._dcasa_acceso_pendiente(), 'La vendedora no generó ningún enlace')
        self.assertTrue(self.socia._dcasa_pin_correcto(PIN))

    def test_gerencia_busca_y_prepara_el_whatsapp(self):
        codigo = '(async () => {' + self._buscar_y_abrir_el_acceso() + """
            if (dialogo.querySelector('.o_da_canal[data-canal="codigo"]').disabled) {
                throw new Error('Gerencia sí puede dictar un código');
            }
            if (dialogo.querySelector('[data-aviso="sin-whatsapp"]')) {
                throw new Error('Gerencia no necesita la explicación');
            }
            window.open = () => null;   // aquí no se abre WhatsApp de verdad
            dialogo.querySelector('.o_da_canal[data-canal="whatsapp"]').click();
            const abrir = await esperar(() => document.querySelector('a[data-accion="abrir-whatsapp"]'),
                                        'el botón de WhatsApp');
            if (!abrir.href.includes('phone=50767001001')) { throw new Error('No va a su celular: ' + abrir.href); }
            document.body.dataset.whatsapp = abrir.href;
            document.querySelector('button[data-accion="cerrar"]').click();
            await esperar(() => !document.querySelector('.o_dcasa_dar_acceso'), 'que se cierre la ventana');
            await esperar(() => document.querySelector('.o_da_consejo').textContent.includes('enlace pendiente'),
                          'la tarjeta al día (ya tiene un enlace pendiente)');
            sinErrores();
            console.log('test successful');
        })();"""
        self.browser_js('/odoo/atender-socio', codigo, login='navegador_gerencia', timeout=120)
        self.socia.invalidate_recordset()
        self.assertEqual(self.socia.sudo().dcasa_acceso_tipo, 'enlace')
        self.assertIn('Navegador Gerencia preparó un WhatsApp', self.socia.message_ids.sorted('id')[-1].body)
        self.assertTrue(self.socia._dcasa_pin_correcto(PIN), 'Su PIN no cambia hasta que ella elija otro')

    def test_el_cliente_abre_el_enlace_y_elige_su_pin(self):
        resultado = self.env['dcasa.socio.atencion'].with_user(self.gerencia)._dar_acceso(self.socia.id, 'whatsapp')
        texto = parse_qs(urlsplit(resultado['url']).query)['text'][0]
        secreto = re.search(r'/socios/pin/nuevo#([\w-]+)', texto).group(1)
        formulario = 'form[action="/socios/pin/nuevo"] input[name="pin"]'
        codigo = '(async () => {' + ESPERAR + f"""
            const pin = await esperar(() => document.querySelector('{formulario}'), 'el formulario del PIN');
            if (window.location.hash || window.location.href.includes('{secreto.split('-', 1)[1]}')) {{
                throw new Error('El enlace quedó en la dirección: ' + window.location.href);
            }}
            if (document.querySelector('input[name="celular"]')) {{ throw new Error('No se pide el celular'); }}
            pin.value = '{PIN_NUEVO}';
            document.querySelector('input[name="pin2"]').value = '{PIN_NUEVO}';
            const respuesta = await fetch('/socios/pin/nuevo', {{ method: 'POST', body: new FormData(pin.form) }});
            if (!respuesta.ok) {{ throw new Error('No guardó el PIN: ' + respuesta.status); }}
            console.log('test successful');
        }})();"""
        # La página que llega lee el secreto (después del «#»), lo manda con un POST y recarga sin él: la prueba espera
        # a que aparezca el formulario para elegir el PIN.
        self.browser_js(f'/socios/pin/nuevo#{secreto}', codigo, ready=f"!!document.querySelector('{formulario}')",
                        timeout=90)
        self.socia.invalidate_recordset()
        self.assertTrue(self.socia._dcasa_pin_correcto(PIN_NUEVO), 'El PIN que eligió la clienta')
        self.assertFalse(self.socia._dcasa_acceso_pendiente(), 'El enlace se gastó')
        self.assertIn('enlace que mandó Navegador Gerencia', self.socia.message_ids.sorted('id')[-1].body)
