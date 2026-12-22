"""La tarjeta de la ubicación en el chat (aprobada por la dueña el 2026-12-22): «📍 Barrio Colón, La Chorrera · Envío
$20.00» con «Sumar a la cotización», debajo del mensaje del cliente, en la Zona y en Conversaciones.

Dos formas de llegar, un solo registro (``dcasa.envio.tarjeta``):

* **El cliente la mandó por su cuenta** (el clip de WhatsApp, un enlace de Google Maps o de Waze: el Worker de Juan la
  guarda aunque atienda una persona). Sale el botón; nada se suma solo.
* **Una persona se la pidió** con el enlace de un solo uso («🚚 Envío › Pedir ubicación al cliente»). La tarjeta va
  debajo del mensaje con el enlace: «Esperando su ubicación», y si pasan las 24 horas, «Venció» con «Volver a mandar»
  (nunca se le escribe solo al cliente). Si la pidió PARA una cotización y el cliente marca su punto **en ese enlace**,
  el envío se suma solo a ESA cotización (``_al_marcar``), salvo que ya esté confirmada, pagada o con un pago en curso,
  que mientras tanto alguien haya dicho otra entrega, o que el envío lo haya puesto una persona.

Nunca guarda ni devuelve coordenadas: solo la zona y el lugar de la tabla. Lo escribe solo el servidor."""
import logging
from datetime import timedelta

from odoo import api, fields, models
from odoo.addons.dcasa_envios.motor.texto import dinero
from odoo.exceptions import ConcurrencyError, UserError
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY

from .envio_reglas import iso

_logger = logging.getLogger(__name__)

# Lo que el Worker de Juan deja como texto del mensaje cuando el cliente comparte su ubicación o un enlace de mapa
# (juan/src/canales/ubicacion.ts): con eso se sabe debajo de qué mensaje va la tarjeta.
MARCAS_DE_UBICACION = ('(el cliente compartió su ubicación de entrega)',
                       '(el cliente mandó un enlace de mapa con su ubicación de entrega)',
                       '(enlace de mapa con su ubicación de entrega)')
VENTANA_DEL_MENSAJE = timedelta(minutes=15)
# Un doble clic en «Pedir ubicación» no manda dos enlaces.
SEGUNDOS_SIN_REPETIR = 60
DIAS_QUE_SE_GUARDA = 180


