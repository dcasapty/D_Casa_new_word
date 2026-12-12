"""Un mensaje que salió con una plantilla de Meta (piloto de la API oficial, 2026-12-11).

Es un ``dcasa.mensaje`` de siempre (saliente, «por enviar», con el texto ya armado para que el equipo vea lo que
leyó el cliente) más la plantilla y lo que llenó cada variable. Sale por el MISMO camino que todo (``_enviar``:
reintentos con la misma llave, «no se sabe si salió», palomitas, aviso de los problemas de la cuenta de Meta); lo
único distinto es a qué ruta del Worker se le pide (``/odoo/plantilla``, ``dcasa.juan.cliente.enviar_plantilla``).

Con ``plantilla_id`` el libro de mensajes es el contador del gasto del mes (``ajustes_plantillas.py``) y de la
medición por plantilla (``plantilla_meta.py``): no hay otra columna de saldo."""
from odoo import fields, models


class DcasaMensajePlantilla(models.Model):
    _inherit = 'dcasa.mensaje'

    plantilla_id = fields.Many2one(
        'dcasa.plantilla.meta', 'Plantilla de Meta', readonly=True, copy=False, ondelete='restrict',
        index='btree_not_null',
        help='Solo si este mensaje salió con una plantilla del WhatsApp oficial (fuera de la ventana de 24 horas).')
    plantilla_variables = fields.Json(
        'Lo que llenó cada variable', readonly=True, copy=False,
        help='En orden: lo que ocupó {{1}}, {{2}}… (el texto ya armado está en el mensaje).')

    def _llamar_al_worker(self, Cliente):
        """Una plantilla sale por su propia ruta del Worker; lo demás, como siempre."""
        self.ensure_one()
        if not self.plantilla_id:
            return super()._llamar_al_worker(Cliente)
        plantilla = self.plantilla_id.sudo()
        conversacion = self.conversacion_id
        return Cliente.enviar_plantilla(
            conversacion.canal, conversacion.id_externo, plantilla.name, plantilla.idioma,
            self.plantilla_variables or [], texto=self.texto or None, id_envio=self.id_mensaje)
