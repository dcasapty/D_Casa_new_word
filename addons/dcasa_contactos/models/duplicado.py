"""Posibles duplicados: lo que ya estaba repetido antes del candado, para limpiarlo con calma.

Vista de solo lectura (SQL) con una fila por cada celular, correo o RUC/cédula que comparten dos o más FICHAS
(contactos sin padre que no son usuario, empleado ni la empresa propia) y, desde el 2026-12-12, por cada **nombre
parecido** (las mismas palabras sin importar tildes, mayúsculas ni orden). Cada fila dice qué tan probable es:

* **Casi seguro:** comparten celular, correo o cédula Y además el nombre es el mismo.
* **Probable:** comparten celular, correo o cédula pero el nombre es otro (puede ser la misma persona con otro apodo, o
  dos de la familia con el mismo teléfono); o el mismo nombre y a una de las fichas le falta el celular.
* **Por revisar:** solo el mismo nombre, con celulares distintos (puede ser un homónimo).

Lo que Gerencia ya decidió («No son la misma persona», «Archivada como repetida», ver ``limpieza.py``) no sale otra vez
mientras las fichas del grupo sean las mismas (sea cual sea el dato que las junta). Desde la fila se abre el
asistente «Revisar y unir» (``revision.py``), que muestra qué se va
a unir antes de tocar nada; este listado NUNCA une ni borra nada por sí solo.
"""
from odoo import fields, models, tools
from odoo.exceptions import UserError

FICHA = """
    p.parent_id IS NULL
    AND NOT EXISTS (SELECT 1 FROM res_users u WHERE u.partner_id = p.id)
    AND NOT EXISTS (SELECT 1 FROM hr_employee e WHERE e.work_contact_id = p.id)
    AND NOT EXISTS (SELECT 1 FROM res_company c WHERE c.partner_id = p.id)
"""
# Un nombre muy común («María González») con más fichas que esto no es un repetido: es gente distinta.
MAXIMO_POR_NOMBRE = 5


