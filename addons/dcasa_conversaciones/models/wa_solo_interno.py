"""«Solo interno» (Ajustes de Juan, APAGADO de fábrica): por el QR no sale nada a quien no esté en el directorio.

El candado está en ``dcasa.juan.cliente._llamar``, por donde pasa TODO lo que Odoo le pide al Worker que mande: la Zona,
Sofía, Conversaciones, facturas, cotizaciones, fotos, programados, reintentos y herramientas del MCP. Lo demás de
este archivo solo lo dice antes y con mejores palabras (que la persona vea «usa el WhatsApp oficial» al escribir y no
un envío fallido). En el Worker, Juan tampoco contesta por ahí (``juan/src/motor/conversacion.ts``).

Quien escribe al QR y no es del equipo recibe una vez al día el enlace al WhatsApp oficial; su mensaje queda en
Conversaciones y se le pasa a una persona, como cuando Juan pasa un cliente.
"""
import logging

from odoo import api, fields, models
from odoo.exceptions import ConcurrencyError, UserError, ValidationError
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY

from .seguimiento_qr import CANAL_QR
from .wa_interno import GRUPOS_DEL_DIRECTORIO, exigir_gerencia_persona
from .wa_interno_mensaje import CLAVE_PERMISO_QR, PERMISO_OFICIAL

_logger = logging.getLogger(__name__)

CAMPOS_INTERNOS = ('qr_interno_activo', 'qr_solo_interno')
# Las rutas del Worker que terminan en un mensaje a alguien (las demás cambian estado o preguntan).
RUTAS_QUE_ESCRIBEN = frozenset({'/odoo/enviar', '/odoo/plantilla', '/odoo/seguimiento'})


def texto_solo_interno(env):
    return env._('Este WhatsApp (el del QR) ahora es solo para el equipo. Escríbele al cliente por el WhatsApp '
                 'oficial.')


class JuanAjustesInterno(models.Model):
    _inherit = 'dcasa.juan.ajustes'

    qr_interno_activo = fields.Boolean(
        'WhatsApp interno', default=False, tracking=True, groups=GRUPOS_DEL_DIRECTORIO,
        help='Encendido, lo que escriba por el QR alguien del directorio «WhatsApp interno» lo atiende el sistema y '
             'nunca Juan, y se le pueden mandar avisos. Los demás números siguen igual. Apagado (de fábrica): todo '
             'como siempre.')
    qr_solo_interno = fields.Boolean(
        'Solo interno', default=False, tracking=True, groups=GRUPOS_DEL_DIRECTORIO,
        help='Encendido, por el QR no sale nada a nadie que no esté en el directorio: ni la Zona, ni Sofía, ni una '
             'factura, ni Juan. Quien escriba y no sea del equipo recibe, una vez al día, el enlace al WhatsApp '
             'oficial, y su mensaje queda en Conversaciones. Antes de encenderlo, mira lo que deja de funcionar en '
             'la Zona de Ataque (docs/WHATSAPP_INTERNO.md).')

    @api.constrains('qr_interno_activo', 'qr_solo_interno')
    def _check_solo_interno(self):
        for registro in self:
            if registro.qr_solo_interno and not registro.qr_interno_activo:
                raise ValidationError(self.env._('«Solo interno» necesita «WhatsApp interno» encendido.'))

    def write(self, vals):
        if any(campo in vals for campo in CAMPOS_INTERNOS):
            exigir_gerencia_persona(self.env)
        return super().write(vals)

    @api.private
    def canal_activo(self, canal):
        """Con «Solo interno», Juan no contesta ni da seguimiento por el QR (el canal sigue recibiendo)."""
        return super().canal_activo(canal) and not (canal == CANAL_QR and self.sudo().qr_solo_interno)

    @api.private
    def como_json(self):
        datos = super().como_json()
        ajustes = self.sudo()
        if ajustes.qr_interno_activo:   # apagado, Juan recibe exactamente lo de siempre
            datos['qr_interno'] = {'activo': True, 'solo_interno': bool(ajustes.qr_solo_interno),
                                   'numeros': self.env['dcasa.wa.interno']._numeros()}
        return datos


