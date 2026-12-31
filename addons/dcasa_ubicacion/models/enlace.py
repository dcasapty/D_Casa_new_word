"""El enlace de un solo uso para que el cliente marque su punto de entrega desde el chat (``/u/<secreto>``).

Lo crea Juan (herramienta ``enlace_de_ubicacion``) o alguien del equipo (Brian). Está amarrado a una ficha (y, si
viene del chat, a su conversación): el cliente solo marca el punto en el mapa y, al confirmar, Juan le escribe con la
zona y el precio del envío. **No copia ni pega nada.**

* El secreto (128 bits al azar) se manda una vez y se guarda como huella SHA-256: ni la base lo tiene en texto.
* Vence a las ``HORAS_VIGENCIA`` horas y sirve una sola vez (después dice «ya recibimos su ubicación»).
"""
import logging
from datetime import timedelta

from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models.herramientas_juan_envios import A_VENDEDORA

from ..motor import geo

_logger = logging.getLogger(__name__)

HORAS_VIGENCIA = 24
# Un punto de entrega puesto (o confirmado por el cliente en el chat) hace menos de esto vale sin preguntar; uno más
# viejo se le confirma antes de cotizar con él (``dcasa.conversacion._dcasa_ubic_punto_de_este_chat``).
HORAS_PUNTO_DE_ESTE_CHAT = 24
RUTA = '/u/'


