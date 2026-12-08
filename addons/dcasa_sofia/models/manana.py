"""La revisión de cada mañana y el resumen por Telegram (pedido de la dueña, 2026-11-05: «botón y cada mañana»).

El cron corre cada 30 minutos pero solo hace algo una vez al día: media hora después de abrir (horario de Ajustes de
Juan), si ese día todavía no hubo revisión de la mañana. Cada vendedora con Telegram vinculado recibe LO SUYO (cuántas
cosas tiene y las más urgentes) y Gerencia el resumen de todo. El aviso nunca hace fallar la revisión.

El latido (auditoría, 2026-12-03): que la dueña pueda distinguir «todo al día» de «Sofía no corrió».

* Gerencia recibe su mensaje TODAS las mañanas, también sin nada pendiente («todo al día»).
* Si la revisión de la mañana falla, Gerencia recibe un aviso (una vez al día) y se reintenta en media hora.
* OTRO cron («¿Sofía revisó hoy?») avisa si, pasados los minutos de Ajustes desde que abrimos, no hubo revisión: sirve
  justo cuando el primero está apagado o no llega a correr.
"""
import logging
from datetime import timedelta

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY

from .motor import RevisionEnCurso

_logger = logging.getLogger(__name__)

MINUTOS_DESPUES_DE_ABRIR = 30
# El día (de Panamá) del último aviso de «Sofía no revisó»: uno al día, no uno cada media hora.
PARAMETRO_DEL_AVISO = 'dcasa_sofia.dia_del_aviso_sin_revision'
MAS_URGENTES = 5
GRUPO_VENDEDORA = 'sales_team.group_sale_salesman'
# (una, varias) por tipo, para el resumen.
FRASES = {
    'contestar': ('cliente espera respuesta', 'clientes esperan respuesta'),
    'vence': ('cotización vence hoy o mañana', 'cotizaciones vencen hoy o mañana'),
    'escribir': ('cliente para escribirle', 'clientes para escribirles'),
    'llamar': ('cliente para llamar', 'clientes para llamar'),
    'seguir_qr': ('cliente para seguir por el WhatsApp de seguimiento',
                  'clientes para seguir por el WhatsApp de seguimiento'),
    'pedir_datos': ('cliente para pedirle sus datos', 'clientes para pedirles sus datos'),
    'guardar_datos': ('cliente con datos para guardar en su ficha', 'clientes con datos para guardar en sus fichas'),
    'asignar': ('oportunidad sin vendedora', 'oportunidades sin vendedora'),
    'sincronizar': ('oportunidad con otra vendedora en el chat', 'oportunidades con otra vendedora en el chat'),
}
ORDEN = list(FRASES)
DONDE = 'Ábrelo en Odoo › CRM › Sofía.'


def lineas_por_tipo(propuestas):
    cuentas = {}
    for propuesta in propuestas:
        cuentas[propuesta.tipo] = cuentas.get(propuesta.tipo, 0) + 1
    return [f'• {n} {FRASES[tipo][0 if n == 1 else 1]}' for tipo in ORDEN if (n := cuentas.get(tipo))]