class JuanClienteInterno(models.AbstractModel):
    _inherit = 'dcasa.juan.cliente'

    @api.model
    def _llamar(self, metodo, ruta, datos=None, *args, **kw):
        """EL candado. Nada sale por el QR a un número de afuera con «Solo interno», y un mensaje marcado interno no
        sale nunca a un número que no sea de un trabajador."""
        if metodo == 'POST' and ruta in RUTAS_QUE_ESCRIBEN and (datos or {}).get('canal') == CANAL_QR \
                and self.env.context.get(CLAVE_PERMISO_QR) is not PERMISO_OFICIAL:
            Interno = self.env['dcasa.wa.interno']
            solo = self.env['dcasa.juan.ajustes'].obtener().qr_solo_interno
            if (solo or datos.get('interno')) and not Interno._de_numero(datos.get('id_externo')):
                return {'ok': False, 'estado_http': 422, 'cuerpo': {}, 'error': texto_solo_interno(self.env)}
        return super()._llamar(metodo, ruta, datos, *args, **kw)



class ConversacionSoloInterno(models.Model):
    _inherit = 'dcasa.conversacion'

    @api.model
    def _dcasa_solo_interno(self):
        return bool(self.env['dcasa.juan.ajustes'].obtener().qr_solo_interno)

    def _dcasa_qr_vedado(self):
        """Por qué no se puede escribir por este chat (``''`` = se puede)."""
        self.ensure_one()
        conv = self.sudo()
        if conv.canal != CANAL_QR or not self._dcasa_solo_interno() \
                or self.env['dcasa.wa.interno']._de_numero(conv.id_externo):
            return ''
        return texto_solo_interno(self.env)

    @api.model
    def _dcasa_qr_disponible(self, ajustes=None):
        if self._dcasa_solo_interno():
            return False, texto_solo_interno(self.env)
        return super()._dcasa_qr_disponible(ajustes)

    def _crear_mensaje_de_odoo(self, *args, **kw):
        if vedado := self._dcasa_qr_vedado():
            raise UserError(vedado)
        return super()._crear_mensaje_de_odoo(*args, **kw)

    def _despachar_programado(self, mensaje):
        if vedado := self._dcasa_qr_vedado():
            self._programado_ya_no_sale(mensaje, vedado.rstrip('.'))
            return self.env['dcasa.mensaje']
        return super()._despachar_programado(mensaje)

    def _ritmo_por_que_ya_no_sale(self, mensaje):
        return self._dcasa_qr_vedado().rstrip('.') or super()._ritmo_por_que_ya_no_sale(mensaje)

    @api.model
    def _registrar_mensaje(self, datos):
        conv, mensaje, creado = super()._registrar_mensaje(datos)
        if creado and datos['direccion'] == 'entrante' and datos['canal'] == CANAL_QR and conv._dcasa_qr_vedado():
            conv._dcasa_mandar_al_oficial()
        return conv, mensaje, creado

    def _dcasa_mandar_al_oficial(self):
        """El enlace al oficial (una vez al día) y una persona que lo vea: Juan ya no contesta por aquí. Nunca hace
        perder el mensaje del cliente."""
        self.ensure_one()
        self.env.flush_all()
        try:
            with self.env.cr.savepoint():
                conv = self.sudo()
                if not conv.partner_id.dcasa_no_contactar \
                        and self.env['dcasa.wa.interno.mensaje']._poner_oficial(conv):
                    conv._aviso(self.env._('Escribió al WhatsApp interno: se le mandó el enlace al WhatsApp oficial.'))
                if conv._controla_bot():
                    conv._pasar_a_vendedora(self.env._(
                        'Escribió al WhatsApp interno. Contéstale por el WhatsApp oficial.'))
        except (ConcurrencyError, *PG_CONCURRENCY_EXCEPTIONS_TO_RETRY):
            raise
        except Exception:   # noqa: BLE001 — el mensaje del cliente ya quedó registrado
            _logger.exception('WhatsApp interno: no se pudo mandar al oficial la conversación %s', self.id)