class UbicacionEnlace(models.Model):
    _name = 'dcasa.ubicacion.enlace'
    _description = 'Enlace para marcar la ubicación de entrega'
    _order = 'id desc'

    huella = fields.Char(required=True, readonly=True, copy=False, index=True, groups='base.group_system')
    partner_id = fields.Many2one('res.partner', 'Cliente', required=True, readonly=True, ondelete='cascade',
                                 index=True)
    conversacion_id = fields.Many2one('dcasa.conversacion', 'Conversación', readonly=True, ondelete='cascade',
                                      index=True)
    orden_id = fields.Many2one('sale.order', 'Pedido', readonly=True, ondelete='cascade', index='btree_not_null',
                               help='Si vino del link de pago (la página del pedido): al confirmar se recalcula su '
                                    'envío y el cliente vuelve a su pedido.')
    creado_por = fields.Selection([('juan', 'Juan (el asistente)'), ('equipo', 'El equipo'),
                                   ('aviso', 'El aviso de la venta'), ('pedido', 'La página del pedido')],
                                  readonly=True, required=True, default='equipo',
                                  help='«El aviso de la venta»: se lo pidió el sistema al confirmar una venta a '
                                       'domicilio sin su casa en el mapa, o con «🚚 Sale hoy» (models/avisos.py).')
    usuario_id = fields.Many2one('res.users', 'Lo pidió', readonly=True, default=lambda self: self.env.user)
    vence = fields.Datetime(required=True, readonly=True)
    usado_el = fields.Datetime('Usado el', readonly=True)
    zona = fields.Char('Zona marcada', readonly=True)
    fotos_subidas = fields.Integer('Fotos subidas', readonly=True, default=0)
    estado = fields.Selection([('vigente', 'Esperando al cliente'), ('usado', 'Ya marcó su punto'),
                               ('vencido', 'Venció')], compute='_compute_estado')

    _huella_unica = models.Constraint('UNIQUE(huella)', 'Ese enlace ya existe.')

    @api.depends('vence', 'usado_el')
    def _compute_estado(self):
        ahora = fields.Datetime.now()
        for enlace in self:
            # Vencido manda (aunque se haya usado): pasadas las 24 horas la página ya no dice ni la zona.
            enlace.estado = 'vencido' if enlace.vence < ahora else 'usado' if enlace.usado_el else 'vigente'

    @api.model
    def _crear(self, partner, conversacion=None, creado_por='equipo', orden=None, para_otra_casa=False):
        """``(enlace, url)`` nuevo para esa ficha. El secreto solo vive en la URL que se devuelve. Con
        ``para_otra_casa`` (un regalo, la abuela, el trabajo) el punto va a una dirección de entrega aparte de la
        cliente (``_otra_casa``), nunca a la suya: antes la pisaba, y el QR de su venta ya confirmada mandaba al
        chofer a la otra casa (auditoría 1)."""
        if para_otra_casa:
            partner = self._otra_casa(partner)
        token = geo.token_nuevo()
        ahora = fields.Datetime.now()
        if orden:
            # Uno vivo por pedido y ficha: abrir otra vez la página del pedido (o un lector de enlaces del correo)
            # no deja secretos vigentes regados (auditoría 1). Los anteriores sin usar vencen ya.
            self.sudo().search([('orden_id', '=', orden.id), ('partner_id', '=', partner.id),
                                ('usado_el', '=', False), ('vence', '>', ahora)]).write({'vence': ahora})
        enlace = self.sudo().create({
            'huella': geo.huella(token), 'partner_id': partner.id,
            'conversacion_id': conversacion.id if conversacion else False,
            'orden_id': orden.id if orden else False,
            'creado_por': creado_por if creado_por in ('juan', 'aviso', 'pedido') else 'equipo',
            'vence': ahora + timedelta(hours=HORAS_VIGENCIA),
        })
        return enlace, enlace._url(token)

    @api.model
    def _otra_casa(self, partner):
        """La dirección aparte («Otra casa de Ana») para un pedido que va a otro lugar. Tipo «otra», no «entrega»: si
        no, Odoo la tomaba como la dirección de entrega por defecto de TODA venta nueva del cliente (auditoría 2).
        Una por pedido pendiente: se reusa solo una sin punto que no tenga un enlace vigente (si no, la casa de la
        hermana pisaba la de la mamá). Al marcarla, su nombre lleva la zona (``_confirmar``)."""
        partner = partner.sudo()
        nombre = self.env._('Otra casa de %s', (partner.name or '').strip() or self.env._('el cliente'))
        ahora = fields.Datetime.now()
        vacias = self.env['res.partner'].sudo().search([
            ('parent_id', '=', partner.id), ('dcasa_otra_casa', '=', True), ('dcasa_ubic_fecha', '=', False)],
            order='id desc', limit=5)
        for vacia in vacias:
            if not self.sudo().search_count([('partner_id', '=', vacia.id), ('usado_el', '=', False),
                                             ('vence', '>', ahora)]):
                return vacia
        return self.env['res.partner'].sudo().create({
            'parent_id': partner.id, 'type': 'other', 'name': nombre, 'dcasa_otra_casa': True})

    def _url(self, token):
        base = (self.env['ir.config_parameter'].sudo().get_param('web.base.url') or '').rstrip('/')
        website = self.env['website'].sudo().search([], limit=1)
        if website and website.domain:
            dominio = website.domain if '://' in website.domain else 'https://' + website.domain
            base = dominio.rstrip('/')
        return f'{base}{RUTA}{token}'

    def _url_de_vuelta(self):
        """A dónde lleva «Volver a mi pedido» si vino de la página del pedido. PUNTO DE EXTENSIÓN: la Zona vuelve a la
        página donde el cliente completa su compra."""
        self.ensure_one()
        return self.sudo().orden_id.get_portal_url()

    @api.model
    def _del_secreto(self, token):
        """El enlace de ese secreto (vigente, usado o vencido) o un registro vacío. Busca por la huella."""
        if not isinstance(token, str) or not 16 <= len(token) <= 64:
            return self.sudo().browse()
        return self.sudo().search([('huella', '=', geo.huella(token))], limit=1)

    def _confirmar(self, lat, lon, origen, precision=None, referencia=None, recibe=None, telefono=None):
        """El cliente confirmó su punto en la página del enlace. Guarda el punto en su ficha (y, si los escribió, quién
        recibe y el teléfono de respaldo: ``None`` o vacío no borra lo que ya había), marca el enlace usado y le
        escribe por el chat (si vino de una conversación). Devuelve la zona; ``UbicacionInvalida`` si el punto no
        sirve o ``TelefonoInvalido`` si el teléfono no es de Panamá (el enlace sigue vigente para que lo intente otra
        vez). La foto de la casa va aparte (``POST /u/<secreto>/foto``), apenas la toma."""
        self.ensure_one()
        enlace = self.sudo()
        zona = enlace.partner_id._dcasa_poner_ubicacion(lat, lon, origen, precision=precision,
                                                        referencia=referencia, confirmada=True)
        enlace.partner_id._dcasa_poner_quien_recibe(recibe=recibe or None, telefono=telefono or None, al_dia=False)
        enlace.write({'usado_el': fields.Datetime.now(), 'zona': zona['texto'] or False})
        casa = enlace.partner_id
        if casa.dcasa_otra_casa and casa.parent_id and (zona.get('barriada') or zona.get('distrito')):
            # Que el equipo las distinga al elegir la dirección de la venta: «Otra casa de Ana (Villa Lucre)».
            casa.write({'name': self.env._('Otra casa de %(quien)s (%(donde)s)', quien=casa.parent_id.name or '',
                                           donde=zona.get('barriada') or zona.get('distrito'))})
        enlace.partner_id.message_post(
            body=Markup('<p>%s</p>') % escape(self.env._(
                'El cliente marcó su punto de entrega con el enlace del chat: %(zona)s (%(origen)s).',
                zona=zona['texto'] or self.env._('sin zona en la tabla'), origen=geo.etiqueta(origen))),
            subtype_xmlid='mail.mt_note')
        orden = enlace.orden_id.sudo()
        # El chat de Juan con el envío de la barriada escrita ya sumado: el punto exacto manda (revisión del
        # 2026-12-10). El enlace lleva esa cotización desde ``enlace_de_ubicacion``; uno viejo, la de la conversación.
        cambio = None
        if enlace.conversacion_id:
            cambio = orden._dcasa_ubic_envio_escrito_al_punto(enlace.partner_id) if orden \
                else enlace.conversacion_id.sudo()._dcasa_ubic_envio_al_punto_nuevo(enlace.partner_id)
        if cambio is None and orden and orden.state in ('draft', 'sent') and orden.carrier_id.dcasa_por_cotizar:
            motivo = orden._dcasa_ubic_no_recalcular()
            if motivo:
                # Auditoría 1: con un pago en curso, cambiar el total hacía que el pago ya no confirmara la venta; y el
                # envío que puso una persona no se reemplaza solo. El equipo decide con la nota.
                orden._dcasa_ubic_nota_sin_recalcular(zona, motivo)
            else:
                orden._set_delivery_method(orden.carrier_id)   # el envío del pedido sale del punto nuevo
        if orden:
            # Los enlaces de Juan también llevan la venta (revisión del 2026-12-10): la nota dice de dónde vino.
            nota = (self.env._('El cliente marcó su punto de entrega desde la página del pedido: %s.',
                               zona['texto'] or '—') if enlace.creado_por == 'pedido'
                    else self.env._('El cliente marcó su punto de entrega con el enlace que le mandamos por el chat: '
                                    '%s.', zona['texto'] or '—'))
            orden.message_post(body=Markup('<p>%s</p>') % escape(nota), subtype_xmlid='mail.mt_note')
        if enlace.conversacion_id:
            enlace._avisar_por_el_chat(zona, cambio)
            enlace.conversacion_id.sudo()._dcasa_ubic_avisar_al_equipo(enlace.partner_id, enlace=enlace)
        return zona

    def _avisar_por_el_chat(self, zona, cambio=None):
        """Juan le escribe al cliente con la zona y el precio del envío (como el asistente: no toma la
        conversación). Un fallo aquí no deshace el punto: queda guardado y Juan cotiza cuando ella escriba. Si el envío
        que ya tenía no se pudo poner al día con el punto (``cambio`` ``sin_cambiar``), la conversación pasa a una
        vendedora, salvo con la venta ya confirmada (solo queda la nota en la venta)."""
        self.ensure_one()
        conv = self.conversacion_id.sudo()
        try:
            with self.env.cr.savepoint():
                # Queda «por enviar» y sale por la cola del asistente (como los avisos): mandarlo aquí mismo hacía
                # COMMIT a mitad de la petición de la página (auditoría 1).
                conv._dcasa_escribir_como_asistente(self._texto_para_la_cliente(zona, cambio))
                # Una venta confirmada no: lo cobrado no se cambia y la nota de la venta basta (segunda revisión).
                if cambio and cambio['estado'] == 'sin_cambiar' and cambio.get('motivo') != 'confirmada':
                    conv._pasar_a_vendedora(self.env._(
                        'El cliente mandó su ubicación exacta (%(punto)s) y el envío de %(n)s es el de %(escrito)s: '
                        'revisen el costo del envío (nota en la venta).', punto=cambio['punto'] or '—',
                        n=cambio['orden'], escrito=cambio['escrito']))
        except Exception:   # noqa: BLE001 — el punto ya quedó; el aviso es un extra
            _logger.exception('Ubicación: no se pudo avisar por el chat a la conversación %s', conv.id)

    def _envio_ya_sumado(self, zona):
        """El número de la cotización (la del enlace o la única abierta de la conversación) que ya tiene el envío al
        lugar de ``zona``, o ``''``."""
        orden = self.orden_id.sudo()
        if not orden and self.conversacion_id:
            abiertas = self.env['brian.herramientas'].sudo()._j_cotizaciones_de_la_conversacion(
                self.conversacion_id.sudo(), limite=2)
            orden = abiertas if len(abiertas) == 1 else orden
        lugar = zona.get('lugar')
        if not orden or orden.state not in ('draft', 'sent') or not lugar:
            return ''
        ya = orden.order_line.filtered(lambda ln: ln.is_delivery and ln.dcasa_envio_lugar_id == lugar)
        return orden.name if ya else ''

    def _texto_para_la_cliente(self, zona, cambio=None):
        """«✅ ¡Listo! Recibimos tu ubicación: Brisas del Golf, San Miguelito. 🚚 Envío $5.00. ¿Te lo sumamos a tu
        pedido?» Corto y con íconos (el dueño, 2026-11-25: la gente no lee párrafos), de tú y sin coordenadas. Sin
        precio: se lo confirma la tienda.

        Con la venta ya confirmada (el enlace del aviso al comprar o de «🚚 Sale hoy», models/avisos.py), nada de precio
        ni de «¿te lo sumamos?»: lo cobrado no se cambia. «✅ ¡Listo! Ya tenemos tu casa: Villa Lucre, San Miguelito.
        🏠 Casa 24. Tu pedido S00042 va para allá.» Si el envío de la tabla es otro, el equipo lo ve en la venta.

        Si el envío ya estaba en su cotización (Juan lo sumó con la barriada que escribió; ``cambio``: lo que pasó con
        él, ``_dcasa_ubic_envio_escrito_al_punto``), nada de «¿te lo sumamos?» (revisión del 2026-12-10): con el
        mismo precio, que ya quedó para el chofer; si cambió, el precio nuevo (con los cargos aparte y el ITBMS, como
        la frase de ``cotizar_envio``); si no se pudo cambiar solo, que se lo confirma una vendedora. Con la venta ya
        confirmada, ni eso: solo que ya tenemos su casa."""
        donde = geo.donde(zona)
        # La casa que escribió en la página (el paso 3): así Juan no se la vuelve a preguntar.
        casa = geo.texto_corto(self.partner_id.sudo().dcasa_referencia, 80)
        orden = self.orden_id.sudo()
        estado = (cambio or {}).get('estado')
        a_vendedora = self.env._('🚚 El costo del envío con tu ubicación exacta te lo confirma una vendedora por aquí.')
        if orden and orden.state not in ('draft', 'sent'):
            listo = (self.env._('✅ ¡Listo! Ya tenemos tu casa: %s.', donde) if donde
                     else self.env._('✅ ¡Listo! Ya tenemos tu casa.'))
            if casa:
                listo += ' ' + self.env._('🏠 %s.', casa.rstrip('.'))
            if orden.state == 'sale':
                listo += ' ' + self.env._('Tu pedido %s irá a esa dirección.', orden.name)
            return listo
        recibido = (self.env._('✅ ¡Listo! Recibimos tu ubicación: %s.', donde) if donde
                    else self.env._('✅ ¡Listo! Recibimos tu ubicación.'))
        if casa:
            recibido += ' ' + self.env._('🏠 %s.', casa.rstrip('.'))
        if self.env['dcasa.ubicacion']._precio(zona.get('lugar')).get('motivo') == 'no_vamos':
            return recibido + ' ' + self.env._('Lo siento mucho, por ahora no llegamos hasta ahí. Si te sirve, con '
                                               'gusto te lo tenemos listo en nuestra tienda de La Chorrera.')
        if estado == 'sin_cambiar':
            return recibido + ' ' + a_vendedora
        if estado == 'corregido':
            if self._promocion_de_envio(zona.get('lugar')) == 'aplica':
                return recibido + ' ' + self.env._('🚚 Con tu ubicación exacta el envío cambió y ya está así en tu '
                                                   'cotización %s. Tiene promoción: ¿te confirmo cuánto te queda?',
                                                   cambio['orden'])
            detalle = (' ' + cambio['detalle']) if cambio.get('detalle') else ''
            return recibido + ' ' + self.env._('🚚 Con tu ubicación exacta el envío queda en %(precio)s.%(detalle)s Ya '
                                               'está así en tu cotización %(n)s.', precio=cambio['ahora_texto'],
                                               detalle=detalle, n=cambio['orden'])
        numero = cambio['orden'] if estado in ('mismo', 'igual') else self._envio_ya_sumado(zona)
        if numero:
            # Es una cotización sin pagar (los pedidos confirmados salen arriba): «para el chofer» prometía un despacho
            # que todavía no existe (caso S04263, 2026-12-20). Se dice solo lo cierto: el envío ya va sumado.
            return recibido + ' ' + self.env._('🚚 El envío ya está sumado en tu cotización %s.', numero)
        precio = self.env['dcasa.ubicacion']._precio(zona.get('lugar'))
        if not precio['con_precio']:
            return recibido + ' ' + self.env._('🚚 El costo del envío te lo confirmamos en un momento.')
        promocion = self._promocion_de_envio(zona.get('lugar'))
        if promocion == 'aplica':
            # La promoción ya le toca: la cifra la da Juan con su frase (la que calcula la promoción y pasa por su
            # guardia). Un precio sin la promoción contradecía al motor (auditoría 1).
            return recibido + ' ' + self.env._('🚚 Tu envío tiene promoción: ¿te confirmo cuánto te queda?')
        if promocion == 'condicional':
            return recibido + ' ' + self.env._('🚚 Envío %s (precio normal). Tenemos promoción de envío: ¿te cuento?',
                                               precio['total_txt'])
        return recibido + ' ' + self.env._('🚚 Envío %s. ¿Te lo sumamos a tu pedido?', precio['total_txt'])

    def _promocion_de_envio(self, lugar):
        """La promoción de envío de hoy para ese lugar, con la compra de la cotización abierta de la conversación (si
        hay una sola): ``'aplica'``, ``'condicional'`` o ``''``. Si no se puede saber, ``'aplica'``: mejor no decir
        una cifra que decir una equivocada."""
        try:
            Herramientas = self.env['brian.herramientas'].sudo()
            tarjeta = Herramientas._j_envio_tarjeta(lugar.sudo())
            abiertas = Herramientas._j_cotizaciones_de_la_conversacion(self.conversacion_id.sudo(), limite=2) \
                if self.conversacion_id else self.env['sale.order']
            compra = abiertas._dcasa_envio_compra() if len(abiertas) == 1 else None
            resultado, _promocion = self.env['dcasa.envio.promocion'].sudo()._aplicar(
                tarjeta['total'], tarjeta['prov'], tarjeta['dist'], compra)
        except Exception:   # noqa: BLE001 — ante la duda, sin cifra
            _logger.exception('Ubicación: no se pudo saber si hay promoción de envío para el lugar %s', lugar.id)
            return 'aplica'
        if not resultado.get('hay_promocion'):
            return ''
        return 'aplica' if resultado.get('aplica') else 'condicional' if resultado.get('condicional') else ''

    @api.autovacuum
    def _gc_enlaces_viejos(self):
        """Los enlaces vencidos hace más de 30 días no sirven para nada: se borran."""
        limite = fields.Datetime.now() - timedelta(days=30)
        self.sudo().search([('vence', '<', limite)]).unlink()