class DcasaContactoDuplicado(models.Model):
    _name = 'dcasa.contacto.duplicado'
    _description = 'Posible duplicado de contacto'
    _auto = False
    _order = 'orden, tipo, cantidad desc, valor'
    _rec_name = 'valor'
    _depends = {'res.partner': ['name', 'parent_id', 'active', 'dcasa_celular', 'dcasa_telefono_llave',
                                'email_normalized', 'dcasa_vat_llave', 'dcasa_nombre_llave'],
                'dcasa.contacto.limpieza': ['decision', 'tipo', 'valor', 'ids_fichas']}
    # El id sale del dato (tipo + valor), no de la posición: una fila no cambia de id cuando otras se arreglan, así
    # un clic en «Revisar y unir» nunca cae en otra fila.

    tipo = fields.Selection([('celular', 'Celular'), ('correo', 'Correo'), ('ruc', 'RUC o cédula'),
                             ('nombre', 'Nombre parecido')], readonly=True)
    valor = fields.Char('Dato repetido', readonly=True)
    cantidad = fields.Integer('Fichas', readonly=True)
    nombres = fields.Char('Quiénes son', readonly=True)
    ids_fichas = fields.Char('Ids de las fichas', readonly=True)
    confianza = fields.Selection([('alta', 'Casi seguro'), ('media', 'Probable'), ('baja', 'Por revisar')],
                                 'Qué tan probable es', readonly=True)
    orden = fields.Integer(readonly=True)

    def init(self):
        tools.drop_view_if_exists(self.env.cr, self._table)
        self.env.cr.execute(f"""
            CREATE OR REPLACE VIEW {self._table} AS (
                WITH grupos AS (
                    SELECT tipo, valor, count(*) AS cantidad,
                           string_agg(nombre, ' · ' ORDER BY ficha) AS nombres,
                           string_agg(ficha::text, ',' ORDER BY ficha) AS ids_fichas,
                           CASE WHEN tipo = 'nombre' THEN
                                    CASE WHEN bool_or(sin_celular) THEN 'media' ELSE 'baja' END
                                WHEN count(DISTINCT nombre_llave) = 1 AND bool_and(nombre_llave IS NOT NULL) THEN 'alta'
                                ELSE 'media' END AS confianza
                    FROM (
                        SELECT DISTINCT 'celular' AS tipo, p.dcasa_telefono_llave AS valor, p.id AS ficha,
                               p.name AS nombre, p.dcasa_nombre_llave AS nombre_llave,
                               (p.dcasa_telefono_llave IS NULL AND p.dcasa_celular IS NULL) AS sin_celular
                          FROM res_partner p WHERE {FICHA} AND p.dcasa_telefono_llave IS NOT NULL
                        UNION
                        SELECT 'celular', 'pa:' || p.dcasa_celular, p.id, p.name, p.dcasa_nombre_llave,
                               (p.dcasa_telefono_llave IS NULL AND p.dcasa_celular IS NULL)
                          FROM res_partner p WHERE {FICHA} AND p.dcasa_celular IS NOT NULL
                        UNION
                        SELECT 'correo', p.email_normalized, p.id, p.name, p.dcasa_nombre_llave,
                               (p.dcasa_telefono_llave IS NULL AND p.dcasa_celular IS NULL)
                          FROM res_partner p WHERE {FICHA} AND p.email_normalized IS NOT NULL
                        UNION
                        SELECT 'ruc', p.dcasa_vat_llave, p.id, p.name, p.dcasa_nombre_llave,
                               (p.dcasa_telefono_llave IS NULL AND p.dcasa_celular IS NULL)
                          FROM res_partner p WHERE {FICHA} AND p.dcasa_vat_llave IS NOT NULL
                        UNION
                        SELECT 'nombre', p.dcasa_nombre_llave, p.id, p.name, p.dcasa_nombre_llave,
                               (p.dcasa_telefono_llave IS NULL AND p.dcasa_celular IS NULL)
                          FROM res_partner p WHERE {FICHA} AND p.active AND p.dcasa_nombre_llave IS NOT NULL
                    ) t
                    GROUP BY tipo, valor
                    HAVING count(*) > 1 AND (tipo <> 'nombre' OR count(*) <= {MAXIMO_POR_NOMBRE})
                )
                SELECT ('x' || substr(md5(g.tipo || '|' || g.valor), 1, 13))::bit(52)::bigint AS id,
                       g.tipo, g.valor, g.cantidad, g.nombres, g.ids_fichas, g.confianza,
                       CASE g.confianza WHEN 'alta' THEN 1 WHEN 'media' THEN 2 ELSE 3 END AS orden
                  FROM grupos g
                 WHERE NOT EXISTS (
                           SELECT 1 FROM dcasa_contacto_limpieza l
                            WHERE l.ids_fichas = g.ids_fichas AND l.decision IN ('no_es_repetido', 'archivada'))
                   AND (g.tipo <> 'nombre' OR NOT EXISTS (
                           SELECT 1 FROM grupos o WHERE o.tipo <> 'nombre' AND o.ids_fichas = g.ids_fichas))
            )""")

    def _fichas(self):
        self.ensure_one()
        self.env['res.partner'].flush_model(self._depends['res.partner'])
        if not self.exists():  # alguien ya arregló ese dato: la fila (su id sale del dato) desapareció
            raise UserError(self.env._('Ya no quedan dos fichas con ese dato: actualiza la lista.'))
        return self.env['res.partner'].browse([int(i) for i in (self.ids_fichas or '').split(',') if i]).exists()

    def action_ver(self):
        """Abre las fichas que comparten ese dato."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'res_model': 'res.partner', 'view_mode': 'list,form',
            'name': self.env._('Fichas con el mismo dato'),
            'domain': [('id', 'in', self._fichas().ids)], 'context': {'active_test': False},
        }

    def action_fusionar(self):
        """Abre «Revisar y unir»: muestra qué se va a unir ANTES de tocar nada (hasta 3 fichas a la vez, el tope de
        Odoo; con más, se preparan 3 y se repite para el resto)."""
        self.ensure_one()
        fichas = self._fichas()
        if len(fichas) < 2:
            raise UserError(self.env._('Ya no quedan dos fichas con ese dato: actualiza la lista.'))
        return self.env['dcasa.contacto.revision']._abrir(self.tipo, self.valor, fichas)
