"""El filtro «Ventana de 24 horas: abierta / cerrada» de la Zona (pedido del dueño, 2026-12-12; la etiqueta de cada fila
es ``ventana.py``, de la tanda 6).

Una sola cuenta para todo: el estado sale de las mismas reglas de ``ventana.ventana_24h`` (``seguimiento_qr.
ventana_abierta``: menos de 24 horas de lo último que escribió el cliente por el WhatsApp oficial = abierta; a las 24 en
punto ya está cerrada):

* ``abierta``: tiene chat por un canal con ventana (WhatsApp oficial, Messenger, Instagram) y lo último que escribió el
  cliente ahí es de hace menos de 24 horas (ahí contesta Juan o una vendedora y la Zona espera);
* ``cerrada``: tiene ese chat y ya pasaron las 24 horas, o nunca le escribió (por el QR sí se le puede escribir, si
  ningún otro freno lo impide);
* ``sin_chat_oficial``: no tiene chat por un canal con ventana (la etiqueta de la fila no pinta nada).

Es un campo calculado, no guardado, y BUSCABLE: la búsqueda se resuelve en la base con UNA consulta sobre el chat
oficial (la lista de casos de Odoo, su filtro y los de la pantalla), nunca caso por caso. No cambia ningún freno, ni el
orden de la cola, ni manda nada.
"""
from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import seguimiento_qr as Q
from odoo.fields import Domain

ABIERTA, CERRADA, SIN_CHAT_OFICIAL = 'abierta', 'cerrada', 'sin_chat_oficial'
ESTADOS_DE_LA_VENTANA = [(ABIERTA, 'Abierta'), (CERRADA, 'Cerrada'), (SIN_CHAT_OFICIAL, 'Sin chat oficial')]


def estado_de_la_ventana(canal, ultimo_mensaje_cliente, ahora):
    """``abierta`` · ``cerrada`` · ``sin_chat_oficial`` (la misma cuenta de ``ventana.ventana_24h``)."""
    if not canal or canal not in Q.CANALES_CON_VENTANA:
        return SIN_CHAT_OFICIAL
    return ABIERTA if Q.ventana_abierta(canal, ultimo_mensaje_cliente, ahora) else CERRADA


class ZaCasoVentanaFiltro(models.Model):
    _inherit = 'dcasa.za.caso'

    ventana_estado = fields.Selection(
        ESTADOS_DE_LA_VENTANA, 'Ventana de 24 horas', compute='_compute_ventana_estado',
        search='_search_ventana_estado',
        help='La ventana de 24 horas del WhatsApp oficial: abierta (lo último que escribió el cliente por ahí es de '
             'hace menos de 24 horas: contesta Juan o una vendedora y la Zona espera), cerrada (ya pasaron o nunca '
             'escribió: por el QR se le puede escribir, si ningún otro freno lo impide) o sin chat oficial.')

    @api.depends('conversacion_oficial_id.canal', 'conversacion_oficial_id.ultimo_mensaje_cliente')
    def _compute_ventana_estado(self):
        ahora = fields.Datetime.now()
        for caso in self:
            oficial = caso.sudo().conversacion_oficial_id
            caso.ventana_estado = estado_de_la_ventana(oficial.canal, oficial.ultimo_mensaje_cliente, ahora)

    @api.model
    def _search_ventana_estado(self, operator, value):
        """Los casos cuya ventana está en esos estados, en una sola consulta (no se calcula caso por caso)."""
        if operator not in ('=', '!=', 'in', 'not in'):
            raise ValueError(f'Operador no soportado para la ventana de 24 horas: {operator!r}')
        pedidos = {value} if isinstance(value, str) or value is False else set(value or ())
        pedidos &= {clave for clave, _nombre in ESTADOS_DE_LA_VENTANA}
        if operator in ('!=', 'not in'):
            pedidos = {clave for clave, _nombre in ESTADOS_DE_LA_VENTANA} - pedidos
        limite = fields.Datetime.now() - Q.VENTANA_24H
        canales = sorted(Q.CANALES_CON_VENTANA)
        # ``any!``: se lee sin las reglas de acceso de quien mira, como el campo calculado (que lee con sudo): la
        # ventana de un cliente es la misma para quien la mire.
        por_estado = {
            ABIERTA: Domain('conversacion_oficial_id', 'any!', [('canal', 'in', canales),
                                                                ('ultimo_mensaje_cliente', '>', limite)]),
            CERRADA: Domain('conversacion_oficial_id', 'any!', [
                ('canal', 'in', canales), '|', ('ultimo_mensaje_cliente', '=', False),
                ('ultimo_mensaje_cliente', '<=', limite)]),
            SIN_CHAT_OFICIAL: Domain('conversacion_oficial_id', '=', False)
            | Domain('conversacion_oficial_id', 'not any!', [('canal', 'in', canales)]),
        }
        return Domain.OR(por_estado[estado] for estado in sorted(pedidos)) if pedidos else Domain.FALSE