class Conversacion(models.Model):
    _inherit = 'dcasa.conversacion'

    # Si el cliente le confirma a Juan que el envío va a su punto guardado («como la vez pasada»), cuándo y de qué
    # dirección (la suya u otra casa): con eso cotiza sin volver a preguntar (ver ``_dcasa_ubic_punto_de_este_chat``).
    dcasa_ubic_confirmada_el = fields.Datetime(
        'Punto confirmado en el chat el', readonly=True, copy=False,
        help='Cuándo el cliente le confirmó al asistente que el envío va a su punto de entrega guardado.')
    dcasa_ubic_confirmada_para_id = fields.Many2one(
        'res.partner', 'Punto confirmado de', readonly=True, copy=False, ondelete='set null',
        help='La dirección cuyo punto guardado confirmó el cliente en este chat.')

    def _dcasa_ubic_punto_de_este_chat(self, destino):
        """¿Juan puede cotizar con el punto guardado de ``destino`` sin preguntarle antes al cliente? Sí si el punto
        se puso hace menos de ``HORAS_PUNTO_DE_ESTE_CHAT`` horas (lo compartió por el chat, marcó el enlace o compró hoy
        en la web) o si él confirmó en este chat, en ese tiempo, que el envío va a esa dirección. Un punto más viejo
        (de una compra de hace semanas) se confirma primero: puede haberse mudado."""
        self.ensure_one()
        conv, destino = self.sudo(), destino.sudo()
        limite = fields.Datetime.now() - timedelta(hours=HORAS_PUNTO_DE_ESTE_CHAT)
        if destino.dcasa_ubic_fecha and destino.dcasa_ubic_fecha >= limite:
            return True
        confirmada = conv.dcasa_ubic_confirmada_el
        return bool(confirmada and confirmada >= limite and conv.dcasa_ubic_confirmada_para_id == destino)

    def _dcasa_ubic_confirmar_punto(self, destino):
        """El cliente dijo en el chat que el envío va a ese punto guardado."""
        self.ensure_one()
        self.sudo().write({'dcasa_ubic_confirmada_el': fields.Datetime.now(),
                           'dcasa_ubic_confirmada_para_id': destino.id})

    def _dcasa_ubic_avisar_al_equipo(self, ficha, enlace=None):
        """Llegó la ubicación de ``ficha`` a este chat: la línea del sistema para el equipo (nunca sale por el canal).
        ``enlace``: el del mapa, si vino por uno. PUNTO DE EXTENSIÓN: la Zona de Ataque le agrega la tarjeta con el
        precio del envío y «Sumar a la cotización»."""
        self.ensure_one()
        return self._aviso(ficha._dcasa_ubic_aviso_para_el_equipo())

    def _dcasa_ubic_envio_al_punto_nuevo(self, ficha):
        """Llegó por el chat el punto exacto de ``ficha`` (el clip o un enlace de mapa): la cotización abierta más
        reciente de esta conversación que ya tiene el envío de un lugar (la misma que lleva el enlace de Juan,
        ``_ubic_cotizacion_con_envio``) se pone al día con él (``sale.order._dcasa_ubic_envio_escrito_al_punto``).
        ``None`` si no hay ninguna. Segunda revisión: se miraba solo la venta más nueva, y con otra cotización más nueva
        sin envío (o una venta confirmada) el envío de lo escrito se quedaba como estaba."""
        self.ensure_one()
        orden = self.env['brian.herramientas'].sudo()._ubic_cotizacion_con_envio(self.sudo())
        return orden._dcasa_ubic_envio_escrito_al_punto(ficha) if orden else None

    def _dcasa_ubic_envio_tras_el_punto(self, envio, cambio):
        """Lo que ``cotizar_envio`` con el punto que acaba de llegar le devuelve al Worker, según lo que pasó con el
        envío que ya estaba sumado (``_dcasa_ubic_envio_al_punto_nuevo``): el mismo precio, el precio nuevo ya puesto,
        o nada de precio y a una vendedora."""
        # Una venta confirmada no le quita el precio a una consulta nueva (segunda revisión).
        if not cambio or not isinstance(envio, dict) or cambio['estado'] == 'mismo' \
                or cambio.get('motivo') == 'confirmada':
            return envio
        numero = cambio['orden']
        if cambio['estado'] == 'igual':
            return dict(envio, cotizacion={'numero': numero, 'envio_ya_sumado': True},
                        instruccion=f'Con su ubicación exacta el envío cuesta lo mismo que el que ya está en su '
                                    f'cotización {numero}: no le repitas el precio ni le preguntes si se lo sumas. '
                                    'Dile que ya quedó su ubicación para el chofer.')
        if cambio['estado'] == 'corregido':
            if envio.get('promocion'):
                frase = (f'Con tu ubicación exacta el envío cambió (ya está así en tu cotización {numero}). '
                         + (envio.get('frase_para_el_cliente') or ''))
            else:
                # Con los cargos aparte y el ITBMS, como la frase de cotizar_envio (``_j_envio_detalle``).
                frase = ' '.join(p for p in (
                    f'Con tu ubicación exacta el envío queda en {cambio["ahora_texto"]}.', cambio.get('detalle'),
                    f'Ya está así en tu cotización {numero}.') if p)
            return dict(envio, frase_para_el_cliente=frase.strip(),
                        cotizacion={'numero': numero, 'envio_ya_sumado': True},
                        envio_corregido={'cotizacion': numero, 'antes_texto': cambio['antes_texto'],
                                         'ahora_texto': cambio['ahora_texto']},
                        instruccion='El envío de su cotización cambió con su ubicación exacta y ya quedó así (no le '
                                    'preguntes si se lo sumas): dile la frase tal cual, sin cambiar ninguna cifra, y '
                                    'que su ubicación ya quedó para el chofer.')
        sin_precio = {'estado': 'envio_sin_cambiar', 'por_ubicacion': True, 'cotizacion': {'numero': numero}}
        if envio.get('zona_de_entrega'):
            sin_precio['zona_de_entrega'] = envio['zona_de_entrega']
        sin_precio['instruccion'] = (
            f'Su ubicación exacta cae en otro lugar que el envío que ya está en {numero} y ese envío ya no se cambia '
            'solo (tiene un pago en curso o lo revisa una persona): no le digas ningún precio del '
            'envío. Dile que su ubicación ya quedó para el chofer y que el costo del envío se lo confirma una '
            'vendedora. ' + A_VENDEDORA)
        return sin_precio

    def _dcasa_ubic_destino(self, para_punto=False):
        """La ficha de destino de esta conversación: la del enlace más reciente de las últimas 24 horas si es OTRA
        dirección (otra casa, o la dirección de entrega de una venta avisada); si no, la del cliente (auditoría 1:
        el punto del clip iba a su ficha aunque la venta fuera a otra dirección).

        Con ``para_punto`` (un punto nuevo: el clip, un enlace de mapa) solo mientras ese enlace siga **vigente y sin
        usar**: ya marcada la otra casa, la ubicación que el cliente comparte después es la suya y no puede mover en
        silencio el regalo (auditoría 2). Lo demás (cotizar sin lugar, el número de casa, quién recibe) sigue yendo a la
        otra casa durante esas 24 horas."""
        self.ensure_one()
        conv = self.sudo()
        ahora = fields.Datetime.now()
        reciente = self.env['dcasa.ubicacion.enlace'].sudo().search([
            ('conversacion_id', '=', conv.id), ('create_date', '>', ahora - timedelta(hours=HORAS_VIGENCIA))],
            order='id desc', limit=1)
        if not reciente or not reciente.partner_id or reciente.partner_id == conv.partner_id:
            return conv.partner_id.sudo()
        vigente = not reciente.usado_el and reciente.vence > ahora
        if vigente or (not para_punto and reciente.usado_el):
            return reciente.partner_id.sudo()
        return conv.partner_id.sudo()

