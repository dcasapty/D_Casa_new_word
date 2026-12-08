"""Socios por puntos: quién tiene más puntos, cuánto ha ganado y usado, y cuándo compró por última vez.

Vista de solo lectura (SQL) con una fila por socio: toda ficha con código de socio, y también cualquier ficha con
asientos en el libro, para que el total de la columna «Puntos» sea siempre el pasivo del programa. El id de la fila es
el de la ficha (``res.partner``).

Nada se guarda: cada cifra sale del libro (``dcasa.movimiento``) y de las compras (``dcasa.compra``) al abrir la
pantalla. No es una columna de saldo: es la misma suma que ``dcasa_saldo``, hecha en SQL para poder ordenar y agrupar.

* **Puntos** = la suma de todo su libro (``dcasa_saldo``).
* **Usados en premios** = lo que tienen apartado o gastado sus premios: los asientos con canje (``canje_id``), con el
  signo cambiado. Un premio cancelado o vencido devuelve sus puntos con un asiento contrario que lleva el mismo canje,
  así que se resta solo.
* **Ganados** = todos los demás asientos: compras, invitados, cumpleaños, bienvenida y ajustes, ya restado lo que se le
  quitó (devoluciones, compras anuladas, ajustes negativos). Por eso puede bajar.

Como los dos grupos se reparten todos los asientos sin dejar ni repetir ninguno: **Puntos = Ganados − Usados en
premios**, siempre.

Solo Gerencia la ve: suma las compras de todas las vendedoras (cada vendedora ve solo las suyas).
"""
from odoo import fields, models, tools

from .dcasa_compra import TZ_PANAMA
from .res_partner import ESTADOS_SOCIO


def _fecha_panama(columna):
    """SQL: la fecha (sin hora) que era en La Chorrera en ese momento. Odoo guarda las horas en UTC."""
    return f"(({columna}) AT TIME ZONE 'UTC' AT TIME ZONE '{TZ_PANAMA.zone}')::date"


