"""Premios fáciles de poner y de canjear (pedido de la dueña, 2026-12-03).

«Para nosotros debe ser fácil e intuitivo configurar los productos canjeables… y que la gente canjee descuentos,
productos y otras cosas de forma intuitiva.» Aquí vive lo que comparten el tablero de Gerencia (Socios >
Configuración > Premios), el asistente «Nuevo premio», el catálogo del socio (/socios/premios), su ticket y Mi cuenta:

* cuántos puntos SUGERIR por un premio y cómo explicarlo («el cliente lo consigue con N puntos, que equivalen a $X de
  compras»), y el aviso cuando los puntos que pide valen menos de lo que el premio le cuesta a D'CASA;
* los niveles del catálogo («Hasta N pts»), que salen de los precios de los premios que hay;
* la meta del socio (el siguiente premio que todavía no alcanza), antes calculada en ``dcasa_mi_cuenta``;
* el ticket de un premio pedido y los movimientos agrupados por mes.

Reglas de siempre: ninguna cifra de puntos aquí (todo sale de ``puntos.json`` con ``reglas.py`` o de los propios
premios), el saldo es la suma del libro, y lo que el socio puede USAR lo dice ``_dcasa_saldo_canjeable`` (misiones.py).
"""
from collections import defaultdict

import pytz

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

from . import reglas as R
from .dcasa_compra import TZ_PANAMA

# Cómo se reparte el catálogo en pestañas. No son cifras del programa: es dibujo (cuántas pestañas caben en un
# celular y que ninguna quede con un solo precio si se puede evitar).
NIVELES_MAXIMOS = 4
PRECIOS_POR_NIVEL = 2
# Cuánto de la historia se enseña en «Movimientos».
MESES_A_LA_VISTA = 12
MOVIMIENTOS_A_LEER = 600
URL_CATALOGO = '/socios/premios'

DIAS = ('lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo')
MESES = ('enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre',
         'noviembre', 'diciembre')


# ---------------------------------------------------------------------------
# Puro: entra un número, sale un número (se prueba sin base de datos)
# ---------------------------------------------------------------------------

