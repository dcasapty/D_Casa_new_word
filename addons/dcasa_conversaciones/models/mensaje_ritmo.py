"""El ritmo del WhatsApp de seguimiento (QR) aplicado al envío (2026-12-14, docs/SEGUIMIENTO_QR.md › «Ritmo del QR»).

Todo lo que Odoo manda por el número del QR pasa por ``dcasa.mensaje._enviar``. Con «Frenar el ritmo del WhatsApp de
seguimiento» encendido (Ajustes de Juan; APAGADO de fábrica), justo antes de hablar con el Worker:

* se toma un candado de la base (``pg_advisory_xact_lock``) para que dos envíos a la vez no cuenten lo mismo;
* se cuentan los mensajes que ya tuvieron su turno por el QR en los últimos 60 minutos y en el día de Panamá;
* si el mensaje no cabe (tope por hora, cupo del día con su calentamiento) o todavía no pasó la espera al azar desde el
  anterior, queda «programado» con su hora y la marca ``dcasa_ritmo_retenido``: no es un error ni un fallo. Un cron de
  1 minuto (``_cron_ritmo_qr``) lo suelta cuando le toca, normalmente de a uno;
* la factura, el pago, el comprobante o la cotización que un cliente pidió en un chat vivo (``dcasa_ritmo_material`` y
  el cliente escribió en las últimas 24 horas) CUENTA, pero no espera: un freno nunca rompe una venta;
* si el cálculo falla, el mensaje queda en fila para reintentar (nunca se pierde ni rompe la transacción).

Con el interruptor apagado ``_enviar`` hace exactamente lo de siempre, y lo que hubiera quedado en fila sale en el
siguiente minuto, como antes.
"""
import logging
import random
from datetime import datetime, time, timedelta

from odoo import api, fields, models

from . import horario as H
from . import ritmo_qr as RQ
from .mensaje import CLAVE_SISTEMA
from .seguimiento_qr import CANAL_QR

_logger = logging.getLogger(__name__)

LLAVE_DEL_CANDADO = 'dcasa_ritmo_qr'
# Cuántos suelta el cron en una vuelta como mucho (con espera entre mensajes, casi siempre uno).
MAX_POR_VUELTA = 20
# Con el interruptor apagado, lo que quedó en fila sale como siempre (de estos en estos por minuto).
MAX_SOLTAR_APAGADO = 50
# La espera más larga posible (``MAX_RITMO_PAUSA``) más un margen: para hallar la espera del último turno.
VENTANA_DE_LA_ESPERA = timedelta(hours=2)
_azar = random.SystemRandom()