class EnvioTarjeta(models.Model):
    _name = 'dcasa.envio.tarjeta'
    _description = 'Tarjeta de la ubicación del cliente en el chat'
    _order = 'id desc'

    conversacion_id = fields.Many2one('dcasa.conversacion', 'Chat', readonly=True, ondelete='cascade',
                                      index='btree_not_null')
    mensaje_id = fields.Many2one('dcasa.mensaje', 'Debajo de', readonly=True, ondelete='set null',
                                 index='btree_not_null',
                                 help='El mensaje del cliente con su ubicación, el que llevó el enlace del mapa o, si '
                                      'no se sabe cuál fue, el aviso del chat.')
    aviso_id = fields.Many2one('dcasa.mensaje', 'Aviso del chat', readonly=True, ondelete='set null',
                               help='La línea larga del sistema con la ubicación: con la tarjeta a la vista, '
                                    'se acorta.')
    partner_id = fields.Many2one('res.partner', 'Dirección', required=True, readonly=True, ondelete='cascade',
                                 index=True)
    pedida = fields.Boolean('Se la pidió una persona', readonly=True)
    usuario_id = fields.Many2one('res.users', 'La pidió', readonly=True, ondelete='set null')
    enlace_id = fields.Many2one('dcasa.ubicacion.enlace', 'Enlace del mapa', readonly=True, ondelete='set null',
                                index='btree_not_null')
    vence = fields.Datetime(readonly=True)
    reemplazada = fields.Boolean('Se le mandó otro enlace', readonly=True)
    orden_id = fields.Many2one('sale.order', 'Para la cotización', readonly=True, ondelete='set null')
    opcion_al_pedir = fields.Char(readonly=True, help='Cómo se entregaba la cotización cuando se le pidió.')
    recibida_el = fields.Datetime(readonly=True)
    zona = fields.Char(readonly=True)
    lugar_id = fields.Many2one('dcasa.envio.lugar', 'Lugar de la tabla', readonly=True, ondelete='set null')
    resultado = fields.Char('Qué pasó con la cotización', readonly=True)
    sumada = fields.Boolean('Se sumó sola', readonly=True)

    # ------------------------------------------------------------------
    # Crear
    # ------------------------------------------------------------------

    @api.private
    @api.model
    def _reciente(self, ficha):
        """La que se le pidió hace menos de un minuto y sigue esperando (un doble clic), o vacía."""
        return self.sudo().search([
            ('partner_id', 'child_of', ficha.sudo().commercial_partner_id.id), ('pedida', '=', True),
            ('recibida_el', '=', False), ('reemplazada', '=', False),
            ('create_date', '>', fields.Datetime.now() - timedelta(seconds=SEGUNDOS_SIN_REPETIR))], limit=1)

    @api.private
    @api.model
    def _pedir(self, ficha, usuario, orden=None, caso=None):
        """``(tarjeta, url)``: el enlace del mapa de un solo uso (el mismo de Juan) para ``ficha`` y su tarjeta. NO
        lleva la conversación: así Juan no le escribe solo al cliente que atiende una persona. Los que se le habían
        pedido antes y no usó dejan de servir. Quien llama lo manda y luego ``_ligar``."""
        ficha = ficha.sudo()
        ahora = fields.Datetime.now()
        anteriores = self.sudo().search([
            ('partner_id', 'child_of', ficha.commercial_partner_id.id), ('pedida', '=', True),
            ('recibida_el', '=', False), ('reemplazada', '=', False)])
        anteriores.enlace_id.filtered(lambda e: not e.usado_el and e.vence > ahora).write({'vence': ahora})
        anteriores.write({'reemplazada': True})
        enlace, url = self.env['dcasa.ubicacion.enlace'].sudo()._crear(ficha, creado_por='equipo')
        enlace.write({'usuario_id': usuario.id, 'dcasa_za_caso_id': caso.id if caso else False})
        tarjeta = self.sudo().create({
            'partner_id': ficha.id, 'pedida': True, 'usuario_id': usuario.id, 'enlace_id': enlace.id,
            'vence': enlace.vence, 'orden_id': orden.id if orden else False,
            'opcion_al_pedir': self.env['dcasa.envio.reglas']._opcion(orden) if orden else False})
        return tarjeta, url

    @api.private
    def _ligar(self, mensaje_id, conversacion_id):
        """El mensaje con el enlace ya salió (o quedó por enviar): la tarjeta va debajo de él."""
        if self.exists() and (mensaje_id or conversacion_id):
            self.sudo().write({'mensaje_id': mensaje_id or False, 'conversacion_id': conversacion_id or False})

    @api.private
    @api.model
    def _al_recibir(self, conversacion, ficha, aviso, enlace=None):
        """El cliente mandó su ubicación por su cuenta (o marcó un enlace de Juan): la tarjeta, debajo de su mensaje. No
        suma nada."""
        conversacion, ficha = conversacion.sudo(), ficha.sudo()
        mensaje = self.env['dcasa.mensaje'] if enlace else self._mensaje_con_la_ubicacion(conversacion)
        return self.sudo().create({
            'conversacion_id': conversacion.id, 'mensaje_id': (mensaje or aviso).id, 'aviso_id': aviso.id,
            'partner_id': ficha.id,
            'recibida_el': fields.Datetime.now(), 'zona': ficha._dcasa_ubic_donde(),
            'lugar_id': ficha.dcasa_ubic_lugar_id.id})

    @api.private
    @api.model
    def _mensaje_con_la_ubicacion(self, conversacion):
        """El último mensaje del cliente con una ubicación (hace unos minutos y sin tarjeta todavía), o vacío."""
        Mensaje = self.env['dcasa.mensaje'].sudo()
        ultimos = Mensaje.search([
            ('conversacion_id', '=', conversacion.id), ('autor', '=', 'cliente'), ('tipo', '=', 'mensaje'),
            ('create_date', '>', fields.Datetime.now() - VENTANA_DEL_MENSAJE)], order='id desc', limit=20)
        con_tarjeta = self.sudo().search([('mensaje_id', 'in', ultimos.ids)]).mensaje_id
        return next((m for m in ultimos - con_tarjeta if any(marca in (m.texto or '') for marca in
                                                              MARCAS_DE_UBICACION)), Mensaje.browse())

    # ------------------------------------------------------------------
    # El cliente marcó su punto en el enlace que le mandó una persona
    # ------------------------------------------------------------------

    @api.private
    def _al_marcar(self):
        """El cliente confirmó su punto con ESTE enlace: si se le pidió para una cotización, el envío se suma solo. Lo
        que pase queda dicho en la tarjeta y con un aviso en el chat."""
        self.ensure_one()
        tarjeta = self.sudo()
        ficha = tarjeta.partner_id
        tarjeta.write({'recibida_el': fields.Datetime.now(), 'zona': ficha._dcasa_ubic_donde(),
                       'lugar_id': ficha.dcasa_ubic_lugar_id.id})
        resultado = {}
        if tarjeta.orden_id:
            try:
                with self.env.cr.savepoint():
                    resultado = tarjeta._sumar_sola()
            except UserError as error:
                resultado = {'resultado': str(error)}
            tarjeta.write(resultado)
        if tarjeta.conversacion_id:
            donde = tarjeta.zona or self.env._('sin lugar de la tabla cerca')
            texto = self.env._('📍 Ubicación recibida: %s.', donde)
            if resultado.get('resultado'):
                texto += ' ' + resultado['resultado']
            elif not self.env['dcasa.envio.reglas']._cifras_o_aparte(tarjeta.lugar_id):
                texto += ' ' + self.env._('Este envío se cotiza aparte.')
            aviso = tarjeta.conversacion_id._aviso(texto)
            tarjeta.aviso_id = aviso
            tarjeta.conversacion_id._notificar_panel('mensaje', aviso)

    @api.private
    def _sumar_sola(self):
        """Suma el envío a la cotización para la que se pidió. ``{'resultado', 'sumada'}`` con lo que pasó."""
        self.ensure_one()
        usuario = self.usuario_id if self.usuario_id.active else self.env.user
        Reglas = self.env['dcasa.envio.reglas'].with_user(usuario).sudo()
        orden = self.orden_id.with_user(usuario).sudo()
        cifras = Reglas._cifras_o_aparte(self.lugar_id)
        if orden.partner_id.commercial_partner_id != self.partner_id.commercial_partner_id:
            return {'resultado': self.env._('%s ahora es de otro cliente: no se le sumó el envío ni la dirección.',
                                            orden.name)}
        freno = Reglas._freno(orden)
        if freno:
            return {'resultado': ' '.join(p for p in (Reglas._texto_del_freno(orden, freno),
                                                      self._diferencia(orden, cifras)) if p)}
        opcion = Reglas._opcion(orden)
        if opcion not in ('', 'domicilio', self.opcion_al_pedir or ''):
            return {'resultado': self.env._('%s ahora se entrega de otra forma: no se sumó el envío.', orden.name)}
        if any(ln._dcasa_envio_ajeno() and ln.price_unit > 0 for ln in Reglas._lineas_de_envio(orden)) \
                and not orden.carrier_id.dcasa_ferguson and not orden.carrier_id.dcasa_uno_express:
            return {'resultado': ' '.join(p for p in (
                self.env._('El envío de %s lo puso una persona: no se cambió.', orden.name),
                self._diferencia(orden, cifras)) if p)}
        orden = Reglas._tocable(orden)
        antes = orden.amount_total
        envio = Reglas._sumar_el_punto(orden, self.partner_id.with_user(usuario).sudo())
        Reglas._anotar_total(orden, antes)
        return {'resultado': Reglas._mensaje(orden, envio, con_cambio=False), 'sumada': bool(envio.get('agregado'))}

    @api.private
    def _diferencia(self, orden, cifras):
        """Qué sería distinto con esta ubicación en una venta que no se cambia, o ``''`` si es lo mismo."""
        Reglas = self.env['dcasa.envio.reglas']
        lleva = sum(Reglas._lineas_de_envio(orden).mapped('price_total'))
        if not cifras:
            return self.env._('Este envío se cotiza aparte; %(n)s lleva %(lleva)s de envío.', n=orden.name,
                              lleva=dinero(lleva))
        if self.lugar_id == Reglas._lugar_sumado(orden) \
                or not orden.currency_id.compare_amounts(lleva, cifras['total_con_itbms']):
            return ''
        return self.env._('Con esta ubicación el envío sería %(seria)s; %(n)s lleva %(lleva)s.',
                          seria=cifras['total_con_itbms_texto'], n=orden.name, lleva=dinero(lleva))

    # ------------------------------------------------------------------
    # Lo que se ve
    # ------------------------------------------------------------------

    @api.private
    def _estado(self):
        """``recibida``, ``otro_camino`` (no usó el enlace pero mandó su ubicación por el chat), ``esperando`` o
        ``vencida``."""
        self.ensure_one()
        tarjeta = self.sudo()
        if tarjeta.recibida_el:
            return 'recibida'
        ficha = tarjeta.partner_id
        if ficha._dcasa_ubic_confiable() and ficha.dcasa_ubic_fecha and ficha.dcasa_ubic_fecha > tarjeta.create_date:
            return 'otro_camino'
        return 'vencida' if tarjeta.vence and tarjeta.vence < fields.Datetime.now() else 'esperando'

    @api.private
    def _es_la_ultima(self):
        """¿El punto de la ficha sigue siendo el de esta tarjeta? (si después mandó otro, esta ya no se suma)."""
        self.ensure_one()
        tarjeta = self.sudo()
        fecha = tarjeta.partner_id.dcasa_ubic_fecha
        return bool(tarjeta.recibida_el and fecha and fecha <= tarjeta.recibida_el
                    and tarjeta.partner_id.dcasa_ubic_lugar_id == tarjeta.lugar_id)

    @api.private
    @api.model
    def _por_mensaje(self, mensaje_ids, ordenes, puede, frenadas=None):
        """``{mensaje_id: tarjeta}`` para pintar el hilo. ``ordenes``: las cotizaciones abiertas que la puerta deja
        usar; ``puede``: ¿quien mira puede sumar y volver a mandar?; ``frenadas``: ventas de este cliente que ya no se
        cambian (solo para decir qué es distinto)."""
        if not mensaje_ids:
            return {}
        tarjetas = self.sudo().search([('mensaje_id', 'in', mensaje_ids)], order='id')
        return {t.mensaje_id.id: t._como_dict(ordenes, puede, frenadas) for t in tarjetas}

    @api.private
    @api.model
    def _poner_en(self, mensajes, ordenes, puede, frenadas=None):
        """Pone ``ubicacion`` en cada mensaje (diccionario) que la tenga y acorta el aviso del sistema de esa
        ubicación: la tarjeta ya dice la zona, el precio y si falta el número de la casa."""
        tarjetas = self._por_mensaje([m['id'] for m in mensajes], ordenes, puede, frenadas)
        avisos = {t['aviso_id'] for t in tarjetas.values()}
        for mensaje in mensajes:
            if mensaje['id'] in tarjetas:
                mensaje['ubicacion'] = tarjetas[mensaje['id']]
            if mensaje['id'] in avisos:
                mensaje['texto'] = self.env._('Ubicación recibida')

    @api.private
    def _como_dict(self, ordenes, puede, frenadas=None):
        self.ensure_one()
        Reglas = self.env['dcasa.envio.reglas']
        tarjeta = self.sudo()
        estado = tarjeta._estado()
        datos = {'id': tarjeta.id, 'estado': estado, 'pedida': tarjeta.pedida, 'vence': iso(tarjeta.vence),
                 'para': tarjeta.orden_id.name or '', 'orden_id': tarjeta.orden_id.id or None,
                 'reemplazada': tarjeta.reemplazada, 'zona': tarjeta.zona or '', 'resultado': tarjeta.resultado or '',
                 'aviso_id': tarjeta.aviso_id.id or None,
                 'falta_casa': bool(tarjeta.recibida_el and not tarjeta.partner_id.dcasa_referencia),
                 'sumada': tarjeta.sumada, 'con_precio': False, 'precio_texto': '', 'vigente': False, 'ordenes': [],
                 'diferencias': [], 'puede': bool(puede),
                 'puede_reenviar': bool(puede and estado == 'vencida' and not tarjeta.reemplazada)}
        if estado != 'recibida':
            return datos
        cifras = Reglas._cifras_o_aparte(tarjeta.lugar_id)
        vigente = tarjeta._es_la_ultima()
        datos.update({'con_precio': bool(cifras), 'vigente': vigente,
                      'precio_texto': cifras['total_con_itbms_texto'] if cifras else '',
                      'con_itbms': bool(cifras and cifras['lleva_itbms'])})
        if not vigente:
            return datos
        ordenes = [orden.sudo() for orden in ordenes]
        for orden in ordenes:
            if Reglas._freno(orden):
                continue
            datos['ordenes'].append({
                'id': orden.id, 'numero': orden.name, 'total_texto': dinero(orden.amount_total),
                'sumado': bool(cifras) and Reglas._lugar_sumado(orden) == tarjeta.lugar_id
                and orden.partner_shipping_id == tarjeta.partner_id,
                'total_cambio': Reglas._total_que_cambio(orden)})
        for orden in [o for o in ordenes if Reglas._freno(o)] + [o.sudo() for o in frenadas or []]:
            diferencia = tarjeta._diferencia(orden, cifras)
            if diferencia and diferencia not in (tarjeta.resultado or ''):
                datos['diferencias'].append(
                    f'{Reglas._texto_del_freno(orden, Reglas._freno(orden))} {diferencia}')
        return datos

    @api.private
    @api.model
    def _esperando(self, cliente):
        """La última que se le pidió a este cliente y todavía no marca: ``{id, estado, vence, para, orden_id,
        puede_reenviar}``, o ``None``."""
        tarjeta = self.sudo().search([
            ('partner_id', 'child_of', cliente.sudo().commercial_partner_id.id), ('pedida', '=', True),
            ('reemplazada', '=', False)], limit=1)
        if not tarjeta or tarjeta._estado() not in ('esperando', 'vencida'):
            return None
        return {'id': tarjeta.id, 'estado': tarjeta._estado(), 'vence': iso(tarjeta.vence),
                'para': tarjeta.orden_id.name or '', 'orden_id': tarjeta.orden_id.id or None}

    # ------------------------------------------------------------------
    # «Sumar a la cotización»
    # ------------------------------------------------------------------

    @api.private
    def _sumar_a(self, orden):
        """El botón de la tarjeta: suma este envío a ``orden`` (de la puerta: ya revisó que es de este cliente)."""
        self.ensure_one()
        tarjeta = self.sudo()
        Reglas = self.env['dcasa.envio.reglas']
        if not tarjeta.recibida_el:
            raise UserError(self.env._('El cliente todavía no ha marcado su ubicación.'))
        if not tarjeta._es_la_ultima():
            raise UserError(self.env._('Después de esta, el cliente mandó otra ubicación: usa la más nueva.'))
        if not Reglas._cifras_o_aparte(tarjeta.lugar_id):
            raise UserError(self.env._('Este envío se cotiza aparte: su zona no tiene tarifa.'))
        orden = Reglas._tocable(orden)
        if Reglas._lugar_sumado(orden) == tarjeta.lugar_id and orden.partner_shipping_id == tarjeta.partner_id:
            return {'orden': Reglas._orden_como_dict(orden), 'envio': {'estado': 'ya_estaba', 'agregado': False},
                    'ya_estaba': True, 'mensaje': self.env._('Ese envío ya está en %s.', orden.name)}
        antes = orden.amount_total
        envio = Reglas._sumar_el_punto(orden, tarjeta.partner_id.with_env(orden.env))
        Reglas._anotar_total(orden, antes)
        return {'orden': Reglas._orden_como_dict(orden), 'envio': envio, 'ya_estaba': False,
                'mensaje': Reglas._mensaje(orden, envio)}

    @api.autovacuum
    def _gc_tarjetas_viejas(self):
        limite = fields.Datetime.now() - timedelta(days=DIAS_QUE_SE_GUARDA)
        self.sudo().search([('create_date', '<', limite)]).unlink()


