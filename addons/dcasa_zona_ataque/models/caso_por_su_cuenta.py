"""La Zona le escribe a alguien fuera de la cola: se abre su caso en ese momento (decisión de la dueña, 2026-12-20).

Caso real: Belkys Nazareth (cotización S03283, de Juan) la siguió Hillary varios días desde Conversaciones, pero no
tenía caso en la Zona: su venta no habría contado. «La Zona lo consiguió por su cuenta.»

Cuando un mensaje de una persona o de un agente de la Zona SALE DE VERDAD (``estado_envio`` pasa a «enviado») por el QR
o por el WhatsApp oficial, desde la pantalla de la Zona o desde Conversaciones, y su cliente NO tiene un caso abierto,
se le abre uno en ese instante:

* con el origen «lo consiguió la Zona por su cuenta» (``origen='propio'`` → la atribución lo cuenta como
  ``por_su_cuenta``), asignado a quien escribió (si fue un agente, a la persona por turno);
* ligado al chat por donde salió (el del QR → ``conversacion_id``; el oficial → ``conversacion_oficial_id``);
* con el pase UN SEGUNDO ANTES del mensaje, para que ese mismo mensaje cuente (la atribución busca
  ``ts >= pasado_en``);
* y anotado en el libro del caso: «La Zona le escribió fuera de la cola: se abrió el caso».

Nunca se abre para: quien pidió que no le escribamos, alguien del equipo, una ficha archivada, lo que escribe Juan o una
vendedora que no es de la Zona, un cliente que ya tiene un caso abierto (se usa ese) ni quien ya pasó por la Zona y no
ha vuelto a escribir desde que se cerró su caso (la misma regla con la que Sofía no lo vuelve a pasar: lo que la Zona le
escriba por los chats de ese caso viejo ya cuenta en él). Se apaga en Ajustes de la Zona («Abrir el caso cuando la Zona
le escribe a alguien fuera de la cola», encendido de fábrica). Nunca hace fallar ni frena el mensaje: corre en un
savepoint y, si algo falla, queda en el registro.
"""
import logging
from datetime import timedelta

from odoo import api, fields, models

from .ajustes import es_agente, es_persona

_logger = logging.getLogger(__name__)

CANAL_QR = 'whatsapp_qr'
CANAL_OFICIAL = 'whatsapp_cloud'
CANALES = (CANAL_QR, CANAL_OFICIAL)
# El pase queda un segundo antes del mensaje: así ese mismo mensaje ya es «de la Zona» (``ts >= pasado_en``).
ANTES_DEL_MENSAJE = timedelta(seconds=1)


class ZaAjustesCasoPorSuCuenta(models.Model):
    _inherit = 'dcasa.za.ajustes'

    abrir_caso_fuera_de_cola = fields.Boolean(
        'Abrir el caso cuando la Zona le escribe a alguien fuera de la cola', default=True, tracking=True,
        help='Si una persona o un agente de la Zona le escribe (por el QR o por el WhatsApp oficial, desde la Zona o '
             'desde Conversaciones) a un cliente que no tiene caso abierto, se le abre uno en ese momento con «La Zona '
             'lo consiguió por su cuenta», asignado a quien escribió: así su venta cuenta para la Zona. Nunca a quien '
             'pidió que no le escribamos ni a alguien del equipo. Encendido de fábrica.')


