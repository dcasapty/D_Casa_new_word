"""Los grupos de contactos: separar a quien compró, a quien cotizó y a quien solo escribió (2026-12-12).

Pedido del dueño: «quitar repetidos, **separar** a quienes compraron, cotizaron o solo escribieron, e **invitar por
olas pequeñas** más adelante». Hoy NO se envía nada: esto solo ordena y cuenta (docs/CONTACTOS_LIMPIEZA.md).

Cada FICHA (contacto activo, sin padre, que no es usuario, empleado ni la empresa propia) cae en un solo grupo, por
este orden:

* **Compró:** tiene alguna factura de cliente pagada (la misma regla de «ya compró» del seguimiento).
* **Cotizó:** tiene una cotización o un pedido (de cualquier estado) o una factura sin pagar, y ninguna compra pagada.
* **Solo escribió:** tiene una conversación de Juan o de la Zona de Ataque, o una oportunidad del CRM, y nada de lo
  anterior.
* **Sin contacto real:** solo la ficha; nunca interactuó.

El grupo se guarda en la ficha (``dcasa_grupo_contacto``) y se pone al día por SQL, de una sola vez para todas las
fichas (no un bucle por contacto): un cron cada noche, el botón «Recalcular ahora» del tablero y siempre antes de
preparar una ola. Así la lista de Contactos filtra y agrupa sin cálculos, también con más de 10,000 fichas.

Aparte del grupo, la ficha es **Socio** (ya eligió su PIN: entró al programa) o **No socio**. Ojo: quien compra recibe
su código y sus puntos solo, sin hacer nada; mientras no elija su PIN todavía no es socio, y es a quien se invita.

Los campos son solo de Gerencia (``groups=``): las vendedoras no ven la herramienta.
"""
from odoo import api, fields, models
from odoo.exceptions import AccessError
from odoo.tools import SQL

GRUPO_GERENCIA = 'sales_team.group_sale_manager'
GRUPOS = [
    ('compro', 'Compró'),
    ('cotizo', 'Cotizó'),
    ('escribio', 'Solo escribió'),
    ('sin_contacto', 'Sin contacto real'),
]
GRUPOS_INVITABLES = ('compro', 'cotizo', 'escribio')  # el orden de una ola: primero los que compraron
PARAMETRO_CALCULADO_EN = 'dcasa_conversaciones.grupos_calculados_en'

# Una FICHA: sin padre, y no es un usuario, un empleado ni la empresa propia (la misma de «Posibles duplicados»).
FICHA = """
    p.parent_id IS NULL
    AND NOT EXISTS (SELECT 1 FROM res_users u WHERE u.partner_id = p.id)
    AND NOT EXISTS (SELECT 1 FROM hr_employee e WHERE e.work_contact_id = p.id)
    AND NOT EXISTS (SELECT 1 FROM res_company c WHERE c.partner_id = p.id)
"""


# «Hoy» es el día de Panamá, no el del servidor (UTC): de 7 p. m. a medianoche ya es mañana en UTC, y una factura de hoy
# sin pagar (vence hoy en la fecha de Panamá con que la hace Odoo) contaba como vencida (CI del 13 dic 2026, 04:03 UTC).
HOY_EN_PANAMA = "(CURRENT_TIMESTAMP AT TIME ZONE 'America/Panama')::date"


def exigir_gerencia(env, mensaje=None):
    if not env.su and not env.user.has_group(GRUPO_GERENCIA) and not env.user.has_group('base.group_system'):
        raise AccessError(mensaje or env._('Solo Gerencia ve los grupos de contactos y las olas de invitación.'))


