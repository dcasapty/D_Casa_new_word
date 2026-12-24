"""Lo que sale y lo que entra por el WhatsApp interno: la cola y su registro (docs/WHATSAPP_INTERNO.md).

``_poner`` es la ÚNICA puerta para escribirle a un trabajador: el destino sale siempre del directorio (nadie pasa un
número) y se vuelve a comprobar justo antes de salir. Nada se manda dentro de la operación que lo pide (un pago, un
comprobante): queda «pendiente» y lo manda el cron en cuanto se confirma. Con el QR caído, sigue pendiente. Así un aviso
nunca hace fallar ni esperar al negocio.

Reusa el ritmo del QR (``mensaje_ritmo.py``): cuenta para sus topes y espera su turno; contestarle a quien acaba de
escribir cuenta pero no espera. Un aviso nuevo solo sale en horario laboral.

El texto lleva el nombre del cliente y el monto: lo leen solo Gerencia y los administradores. Los archivos (el
comprobante es sensible), solo el sistema.
"""
import logging
import uuid
from datetime import timedelta

from psycopg2 import IntegrityError

from odoo import api, fields, models
from odoo.exceptions import ConcurrencyError
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY
from odoo.tools import mute_logger

from . import adjuntos as A
from . import firma as F
from . import horario as H
from . import ritmo_qr as RQ
from . import transaccion
from .mensaje import numero_sin_whatsapp, tope_de_personas_nuevas
from .mensaje_ritmo import LLAVE_DEL_CANDADO
from .seguimiento_qr import CANAL_QR
from .tienda import website_publico

_logger = logging.getLogger(__name__)

CLASES = [('aviso', 'Aviso'), ('respuesta', 'Respuesta'), ('ayuda', 'Ayuda'),
          ('oficial', 'Enlace al WhatsApp oficial')]
ESTADOS = [('pendiente', 'Pendiente'), ('enviando', 'Enviando'), ('enviado', 'Enviado'), ('fallido', 'No salió'),
           ('cancelado', 'Cancelado'), ('recibido', 'Recibido')]
MAX_POR_VUELTA = 20
MINUTOS_COLGADO = 3
HORAS_PARA_RENDIRSE = 24
MAX_TEXTO_ENTRANTE = 500


class _Permiso:
    """La llave del único mensaje que sale a alguien de afuera con «Solo interno»: el enlace al WhatsApp oficial. Es un
    objeto: por RPC solo llegan textos y números, nadie la puede mandar desde afuera."""
    __slots__ = ()


PERMISO_OFICIAL = _Permiso()
CLAVE_PERMISO_QR = 'dcasa_qr_permiso_oficial'


