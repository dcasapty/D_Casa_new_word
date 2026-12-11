"""Los ajustes de las entregas de los choferes: una sola ficha (Envíos › Ajustes de los choferes).

Trae dos:

* **Cuántos minutos puede estar un pedido disponible sin que ningún chofer lo tome** antes de avisar a Bodega
  (``dcasa.chofer.entrega._avisar_sin_tomar``). De fábrica son 20; **0 apaga el aviso**. Bodega sigue pudiendo despachar
  sin chofer: el aviso solo le avisa, no la obliga a nada.
* **Cuántos pedidos puede llevar un chofer a la vez** (``dcasa.chofer.entrega._exigir_cupo``). **0 = sin tope**, y es
  lo de fábrica: la dueña no ha dado una cifra, así que no hay otra.

Los cambian Gerencia y los administradores (nadie más tiene permiso de escribirlos) y cada cambio queda en el rastro
de la ficha.

No hay botones ni métodos públicos: la pantalla es un formulario común y el permiso lo da el ACL del modelo.
"""
from odoo import api, fields, models

from ..motor import reglas

AYUDA_MINUTOS = ('Si un pedido está disponible y ningún chofer lo toma en estos minutos, se le avisa UNA vez (por '
                 'oferta) a Bodega y a Gerencia (un mensaje en la salida de bodega). 0 apaga el aviso. Bodega '
                 'siempre puede despachar sin chofer.')
AYUDA_TOPE = ('Cuántos pedidos puede llevar un chofer a la vez (los que ha tomado y todavía no cierra). 0 = sin '
              'tope. Al llegar al tope, el chofer ve un mensaje claro y tiene que entregar o dejar uno para tomar '
              'otro. Si Gerencia o la Zona le asignan un pedido, no cuenta como «tomar»: se le puede asignar aunque '
              'ya esté en el tope.')


class DcasaChoferAjustes(models.Model):
    _name = 'dcasa.chofer.ajustes'
    _description = 'Ajustes de las entregas de los choferes (una sola ficha)'
    _inherit = ['mail.thread']

    name = fields.Char('Ajustes', default='Ajustes de los choferes', readonly=True)
    minutos_sin_tomar = fields.Integer(
        'Minutos antes de avisar a Bodega', required=True, tracking=True,
        default=reglas.MINUTOS_SIN_TOMAR_DE_FABRICA, help=AYUDA_MINUTOS)

    max_pedidos_a_la_vez = fields.Integer(
        'Pedidos que un chofer puede llevar a la vez', required=True, tracking=True,
        default=reglas.TOPE_PEDIDOS_DE_FABRICA, help=AYUDA_TOPE)

    _tope_valido = models.Constraint(
        f'CHECK(max_pedidos_a_la_vez >= 0 AND max_pedidos_a_la_vez <= {reglas.MAX_TOPE_PEDIDOS})',
        f'El tope va de 0 (sin tope) a {reglas.MAX_TOPE_PEDIDOS} pedidos.')
    _minutos_validos = models.Constraint(
        f'CHECK(minutos_sin_tomar >= 0 AND minutos_sin_tomar <= {reglas.MAX_MINUTOS_SIN_TOMAR})',
        'Los minutos van de 0 (aviso apagado) a 1440 (un día).')

    @api.model
    def _minutos_sin_tomar_vigentes(self):
        """Los minutos que valen hoy: los de la ficha o, si la ficha no está, los de fábrica (20). Con ``sudo``: lo
        lee el sistema, no quien llama."""
        ficha = self.sudo().search([], order='id', limit=1)
        return ficha.minutos_sin_tomar if ficha else reglas.MINUTOS_SIN_TOMAR_DE_FABRICA

    @api.model
    def _tope_pedidos_vigente(self):
        """El tope que vale hoy (0 = sin tope): el de la ficha o, si la ficha no está o trae algo que no sirve, sin
        tope. Con ``sudo``: lo lee el sistema, no quien llama."""
        ficha = self.sudo().search([], order='id', limit=1)
        tope = ficha.max_pedidos_a_la_vez if ficha else reglas.TOPE_PEDIDOS_DE_FABRICA
        return tope if reglas.tope_valido(tope) else reglas.TOPE_PEDIDOS_DE_FABRICA