class DcasaMensajeCasoPorSuCuenta(models.Model):
    _inherit = 'dcasa.mensaje'

    def write(self, vals):
        resultado = super().write(vals)
        if vals.get('estado_envio') == 'enviado':
            salieron = self.sudo().filtered(
                lambda m: m.direccion == 'saliente' and m.tipo == 'mensaje' and m.autor == 'vendedora'
                and m.estado_envio == 'enviado' and m.usuario_id and m.conversacion_id.canal in CANALES)
            for mensaje in salieron:
                mensaje._za_abrir_caso_si_falta()
        return resultado

    def _za_abrir_caso_si_falta(self):
        """Abre (o liga) el caso del cliente de este mensaje si lo escribió la Zona y no lo tiene. Nunca falla."""
        self.ensure_one()
        try:
            with self.env.cr.savepoint():
                return self._za_abrir_caso_fuera_de_cola()
        except Exception:   # noqa: BLE001 — el mensaje ya salió: el caso es un extra que nunca lo tumba
            _logger.exception('Zona de Ataque: no pude abrir el caso del mensaje %s (fuera de la cola).', self.id)
            return None

    @api.private
    def _za_abrir_caso_fuera_de_cola(self):
        """El caso abierto (nuevo, o el que ya tenía) del cliente de este mensaje, o ``None`` si no corresponde."""
        self.ensure_one()
        mensaje = self.sudo()
        usuario = mensaje.usuario_id
        principal = usuario._za_principal()   # su otra cuenta o su agente de IA es ella (persona_unica.py)
        if not (es_persona(usuario) or es_agente(usuario) or es_persona(principal)) or usuario.share:
            return None   # una vendedora, Gerencia o Juan: no es la Zona
        za = self.env['dcasa.za.ajustes'].obtener()
        if not za.abrir_caso_fuera_de_cola:
            return None
        chat = mensaje.conversacion_id
        cliente = chat.partner_id
        if not cliente and chat.celular:
            cliente = self.env['res.partner']._dcasa_conv_buscar(chat.celular)
        if not cliente:
            return None
        Conversacion = self.env['dcasa.conversacion']
        abierto = Conversacion._za_caso_del_cliente(cliente)
        if abierto:
            self._za_ligar_al_caso(abierto, chat)
            return abierto
        por_que_no = self._za_por_que_no_se_abre(cliente)
        if por_que_no:
            _logger.info('Zona de Ataque: no se abre el caso de %s fuera de la cola: %s.', cliente.id, por_que_no)
            return None
        oficial = chat if chat.canal == CANAL_OFICIAL else None
        persona = next((u for u in (usuario, principal) if es_persona(u)), None)
        canal = Conversacion._za_canal_de(usuario)
        texto = self.env._('La Zona le escribió fuera de la cola: se abrió el caso.')
        # (el pase queda en el libro del caso con ``texto``: «La Zona le escribió fuera de la cola: se abrió el caso»)
        caso = self.env['dcasa.za.caso']._abrir(
            cliente, 'propio', oficial=oficial, texto=texto, ingreso_por='persona', origen='propio', usuario=usuario,
            canal=canal, persona=persona)
        if caso.origen != 'propio':
            return caso   # otra revisión (Sofía) lo abrió un instante antes y ``_abrir`` devolvió ese: no se toca
        pase = min(caso.pasado_en, (mensaje.ts or fields.Datetime.now()) - ANTES_DEL_MENSAJE)
        caso.sudo().write({'pasado_en': pase, 'nuevo_en': pase})
        if chat.canal == CANAL_QR:
            caso._ligar_chat_qr(chat)
        self.env['dcasa.za.ruta']._anotar(cliente, 'consiguio_propio', pase, caso, usuario,
                                          detalle=self.env._('Le escribió fuera de la cola.'))
        return caso

    @api.private
    def _za_ligar_al_caso(self, caso, chat):
        """El caso abierto que ya tenía el cliente se usa tal cual; si no tenía ligado el chat por donde la Zona le
        acaba de escribir, se le liga (así ese mensaje cuenta en la atribución). Nunca le cambia el chat que ya
        tenía."""
        caso = caso.sudo()
        if chat.canal == CANAL_QR and not caso.conversacion_id:
            caso._ligar_chat_qr(chat)
        elif chat.canal == CANAL_OFICIAL and not caso.conversacion_oficial_id and not chat.dcasa_za_caso_id:
            caso.write({'conversacion_oficial_id': chat.id})
            chat.write({'dcasa_za_caso_id': caso.id, 'dcasa_za_corte': fields.Datetime.now(), 'dcasa_za_oculta': False})

    @api.private
    @api.model
    def _za_por_que_no_se_abre(self, cliente):
        """Por qué NO se le abre un caso a este cliente (texto corto), o vacío si sí."""
        cliente = cliente.sudo()
        familia = cliente | cliente.commercial_partner_id
        if not cliente.active:
            return 'la ficha está archivada'
        if any(familia.mapped('dcasa_no_contactar')):
            return 'pidió que no le escribamos'
        if familia & self.env['res.partner']._dcasa_contactos_del_equipo():
            return 'es alguien del equipo'
        # La regla con la que Sofía no lo vuelve a pasar: ya pasó por la Zona y no ha vuelto a escribir desde que se
        # cerró su caso. Lo que la Zona le escriba por los chats de ese caso viejo ya cuenta en él.
        cerrados = self.env['dcasa.za.caso'].sudo().search([('abierto', '=', False), ('partner_id', 'in', familia.ids)])
        fin = max((c.cerrado_en or c.perdido_en for c in cerrados if c.cerrado_en or c.perdido_en), default=None)
        if fin:
            chats = self.env['dcasa.conversacion'].sudo().search([('partner_id', 'in', familia.ids)])
            ultimo = max((c.ultimo_mensaje_cliente for c in chats if c.ultimo_mensaje_cliente), default=None)
            if not ultimo or ultimo <= fin:
                return 'ya pasó por la Zona y no ha vuelto a escribir desde que se cerró su caso'
        return ''
