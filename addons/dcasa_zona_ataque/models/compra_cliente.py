"""El cliente completa lo que falta de su pedido y lo paga, con UN solo enlace (aprobado por el dueño, 2026-12-22).

Antes el enlace de pago solo salía con todos los datos ya escritos por el equipo. Con el interruptor «El cliente puede
completar sus datos» (Ajustes de la Zona, APAGADO de fábrica) el equipo manda el enlace aunque falten: el cliente lo
abre sin iniciar sesión, completa «Tus datos», escoge «Tu entrega» (retiro o su casa en el mapa de Juan), revisa todo
con el total y paga. Apagado, todo queda exactamente como antes (y los enlaces ya mandados dejan de abrir).

Quién cambia qué lo decide ESTE archivo, no la página:

* **Nombre y cédula:** el cliente los llena solo si faltan (o corrige lo que él mismo puso con este enlace). Guardados,
  se ven tapados y solo puede decir «esto está mal», que le avisa a quien lo atiende.
* **Correo y dirección:** los llena si faltan; si ya había, da otro PARA ESTE PEDIDO (un contacto y una dirección
  aparte): lo de la ficha no se pisa ni se borra.
* **Celular:** nunca; es el del chat.
* **Con un pago en curso, pagada o confirmada:** no se edita nada.
* **Una cédula que ya es de otra ficha:** nunca se unen solas ni se le dice al cliente. Sigue con su compra; la cédula
  queda en el pedido (``dcasa_compra_cedula``), la factura sale a nombre de ESTE cliente sin cédula (consumidor final)
  y a quien lo atiende le queda una tarea para revisarlo.
* **Un agente de IA** no saca este enlace: con él podría escribir la cédula de un cliente.

El enlace (``/mi-compra/<id>/<firma>``): la firma es un HMAC del secreto de la base; vence a las horas de Ajustes, igual
que el de pago (``enlace_pago_vigencia``), y deja de abrir si el pedido se cancela o pasa a otro cliente. Pasar a pagar
hereda esa hora: el cliente no se da más tiempo. La ruta vive en ``controllers/compra.py``.
"""
import hashlib
import json
import logging
import re
import secrets
from datetime import timedelta

from odoo import api, fields, models
from odoo.addons.dcasa_contactos.models import identificacion as I
from odoo.addons.dcasa_contactos.models.res_partner import SIN_DUPLICADOS
from odoo.addons.dcasa_conversaciones.models import ritmo_qr as RQ
from odoo.addons.dcasa_socios.models import bien_escrito as B
from odoo.addons.dcasa_socios.models import reglas as RSOC
from odoo.addons.dcasa_sofia.models import reglas as RS
from odoo.addons.dcasa_ubicacion.models.zona import UbicacionInvalida
from odoo.addons.dcasa_ubicacion.motor import geo
from odoo.exceptions import ConcurrencyError, UserError, ValidationError
from odoo.http import request
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY
from odoo.tools import consteq
from odoo.tools.misc import hmac

from .cierre_api import ESTADOS_PARA_COBRAR
from .enlace_pago import _con_letras, cedula_valida
from .enlace_pago_vigencia import dia_y_hora
from .envio_reglas import ESTADOS_ABIERTOS, iso
from .pago_cobro import dinero

_logger = logging.getLogger(__name__)

RUTA = '/mi-compra/'
DIAS_QUE_SE_GUARDA = 180
MAX_NOMBRE = 80
MAX_CORREO = 120
# Lo que el cliente puede completar; lo demás (el celular, el precio de Uno Express) lo arregla el equipo antes.
LO_COMPLETA_EL_CLIENTE = frozenset({'nombre', 'cedula', 'correo', 'entrega', 'direccion'})
# El enlace que va en el mensaje, para ``_za_texto_de_pago`` (misma ruta de envío que el enlace de pago).
CLAVE_ENLACE = 'dcasa_compra_enlace_url'
_ENLACE_DEL_CLIENTE = re.compile(r'(?:https?://[^\s/]+)?/mi-compra/\d+/[^\s"\'<>)]*')
ENLACE_TAPADO = '[enlace del cliente]'
REPORTABLES = {'nombre': 'el nombre', 'cedula': 'la cédula o el documento'}
_NOMBRE_LIMPIO = re.compile(r"^[^\W\d_]+(?:[ .'’\-]+[^\W\d_]+)*\.?$")


def nombre_tapado(nombre):
    """«Marta Zona Pérez» → «Marta Z••• P•••»."""
    palabras = (nombre or '').split()
    return ' '.join(palabras[:1] + [f'{p[:1]}•••' for p in palabras[1:]])


def correo_tapado(correo):
    local, _arroba, dominio = (correo or '').partition('@')
    return f'{local[:1]}•••{local[-1:] if len(local) > 3 else ""}@{dominio}' if dominio else ''


def telefono_tapado(telefono):
    digitos = RSOC.solo_digitos(telefono)
    if not digitos:
        return ''
    pais = '+507 ' if len(digitos) == 8 or digitos.startswith('507') else '+'
    return f'{pais}••••-{digitos[-4:]}'


class ZaAjustesCompraCliente(models.Model):
    _inherit = 'dcasa.za.ajustes'

    cliente_completa_datos = fields.Boolean(
        'El cliente puede completar sus datos', default=False, tracking=True,
        help='Encendido: el enlace de pago sale aunque falten datos del cliente. Él lo abre sin iniciar sesión, '
             'escribe lo que falta, dice cómo se entrega, revisa el total y paga. Lo que ya está guardado lo ve '
             'tapado y no lo puede cambiar. Apagado (de fábrica): el enlace solo sale con los datos completos y los '
             'enlaces de este tipo que ya se mandaron dejan de abrir.')


class ResPartnerDeUnaCompra(models.Model):
    _inherit = 'res.partner'

    dcasa_correo_de_compra = fields.Boolean(
        'Correo para un solo pedido', readonly=True, copy=False,
        help='El cliente pidió que la factura de UN pedido le llegue a otro correo. La factura sale a su nombre; el '
             'correo de su ficha no cambió.')

    def _get_complete_name(self):
        """La factura dice el nombre del cliente, no «Ana Pérez, Ana Pérez»."""
        if self.dcasa_correo_de_compra and self.parent_id:
            return (self.sudo().parent_id.name or '').strip()
        return super()._get_complete_name()


class SaleOrderCompraCliente(models.Model):
    _inherit = 'sale.order'

    dcasa_compra_enlace = fields.Boolean(
        'Con enlace para completar datos', readonly=True, copy=False,
        help='Se le sacó al cliente el enlace para completar sus datos: su página de pago no enseña la dirección, el '
             'correo ni el celular a quien no inició sesión, y solo se cobra el total de ese momento.')
    dcasa_compra_cedula = fields.Char(
        'Documento que dio el cliente (por revisar)', readonly=True, copy=False,
        help='Ya está en la ficha de otro cliente: no se guardó en esta ni se unieron. Revisa si es la misma persona '
             '(Posibles duplicados) antes de facturar con ella.')

    def _dcasa_compra_oculta_datos(self):
        """¿La página del pedido se abre sin sesión y con un enlace que el cliente pudo reenviar?"""
        self.ensure_one()
        # La página del portal abre el pedido con el superusuario: quien la mira es el de la petición.
        quien = request.env.user if request else self.env.user
        return bool(self.sudo().dcasa_compra_enlace and quien._is_public())


