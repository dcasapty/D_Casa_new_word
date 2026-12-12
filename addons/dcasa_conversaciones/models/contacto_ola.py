"""Las olas de invitación a Socios: marcar, en tandas pequeñas, a quién se le invitará DESPUÉS (2026-12-12).

**Esto NO envía nada.** Una ola solo marca fichas (``dcasa_ola_invitacion``) y las cuenta. Enviar la invitación (por
cuál canal, con qué texto, cuándo) es otra decisión del dueño que todavía no se toma: ver docs/CONTACTOS_LIMPIEZA.md.
Quien algún día envíe tiene que volver a mirar «No contactar» y la baja del canal en el momento de enviar
(``_invitables``), no confiar en la marca.

* Tamaño: el que se escribe al preparar (de fábrica 50, un ajuste: ``dcasa_conversaciones.ola_tamano``; tope de
  seguridad 1000).
* Orden: primero los que compraron, luego los que cotizaron, luego los que solo escribieron; dentro de cada grupo,
  los más recientes primero.
* Nunca entra: «No contactar», quien ya es socio, quien ya está en otra ola (no se repite a nadie), una ficha
  archivada, una empresa (por defecto), quien debe una factura vencida (por defecto) ni quien no tiene celular ni
  correo.
* **Deshacer:** una ola preparada se deshace con su motivo; sus fichas quedan libres para otra ola. La ola no se
  borra: queda como «Deshecha».
"""
from odoo import api, fields, models
from odoo.exceptions import UserError

from .contacto_grupos import GRUPOS_INVITABLES, exigir_gerencia, sql_elegible

PARAMETRO_TAMANO = 'dcasa_conversaciones.ola_tamano'
TAMANO_DE_FABRICA = 50   # pequeño a propósito; es un ajuste, no una cifra del negocio
TAMANO_MAXIMO = 1000     # tope de seguridad: una ola «pequeña» nunca es toda la base


def tamano_por_defecto(env):
    """El tamaño de ola de siempre: el ajuste ``dcasa_conversaciones.ola_tamano`` o 50 si no hay o no sirve."""
    try:
        valor = int(env['ir.config_parameter'].sudo().get_param(PARAMETRO_TAMANO) or TAMANO_DE_FABRICA)
    except ValueError:
        return TAMANO_DE_FABRICA
    return valor if 1 <= valor <= TAMANO_MAXIMO else TAMANO_DE_FABRICA


