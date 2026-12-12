"""Lo que la medición agrega al caso: el enlace con código, el inicio de la Zona y el gancho del cierre de la venta.

* ``codigo_enlace`` y ``za_enlace``: el enlace de la Zona a la tienda web (``/z/<código>``). El código se genera una
  vez, es único y no se adivina; una venta de la tienda web que llegue con un código que no existe NO se atribuye a
  nadie.
* ``create``: el primer caso de la historia fija «cuándo empezó la Zona» (``dcasa.za.ajustes.inicio_en``).
* ``_al_cerrarse_la_venta(orden)``: el gancho que define la pieza de CIERRE de la Zona; aquí se EXTIENDE (con
  ``super()`` si ya existe) para dejar anotado, en la orden, que se cerró por el chat. La atribución no depende de
  este gancho: nace cuando la factura queda pagada."""
import logging
import re
import secrets

from odoo import api, fields, models
from odoo.exceptions import UserError

_logger = logging.getLogger(__name__)

ALFABETO = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'   # sin 0/O ni 1/I: se lee bien por WhatsApp
PREFIJO = 'ZA'
LARGO = 7
CODIGO = re.compile(r'^ZA[A-HJ-NP-Z2-9]{7}$')


def codigo_normal(texto):
    """El código en su forma normal («za k7m3q9h» → «ZAK7M3Q9H»), o ``''`` si no tiene la forma de un código de la
    Zona."""
    limpio = re.sub(r'[\s\-_]', '', str(texto or '')).upper()
    return limpio if CODIGO.match(limpio) else ''


def codigo_nuevo():
    return PREFIJO + ''.join(secrets.choice(ALFABETO) for _ in range(LARGO))


class ZaCasoMedicion(models.Model):
    _inherit = 'dcasa.za.caso'

    codigo_enlace = fields.Char(
        'Código del enlace', readonly=True, copy=False, index='btree_not_null',
        help='El código del enlace de la Zona a la tienda web (/z/CÓDIGO). La venta que llega por ese enlace se '
             'atribuye a este cliente. Se crea la primera vez que se pide el enlace.')
    atribucion_ids = fields.One2many(
        'dcasa.za.atribucion', 'caso_id', 'Ventas atribuidas (medición)', readonly=True,
        groups='sales_team.group_sale_manager,base.group_system')

    _codigo_enlace_unico = models.Constraint('UNIQUE(codigo_enlace)', 'Ese código de enlace ya existe.')

    @api.model_create_multi
    def create(self, vals_list):
        casos = super().create(vals_list)
        try:
            with self.env.cr.savepoint():
                ajustes = self.env['dcasa.za.ajustes'].obtener()
                if not ajustes.inicio_en:
                    ajustes.sudo().write({'inicio_en': min(casos.mapped('pasado_en') or [fields.Datetime.now()])})
        except Exception:   # noqa: BLE001 — marcar el inicio nunca impide abrir un caso
            _logger.exception('Zona de Ataque: no se pudo marcar el inicio de la Zona.')
        return casos

    # ------------------------------------------------------------------
    # El enlace con código
    # ------------------------------------------------------------------

    @api.private
    def _codigo_de_enlace(self):
        """El código de este caso (lo crea la primera vez, sin repetir ninguno)."""
        self.ensure_one()
        caso = self.sudo()
        if caso.codigo_enlace:
            return caso.codigo_enlace
        for _intento in range(8):
            codigo = codigo_nuevo()
            if not self.sudo().search_count([('codigo_enlace', '=', codigo)], limit=1):
                caso.write({'codigo_enlace': codigo})
                return codigo
        raise UserError(self.env._('No se pudo crear el código del enlace. Intenta otra vez.'))

    @api.model
    def _por_codigo(self, texto):
        """El caso de ese código, o vacío si no existe (un código inventado no es de nadie)."""
        codigo = codigo_normal(texto)
        if not codigo:
            return self.browse()
        return self.sudo().search([('codigo_enlace', '=', codigo)], limit=1)

    @api.model
    def za_enlace(self, caso_id):
        """El enlace de la Zona a la tienda web para mandárselo a ese cliente: ``{codigo, ruta, url}``. La venta que
        llegue por ahí queda atribuida a este caso (si se paga dentro de los 30 días). Lo piden la persona de la Zona,
        un agente o Gerencia; solo de un caso de la cola."""
        self._za_quien()
        caso = self._za_caso_para(caso_id, abierto=False)
        codigo = caso._codigo_de_enlace()
        base = (self.env['ir.config_parameter'].sudo().get_param('web.base.url') or '').rstrip('/')
        ruta = f'/z/{codigo}'
        return {'caso_id': caso.id, 'codigo': codigo, 'ruta': ruta, 'url': f'{base}{ruta}' if base else ruta}

    # ------------------------------------------------------------------
    # El cierre de la venta (gancho de la pieza de CIERRE)
    # ------------------------------------------------------------------

    def _al_cerrarse_la_venta(self, orden):
        """Lo define la pieza de cierre (devuelve ``{'ya_estaba', 'cerrado', 'orden_id', 'entrega'}``); aquí solo se
        agrega que esa orden se cerró por el chat de la Zona, para la atribución. Si la venta ya se había devuelto
        antes (``ya_estaba``), no se hace nada. Sin la pieza de cierre no hay nada anterior que llamar."""
        anterior = getattr(super(), '_al_cerrarse_la_venta', None)
        resultado = anterior(orden) if anterior else None
        if isinstance(resultado, dict) and resultado.get('ya_estaba'):
            return resultado
        try:
            with self.env.cr.savepoint():
                orden.sudo()._za_escribir_medicion(dcasa_za_canal_de_compra='chat')
        except Exception:   # noqa: BLE001 — la medición nunca frena el cierre de una venta
            _logger.exception('Zona de Ataque: no se pudo marcar la venta cerrada por la Zona.')
        self._za_calcular_lo_que_esperaba_la_entrega()
        return resultado

    def _za_calcular_lo_que_esperaba_la_entrega(self):
        """Antes del 2026-12-12 la comisión de una venta cerrada por el chat esperaba a que el cierre diera la entrega
        para dividirse con la vendedora. Ya no hay división ni espera (la comisión de la Zona se suma): esto solo
        vuelve a intentar la que haya quedado «por calcular» porque algo falló al cobrar. Nunca frena el cierre."""
        try:
            with self.env.cr.savepoint():
                ventas = self.env['dcasa.za.atribucion'].sudo().search([
                    ('caso_id', '=', self.id), ('estado', '=', 'activa'), ('comision_estado', '=', 'pendiente')])
                ventas._calcular_comision_segura()
                if ventas:
                    ventas._pedir_el_aviso()
        except Exception:   # noqa: BLE001 — la medición nunca frena el cierre de una venta
            _logger.exception('Zona de Ataque: no se pudo calcular la comisión que esperaba la entrega.')