def sql_elegible(alias='p', con_empresas=False, sin_deuda=True):
    """La condición SQL de quien SÍ puede entrar a una ola de invitación (o contarse como «disponible»).

    Nunca entra: quien pidió «No contactar», quien ya es socio (ya eligió su PIN) o está suspendido, quien ya está en
    una ola (no se repite a nadie), una ficha archivada o sin grupo, ni quien no tiene por dónde invitarlo (ni celular
    ni correo). Quien tiene código y puntos pero nunca eligió su PIN SÍ entra: es justo a quien se invita («Hazte
    socio»). Por defecto tampoco las empresas (el programa de Socios es de personas) ni quien debe una factura
    vencida; esas dos reglas se pueden soltar al preparar la ola."""
    condiciones = [
        f"{alias}.active",
        f"{alias}.dcasa_grupo_contacto IN ('compro', 'cotizo', 'escribio')",
        f"COALESCE({alias}.dcasa_no_contactar, false) = false",
        f"COALESCE({alias}.dcasa_pin_hash, '') = ''",
        f"COALESCE({alias}.dcasa_socio_estado, 'activo') = 'activo'",
        f"{alias}.dcasa_ola_invitacion IS NULL",
        f"({alias}.dcasa_telefono_llave IS NOT NULL OR {alias}.dcasa_celular IS NOT NULL "
        f"OR {alias}.email_normalized IS NOT NULL)",
    ]
    if not con_empresas:
        condiciones.append(f"COALESCE({alias}.is_company, false) = false")
    if sin_deuda:
        condiciones.append(
            f"NOT EXISTS (SELECT 1 FROM account_move d WHERE d.commercial_partner_id = {alias}.id "
            f"AND d.move_type = 'out_invoice' AND d.state = 'posted' AND d.payment_state IN ('not_paid', 'partial') "
            f"AND d.amount_residual > 0 AND d.invoice_date_due < {HOY_EN_PANAMA})")
    return ' AND '.join(condiciones)


