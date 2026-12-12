"""«Mandar al chofer» en la pantalla de la Zona (Chromium de verdad, tanda 5, 2026-12-11): el botón sale en el detalle
del cliente porque el servidor trae sus dos métodos; el panel dice qué venta se puede mandar y qué le falta a la que
no; el botón manda UNA vez y deja el enlace «Avisar a <nombre> por WhatsApp»; y se lee bien y sin scroll de lado.

El servidor se simula (los dos métodos devuelven lo que devolvería): lo que de verdad hace el servidor ya lo prueban
``test_mandar.py`` (la lógica) y ``TestSuperficieRpc`` (que nadie más pueda llamarlo)."""
from unittest.mock import patch

from odoo import api
from odoo.addons.dcasa_zona_ataque.tests.test_pantalla_comun import PantallaCase
from odoo.exceptions import UserError
from odoo.tests import tagged

ENLACE = ('https://api.whatsapp.com/send?phone=50760001111&text='
          'Hola%20Alejandro%2C%20hay%20un%20pedido%20nuevo%20en%20el%20sistema%3A%20ENT-00012%2C%20zona%20Barrio%20Col%C3%B3n.')


def estado_de(ordenes, modo='zona'):
    return {'modo': modo, 'choferes': 1, 'ordenes': ordenes}


LISTA = {'id': 101, 'numero': 'S90001', 'estado': 'lista', 'puede': True, 'faltas': [], 'entregas': [], 'avisos': []}
ESPERA = {'id': 102, 'numero': 'S90002', 'estado': 'espera', 'puede': False, 'entregas': [], 'avisos': [],
          'faltas': ['El pago todavía no está validado: Caja lo tiene que validar antes de mandarlo.']}
CON_CHOFER = {
    'id': 101, 'numero': 'S90001', 'estado': 'con_chofer', 'puede': False, 'faltas': [],
    'entregas': [{'numero': 'ENT-00012', 'estado': 'tomada', 'estado_texto': 'Tomada', 'chofer': 'Alejandro Flores',
                  'zona': 'Barrio Colón'}],
    'avisos': [{'chofer': 'Alejandro Flores', 'enlace': ENLACE, 'numeros': ['ENT-00012']}]}
RESULTADO = {'mensaje': 'Listo. ENT-00012 quedó con Alejandro Flores. Avísale por WhatsApp con el enlace.',
             'mandadas': [], 'ya_estaban': [], 'faltas': [], 'avisos': CON_CHOFER['avisos']}

ABRIR = """
await esperar(() => tarjetas().length === 1, 'la tarjeta');
await abrir('Mandar Pantalla');
const boton = await esperar(() => document.querySelector('.o_za_funcion_caso[data-funcion="mandar_chofer"]'),
    'el botón «Mandar al chofer»');
if (!texto(boton).includes('Mandar al chofer')) { throw new Error('El botón dice: ' + texto(boton)); }
boton.click();
await esperar(() => document.querySelector('.o_za_lado[data-funcion="mandar_chofer"] .o_za_mc'), 'el panel');
"""