class DcasaSocioRanking(models.Model):
    _name = 'dcasa.socio.ranking'
    _description = 'Socios por puntos'
    _auto = False
    _order = 'saldo desc, id'
    _rec_name = 'partner_id'
    # Lo que esté pendiente de escribir en estas tablas se escribe antes de leer la vista.
    _depends = {
        'dcasa.movimiento': ['partner_id', 'puntos', 'canje_id'],
        'dcasa.compra': ['partner_id', 'registrada_en', 'anulada_en', 'vendedor_id'],
        'res.partner': ['dcasa_socio_codigo', 'dcasa_celular', 'dcasa_socio_estado', 'dcasa_pin_hash',
                        'dcasa_terminos_aceptados_en', 'dcasa_referido_por_id', 'active', 'create_date'],
    }

    partner_id = fields.Many2one('res.partner', string='Socio', readonly=True)
    codigo = fields.Char(string='Código', readonly=True)
    celular = fields.Char(string='Celular', readonly=True)
    saldo = fields.Integer(string='Puntos', readonly=True,
                           help='Los puntos que tiene hoy: la suma de su libro de puntos. Es lo ganado menos lo '
                                'usado en premios.')
    ganados = fields.Integer(string='Ganados', readonly=True,
                             help='Todo lo que ha sumado (compras, invitados, cumpleaños, bienvenida y ajustes), ya '
                                  'restado lo que se le quitó por devoluciones, compras anuladas o ajustes. No cuenta '
                                  'los premios.')
    canjeados = fields.Integer(string='Usados en premios', readonly=True,
                               help='Los puntos de los premios que pidió. Si un premio se canceló o venció, sus puntos '
                                    'volvieron y no cuentan aquí.')
    compras = fields.Integer(string='Compras', readonly=True,
                             help='Compras registradas en el programa, sin las anuladas.')
    ultima_compra = fields.Date(string='Última compra', readonly=True, help='Sin contar las compras anuladas.')
    vendedora_id = fields.Many2one('res.users', string='Vendedora', readonly=True,
                                   help='Quien le vendió su última compra (sin contar las anuladas).')
    cliente_desde = fields.Date(string='Cliente desde', readonly=True, help='Cuándo se creó su ficha.')
    reclamada = fields.Boolean(string='Cuenta reclamada', readonly=True,
                               help='Ya entró al programa con su celular y su PIN. Sin reclamar, sus puntos le '
                                    'esperan.')
    reclamo_en = fields.Date(string='Reclamó la cuenta el', readonly=True)
    estado = fields.Selection(ESTADOS_SOCIO, string='Estado en el programa', readonly=True)
    invitados = fields.Integer(string='Invitados', readonly=True,
                               help='Personas que llegaron invitadas por este socio.')
    active = fields.Boolean(string='Activa', readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(f"""
            CREATE OR REPLACE VIEW {self._table} AS (
                WITH libro AS (
                    SELECT partner_id,
                           SUM(puntos) AS saldo,
                           COALESCE(SUM(puntos) FILTER (WHERE canje_id IS NULL), 0) AS ganados,
                           COALESCE(-SUM(puntos) FILTER (WHERE canje_id IS NOT NULL), 0) AS canjeados
                      FROM dcasa_movimiento
                     GROUP BY partner_id
                ), compras AS (
                    SELECT partner_id, COUNT(*) AS compras, MAX(registrada_en) AS ultima
                      FROM dcasa_compra
                     WHERE anulada_en IS NULL
                     GROUP BY partner_id
                ), ultima AS (
                    SELECT DISTINCT ON (partner_id) partner_id, vendedor_id
                      FROM dcasa_compra
                     WHERE anulada_en IS NULL
                     ORDER BY partner_id, registrada_en DESC, id DESC
                ), invitados AS (
                    SELECT dcasa_referido_por_id AS partner_id, COUNT(*) AS invitados
                      FROM res_partner
                     WHERE dcasa_referido_por_id IS NOT NULL AND active
                     GROUP BY dcasa_referido_por_id
                )
                SELECT p.id AS id,
                       p.id AS partner_id,
                       p.dcasa_socio_codigo AS codigo,
                       p.dcasa_celular AS celular,
                       COALESCE(l.saldo, 0)::integer AS saldo,
                       COALESCE(l.ganados, 0)::integer AS ganados,
                       COALESCE(l.canjeados, 0)::integer AS canjeados,
                       COALESCE(c.compras, 0)::integer AS compras,
                       {_fecha_panama('c.ultima')} AS ultima_compra,
                       u.vendedor_id AS vendedora_id,
                       {_fecha_panama('p.create_date')} AS cliente_desde,
                       p.dcasa_pin_hash IS NOT NULL AS reclamada,
                       CASE WHEN p.dcasa_pin_hash IS NOT NULL
                            THEN {_fecha_panama('p.dcasa_terminos_aceptados_en')} END AS reclamo_en,
                       COALESCE(p.dcasa_socio_estado, 'activo') AS estado,
                       COALESCE(i.invitados, 0)::integer AS invitados,
                       p.active AS active
                  FROM res_partner p
                  LEFT JOIN libro l ON l.partner_id = p.id
                  LEFT JOIN compras c ON c.partner_id = p.id
                  LEFT JOIN ultima u ON u.partner_id = p.id
                  LEFT JOIN invitados i ON i.partner_id = p.id
                 WHERE p.dcasa_socio_codigo IS NOT NULL OR l.partner_id IS NOT NULL
            )""")

    def _accion_ver_ficha(self):
        """La ficha del socio (su contacto). La llama el botón «Ver ficha» de cada fila, por una acción de servidor
        que solo Gerencia puede correr; leer la fila exige además el permiso de la vista."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'res.partner',
            'res_id': self.partner_id.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'current',
        }