class ResPartner(models.Model):
    _inherit = 'res.partner'

    dcasa_grupo_contacto = fields.Selection(
        GRUPOS, 'Grupo', readonly=True, copy=False, index='btree_not_null', groups=GRUPO_GERENCIA,
        help='Compró (alguna factura pagada), Cotizó (cotización o pedido sin compra pagada), Solo escribió '
             '(conversación u oportunidad, sin cotización ni compra) o Sin contacto real. Se pone al día cada noche y '
             'al preparar una ola, no al instante.')
    dcasa_ultima_actividad = fields.Datetime(
        'Última actividad', readonly=True, copy=False, groups=GRUPO_GERENCIA,
        help='La fecha de lo que lo puso en su grupo: su última compra pagada, su última cotización o su último '
             'mensaje. Ordena la ola: primero los más recientes de cada grupo.')
    dcasa_es_socio = fields.Boolean(
        'Es socio', compute='_compute_dcasa_es_socio', store=True, index=True,
        help='Ya entró al programa: eligió su PIN (celular + PIN). Quien tiene código y puntos pero nunca eligió su '
             'PIN todavía no es socio: es a quien se invita. A quien ya es socio no se le invita a serlo.')
    dcasa_ola_invitacion = fields.Many2one(
        'dcasa.invitacion.ola', 'Ola de invitación', readonly=True, copy=False, index='btree_not_null',
        ondelete='restrict', groups=GRUPO_GERENCIA,
        help='La ola en la que quedó marcado para invitarlo a hacerse socio. Marcar NO envía nada: enviar es otra '
             'decisión.')

    @api.depends('dcasa_pin_hash')
    def _compute_dcasa_es_socio(self):
        # El PIN (su huella) solo lo lee el administrador: se mira con sudo(), como ``dcasa_reclamada`` en Socios.
        for partner, tiene_pin in zip(self, self.sudo().mapped(lambda p: bool(p.dcasa_pin_hash)), strict=True):
            partner.dcasa_es_socio = tiene_pin

    # ------------------------------------------------------------------
    # Recalcular los grupos: SQL de una sola vez, no un bucle por contacto
    # ------------------------------------------------------------------

    @api.model
    def _dcasa_recalcular_grupos(self):
        """Pone al día el grupo y la última actividad de TODAS las fichas, y quita lo de las que ya no son ficha.

        Cuatro sentencias SQL (no una por contacto) y solo toca las filas cuyo valor cambió. Devuelve
        ``{'fichas': n, 'cambiadas': n}``. Es seguro correrlo cuantas veces haga falta."""
        exigir_gerencia(self.env)
        self.env.flush_all()
        cr = self.env.cr
        cr.execute(SQL("""
            WITH compras AS (
                SELECT m.commercial_partner_id AS pid, max(m.invoice_date)::timestamp AS ult
                  FROM account_move m
                 WHERE m.move_type = 'out_invoice' AND m.state = 'posted' AND m.payment_state IN ('paid', 'in_payment')
                 GROUP BY m.commercial_partner_id
            ), cotizaciones AS (
                SELECT pid, max(ult) AS ult FROM (
                    SELECT COALESCE(pp.commercial_partner_id, pp.id) AS pid, max(so.date_order) AS ult
                      FROM sale_order so JOIN res_partner pp ON pp.id = so.partner_id
                     GROUP BY COALESCE(pp.commercial_partner_id, pp.id)
                    UNION ALL
                    SELECT m.commercial_partner_id, max(COALESCE(m.invoice_date::timestamp, m.create_date))
                      FROM account_move m
                     WHERE m.move_type = 'out_invoice' AND m.state IN ('draft', 'posted')
                       AND m.payment_state NOT IN ('paid', 'in_payment')
                     GROUP BY m.commercial_partner_id
                ) t GROUP BY pid
            ), escritos AS (
                SELECT pid, max(ult) AS ult FROM (
                    SELECT COALESCE(pp.commercial_partner_id, pp.id) AS pid,
                           max(COALESCE(c.ultima_actividad, c.inicio, c.create_date)) AS ult
                      FROM dcasa_conversacion c JOIN res_partner pp ON pp.id = c.partner_id
                     GROUP BY COALESCE(pp.commercial_partner_id, pp.id)
                    UNION ALL
                    SELECT COALESCE(pp.commercial_partner_id, pp.id), max(l.create_date)
                      FROM crm_lead l JOIN res_partner pp ON pp.id = l.partner_id
                     GROUP BY COALESCE(pp.commercial_partner_id, pp.id)
                ) t GROUP BY pid
            ), nuevo AS (
                SELECT p.id,
                       CASE WHEN c.pid IS NOT NULL THEN 'compro' WHEN q.pid IS NOT NULL THEN 'cotizo'
                            WHEN e.pid IS NOT NULL THEN 'escribio' ELSE 'sin_contacto' END AS grupo,
                       CASE WHEN c.pid IS NOT NULL THEN c.ult WHEN q.pid IS NOT NULL THEN q.ult
                            WHEN e.pid IS NOT NULL THEN e.ult END AS ult
                  FROM res_partner p
                  LEFT JOIN compras c ON c.pid = p.id
                  LEFT JOIN cotizaciones q ON q.pid = p.id
                  LEFT JOIN escritos e ON e.pid = p.id
                 WHERE p.active AND %s
            )
            UPDATE res_partner p
               SET dcasa_grupo_contacto = n.grupo, dcasa_ultima_actividad = n.ult
              FROM nuevo n
             WHERE n.id = p.id
               AND (p.dcasa_grupo_contacto IS DISTINCT FROM n.grupo OR p.dcasa_ultima_actividad IS DISTINCT FROM n.ult)
        """, SQL(FICHA)))
        cambiadas = cr.rowcount
        # Lo que ya no es una ficha (archivada, convertida en usuario o empleado…) pierde su grupo.
        cr.execute(SQL("""
            UPDATE res_partner p SET dcasa_grupo_contacto = NULL, dcasa_ultima_actividad = NULL
             WHERE (p.dcasa_grupo_contacto IS NOT NULL OR p.dcasa_ultima_actividad IS NOT NULL)
               AND NOT (p.active AND %s)
        """, SQL(FICHA)))
        cambiadas += cr.rowcount
        # El PIN también llega por SQL (la fusión de contactos): se corrige aquí por si se quedó atrás.
        cr.execute("""
            UPDATE res_partner SET dcasa_es_socio = (COALESCE(dcasa_pin_hash, '') <> '')
             WHERE dcasa_es_socio IS DISTINCT FROM (COALESCE(dcasa_pin_hash, '') <> '')
        """)
        cr.execute(SQL('SELECT count(*) FROM res_partner p WHERE p.dcasa_grupo_contacto IS NOT NULL'))
        fichas = cr.fetchone()[0]
        ahora = fields.Datetime.to_string(fields.Datetime.now())
        self.env['ir.config_parameter'].sudo().set_param(PARAMETRO_CALCULADO_EN, ahora)
        self.invalidate_model(['dcasa_grupo_contacto', 'dcasa_ultima_actividad', 'dcasa_es_socio'])
        return {'fichas': fichas, 'cambiadas': cambiadas}

    @api.model
    def _cron_recalcular_grupos(self):
        """El cron de cada noche: pone al día los grupos de contactos (no envía nada)."""
        return self.sudo()._dcasa_recalcular_grupos()