@tagged('post_install', '-at_install')
class TestMandarAlChoferEnLaPantallaDeLaZona(PantallaCase):

    def simular(self, estados, resultado=RESULTADO):
        """Los dos métodos del servidor, simulados. ``estados``: lo que va devolviendo ``za_chofer_estado`` (el último
        se repite)."""
        self.mandados, pendientes = [], list(estados)

        def estado(modelo, caso_id):
            return pendientes.pop(0) if len(pendientes) > 1 else pendientes[0]

        def mandar(modelo, caso_id, orden_id):
            self.mandados.append((caso_id, orden_id))
            return resultado
        Caso = type(self.env['dcasa.za.caso'])
        for nombre, funcion in (('za_chofer_estado', estado), ('za_mandar_al_chofer', mandar)):
            parche = patch.object(Caso, nombre, api.model(funcion))
            parche.start()
            self.addCleanup(parche.stop)

    def test_el_panel_dice_que_se_puede_mandar_y_que_falta(self):
        self.cliente('Mandar Pantalla', cotizar=True, persona=self.persona)
        self.simular([estado_de([LISTA, ESPERA])])
        self.navegador(ABRIR + """
            const ordenes = [...document.querySelectorAll('.o_za_mc_orden')];
            if (ordenes.length !== 2) { throw new Error('Debían salir 2 ventas: ' + ordenes.length); }
            const lista = ordenes.find((o) => texto(o).includes('S90001'));
            const espera = ordenes.find((o) => texto(o).includes('S90002'));
            if (!texto(lista).includes('Lista para mandar')) {
                throw new Error('La lista dice: ' + texto(lista));
            }
            if (!lista.querySelector('.o_za_mc_mandar')) { throw new Error('La lista debía tener el botón'); }
            if (!texto(espera).includes('Todavía no se puede mandar')) {
                throw new Error('La que espera dice: ' + texto(espera));
            }
            if (espera.querySelector('.o_za_mc_mandar')) { throw new Error('La que espera no debía tener botón'); }
            if (!texto(espera.querySelector('.o_za_mc_faltas')).includes('Caja lo tiene que validar')) {
                throw new Error('No dice qué falta: ' + texto(espera));
            }
            leible([['.o_za_mc_regla', 4.5], ['.o_za_mc_faltas li', 4.5], ['.o_za_mc_mandar', 4.5],
                    ['.o_za_mc h3', 3]]);
            sinScrollDeLado('el panel de mandar al chofer');
            sinErrores();
        """)

    def test_mandar_una_vez_deja_el_enlace_de_whatsapp(self):
        self.cliente('Mandar Pantalla', cotizar=True, persona=self.persona)
        self.simular([estado_de([LISTA]), estado_de([CON_CHOFER])])
        self.navegador(ABRIR + """
            const mandar = await esperar(() => document.querySelector('.o_za_mc_mandar'), 'el botón de mandar');
            mandar.click();
            const exito = await esperar(() => document.querySelector('.o_za_mc_exito'), 'el mensaje de éxito');
            if (!texto(exito).includes('quedó con Alejandro Flores')) {
                throw new Error('El mensaje dice: ' + texto(exito));
            }
            const aviso = await esperar(() => document.querySelector('.o_za_mc_avisar'), 'el enlace de WhatsApp');
            if (!texto(aviso).includes('Avisar a Alejandro por WhatsApp')) {
                throw new Error('El enlace dice: ' + texto(aviso));
            }
            if (!aviso.href.startsWith('https://api.whatsapp.com/send?phone=') || aviso.target !== '_blank'
                || !aviso.rel.includes('noopener')) {
                throw new Error('El enlace está mal armado: ' + aviso.outerHTML);
            }
            if (document.querySelector('.o_za_mc_mandar')) { throw new Error('Ya mandada: no debía quedar el botón'); }
            if (!texto(document.querySelector('.o_za_mc_orden')).includes('Ya la lleva un chofer')) {
                throw new Error('No dice quién la lleva: ' + texto(document.querySelector('.o_za_mc_orden')));
            }
            leible([['.o_za_mc_exito', 4.5], ['.o_za_mc_avisar', 4.5]]);
            sinScrollDeLado('el panel de mandar al chofer');
            sinErrores();
        """)
        self.assertEqual(self.mandados, [(self.Caso.search([], order='id desc', limit=1).id, 101)],
                         'se mandó una sola vez, con el caso y la venta que tocaban')

    def test_si_el_servidor_dice_que_falta_algo_se_ve_tal_cual(self):
        self.cliente('Mandar Pantalla', cotizar=True, persona=self.persona)
        self.simular([estado_de([LISTA])])

        def no_se_puede(modelo, caso_id, orden_id):
            raise UserError('No se puede mandar todavía. El pago todavía no está validado.')
        parche = patch.object(type(self.env['dcasa.za.caso']), 'za_mandar_al_chofer', api.model(no_se_puede))
        parche.start()
        self.addCleanup(parche.stop)
        self.navegador(ABRIR + """
            (await esperar(() => document.querySelector('.o_za_mc_mandar'), 'el botón de mandar')).click();
            const error = await esperar(() => document.querySelector('.o_za_mc_error'), 'el aviso de lo que falta');
            if (!texto(error).includes('El pago todavía no está validado')) {
                throw new Error('Dice: ' + texto(error));
            }
            if (document.querySelector('.o_za_mc_exito')) { throw new Error('No debía decir que quedó mandado'); }
            sinScrollDeLado('el panel de mandar al chofer');
        """)
