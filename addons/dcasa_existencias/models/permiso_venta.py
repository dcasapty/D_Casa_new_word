"""Permiso de Gerencia para vender lo que no queda libre: «Ventas por permitir» (dueño, 2026-12-26 y 2027-01-02).

Desde el 2027-01-02 vale también para lo que está en cero sin que nadie lo tenga apartado.

El freno «Lo apartado no se vende» (``dcasa_catalogo/models/apartados.py``) se queda. Pero el inventario del sistema
todavía no coincide con la bodega: la cama sí está, el sistema dice que no queda libre y Caja no puede cobrar. Entonces:

1. A una persona del equipo (vendedora, Caja) que confirma un pedido o publica una factura suelta en el panel, el aviso
   le ofrece **«Pedir permiso a Gerencia»**. La venta queda esperando; ella no toca el inventario.
2. Gerencia contesta en el Inicio, en **«Ventas por permitir»** (solo aparece cuando hay algo esperando): producto,
   cuántas pide, quién vende, para qué pedido está apartado y desde cuándo. **«Sí, véndela»** o **«No»**. Sin motivo
   obligatorio. Con «Sí» la venta se confirma al momento; si además escribe cuántas hay de verdad en bodega, primero
   se corrigen las existencias (pasando por la bitácora de bodega) y luego sale la venta.
3. Si quien confirma es de Gerencia, no le pide permiso a nadie: le sale la misma ficha ahí mismo.
4. «Sí, y no me preguntes más por este producto hoy»: permiso por producto hasta el fin del día (hora de Panamá), para
   las ventas de personas del equipo en el panel.
5. Lo que se vendió con permiso y quedó sin cuadrar va a **«Productos por contar»** (``permiso_despacho.py``).

Quién NO: la tienda web, Juan, Brian, la Zona y cualquier agente de IA. No reciben permiso, no lo pueden pedir y el
permiso «por hoy» no les vale: para ellos el freno sigue igual de estricto. Un agente es un usuario agente
(``res.users._brian_es_agente``) o cualquier llamada que venga por Brian (``brian_canal`` en el contexto).

El permiso vale para ESE pedido y ESAS cantidades (``huella``): si el pedido cambia mientras espera, se cierra solo y
hay que pedirlo otra vez. Un solo permiso abierto por pedido (índice único) y la respuesta bloquea la fila: dos personas
no contestan lo mismo. Nada se edita ni se borra: lo escribe el sistema (quién pidió, quién permitió o negó, cuándo,
el motivo si lo hay, producto, cantidad y de quién era el apartado).
"""
import logging
import math
from datetime import timedelta

from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.exceptions import AccessError, RedirectWarning, UserError
from odoo.http import request
from odoo.tools import float_is_zero

_logger = logging.getLogger(__name__)

GERENCIA = ('dcasa_base.group_gerencia', 'base.group_system')
MAX_EN_INICIO = 20
# Dos indicadores que manda una pantalla del panel en el contexto. Ninguno da permiso de nada: ``OFRECE`` solo cambia
# la FORMA del aviso del freno (con botón, como al tocar «Confirmar»; lo manda «Pagos por validar» del Inicio) y
# ``SIN_RECARGA`` solo dice qué hacer al cerrar la ficha. Quien no los manda (WhatsApp, Juan, Brian, MCP) recibe el
# aviso de siempre, que es un ``UserError``.
OFRECE = 'dcasa_ofrece_permiso'
SIN_RECARGA = 'dcasa_permiso_sin_recarga'
ZONA_HORARIA = 'America/Panama'
ESTADOS = [
    ('esperando', 'Esperando a Gerencia'),
    ('permitido', 'Permitido'),
    ('negado', 'Gerencia dijo que no'),
    ('cambio', 'El pedido cambió (hay que pedirlo otra vez)'),
    ('cancelado', 'Ya no hizo falta'),
]
CANALES = [
    ('inicio', 'Desde el Inicio'),
    ('ficha', 'Desde la ficha'),
    ('por_hoy', 'Permiso del día para ese producto'),
]
MOTIVOS_CONTAR = [
    ('sin_libres', 'Se vendió sin unidades libres en el sistema'),
    ('recortado', 'Al entregar se le quitó a otro pedido que lo tenía apartado'),
    ('negativo', 'Las existencias quedaron en negativo'),
]
# Lo único que una persona de Gerencia escribe en la ficha, y solo mientras espera. Todo lo demás lo escribe el sistema.
EDITABLES = {'nota_gerencia', 'por_hoy', 'linea_ids'}
EDITABLES_LINEA = {'contado_escrito'}


def unidades(valor):
    return int(valor) if float(valor).is_integer() else round(valor, 2)


def hoy_en_panama(env):
    return fields.Datetime.context_timestamp(env['res.users'].with_context(tz=ZONA_HORARIA),
                                             fields.Datetime.now()).date()


