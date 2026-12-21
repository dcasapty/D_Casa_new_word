"""Varias cuentas, UNA persona de la Zona (decisión de la dueña, 2026-12-20: «todos los usuarios de Hillary son el
mismo»; «se adjudica todo el trabajo a ella»).

Una persona de la Zona puede trabajar con más de un usuario de Odoo: su cuenta personal, otra cuenta (p. ej. el login
``hillary-hark``) y los usuarios de sus agentes de IA (Stacy firma como Hillary). Para la Zona son la MISMA persona.

* **Cómo se dice:** ``res.users.dcasa_za_cuenta_de_id`` («Es una cuenta de…») apunta a la cuenta PRINCIPAL. Un solo
  nivel: la principal no apunta a nadie y nadie apunta a una cuenta que a su vez apunta a otra. Solo Gerencia o un
  administrador lo cambia (en Ajustes de la Zona › «Cuentas de cada persona», en la ficha del usuario o con la
  herramienta ``unir_cuentas_de_la_zona``). Nada se une solo: no se adivina por el nombre.
* **Qué cambia:** todo lo que los resultados muestran por persona se suma bajo la principal (``_za_principal``): las
  ventas atribuidas y el embudo, las cotizaciones, el esfuerzo (mensajes, horas, días) y la comisión (devengado,
  pagado, lo que se le debe). Un agente de IA unido a una persona cuenta como ella (no sale como fila aparte).
* **El libro no se reescribe:** los asientos viejos siguen con su usuario; solo se SUMAN bajo la principal. Lo nuevo
  (la comisión de una venta, un pago, un ajuste) se asienta a la principal. «Anotar pago» le paga a la principal y
  cubre la suma de todas sus cuentas.
"""
from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .ajustes import GRUPO_PERSONA, es_gerencia

CAMPO = 'dcasa_za_cuenta_de_id'


def puede_unir(usuario):
    """¿Puede decir qué cuentas son de quién? Gerencia, administración o quien administra usuarios."""
    return es_gerencia(usuario) or usuario.has_group('base.group_erp_manager')


class ResUsersPersonaUnica(models.Model):
    _inherit = 'res.users'

    dcasa_za_cuenta_de_id = fields.Many2one(
        'res.users', 'Es una cuenta de…', index='btree_not_null', ondelete='set null',
        domain="[('share', '=', False), ('id', '!=', id), ('dcasa_za_cuenta_de_id', '=', False)]",
        help='Zona de Ataque: esta cuenta (otra cuenta suya o su agente de IA) es de esa persona. Todo lo que se haga '
             'con ella (ventas, cotizaciones, esfuerzo y comisión) se le suma a esa persona en los resultados. Lo '
             'cambian Gerencia o un administrador.')
    dcasa_za_cuentas_ids = fields.One2many('res.users', CAMPO, 'Sus otras cuentas en la Zona', readonly=True,
                                           context={'active_test': False})

    @api.constrains(CAMPO)
    def _check_dcasa_za_cuenta_de(self):
        for usuario in self.sudo().with_context(active_test=False):
            principal = usuario.dcasa_za_cuenta_de_id
            if not principal:
                continue
            if principal == usuario:
                raise ValidationError(self.env._('Una cuenta no puede ser cuenta de sí misma.'))
            if principal.dcasa_za_cuenta_de_id:
                raise ValidationError(self.env._(
                    '%(principal)s ya es una cuenta de %(otra)s: une %(usuario)s directamente a %(otra)s.',
                    principal=principal.name, otra=principal.dcasa_za_cuenta_de_id.name, usuario=usuario.name))
            if usuario.dcasa_za_cuentas_ids:
                raise ValidationError(self.env._(
                    '%s es la cuenta principal de otras: no puede ser a la vez cuenta de alguien más.', usuario.name))
            if principal.share or usuario.share:
                raise ValidationError(self.env._('Solo se unen usuarios internos.'))

    def write(self, vals):
        if CAMPO in vals and not self.env.su and not puede_unir(self.env.user):
            raise AccessError(self.env._('Solo Gerencia o un administrador dice qué cuentas son de qué persona.'))
        return super().write(vals)

    @api.private
    def _za_principal(self):
        """La persona de verdad de esta cuenta: a quien apunta o ella misma (un usuario o vacío)."""
        if not self:
            return self
        self.ensure_one()
        usuario = self.sudo()
        return (usuario[CAMPO] or usuario).with_env(self.env)

    @api.private
    def _za_principales(self):
        """Las personas de verdad de estas cuentas, sin repetir."""
        return (self.sudo().mapped(CAMPO) | self.sudo().filtered(lambda u: not u[CAMPO])).with_env(self.env)

    @api.private
    def _za_con_sus_cuentas(self):
        """Estas cuentas, sus principales y TODAS las cuentas de esas principales (también las archivadas)."""
        principales = self._za_principales()
        if not principales:
            return self.browse()
        otras = self.sudo().with_context(active_test=False).search([(CAMPO, 'in', principales.ids)])
        return (principales | otras.with_env(self.env) | self)

    @api.private
    def _za_mapa_de_principales(self):
        """``{id de cuenta: principal}`` de estas cuentas (para agrupar sin buscar de a una)."""
        return {u.id: (u[CAMPO] or u).with_env(self.env) for u in self.sudo().with_context(active_test=False)}