class PaymentTransactionCompraCliente(models.Model):
    _inherit = 'payment.transaction'

    @api.model_create_multi
    def create(self, vals_list):
        """Nunca un pago parcial: si el equipo cambió la cotización mientras el cliente tenía abierta la ventana de
        pago, el monto de esa ventana ya no es el total y el pago no se abre."""
        transacciones = super().create(vals_list)
        for tx in transacciones:
            if tx.operation in ('refund', 'validation'):
                continue
            for orden in tx.sale_order_ids.sudo().filtered(
                    lambda o: o.dcasa_compra_enlace and o.state in ESTADOS_ABIERTOS):
                if orden.currency_id.compare_amounts(tx.amount, orden.amount_total):
                    raise ValidationError(self.env._(
                        'El total de tu pedido cambió: ahora es %s. Vuelve a abrir el enlace para revisarlo y pagar.',
                        dinero(orden.amount_total)))
        return transacciones


class EnlaceDePagoCompra(models.AbstractModel):
    _inherit = 'dcasa.enlace.pago'

    @api.private
    @api.model
    def _faltantes(self, orden):
        """Lo que el cliente dio solo para este pedido también cuenta: otro correo, o la cédula que está por revisar."""
        faltan, orden = super()._faltantes(orden), orden.sudo()
        if orden.dcasa_compra_cedula:
            faltan = [f for f in faltan if f[0] != 'cedula']
        contacto = orden.partner_invoice_id
        if contacto.dcasa_correo_de_compra and not contacto._dcasa_problema_del_correo()[0]:
            faltan = [f for f in faltan if f[0] != 'correo']
        return faltan


