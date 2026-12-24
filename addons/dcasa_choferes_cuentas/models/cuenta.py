"""Cuenta por chofer: lo que se le debe y lo que se le ha pagado por los envíos que llevó (la dueña, 2026-12-11).

Vista de solo lectura (SQL) con **una fila por envío por pagar** (``dcasa.envio.por.pagar``: una por venta), unida al
viaje del chofer de la salida que le dio origen (``dcasa.chofer.entrega``). Nada se guarda ni se inventa: cada cifra
es el monto que ya tiene el envío por pagar, y el estado del pago es el que ya tiene (pagado o por pagar). Las sumas
de «Pagado» son, por eso, las mismas de las facturas y los pagos que hizo «Pagar al chofer».

Cada fila cae en una sola de tres situaciones, y los montos de las tres sumados dan el monto del envío:

* **Pagado**: ya se le pagó (con su factura y su pago). A quién se le pagó sale aparte («Se le pagó a»): si
  contabilidad escogió a un contacto distinto del que el chofer tiene ligado, la fila lo dice («Pagado a otro
  contacto»).
* **En camino o por decidir**: el viaje existe con un chofer, pero todavía no salió «Entregado» (va en camino, o salió
  «No estuvo en casa» o «Se devolvió»). Aquí no se afirma que se le deba: en un viaje fallido decide Gerencia, caso
  por caso.
* **Por pagar**: el viaje salió «Entregado», o no hay viaje de un chofer de la pantalla (Bodega despachó sin chofer, o
  es de antes de esa pantalla): se paga como siempre, escogiendo a quién. Estas últimas caen en «Sin chofer de la
  pantalla» para que el total cuadre con Envíos › Envíos por pagar.

La fecha del viaje es cuando el chofer lo marcó «Entregado» o, si todavía no, cuando Bodega lo despachó. Solo la ven
Gerencia y contabilidad (los mismos que pagan); el chofer y las vendedoras no.
"""
from odoo import fields, models, tools
from odoo.addons.dcasa_base import DCASA_TZ
from odoo.addons.dcasa_choferes.motor import reglas
from odoo.addons.dcasa_envios.models.por_pagar import ESTADOS

SITUACIONES = [
    ('pendiente', 'Por pagar'),
    ('por_decidir', 'En camino o por decidir'),
    ('pagado', 'Pagado'),
]

# Una fila por envío por pagar, con su viaje, su semana y en qué va. La usan «Cuenta por chofer» y el cierre semanal
# (``semana.py``): las dos leen lo mismo, y lo que el chofer ve en su Historial sale de aquí. Los dos ajustes (en qué
# día empieza la semana y si un viaje fallido se paga) son los de Envíos › Ajustes de los choferes.
SQL_BASE = f"""
    WITH aj AS (
        SELECT COALESCE((SELECT pago_semana_empieza FROM dcasa_chofer_ajustes ORDER BY id LIMIT 1), '0')::int
                   AS empieza,
               COALESCE((SELECT pago_fallido FROM dcasa_chofer_ajustes ORDER BY id LIMIT 1), FALSE) AS fallido
    ), base AS (
        SELECT pp.id AS id,
               pp.name AS name,
               pp.id AS envio_id,
               pp.orden_id AS orden_id,
               so.partner_id AS cliente_id,
               pp.company_id AS company_id,
               rc.currency_id AS currency_id,
               e.id AS entrega_id,
               e.chofer_id AS chofer_id,
               ch.name AS chofer_nombre,
               e.estado AS estado_entrega,
               CASE WHEN e.estado = 'entregada' AND e.cerrada_el IS NOT NULL THEN e.cerrada_el
                    ELSE pp.create_date END AS fecha,
               pp.estado AS estado,
               CASE WHEN pp.estado = 'pagado' THEN 'pagado'
                    WHEN e.chofer_id IS NOT NULL
                         AND (e.estado IN ('tomada', 'cancelada')
                              OR (e.estado IN ('no_estuvo', 'devuelta') AND NOT aj.fallido)) THEN 'por_decidir'
                    ELSE 'pendiente' END AS situacion,
               pp.chofer_id AS pagado_a_id,
               pp.pagado_el AS pagado_el,
               pp.pagado_por AS pagado_por_id,
               (pp.estado = 'pagado' AND ch.contacto_pago_id IS NOT NULL
                AND pp.chofer_id IS DISTINCT FROM ch.contacto_pago_id) AS pagado_a_otro,
               COALESCE(pp.monto, 0) AS monto,
               CASE WHEN e.estado = 'entregada' THEN 1 ELSE 0 END AS entregado,
               aj.empieza AS empieza
          FROM dcasa_envio_por_pagar pp
    CROSS JOIN aj
          JOIN sale_order so ON so.id = pp.orden_id
          JOIN res_company rc ON rc.id = pp.company_id
     LEFT JOIN dcasa_chofer_entrega e ON e.picking_id = pp.entrega_id
     LEFT JOIN dcasa_chofer ch ON ch.id = e.chofer_id
    ), filas AS (
        SELECT base.*,
               ((fecha AT TIME ZONE 'UTC' AT TIME ZONE '{DCASA_TZ}')::date
                - ((EXTRACT(ISODOW FROM (fecha AT TIME ZONE 'UTC' AT TIME ZONE '{DCASA_TZ}'))::int - 1 - empieza + 7)
                   % 7)) AS semana,
               CASE WHEN situacion = 'pendiente' THEN monto ELSE 0 END AS monto_pendiente,
               CASE WHEN situacion = 'por_decidir' THEN monto ELSE 0 END AS monto_por_decidir,
               CASE WHEN situacion = 'pagado' AND NOT pagado_a_otro THEN monto ELSE 0 END AS monto_pagado,
               CASE WHEN situacion = 'pagado' AND pagado_a_otro THEN monto ELSE 0 END AS monto_pagado_otro
          FROM base
    )
"""
DEPENDE_DE = {
    'dcasa.envio.por.pagar': ['name', 'orden_id', 'entrega_id', 'company_id', 'monto', 'estado', 'chofer_id',
                              'pagado_el', 'pagado_por'],
    'dcasa.chofer.entrega': ['picking_id', 'chofer_id', 'estado', 'cerrada_el'],
    'dcasa.chofer': ['name', 'contacto_pago_id'],
    'dcasa.chofer.ajustes': ['pago_semana_empieza', 'pago_fallido'],
    'sale.order': ['partner_id'],
    'res.company': ['currency_id'],
}