class SofiaManana(models.AbstractModel):
    _inherit = 'dcasa.sofia'

    @api.model
    def _cron_manana(self):
        """Una vez al día, media hora después de abrir: revisa el CRM y avisa por Telegram. Devuelve si lo hizo."""
        ajustes = self.env['dcasa.juan.ajustes'].obtener()
        if not ajustes.sofia_manana:
            return False
        horario = ajustes.horario()
        ahora = fields.Datetime.now()
        if not H.dentro_de_horario(ahora, horario):
            return False
        local = H.a_local(ahora, horario)
        apertura = local.replace(hour=horario.inicio.hour, minute=horario.inicio.minute, second=0, microsecond=0)
        if local < apertura + timedelta(minutes=MINUTOS_DESPUES_DE_ABRIR):
            return False
        Corrida = self.env['dcasa.sofia.corrida'].sudo()
        if Corrida.search_count([('origen', '=', 'manana'), ('dia', '=', local.date())]):
            return False
        try:
            with self.env.cr.savepoint():
                corrida = self.sudo()._analizar('manana')
        except RevisionEnCurso:
            return False   # alguien tocó «Revisar ahora» en este momento: en media hora se vuelve a mirar
        except PG_CONCURRENCY_EXCEPTIONS_TO_RETRY:
            raise          # un choque con otra petición: el cron lo repite
        except Exception:   # noqa: BLE001 — que falle no puede quedar en silencio (ni repetir el aviso todo el día)
            _logger.exception('Sofía: falló la revisión de la mañana; se reintenta en media hora.')
            self._avisar_que_no_reviso(ajustes, local.date(), self.env._(
                'La revisión automática de esta mañana falló. Se vuelve a intentar sola cada media hora.'))
            return False
        try:
            with self.env.cr.savepoint():
                self.sudo()._despues_de_la_manana(corrida)
        except PG_CONCURRENCY_EXCEPTIONS_TO_RETRY:
            raise
        except Exception:   # noqa: BLE001 — lo que se le agrega a la mañana nunca tumba la revisión ni el resumen
            _logger.exception('Sofía: falló lo que se hace después de la revisión de la mañana.')
        if ajustes.sofia_telegram:
            corrida.avisos_telegram = self._avisar_por_telegram((corrida.omitidas or {}).get('errores', 0))
        return True

    @api.model
    def _despues_de_la_manana(self, corrida):
        """Gancho para otros módulos: se llama una vez, justo después de la revisión de cada mañana (no con el botón
        «Revisar ahora»). La Zona de Ataque arma aquí la lista del envío masivo del día (``dcasa_zona_ataque``). Por
        defecto no hace nada. Si falla, la revisión de la mañana y su resumen siguen como si nada."""

    @api.model
    def _cron_latido(self):
        """«¿Sofía revisó hoy?»: si ya pasaron los minutos de Ajustes desde que abrimos y no hubo revisión de la mañana,
        se le avisa a Gerencia por Telegram (una vez al día). Es otro cron a propósito: avisa justo cuando el de la
        revisión está apagado, se quedó sin correr o falla antes de empezar. Devuelve si avisó."""
        ajustes = self.env['dcasa.juan.ajustes'].obtener()
        minutos = ajustes.sofia_minutos_sin_revisar
        if not ajustes.sofia_manana or not minutos:
            return False
        horario = ajustes.horario()
        ahora = fields.Datetime.now()
        if not H.dentro_de_horario(ahora, horario):
            return False
        local = H.a_local(ahora, horario)
        apertura = local.replace(hour=horario.inicio.hour, minute=horario.inicio.minute, second=0, microsecond=0)
        if local < apertura + timedelta(minutes=minutos):
            return False
        if self.env['dcasa.sofia.corrida'].sudo().search_count(
                [('origen', '=', 'manana'), ('dia', '=', local.date())]):
            return False
        return self._avisar_que_no_reviso(ajustes, local.date(), self.env._(
            'Ya pasaron %s minutos desde que abrimos y la revisión automática de hoy no ha corrido.', minutos))

    @api.model
    def _avisar_que_no_reviso(self, ajustes, dia, que_paso):
        """«Sofía no revisó el CRM hoy»: a Gerencia, por Telegram, una sola vez al día (queda anotado el día). Con los
        minutos de Ajustes en 0 no se avisa. Nunca falla. Devuelve si avisó (aunque nadie tenga Telegram vinculado:
        queda en el registro del servidor)."""
        Parametros = self.env['ir.config_parameter'].sudo()
        if not ajustes.sofia_minutos_sin_revisar or Parametros.get_param(PARAMETRO_DEL_AVISO) == str(dia):
            return False
        Parametros.set_param(PARAMETRO_DEL_AVISO, str(dia))
        _logger.warning('Sofía: no revisó el CRM hoy (%s). %s', dia, que_paso)
        Enlace = self.env['brian.telegram.enlace'].sudo()
        gerencia = self.env['dcasa.reparto']._gerencia_que_recibe_avisos()
        texto = '\n'.join([
            self.env._('Sofía no revisó el CRM hoy.'), que_paso, '',
            self.env._('Mientras tanto, cada quien puede tocar «Revisar ahora» en Odoo › CRM › Sofía. Si mañana vuelve '
                       'a pasar, avísale a soporte.')])
        for enlace in Enlace.search([('activo', '=', True), ('user_id', 'in', gerencia.ids)]):
            try:
                with self.env.cr.savepoint():
                    Enlace._enviar(enlace.chat_id, texto)
            except Exception:   # noqa: BLE001 — el aviso es un extra
                _logger.exception('Sofía: no se pudo avisar por Telegram a %s que no revisó', enlace.user_id.login)
        return True

    @api.model
    def _avisar_por_telegram(self, errores=0):
        """A cada vendedora lo suyo y a Gerencia el resumen (también cuando no hay nada pendiente: «todo al día» es su
        señal de que Sofía revisó). ``errores``: los registros que la revisión no pudo mirar; se le dice a Gerencia.
        Devuelve cuántos avisos salieron. Nunca falla."""
        Enlace = self.env['brian.telegram.enlace'].sudo()
        enlaces = Enlace.search([('activo', '=', True)])
        if not enlaces:
            return 0
        pendientes = self.env['dcasa.sofia.propuesta'].sudo().search(
            [('estado', '=', 'pendiente'), ('cola', '=', 'ventas')])
        gerencia = self.env['dcasa.reparto']._gerencia_que_recibe_avisos()
        enviados = 0
        for enlace in enlaces:
            usuario = enlace.user_id
            if not usuario.active or not usuario.has_group(GRUPO_VENDEDORA):
                continue
            if usuario in gerencia:
                texto = self._resumen_para_gerencia(usuario, pendientes, errores)
            else:
                texto = self._resumen_para_vendedora(
                    usuario, pendientes.filtered(lambda p, u=usuario: p.usuario_id == u and not p.solo_gerencia))
            if not texto:
                continue
            try:
                with self.env.cr.savepoint():
                    if Enlace._enviar(enlace.chat_id, texto):   # sin respuesta de Telegram no cuenta como enviado
                        enviados += 1
            except Exception:   # noqa: BLE001 — el aviso es un extra: nunca tumba la revisión
                _logger.exception('Sofía: no se pudo avisar por Telegram a %s', usuario.login)
        return enviados

    @api.model
    def _resumen_para_vendedora(self, usuario, propias):
        if not propias:
            return ''
        nombre = (usuario.name or '').split()[0] if usuario.name else ''
        partes = [f'Buenos días, {nombre}. Sofía revisó el CRM y te dejó {len(propias)} '
                  f'{"cosa" if len(propias) == 1 else "cosas"} para hoy:', *lineas_por_tipo(propias), '',
                  'Lo más urgente:']
        for i, propuesta in enumerate(propias[:MAS_URGENTES], start=1):
            cliente = propuesta.partner_id.display_name or propuesta.conversacion_id.name or ''
            partes.append(f'{i}. {cliente}: {propuesta.titulo}')
        partes += ['', DONDE]
        return '\n'.join(partes)

    @api.model
    def _resumen_para_gerencia(self, usuario, pendientes, errores=0):
        nombre = (usuario.name or '').split()[0] if usuario.name else ''
        aviso = [f'Ojo: Sofía no pudo revisar {errores} {"registro" if errores == 1 else "registros"} '
                 '(quedó anotado para soporte).'] if errores else []
        if not pendientes:
            # El latido: sin nada pendiente Gerencia igual recibe su mensaje. Si un día no llega, Sofía no corrió.
            return '\n'.join([f'Buenos días, {nombre}. Sofía revisó el CRM: todo al día, no hay nada pendiente.',
                              *aviso])
        partes = [f'Buenos días, {nombre}. Sofía revisó el CRM: {len(pendientes)} '
                  f'{"propuesta pendiente" if len(pendientes) == 1 else "propuestas pendientes"}.', *aviso]
        repartir = pendientes.filtered('solo_gerencia')
        if repartir:
            partes += ['', 'Para ti (repartir):', *lineas_por_tipo(repartir)]
        por_persona = {}
        for propuesta in pendientes - repartir:
            quien = propuesta.usuario_id.name or 'Sin vendedora'
            por_persona[quien] = por_persona.get(quien, 0) + 1
        if por_persona:
            partes += ['', 'Por vendedora: ' + ' · '.join(
                f'{quien} {n}' for quien, n in sorted(por_persona.items(), key=lambda par: (-par[1], par[0])))]
        partes += ['', DONDE]
        return '\n'.join(partes)