class CompraEnlace(models.Model):
    _name = 'dcasa.compra.enlace'
    _description = 'Enlace para que el cliente complete sus datos y pague'
    _order = 'id desc'

    sal = fields.Char(required=True, readonly=True, copy=False, groups='base.group_system')
    orden_id = fields.Many2one('sale.order', 'Pedido', required=True, readonly=True, ondelete='cascade', index=True)
    partner_id = fields.Many2one('res.partner', 'Cliente', required=True, readonly=True, ondelete='cascade')
    usuario_id = fields.Many2one('res.users', 'Lo sacó', readonly=True)
    caso_id = fields.Many2one('dcasa.za.caso', 'Caso de la Zona', readonly=True, ondelete='set null')
    conversacion_id = fields.Many2one('dcasa.conversacion', 'Chat', readonly=True, ondelete='set null')
    vence = fields.Datetime(required=True, readonly=True)
    por_asistente = fields.Boolean(
        'Lo mandó un asistente por MCP', readonly=True,
        help='Abre aunque «El cliente puede completar sus datos» esté apagado para las vendedoras.')
    # Sube con cada cambio del cliente: dos pestañas abiertas no se pisan sin avisar.
    version = fields.Integer(readonly=True, default=0)
    abierto_el = fields.Datetime('Lo abrió', readonly=True)
    toco_algo = fields.Boolean('Ya completó algo', readonly=True)
    entrega_tocada = fields.Boolean('Dijo cómo se entrega', readonly=True)
    a_pagar_el = fields.Datetime('Pasó a pagar', readonly=True)
    # Lo que puso con este enlace: eso (y solo eso) lo puede corregir él mismo.
    nombre_puesto = fields.Char(readonly=True)
    cedula_puesta = fields.Char(readonly=True)
    correo_puesto = fields.Char(readonly=True)
    casa_id = fields.Many2one('res.partner', 'La casa que marca', readonly=True, ondelete='set null')
    reportes = fields.Char('Dijo que está mal', readonly=True)

    # ------------------------------------------------------------------
    # El enlace
    # ------------------------------------------------------------------

    @api.private
    @api.model
    def _encendido(self):
        return bool(self.env['dcasa.za.ajustes'].sudo().obtener().cliente_completa_datos)

    @api.private
    @api.model
    def _sirve_para(self, orden, usuario, faltantes):
        """¿Se le puede mandar para que lo complete él? A una cotización abierta y si todo lo que falta lo puede dar el
        cliente. Lo pide una persona (con el interruptor) o un asistente por el MCP (Abrinay, 2026-12-31): a ese el
        enlace se le manda al cliente pero NUNCA se le enseña (``BrianSinElEnlaceDelCliente``), porque con él podría
        escribir la cédula por el cliente."""
        if orden.sudo().state not in ESTADOS_ABIERTOS \
                or not {codigo for codigo, _frase in faltantes} <= LO_COMPLETA_EL_CLIENTE:
            return False
        if self._por_asistente():
            return True
        return bool(self._encendido() and not usuario._brian_es_agente())

    @api.private
    @api.model
    def _por_asistente(self):
        return bool(self.env['dcasa.za.ajustes'].sudo().obtener().asistente_libre())

    @api.private
    @api.model
    def _en_corto(self, faltantes):
        """La lista para la ventana: aquí el enlace sale igual, así que la entrega se dice sin instrucciones."""
        return [self.env._('Falta decir si es envío o retiro.') if codigo == 'entrega' else frase
                for codigo, frase in faltantes]

    @api.private
    @api.model
    def _para(self, orden, usuario, caso=None, conversacion=None):
        """El enlace vigente de este pedido (el mismo cada vez: copiarlo y mandarlo dan la misma dirección) o uno
        nuevo si no hay o ya venció. Sacarlo otra vez le da las horas completas de Ajustes."""
        orden = orden.sudo()
        ahora = fields.Datetime.now()
        enlace = self.sudo().search([
            ('orden_id', '=', orden.id), ('partner_id', '=', orden.partner_id.id),
            ('vence', '>', ahora)], limit=1)
        valores = {'usuario_id': usuario.id, 'vence': self.env['dcasa.za.ajustes'].sudo().obtener()._enlace_vence()}
        if self._por_asistente():
            valores['por_asistente'] = True
        if caso:
            valores['caso_id'] = caso.id
        if conversacion:
            valores['conversacion_id'] = conversacion.id
        if enlace:
            enlace.write(valores)
        else:
            enlace = self.sudo().create({
                **valores, 'sal': secrets.token_hex(16), 'orden_id': orden.id, 'partner_id': orden.partner_id.id})
        if not orden.dcasa_compra_enlace:
            orden.dcasa_compra_enlace = True
        return enlace

    @api.private
    def _firma_del_enlace(self):
        self.ensure_one()
        return hmac(self.env(su=True), 'dcasa-compra-enlace', (self.id, self.sudo().sal))[:32]

    @api.private
    def _ruta(self):
        return f'{RUTA}{self.id}/{self._firma_del_enlace()}'

    @api.private
    def _url(self):
        return self.sudo().orden_id.get_base_url() + self._ruta()

    @api.private
    @api.model
    def _del_enlace(self, enlace_id, firma):
        """El registro de esa dirección, o vacío (sin decir por qué)."""
        enlace = self.sudo().browse(enlace_id).exists() if 0 < enlace_id < 2**31 else self.sudo().browse()
        if not enlace or not isinstance(firma, str) or not firma.isascii() or not consteq(
                enlace._firma_del_enlace(), firma):
            return self.sudo().browse()
        return enlace

    @api.private
    def _situacion(self):
        """``abierto``, ``pago`` (en curso), ``pagada``, ``confirmada``, ``caja``, ``vencida`` o ``no_sirve``."""
        self.ensure_one()
        enlace = self.sudo()
        orden = enlace.orden_id
        abre = self._encendido() or (
            enlace.por_asistente and self.env['dcasa.za.ajustes'].sudo().obtener().asistentes_mcp_libres)
        if not abre or enlace.vence < fields.Datetime.now() or orden.state == 'cancel' \
                or orden.partner_id != enlace.partner_id:
            return 'no_sirve'
        freno = self.env['dcasa.envio.reglas'].sudo()._freno(orden)
        if freno:
            return 'no_sirve' if freno == 'cerrada' else freno
        if orden.validity_date and orden.validity_date < fields.Date.context_today(orden):
            return 'vencida'
        return 'abierto'

    @api.private
    def _bajo_candado(self):
        """Todo lo que escribe pasa por aquí: el pedido bloqueado y releído. Dos pestañas (o el cliente y el equipo) van
        una detrás de la otra."""
        self.ensure_one()
        self.env.cr.execute('SELECT id FROM sale_order WHERE id = %s FOR UPDATE', [self.sudo().orden_id.id])
        self.env.invalidate_all()
        return self.sudo()

    # ------------------------------------------------------------------
    # Lo que ve el cliente (nada guardado sale entero)
    # ------------------------------------------------------------------

    @api.private
    def _faltan(self):
        """Los códigos de lo que falta para pagar. ``envio``: dijo que se lo lleven y todavía no hay precio."""
        self.ensure_one()
        orden = self.sudo().orden_id
        Reglas = self.env['dcasa.envio.reglas'].sudo()
        codigos = list(dict.fromkeys(c for c, _f in self.env['dcasa.enlace.pago'].sudo()._faltantes(orden)))
        if self.sudo().entrega_tocada and Reglas._opcion(orden) == 'domicilio' and 'direccion' not in codigos \
                and not Reglas._lineas_de_envio(orden) and not orden.dcasa_envio_aparte:
            codigos.append('envio')
        return codigos

    @api.private
    def _huella_del_pedido(self):
        """Cambia si cambia algo de lo que el cliente está aceptando: las líneas, el envío, el total o a dónde va."""
        orden = self.sudo().orden_id
        lineas = [(ln.id, ln.name, ln.product_uom_qty, ln.price_total) for ln in orden.order_line]
        crudo = json.dumps([lineas, orden.amount_total, orden.partner_shipping_id.id, orden.partner_invoice_id.id,
                            orden.carrier_id.id])
        return hashlib.sha256(crudo.encode()).hexdigest()[:20]

    @api.private
    def _ficha_del_documento(self):
        cliente = self.sudo().partner_id
        return cliente if cliente.vat or not cliente.parent_id else cliente.commercial_partner_id

    @api.private
    def _donde_tapado(self, destino):
        zona = destino._dcasa_ubic_donde() if destino._dcasa_ubic_punto() else ''
        if zona:
            return zona
        ciudad = destino.city or destino.dcasa_distrito or destino.state_id.name or ''
        calle = f'{destino.street[:4].strip()}•••' if destino.street else ''
        return ', '.join(p for p in (calle, ciudad) if p)

    @api.private
    def _como_lo_ve(self):
        """El estado para la página: qué falta, lo guardado TAPADO, las líneas y el total."""
        self.ensure_one()
        enlace = self.sudo()
        situacion = enlace._situacion()
        if situacion in ('no_sirve', 'vencida'):
            return {'situacion': situacion}
        orden, cliente = enlace.orden_id, enlace.partner_id
        faltan = enlace._faltan()
        edita = situacion == 'abierto'
        # Un pago que ya salió hacia el banco: ni se edita ni se paga otra vez. Uno a medio abrir se puede retomar.
        en_camino = situacion == 'pago' and bool(orden.transaction_ids.filtered(
            lambda tx: tx.state in ('pending', 'authorized', 'done')))
        ficha = enlace._ficha_del_documento()
        contacto = orden.partner_invoice_id
        otro_correo = contacto.dcasa_correo_de_compra
        documento = orden.dcasa_compra_cedula or ficha.vat
        como = self.env['dcasa.envio.reglas'].sudo()._orden_como_dict(orden)
        destino = orden.partner_shipping_id or cliente
        no_vamos = bool(orden._dcasa_no_vamos())
        aparte = no_vamos or orden._dcasa_aparte_por_confirmar()
        lineas = orden.order_line.filtered(lambda ln: not ln.display_type and not ln._dcasa_es_envio())
        return {
            'situacion': situacion, 'version': enlace.version, 'huella': enlace._huella_del_pedido(),
            'faltan': faltan, 'aparte': aparte, 'no_vamos': no_vamos, 'edita': edita, 'pago_en_camino': en_camino,
            # Ya estaba todo cuando lo abrió: directo a pagar, como siempre.
            'directo': bool(edita and not faltan and not aparte and not enlace.toco_algo),
            'puede_pagar': bool(not faltan and not aparte and not en_camino
                                and situacion in ('abierto', 'confirmada', 'pago')),
            'saludo': RS.primer_nombre(cliente.name),
            'datos': {
                'nombre': {'falta': 'nombre' in faltan, 'valor': '' if 'nombre' in faltan
                           else nombre_tapado(cliente.name), 'edita': bool(edita and enlace._puede_nombre())},
                'cedula': {'falta': 'cedula' in faltan, 'valor': '' if 'cedula' in faltan
                           else I.enmascarada(documento), 'tipo': I.etiqueta(documento, ficha.dcasa_tipo_id),
                           'edita': bool(edita and enlace._puede_cedula())},
                'correo': {'falta': 'correo' in faltan, 'valor': '' if 'correo' in faltan
                           else correo_tapado(contacto.email if otro_correo else cliente.email),
                           'edita': edita, 'solo_este_pedido': bool(otro_correo)},
                'celular': {'valor': telefono_tapado(cliente.phone or destino.phone)},
            },
            'entrega': {
                'opcion': como['opcion'], 'nombre': como['nombre'], 'precio': enlace._precio_del_envio(orden, como),
                'donde': enlace._donde_tapado(destino) if como['opcion'] not in ('', 'retiro') else '',
                'retiro': bool(self.env['dcasa.za.caso'].sudo()._za_metodo_retiro()),
                'falta': bool({'entrega', 'direccion', 'envio'} & set(faltan)),
            },
            'vence': dia_y_hora(enlace.vence),
            'pedido': {
                'numero': orden.name, 'total': dinero(orden.amount_total),
                'itbms': bool(orden.amount_tax),
                'lineas': [{'cantidad': f'{ln.product_uom_qty:g}', 'nombre': enlace._nombre_de_linea(ln),
                            'total': dinero(ln.price_total)} for ln in lineas]},
        }

    @api.private
    @api.model
    def _precio_del_envio(self, orden, como):
        """El envío como se le dice al cliente: «$18.50», «Sin envío», «Se cotiza aparte»… (siempre con centavos)."""
        monto = sum(self.env['dcasa.envio.reglas'].sudo()._lineas_de_envio(orden).mapped('price_total'))
        return dinero(monto) if monto > 0 and como['opcion'] != 'retiro' else como['precio_texto']

    @api.private
    @api.model
    def _nombre_de_linea(self, linea):
        if linea.product_id and not linea.price_total < 0:
            return linea.product_id.with_context(display_default_code=False).display_name
        return (linea.name or '').split('\n')[0]

    # ------------------------------------------------------------------
    # Avisarle a quien lo atiende
    # ------------------------------------------------------------------

    @api.private
    def _avisar(self, texto, tarea=None):
        """Una nota en el pedido, la línea del sistema en su chat (o en el libro del caso) y, si hay que hacer algo, una
        tarea para quien le sacó el enlace. Un aviso que falla nunca frena la compra."""
        self.ensure_one()
        enlace = self.sudo()
        try:
            with self.env.cr.savepoint():
                orden = enlace.orden_id
                orden.message_post(body=texto, subtype_xmlid='mail.mt_note')
                usuario = enlace.usuario_id
                chat = enlace.conversacion_id or enlace.caso_id.conversacion_id
                if chat:
                    chat._notificar_panel('mensaje', chat._aviso(texto))
                if enlace.caso_id:
                    self.env['dcasa.za.evento']._anotar(enlace.caso_id, 'nota', 'pantalla', texto, usuario,
                                                        datos={'orden_id': orden.id})
                # La tarea es para una persona: la cuenta de un agente de IA solo si no hay nadie más.
                candidatos = [u for u in (enlace.caso_id.persona_id, usuario, orden.user_id)
                              if u and u.active and not u.share]
                responsable = next(iter(sorted(
                    candidatos, key=self.env['dcasa.za.caso']._za_es_agente_de_ia)), None)
                if tarea and responsable:
                    orden.with_context(mail_activity_quick_update=True).activity_schedule(
                        'mail.mail_activity_data_todo', user_id=responsable.id, summary=tarea, note=texto)
        except (ConcurrencyError, *PG_CONCURRENCY_EXCEPTIONS_TO_RETRY):
            raise
        except Exception:   # noqa: BLE001 — el aviso es un extra
            _logger.exception('Compra: no se pudo avisar del enlace %s.', enlace.id)

    @api.private
    def _toco(self, **valores):
        self.sudo().write({**valores, 'version': self.sudo().version + 1, 'toco_algo': True})

    # ------------------------------------------------------------------
    # «Tus datos»
    # ------------------------------------------------------------------

    @api.private
    def _puede_nombre(self):
        enlace = self.sudo()
        nombre = enlace.partner_id.name
        return bool(RS.falta_el_nombre(nombre) or (enlace.nombre_puesto and enlace.nombre_puesto == nombre))

    @api.private
    def _puede_cedula(self):
        enlace = self.sudo()
        ficha = enlace._ficha_del_documento()
        return bool(not (ficha.vat or '').strip() or not cedula_valida(ficha.vat, ficha.dcasa_tipo_id)
                    or (enlace.cedula_puesta and enlace.cedula_puesta == ficha.vat))

    @api.private
    def _guardar_datos(self, cuerpo):
        """``{ok, errores: {campo: {mensaje, sugerencia?}}, estado}``. Lo que está bien se guarda aunque otra cosa esté
        mal: si se va a la mitad, eso ya quedó."""
        enlace = self._bajo_candado()
        no = enlace._no_se_edita(cuerpo)
        if no:
            return no
        errores = {}
        for campo in ('nombre', 'cedula', 'correo'):
            valor = cuerpo.get(campo)
            if isinstance(valor, str) and valor.strip():
                error = getattr(enlace, f'_poner_{campo}')(valor, cuerpo)
                if error:
                    errores[campo] = error if isinstance(error, dict) else {'mensaje': error}
        faltan = enlace._faltan()
        vacios = {'nombre': self.env._('Escribe tu nombre y tu apellido.'), 'cedula': I.mensaje(
            self.env, 'vacio', para_cliente=True), 'correo': self.env._('Escribe tu correo: ahí te llega tu factura.')}
        for campo, mensaje in vacios.items():
            if campo in faltan and campo not in errores:
                errores[campo] = {'mensaje': mensaje}
        return {'ok': not errores, 'errores': errores, 'estado': enlace._como_lo_ve()}

    @api.private
    def _no_se_edita(self, cuerpo):
        """La respuesta si ya no se puede editar o si cambió en otra pestaña; si no, ``None``."""
        estado = self._como_lo_ve()
        if estado['situacion'] != 'abierto':
            return {'ok': False, 'errores': {}, 'cerrado': True, 'estado': estado}
        if cuerpo.get('version') != estado['version']:
            return {'ok': False, 'errores': {}, 'estado': estado, 'aviso': self.env._(
                'Esto cambió en otra ventana. Revisa cómo quedó y sigue.')}
        return None

    @api.private
    def _poner_nombre(self, valor, _cuerpo):
        enlace = self.sudo()
        if not enlace._puede_nombre():
            return None   # alguien del equipo ya lo puso: manda lo guardado
        nombre = geo.texto_corto(valor, MAX_NOMBRE + 1)
        if len(nombre) > MAX_NOMBRE or not _NOMBRE_LIMPIO.match(nombre):
            return self.env._('Escribe solo tu nombre y tu apellido, con letras.')
        if RS.falta_el_nombre(nombre):
            return self.env._('Escribe tu nombre y tu apellido.')
        cliente = enlace.partner_id
        antes = cliente.name
        if nombre != antes:
            cliente.write({'name': nombre})
            enlace._toco(nombre_puesto=cliente.name)
            enlace._avisar(self.env._('El cliente completó su nombre con el enlace: %(ahora)s (antes: «%(antes)s»).',
                                      ahora=cliente.name, antes=antes or '—'))
        return None

    @api.private
    def _poner_cedula(self, valor, cuerpo):
        enlace = self.sudo()
        if not enlace._puede_cedula():
            return None
        tipo = cuerpo.get('tipo') if cuerpo.get('tipo') in I.NOMBRES else None
        datos = I.revisar(valor, tipo)
        if not datos['ok']:
            return I.mensaje(self.env, datos['codigo'], tipo, para_cliente=True)
        ficha, orden = enlace._ficha_del_documento(), enlace.orden_id
        antes = (ficha.vat or '').strip()
        if datos['valor'] in (antes, orden.dcasa_compra_cedula):
            return None
        # Ya había una, escrita sin guiones: el cliente pone los guiones, no otro número.
        if antes and antes != enlace.cedula_puesta and I.revisar(antes)['codigo'] == 'sin_guiones' \
                and not I.solo_cambian_los_guiones(antes, datos['valor']):
            enlace._reportar('cedula')
            return self.env._('No es la misma que tenemos. Ya le avisamos a quien te atiende: escríbenos por el chat.')
        otra = enlace._de_otra_ficha(ficha, datos['valor'])
        if not otra:
            valores = {'vat': datos['valor'], 'dcasa_tipo_id': datos['tipo']}
            # Con la factura electrónica encendida, el DV pide además la ubicación de la DGI: lo completa el equipo.
            if datos['dv'] and not ficha.l10n_pa_dv and not enlace._fe_encendida():
                valores['l10n_pa_dv'] = datos['dv']
            try:
                with self.env.cr.savepoint():
                    ficha.write(valores)
            except ValidationError:   # otra ficha la guardó en este mismo momento
                otra = enlace._de_otra_ficha(ficha, datos['valor']) or True
        if otra:
            enlace._cedula_por_revisar(datos, otra)
            return None
        if orden.dcasa_compra_cedula:
            orden.dcasa_compra_cedula = False
        enlace._toco(cedula_puesta=ficha.vat)
        detalle = self.env._(' Es poco común: revísala.') if datos['aviso'] else ''
        if datos['tipo'] == 'pasaporte':
            detalle += self.env._(' Es un pasaporte: pon su país en la ficha.')
        if datos['dv'] and 'l10n_pa_dv' not in valores:
            detalle += self.env._(' Dio también el DV %s.', datos['dv'])
        enlace._avisar(self.env._('El cliente completó su documento con el enlace: %(tipo)s %(valor)s.%(detalle)s',
                                  tipo=I.NOMBRES[datos['tipo']], valor=datos['valor'], detalle=detalle))
        return None

    @api.private
    def _fe_encendida(self):
        empresa = self.sudo().orden_id.company_id
        return bool('l10n_pa_fe_activo' in empresa._fields and empresa._l10n_pa_fe_operando())

    @api.private
    def _de_otra_ficha(self, ficha, valor):
        """La OTRA ficha que ya tiene ese documento (también una persona con cuenta en la tienda), o vacío. Nunca se le
        dice al cliente."""
        for forma in I.variantes(valor):
            otra = ficha._dcasa_otra_ficha('ruc', forma) or ficha._dcasa_duena_del_dato(ruc=forma)
            if otra and otra != ficha:
                return otra
        return ficha.browse()

    @api.private
    def _cedula_por_revisar(self, datos, otra):
        """Ya es de otra ficha: el pedido la guarda aparte, la compra sigue y la persona lo revisa."""
        enlace = self.sudo()
        enlace.orden_id.dcasa_compra_cedula = datos['valor']
        enlace._toco()
        de_quien = otra.display_name if isinstance(otra, models.BaseModel) else self.env._('otra ficha')
        enlace._avisar(self.env._(
            'El cliente dio el documento %(valor)s, que ya está en la ficha de «%(otra)s». No se guardó en la suya ni '
            'se unieron, y a él no se le dijo nada. Si paga así, su factura sale a su nombre sin cédula. Revisa si es '
            'la misma persona (Socios › Posibles duplicados).', valor=datos['valor'], otra=de_quien),
            tarea=self.env._('Cédula repetida: revisar'))

    @api.private
    def _leer_correo(self, valor, seguro):
        """``(correo, raro, error)``: el correo limpio, si es de un dominio raro que él confirmó, o qué está mal."""
        cliente = self.sudo().partner_id
        correo = geo.texto_corto(valor, MAX_CORREO + 1).lower()
        codigo, sugerencia = ('formato', None) if len(correo) > MAX_CORREO else B.problema_del_correo(correo)
        raro = codigo == 'dedo' and seguro == correo
        error = None
        if codigo and not raro:
            if sugerencia:
                error = {'mensaje': self.env._('¿Quisiste decir %s?', sugerencia), 'sugerencia': sugerencia,
                         'seguro': codigo == 'dedo'}
            else:
                error = self.env._('Escribe tu correo de verdad: ahí te llega tu factura.') if codigo == 'relleno' \
                    else self.env._('Revisa tu correo. Debe verse así: nombre@gmail.com')
        elif not raro:
            correo = B.correo_limpio(correo)
        if not error and correo in cliente._dcasa_correos_del_equipo(excepto=cliente):
            error = self.env._('Ese correo es de la tienda: escribe el tuyo.')
        return correo, raro, error

    @api.private
    def _poner_correo(self, valor, cuerpo):
        enlace = self.sudo()
        cliente, orden = enlace.partner_id, enlace.orden_id
        correo, raro, error = enlace._leer_correo(valor, cuerpo.get('correo_seguro'))
        if error:
            return error
        valores = {'email': correo, 'dcasa_correo_revisado': raro}
        guardado = (cliente.email or '').strip().lower()
        if correo == guardado:   # vuelve al de su ficha
            if orden.partner_invoice_id.dcasa_correo_de_compra:
                orden.partner_invoice_id = cliente
                enlace._toco()
            if raro and not cliente.dcasa_correo_revisado:
                cliente.dcasa_correo_revisado = True
                enlace._toco()
            return None
        libre = not guardado or cliente._dcasa_problema_del_correo()[0] or enlace.correo_puesto == guardado
        if libre and not cliente._dcasa_otra_ficha('correo', correo) \
                and cliente._dcasa_duena_del_dato(correo=correo) in (cliente, cliente.browse()):
            cliente.write(valores)
            if orden.partner_invoice_id.dcasa_correo_de_compra:
                orden.partner_invoice_id = cliente
            enlace._toco(correo_puesto=correo)
            enlace._avisar(self.env._('El cliente completó su correo con el enlace: %s.', correo))
            return None
        # Ya tenía uno (o ese es de otra ficha, y no se le dice): solo para este pedido.
        contacto = orden.partner_invoice_id
        if contacto.dcasa_correo_de_compra:
            if contacto.email != correo:
                contacto.write(valores)
                enlace._toco()
        else:
            orden.partner_invoice_id = self.env['res.partner'].sudo().with_context(**{SIN_DUPLICADOS: True}).create({
                **valores, 'parent_id': cliente.id, 'type': 'other', 'name': cliente.name,
                'dcasa_correo_de_compra': True, 'phone': cliente.phone, 'street': cliente.street,
                'street2': cliente.street2, 'city': cliente.city, 'state_id': cliente.state_id.id,
                'country_id': cliente.country_id.id})
            enlace._toco()
        enlace._avisar(self.env._('El cliente pidió que la factura de este pedido le llegue a %s. El correo de su '
                                  'ficha no cambió.', correo))
        return None

    # ------------------------------------------------------------------
    # «Tu entrega»
    # ------------------------------------------------------------------

    @api.private
    def _poner_entrega(self, cuerpo):
        """``opcion``: ``retiro`` (el total se pone al día) o ``mapa`` (devuelve ``ir``: el mapa de Juan, que al
        confirmar vuelve a esta página)."""
        enlace = self._bajo_candado()
        no = enlace._no_se_edita(cuerpo)
        if no:
            return no
        orden, opcion = enlace.orden_id, cuerpo.get('opcion')
        if opcion == 'retiro':
            antes = orden.amount_total
            try:
                with self.env.cr.savepoint():
                    # El mismo camino que «¿Cómo se entrega?» del equipo: su candado y sus frenos.
                    self.env['dcasa.envio.reglas'].sudo()._decidir(orden, 'retiro')
            except UserError:
                return {'ok': False, 'estado': enlace._como_lo_ve(), 'errores': {'entrega': {'mensaje': self.env._(
                    'Por ahora no se puede escoger retiro aquí. Escríbenos por el chat y lo arreglamos.')}}}
            enlace._toco(entrega_tocada=True)
            enlace._avisar(self.env._('El cliente escogió retirar en la tienda. Total: %(ahora)s (antes %(antes)s).',
                                      ahora=dinero(orden.amount_total), antes=dinero(antes)))
            return {'ok': True, 'errores': {}, 'estado': enlace._como_lo_ve()}
        if opcion != 'mapa':
            return {'ok': False, 'estado': enlace._como_lo_ve(), 'errores': {
                'entrega': {'mensaje': self.env._('Escoge cómo te lo entregamos.')}}}
        if enlace._envio_de_una_persona():
            enlace._avisar(self.env._('El cliente quiere otra dirección, pero el precio del envío lo puso una persona: '
                                      'no se cambió nada. Escríbele.'), tarea=self.env._('Quiere cambiar la dirección'))
            return {'ok': False, 'estado': enlace._como_lo_ve(), 'errores': {'entrega': {'mensaje': self.env._(
                'El precio de tu envío lo acordaste con la tienda. Ya le avisamos a quien te atiende: escríbenos por '
                'el chat para cambiar la dirección.')}}}
        return {'ok': True, 'errores': {}, 'ir': enlace._enlace_del_mapa()}

    @api.private
    def _envio_de_una_persona(self):
        """¿Ya hay una dirección completa con un envío cuyo precio puso una persona? Otra dirección dejaría ese precio
        para un lugar que nadie cotizó."""
        orden = self.sudo().orden_id
        Reglas = self.env['dcasa.envio.reglas'].sudo()
        if Reglas._opcion(orden) not in ('domicilio', 'uno_express') or 'direccion' in self._faltan():
            return False
        return any(ln._dcasa_envio_ajeno() and ln.price_unit > 0 for ln in Reglas._lineas_de_envio(orden))

    @api.private
    def _enlace_del_mapa(self):
        """La página del mapa de Juan (``/u/<secreto>``) para este pedido. Una dirección ya guardada nunca se pisa: la
        nueva es una dirección aparte del cliente."""
        enlace = self.sudo()
        orden, cliente = enlace.orden_id, enlace.partner_id
        destino = orden.partner_shipping_id or cliente
        Mapa = self.env['dcasa.ubicacion.enlace'].sudo()
        vacia = not (_con_letras(destino.street, 4) or destino.dcasa_referencia or destino.street2
                     or destino._dcasa_ubic_punto())
        propia = enlace.casa_id and enlace.casa_id.parent_id == cliente and enlace.casa_id
        if vacia and destino.commercial_partner_id == cliente.commercial_partner_id:
            mapa, url = Mapa._crear(destino, orden=orden, creado_por='pedido')
        elif propia and (propia == destino or not propia._dcasa_ubic_punto()):
            mapa, url = Mapa._crear(propia, orden=orden, creado_por='pedido')
        else:
            mapa, url = Mapa._crear(cliente, orden=orden, creado_por='pedido', para_otra_casa=True)
        mapa.dcasa_compra_id = enlace
        if enlace.casa_id != mapa.partner_id:
            enlace.casa_id = mapa.partner_id
        return '/u/' + url.rsplit('/u/', 1)[1]

    @api.private
    def _casa_marcada(self, casa):
        """Marcó su casa en el mapa: el pedido va ahí y el envío (y el total) se ponen al día antes de pagar."""
        enlace = self.sudo()
        orden = enlace.orden_id
        Reglas = self.env['dcasa.envio.reglas'].sudo()
        antes = orden.amount_total
        if not _con_letras(casa.street, 4):
            casa.street = casa.dcasa_ubic_direccion_mapa or casa.dcasa_barriada or casa.dcasa_corregimiento \
                or self.env._('Ubicación marcada en el mapa')
        a_mano = any(ln._dcasa_envio_ajeno() and ln.price_unit > 0 for ln in Reglas._lineas_de_envio(orden))
        if Reglas._opcion(orden) in ('ferguson', 'uno_express') or a_mano:
            # La entrega y su precio ya los decidió el equipo: solo faltaba la dirección.
            orden = Reglas._tocable(orden)
            if orden.partner_shipping_id != casa:
                orden.partner_shipping_id = casa
        else:
            # El mismo camino que «¿Cómo se entrega?» del equipo: su candado, sus frenos y el total al día.
            Reglas._decidir(orden, 'domicilio', ficha=casa, forzar=True)
        enlace._toco(entrega_tocada=True)
        texto = self.env._('El cliente marcó su casa con el enlace: %(donde)s. Total: %(ahora)s (antes %(antes)s).',
                           donde=casa._dcasa_ubic_donde() or self.env._('sin zona en la tabla'),
                           ahora=dinero(orden.amount_total), antes=dinero(antes))
        if orden._dcasa_no_vamos():
            enlace._avisar(texto + ' ' + self.env._(
                'A esa zona no vamos (Envíos › A dónde no vamos): no puede pagar con entrega a domicilio. Ofrécele '
                'retirar en la tienda.'), tarea=self.env._('Ofrecerle el retiro en la tienda'))
        elif orden._dcasa_aparte_por_confirmar():
            enlace._avisar(texto + ' ' + self.env._(
                'Su zona no tiene tarifa: no puede pagar hasta que le pongas el precio del envío o confirmes que se '
                'cobra sin él en «Enlace de pago».'), tarea=self.env._('Poner el precio del envío'))
        elif 'envio' in enlace._faltan():
            enlace._avisar(texto + ' ' + self.env._('No se pudo sumar el envío: ponlo tú para que pueda pagar.'),
                           tarea=self.env._('Poner el precio del envío'))
        else:
            enlace._avisar(texto)

    # ------------------------------------------------------------------
    # «Esto está mal» y pagar
    # ------------------------------------------------------------------

    @api.private
    def _reportar(self, dato):
        """Avisa una sola vez por dato: tocarlo muchas veces no llena de tareas a nadie."""
        enlace = self.sudo()
        ya = set((enlace.reportes or '').split(',')) - {''}
        if dato in ya:
            return
        enlace.reportes = ','.join(sorted(ya | {dato}))
        enlace._avisar(self.env._('El cliente dice que %s que tenemos guardado está mal. Pregúntale y corrígelo en su '
                                  'ficha.', self.env._(REPORTABLES[dato])), tarea=self.env._('Dato mal: revisar'))

    @api.private
    def _esta_mal(self, cuerpo):
        enlace = self._bajo_candado()
        dato = cuerpo.get('dato')
        if dato not in REPORTABLES or enlace._situacion() in ('no_sirve', 'vencida'):
            return {'ok': False}
        enlace._reportar(dato)
        return {'ok': True}

    @api.private
    def _agotados(self):
        """Lo que lee el cliente si algo de su cotización ya no está en bodega, o ``None``. Avisa aquí mismo y no con
        ``_dcasa_enlace_frenar_agotados``: ese escribe la venta por otra conexión y esperaría para siempre el candado
        que ya tiene esta."""
        enlace = self.sudo()
        orden = enlace.orden_id
        if not self.env['dcasa.za.ajustes'].sudo().obtener().enlace_pago_frenar_agotados:
            return None
        faltan = orden._dcasa_enlace_agotados()
        if not faltan:
            return None
        try:
            with self.env.cr.savepoint():
                orden._dcasa_enlace_escribir_aviso([(p.display_name, pide, libres) for p, pide, libres in faltan])
        except (ConcurrencyError, *PG_CONCURRENCY_EXCEPTIONS_TO_RETRY):
            raise
        except Exception:   # noqa: BLE001 — el aviso es un extra
            _logger.exception('Compra: no se pudo avisar que algo de %s se agotó.', orden.name)
        return orden._dcasa_enlace_mensaje_agotado(faltan)

    @api.private
    def _pagar(self, cuerpo):
        """``{ok, ir}``: la página de pago de siempre, por el total. Si algo de lo que aceptó cambió (el equipo tocó la
        cotización), no pasa: devuelve el total nuevo para que lo vea primero."""
        enlace = self._bajo_candado()
        estado, orden = enlace._como_lo_ve(), enlace.orden_id
        if not estado.get('puede_pagar'):
            return {'ok': False, 'errores': {}, 'estado': estado}
        if cuerpo.get('huella') != estado['huella']:
            return {'ok': False, 'errores': {}, 'estado': estado, 'cambio': True, 'aviso': self.env._(
                'Tu pedido cambió: el total ahora es %s. Revísalo y toca «Pagar» otra vez.',
                estado['pedido']['total'])}
        agotados = enlace._agotados()
        if agotados:
            return {'ok': False, 'errores': {}, 'estado': estado, 'aviso': agotados}
        Pago = self.env['dcasa.enlace.pago'].sudo()
        try:
            with self.env.cr.savepoint():
                if estado['situacion'] != 'pago':
                    Pago._exigir_cobrable(orden)
                url = Pago._url_de_pago(orden, vence=enlace.vence)
        except UserError:
            return {'ok': False, 'errores': {}, 'estado': estado, 'aviso': self.env._(
                'Ahora mismo no se puede pagar en línea. Escríbenos por el chat y te ayudamos.')}
        if not enlace.a_pagar_el:
            enlace.a_pagar_el = fields.Datetime.now()
            if enlace.toco_algo:
                enlace._avisar(self.env._('El cliente completó sus datos y pasó a pagar %s.',
                                          dinero(orden.amount_total)))
        self.env['dcasa.envio.reglas'].sudo()._tiene_el_enlace(orden)
        return {'ok': True, 'ir': url[len(orden.get_base_url()):]}

    # ------------------------------------------------------------------
    # Lo que ve el equipo
    # ------------------------------------------------------------------

    @api.private
    def _avance(self):
        """En qué va el cliente, para la ventana del enlace."""
        self.ensure_one()
        enlace = self.sudo()
        if enlace.a_pagar_el:
            texto = self.env._('El cliente ya completó sus datos y pasó a pagar.')
        elif enlace.toco_algo:
            texto = self.env._('El cliente empezó a completar sus datos. Todavía falta lo de la lista.')
        elif enlace.abierto_el:
            texto = self.env._('El cliente abrió el enlace y todavía no ha completado nada.')
        else:
            texto = ''
        texto = ' '.join(p for p in (texto, self.env._('Vale hasta %s.', dia_y_hora(enlace.vence))) if p)
        return {'texto': texto, 'abierto': iso(enlace.abierto_el), 'vence': iso(enlace.vence)}

    @api.autovacuum
    def _gc_enlaces_viejos(self):
        self.sudo().search([('vence', '<', fields.Datetime.now() - timedelta(days=DIAS_QUE_SE_GUARDA))]).unlink()