class DcasaChoferCuenta(models.Model):
    _name = 'dcasa.chofer.cuenta'
    _description = 'Cuenta por chofer'
    _auto = False
    _order = 'fecha desc, id desc'
    _rec_name = 'name'
    # Lo que esté pendiente de escribir en estas tablas se escribe antes de leer la vista.
    _depends = DEPENDE_DE

    name = fields.Char('Envío', readonly=True)
    envio_id = fields.Many2one('dcasa.envio.por.pagar', 'Envío por pagar', readonly=True)
    orden_id = fields.Many2one('sale.order', 'Pedido', readonly=True)
    cliente_id = fields.Many2one('res.partner', 'Cliente', readonly=True)
    company_id = fields.Many2one('res.company', 'Empresa', readonly=True)
    currency_id = fields.Many2one('res.currency', 'Moneda', readonly=True)
    entrega_id = fields.Many2one('dcasa.chofer.entrega', 'Viaje del chofer', readonly=True)
    chofer_id = fields.Many2one('dcasa.chofer', 'Chofer', readonly=True,
                                help='El chofer del viaje. Vacío: no hubo viaje de un chofer de la pantalla.')
    chofer_nombre = fields.Char('Nombre del chofer', readonly=True)
    estado_entrega = fields.Selection(reglas.ESTADOS, 'Cómo salió el viaje', readonly=True)
    fecha = fields.Datetime(
        'Fecha del viaje', readonly=True,
        help='Cuando el chofer lo marcó «Entregado» o, si todavía no, cuando Bodega despachó el pedido.')
    estado = fields.Selection(ESTADOS, 'Pago', readonly=True)
    situacion = fields.Selection(SITUACIONES, 'Situación', readonly=True)
    pagado_a_id = fields.Many2one('res.partner', 'Se le pagó a', readonly=True)
    pagado_el = fields.Datetime('Pagado el', readonly=True)
    pagado_por_id = fields.Many2one('res.users', 'Lo marcó pagado', readonly=True)
    semana = fields.Date('Semana del', readonly=True,
                         help='El día en que empieza la semana del viaje (de fábrica, lunes; Envíos › Ajustes de los '
                              'choferes).')
    pagado_a_otro = fields.Boolean(
        'Pagado a otro contacto', readonly=True,
        help='Se le pagó a un contacto distinto del que el chofer tiene ligado en su ficha.')
    monto = fields.Monetary('Monto del envío', readonly=True,
                            help='Lo que la factura de la venta llevó a los envíos por pagar, sin ITBMS.')
    monto_pendiente = fields.Monetary('Por pagarle', readonly=True)
    monto_por_decidir = fields.Monetary('En camino o por decidir', readonly=True)
    monto_pagado = fields.Monetary(
        'Ya pagado', readonly=True,
        help='Lo pagado al contacto del chofer (o, si no hubo chofer de la pantalla, a quien se pagó).')
    monto_pagado_otro = fields.Monetary(
        'Pagado a otro contacto', readonly=True,
        help='Se pagó, pero a un contacto distinto del que el chofer tiene ligado: no cuenta como pagado al chofer. '
             'Hay que revisarlo.')
    entregado = fields.Integer('Envíos entregados', readonly=True,
                               help='1 si el chofer marcó el viaje «Entregado»; 0 si no.')

    def _dcasa_exigir_que_se_puede_exportar(self, fields, es_la_lista):
        """Esta lista sí la baja a Excel quien trae el permiso de exportar (Gerencia), además de los administradores
        (pedido del dueño, 2026-12-23: el pago a los choferes «se podrá exportar»). La lista corta de
        ``dcasa_base/models/exportar.py`` no la nombra porque ese módulo no conoce este; las relaciones que se sigan
        desde aquí pasan por la regla de siempre."""
        if es_la_lista:
            return None
        return super()._dcasa_exigir_que_se_puede_exportar(fields, es_la_lista)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        columnas = ', '.join(['id'] + [nombre for nombre, campo in self._fields.items()
                                       if campo.store and nombre not in models.MAGIC_COLUMNS])
        self.env.cr.execute(f'CREATE OR REPLACE VIEW {self._table} AS ({SQL_BASE} SELECT {columnas} FROM filas)')
