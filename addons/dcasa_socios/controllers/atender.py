"""Lo que la pantalla «Atender a un socio» le pide a Odoo (static/src/js/atender.js).

JSON-RPC con la sesión del usuario (``auth='user'``). Cada ruta llama a un método PRIVADO de ``dcasa.socio.atencion``
(models/atencion.py), que exige el grupo en el servidor antes de cualquier ``sudo()``: un portal, un visitante o alguien
del equipo que no es de Ventas recibe «No tienes permiso» y no se entera ni de si el celular existe.

Cada acción va en su propio punto de guardado: si algo la rechaza a medias, no queda nada escrito. Lo que la persona
puede arreglar (un celular mal escrito, una ficha sin correo, un permiso que no tiene) vuelve como
``{ok: false, error}`` en palabras sencillas, para pintarlo en la misma pantalla.
"""
from odoo import http
from odoo.exceptions import AccessError, UserError
from odoo.http import request

from ..models import reglas as R

SIN_PERMISO = 'sin_permiso'


class AtenderSocio(http.Controller):

    @staticmethod
    def _atender(metodo, *argumentos, **opciones):
        Atencion = request.env['dcasa.socio.atencion']
        try:
            with request.env.cr.savepoint():
                return getattr(Atencion, metodo)(*argumentos, **opciones)
        except AccessError as error:
            return {'ok': False, 'causa': SIN_PERMISO, 'error': error.args[0]}
        except UserError as error:
            return {'ok': False, 'error': error.args[0]}
        except R.FaltaConfigurar:
            return {'ok': False, 'error': 'El programa todavía no está listo en este servidor: falta la pimienta del '
                                          'PIN (DCASA_PIN_PEPPER). Avísale a quien administra el sistema.'}

    @http.route('/dcasa/socios/atender/buscar', type='jsonrpc', auth='user', methods=['POST'])
    def buscar(self, celular=None, partner_id=None):
        return self._atender('_buscar', celular=celular, partner_id=partner_id)

    @http.route('/dcasa/socios/atender/afiliar', type='jsonrpc', auth='user', methods=['POST'])
    def afiliar(self, partner_id=None, nombre=None, celular=None):
        return self._atender('_afiliar', partner_id=partner_id, nombre=nombre, celular=celular)

    @http.route('/dcasa/socios/atender/acceso', type='jsonrpc', auth='user', methods=['POST'])
    def acceso(self, partner_id=None, canal=None):
        return self._atender('_dar_acceso', partner_id, canal)

    @http.route('/dcasa/socios/atender/desbloquear', type='jsonrpc', auth='user', methods=['POST'])
    def desbloquear(self, partner_id=None):
        return self._atender('_desbloquear', partner_id)

    @http.route('/dcasa/socios/atender/verificar', type='jsonrpc', auth='user', methods=['POST'])
    def verificar(self, partner_id=None):
        return self._atender('_reenviar_verificacion', partner_id)

    @http.route('/dcasa/socios/atender/celular', type='jsonrpc', auth='user', methods=['POST'])
    def celular(self, partner_id=None, celular=None):
        return self._atender('_cambiar_celular', partner_id, celular)

