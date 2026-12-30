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
from odoo.exceptions import ValidationError

from ..motor import buscador

ALCANCES = [('lugar', 'Solo ese lugar'), ('corregimiento', 'Todo su corregimiento'),
            ('distrito', 'Todo su distrito'), ('provincia', 'Toda su provincia')]
# Los campos del lugar que dicen de qué zona es, por alcance.
CAMPOS = {'corregimiento': ('prov', 'dist', 'corr'), 'distrito': ('prov', 'dist'), 'provincia': ('prov',)}
PALABRAS_DE_ZONA = ('provincia', 'distrito', 'corregimiento')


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
    nota = fields.Char('Por qué', help='Solo para el equipo: el cliente no lo ve.')
    active = fields.Boolean('Activo', default=True)
    cuantos = fields.Integer('Lugares que cubre', compute='_compute_cuantos')

    @api.depends('lugar_id', 'alcance')
    def _compute_name(self):
        for regla in self:
            lugar = regla.lugar_id.sudo()
            regla.name = {
                'corregimiento': self.env._('Todo el corregimiento de %(corr)s (%(dist)s)', corr=lugar.corr or '',
                                            dist=lugar.dist or ''),
                'distrito': self.env._('Todo el distrito de %s', lugar.dist or ''),
                'provincia': self.env._('Toda la provincia de %s', lugar.prov or ''),
            }.get(regla.alcance) or (f'{lugar.name} ({lugar.dist})' if lugar else '')

    @api.depends('lugar_id', 'alcance')
    def _compute_cuantos(self):
        """Cuántos lugares de la tabla se quedan sin envío con esta regla: para ver a tiempo que se escogió de más."""
        for regla in self:
            lugar = regla.lugar_id.sudo()
            if not lugar or not regla.alcance:
                regla.cuantos = 0
            elif regla.alcance == 'lugar':
                regla.cuantos = 1
            else:
                regla.cuantos = lugar.search_count([(campo, '=', lugar[campo]) for campo in CAMPOS[regla.alcance]])

    @api.constrains('lugar_id', 'alcance', 'active')
    def _check_regla(self):
        for regla in self.filtered('active'):
            lugar = regla.lugar_id.sudo()
            if regla.alcance != 'lugar' and not all(lugar[campo] for campo in CAMPOS[regla.alcance]):
                raise ValidationError(self.env._(
                    '«%(lugar)s» no tiene escrito su %(zona)s en la tabla: escoge otro lugar de esa zona.',
                    lugar=lugar.name, zona=regla.alcance))
            otras = self.search([('alcance', '=', regla.alcance), ('id', '!=', regla.id)])
            if any(self._misma_zona(otra, regla) for otra in otras):
                raise ValidationError(self.env._('«%s» ya está en la lista.', regla.name))

    @staticmethod
    def _misma_zona(una, otra):
        if una.alcance == 'lugar':
            return una.lugar_id == otra.lugar_id
        a, b = una.lugar_id.sudo(), otra.lugar_id.sudo()
        return all(a[campo] == b[campo] for campo in CAMPOS[una.alcance])

    # --- La lista cambió: la tabla en memoria de cada proceso se vuelve a armar -------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        reglas = super().create(vals_list)
        self.env['dcasa.envio.lugar']._subir_version()
        return reglas

    def write(self, vals):
        resultado = super().write(vals)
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
        self.env['dcasa.envio.lugar'].flush_model(['prov', 'dist', 'corr'])
        self.env.cr.execute("""
            SELECT l.id, l.prov, l.dist, l.corr, r.alcance
              FROM dcasa_envio_no_vamos r JOIN dcasa_envio_lugar l ON l.id = r.lugar_id
             WHERE r.active""")
        return Vetos(self.env.cr.dictfetchall())

    @api.model
    def _zona_por_nombre(self, texto):
        """El nombre de la zona de la lista (provincia, distrito o corregimiento) que se llama exactamente como lo
        escribió el cliente («Chiriquí», «la provincia de Chiriquí»), o ``''``."""
        def palabras(valor):
            return [p for p in buscador.tokens(valor or '') if p not in PALABRAS_DE_ZONA]
        buscado = palabras(texto)
        if not buscado:
            return ''
        for regla in self.sudo().search([('alcance', '!=', 'lugar')]):
            nombre = regla.lugar_id[CAMPOS[regla.alcance][-1]]
            if palabras(nombre) == buscado:
                return nombre
        return ''