class DcasaInvitacionOla(models.Model):
    _name = 'dcasa.invitacion.ola'
    _description = 'Ola de invitación a Socios'
    _order = 'numero desc'

    numero = fields.Integer('Número', required=True, readonly=True, copy=False, index=True)
    name = fields.Char('Ola', compute='_compute_name', store=True)
    estado = fields.Selection(
        [('preparada', 'Preparada (nada enviado)'), ('deshecha', 'Deshecha')], 'Estado', default='preparada',
        required=True, readonly=True)
    tamano = fields.Integer('Tamaño pedido', readonly=True)
    cantidad = fields.Integer('Fichas marcadas', readonly=True)
    cantidad_compro = fields.Integer('Compraron', readonly=True)
    cantidad_cotizo = fields.Integer('Cotizaron', readonly=True)
    cantidad_escribio = fields.Integer('Solo escribieron', readonly=True)
    con_empresas = fields.Boolean('Incluyó empresas', readonly=True)
    sin_deuda = fields.Boolean('Dejó fuera a quien debe', readonly=True)
    partner_ids = fields.One2many('res.partner', 'dcasa_ola_invitacion', 'Fichas de la ola', readonly=True)
    invitables = fields.Integer(
        'Siguen invitables hoy', compute='_compute_invitables',
        help='De las fichas marcadas, las que hoy no pidieron «No contactar» ni se hicieron socias.')
    nota = fields.Char('Nota')
    deshecha_por_id = fields.Many2one('res.users', 'Deshecha por', readonly=True)
    deshecha_en = fields.Datetime('Deshecha el', readonly=True)
    motivo_deshacer = fields.Char('Por qué se deshace')

    _numero_unico = models.Constraint('UNIQUE(numero)', 'Ya existe una ola con ese número.')

    @api.depends('numero')
    def _compute_name(self):
        for ola in self:
            ola.name = self.env._('Ola %s', ola.numero) if ola.numero else self.env._('Ola')

    def _compute_invitables(self):
        invitables = dict(self.env['res.partner'].sudo()._read_group(
            [('dcasa_ola_invitacion', 'in', self.ids), ('dcasa_no_contactar', '=', False),
             ('dcasa_es_socio', '=', False)], ['dcasa_ola_invitacion'], ['__count']))
        for ola in self:
            ola.invitables = invitables.get(ola, 0)

    def _invitables(self):
        """Las fichas de esta ola que hoy SÍ se pueden invitar: sin «No contactar» y sin ser socias. Quien envíe algún
        día parte de aquí (y mira además la baja de su canal), nunca de la marca sola."""
        self.ensure_one()
        return self.partner_ids.sudo().filtered(lambda p: not p.dcasa_no_contactar and not p.dcasa_es_socio)

    # El libro de olas: solo se editan la nota y el motivo de deshacer; nada se borra.
    def write(self, vals):
        if not self.env.su and set(vals) - {'nota', 'motivo_deshacer'}:
            raise UserError(self.env._(
                'Una ola no se edita: solo su nota. Para corregirla, se deshace y se prepara otra.'))
        return super().write(vals)

    def unlink(self):
        raise UserError(self.env._('Una ola no se borra: se deshace y queda como «Deshecha».'))

    def action_deshacer(self):
        """Deshace la ola: sus fichas quedan libres para otra. Pide el motivo. No hay nada enviado que recoger."""
        exigir_gerencia(self.env)
        for ola in self:
            if ola.estado != 'preparada':
                raise UserError(self.env._('%s ya está deshecha.', ola.name))
            motivo = (ola.motivo_deshacer or '').strip()
            if not motivo:
                raise UserError(self.env._('Escribe por qué deshaces %s: queda anotado.', ola.name))
            self.env.cr.execute('UPDATE res_partner SET dcasa_ola_invitacion = NULL WHERE dcasa_ola_invitacion = %s',
                                [ola.id])
            ola.sudo().write({'estado': 'deshecha', 'deshecha_por_id': self.env.uid,
                              'deshecha_en': fields.Datetime.now(), 'motivo_deshacer': motivo})
        self.env['res.partner'].invalidate_model(['dcasa_ola_invitacion'])
        self.invalidate_recordset(['partner_ids', 'invitables'])
        return True

    @api.model
    def _preparar(self, tamano, grupos, con_empresas, sin_deuda, nota=None):
        """Crea la ola y marca a quienes entran, en UNA sentencia SQL (con candado de filas: dos olas a la vez nunca
        marcan a la misma ficha). Si no hay a quién, no crea nada."""
        cr = self.env.cr
        self.env.flush_all()
        cr.execute('LOCK TABLE dcasa_invitacion_ola IN SHARE ROW EXCLUSIVE MODE')
        cr.execute('SELECT COALESCE(max(numero), 0) + 1 FROM dcasa_invitacion_ola')
        numero = cr.fetchone()[0]
        ola = self.create({'numero': numero, 'tamano': tamano, 'con_empresas': con_empresas, 'sin_deuda': sin_deuda,
                           'nota': nota or False})
        orden = "CASE p.dcasa_grupo_contacto WHEN 'compro' THEN 1 WHEN 'cotizo' THEN 2 ELSE 3 END"
        grupos_sql = ', '.join(f"'{grupo}'" for grupo in grupos if grupo in GRUPOS_INVITABLES)
        condicion = sql_elegible('p', con_empresas=con_empresas, sin_deuda=sin_deuda)
        cr.execute(f"""
            UPDATE res_partner SET dcasa_ola_invitacion = %s
             WHERE id IN (SELECT p.id FROM res_partner p
                           WHERE {condicion} AND p.dcasa_grupo_contacto IN ({grupos_sql})
                           ORDER BY {orden}, p.dcasa_ultima_actividad DESC NULLS LAST, p.id
                           LIMIT %s FOR UPDATE OF p SKIP LOCKED)
               AND dcasa_ola_invitacion IS NULL
            RETURNING dcasa_grupo_contacto
        """, [ola.id, tamano])  # noqa: S608
        marcados = [fila[0] for fila in cr.fetchall()]
        if not marcados:
            raise UserError(self.env._(
                'No hay a quién invitar con esas reglas: nadie cumple o ya están todos en una ola.'))
        ola.write({
            'cantidad': len(marcados), 'cantidad_compro': marcados.count('compro'),
            'cantidad_cotizo': marcados.count('cotizo'), 'cantidad_escribio': marcados.count('escribio'),
        })
        self.env['res.partner'].invalidate_model(['dcasa_ola_invitacion'])
        ola.invalidate_recordset(['partner_ids', 'invitables'])
        return ola