class DcasaMensajeRitmo(models.Model):
    _inherit = 'dcasa.mensaje'

    # ------------------------------------------------------------------
    # Las cuentas
    # ------------------------------------------------------------------

    @api.model
    def _ritmo_azar(self):
        """Un número de 0 a 1 para la espera entre mensajes (las pruebas lo reemplazan)."""
        return _azar.random()

    @api.model
    def _ritmo_dias(self, ajustes, ahora):
        """``(hoy, comienzo de hoy, comienzo de mañana)``: el día de Panamá (el del horario de Ajustes de Juan), en
        UTC."""
        horario = ajustes.horario()
        hoy = H.a_local(ahora, horario).date()
        zona = H.cargar_zona(horario.zona)
        inicio = H.a_utc(datetime.combine(hoy, time(0, 0), tzinfo=zona))
        manana = H.a_utc(datetime.combine(hoy + timedelta(days=1), time(0, 0), tzinfo=zona))
        return hoy, inicio, manana

    @api.model
    def _ritmo_estado(self, ajustes=None, ahora=None):
        """Lo que el ritmo necesita para decidir: ``{ahora, en_hora, en_dia, tope_hora, cupo_dia, proxima, manana}``.

        Cuentan los mensajes por el QR que tuvieron su turno (``dcasa_ritmo_salida``) y salieron o están por salir;
        uno «fallido» ya no cuenta para los topes, pero su espera sí (se la dio al siguiente)."""
        ajustes = ajustes or self.env['dcasa.juan.ajustes'].obtener()
        ahora = ahora or fields.Datetime.now()
        hoy, inicio, manana = self._ritmo_dias(ajustes, ahora)
        desde = min(inicio, ahora - VENTANA_DE_LA_ESPERA)
        self.flush_model(['dcasa_ritmo_salida', 'dcasa_ritmo_proxima', 'estado_envio', 'canal'])
        self.env.cr.execute(
            'SELECT dcasa_ritmo_salida, dcasa_ritmo_proxima, estado_envio FROM dcasa_mensaje '
            'WHERE dcasa_ritmo_salida >= %s AND canal = %s', [desde, CANAL_QR])
        filas = self.env.cr.fetchall()
        salidas = [salida for salida, _proxima, estado in filas if estado in ('enviado', 'por_enviar')]
        en_hora, en_dia = RQ.cuentas(ahora, salidas, inicio)
        proxima = max((p for _s, p, _e in filas if p), default=None)
        return {'ahora': ahora, 'en_hora': en_hora, 'en_dia': en_dia, 'tope_hora': ajustes.qr_tope_hora,
                'cupo_dia': ajustes._qr_ritmo_cupo(hoy), 'proxima': proxima, 'manana': manana,
                'pausa_min': ajustes.qr_pausa_min_seg, 'pausa_max': ajustes.qr_pausa_max_seg}

    @api.model
    def _ritmo_cuando(self, estado):
        """``None`` si uno más cabe ahora; si no, desde cuándo cabe."""
        return RQ.cuando_sale(estado['ahora'], estado['en_hora'], estado['en_dia'], estado['tope_hora'],
                              estado['cupo_dia'], estado['proxima'], estado['manana'])

    def _ritmo_exento(self, ahora):
        """¿Es material que pidió el cliente (factura, pago, comprobante, cotización) en un chat vivo? Cuenta, pero no
        espera."""
        self.ensure_one()
        ultimo = self.conversacion_id.sudo().ultimo_mensaje_cliente
        return bool(self.dcasa_ritmo_material) and bool(ultimo) \
            and ultimo >= ahora - timedelta(hours=RQ.HORAS_CHAT_VIVO)

    def _ritmo_candidatos(self):
        """Los que todavía no tienen su turno: los «por enviar» nuestros por el QR. Un reintento ya lo tiene."""
        return self.sudo().filtered(
            lambda m: m.estado_envio == 'por_enviar' and m.tipo == 'mensaje' and m.direccion == 'saliente'
            and m.canal == CANAL_QR and not m.dcasa_ritmo_salida)

    # ------------------------------------------------------------------
    # Al enviar
    # ------------------------------------------------------------------

    def _enviar(self):
        """Con el ritmo encendido, lo que no cabe ahora queda en fila (programado) y el resto sale como siempre."""
        retenidos = self._ritmo_retener()
        if not retenidos:
            return super()._enviar()
        return super(DcasaMensajeRitmo, self - retenidos)._enviar()

    def _ritmo_retener(self):
        """Da su turno a los que caben y deja en fila a los demás. Devuelve los que NO salen ahora."""
        vacio = self.browse()
        ajustes = self.env['dcasa.juan.ajustes'].obtener()
        if not ajustes.qr_ritmo_activo:
            return vacio
        candidatos = self._ritmo_candidatos()
        if not candidatos:
            return vacio
        ahora = fields.Datetime.now()
        try:
            with self.env.cr.savepoint():
                # El candado dura hasta que se confirma la transacción (``_enviar`` confirma antes de hablar con el
                # Worker): dos envíos a la vez no toman el mismo turno.
                self.env.cr.execute('SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))', [LLAVE_DEL_CANDADO])
                estado = self._ritmo_estado(ajustes, ahora)
                retenidos = vacio
                for mensaje in candidatos.sorted('id'):
                    if not mensaje._ritmo_exento(ahora):
                        cuando = self._ritmo_cuando(estado)
                        if cuando:
                            mensaje._ritmo_dejar_en_fila(cuando)
                            retenidos |= mensaje
                            continue
                    proxima = RQ.siguiente_salida(ahora, estado['pausa_min'], estado['pausa_max'], self._ritmo_azar())
                    mensaje.with_context(**{CLAVE_SISTEMA: True}).write(
                        {'dcasa_ritmo_salida': ahora, 'dcasa_ritmo_proxima': proxima})
                    estado['en_hora'].append(ahora)
                    estado['en_dia'] += 1
                    estado['proxima'] = max(estado['proxima'] or proxima, proxima)
        except Exception:   # noqa: BLE001 — un error del ritmo nunca pierde un mensaje ni rompe el envío
            _logger.exception('Ritmo del QR: no se pudo calcular el turno de %s mensaje(s); quedan en fila.',
                              len(candidatos))
            return self._ritmo_en_fila_por_error(candidatos, ahora)
        for mensaje in retenidos:
            mensaje._ritmo_avisar_pantalla()
        return retenidos

    def _ritmo_dejar_en_fila(self, cuando):
        self.ensure_one()
        self.with_context(**{CLAVE_SISTEMA: True}).sudo().write({
            'estado_envio': 'programado', 'programado_para': cuando, 'dcasa_ritmo_retenido': True,
            'error_envio': False})

    def _ritmo_en_fila_por_error(self, candidatos, ahora):
        """El cálculo falló: los mensajes quedan en fila para el siguiente minuto. Si ni eso se puede, siguen «por
        enviar» (los reintenta el cron de siempre). Nunca se pierden."""
        try:
            with self.env.cr.savepoint():
                for mensaje in candidatos:
                    mensaje._ritmo_dejar_en_fila(ahora + timedelta(minutes=1))
        except Exception:   # noqa: BLE001
            _logger.exception('Ritmo del QR: tampoco se pudieron dejar en fila; quedan «por enviar».')
        return candidatos

    def _ritmo_avisar_pantalla(self):
        """Que la bandeja muestre que quedó en fila. Es un extra: nunca hace fallar."""
        try:
            with self.env.cr.savepoint():
                self.conversacion_id.sudo()._notificar_panel('mensaje', self)
        except Exception:   # noqa: BLE001
            _logger.warning('Ritmo del QR: no se pudo avisar a la bandeja del mensaje %s.', self.id, exc_info=True)

    def _marcar_enviado_sin_partes(self, id_externo):
        """Si el Worker ya había registrado su eco, el eco se queda también con el turno del ritmo (si no, dejaría de
        contar para los topes)."""
        valores = {'dcasa_ritmo_salida': self.dcasa_ritmo_salida, 'dcasa_ritmo_proxima': self.dcasa_ritmo_proxima,
                   'dcasa_ritmo_material': self.dcasa_ritmo_material} if len(self) == 1 else {}
        mensaje = super()._marcar_enviado_sin_partes(id_externo)
        if mensaje != self and valores.get('dcasa_ritmo_salida') and not mensaje.dcasa_ritmo_salida:
            mensaje.with_context(**{CLAVE_SISTEMA: True}).sudo().write(valores)
        return mensaje

    def _texto_de_envio(self):
        self.ensure_one()
        if self.estado_envio == 'programado' and self.dcasa_ritmo_retenido:
            return self.env._('En fila del WhatsApp de seguimiento: sale solo cuando le toque, para no mandar muchos '
                              'juntos')
        return super()._texto_de_envio()

    # ------------------------------------------------------------------
    # El cron que suelta la fila
    # ------------------------------------------------------------------

    @api.model
    def _cron_ritmo_qr(self):
        """Cada minuto: suelta lo que el ritmo dejó en fila, en orden, mientras quepa (casi siempre uno). Con el ritmo
        apagado, lo que quedó en fila sale como siempre. Devuelve cuántos soltó."""
        ajustes = self.env['dcasa.juan.ajustes'].obtener()
        Mensaje = self.sudo()
        dominio = [('dcasa_ritmo_retenido', '=', True), ('estado_envio', '=', 'programado')]
        if not ajustes.qr_ritmo_activo:
            fila = Mensaje.search(dominio, order='programado_para, id', limit=MAX_SOLTAR_APAGADO)
            sueltos = self.browse()
            for mensaje in fila:
                sueltos |= mensaje._ritmo_soltar_seguro()
            if sueltos and self.env['dcasa.juan.cliente'].configurado():
                sueltos._enviar()
            return len(sueltos)
        if not Mensaje.search_count(dominio, limit=1) or not self.env['dcasa.juan.cliente'].configurado():
            return 0
        # Con el QR caído no se suelta nada: lo soltado quedaría «por enviar» y saldría todo junto al volver.
        estado_qr = self.env['dcasa.conversacion']._dcasa_qr_estado()
        if not estado_qr.get('conectado') or estado_qr.get('bloqueado'):
            return 0
        soltados = 0
        for _vuelta in range(MAX_POR_VUELTA):
            ahora = fields.Datetime.now()
            siguiente = Mensaje.search(dominio + [('programado_para', '<=', ahora)], order='programado_para, id',
                                       limit=1)
            if not siguiente:
                break
            try:
                with self.env.cr.savepoint():
                    cuando = None if siguiente._ritmo_exento(ahora) else self._ritmo_cuando(
                        self._ritmo_estado(ajustes, ahora))
                    if cuando:
                        # Todavía no cabe: la fila vencida pasa a la hora en que cabe (lo que se ve es la verdad).
                        Mensaje.search(dominio + [('programado_para', '<', cuando)]).with_context(
                            **{CLAVE_SISTEMA: True}).write({'programado_para': cuando})
                        break
                    suelto = siguiente._ritmo_soltar()
            except Exception:   # noqa: BLE001 — la fila sigue ahí; se intenta en el siguiente minuto
                _logger.exception('Ritmo del QR: no se pudo soltar el mensaje %s.', siguiente.id)
                break
            if suelto:
                suelto._enviar()
                soltados += 1
        return soltados

    def _ritmo_soltar_seguro(self):
        try:
            with self.env.cr.savepoint():
                return self._ritmo_soltar()
        except Exception:   # noqa: BLE001
            _logger.exception('Ritmo del QR: no se pudo soltar el mensaje %s.', self.id)
            return self.browse()

    def _ritmo_soltar(self):
        """El mensaje deja la fila y pasa a «por enviar» (al final del hilo). Antes vuelve a pasar los frenos de lo
        programado (``dcasa.conversacion._ritmo_por_que_ya_no_sale``): si ya no debe salir, no sale y se dice."""
        self.ensure_one()
        mensaje = self.sudo()
        conv = mensaje.conversacion_id
        motivo = conv._ritmo_por_que_ya_no_sale(mensaje)
        if motivo:
            if mensaje.autor == 'vendedora':
                mensaje.with_context(**{CLAVE_SISTEMA: True}).write({'dcasa_ritmo_retenido': False})
                conv._programado_ya_no_sale(mensaje, motivo)
            else:
                mensaje.with_context(**{CLAVE_SISTEMA: True}).write({
                    'estado_envio': 'fallido', 'programado_para': False, 'dcasa_ritmo_retenido': False,
                    'error_envio': motivo[:200]})
            return self.browse()
        mensaje.with_context(**{CLAVE_SISTEMA: True}).write({
            'estado_envio': 'por_enviar', 'programado_para': False, 'dcasa_ritmo_retenido': False,
            'ts': fields.Datetime.now()})
        return mensaje


class DcasaConversacionRitmo(models.Model):
    _inherit = 'dcasa.conversacion'

    def _ritmo_por_que_ya_no_sale(self, mensaje):
        """Por qué un mensaje que esperaba en la fila del ritmo ya NO debe salir (``''`` = sale): el cliente pidió que
        no le escribamos o, si es un primer mensaje, los mismos frenos de un primer mensaje programado. La Zona suma
        los suyos."""
        self.ensure_one()
        if self.sudo().partner_id.dcasa_no_contactar:
            return self.env._('el cliente pidió que no le escribamos')
        asiento = mensaje.sudo().dcasa_primer_contacto_id
        return self._dcasa_por_que_ya_no_sale(asiento) if asiento else ''
