"""Los avisos y errores no dicen «Odoo» en el título (``sin_odoo.js``).

Pedido del dueño (2026-12-27): el aviso con botón («Pedir permiso a Gerencia») salía como «Advertencia de Odoo». Ahora
se llama «Aviso», y a los errores de Odoo («Error del servidor de Odoo», «Error de cliente de Odoo»…) se les quita el
nombre. Se prueba en el navegador abriendo las mismas ventanas que abre Odoo."""
from odoo.tests import HttpCase, tagged

from .test_inicio_por_rol import ESPERAR_JS


@tagged('post_install', '-at_install')
class TestTitulosSinOdoo(HttpCase):

    def test_ningun_aviso_ni_error_dice_odoo_en_el_titulo(self):
        codigo = '(async () => {' + ESPERAR_JS + r"""
            await esperar(() => document.querySelector('.o_dcasa_inicio'), 'el Inicio');
            const ventanas = odoo.loader.modules.get('@web/core/errors/error_dialogs');
            const { tituloSinOdoo } = odoo.loader.modules.get('@dcasa_interfaz/js/sin_odoo');
            const dialogo = odoo.__WOWL_DEBUG__.root.env.services.dialog;
            const titulo = async (Ventana, props) => {
                const cerrar = dialogo.add(Ventana, { traceback: '', message: 'Texto de prueba', ...props });
                const el = await esperar(() => document.querySelector('.modal .modal-title'), 'el título');
                const texto = el.textContent.trim();
                cerrar();
                await esperar(() => !document.querySelector('.modal'), 'que cierre');
                return texto;
            };
            // El aviso con botón, como llega del servidor (sin subtipo: Odoo le pondría «Advertencia de Odoo»).
            const aviso = await titulo(ventanas.RedirectWarningDialog,
                                       { data: { arguments: ['Texto de prueba', 1, 'Pedir permiso a Gerencia', {}] } });
            igual(aviso, 'Aviso', 'el aviso con botón');
            const vistos = [aviso];
            vistos.push(await titulo(ventanas.RPCErrorDialog, { type: 'server', data: {} }));
            vistos.push(await titulo(ventanas.RPCErrorDialog, { type: 'script', data: {} }));
            vistos.push(await titulo(ventanas.RPCErrorDialog, { type: 'network', data: {} }));
            vistos.push(await titulo(ventanas.ClientErrorDialog, {}));
            vistos.push(await titulo(ventanas.NetworkErrorDialog, {}));
            vistos.push(await titulo(ventanas.ErrorDialog, {}));
            for (const visto of vistos) {
                if (!visto || /odoo/i.test(visto)) {
                    throw new Error('Un título dice Odoo o quedó vacío: ' + vistos.join(' | '));
                }
            }
            // Un aviso de siempre (UserError) conserva su título, que no dice Odoo.
            const deSiempre = await titulo(ventanas.WarningDialog, { exceptionName: 'odoo.exceptions.UserError' });
            if (!deSiempre || /odoo/i.test(deSiempre)) { throw new Error('El aviso de siempre: ' + deSiempre); }
            igual(tituloSinOdoo('Advertencia de Odoo'), 'Advertencia', 'en español');
            igual(tituloSinOdoo('Odoo Server Error'), 'Server Error', 'en inglés');
            igual(tituloSinOdoo('Odoo'), 'Aviso', 'si no queda nada');
            igual(tituloSinOdoo('Operación no válida'), 'Operación no válida', 'lo que no dice Odoo no cambia');
            console.log('test successful');
        })();"""
        self.browser_js('/odoo/action-dcasa_interfaz.action_dcasa_inicio', codigo, login='admin', timeout=120)
