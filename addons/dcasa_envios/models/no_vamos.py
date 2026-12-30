"""«A dónde no vamos»: los lugares y las zonas a donde la tienda no entrega (pedido de la persona dueña, 2026-12-30:
«una opción donde podamos poner las zonas a las cuales no vamos o lugares, para que Juan diga no, allá no vamos, lo
siento, pero con mucha educación»).

* La llena Gerencia (o un administrador) en Envíos › A dónde no vamos: escoge un lugar de la tabla y hasta dónde llega
  la regla (solo ese lugar, su corregimiento, su distrito o su provincia). Nada va escrito en el código.
* Un lugar marcado deja de tener precio en UN solo sitio (``dcasa.envio.lugar._como_motor`` y ``_indice`` le ponen el
  estado ``no_vamos``, que no está en ``motor.tarifa.ESTADOS_CON_PRECIO``): de ahí lo toman Juan, Andrés, la web, el
  enlace de ubicación, la Zona, la calculadora y los choferes. Los kilómetros y el estado del lugar no se cambian: al
  archivar la regla, todo vuelve como estaba.
* Lo que ya puso una persona en una cotización no se toca: es su decisión.
"""
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..motor import buscador
from ..motor.tarifa import NO_VAMOS

ALCANCES = [('lugar', 'Solo ese lugar'), ('corregimiento', 'Todo su corregimiento'),
            ('distrito', 'Todo su distrito'), ('provincia', 'Toda su provincia')]
# Los campos del lugar que dicen de qué zona es, por alcance.
CAMPOS = {'corregimiento': ('prov', 'dist', 'corr'), 'distrito': ('prov', 'dist'), 'provincia': ('prov',)}
PALABRAS_DE_ZONA = ('provincia', 'distrito', 'corregimiento', 'ciudad')


def _llave(fila, alcance):
    return tuple(buscador.sin_tildes(fila.get(campo) or '').strip() for campo in CAMPOS[alcance])


class Vetos:
    """Las reglas activas, ya leídas: ``cubre(fila)`` dice si el lugar (``id``, ``prov``, ``dist``, ``corr``) está en
    alguna."""

    def __init__(self, filas):
        self.lugares = {f['id'] for f in filas if f['alcance'] == 'lugar'}
        self.zonas = {alcance: {_llave(f, alcance) for f in filas if f['alcance'] == alcance} for alcance in CAMPOS}

    def __bool__(self):
        return bool(self.lugares or any(self.zonas.values()))

    def cubre(self, fila):
        return fila.get('id') in self.lugares or any(
            llaves and _llave(fila, alcance) in llaves for alcance, llaves in self.zonas.items())