class UbicacionEnlaceDeLaCompra(models.Model):
    _inherit = 'dcasa.ubicacion.enlace'

    dcasa_compra_id = fields.Many2one('dcasa.compra.enlace', 'Desde la página de su compra', readonly=True,
                                      ondelete='set null', index='btree_not_null')

    def _url_de_vuelta(self):
        """Al terminar vuelve a revisar su compra, no a la página del pedido."""
        compra = self.sudo().dcasa_compra_id
        return compra._ruta() if compra else super()._url_de_vuelta()

    def _confirmar(self, lat, lon, origen, **opciones):
        compra = self.sudo().dcasa_compra_id
        if not compra:
            return super()._confirmar(lat, lon, origen, **opciones)
        compra._bajo_candado()
        if compra._situacion() != 'abierto':
            raise UbicacionInvalida(self.env._('Tu pedido ya no se puede cambiar aquí: escríbenos por el chat.'),
                                    'cerrado')
        if compra._envio_de_una_persona():
            raise UbicacionInvalida(self.env._('El precio de tu envío lo acordaste con la tienda: escríbenos por el '
                                               'chat para cambiar la dirección.'), 'cerrado')
        try:
            with self.env.cr.savepoint():
                zona = super()._confirmar(lat, lon, origen, **opciones)
                compra._casa_marcada(self.sudo().partner_id)
        except UbicacionInvalida:
            raise
        except UserError as error:
            _logger.warning('Compra: la casa del enlace %s no se pudo poner en el pedido: %s', compra.id, error)
            raise UbicacionInvalida(self.env._('No pudimos poner esa dirección en tu pedido: escríbenos por el chat.'),
                                    'cerrado') from None
        return zona