class DcasaInvitacionOlaAsistente(models.TransientModel):
    _name = 'dcasa.invitacion.ola.asistente'
    _description = 'Preparar una ola de invitación'

    tamano = fields.Integer('Cuántos', default=lambda self: tamano_por_defecto(self.env),
                            help=f'Cuántas fichas marcar en esta ola (de 1 a {TAMANO_MAXIMO}).')
    con_compro = fields.Boolean('Los que compraron', default=True)
    con_cotizo = fields.Boolean('Los que cotizaron', default=True)
    con_escribio = fields.Boolean('Los que solo escribieron', default=True)
    con_empresas = fields.Boolean('Incluir empresas', default=False,
                                  help='El programa de Socios es de personas: de fábrica las empresas no entran.')
    sin_deuda = fields.Boolean('Dejar fuera a quien debe una factura vencida', default=True)
    guardar_tamano = fields.Boolean('Usar este tamaño como el de siempre')
    nota = fields.Char('Nota para la ola', help='Para acordarte de qué ola es (p. ej. «primera prueba»).')
    entrarian = fields.Text('Lo que entraría hoy', compute='_compute_entrarian')

    def _grupos_elegidos(self):
        elegidos = {'compro': self.con_compro, 'cotizo': self.con_cotizo, 'escribio': self.con_escribio}
        return [grupo for grupo in GRUPOS_INVITABLES if elegidos[grupo]]

    def _contar_elegibles(self):
        """``{grupo: cuántas fichas pueden entrar hoy}`` con las reglas elegidas (los grupos como están guardados)."""
        self.ensure_one()
        condicion = sql_elegible('p', con_empresas=self.con_empresas, sin_deuda=self.sin_deuda)
        self.env.flush_all()
        self.env.cr.execute(
            f'SELECT p.dcasa_grupo_contacto, count(*) FROM res_partner p WHERE {condicion} '  # noqa: S608
            'GROUP BY p.dcasa_grupo_contacto')
        return dict(self.env.cr.fetchall())

    @api.depends('con_compro', 'con_cotizo', 'con_escribio', 'con_empresas', 'sin_deuda', 'tamano')
    def _compute_entrarian(self):
        etiquetas = {'compro': self.env._('compraron'), 'cotizo': self.env._('cotizaron'),
                     'escribio': self.env._('solo escribieron')}
        for asistente in self:
            if not self.env.user.has_group('sales_team.group_sale_manager') and not self.env.su:
                asistente.entrarian = False
                continue
            disponibles = asistente._contar_elegibles()
            restante = max(asistente.tamano, 0)
            partes = []
            for grupo in asistente._grupos_elegidos():
                toma = min(restante, disponibles.get(grupo, 0))
                restante -= toma
                partes.append(self.env._('%(n)s %(grupo)s (de %(hay)s disponibles)', n=toma, grupo=etiquetas[grupo],
                                         hay=disponibles.get(grupo, 0)))
            asistente.entrarian = (self.env._(
                'Con los grupos guardados hoy (se ponen al día al preparar), entrarían: %s.', ', '.join(partes))
                if partes else self.env._('Elige al menos un grupo.'))

    def action_preparar(self):
        """Marca la ola. Pone al día los grupos, escoge por el orden de siempre y marca; no envía nada."""
        self.ensure_one()
        exigir_gerencia(self.env)
        if not 1 <= self.tamano <= TAMANO_MAXIMO:
            raise UserError(self.env._('El tamaño de una ola va de 1 a %s.', TAMANO_MAXIMO))
        grupos = self._grupos_elegidos()
        if not grupos:
            raise UserError(self.env._('Elige al menos un grupo: los que compraron, cotizaron o solo escribieron.'))
        Partner = self.env['res.partner']
        Partner._dcasa_recalcular_grupos()
        ola = self.env['dcasa.invitacion.ola'].sudo()._preparar(
            self.tamano, grupos, self.con_empresas, self.sin_deuda, self.nota)
        if self.guardar_tamano:
            self.env['ir.config_parameter'].sudo().set_param(PARAMETRO_TAMANO, str(self.tamano))
        return {
            'type': 'ir.actions.act_window', 'name': ola.name, 'res_model': 'dcasa.invitacion.ola',
            'res_id': ola.id, 'view_mode': 'form', 'target': 'current',
        }