class UbicacionEnlaceConTarjeta(models.Model):
    _inherit = 'dcasa.ubicacion.enlace'

    def _confirmar(self, lat, lon, origen, **opciones):
        zona = super()._confirmar(lat, lon, origen, **opciones)
        tarjeta = self.env['dcasa.envio.tarjeta'].sudo().search([('enlace_id', '=', self.id)], limit=1)
        if tarjeta:
            try:
                with self.env.cr.savepoint():
                    tarjeta._al_marcar()
            except (ConcurrencyError, *PG_CONCURRENCY_EXCEPTIONS_TO_RETRY):
                raise    # dos a la vez sobre la misma cotización: la petición entera se repite sola
            except Exception:   # noqa: BLE001 — el punto ya quedó guardado: la persona lo suma con el botón
                _logger.exception('Envío: no se pudo procesar la ubicación recibida de la tarjeta %s.', tarjeta.id)
        return zona


class ConversacionTarjetas(models.Model):
    _inherit = 'dcasa.conversacion'

    def _dcasa_ubic_avisar_al_equipo(self, ficha, enlace=None):
        aviso = super()._dcasa_ubic_avisar_al_equipo(ficha, enlace=enlace)
        try:
            with self.env.cr.savepoint():
                self.env['dcasa.envio.tarjeta']._al_recibir(self, ficha, aviso, enlace=enlace)
                self.sudo()._notificar_panel('mensaje', aviso)
        except (ConcurrencyError, *PG_CONCURRENCY_EXCEPTIONS_TO_RETRY):
            raise
        except Exception:   # noqa: BLE001 — el punto y su aviso ya quedaron; la tarjeta es un extra
            _logger.exception('Envío: no se pudo poner la tarjeta de la ubicación en el chat %s.', self.id)
        return aviso
