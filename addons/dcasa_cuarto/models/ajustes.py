"""Sitio web › Previsualiza tu cuarto: el interruptor, los topes, el gasto y cómo va (Gerencia y administradores).

Una pantalla propia (como «Busca con una foto»): Gerencia no entra a los Ajustes de Odoo. Los valores viven en
``ir.config_parameter`` (``dcasa_cuarto.*``); al guardar, ``execute`` vuelve a comprobar el grupo en el servidor ANTES
del ``sudo()`` y avisa al borde para que las páginas guardadas (con o sin la opción del menú) se vuelvan a armar.
"""
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from .cuarto import (
    COSTO_POR_LLAMADA_DE_FABRICA,
    FABRICA,
    GRUPOS,
    MAX_RETENCION_HORAS,
    MAX_TOPE,
    MAX_TOPE_MES,
    MIN_COSTO_POR_LLAMADA,
    MODOS,
    NOMBRE,
    PARAM,
    PROVEEDORES,
    TOPE_MES_DE_FABRICA,
)


def _de(clave, metodo='_topes'):
    def leer(self):
        return getattr(self.env['dcasa.cuarto'], metodo)()[clave]
    return leer


class DcasaCuartoAjustes(models.TransientModel):
    _name = 'dcasa.cuarto.ajustes'
    _description = 'Previsualiza tu cuarto: ajustes'

    modo = fields.Selection(
        [('apagado', 'Apagado: no sale nada en la tienda'),
         ('admins', 'Solo administradores: para probar en privado (se entra por /previsualiza-tu-cuarto)'),
         ('publico', 'Público: la opción del menú y los botones de las camas')],
        'Estado', default=lambda self: self.env['dcasa.cuarto']._modo(), required=True)
    categoria_ids = fields.Many2many('product.public.category', string='Categorías habilitadas',
                                     default=lambda self: self.env['dcasa.cuarto']._categorias())
    proveedor = fields.Selection([(p, p.capitalize()) for p in PROVEEDORES], 'Proveedor de IA', required=True,
                                 default=lambda self: self.env['dcasa.cuarto']._proveedor())
    sin_cuenta = fields.Integer('Sin cuenta, por persona y por día', default=_de('sin_cuenta'))
    con_cuenta = fields.Integer('Con cuenta de «Mi cuenta», por persona y por día', default=_de('con_cuenta'))
    conexion = fields.Integer('Por conexión a internet y por día', default=_de('conexion'),
                              help='Varios teléfonos pueden salir por la misma conexión: por eso es más alto.')
    total_dia = fields.Integer('En total, por día', default=_de('total_dia'))
    tope_mes_usd = fields.Float('Tope de gasto de IA en el mes (USD)', digits=(12, 2),
                                default=lambda self: self.env['dcasa.cuarto']._tope_mes(),
                                help='Al llegar a este tope la función se apaga sola y se avisa por Telegram. '
                                     f'De fábrica: {TOPE_MES_DE_FABRICA:.0f} USD.')
    costo_por_llamada_usd = fields.Float('Costo de cada llamada a la IA (USD)', digits=(12, 4),
                                         default=lambda self: self.env['dcasa.cuarto']._costo_por_llamada(),
                                         help=f'Meta publica {COSTO_POR_LLAMADA_DE_FABRICA} USD por imagen '
                                              '(Muse Image). Se usa si el Worker no dice el costo real.')
    retencion_horas = fields.Integer('Horas que se guarda la foto',
                                     default=lambda self: self.env['dcasa.cuarto']._retencion_horas(),
                                     help='Pasado el plazo se borran la foto del cliente y el resultado. '
                                          f'De 1 a {MAX_RETENCION_HORAS}.')

    vistas_hoy = fields.Integer('Hoy', compute='_compute_uso')
    vistas_mes = fields.Integer('Este mes', compute='_compute_uso')
    se_mostraron = fields.Integer('Se mostraron', compute='_compute_uso')
    no_fieles = fields.Integer('No pasaron la revisión', compute='_compute_uso')
    rechazadas = fields.Integer('La foto no servía', compute='_compute_uso')
    fallas = fields.Integer('Fallaron', compute='_compute_uso')
    gasto_mes_usd = fields.Float('Gasto del mes (USD)', digits=(12, 2), compute='_compute_uso')
    clics_comprar = fields.Integer('Tocaron «Agregar al carrito»', compute='_compute_uso')
    clics_whatsapp = fields.Integer('Tocaron «Pedirla por WhatsApp»', compute='_compute_uso')
    por_producto = fields.Text('Productos más vistos', compute='_compute_uso')

    def _compute_uso(self):
        Uso = self.env['dcasa.cuarto.uso'].sudo()
        Cuarto = self.env['dcasa.cuarto']
        inicio_mes, hoy = Cuarto._inicio_del_mes(), Cuarto._inicio_del_dia()
        mes = [('fecha', '>=', inicio_mes)]
        cuantos = dict(Uso._read_group(mes, ['resultado'], ['__count']))
        filas = Uso._read_group(mes, [], ['costo_usd:sum', 'clics_comprar:sum', 'clics_whatsapp:sum'])
        gasto, comprar, whatsapp = filas[0] if filas else (0, 0, 0)
        productos = Uso._read_group(mes + [('producto_id', '!=', False)], ['producto_id'], ['__count'],
                                    order='__count desc', limit=5)
        texto = '\n'.join(f'{p.display_name}: {n}' for p, n in productos)
        vistas_hoy = Uso.search_count([('fecha', '>=', hoy)])
        for ajustes in self:
            ajustes.vistas_hoy = vistas_hoy
            ajustes.vistas_mes = sum(cuantos.values())
            ajustes.se_mostraron = cuantos.get('listo', 0)
            ajustes.no_fieles = cuantos.get('no_fiel', 0)
            ajustes.rechazadas = cuantos.get('rechazada', 0)
            ajustes.fallas = cuantos.get('falla', 0)
            ajustes.gasto_mes_usd = gasto or 0.0
            ajustes.clics_comprar = comprar or 0
            ajustes.clics_whatsapp = whatsapp or 0
            ajustes.por_producto = texto

    @api.model
    def _dcasa_exigir(self):
        if not any(self.env.user.has_group(grupo) for grupo in GRUPOS):
            raise AccessError(self.env._('Solo Gerencia y los administradores cambian «%s».', NOMBRE))

    def execute(self):
        """Botón «Guardar». Exige Gerencia o administrador en el servidor antes del ``sudo()``."""
        self._dcasa_exigir()
        self.ensure_one()
        if self.modo not in MODOS:
            raise UserError(self.env._('El estado no es válido.'))
        for nombre in FABRICA:
            if not 0 <= self[nombre] <= MAX_TOPE:
                raise UserError(self.env._('Cada tope va de 0 a %s (0 = nadie puede usarlo).', MAX_TOPE))
        if not 0 <= self.tope_mes_usd <= MAX_TOPE_MES:
            raise UserError(self.env._('El tope de gasto del mes va de 0 a %s USD (0 = no se gasta nada).',
                                       int(MAX_TOPE_MES)))
        if not MIN_COSTO_POR_LLAMADA <= self.costo_por_llamada_usd <= 10:
            raise UserError(self.env._('El costo de cada llamada va de %s a 10 USD (con 0, el tope del mes no frena).',
                                       MIN_COSTO_POR_LLAMADA))
        if not 1 <= self.retencion_horas <= MAX_RETENCION_HORAS:
            raise UserError(self.env._('Las horas que se guarda la foto van de 1 a %s.', MAX_RETENCION_HORAS))
        Cuarto = self.env['dcasa.cuarto']
        cambia_la_tienda = self.modo != Cuarto._modo() and 'publico' in (self.modo, Cuarto._modo())
        Parametro = self.env['ir.config_parameter'].sudo()
        valores = {'modo': self.modo, 'proveedor': self.proveedor, 'tope_mes_usd': round(self.tope_mes_usd, 2),
                   'costo_por_llamada_usd': round(self.costo_por_llamada_usd, 4),
                   'retencion_horas': self.retencion_horas,
                   'categorias': ','.join(str(i) for i in self.categoria_ids.ids),
                   **{nombre: self[nombre] for nombre in FABRICA}}
        for clave, valor in valores.items():
            Parametro.set_param(PARAM + clave, str(valor))
        if cambia_la_tienda and 'dcasa.tienda.pendiente' in self.env:
            self.env['dcasa.tienda.pendiente']._dcasa_marcar([0], NOMBRE.lower())
        return {'type': 'ir.actions.client', 'tag': 'reload'}

    def cancel(self):
        return self.env['ir.actions.act_window']._for_xml_id('dcasa_cuarto.action_dcasa_cuarto_ajustes')

    def action_marcar_camas(self):
        """Marca como aptas las camas publicadas de las categorías habilitadas (por el nombre: «cama»; no colchones ni
        camas para mascotas). Quien administra revisa y ajusta la casilla en cada producto."""
        self._dcasa_exigir()
        Plantilla = self.env['product.template'].sudo()
        categorias = self.categoria_ids or self.env['dcasa.cuarto']._categorias()
        candidatas = Plantilla.search([
            ('is_published', '=', True), ('dcasa_cuarto_apto', '=', False), ('name', 'ilike', 'cama'),
            ('public_categ_ids', 'child_of', categorias.ids)]).filtered(
            lambda p: not any(palabra in (p.name or '').lower() for palabra in ('colch', 'mascota', 'perro', 'gato')))
        candidatas.write({'dcasa_cuarto_apto': True})
        if candidatas and 'dcasa.tienda.pendiente' in self.env:
            self.env['dcasa.tienda.pendiente']._dcasa_marcar([0], NOMBRE.lower())
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'title': NOMBRE,
            'message': self.env._('Se marcaron %s camas. Revisa la casilla en cada producto.', len(candidatas)),
            'type': 'success', 'sticky': False}}

    def _compute_display_name(self):
        for ajustes in self:
            ajustes.display_name = NOMBRE

    @api.model
    def _hace_un_mes(self):
        return fields.Datetime.now() - timedelta(days=30)