# ----------------------------------------------------------------------
# Las dos puertas del equipo
# ----------------------------------------------------------------------

class ZaCasoCompraCliente(models.Model):
    _inherit = 'dcasa.za.caso'

    @api.private
    @api.model
    def _za_texto_de_pago(self, orden, como):
        url = self.env.context.get(CLAVE_ENLACE)
        if como == 'web' and url:
            return self.env._('Completa aquí los datos que faltan de tu pedido %(numero)s y págalo directo, sin crear '
                              'cuenta: %(enlace)s', numero=orden.sudo().name, enlace=url), [url]
        return super()._za_texto_de_pago(orden, como)

    @api.private
    @api.model
    def _za_enviar_pago(self, caso_id, orden_id, como, usuario, brian_accion=None):
        """Por el MCP y con datos que faltan: sale el enlace para que los ponga el cliente, no un rechazo."""
        Compra = self.env['dcasa.compra.enlace']
        if como == 'web' and not self.env.context.get(CLAVE_ENLACE) and Compra._por_asistente():
            caso = self._za_caso_para(caso_id)
            orden = self._za_orden_del_caso(caso, orden_id, estados=ESTADOS_PARA_COBRAR)
            Reglas = self.env['dcasa.enlace.pago']
            faltantes = Reglas._faltantes(orden)
            if faltantes and Compra._sirve_para(orden, usuario, faltantes):
                self._za_exigir_que_no_sea_ajena(caso, orden)
                self._za_exigir_cobrable(orden)
                sin_tarifa = Reglas._aviso_sin_tarifa(orden)
                if sin_tarifa:
                    raise UserError(self.env._('%s Una persona tiene que confirmarlo antes: no se mandó nada.',
                                               sin_tarifa))
                enlace = Compra._para(orden, usuario, caso=caso)
                envio = super(ZaCasoCompraCliente, self.with_context(**{CLAVE_ENLACE: enlace._url()}))._za_enviar_pago(
                    caso_id, orden_id, como, usuario, brian_accion=brian_accion)
                if envio.get('conversacion_id'):
                    enlace.exists().sudo().conversacion_id = envio['conversacion_id']
                return {**envio, 'completa_cliente': Compra._en_corto(faltantes)}
        return super()._za_enviar_pago(caso_id, orden_id, como, usuario, brian_accion=brian_accion)

    @api.private
    @api.model
    def _za_enlace_que_completa(self, caso, orden, usuario, respuesta, enviar=False, confirmado=False,
                                brian_accion=None):
        """Faltan datos: con el interruptor, el enlace para que los complete el cliente. ``None``: como siempre."""
        Reglas, Compra = self.env['dcasa.enlace.pago'], self.env['dcasa.compra.enlace']
        faltantes = Reglas._faltantes(orden)
        if not Compra._sirve_para(orden, usuario, faltantes):
            return None
        respuesta = {**respuesta, 'listo': False, 'faltan': Compra._en_corto(faltantes), 'completa_cliente': True,
                     'enlace': None}
        if confirmado:
            self.env['dcasa.envio.reglas']._confirmar_aparte(orden, usuario)
        if orden._dcasa_aparte_por_confirmar() or (enviar and not confirmado):
            sin_tarifa = Reglas._aviso_sin_tarifa(orden)
            if sin_tarifa:
                return {**respuesta, 'confirmar': sin_tarifa}
        self._za_marcar_venta(caso, orden)
        enlace = Compra._para(orden, usuario, caso=caso)
        respuesta.update(enlace=enlace._url(), avance=enlace._avance())
        if not enviar:
            return respuesta
        envio = self.with_context(**{CLAVE_ENLACE: enlace._url()})._za_enviar_pago(
            caso.id, orden.id, 'web', usuario, brian_accion=brian_accion)
        if envio.get('conversacion_id'):
            enlace.exists().sudo().conversacion_id = envio['conversacion_id']
        return {**respuesta, 'enviado': bool(envio.get('enviado')), 'programado': bool(envio.get('programado')),
                'programado_para': envio.get('programado_para'), 'ya_estaba': bool(envio.get('ya_estaba'))}


