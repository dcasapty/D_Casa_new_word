"""El historial de limpieza de contactos: qué se decidió con cada posible repetido, quién y por qué.

Es un libro: no se edita ni se borra (como el de puntos). Lo escribe solo el asistente «Revisar y unir» después de que
Gerencia confirma; la lista de «Posibles duplicados» lo lee para no volver a mostrar lo que ya se decidió.

* **Unidas:** Gerencia unió fichas con el fusionador de Odoo (queda también una nota en la ficha que queda).
* **Archivada como repetida:** una ficha sobrante, sin historia, se archivó (no se borra) con su motivo.
* **No son la misma persona:** Gerencia revisó el grupo y no lo es; ese grupo (con esas mismas fichas) no sale más. Si
  después aparece otra ficha con el mismo dato, el grupo cambia y vuelve a salir.
"""
from odoo import fields, models
from odoo.exceptions import UserError

DECISIONES = [
    ('fusionada', 'Unidas'),
    ('archivada', 'Archivada como repetida'),
    ('no_es_repetido', 'No son la misma persona'),
]
TIPOS = [('celular', 'Celular'), ('correo', 'Correo'), ('ruc', 'RUC o cédula'), ('nombre', 'Nombre parecido')]


class DcasaContactoLimpieza(models.Model):
    _name = 'dcasa.contacto.limpieza'
    _description = 'Historial de limpieza de contactos'
    _order = 'id desc'
    _rec_name = 'valor'

    decision = fields.Selection(DECISIONES, 'Qué se decidió', required=True, readonly=True, index=True)
    tipo = fields.Selection(TIPOS, 'Por qué salió', readonly=True)
    valor = fields.Char('Dato repetido', readonly=True)
    ids_fichas = fields.Char('Ids de las fichas', readonly=True, index=True,
                             help='Las fichas del grupo cuando se decidió, separadas por coma.')
    ficha_id = fields.Many2one('res.partner', 'Ficha que quedó', readonly=True, ondelete='set null')
    motivo = fields.Char('Motivo', readonly=True)
    detalle = fields.Text('Qué se hizo', readonly=True)

    def write(self, vals):
        raise UserError(self.env._('El historial de limpieza no se edita: se decide de nuevo y queda otra fila.'))

    def unlink(self):
        raise UserError(self.env._('El historial de limpieza no se borra.'))