def hace(env, cuando, ahora=None):
    """«hace 5 min», «hace 3 h», «hace 12 días»."""
    segundos = max(((ahora or fields.Datetime.now()) - cuando).total_seconds(), 0)
    if segundos < 3600:
        return env._('hace %s min', max(int(segundos // 60), 1))
    if segundos < 86400:
        return env._('hace %s h', int(segundos // 3600))
    dias = int(segundos // 86400)
    return env._('hace 1 día') if dias == 1 else env._('hace %s días', dias)


class DcasaPermisoVenta(models.Model):
    _name = 'dcasa.permiso.venta'
    _description = 'Venta por permitir (sin unidades libres, con permiso de Gerencia)'
    _order = 'id desc'
    _rec_name = 'referencia'

    order_id = fields.Many2one('sale.order', 'Pedido', readonly=True, index=True, ondelete='set null')
    move_id = fields.Many2one('account.move', 'Factura', readonly=True, index=True, ondelete='set null')
    referencia = fields.Char('Venta', required=True, readonly=True,
                             help='El número del pedido o de la factura, como estaba al pedir el permiso.')
    partner_id = fields.Many2one('res.partner', 'Cliente', readonly=True)
    vendedor_id = fields.Many2one('res.users', 'Quién vende', readonly=True)
    solicitante_id = fields.Many2one('res.users', 'Lo pidió', required=True, readonly=True, index=True)
    pedido_en = fields.Datetime('Lo pidió el', required=True, readonly=True, default=fields.Datetime.now)
    estado = fields.Selection(ESTADOS, default='esperando', required=True, readonly=True, index=True)
    canal = fields.Selection(CANALES, 'Cómo se contestó', readonly=True)
    decidio_id = fields.Many2one('res.users', 'Lo contestó', readonly=True)
    decidido_en = fields.Datetime('Lo contestó el', readonly=True)
    nota_gerencia = fields.Char('Nota de Gerencia', size=200,
                                help='Opcional. Le llega a quien pidió el permiso.')
    por_hoy = fields.Boolean('No preguntarme más por este producto hoy',
                             help='Con «Sí, véndela», las demás ventas de este producto que haga hoy el equipo en el '
                                  'panel salen sin volver a preguntarte. Vale hasta que termine el día.')
    huella = fields.Char(readonly=True, help='Los productos y cantidades del pedido cuando se pidió el permiso: si '
                                             'cambian, este permiso ya no sirve.')
    vendida_en = fields.Datetime('Se vendió el', readonly=True)
    linea_ids = fields.One2many('dcasa.permiso.venta.linea', 'permiso_id', 'Productos')
    resumen = fields.Text('Qué se pide', compute='_compute_resumen',
                          groups='dcasa_base.group_gerencia,base.group_system',
                          help='Lo que lee Gerencia en la ficha: producto, cuántas pide, cuántas quedan y para quién '
                               'está apartado, si lo está.')
    company_id = fields.Many2one('res.company', required=True, readonly=True, default=lambda self: self.env.company)

    _uno_abierto_por_pedido = models.UniqueIndex(
        "(order_id) WHERE estado = 'esperando' AND order_id IS NOT NULL",
        'Ese pedido ya tiene un permiso esperando la respuesta de Gerencia.')
    _uno_abierto_por_factura = models.UniqueIndex(
        "(move_id) WHERE estado = 'esperando' AND move_id IS NOT NULL",
        'Esa factura ya tiene un permiso esperando la respuesta de Gerencia.')

    @api.depends('linea_ids.producto_id', 'linea_ids.cantidad', 'linea_ids.apartado_para')
    def _compute_resumen(self):
        for permiso in self:
            bloques = []
            for linea in permiso.sudo().linea_ids:
                bloque = self.env._(
                    '%(producto)s\nPide %(pide)s. El sistema dice: %(existencias)s en bodega, %(libres)s libres.',
                    producto=linea.producto_id.display_name, pide=unidades(linea.cantidad),
                    existencias=unidades(linea.existencias), libres=unidades(linea.libres))
                if linea.apartado_para:
                    para = self.env._('Está apartado para:\n%s', linea.apartado_para)
                elif linea.apartadas > 0:
                    para = self.env._('Estaba apartado para otro pedido; ya no aparece.')
                else:
                    para = self.env._('Nadie lo tiene apartado: en el sistema no quedan suficientes.')
                bloques.append(f'{bloque}\n{para}')
            permiso.resumen = '\n\n'.join(bloques)

    # ------------------------------------------------------------------
    # Nada se edita ni se borra: lo escribe el sistema
    # ------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            raise AccessError(self.env._('Un permiso de venta se pide desde el pedido o la factura.'))
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su:
            if not self._puede_decidir():
                raise AccessError(self.env._('Solo Gerencia contesta una venta por permitir.'))
            if set(vals) - EDITABLES or any(permiso.estado != 'esperando' for permiso in self):
                raise UserError(self.env._('Una venta por permitir no se edita: queda como pasó.'))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _no_se_borra(self):
        raise UserError(self.env._('Una venta por permitir no se borra: queda como pasó.'))

    # ------------------------------------------------------------------
    # Quién
    # ------------------------------------------------------------------

    @api.model
    def _es_persona(self):
        """¿Quien llama es una persona del equipo trabajando en el panel? Ni la tienda web (usuario público o del
        portal), ni un agente de IA, ni Brian, ni el sistema (sudo, crones)."""
        usuario = self.env.user
        return not (self.env.su or self.env.context.get('brian_canal') or usuario._is_superuser() or usuario.share
                    or not usuario.active or usuario._brian_es_agente())

    @api.model
    def _puede_decidir(self):
        """Permitir o negar: una persona de Gerencia (o administrador). Nunca un agente, Brian ni el sistema."""
        usuario = self.env.user
        if self.env.context.get('brian_canal') or usuario._is_superuser() or usuario.share or not usuario.active:
            return False
        return any(usuario.has_group(grupo) for grupo in GERENCIA) and not usuario._brian_es_agente()

    @api.model
    def _exigir_gerencia(self):
        if not self._puede_decidir():
            raise AccessError(self.env._('Permitir o negar una venta sin unidades libres lo hace solo Gerencia.'))

    @api.model
    def _gerentes(self):
        grupo = self.env.ref('dcasa_base.group_gerencia')
        usuarios = self.env['res.users'].sudo().search([
            ('share', '=', False), ('active', '=', True), ('all_group_ids', 'in', grupo.ids)])
        return usuarios.filtered(lambda u: not u._is_superuser() and not u._brian_es_agente())

    # ------------------------------------------------------------------
    # Lo que se pide: productos, cantidades y de quién es el apartado
    # ------------------------------------------------------------------

    @api.model
    def _campo_de(self, objetivo):
        return 'order_id' if objetivo._name == 'sale.order' else 'move_id'

    def _objetivo(self):
        """El pedido o la factura de este permiso (vacío si ya no existe)."""
        self.ensure_one()
        return self.order_id or self.move_id

    @api.model
    def _en_borrador(self, objetivo):
        abiertos = ('draft', 'sent') if objetivo._name == 'sale.order' else ('draft',)
        return bool(objetivo) and objetivo.state in abiertos

    @api.model
    def _huella_de(self, objetivo):
        pedidas = objetivo._dcasa_pedidas_por_apartado()
        return '|'.join(f'{producto.id}:{cantidad:g}' for producto, cantidad in
                        sorted(pedidas.items(), key=lambda par: par[0].id))

    @api.model
    def _faltan_de(self, objetivo):
        return self.env['product.product']._dcasa_falta_por_apartado(objetivo._dcasa_pedidas_por_apartado())

    @api.model
    def _apartado_para(self, producto, sin=None):
        """Para qué pedidos está apartado ``producto``: ``[{orden, cliente, cantidad, desde}]``, lo más viejo primero.
        ``sin``: un pedido que no cuenta (el que se está vendiendo)."""
        lineas = self.env['stock.move.line'].sudo().search([
            ('product_id', '=', producto.id), ('location_id.usage', '=', 'internal'),
            ('state', 'in', ('assigned', 'partially_available')), ('quantity', '>', 0)])
        por_origen = {}
        for linea in lineas:
            movimiento = linea.move_id
            orden = movimiento.sale_line_id.order_id or linea.picking_id.sale_id
            if sin and orden == sin:
                continue
            clave = orden or linea.picking_id or movimiento
            fila = por_origen.setdefault(clave, {
                'orden': orden.name or linea.picking_id.name or movimiento.reference or '',
                'cliente': (orden.partner_id or linea.picking_id.partner_id).display_name or '',
                'cantidad': 0.0, 'desde': orden.date_order or movimiento.create_date})
            fila['cantidad'] += linea.product_uom_id._compute_quantity(linea.quantity, producto.uom_id)
        return sorted(por_origen.values(), key=lambda fila: fila['desde'])

    @api.model
    def _texto_apartado_para(self, filas):
        return '\n'.join(
            self.env._('%(orden)s · %(cliente)s · %(cantidad)s · apartado %(hace)s', orden=fila['orden'],
                       cliente=fila['cliente'], cantidad=unidades(fila['cantidad']),
                       hace=hace(self.env, fila['desde']))
            for fila in filas)

    @api.model
    def _valores_de_lineas(self, objetivo, faltan):
        orden = objetivo if objetivo._name == 'sale.order' else None
        cuentas = self.env['product.product'].browse([f[0].id for f in faltan])._dcasa_apartado_y_libre()
        return [{
            'producto_id': variante.id, 'cantidad': pedidas, 'libres': libres, 'apartadas': apartadas,
            'existencias': sum(cuentas[variante.id]),
            'apartado_para': self._texto_apartado_para(self._apartado_para(variante, sin=orden)),
        } for variante, pedidas, libres, apartadas in faltan]

    # ------------------------------------------------------------------
    # Pedir
    # ------------------------------------------------------------------

    @api.model
    def _dcasa_pedir(self, objetivo):
        """Deja la venta esperando a Gerencia y le avisa. Devuelve el permiso (el que ya esperaba, si no cambió nada).

        Corre como quien pide: comprueba que es una persona del equipo y que puede editar el pedido ANTES del sudo."""
        if not self._es_persona():
            raise AccessError(self.env._(
                'El permiso de Gerencia para vender lo pide una persona del equipo desde el panel.'))
        objetivo = objetivo.with_env(self.env)
        objetivo.ensure_one()
        objetivo.check_access('write')
        if not self._en_borrador(objetivo):
            raise UserError(self.env._('El permiso se pide para una venta que todavía no se confirma.'))
        faltan = self._faltan_de(objetivo)
        if not faltan:
            raise UserError(self.env._('Ya no hay nada que frene esta venta: confírmala como siempre.'))
        campo = self._campo_de(objetivo)
        huella = self._huella_de(objetivo)
        # El pedido bloqueado: dos personas que piden a la vez no dejan dos permisos abiertos.
        self.env.cr.execute(f'SELECT id FROM {objetivo._table} WHERE id = %s FOR UPDATE', [objetivo.id])  # pylint: disable=sql-injection
        abierto = self.sudo().search([(campo, '=', objetivo.id), ('estado', '=', 'esperando')], limit=1)
        if abierto and abierto.huella == huella:
            return abierto.with_env(self.env)
        abierto._cerrar('cambio')
        vendedor = (objetivo.user_id if objetivo._name == 'sale.order' else objetivo.invoice_user_id) or self.env.user
        permiso = self.sudo().create({
            campo: objetivo.id, 'referencia': self._referencia_de(objetivo),
            'partner_id': objetivo.partner_id.id, 'vendedor_id': vendedor.id, 'solicitante_id': self.env.uid,
            'huella': huella, 'company_id': objetivo.company_id.id,
            'linea_ids': [(0, 0, valores) for valores in self._valores_de_lineas(objetivo, faltan)],
        })
        objetivo.message_post(
            body=permiso._nota(self.env._('Se pidió permiso a Gerencia para vender sin unidades libres')),
            subtype_xmlid='mail.mt_note', author_id=self.env.user.partner_id.id)
        permiso = permiso.with_env(self.env)
        if not self._puede_decidir():
            permiso._avisar_a_gerencia()
        return permiso

    @api.model
    def _referencia_de(self, objetivo):
        if objetivo._name == 'sale.order':
            return objetivo.name
        nombre = objetivo.name if objetivo.name and objetivo.name != '/' else self.env._('Factura en borrador')
        return self.env._('%(factura)s de %(cliente)s', factura=nombre, cliente=objetivo.partner_id.display_name or '')

    def _texto_para_gerencia(self):
        self.ensure_one()
        renglones = [self.env._(
            '%(producto)s: pide %(pide)s, quedan %(libres)s libres (%(apartadas)s apartadas).',
            producto=linea.producto_id.display_name, pide=unidades(linea.cantidad), libres=unidades(linea.libres),
            apartadas=unidades(linea.apartadas)) for linea in self.sudo().linea_ids]
        return self.env._(
            'Venta por permitir · %(venta)s\nVende: %(quien)s\n%(renglones)s\n'
            'Contesta en el Inicio, en «Ventas por permitir»: «Sí, véndela» o «No».',
            venta=self.referencia, quien=self.vendedor_id.name or '', renglones='\n'.join(renglones))

    def _avisar_a_gerencia(self):
        """A la bandeja de cada persona de Gerencia y, si Brian tiene Telegram conectado, a sus chats vinculados (el
        mismo camino de las claves de descuento). Un aviso que falla nunca frena el pedido: el panel no depende de
        él."""
        self.ensure_one()
        texto = self._texto_para_gerencia()
        gerentes = self._gerentes() - self.solicitante_id
        objetivo = self._objetivo()
        try:
            with self.env.cr.savepoint():
                for gerente in gerentes:
                    objetivo._dcasa_avisar(gerente, texto.replace('\n', ' · '))
                Enlace = self.env['brian.telegram.enlace'].sudo()
                if Enlace._token():
                    for enlace in Enlace.search([('user_id', 'in', gerentes.ids), ('activo', '=', True)]):
                        if Enlace._enlace_vigente(enlace.chat_id):
                            Enlace._enviar(enlace.chat_id, texto)
        except Exception:  # noqa: BLE001 — un aviso nunca frena la venta
            _logger.exception('Ventas por permitir: no se pudo avisar a Gerencia (permiso %s).', self.id)

    def _avisar_a_quien_pidio(self, texto):
        self.ensure_one()
        solicitante = self.solicitante_id
        objetivo = self._objetivo()
        if not objetivo or solicitante == self.env.user:
            return
        try:
            with self.env.cr.savepoint():
                objetivo._dcasa_avisar(solicitante, texto)
        except Exception:  # noqa: BLE001 — un aviso nunca frena la venta
            _logger.exception('Ventas por permitir: no se pudo avisar a quien pidió (permiso %s).', self.id)

    def _nota(self, titulo):
        self.ensure_one()
        permiso = self.sudo()
        filas = [(self.env._('Pidió'), permiso.solicitante_id.name)]
        for linea in permiso.linea_ids:
            filas.append((linea.producto_id.display_name, self.env._(
                'pide %(pide)s, había %(libres)s libres (%(apartadas)s apartadas)', pide=unidades(linea.cantidad),
                libres=unidades(linea.libres), apartadas=unidades(linea.apartadas))))
            if linea.se_conto:
                filas.append((self.env._('Gerencia contó en bodega'), str(unidades(linea.contado))))
        if permiso.decidio_id:
            filas.append((self.env._('Contestó'), permiso.decidio_id.name))
        if permiso.nota_gerencia:
            filas.append((self.env._('Nota de Gerencia'), permiso.nota_gerencia))
        cuerpo = ''.join(f'<li>{escape(k)}: {escape(v or "")}</li>' for k, v in filas)
        return Markup(f'<p><strong>{escape(titulo)}</strong></p><ul>{cuerpo}</ul>')

    # ------------------------------------------------------------------
    # El freno: ¿esto ya está permitido?, y el aviso que ofrece pedir permiso
    # ------------------------------------------------------------------

    @api.model
    def _permitido_para(self, objetivo, faltan):
        """¿Gerencia permitió vender ``faltan`` en ``objetivo``? Un permiso de ESTE pedido recién dado (se da y se
        confirma en el mismo paso) o, para una persona del equipo, el permiso del día de cada producto."""
        campo = self._campo_de(objetivo)
        pedidas = {falta[0].id: falta[1] for falta in faltan}
        dado = self.sudo().search([(campo, '=', objetivo.id), ('estado', '=', 'permitido'),
                                   ('vendida_en', '=', False)], limit=1)
        if dado and dado.huella == self._huella_de(objetivo):
            permitidas = {linea.producto_id.id: linea.cantidad for linea in dado.linea_ids}
            if all(permitidas.get(producto, 0.0) >= cantidad for producto, cantidad in pedidas.items()):
                return True
        if not self._es_persona():
            return False
        del_dia = self.env['dcasa.permiso.venta.hoy'].sudo().search([
            ('producto_id', 'in', list(pedidas)), ('dia', '=', hoy_en_panama(self.env))])
        if set(del_dia.producto_id.ids) != set(pedidas):
            return False
        # Queda anotado igual que los demás: quién vendió y quién dio el permiso del día.
        ahora = fields.Datetime.now()
        vendedor = (objetivo.user_id if objetivo._name == 'sale.order' else objetivo.invoice_user_id) or self.env.user
        self.sudo().search([(campo, '=', objetivo.id), ('estado', '=', 'esperando')])._cerrar('cancelado')
        permiso = self.sudo().create({
            campo: objetivo.id, 'referencia': self._referencia_de(objetivo), 'partner_id': objetivo.partner_id.id,
            'vendedor_id': vendedor.id, 'solicitante_id': self.env.uid, 'huella': self._huella_de(objetivo),
            'company_id': objetivo.company_id.id, 'estado': 'permitido', 'canal': 'por_hoy',
            'decidio_id': del_dia[:1].dio_id.id, 'decidido_en': ahora,
            'vendida_en': False if objetivo._name == 'sale.order' else ahora,
            'linea_ids': [(0, 0, valores) for valores in self._valores_de_lineas(objetivo, faltan)],
        })
        objetivo.message_post(
            body=permiso._nota(self.env._(
                'Se vendió sin unidades libres, con el permiso de Gerencia de hoy para ese producto')),
            subtype_xmlid='mail.mt_note', author_id=self.env.user.partner_id.id)
        return True

    @api.model
    def _aumento_permitido(self, orden, faltan):
        """A un pedido ya confirmado le suman algo que no queda libre: solo lo hace una persona de Gerencia (al guardar,
        decide) y queda anotado como los demás permisos: se entrega sin trabas y va a «Productos por contar»."""
        if self.env.su or not self._puede_decidir():
            return False
        ahora = fields.Datetime.now()
        lleva = orden._dcasa_pedidas_por_apartado()
        lineas = self._valores_de_lineas(orden, faltan)
        for valores, (variante, mas, *_resto) in zip(lineas, faltan, strict=True):
            valores.update(cantidad=lleva.get(variante, 0.0) + mas, por_contar=True, motivo_contar='sin_libres')
        permiso = self.sudo().create({
            'order_id': orden.id, 'referencia': self._referencia_de(orden), 'partner_id': orden.partner_id.id,
            'vendedor_id': (orden.user_id or self.env.user).id, 'solicitante_id': self.env.uid,
            'huella': self._huella_de(orden), 'company_id': orden.company_id.id, 'estado': 'permitido',
            'canal': 'ficha', 'decidio_id': self.env.uid, 'decidido_en': ahora, 'vendida_en': ahora,
            'linea_ids': [(0, 0, valores) for valores in lineas]})
        orden.message_post(
            body=permiso._nota(self.env._('Gerencia agregó a este pedido algo sin unidades libres')),
            subtype_xmlid='mail.mt_note', author_id=self.env.user.partner_id.id)
        return True

    @api.model
    def _despues(self):
        """Lo que sigue al cerrar un aviso de aquí: volver a leer la pantalla de detrás (el pedido) o, si quien abrió
        la ficha sigue con lo suyo (un pago por validar del Inicio manda ``dcasa_permiso_sin_recarga``), solo cerrar."""
        if self.env.context.get(SIN_RECARGA):
            return {'type': 'ir.actions.act_window_close'}
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}

    @api.model
    def _desde_un_boton(self):
        """¿La llamada viene de un botón de una pantalla del panel? Solo ahí (o si la pantalla lo pide con ``OFRECE``)
        el aviso puede traer un botón."""
        try:
            return bool(request) and request.httprequest.path.startswith('/web/dataset/call_button')
        except RuntimeError:
            return False

    @api.model
    def _frenar(self, objetivo, faltan):
        """El aviso del freno para una persona del equipo: dice cómo pedir el permiso y, si viene de un botón del
        panel, lo ofrece ahí mismo. Para los demás (web, agentes, Brian, el sistema) no hace nada: sale el aviso de
        siempre."""
        if not self._es_persona() or not self._en_borrador(objetivo):
            return
        texto = self.env['product.product']._dcasa_texto_apartados(faltan)
        decide = self._puede_decidir()
        abierto = self.sudo().search([(self._campo_de(objetivo), '=', objetivo.id), ('estado', '=', 'esperando')],
                                     limit=1)
        if abierto and abierto.huella == self._huella_de(objetivo) and not decide:
            raise UserError(self.env._(
                '%(texto)s\n\nYa se pidió permiso a Gerencia (%(quien)s, %(hace)s): falta su respuesta. Te avisamos '
                'cuando conteste.', texto=texto, quien=abierto.solicitante_id.name,
                hace=hace(self.env, abierto.pedido_en)))
        if decide:
            extra = self.env._('Si la mercancía sí está en bodega, tú puedes permitir esta venta.')
            boton = self.env._('Decidir ahora')
        else:
            extra = self.env._('Si la mercancía sí está en bodega, pide permiso a Gerencia para venderla.')
            boton = self.env._('Pedir permiso a Gerencia')
        if self._desde_un_boton() or self.env.context.get(OFRECE):
            accion = self.env.ref('dcasa_existencias.accion_permiso_desde_%s' % (
                'pedido' if objetivo._name == 'sale.order' else 'factura'))
            raise RedirectWarning(f'{texto}\n\n{extra}', accion.id, boton, {
                'active_id': objetivo.id, 'active_ids': objetivo.ids, 'active_model': objetivo._name})
        if decide:   # así se llama el botón de arriba del pedido o de la factura para Gerencia
            boton = (self.env._('Decidir esta venta') if objetivo._name == 'sale.order'
                     else self.env._('Decidir esta factura'))
        raise UserError(self.env._('%(texto)s\n\n%(extra)s Abre %(venta)s y toca «%(boton)s».', texto=texto,
                                   extra=extra, venta=self._referencia_de(objetivo), boton=boton))

    @api.model
    def _accion_para(self, objetivo):
        """Lo que hace el botón «Pedir permiso a Gerencia» / «Decidir ahora» del pedido o la factura."""
        permiso = self._dcasa_pedir(objetivo)
        if self._puede_decidir():
            return permiso._abrir_ficha()
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'type': 'success', 'title': self.env._('Listo: Gerencia ya lo ve'),
            'message': self.env._('La venta queda esperando. Te avisamos cuando Gerencia conteste.'),
            'next': self._despues()}}

    def _abrir_ficha(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id, 'view_mode': 'form',
                'views': [(self.env.ref('dcasa_existencias.permiso_venta_ficha').id, 'form')], 'target': 'new',
                'name': self.env._('¿Permites esta venta?'),
                # Los botones de la ficha heredan este contexto: así saben si al terminar recargan o solo cierran.
                'context': {SIN_RECARGA: bool(self.env.context.get(SIN_RECARGA))}}

    # ------------------------------------------------------------------
    # Contestar (Gerencia)
    # ------------------------------------------------------------------

    def _bloquear(self):
        """Uno a la vez: quien llega segundo espera al primero y, al entrar, ya no la encuentra «esperando»."""
        self.ensure_one()
        self.flush_recordset(['estado'])
        self.env.cr.execute('SELECT id FROM dcasa_permiso_venta WHERE id = %s FOR UPDATE', [self.id])
        self.invalidate_recordset(['estado'])

    def _cerrar(self, estado, nota=None):
        """Cierra los que esperan (sin decisión de Gerencia): el pedido cambió, se anuló o ya no hizo falta."""
        abiertos = self.sudo().filtered(lambda permiso: permiso.estado == 'esperando')
        if abiertos:
            valores = {'estado': estado}
            if nota:
                valores['nota_gerencia'] = nota[:200]
            abiertos.write(valores)
            # A la base ya: lo que se cree enseguida para el mismo pedido no choca con el índice de «uno abierto».
            abiertos.flush_recordset(['estado'])
        return abiertos

    def _que_paso(self):
        return {
            'permitido': self.env._('Esta venta ya se permitió.'),
            'negado': self.env._('A esta venta ya se le dijo que no.'),
            'cambio': self.env._('El pedido cambió desde que se pidió el permiso: hay que pedirlo otra vez.'),
            'cancelado': self.env._('Esta venta ya no espera permiso (se anuló o se confirmó por otro lado).'),
        }.get(self.estado, self.env._('Esta venta ya no espera permiso.'))

    def _para_contestar(self):
        """Gerencia, la fila bloqueada y todavía esperando."""
        self.ensure_one()
        self._exigir_gerencia()
        self._bloquear()
        if self.estado != 'esperando':
            raise UserError(self._que_paso())

    def _sigue_valiendo(self):
        """``''`` si el pedido sigue como cuando se pidió el permiso; si no, lo cierra y dice por qué."""
        self.ensure_one()
        objetivo = self._objetivo()
        if not self._en_borrador(objetivo):
            self._cerrar('cancelado')
            return self.env._('%s ya no está por confirmar (se anuló o se confirmó por otro lado): no se cambió nada.',
                              self.referencia)
        if self.huella != self._huella_de(objetivo):
            self._cerrar('cambio')
            return self.env._('%s cambió desde que se pidió el permiso: hay que pedirlo otra vez. No se cambió nada.',
                              self.referencia)
        return ''

    def _permitir(self, canal, contados=None, por_hoy=False, nota=''):
        """«Sí, véndela»: corrige las existencias si Gerencia contó, deja el permiso y confirma la venta, todo en un
        paso (si la venta no se puede confirmar por otra razón, no queda nada). Devuelve ``''`` o por qué no se vendió
        (el pedido cambió o ya no espera)."""
        self._para_contestar()
        porque = self._sigue_valiendo()
        if porque:
            return porque
        permiso = self.sudo()
        objetivo = self._objetivo().with_env(self.env)
        # El lugar del pedido bloqueado: no cambia entre que se mira y se confirma.
        self.env.cr.execute(f'SELECT id FROM {objetivo._table} WHERE id = %s FOR UPDATE', [objetivo.id])  # pylint: disable=sql-injection
        for linea in permiso.linea_ids:
            contado = (contados or {}).get(linea.id)
            if contado is not None:
                linea.with_env(self.env)._aplicar_conteo(contado)
        faltan = self._faltan_de(objetivo)
        nuevos = [f[0].display_name for f in faltan if f[0] not in permiso.linea_ids.producto_id]
        if nuevos:
            self._cerrar('cambio')
            return self.env._('Ahora tampoco queda libre %s: hay que pedir el permiso otra vez. No se vendió.',
                              ', '.join(nuevos))
        orden = objetivo if objetivo._name == 'sale.order' else None
        for linea in permiso.linea_ids:
            # De quién era el apartado en el momento de permitir: queda escrito.
            linea.apartado_para = self._texto_apartado_para(self._apartado_para(linea.producto_id, sin=orden))
        permiso.write({'estado': 'permitido', 'canal': canal, 'decidio_id': self.env.uid,
                       'decidido_en': fields.Datetime.now(), 'por_hoy': bool(por_hoy),
                       'nota_gerencia': (nota or '').strip()[:200] or False})
        if orden:
            orden.action_confirm()
            if orden.state != 'sale':
                raise UserError(self.env._('No se pudo confirmar %s. No se cambió nada.', orden.name))
        else:
            objetivo.action_post()
            if objetivo.state != 'posted':
                raise UserError(self.env._('No se pudo publicar la factura. No se cambió nada.'))
            permiso.write({'vendida_en': fields.Datetime.now()})
        if por_hoy:
            self.env['dcasa.permiso.venta.hoy']._dar(permiso)
        objetivo.message_post(body=self._nota(self.env._('Gerencia permitió vender sin unidades libres')),
                                     subtype_xmlid='mail.mt_note', author_id=self.env.user.partner_id.id)
        self._avisar_a_quien_pidio(self.env._('Gerencia dijo que sí: %s ya quedó confirmada.', self.referencia))
        return ''

    def _negar(self, canal, nota=''):
        """«No»: la venta se queda sin confirmar. El motivo es opcional y le llega a quien pidió."""
        self._para_contestar()
        nota = (nota or '').strip()[:200]
        self.sudo().write({'estado': 'negado', 'canal': canal, 'decidio_id': self.env.uid,
                           'decidido_en': fields.Datetime.now(), 'nota_gerencia': nota or False})
        objetivo = self._objetivo()
        if objetivo:
            objetivo.message_post(body=self._nota(self.env._('Gerencia no permitió vender sin unidades libres')),
                                  subtype_xmlid='mail.mt_note', author_id=self.env.user.partner_id.id)
        texto = self.env._('Gerencia dijo que no a la venta %s.', self.referencia)
        self._avisar_a_quien_pidio(f'{texto} {nota}' if nota else texto)

    # --- Desde la ficha (el formulario que ve Gerencia) ------------------

    def _contados_de_la_ficha(self):
        return {linea.id: linea._contado_escrito() for linea in self.sudo().linea_ids
                if (linea.contado_escrito or '').strip()}

    def _al_terminar(self, titulo, mensaje, tipo='success'):
        return {'type': 'ir.actions.client', 'tag': 'display_notification', 'params': {
            'type': tipo, 'title': titulo, 'message': mensaje,
            # Cierra la ficha y vuelve a leer el pedido que está detrás (ya confirmado, o con su renglón).
            'next': self._despues()}}

    def action_permitir(self):
        """«Sí, véndela» de la ficha."""
        self.ensure_one()
        self._exigir_gerencia()
        porque = self._permitir('ficha', contados=self._contados_de_la_ficha(), por_hoy=self.por_hoy,
                                nota=self.nota_gerencia)
        if porque:
            return self._al_terminar(self.env._('No se vendió'), porque, 'warning')
        return self._al_terminar(self.env._('Vendida'), self.env._('%s quedó confirmada.', self.referencia))

    def action_negar(self):
        """«No» de la ficha."""
        self.ensure_one()
        self._exigir_gerencia()
        self._negar('ficha', nota=self.nota_gerencia)
        return self._al_terminar(self.env._('No se vende'), self.env._('%s se queda sin confirmar.', self.referencia),
                                 'info')

    def action_ver_venta(self):
        self.ensure_one()
        objetivo = self._objetivo()
        if not objetivo:
            raise UserError(self.env._('Esa venta ya no existe.'))
        return {'type': 'ir.actions.act_window', 'res_model': objetivo._name, 'res_id': objetivo.id,
                'view_mode': 'form', 'target': 'current'}

    # --- Desde el Inicio («Ventas por permitir») -------------------------

    def _ficha(self):
        self.ensure_one()
        orden = self.order_id
        return {
            'id': self.id, 'venta': self.referencia, 'es_factura': bool(self.move_id),
            'cliente': self.partner_id.display_name or '', 'vende': self.vendedor_id.name or '',
            'pidio': self.solicitante_id.name or '', 'espera': hace(self.env, self.pedido_en),
            'lineas': [{
                'id': linea.id, 'producto': linea.producto_id.display_name, 'pide': unidades(linea.cantidad),
                'libres': unidades(linea.libres), 'apartadas': unidades(linea.apartadas),
                'existencias': unidades(linea.existencias), 'cuenta': linea.producto_id.tracking == 'none',
                'apartado_para': [{
                    'orden': fila['orden'], 'cliente': fila['cliente'], 'cantidad': unidades(fila['cantidad']),
                    'hace': hace(self.env, fila['desde'])}
                    for fila in self._apartado_para(linea.producto_id, sin=orden)],
            } for linea in self.linea_ids],
        }

    @api.model
    def _para_inicio(self):
        """Lo que pinta el panel del Inicio, o ``None`` si quien mira no es de Gerencia. Con cero esperando el panel
        no se ve (pero sigue mirando por si llega algo)."""
        if not self._puede_decidir():
            return None
        dominio = [('estado', '=', 'esperando'), ('company_id', 'in', self.env.companies.ids)]
        return {'cantidad': self.sudo().search_count(dominio),
                'filas': [permiso._ficha() for permiso in self.sudo().search(dominio, order='id', limit=MAX_EN_INICIO)]}

    @api.model
    def _del_inicio(self, permiso_id):
        self._exigir_gerencia()
        if not isinstance(permiso_id, int) or isinstance(permiso_id, bool):
            raise UserError(self.env._('Esa venta ya no espera permiso.'))
        permiso = self.browse(permiso_id).exists()
        if not permiso:
            raise UserError(self.env._('Esa venta ya no espera permiso.'))
        return permiso

    @api.model
    def _respuesta(self, aviso=''):
        return {**(self._para_inicio() or {'cantidad': 0, 'filas': []}), 'aviso': aviso}

    @api.model
    def inicio_ventas(self):
        """El panel otra vez (cada minuto, y después de contestar)."""
        return self._para_inicio()

    @api.model
    def inicio_permitir(self, permiso_id, contados=None, por_hoy=False, nota=''):
        """«Sí, véndela» del Inicio. ``contados``: ``[{'id': renglón, 'cantidad': n}]`` de lo que Gerencia contó."""
        permiso = self._del_inicio(permiso_id)
        if contados is None:
            contados = []
        if not isinstance(contados, list) or not isinstance(por_hoy, bool) or not isinstance(nota, str):
            raise UserError(self.env._('No se entendió la respuesta. Vuelve a abrir el Inicio.'))
        cuentas = {}
        for contado in contados:
            cantidad = contado.get('cantidad') if isinstance(contado, dict) else None
            if isinstance(cantidad, bool) or not isinstance(cantidad, (int, float)) \
                    or contado.get('id') not in permiso.sudo().linea_ids.ids:
                raise UserError(self.env._('Lo que contaste no es un número. Escríbelo otra vez.'))
            cuentas[contado['id']] = float(cantidad)
        return self._respuesta(permiso._permitir('inicio', contados=cuentas, por_hoy=por_hoy, nota=nota))

    @api.model
    def inicio_negar(self, permiso_id, nota=''):
        """«No» del Inicio."""
        permiso = self._del_inicio(permiso_id)
        if not isinstance(nota, str):
            raise UserError(self.env._('No se entendió la respuesta. Vuelve a abrir el Inicio.'))
        permiso._negar('inicio', nota=nota)
        return self._respuesta()


class DcasaPermisoVentaLinea(models.Model):
    _name = 'dcasa.permiso.venta.linea'
    _description = 'Producto de una venta por permitir'
    _order = 'id'
    _rec_name = 'producto_id'

    permiso_id = fields.Many2one('dcasa.permiso.venta', required=True, readonly=True, index=True, ondelete='cascade')
    producto_id = fields.Many2one('product.product', 'Producto', required=True, readonly=True, index=True)
    cantidad = fields.Float('Pide', readonly=True, digits='Product Unit')
    libres = fields.Float('Libres en el sistema', readonly=True, digits='Product Unit')
    apartadas = fields.Float('Apartadas', readonly=True, digits='Product Unit')
    existencias = fields.Float('En bodega según el sistema', readonly=True, digits='Product Unit')
    apartado_para = fields.Text('Apartado para', readonly=True, groups='dcasa_base.group_gerencia,base.group_system',
                                help='De quién era el apartado: pedido, cliente, cuántas y desde cuándo.')
    contado_escrito = fields.Char('¿Cuántas hay de verdad en bodega?', size=12,
                                  help='Opcional. Si lo escribes, primero se corrigen las existencias de este producto '
                                       '(queda en la bitácora de bodega) y luego sale la venta.')
    se_conto = fields.Boolean('Gerencia contó', readonly=True)
    contado = fields.Float('Contó en bodega', readonly=True, digits='Product Unit')
    # Lo que quedó sin cuadrar, para «Productos por contar».
    por_contar = fields.Boolean('Por contar', readonly=True, index=True)
    motivo_contar = fields.Selection(MOTIVOS_CONTAR, 'Por qué hay que contarlo', readonly=True)
    despachada_en = fields.Datetime('Se entregó el', readonly=True)
    quedaron = fields.Float('Existencias al entregar', readonly=True, digits='Product Unit')
    cuadrado_en = fields.Datetime('Se contó el', readonly=True)
    cuadrado_por = fields.Many2one('res.users', 'Lo contó', readonly=True)
    # Para las listas.
    estado = fields.Selection(related='permiso_id.estado')
    referencia = fields.Char(related='permiso_id.referencia')
    partner_id = fields.Many2one(related='permiso_id.partner_id')
    decidio_id = fields.Many2one(related='permiso_id.decidio_id')
    decidido_en = fields.Datetime(related='permiso_id.decidido_en')
    company_id = fields.Many2one(related='permiso_id.company_id', store=True)
    existencias_ahora = fields.Float('En bodega ahora', compute='_compute_ahora', digits='Product Unit')
    apartadas_ahora = fields.Float('Apartadas ahora', compute='_compute_ahora', digits='Product Unit')

    def _compute_ahora(self):
        cuentas = self.producto_id._dcasa_apartado_y_libre()
        for linea in self:
            apartado, libre = cuentas.get(linea.producto_id.id, (0.0, 0.0))
            linea.apartadas_ahora = apartado
            linea.existencias_ahora = apartado + libre

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            raise AccessError(self.env._('Un permiso de venta se pide desde el pedido o la factura.'))
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su:
            if not self.env['dcasa.permiso.venta']._puede_decidir():
                raise AccessError(self.env._('Solo Gerencia contesta una venta por permitir.'))
            if set(vals) - EDITABLES_LINEA or any(linea.estado != 'esperando' for linea in self):
                raise UserError(self.env._('Una venta por permitir no se edita: queda como pasó.'))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _no_se_borra(self):
        raise UserError(self.env._('Una venta por permitir no se borra: queda como pasó.'))

    def _contado_escrito(self):
        """El número que Gerencia escribió en la ficha."""
        self.ensure_one()
        try:
            return float((self.contado_escrito or '').strip().replace(',', '.'))
        except ValueError:
            raise UserError(self.env._('En «¿Cuántas hay de verdad en bodega?» escribe solo el número (o déjalo '
                                       'vacío).')) from None

    def _aplicar_conteo(self, contado):
        """Gerencia contó: las existencias del producto quedan en ``contado`` (en todas las ubicaciones internas),
        con un ajuste de inventario de Odoo que pasa por la bitácora de bodega. Corre como Gerencia, sin sudo: el
        ajuste lo hace y lo firma quien contó."""
        self.ensure_one()
        producto = self.producto_id
        if isinstance(contado, bool) or not isinstance(contado, (int, float)) or not math.isfinite(contado) \
                or contado < 0 or contado > 100000:
            raise UserError(self.env._('Lo que contaste de %s no es una cantidad válida.', producto.display_name))
        if producto.tracking != 'none':
            raise UserError(self.env._(
                '%s lleva número de serie o de lote: sus existencias se corrigen en Inventario físico, no aquí. Deja '
                'la casilla vacía para permitir la venta.', producto.display_name))
        permiso = self.permiso_id.sudo()
        empresa = permiso.company_id
        almacen = permiso.order_id.warehouse_id or self.env['stock.warehouse'].sudo().search(
            [('company_id', '=', empresa.id)], limit=1)
        ubicacion = almacen.lot_stock_id
        total = sum(producto._dcasa_apartado_y_libre()[producto.id])
        diferencia = contado - total
        self.sudo().write({'se_conto': True, 'contado': contado})
        if float_is_zero(diferencia, precision_rounding=producto.uom_id.rounding):
            return
        nueva = producto.with_context(location=ubicacion.id).qty_available + diferencia
        if nueva < 0:
            raise UserError(self.env._(
                '%s está repartido en varias ubicaciones: corrige sus existencias en Inventario físico. Deja la '
                'casilla vacía para permitir la venta.', producto.display_name))
        motivo = self.env._('Gerencia contó al permitir una venta (%s)', permiso.referencia)
        quant = self.env['stock.quant'].with_context(inventory_mode=True).create({
            'product_id': producto.id, 'location_id': ubicacion.id, 'inventory_quantity': nueva})
        quant.with_context(inventory_name=motivo, dcasa_origen='permiso').action_apply_inventory()

    def action_ya_se_conto(self):
        """«Ya se contó» de «Productos por contar»: lo quita de la lista (queda quién y cuándo)."""
        self.env['dcasa.permiso.venta']._exigir_gerencia()
        self.sudo().filtered('por_contar').write({
            'por_contar': False, 'cuadrado_en': fields.Datetime.now(), 'cuadrado_por': self.env.uid})
        return True


class DcasaPermisoVentaHoy(models.Model):
    """El permiso del día: «Sí, y no me preguntes más por este producto hoy»."""
    _name = 'dcasa.permiso.venta.hoy'
    _description = 'Permiso del día para vender un producto sin unidades libres'
    _order = 'dia desc, id desc'
    _rec_name = 'producto_id'

    producto_id = fields.Many2one('product.product', 'Producto', required=True, readonly=True, index=True,
                                  ondelete='cascade')
    dia = fields.Date('Día (hora de Panamá)', required=True, readonly=True, index=True)
    dio_id = fields.Many2one('res.users', 'Lo dio', required=True, readonly=True)
    permiso_id = fields.Many2one('dcasa.permiso.venta', 'Salió de', readonly=True, ondelete='set null')

    _uno_por_dia = models.UniqueIndex('(producto_id, dia)', 'Ese producto ya tiene permiso para hoy.')

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            raise AccessError(self.env._('El permiso del día se da con «Sí, véndela» en una venta por permitir.'))
        return super().create(vals_list)

    def write(self, vals):
        raise UserError(self.env._('El permiso del día no se edita: vence solo al terminar el día.'))

    @api.model
    def _dar(self, permiso):
        """Lo deja para hoy (día de Panamá) a cada producto de ``permiso``. Quien llama ya comprobó que es Gerencia."""
        dia = hoy_en_panama(self.env)
        productos = permiso.sudo().linea_ids.producto_id
        ya = self.sudo().search([('producto_id', 'in', productos.ids), ('dia', '=', dia)]).producto_id
        return self.sudo().create([{'producto_id': producto.id, 'dia': dia, 'dio_id': self.env.uid,
                                    'permiso_id': permiso.id} for producto in productos - ya])

    @api.autovacuum
    def _limpiar_los_viejos(self):
        """Los de días pasados ya no valen: se quitan a los 60 días (lo que se vendió con ellos queda en su permiso)."""
        self.sudo().search([('dia', '<', hoy_en_panama(self.env) - timedelta(days=60))]).unlink()
