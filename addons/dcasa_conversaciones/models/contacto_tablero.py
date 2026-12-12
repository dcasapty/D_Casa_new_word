"""El tablero de contactos: cuántas fichas hay en cada grupo, de solo lectura y solo para Gerencia (2026-12-12).

Una vista de SQL con una fila por grupo (más una de total). No muestra nombres, celulares ni correos: solo conteos.
Los números salen de lo guardado en cada ficha por «Recalcular ahora» o por el cron de la noche
(``contacto_grupos.py``); la columna «Calculado» dice cuándo fue.
"""
from odoo import fields, models, tools

from .contacto_grupos import PARAMETRO_CALCULADO_EN, exigir_gerencia, sql_elegible


class DcasaContactoTablero(models.Model):
    _name = 'dcasa.contacto.tablero'
    _description = 'Tablero de grupos de contactos'
    _auto = False
    _order = 'id'
    _rec_name = 'grupo'
    _depends = {'res.partner': ['active', 'dcasa_grupo_contacto', 'dcasa_es_socio', 'dcasa_no_contactar',
                                'dcasa_ola_invitacion', 'dcasa_telefono_llave', 'dcasa_celular', 'email_normalized',
                                'is_company', 'dcasa_socio_codigo', 'dcasa_pin_hash', 'dcasa_socio_estado']}

    grupo = fields.Selection(
        [('compro', 'Compró'), ('cotizo', 'Cotizó'), ('escribio', 'Solo escribió'),
         ('sin_contacto', 'Sin contacto real'), ('total', 'Todas las fichas')], 'Grupo', readonly=True)
    total = fields.Integer('Fichas', readonly=True)
    socios = fields.Integer('Ya son socios', readonly=True)
    no_socios = fields.Integer('No son socios', readonly=True)
    sin_reclamar = fields.Integer(
        'Con puntos sin reclamar', readonly=True,
        help='Tienen su código de socio y sus puntos, pero nunca eligieron su PIN: todavía no son socios.')
    no_contactar = fields.Integer('No contactar', readonly=True)
    con_celular = fields.Integer('Con celular', readonly=True)
    con_correo = fields.Integer('Con correo', readonly=True)
    invitados = fields.Integer('Ya en una ola', readonly=True)
    disponibles = fields.Integer(
        'Disponibles para invitar', readonly=True,
        help='Los que entrarían hoy a una ola con las reglas de fábrica: sin «No contactar», sin ser socios, sin estar '
             'ya en una ola, personas (no empresas), sin deuda vencida y con celular o correo.')
    calculado_en = fields.Char('Calculado', readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        elegible = sql_elegible('p')
        self.env.cr.execute(f"""
            CREATE OR REPLACE VIEW {self._table} AS (
                WITH marcas AS (
                    SELECT g.orden, g.grupo, p.id AS ficha,
                           COALESCE(p.dcasa_es_socio, false) AS socio,
                           (COALESCE(p.dcasa_es_socio, false) = false
                            AND COALESCE(p.dcasa_socio_codigo, '') <> '') AS sin_reclamar,
                           COALESCE(p.dcasa_no_contactar, false) AS no_contactar,
                           (p.dcasa_telefono_llave IS NOT NULL OR p.dcasa_celular IS NOT NULL) AS con_celular,
                           (p.email_normalized IS NOT NULL) AS con_correo,
                           (p.dcasa_ola_invitacion IS NOT NULL) AS invitado,
                           ({elegible}) AS elegible
                      FROM (VALUES (1, 'compro'), (2, 'cotizo'), (3, 'escribio'), (4, 'sin_contacto')) AS g(orden,
                      grupo)
                      LEFT JOIN res_partner p ON p.dcasa_grupo_contacto = g.grupo AND p.active
                )
                SELECT orden AS id, grupo, count(ficha) AS total,
                       count(ficha) FILTER (WHERE socio) AS socios,
                       count(ficha) FILTER (WHERE NOT socio) AS no_socios,
                       count(ficha) FILTER (WHERE sin_reclamar) AS sin_reclamar,
                       count(ficha) FILTER (WHERE no_contactar) AS no_contactar,
                       count(ficha) FILTER (WHERE con_celular) AS con_celular,
                       count(ficha) FILTER (WHERE con_correo) AS con_correo,
                       count(ficha) FILTER (WHERE invitado) AS invitados,
                       count(ficha) FILTER (WHERE elegible) AS disponibles,
                       (SELECT value FROM ir_config_parameter WHERE key = '{PARAMETRO_CALCULADO_EN}') AS calculado_en
                  FROM marcas GROUP BY orden, grupo
                UNION ALL
                SELECT 5, 'total', count(ficha), count(ficha) FILTER (WHERE socio),
                       count(ficha) FILTER (WHERE NOT socio), count(ficha) FILTER (WHERE sin_reclamar),
                       count(ficha) FILTER (WHERE no_contactar),
                       count(ficha) FILTER (WHERE con_celular), count(ficha) FILTER (WHERE con_correo),
                       count(ficha) FILTER (WHERE invitado), count(ficha) FILTER (WHERE elegible),
                       (SELECT value FROM ir_config_parameter WHERE key = '{PARAMETRO_CALCULADO_EN}')
                  FROM marcas
            )""")  # noqa: S608

    def action_recalcular(self):
        """«Recalcular ahora»: pone al día los grupos de todas las fichas y recarga el tablero. No envía nada."""
        exigir_gerencia(self.env)
        resultado = self.env['res.partner'].sudo()._dcasa_recalcular_grupos()
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {
                'type': 'success', 'sticky': False,
                'message': self.env._('Listo: %(fichas)s fichas puestas al día (%(cambiadas)s cambiaron de grupo).',
                                      fichas=resultado['fichas'], cambiadas=resultado['cambiadas']),
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }

    def action_ver_fichas(self):
        """Abre las fichas del grupo de la fila, en la lista de Contactos."""
        self.ensure_one()
        exigir_gerencia(self.env)
        dominio = [('dcasa_grupo_contacto', '=', self.grupo)] if self.grupo != 'total' else [
            ('dcasa_grupo_contacto', '!=', False)]
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Fichas: %s', dict(self._fields['grupo'].selection)[self.grupo]),
            'res_model': 'res.partner', 'view_mode': 'list,form', 'domain': dominio,
        }

