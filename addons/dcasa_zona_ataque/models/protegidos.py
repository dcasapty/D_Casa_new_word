"""Los campos ``dcasa_za_*`` de modelos ajenos (la oportunidad, la ficha, el chat y el mensaje) los escribe SOLO el
sistema.

``readonly=True`` solo es de la pantalla: por RPC cualquiera con permiso de escribir en el modelo (la persona de la
Zona en una oportunidad o en una ficha que no son suyas) cambia esos campos. Este mixin cierra eso en el servidor: sin
``sudo`` (el código del servidor siempre lo usa) y sin la llave de abajo, escribir uno es un ``AccessError``; al crear
se descartan, y un ``default_*`` del contexto tampoco los fabrica. La llave es un objeto, no ``True``: el contexto que
llega por RPC es JSON y nunca puede traerla (CONTEXTO_AGENTICO, 2026-12-04)."""
from odoo import api, models
from odoo.exceptions import AccessError

ESCRIBIR_ZONA = object()
CLAVE_ESCRIBIR_ZONA = 'dcasa_za_escribir'


class ZaProtegido(models.AbstractModel):
    _name = 'dcasa.za.protegido'
    _description = 'Campos de la Zona que solo escribe el sistema'

    # Cada modelo que lo hereda dice cuáles son los suyos.
    _za_protegidos = ()

    def _za_escribe_el_sistema(self):
        return bool(self.env.su) or self.env.context.get(CLAVE_ESCRIBIR_ZONA) is ESCRIBIR_ZONA

    @api.model
    def default_get(self, fields_list):
        valores = super().default_get(fields_list)
        if not self._za_escribe_el_sistema():
            for campo in self._za_protegidos:
                valores.pop(campo, None)
        return valores

    @api.model_create_multi
    def create(self, vals_list):
        if not self._za_escribe_el_sistema():
            vals_list = [{k: v for k, v in vals.items() if k not in self._za_protegidos} for vals in vals_list]
        return super().create(vals_list)

    def write(self, vals):
        if not self._za_escribe_el_sistema() and any(campo in vals for campo in self._za_protegidos):
            raise AccessError(self.env._(
                'Eso lo pone el sistema de la Zona de Ataque: no se cambia a mano.'))
        return super().write(vals)