def niveles_de_precios(precios, maximo=NIVELES_MAXIMOS, por_nivel=PRECIOS_POR_NIVEL):
    """Los techos de las pestañas del catálogo («Hasta N pts»), de menor a mayor.

    Salen SOLO de los precios en puntos de los premios que hay: cada techo es el precio del premio más caro de su
    grupo, así que ninguna cifra es inventada. Los precios distintos se reparten en grupos parejos, a lo más
    ``maximo`` pestañas y, si se puede, con al menos ``por_nivel`` precios por pestaña. Sin premios, no hay niveles;
    con un solo premio, uno."""
    distintos = sorted({precio for precio in precios if precio and precio > 0})
    if not distintos:
        return []
    cuantos = max(1, min(maximo, -(-len(distintos) // por_nivel)))
    base, sobran = divmod(len(distintos), cuantos)
    techos, hasta = [], 0
    for numero in range(cuantos):
        hasta += base + (1 if numero < sobran else 0)
        techos.append(distintos[hasta - 1])
    return techos


def nombre_del_descuento(centavos):
    """«$15 de descuento» (o «$7.50 de descuento» si lleva centavos)."""
    enteros, resto = divmod(max(0, centavos), 100)
    return f'${enteros:,} de descuento' if not resto else f'${enteros:,}.{resto:02d} de descuento'


def en_panama(momento):
    """Un ``datetime`` de Odoo (UTC sin zona) en la hora de La Chorrera."""
    return pytz.utc.localize(momento).astimezone(TZ_PANAMA)


def fecha_del_ticket(momento):
    """«sábado 6 de diciembre, 1:21 p. m.» (hora de Panamá): hasta cuándo vale el código."""
    if not momento:
        return ''
    local = en_panama(momento)
    hora = local.hour % 12 or 12
    sufijo = 'a. m.' if local.hour < 12 else 'p. m.'
    return f'{DIAS[local.weekday()]} {local.day} de {MESES[local.month - 1]}, {hora}:{local.minute:02d} {sufijo}'


# ---------------------------------------------------------------------------
# El premio: lo que ve Gerencia en el tablero y lo que ve el socio en el catálogo
# ---------------------------------------------------------------------------

class DcasaPremio(models.Model):
    _inherit = 'dcasa.premio'

    explicacion = fields.Char(
        string='Cómo lo consigue el cliente', compute='_compute_ayudas',
        help='Cuántos puntos pide y cuánto hay que comprar para ganarlos (reglas de puntos.json).')
    aviso_costo = fields.Char(
        string='Ojo con el costo', compute='_compute_ayudas',
        help='Sale cuando los puntos que pide el premio valen menos de lo que le cuesta a D’CASA.')
    aviso_canje = fields.Char(
        string='Ojo: nadie puede pedirlo', compute='_compute_ayudas',
        help='Sale cuando el premio está armado de forma que ningún socio lo puede pedir.')
    quedan = fields.Char(string='Unidades', compute='_compute_quedan')
    puntos_sugeridos = fields.Integer(
        string='Puntos sugeridos', compute='_compute_ayudas',
        help='Lo que vale el premio, pasado a puntos con la regla del programa. Es solo una guía.')

    @api.constrains('valor', 'tipo', 'libre', 'para_vendedores')
    def _check_descuento_con_valor(self):
        """Un descuento dice cuánto descuenta. Con ``valor`` en 0 (lo que trae una ficha nueva) el canje queda en cero y
        ni el costo ni el aviso lo cuentan. Va aquí y no en un CHECK de SQL para no romper las bases que ya tienen
        premios viejos: solo se mira cuando se crea o se toca ese premio. El premio técnico del canje libre (su valor
        sale de cada canje) y los de vendedores (no se cobran en una venta) quedan fuera."""
        for premio in self:
            if premio.tipo == 'descuento' and not premio.libre and not premio.para_vendedores \
                    and premio.valor <= 0:
                raise ValidationError(self.env._(
                    'El premio «%s» es un descuento: escribe cuánto descuenta (el valor tiene que ser mayor que cero).',
                    premio.name))

    @api.depends('puntos', 'costo', 'valor', 'tipo', 'libre', 'para_vendedores')
    def _compute_ayudas(self):
        reglas = R.cargar_reglas()
        for premio in self:
            de_socios = not premio.libre and not premio.para_vendedores
            premio.explicacion = self._texto_explicacion(premio.puntos, reglas) if de_socios else False
            # Un descuento cuesta lo que descuenta: con el costo de la ficha en 0 (lo que trae por defecto) no avisaba
            # nunca, aunque los puntos valieran muchísimo menos que el descuento (revisión adversarial, 2026-12-04).
            premio.aviso_costo = self._texto_aviso_costo(
                premio.puntos, R.a_centavos(premio._costo_efectivo()), reglas) if de_socios else False
            premio.aviso_canje = self._texto_aviso_minimo(premio.tipo, premio.puntos, reglas) if de_socios else False
            premio.puntos_sugeridos = self._puntos_sugeridos(R.a_centavos(premio.valor), reglas) if de_socios else 0

    @api.depends('stock_limitado', 'stock')
    def _compute_quedan(self):
        for premio in self:
            if not premio.stock_limitado:
                premio.quedan = False
            elif premio.stock > 0:
                premio.quedan = self.env._('Quedan %s', premio.stock)
            else:
                premio.quedan = self.env._('Agotado: no se ofrece')

    # --- Las frases (las usan el tablero, la ficha y el asistente «Nuevo premio») ------------------

    @api.model
    def _puntos_sugeridos(self, centavos, reglas=None):
        """Los puntos que se sugieren por un premio que vale ``centavos`` (canje.puntosPorDolar de puntos.json).
        Sin esa cifra no se sugiere nada: 0."""
        try:
            return R.puntos_para_centavos(centavos, reglas or R.cargar_reglas())
        except R.FaltaConfigurar:
            return 0

    @api.model
    def _texto_explicacion(self, puntos, reglas=None):
        """«El cliente lo consigue con N puntos, que equivalen a $X de compras.»"""
        if not puntos or puntos <= 0:
            return False
        compras = R.compras_para_ganar(puntos, reglas or R.cargar_reglas())
        if compras is None:
            return self.env._('El cliente lo consigue con %s puntos.', R.como_puntos(puntos))
        return self.env._('El cliente lo consigue con %(puntos)s puntos, que equivalen a %(compras)s de compras.',
                          puntos=R.como_puntos(puntos), compras=R.como_dolares(compras))

    @api.model
    def _texto_aviso_costo(self, puntos, costo_centavos, reglas=None):
        """El aviso (no frena) cuando los puntos que pide el premio valen menos de lo que le cuesta a D'CASA."""
        if not puntos or puntos <= 0 or costo_centavos <= 0:
            return False
        try:
            valen = R.centavos_de_puntos(puntos, reglas or R.cargar_reglas())
        except R.FaltaConfigurar:
            return False
        if valen >= costo_centavos:
            return False
        return self.env._(
            'Ojo: %(puntos)s puntos valen %(valen)s al canjear y este premio le cuesta %(costo)s a D’CASA. Con cada '
            'uno que se entregue, D’CASA pone %(diferencia)s. Si es a propósito (una promoción), puedes seguir.',
            puntos=R.como_puntos(puntos), valen=R.como_dolares(valen), costo=R.como_dolares(costo_centavos),
            diferencia=R.como_dolares(costo_centavos - valen))

    @api.model
    def _texto_aviso_minimo(self, tipo, puntos, reglas=None):
        """Un descuento que pide menos del mínimo del programa (canje.saldoMinimoParaCanjear) no lo puede pedir
        nadie: ``dcasa.canje._pedir`` lo rechaza. Se avisa aquí para que no quede un premio muerto en el catálogo."""
        minimo = (reglas or R.cargar_reglas())['canje'].get('saldoMinimoParaCanjear')
        if tipo != 'descuento' or minimo is None or not puntos or puntos >= minimo:
            return False
        return self.env._('Un descuento tiene que pedir al menos %s puntos (el mínimo del programa para canjear): con '
                          'menos, nadie podría pedirlo.', R.como_puntos(minimo))

    # --- Acciones rápidas del tablero ---------------------------------------------------------------

    def action_duplicar(self):
        """Copia el premio, PAUSADO (el cliente no ve dos iguales mientras Gerencia lo ajusta), y abre la copia."""
        self.ensure_one()
        # «para_vendedores» no se copia solo (copy=False): la copia de uno de vendedores sigue siendo de vendedores.
        copia = self.copy({'name': self.env._('%s (copia)', self.name), 'active': False,
                           'para_vendedores': self.para_vendedores})
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Premio'),
            'res_model': 'dcasa.premio',
            'res_id': copia.id,
            'view_mode': 'form',
            'target': 'current',
        }

    # --- Lo que ve el socio -------------------------------------------------------------------------

    def _se_puede_pedir(self, reglas=None):
        """¿Algún socio podría pedir este premio? Un descuento por debajo del mínimo del programa, no."""
        self.ensure_one()
        return not self._texto_aviso_minimo(self.tipo, self.puntos, reglas)

    @api.model
    def _dcasa_meta(self, canjeable, premios=None):
        """La meta del socio con ``canjeable`` puntos para usar: ``{'siguiente': {...} | None, 'alcanza': nombre}``.

        ``siguiente`` es el premio más barato que todavía no alcanza (``premio``, ``puntos``, ``faltan`` y
        ``porcentaje`` de avance, 0 a 100); ``alcanza``, el mejor premio para el que ya le da (o '')."""
        if premios is None:
            reglas = R.cargar_reglas()
            premios = self._catalogo().filtered(lambda premio: premio._se_puede_pedir(reglas))
        premios = premios.sorted(lambda premio: (premio.puntos, premio.id))
        canjeable = max(0, canjeable)
        siguiente = premios.filtered(lambda premio: premio.puntos > canjeable)[:1]
        alcanza = premios.filtered(lambda premio: premio.puntos <= canjeable)[-1:]
        return {
            'siguiente': {
                'premio': siguiente.name,
                'puntos': siguiente.puntos,
                'faltan': siguiente.puntos - canjeable,
                'porcentaje': max(0, min(100, canjeable * 100 // siguiente.puntos)),
            } if siguiente else None,
            'alcanza': alcanza.name or '',
        }

    @api.model
    def _dcasa_catalogo_por_niveles(self, socio=None):
        """El catálogo del socio, ya repartido en pestañas («Hasta N pts»), con el estado de cada premio para ESE
        socio. Sin socio (visitante), ningún saldo: cada tarjeta invita a entrar.

        Estado de una tarjeta: ``'pedir'`` (le alcanza con lo que puede USAR hoy), ``'candado'`` (todavía no; trae
        ``faltan``), ``'pedido'`` (ya lo tiene pedido; trae su ``canje``) o ``'entrar'`` (visitante)."""
        reglas = R.cargar_reglas()
        premios = self._catalogo().filtered(lambda premio: premio._se_puede_pedir(reglas))
        ficha = socio.commercial_partner_id.sudo() if socio else self.env['res.partner']
        canjeable = ficha._dcasa_saldo_canjeable() if ficha else 0
        pedidos = {}
        if ficha:
            for canje in self.env['dcasa.canje'].sudo().search(
                    [('partner_id', '=', ficha.id), ('estado', '=', 'solicitado'), ('premio_id', 'in', premios.ids)]):
                pedidos.setdefault(canje.premio_id.id, canje)
        niveles, piso = [], 0
        for numero, techo in enumerate(niveles_de_precios(premios.mapped('puntos')), start=1):
            # Dentro de la pestaña manda el orden que Gerencia puso arrastrando en el tablero.
            del_nivel = premios.filtered(lambda premio, piso=piso, techo=techo: piso < premio.puntos <= techo) \
                .sorted(lambda premio: (premio.sequence, premio.puntos, premio.id))
            tarjetas = []
            for premio in del_nivel:
                if not ficha:
                    estado = 'entrar'
                elif premio.id in pedidos:
                    estado = 'pedido'
                elif canjeable >= premio.puntos:
                    estado = 'pedir'
                else:
                    estado = 'candado'
                tarjetas.append({
                    'premio': premio,
                    'estado': estado,
                    'faltan': R.faltan_para(canjeable, premio.puntos) if estado == 'candado' else 0,
                    'canje': pedidos.get(premio.id),
                })
            niveles.append({
                'techo': techo,
                'titulo': self.env._('Hasta %s pts', R.como_puntos(techo)),
                'ancla': f'nivel-{numero}',
                'tarjetas': tarjetas,
                'alcanza': sum(1 for tarjeta in tarjetas if tarjeta['estado'] in ('pedir', 'pedido')),
            })
            piso = techo
        return {
            'niveles': niveles,
            'premios': premios,
            'meta': self._dcasa_meta(canjeable, premios) if ficha else {'siguiente': None, 'alcanza': ''},
        }


# ---------------------------------------------------------------------------
# El ticket de un premio pedido
# ---------------------------------------------------------------------------

class DcasaCanje(models.Model):
    _inherit = 'dcasa.canje'

    @api.depends('codigo', 'premio_nombre')
    def _compute_display_name(self):
        """«M4T9XB · $10 de descuento»: el código solo no dice qué premio es (en «Cobrar premio» la vendedora elige
        entre los que el cliente tiene pedidos)."""
        for canje in self:
            canje.display_name = f'{canje.codigo} · {canje.premio_nombre}' if canje.premio_nombre else canje.codigo

    def _dcasa_ticket(self):
        """Lo que el socio ve de su premio pedido (en el ticket, en el catálogo y en Mi cuenta)."""
        self.ensure_one()
        canje = self.sudo()
        return {
            'codigo': canje.codigo,
            'url': f'/socios/canjes/{canje.codigo}',
            'premio': canje.premio_nombre,
            'puntos': canje.puntos,
            'producto': canje.premio_tipo == 'producto',
            'web': canje.origen == 'web',
            'estado': canje.estado,
            'pendiente': canje.estado == 'solicitado',
            'vence': fecha_del_ticket(canje.expira_en),
            'cerrado': fecha_del_ticket(canje.entregado_en or canje.cerrado_en),
            'foto': canje.premio_id.image_512 or False,
        }

    @api.model
    def _dcasa_pendiente_de(self, socio, premio):
        """El canje pendiente que ese socio ya tiene de ese premio (uno a lo más), o vacío."""
        return self.sudo().search([('partner_id', '=', socio.commercial_partner_id.id), ('premio_id', '=', premio.id),
                                   ('estado', '=', 'solicitado')], limit=1)


# ---------------------------------------------------------------------------
# Movimientos por mes (↑ Sumados / ↓ Canjeados)
# ---------------------------------------------------------------------------

class ResPartner(models.Model):
    _inherit = 'res.partner'

    def _dcasa_movimientos_por_mes(self, meses=MESES_A_LA_VISTA):
        """La actividad del socio agrupada por mes de Panamá, del más reciente al más viejo.

        Cada mes: ``anio``, ``mes``, ``actual`` (es el mes en curso), sus ``movimientos`` (``motivo``, ``dia``,
        ``puntos``) y tres sumas que salen del libro, sin guardar nada:

        * ``sumados``: lo que ganó (compras, invitados, misiones, cumpleaños, ajustes a favor);
        * ``canjeados``: lo que usó en premios pedidos ese mes, YA NETO de lo que se le devolvió (un premio cancelado
          o vencido devuelve sus puntos: no cuenta como canjeado ni como sumado);
        * ``descontados``: lo demás que bajó su saldo (una compra anulada, una devolución, un ajuste en contra)."""
        self.ensure_one()
        ficha = self.commercial_partner_id.sudo()
        Movimiento = self.env['dcasa.movimiento'].sudo()
        asientos = Movimiento.search([('partner_id', '=', ficha.id)], limit=MOVIMIENTOS_A_LEER)
        tipos = dict(Movimiento._fields['tipo'].selection)

        def del_canje(asiento):
            """La llave del canje al que pertenece un asiento (su pedido o su devolución), o None."""
            if asiento.canje_id:
                return 'canje', asiento.canje_id.id
            if asiento.tipo == 'canje':
                return 'asiento', asiento.id
            if asiento.reversa_id.tipo == 'canje':
                return 'asiento', asiento.reversa_id.id
            return None

        neto = defaultdict(int)
        for asiento in asientos:
            llave = del_canje(asiento)
            if llave:
                neto[llave] += asiento.puntos
        hoy = en_panama(fields.Datetime.now())
        grupos = {}
        for asiento in asientos:
            dia = en_panama(asiento.ocurrido_en).date()
            grupo = grupos.setdefault((dia.year, dia.month), {
                'anio': dia.year, 'mes': dia.month, 'actual': (dia.year, dia.month) == (hoy.year, hoy.month),
                'sumados': 0, 'canjeados': 0, 'descontados': 0, 'movimientos': [],
            })
            grupo['movimientos'].append({
                'motivo': asiento.motivo or tipos.get(asiento.tipo, ''),
                'dia': dia,
                'puntos': asiento.puntos,
            })
            llave = del_canje(asiento)
            if llave:
                if asiento.tipo == 'canje':
                    grupo['canjeados'] += max(0, -neto[llave])
            elif asiento.puntos > 0:
                grupo['sumados'] += asiento.puntos
            else:
                grupo['descontados'] -= asiento.puntos
        lista = list(grupos.values())
        if len(asientos) >= MOVIMIENTOS_A_LEER and len(lista) > 1:
            lista.pop()   # el mes más viejo pudo quedar a medias: no se enseñan sumas incompletas
        return lista[:meses]


# ---------------------------------------------------------------------------
# «Ofrecer como premio» desde la ficha del producto
# ---------------------------------------------------------------------------

def _accion_ofrecer(env, producto):
    """Abre el asistente «Nuevo premio» con ese producto ya elegido. Solo quien puede crear premios (Gerencia)."""
    if not env['dcasa.premio'].has_access('create'):
        raise AccessError(env._('Solo Gerencia arma los premios del programa Socios.'))
    return {
        'type': 'ir.actions.act_window',
        'name': env._('Nuevo premio'),
        'res_model': 'dcasa.premio.wizard',
        'view_mode': 'form',
        'target': 'new',
        'context': {'default_tipo': 'producto', 'default_paso': 'cual', 'default_product_id': producto.id},
    }


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    def action_dcasa_ofrecer_como_premio(self):
        self.ensure_one()
        return _accion_ofrecer(self.env, self.product_variant_id)


class ProductProduct(models.Model):
    _inherit = 'product.product'

    def action_dcasa_ofrecer_como_premio(self):
        self.ensure_one()
        return _accion_ofrecer(self.env, self)