class ZaComisionPersonaUnica(models.Model):
    _inherit = 'dcasa.za.comision.movimiento'

    @api.private
    @api.model
    def _asentar(self, usuario, tipo, centavos, autor='sistema', **extra):
        """Lo nuevo se asienta a la persona de verdad (la principal). Lo viejo no se toca."""
        return super()._asentar(usuario._za_principal() if usuario else usuario, tipo, centavos, autor, **extra)

    @api.private
    @api.model
    def _saldos_por_persona(self, personas, desde=None, hasta=None):
        """``{principal_id: {devengado, pagado, pendiente}}`` en CENTAVOS: lo de todas las cuentas de cada persona
        sumado bajo su principal. ``personas`` puede traer cuentas secundarias: cuentan como su principal."""
        principales = personas._za_principales()
        cuentas = principales._za_con_sus_cuentas()
        crudos = self._saldos(cuentas, desde, hasta)
        mapa = cuentas._za_mapa_de_principales()
        salida = {p.id: {'devengado': 0, 'pagado': 0, 'pendiente': 0} for p in principales}
        for cuenta_id, fila in crudos.items():
            principal = mapa.get(cuenta_id)
            if principal is None or principal.id not in salida:
                continue
            for clave in ('devengado', 'pagado', 'pendiente'):
                salida[principal.id][clave] += fila[clave]
        return salida


class ZaAtribucionPersonaUnica(models.Model):
    _inherit = 'dcasa.za.atribucion'

    def _persona_de(self, caso, quien=None):
        """Si el mensaje que cuenta lo escribió una cuenta unida a una persona (su otra cuenta o su agente de IA), la
        venta es de esa persona. Lo que salga, siempre a la principal."""
        if quien:
            principal = quien.sudo()[CAMPO]
            if principal and principal.active and principal.has_group(GRUPO_PERSONA):
                return principal
        persona = super()._persona_de(caso, quien)
        return persona._za_principal() if persona else persona


class ZaAjustesCuentas(models.Model):
    _inherit = 'dcasa.za.ajustes'

    cuentas_unidas_ids = fields.Many2many(
        'res.users', string='Cuentas de cada persona', compute='_compute_cuentas_unidas', readonly=False,
        help='Las cuentas (otra cuenta suya o su agente de IA) que son de una persona de la Zona: lo que hagan se le '
             'suma a esa persona en los resultados.')

    def _compute_cuentas_unidas(self):
        cuentas = self.env['res.users'].sudo().with_context(active_test=False).search(
            [(CAMPO, '!=', False)], order='name, id')
        for ajustes in self:
            ajustes.cuentas_unidas_ids = cuentas

    def write(self, vals):
        if 'cuentas_unidas_ids' in vals:
            vals = dict(vals)
            self._za_aplicar_cuentas(vals.pop('cuentas_unidas_ids') or [])
            if not vals:
                return True
        return super().write(vals)

    @api.private
    def _za_aplicar_cuentas(self, comandos):
        """La lista «Cuentas de cada persona» de los ajustes: solo cambia «Es una cuenta de…» (con sudo, tras exigir
        Gerencia o administración). Quitar una fila la desune; nada más de la ficha del usuario se toca."""
        if not self.env.su and not puede_unir(self.env.user):
            raise AccessError(self.env._('Solo Gerencia o un administrador dice qué cuentas son de qué persona.'))
        Users = self.env['res.users'].sudo().with_context(active_test=False)
        for comando in comandos:
            codigo = comando[0]
            if codigo == 1:
                valores = {k: v for k, v in (comando[2] or {}).items() if k == CAMPO}
                if valores:
                    Users.browse(comando[1]).write(valores)
            elif codigo in (2, 3):
                Users.browse(comando[1]).write({CAMPO: False})
            elif codigo == 6:
                quedan = set(comando[2] or [])
                Users.search([(CAMPO, '!=', False), ('id', 'not in', list(quedan))]).write({CAMPO: False})
            # 4 (agregar) no hace nada solo: la fila cuenta cuando se le pone «Es una cuenta de…».


class ZaCasoPersonaUnica(models.Model):
    _inherit = 'dcasa.za.caso'

    @api.private
    @api.model
    def _res_usuario(self, usuario):
        """Cómo sale una persona en los resultados: SIEMPRE la principal (sus otras cuentas y agentes son ella)."""
        persona = usuario._za_principal()
        return {'id': persona.id, 'nombre': persona.name}

    @api.private
    @api.model
    def _res_respondieron(self, casos):
        """«Respondió» del embudo (2026-12-20: contaba solo el QR, 3 de 761): los casos a los que la Zona ya les
        escribió (``contactado_en``: el primer mensaje por el QR o la primera plantilla oficial) y cuyo cliente
        escribió DESPUÉS por el chat del QR o por el chat del WhatsApp oficial del caso (``conversacion_oficial_id``),
        también contestando una plantilla. Lo que escribió antes del primer mensaje de la Zona no cuenta."""
        casos = casos.sudo().filtered('contactado_en')
        if not casos:
            return casos
        chats = casos.conversacion_id | casos.conversacion_oficial_id
        ultimo = {}
        if chats:
            ultimo = {conv.id: cuando for conv, cuando in self.env['dcasa.mensaje'].sudo()._read_group(
                [('conversacion_id', 'in', chats.ids), ('autor', '=', 'cliente'), ('direccion', '=', 'entrante'),
                 ('tipo', '=', 'mensaje')], ['conversacion_id'], ['ts:max'])}

        def respondio(caso):
            if caso.respondio_en:
                return True
            momentos = [ultimo.get(c.id) for c in (caso.conversacion_id, caso.conversacion_oficial_id) if c]
            return any(m and m > caso.contactado_en for m in momentos)

        return casos.filtered(respondio)