class ConversacionCompraCliente(models.Model):
    _inherit = 'dcasa.conversacion'

    @api.private
    @api.model
    def _enlace_que_completa(self, conv, orden, respuesta, enviar=False, confirmado=False, tomar_de=None):
        """Lo mismo para la vendedora en su chat (con su interruptor de siempre ya comprobado)."""
        Reglas, Compra = self.env['dcasa.enlace.pago'], self.env['dcasa.compra.enlace']
        usuario, faltantes = self.env.user, Reglas._faltantes(orden)
        if not Compra._sirve_para(orden, usuario, faltantes):
            return None
        respuesta = {**respuesta, 'listo': False, 'faltan': Compra._en_corto(faltantes), 'completa_cliente': True,
                     'enlace': None}
        if confirmado:
            self.env['dcasa.envio.reglas']._confirmar_aparte(orden, usuario)
        if orden._dcasa_aparte_por_confirmar() or (enviar and not confirmado):
            sin_tarifa = Reglas._aviso_sin_tarifa(orden)
            if sin_tarifa:
                return {**respuesta, 'confirmar': sin_tarifa}
        enlace = Compra._para(orden, usuario, conversacion=conv)
        url = enlace._url()
        respuesta.update(enlace=url, avance=enlace._avance())
        if not enviar:
            return respuesta
        texto, _esencial = self.env['dcasa.za.caso'].with_context(**{CLAVE_ENLACE: url})._za_texto_de_pago(orden, 'web')
        self.env['dcasa.envio.reglas']._tiene_el_enlace(orden)
        if self._enlace_ya_salio(conv, texto):
            return {**respuesta, 'ya_estaba': True}
        enviado = self.with_context(**RQ.con_material()).enviar_respuesta(conv.id, texto, tomar_de=tomar_de)
        self._anotar_enlace(conv, orden, self.env._(
            'Le mandó el enlace para completar sus datos y pagar %s desde Conversaciones.', orden.name))
        return {**respuesta, 'enviado': bool(enviado.get('enviado')), 'programado': bool(enviado.get('programado')),
                'mensaje': enviado.get('mensaje'), 'conversacion': enviado.get('conversacion')}


def _tapar_enlaces(valor):
    """El resultado de una herramienta sin las direcciones ``/mi-compra/…`` (en cualquier texto, a cualquier nivel)."""
    if isinstance(valor, str):
        return _ENLACE_DEL_CLIENTE.sub(ENLACE_TAPADO, valor)
    if isinstance(valor, dict):
        return {clave: _tapar_enlaces(v) for clave, v in valor.items()}
    if isinstance(valor, (list, tuple)):
        return [_tapar_enlaces(v) for v in valor]
    return valor


class BrianSinElEnlaceDelCliente(models.AbstractModel):
    _inherit = 'brian.herramientas'

    @api.model
    def _correr(self, spec, argumentos, accion):
        """Ninguna herramienta le enseña a un asistente el enlace donde el cliente pone sus datos: ni al mandarlo, ni al
        leer después la conversación, el caso o la bitácora."""
        return _tapar_enlaces(super()._correr(spec, argumentos, accion))