class WaInternoMensaje(models.Model):
    _name = 'dcasa.wa.interno.mensaje'
    _description = 'Mensaje del WhatsApp interno'
    _order = 'id desc'
    _rec_name = 'clase'

    usuario_id = fields.Many2one('res.users', 'Trabajador', readonly=True, index=True, ondelete='restrict')
    celular = fields.Char('Número', required=True, readonly=True)
    direccion = fields.Selection([('saliente', 'Sale'), ('entrante', 'Entra')], required=True, readonly=True)
    clase = fields.Selection(CLASES, readonly=True)
    texto = fields.Text(readonly=True)
    adjunto_ids = fields.Many2many('ir.attachment', 'dcasa_wa_interno_adjunto_rel', 'mensaje_id', 'adjunto_id',
                                   readonly=True, groups='base.group_system')
    estado = fields.Selection(ESTADOS, required=True, readonly=True, index=True)
    # Lo que sale: la llave de idempotencia del Worker. Lo que entra: el id de WhatsApp.
    id_mensaje = fields.Char(required=True, readonly=True)
    creado_en = fields.Datetime('Creado', required=True, readonly=True, default=fields.Datetime.now)
    ts = fields.Datetime('Lo escribió', readonly=True, help='Cuándo lo escribió la persona, según WhatsApp.')
    enviado_en = fields.Datetime('Salió', readonly=True)
    intentos = fields.Integer(readonly=True)
    proximo_intento = fields.Datetime(readonly=True)
    error = fields.Char('Por qué no salió', readonly=True)
    ritmo_salida = fields.Datetime(readonly=True)
    ritmo_proxima = fields.Datetime(readonly=True)
    dia = fields.Date(readonly=True, help='Solo el enlace al WhatsApp oficial: uno por número y por día.')

    _id_unico = models.UniqueIndex('(id_mensaje)', 'Ese mensaje ya está anotado.')
    _un_oficial_por_dia = models.UniqueIndex("(celular, dia) WHERE clase = 'oficial'",
                                             'Hoy ya se le mandó el enlace.')
    _cola = models.Index("(id) WHERE estado IN ('pendiente', 'enviando')")
    _por_ritmo = models.Index('(ritmo_salida) WHERE ritmo_salida IS NOT NULL')

    # ------------------------------------------------------------------
    # Entra
    # ------------------------------------------------------------------

    @api.model
    def _anotar_entrante(self, fila, datos):
        """Anota el mensaje una sola vez. Vacío = ya estaba (el puente lo entregó otra vez)."""
        if self.search_count([('id_mensaje', '=', datos['id_mensaje'])], limit=1):
            return self.browse()
        try:
            with mute_logger('odoo.sql_db'), self.env.cr.savepoint():
                return self.create({
                    'usuario_id': fila.usuario_id.id, 'celular': datos['id_externo'], 'direccion': 'entrante',
                    'estado': 'recibido', 'id_mensaje': datos['id_mensaje'], 'ts': datos['ts'],
                    'texto': (datos.get('texto') or '')[:MAX_TEXTO_ENTRANTE] or False})
        except IntegrityError:
            return self.browse()   # dos entregas a la vez: la otra ya se confirmó

    # ------------------------------------------------------------------
    # Sale: la única puerta
    # ------------------------------------------------------------------

    @api.model
    def _poner(self, usuario, texto, adjuntos=None, clase='aviso'):
        """Deja un mensaje para ``usuario`` en la cola. Vacío si está apagado o la persona no está en el directorio:
        nunca lanza por eso (quien avisa sigue con lo suyo)."""
        Interno = self.env['dcasa.wa.interno']
        fila = Interno._de_usuario(usuario) if Interno._encendido() else Interno
        if not fila or not (texto or '').strip():
            return self.sudo().browse()
        mensaje = self.sudo().create({
            'usuario_id': usuario.id, 'celular': fila._numero_e164(), 'direccion': 'saliente', 'clase': clase,
            'texto': texto.strip(), 'estado': 'pendiente', 'id_mensaje': f'interno-{uuid.uuid4().hex}',
            'adjunto_ids': [(6, 0, adjuntos.ids if adjuntos else [])]})
        self._despertar()
        return mensaje

    @api.model
    def _poner_oficial(self, conversacion):
        """«Solo interno»: a quien escribe al QR y no es del equipo, el enlace al WhatsApp oficial, una vez al día."""
        url = website_publico(self.env)._dcasa_whatsapp_url()
        if not url.startswith('https://'):
            return self.browse()   # el sitio no tiene número: no se inventa uno
        ajustes = self.env['dcasa.juan.ajustes'].obtener()
        hoy = H.a_local(fields.Datetime.now(), ajustes.horario()).date()
        if self.sudo().search_count([('clase', '=', 'oficial'), ('celular', '=', conversacion.id_externo),
                                     ('dia', '=', hoy)], limit=1):
            return self.browse()
        try:
            with mute_logger('odoo.sql_db'), self.env.cr.savepoint():
                mensaje = self.sudo().create({
                    'celular': conversacion.id_externo, 'direccion': 'saliente', 'clase': 'oficial', 'dia': hoy,
                    'estado': 'pendiente', 'id_mensaje': f'interno-{uuid.uuid4().hex}',
                    'texto': self.env._(
                        '¡Hola! Te atendemos en el WhatsApp oficial de D\'CASA. Escríbenos aquí: %s', url)})
        except IntegrityError:
            return self.browse()
        self._despertar()
        return mensaje

    @api.model
    def _despertar(self):
        cron = self.env.ref('dcasa_conversaciones.ir_cron_wa_interno', raise_if_not_found=False)
        if cron:
            cron.sudo()._trigger()

    def _pudo_salir(self):
        """¿Le pudo haber llegado? Salió, está saliendo o un intento quedó sin respuesta clara."""
        self.ensure_one()
        return self.estado in ('enviando', 'enviado') or self.intentos > 0

    def _cancelar(self):
        self.sudo().filtered(lambda m: m.estado == 'pendiente').write({'estado': 'cancelado'})

    # ------------------------------------------------------------------
    # El cron que manda la cola
    # ------------------------------------------------------------------

    @api.model
    def _cron_enviar(self):
        """Cada minuto (y en cuanto hay algo nuevo): manda lo pendiente, en orden. Devuelve cuántos salieron."""
        Mensaje = self.sudo()
        cola = Mensaje.search([('estado', 'in', ('pendiente', 'enviando'))], order='id', limit=200)
        if not cola:
            return 0
        ajustes = self.env['dcasa.juan.ajustes'].obtener()
        if not ajustes.qr_interno_activo:
            cola._cancelar()
            return 0
        ahora = fields.Datetime.now()
        # Se cortó a la mitad (un reinicio): se repite con su misma llave, que el Worker reconoce.
        cola.filtered(lambda m: m.estado == 'enviando' and m.proximo_intento
                      and m.proximo_intento <= ahora).write({'estado': 'pendiente'})
        viejos = cola.filtered(lambda m: m.estado == 'pendiente'
                               and m.creado_en < ahora - timedelta(hours=HORAS_PARA_RENDIRSE))
        viejos.write({'estado': 'fallido', 'error': self.env._('Pasó un día sin poder salir.')})
        if not self.env['dcasa.juan.cliente'].configurado():
            return 0
        estado = self.env['dcasa.conversacion']._dcasa_qr_estado()
        if not estado.get('conectado') or estado.get('bloqueado'):
            return 0   # sigue pendiente; mientras, está en «Pagos por validar» del Inicio
        en_horario = H.dentro_de_horario(ahora, ajustes.horario())
        salieron, frenados, con_respuesta_pendiente = 0, set(), set()
        for mensaje in cola:
            if salieron >= MAX_POR_VUELTA or mensaje.estado not in ('pendiente', 'enviando'):
                continue
            # En orden por persona: un aviso no se adelanta a nada; una respuesta, solo a los avisos que esperan.
            quien, es_aviso = mensaje.celular, mensaje.clase == 'aviso'
            if quien in con_respuesta_pendiente or (es_aviso and quien in frenados):
                continue
            espera = mensaje.estado == 'enviando' or (mensaje.proximo_intento and mensaje.proximo_intento > ahora) \
                or (es_aviso and not en_horario)
            if espera or not mensaje._mandar(ajustes):
                frenados.add(quien)
                if not es_aviso:
                    con_respuesta_pendiente.add(quien)
                continue
            salieron += 1
        return salieron

    def _destino_vigente(self):
        """La última comprobación antes de salir: ese número sigue siendo de esa persona en el directorio."""
        self.ensure_one()
        if self.clase == 'oficial':
            return True
        fila = self.env['dcasa.wa.interno']._de_numero(self.celular)
        return bool(fila) and fila.usuario_id == self.usuario_id

    def _mandar(self, ajustes):
        """Manda este mensaje. ``True`` si salió. Confirma la base antes y después (el puente baja la imagen mientras
        Odoo espera)."""
        self.ensure_one()
        if not self._destino_vigente():
            self.write({'estado': 'cancelado', 'error': self.env._('Ya no está en el WhatsApp interno.')})
            return True   # no frena a los que siguen
        cuando = self._tomar_turno(ajustes)
        if cuando:
            self.write({'proximo_intento': cuando})
            transaccion.confirmar(self.env)
            return False
        ahora = fields.Datetime.now()
        try:
            with self.env.cr.savepoint():
                self.write({'estado': 'enviando', 'proximo_intento': ahora + timedelta(minutes=MINUTOS_COLGADO)})
            transaccion.confirmar(self.env)
        except (ConcurrencyError, *PG_CONCURRENCY_EXCEPTIONS_TO_RETRY):
            transaccion.deshacer(self.env)   # lo acaban de cancelar: se vuelve a mirar en la próxima vuelta
            self.env.invalidate_all()
            return False
        Cliente = self.env['dcasa.juan.cliente']
        if self.clase == 'oficial':
            Cliente = Cliente.with_context(**{CLAVE_PERMISO_QR: PERMISO_OFICIAL})
        resultado = Cliente.enviar(CANAL_QR, self.celular, texto=self.texto, adjuntos=self._adjuntos_para_worker(),
                                   id_envio=self.id_mensaje, autor='bot', interno=self.clase != 'oficial')
        self._anotar_resultado(resultado)
        transaccion.confirmar(self.env)
        return bool(resultado.get('ok'))

    def _anotar_resultado(self, resultado):
        ahora = fields.Datetime.now()
        if resultado.get('ok'):
            self.write({'estado': 'enviado', 'enviado_en': ahora, 'error': False, 'proximo_intento': False,
                        'intentos': self.intentos + 1})
            return
        if resultado.get('sin_configurar'):
            self.write({'estado': 'pendiente', 'proximo_intento': False, 'error': resultado['error'][:200]})
            return
        error = (resultado.get('error') or self.env._('Sin respuesta del Worker.'))[:200]
        no_se_arregla = resultado.get('estado_http') in (400, 422) or numero_sin_whatsapp(error) \
            or tope_de_personas_nuevas(error)
        intentos = self.intentos + 1
        self.write({'estado': 'fallido' if no_se_arregla else 'pendiente', 'error': error, 'intentos': intentos,
                    'proximo_intento': False if no_se_arregla
                    else ahora + timedelta(minutes=min(2 ** intentos, 15))})

    def _tomar_turno(self, ajustes):
        """El ritmo del QR, el mismo de todos: ``None`` = sale ahora (y queda contado); si no, desde cuándo cabe."""
        self.ensure_one()
        if not ajustes.qr_ritmo_activo or self.ritmo_salida:
            return None
        Mensaje = self.env['dcasa.mensaje'].sudo()
        self.env.cr.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))', [LLAVE_DEL_CANDADO])
        ahora = fields.Datetime.now()
        estado = Mensaje._ritmo_estado(ajustes, ahora)
        if self.clase == 'aviso' and (cuando := Mensaje._ritmo_cuando(estado)):
            return cuando
        self.write({'ritmo_salida': ahora, 'ritmo_proxima': RQ.siguiente_salida(
            ahora, estado['pausa_min'], estado['pausa_max'], Mensaje._ritmo_azar())})
        return None

    def _adjuntos_para_worker(self):
        """La misma URL firmada y corta de los adjuntos de un chat. Solo imágenes y documentos: lo demás saldría como un
        enlace escrito en el mensaje."""
        self.ensure_one()
        parametros = self.env['ir.config_parameter'].sudo()
        base = (parametros.get_param('web.base.url') or '').rstrip('/')
        secreto = parametros.get_param('database.secret') or ''
        return [{'tipo': tipo, 'nombre': adjunto.name, 'mime': adjunto.mimetype or '',
                 'url': base + F.ruta_firmada(secreto, adjunto.id, adjunto.checksum, adjunto.name)}
                for adjunto in self.sudo().adjunto_ids
                if (tipo := A.tipo_de_mime(adjunto.mimetype)) in ('imagen', 'documento')] or None


class DcasaMensajeRitmoInterno(models.Model):
    _inherit = 'dcasa.mensaje'

    @api.model
    def _ritmo_estado(self, ajustes=None, ahora=None):
        """Lo interno sale por el mismo número: cuenta para los mismos topes y la misma espera."""
        estado = super()._ritmo_estado(ajustes, ahora)
        ajustes = ajustes or self.env['dcasa.juan.ajustes'].obtener()
        ahora = estado['ahora']
        _hoy, inicio, _manana = self._ritmo_dias(ajustes, ahora)
        internos = self.env['dcasa.wa.interno.mensaje'].sudo().search(
            [('ritmo_salida', '>=', min(inicio, ahora - timedelta(hours=2)))])
        if internos:
            salidas = internos.filtered(lambda m: m.estado != 'fallido').mapped('ritmo_salida')
            en_hora, en_dia = RQ.cuentas(ahora, salidas, inicio)
            estado['en_hora'] = sorted(estado['en_hora'] + en_hora)
            estado['en_dia'] += en_dia
            estado['proxima'] = max([p for p in [estado['proxima'], *internos.mapped('ritmo_proxima')] if p],
                                    default=None)
        return estado