class EnvioNoVamos(models.Model):
    _name = 'dcasa.envio.no.vamos'
    _description = 'A dónde no vamos'
    _order = 'id desc'

    lugar_id = fields.Many2one(
        'dcasa.envio.lugar', 'Lugar', required=True, ondelete='restrict', index=True,
        help='Un lugar de la tabla. Para una zona entera, escoge cualquier lugar de esa zona.')
    alcance = fields.Selection(ALCANCES, 'Hasta dónde', required=True, default='lugar')
    name = fields.Char('No vamos a', compute='_compute_name')
    # La zona, como estaba al escogerla: si después le corrigen el distrito a ese lugar, la regla no se muda.
    corr = fields.Char('Corregimiento', readonly=True)
    dist = fields.Char('Distrito', readonly=True)
    prov = fields.Char('Provincia', readonly=True)
    sin_efecto = fields.Boolean('El lugar ya no está en la tabla', compute='_compute_sin_efecto',
                                help='El lugar se archivó (por ejemplo, al cargar el archivo con otro nombre): '
                                     'esta regla ya no cubre nada. Escoge el lugar nuevo.')
    nota = fields.Char('Por qué', help='Solo para el equipo: el cliente no lo ve.')
    active = fields.Boolean('Activo', default=True)
    cuantos = fields.Integer('Lugares que cubre', compute='_compute_cuantos')

    def _fila(self):
        """La regla con la forma que lee ``Vetos``. Con el lugar recién escogido (sin guardar), la zona de ese lugar."""
        self.ensure_one()
        lugar = self.lugar_id.sudo()
        de = self if self.lugar_id == self._origin.lugar_id and self.prov else lugar
        return {'id': lugar._origin.id or lugar.id, 'alcance': self.alcance, 'prov': de.prov, 'dist': de.dist,
                'corr': de.corr}

    @api.depends('lugar_id', 'alcance', 'prov', 'dist', 'corr')
    def _compute_name(self):
        for regla in self:
            lugar, zona = regla.lugar_id.sudo(), regla._fila()
            regla.name = {
                'corregimiento': self.env._('Todo el corregimiento de %(corr)s (%(dist)s)', corr=zona['corr'] or '',
                                            dist=zona['dist'] or ''),
                'distrito': self.env._('Todo el distrito de %s', zona['dist'] or ''),
                'provincia': self.env._('Toda la provincia de %s', zona['prov'] or ''),
            }.get(regla.alcance) or (f'{lugar.name} ({lugar.dist})' if lugar else '')

    @api.depends('lugar_id', 'alcance', 'prov', 'dist', 'corr')
    def _compute_cuantos(self):
        """Cuántos lugares de la tabla se quedan sin envío con esta regla (con la misma cuenta que la aplica): para ver
        a tiempo que se escogió de más."""
        indice, ids = self.env['dcasa.envio.lugar'].sudo()._indice()
        for regla in self:
            if not regla.lugar_id or not regla.alcance:
                regla.cuantos = 0
                continue
            veto = Vetos([regla._fila()])
            regla.cuantos = sum(veto.cubre(dict(lugar, id=ids[n])) for n, lugar in enumerate(indice.lugares))

    @api.depends('lugar_id.active', 'alcance')
    def _compute_sin_efecto(self):
        for regla in self:
            regla.sin_efecto = bool(regla.alcance == 'lugar' and regla.lugar_id
                                    and not regla.lugar_id.sudo().active)

    @api.constrains('lugar_id', 'alcance', 'active')
    def _check_regla(self):
        for regla in self.filtered('active'):
            fila = regla._fila()
            if regla.alcance != 'lugar' and not all((fila[campo] or '').strip() for campo in CAMPOS[regla.alcance]):
                raise ValidationError(self.env._(
                    '«%(lugar)s» no tiene escrito su %(zona)s en la tabla: escoge otro lugar de esa zona.',
                    lugar=regla.lugar_id.sudo().name, zona=regla.alcance))
            otras = self.search([('alcance', '=', regla.alcance), ('id', '!=', regla.id)])
            if any(self._misma_zona(otra._fila(), fila) for otra in otras):
                raise ValidationError(self.env._('«%s» ya está en la lista.', regla.name))

    @staticmethod
    def _misma_zona(una, otra):
        if una['alcance'] == 'lugar':
            return una['id'] == otra['id']
        return _llave(una, una['alcance']) == _llave(otra, otra['alcance'])

    def _con_su_zona(self, vals):
        """El lugar que se escoge pone la zona de la regla."""
        if 'lugar_id' not in vals:
            return vals
        lugar = self.env['dcasa.envio.lugar'].sudo().browse(vals['lugar_id'])
        return dict(vals, prov=lugar.prov, dist=lugar.dist, corr=lugar.corr)

    # --- La lista cambió: la tabla en memoria de cada proceso se vuelve a armar -------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        reglas = super().create([self._con_su_zona(vals) for vals in vals_list])
        self.env['dcasa.envio.lugar']._subir_version()
        return reglas

    def write(self, vals):
        resultado = super().write(self._con_su_zona(vals))
        self.env['dcasa.envio.lugar']._subir_version()
        return resultado

    def unlink(self):
        resultado = super().unlink()
        self.env['dcasa.envio.lugar']._subir_version()
        return resultado

    # --- Lo que lee el resto del sistema ----------------------------------------------------------------------------
    @api.model
    def _vetos(self):
        self.flush_model()
        self.env.cr.execute("""
            SELECT lugar_id AS id, prov, dist, corr, alcance FROM dcasa_envio_no_vamos WHERE active""")
        return Vetos(self.env.cr.dictfetchall())

    @api.model
    def _zona_por_nombre(self, texto):
        """El nombre de la zona (provincia, distrito o corregimiento) que el cliente escribió tal cual («Chiriquí», «la
        provincia de Chiriquí») si NO vamos a ningún lugar de ella; si no, ``''``. Con lugares a donde sí se va en una
        zona de ese nombre (se marcó el distrito de Colón, pero no la provincia), no es un no."""
        dichas = buscador.tokens(texto or '')
        buscado = [p for p in dichas if p not in PALABRAS_DE_ZONA]
        if not buscado or not self._vetos():
            return ''
        niveles = [n for n in CAMPOS if n in dichas] or list(CAMPOS)
        indice, _ids = self.env['dcasa.envio.lugar'].sudo()._indice()
        zonas = {}
        for lugar in indice.lugares:
            for nivel in niveles:
                nombre = lugar.get(CAMPOS[nivel][-1])
                if nombre:
                    zonas[nombre] = zonas.get(nombre, True) and lugar['estado'] == NO_VAMOS
        iguales = [n for n in zonas if [p for p in buscador.tokens(n) if p not in PALABRAS_DE_ZONA] == buscado]
        return iguales[0] if iguales and all(zonas[n] for n in iguales) else ''


class EnvioLugar(models.Model):
    _inherit = 'dcasa.envio.lugar'

    @api.ondelete(at_uninstall=False)
    def _unlink_si_no_esta_en_la_lista(self):
        reglas = self.env['dcasa.envio.no.vamos'].sudo().with_context(active_test=False).search(
            [('lugar_id', 'in', self.ids)], limit=1)
        if reglas:
            raise UserError(self.env._('«%s» está en Envíos › A dónde no vamos: quítalo primero de esa lista.',
                                       reglas.lugar_id.name))
