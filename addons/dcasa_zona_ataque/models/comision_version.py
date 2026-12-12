"""Las versiones de las cifras de la comisión de la Zona: lo que Gerencia pone en Ajustes, VACÍO de fábrica.

Mismo espíritu que ``dcasa.vend.reglas`` (programa de vendedores): cada cambio guardado es UNA FILA NUEVA con su
fecha-hora de vigencia; desde entonces, y solo desde entonces, se calcula con esas cifras. La fila no se edita ni se
borra (un error se corrige guardando otra versión) y lo ya acreditado NO se recalcula jamás: cada venta guarda la
versión con que se calculó. Sin ninguna versión no se calcula nada y nada falla.

Las cifras (todas opcionales; vacío o 0 = «todavía no»), decisión del dueño del 2026-12-12: la comisión de la Zona es
ADITIVA (la paga la empresa; no se le quita nada a la vendedora):

* ``comision_pct``: % de la venta (sin ITBMS, con el flete, ya con las devoluciones restadas) que la Zona CERRÓ por el
  chat;
* ``tienda_pct``: % de la venta en TIENDA de un cliente al que la Zona le escribió antes de pagar (se suma: no se le
  quita a la vendedora);
* ``bono_pct``: el bono por meta de la Zona, sin techo ni umbral (no tiene salario): % de lo que vende, desde el primer
  dólar;
* ``reparto_pct`` y ``dividir_entrega``: YA NO SE USAN (eran el reparto con la vendedora). Siguen en la tabla para no
  perder el historial; el cálculo no los lee y la pantalla no los muestra."""
import logging
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from . import comision_reglas as CR
from .ajustes import es_gerencia

_logger = logging.getLogger(__name__)

# Candado para que dos personas que guardan a la vez no saquen el mismo número de versión.
LLAVE_DE_NUMERACION = 731_900_377


class ZaComisionReglas(models.Model):
    _name = 'dcasa.za.comision.reglas'
    _description = 'Versión de las cifras de la comisión de la Zona de Ataque'
    _order = 'vigente_desde desc, numero desc'
    _rec_name = 'nombre'

    numero = fields.Integer('Versión', readonly=True, index=True)
    nombre = fields.Char(compute='_compute_nombre')
    vigente_desde = fields.Datetime(
        'Rige desde', index=True,
        help='Desde este momento, y solo desde entonces, se calcula con estas cifras. Vacío = desde que guardes. Lo ya '
             'acreditado no se recalcula jamás. No se puede poner una fecha que ya pasó.')
    rige_ahora = fields.Boolean('Rige ahora', compute='_compute_rige_ahora')
    autor = fields.Char('Quién lo guardó', readonly=True)
    motivo = fields.Char('Por qué lo cambias', help='Opcional: queda en el historial.')
    comision_pct = fields.Float(
        'Comisión de la venta que cierra la Zona por el chat (%)', digits=(6, 2),
        help='Sobre la venta sin ITBMS (con el flete y las devoluciones restadas) que la Zona cerró por el chat y cuyo '
             'pago se validó en la Zona. Vacío (0) = todavía no se calcula.')
    tienda_pct = fields.Float(
        '% para la Zona por ventas en tienda de clientes a quienes escribió (se suma; no se le quita a la vendedora)',
        digits=(6, 2),
        help='Sobre la venta sin ITBMS (con el flete y las devoluciones restadas) de un cliente al que la Zona le '
             'escribió ANTES de pagar y que pagó en la tienda. La paga la empresa: la comisión, el '
             'bono y los puntos de '
             'la vendedora que lo atendió no cambian. Vacío (0) = todavía no se calcula.')
    reparto_pct = fields.Float(
        'Ya no se usa: parte de la Zona al dividir (%)', digits=(6, 2),
        help='YA NO SE USA desde el 2026-12-12 (el dueño decidió que la comisión de la Zona se suma '
             'y no se le quita a la '
             'vendedora). Se conserva solo por el historial; el cálculo no lo lee.')
    bono_pct = fields.Float(
        'Bono por meta de la Zona (%)', digits=(6, 2),
        help='Sin techo ni umbral: la Zona no tiene salario. % de lo que vende, desde el primer dólar. Vacío (0) = '
             'sin bono.')
    dividir_entrega = fields.Boolean(
        'Ya no se usa: dividir lo que la Zona cierra y entrega una vendedora', default=True,
        help='YA NO SE USA desde el 2026-12-12. Se conserva solo por el historial; el cálculo no lo lee.')
    resumen = fields.Char('Qué rige', compute='_compute_resumen')

    # ------------------------------------------------------------------
    # Calculados
    # ------------------------------------------------------------------

    @api.depends('numero')
    def _compute_nombre(self):
        for version in self:
            version.nombre = self.env._('Versión %s', version.numero or '')

    def _compute_rige_ahora(self):
        vigente = self._vigentes()
        for version in self:
            version.rige_ahora = bool(vigente) and version.id == vigente.id

    @api.depends('comision_pct', 'tienda_pct', 'bono_pct')
    def _compute_resumen(self):
        for version in self:
            partes = []
            if version.comision_pct:
                partes.append(self.env._('chat %s %%', f'{version.comision_pct:g}'))
            if version.tienda_pct:
                partes.append(self.env._('tienda %s %%', f'{version.tienda_pct:g}'))
            if version.bono_pct:
                partes.append(self.env._('bono %s %%', f'{version.bono_pct:g}'))
            version.resumen = ', '.join(partes) or self.env._('sin cifras')

    # ------------------------------------------------------------------
    # El historial no se edita ni se borra
    # ------------------------------------------------------------------

    def write(self, vals):
        raise UserError(self.env._(
            'El historial de cifras no se edita: un cambio se hace guardando una versión nueva.'))

    def unlink(self):
        raise UserError(self.env._(
            'El historial de cifras no se borra: un error se corrige guardando una versión nueva.'))

    @api.model_create_multi
    def create(self, vals_list):
        """Solo Gerencia; numera la versión y cuida que las cifras solo rijan hacia adelante."""
        if not self.env.su and not es_gerencia(self.env.user):
            raise AccessError(self.env._('Solo Gerencia y los administradores cambian las cifras de la comisión de la '
                                         'Zona.'))
        ahora = fields.Datetime.now()
        self.env.cr.execute('SELECT pg_advisory_xact_lock(%s)', [LLAVE_DE_NUMERACION])
        self.env.cr.execute('SELECT COALESCE(MAX(numero), 0), MAX(vigente_desde) FROM dcasa_za_comision_reglas')
        ultimo_numero, ultima_vigencia = self.env.cr.fetchone()
        vals_list = [dict(vals) for vals in vals_list]
        for vals in vals_list:
            desde = fields.Datetime.to_datetime(vals.get('vigente_desde')) or ahora
            if desde < ahora - timedelta(minutes=1):
                raise UserError(self.env._(
                    'Un cambio solo rige hacia adelante: no se puede poner una fecha que ya pasó.'))
            if ultima_vigencia and desde < ultima_vigencia:
                raise UserError(self.env._(
                    'Ya hay un cambio programado para más adelante. No se puede guardar uno que empiece antes.'))
            ultimo_numero += 1
            vals.update(numero=ultimo_numero, vigente_desde=desde, autor=self.env.user.name)
            ultima_vigencia = desde
        return super().create(vals_list)

    @api.constrains('comision_pct', 'tienda_pct', 'bono_pct')
    def _check_porcentajes(self):
        for version in self:
            for campo in ('comision_pct', 'tienda_pct', 'bono_pct'):
                if not 0 <= version[campo] <= 100:
                    raise ValidationError(self.env._('Los porcentajes de la comisión van de 0 a 100.'))

    # ------------------------------------------------------------------
    # Lo que rige
    # ------------------------------------------------------------------

    @api.model
    def _vigentes(self, ahora=None):
        """La versión que rige en ``ahora`` (la última que ya empezó), o vacío si Gerencia no ha puesto ninguna."""
        ahora = ahora or fields.Datetime.now()
        return self.sudo().search([('vigente_desde', '<=', ahora)], order='vigente_desde desc, numero desc', limit=1)

    @api.model
    def _reglas_de(self, ahora=None):
        """``{numero, comision_pct, tienda_pct, bono_pct, vigente_desde, id, hay_cifras}`` de lo que rige (sin versión:
        ``numero`` 0 y todo vacío). NUNCA falla: ante cualquier problema, no hay cifras (nada se calcula; la venta
        sigue)."""
        try:
            version = self._vigentes(ahora)
        except Exception:   # noqa: BLE001 — una venta no se frena por no poder leer una cifra
            _logger.exception('Zona de Ataque: no se pudieron leer las cifras de la comisión.')
            version = self.browse()
        return {'numero': version.numero or 0, 'comision_pct': version.comision_pct or 0.0,
                'tienda_pct': version.tienda_pct or 0.0, 'bono_pct': version.bono_pct or 0.0,
                'vigente_desde': version.vigente_desde or False, 'id': version.id or False,
                'hay_cifras': CR.hay_cifras({'comision_pct': version.comision_pct, 'tienda_pct': version.tienda_pct,
                                             'bono_pct': version.bono_pct})}
