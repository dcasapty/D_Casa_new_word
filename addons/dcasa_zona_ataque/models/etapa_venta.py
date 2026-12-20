"""La Zona como «Super CRM de ventas» (pedido del dueño, 2026-12-20): la etiqueta de venta del caso, espejo de
Conversaciones (las reglas puras en ``dcasa_conversaciones/models/etapa_venta_reglas.py``).

* **Una sola etiqueta para las dos pantallas.** Lo que pone la persona de la Zona en un caso se copia a sus chats (el
  del
  QR y el oficial) y lo que se pone en un chat (una vendedora, la cadena de la compra) se copia a su caso vivo. Así las
  vendedoras ven lo que hace Hillary y al revés.
* **Quién sale de la Zona.** Solo «Completado» o «Perdió interés». Un caso que compró queda en la cola, como «después de
  la venta», mientras va «Compró» → «Espera envío» → «Ya tiene su pedido» (hasta ``DIAS_POSTVENTA_EN_LA_ZONA`` días
  después de cerrarse); con «Completado» sale. Ajuste ``dcasa_zona_ataque.postventa_en_la_zona`` («si» de fábrica;
  «no» los saca al comprar, como antes). El caso se sigue cerrando con el pago como siempre (la atribución, las
  comisiones y las cifras no cambian): solo se sigue VIENDO.
* **«Perdió interés»** es «Descartar» (``za_descartar``) con sus motivos y sus reglas para agentes. Si una vendedora lo
  pone en Conversaciones, el caso abierto se descarta igual (con el motivo del chat).
* **«Seguimiento» con fecha** es «⏰ Volver a escribir el…»: se esconde hasta ese día.
* **Lo que no cambia**: los filtros (Míos de fábrica, se prenden y apagan como en Conversaciones). El orden de la cola
  sí
  (``caso_api.za_cola``): arriba quienes escribieron desde que entraron, el más reciente primero, y ahí se quedan.
"""
import logging
from datetime import timedelta

from odoo import api, fields, models
from odoo.addons.dcasa_brian.models.registro import BrianError, herramienta
from odoo.addons.dcasa_conversaciones.models import desenlace_reglas as D
from odoo.addons.dcasa_conversaciones.models import etapa_venta_reglas as EV
from odoo.addons.dcasa_conversaciones.models.desenlace import MAX_NOTA_DESENLACE
from odoo.addons.dcasa_conversaciones.models.etapa_venta import QUITAR
from odoo.exceptions import AccessError, ConcurrencyError, UserError
from odoo.fields import Domain
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY

from .agentes_za import CLAVE_COMO_AGENTE
from .ajustes import es_agente, es_gerencia, es_persona
from .herramientas_za import GRUPOS_ZONA, PARAM_CASO

_logger = logging.getLogger(__name__)

PARAM_POSTVENTA = 'dcasa_zona_ataque.postventa_en_la_zona'
# El espejo no rebota: lo que viene del caso no vuelve al caso, lo que viene de un chat no vuelve a ese chat.
CLAVE_DESDE_CASO = 'dcasa_za_etapa_desde_caso'
CLAVE_DESDE_CHAT = 'dcasa_za_etapa_desde_chat'
HERRAMIENTAS_DE_ETIQUETA = frozenset({'poner_etiqueta_del_caso'})
LIMITE_DEL_CRON = 500


def postventa_encendida(env):
    return env['ir.config_parameter'].sudo().get_param(PARAM_POSTVENTA, 'si') != 'no'


class ZaCasoEtapaVenta(models.Model):
    _inherit = 'dcasa.za.caso'

    etapa_venta = fields.Selection(EV.ETAPAS, 'Etiqueta de venta', readonly=True, index=True, copy=False)
    etapa_venta_en = fields.Datetime('Etiqueta desde', readonly=True, copy=False)
    etapa_venta_por_id = fields.Many2one('res.users', 'Puso la etiqueta', readonly=True, ondelete='set null',
                                         copy=False)
    etapa_venta_auto = fields.Boolean('Etiqueta puesta por el sistema', readonly=True, copy=False)

    # ------------------------------------------------------------------
    # Quién está en la Zona
    # ------------------------------------------------------------------

    @api.model
    def _za_dominio_vivos(self, ahora=None):
        """Los casos que se ven en la Zona: abiertos y sin «Completado» ni «Perdió interés»; con el ajuste encendido,
        también los que compraron hace poco y todavía no terminan (Compró, Espera envío, Ya tiene su pedido)."""
        ahora = ahora or fields.Datetime.now()
        vivos = Domain('abierto', '=', True)
        if postventa_encendida(self.env):
            vivos |= (Domain('etapa', '=', 'cerrado') & Domain('etapa_venta', 'in', EV.POSTVENTA)
                      & Domain('cerrado_en', '>=', ahora - timedelta(days=EV.DIAS_POSTVENTA_EN_LA_ZONA)))
        return vivos & Domain('etapa_venta', 'not in', EV.SALEN_DE_LA_ZONA)

    @api.model
    def _za_dominio_de_la_cola(self):
        return self._za_dominio_vivos()

    @api.private
    def _za_en_la_zona(self, ahora=None):
        self.ensure_one()
        caso = self.sudo()
        ahora = ahora or fields.Datetime.now()
        if caso.etapa_venta in EV.SALEN_DE_LA_ZONA:
            return False
        if caso.abierto:
            return True
        return bool(postventa_encendida(self.env) and caso.etapa == 'cerrado' and caso.etapa_venta in EV.POSTVENTA
                    and caso.cerrado_en and caso.cerrado_en >= ahora - timedelta(days=EV.DIAS_POSTVENTA_EN_LA_ZONA))

    @api.private
    def _za_etapa_venta_como_dict(self):
        self.ensure_one()
        caso = self.sudo()
        fecha = caso.proximo_paso_fecha if caso.etapa_venta == EV.SEGUIMIENTO and caso.dormido else False
        dato = EV.como_dict(caso.etapa_venta, caso.etapa_venta_auto, caso.etapa_venta_por_id.name or '',
                            fields.Datetime.to_string(caso.etapa_venta_en) if caso.etapa_venta_en else None,
                            fields.Datetime.to_string(fecha) if fecha else None)
        dato['postventa'] = bool(caso.etapa == 'cerrado' and caso.etapa_venta in EV.POSTVENTA)
        return dato

    def _za_fila(self, contacto, usuario, ordenes=None, lote=None):
        fila = super()._za_fila(contacto, usuario, ordenes=ordenes, lote=lote)
        caso = self.sudo()
        fila['etapa_venta'] = self._za_etapa_venta_como_dict()
        escribio = caso._za_escribio_en()
        fila['escribio_en'] = fields.Datetime.to_string(escribio) if escribio else None
        return fila

    # ------------------------------------------------------------------
    # Escribir la etiqueta (todas las vías pasan por aquí)
    # ------------------------------------------------------------------

    @api.private
    def _za_etapa_venta_poner(self, etapa, auto=False, usuario=None):
        """Pone ``etapa`` (o la quita con ``False``) en estos casos y en sus chats. Sin revisar permisos. Devuelve los
        casos que cambiaron."""
        cambian = self.sudo().filtered(lambda caso: caso.etapa_venta != (etapa or False)
                                       or (etapa and caso.etapa_venta_auto != bool(auto)))
        if cambian:
            cambian.write({
                'etapa_venta': etapa or False, 'etapa_venta_en': fields.Datetime.now() if etapa else False,
                'etapa_venta_auto': bool(etapa and auto),
                'etapa_venta_por_id': usuario.id if etapa and usuario and not auto else False})
        if not self.env.context.get(CLAVE_DESDE_CHAT) or cambian:
            chats = (self.sudo().conversacion_id | self.sudo().conversacion_oficial_id)
            if chats:
                chats.with_context(**{CLAVE_DESDE_CASO: True})._etapa_venta_poner(etapa, auto=auto, usuario=usuario,
                                                                                  notificar=True)
        return cambian

    def _terminar(self, etapa, canal='sistema', usuario=None, motivo=None, nota=None, detalle=None, tipo='cierre'):
        """Al cerrarse el caso: «Perdió interés» (descartado) o «Compró» (vendido; la entrega lo sigue avanzando). Es un
        extra: nunca deshace el cierre."""
        hecho = super()._terminar(etapa, canal, usuario, motivo=motivo, nota=nota, detalle=detalle, tipo=tipo)
        if hecho and not self.env.context.get(CLAVE_DESDE_CHAT):
            try:
                with self.env.cr.savepoint():
                    caso = self.sudo()
                    if etapa == 'perdido':
                        caso._za_etapa_venta_poner(EV.PERDIO_INTERES, auto=not usuario, usuario=usuario)
                    elif etapa == 'cerrado' and caso.etapa_venta not in EV.CADENA:
                        caso._za_etapa_venta_poner(EV.COMPRO, auto=not usuario, usuario=usuario)
            except (ConcurrencyError, *PG_CONCURRENCY_EXCEPTIONS_TO_RETRY):
                raise
            except Exception:   # noqa: BLE001 — la etiqueta es un dato: nunca rompe el cierre
                _logger.exception('Zona de Ataque: no pude poner la etiqueta de venta al cerrar el caso %s', self.id)
        return hecho

    @api.private
    @api.model
    def _abrir(self, partner, motivo, lead=None, oficial=None, texto=None, desde=None, ingreso_por='sofia',
               origen='sofia', usuario=None, canal='sofia', persona=None):
        """Un caso nuevo empieza con la etiqueta de su chat; si el chat traía una de un episodio terminado
        (Completado, Perdió interés o la cadena de una compra vieja), se limpia: es otro episodio."""
        ya_tenia = self.sudo().search_count([('abierto', '=', True), ('partner_id', '=', partner.id)], limit=1)
        caso = super()._abrir(partner, motivo, lead=lead, oficial=oficial, texto=texto, desde=desde,
                              ingreso_por=ingreso_por, origen=origen, usuario=usuario, canal=canal, persona=persona)
        if ya_tenia or not caso or caso.etapa_venta:
            return caso
        try:
            with self.env.cr.savepoint():
                chats = (caso.conversacion_id | caso.conversacion_oficial_id).sudo()
                viejos = chats.filtered(lambda chat: chat.etapa_venta in EV.SALEN_DE_LA_ZONA + EV.POSTVENTA)
                if viejos:
                    viejos.with_context(**{CLAVE_DESDE_CASO: True})._etapa_venta_poner(False)
                vigente = (chats - viejos).filtered('etapa_venta')[:1]
                if vigente:
                    caso.with_context(**{CLAVE_DESDE_CHAT: True})._za_etapa_venta_poner(
                        vigente.etapa_venta, auto=vigente.etapa_venta_auto, usuario=vigente.etapa_venta_por_id)
        except (ConcurrencyError, *PG_CONCURRENCY_EXCEPTIONS_TO_RETRY):
            raise
        except Exception:   # noqa: BLE001 — abrir el caso no depende de la etiqueta
            _logger.exception('Zona de Ataque: no pude poner la etiqueta del caso nuevo %s', caso.id)
        return caso

    # ------------------------------------------------------------------
    # La cadena de la entrega de los que ya compraron (cada 30 minutos)
    # ------------------------------------------------------------------

    @api.model
    def _za_etapa_venta_cadena(self):
        """Los casos que compraron y siguen en la Zona avanzan con su entrega (los que no tienen chat: los demás ya
        avanzan con el chat). Solo avanza. Devuelve cuántos cambiaron."""
        Conv = self.env['dcasa.conversacion'].sudo()
        casos = self.sudo().search(self._za_dominio_vivos() & Domain('etapa', '=', 'cerrado')
                                   & Domain('compro_orden_id', '!=', False), limit=LIMITE_DEL_CRON)
        cambiados = 0
        for caso in casos:
            try:
                with self.env.cr.savepoint():
                    nueva = Conv._etapa_venta_de_la_venta(caso.compro_orden_id)
                    if EV.avanza(caso.etapa_venta, nueva):
                        cambiados += len(caso._za_etapa_venta_poner(nueva, auto=True))
            except (ConcurrencyError, *PG_CONCURRENCY_EXCEPTIONS_TO_RETRY):
                raise
            except Exception:   # noqa: BLE001 — un caso raro no deja a los demás sin revisar
                _logger.exception('Zona de Ataque: no pude avanzar la etiqueta del caso %s', caso.id)
        return cambiados

    @api.model
    def _cron_mantenimiento(self):
        resultado = super()._cron_mantenimiento()
        try:
            with self.env.cr.savepoint():
                self._za_etapa_venta_cadena()
        except Exception:   # noqa: BLE001 — el mantenimiento de siempre ya corrió
            _logger.exception('Zona de Ataque: falló la cadena de la etiqueta de venta en el mantenimiento')
        return resultado

    @api.model
    def _za_ventas_entregadas(self, ordenes):
        """El chofer (o una persona) entregó estas ventas: sus casos y sus chats avanzan ya, sin esperar el cron."""
        Conv = self.env['dcasa.conversacion'].sudo()
        Conv._etapa_venta_por_ventas(ordenes)
        casos = self.sudo().search(self._za_dominio_vivos() & Domain('compro_orden_id', 'in', ordenes.ids))
        for caso in casos:
            nueva = Conv._etapa_venta_de_la_venta(caso.compro_orden_id)
            if EV.avanza(caso.etapa_venta, nueva):
                caso._za_etapa_venta_poner(nueva, auto=True)

    # ------------------------------------------------------------------
    # La API de la pantalla: «⋯ › Etiqueta de venta»
    # ------------------------------------------------------------------

    @api.model
    def za_poner_etapa_venta(self, caso_id, etapa, motivo=None, fecha=None, nota=None):  # noqa: PLR0912
        """La etiqueta de venta del caso, a mano (un toque en «⋯»). ``perdio_interes`` es «Descartar» con su
        ``motivo``; ``seguimiento`` con ``fecha`` es «Volver a escribir el…»; ``compro``/``completado`` en un caso
        abierto lo cierran como venta (solo una persona, con nota); en un caso que ya compró solo se mueve la cadena
        de la entrega. Un agente de IA solo pone las suaves. ``sin`` la quita. Devuelve ``{caso_id, etapa_venta,
        resultado}``."""
        usuario = self._za_quien(escribe=True)
        if etapa != QUITAR and not EV.es_valida(etapa):
            raise UserError(self.env._('Esa etiqueta de venta no existe. Las que hay: %s.',
                                       ', '.join(EV.NOMBRES.values())))
        agente = bool(self.env.context.get(CLAVE_COMO_AGENTE)) or self._za_es_agente_de_ia(usuario) \
            or (es_agente(usuario) and not es_persona(usuario) and not es_gerencia(usuario))
        if agente and not EV.puede_poner_agente(etapa):
            raise AccessError(self.env._('Un agente de IA solo pone: %s. «Perdió interés» es descartar_lead.',
                                         ', '.join(EV.NOMBRES[clave] for clave in EV.SUAVES)))
        if nota is not None and not isinstance(nota, str):
            raise UserError(self.env._('La nota tiene que ser texto.'))
        nota = ' '.join((nota or '').split())[:MAX_NOTA_DESENLACE]
        if etapa == EV.PERDIO_INTERES:
            respuesta = self.za_marcar_desenlace(caso_id, D.PERDIDO, motivo, None, nota or None)
            caso = self._za_caso_para(caso_id, abierto=False)
            return {**respuesta, 'etapa_venta': caso._za_etapa_venta_como_dict()}
        caso = self._za_caso_para(caso_id, abierto=False, bloquear=True)
        if not caso._za_en_la_zona() and not (caso.abierto and etapa != QUITAR):
            raise UserError(self.env._('Este cliente ya salió de la Zona.'))
        if not caso.abierto and etapa not in EV.CADENA:
            raise UserError(self.env._('Este cliente ya compró: aquí solo va «Compró», «Espera envío», «Ya tiene su '
                                       'pedido» o «Completado».'))
        if etapa == EV.SEGUIMIENTO and fecha:
            self.za_marcar_desenlace(caso.id, D.VOLVER, None, fecha, nota or None)
        elif etapa in EV.PIDEN_NOTA_SIN_COMPRA and caso.abierto:
            self.za_marcar_desenlace(caso.id, D.COMPRO, None, None, nota or None)
        else:
            dueno = caso.reclamado_por
            if dueno and dueno != usuario and caso.reclamado_hasta and caso.reclamado_hasta > fields.Datetime.now() \
                    and not es_gerencia(usuario):
                raise UserError(self.env._('Lo atiende %s: pídeselo o espera a que termine su turno.', dueno.name))
            if caso.dormido and etapa != EV.SEGUIMIENTO:
                caso._za_despertar(self.env._('%s le puso otra etiqueta: volvió a la cola.', usuario.name))
        caso.invalidate_recordset()
        if etapa != EV.COMPRO or caso.etapa_venta not in EV.CADENA:
            caso._za_etapa_venta_poner(False if etapa == QUITAR else etapa, auto=False, usuario=usuario)
        canal = self.env['dcasa.conversacion']._za_canal_de(usuario)
        texto = self.env._('%s quitó la etiqueta de venta.', usuario.name) if etapa == QUITAR else self.env._(
            '%(quien)s puso la etiqueta «%(etiqueta)s».', quien=usuario.name, etiqueta=EV.etiqueta(etapa))
        self.env['dcasa.za.evento']._anotar(caso, 'nota', canal, texto + (f' {nota}' if nota else ''), usuario,
                                            datos={'etapa_venta': etapa})
        caso.invalidate_recordset()
        resultado = self.env._('Listo: quedó «%s».', EV.NOMBRES[etapa]) if etapa != QUITAR \
            else self.env._('Listo: sin etiqueta.')
        if etapa in EV.SALEN_DE_LA_ZONA:
            resultado += ' ' + self.env._('Sale de la Zona.')
        return {'caso_id': caso.id, 'etapa_venta': caso._za_etapa_venta_como_dict(), 'resultado': resultado}


class DcasaConversacionEtapaVentaZona(models.Model):
    _inherit = 'dcasa.conversacion'

    def _etapa_venta_al_cambiar(self):
        """Lo que se puso en un chat (una vendedora, la compra, «No responde») va a su caso vivo de la Zona y a su
        otro chat. «Perdió interés» puesto por una persona descarta el caso abierto; «Compró» o «Completado» a mano lo
        cierran como venta (como «⋯ › Compró» en la Zona)."""
        resultado = super()._etapa_venta_al_cambiar()
        if self.env.context.get(CLAVE_DESDE_CASO):
            return resultado
        Caso = self.env['dcasa.za.caso'].sudo()
        chats = self.sudo()
        recientes = Domain('etapa', '=', 'cerrado') & Domain(
            'cerrado_en', '>=', fields.Datetime.now() - timedelta(days=EV.DIAS_POSTVENTA_EN_LA_ZONA))
        casos = Caso.search((Domain('abierto', '=', True) | recientes)
                            & (Domain('conversacion_id', 'in', chats.ids)
                               | Domain('conversacion_oficial_id', 'in', chats.ids)))
        for caso in casos:
            chat = (caso.conversacion_id | caso.conversacion_oficial_id) & chats
            chat = chat.sorted('etapa_venta_en', reverse=True)[:1]
            try:
                with self.env.cr.savepoint():
                    caso._za_etapa_venta_desde_chat(chat)
            except (ConcurrencyError, *PG_CONCURRENCY_EXCEPTIONS_TO_RETRY):
                raise
            except Exception:   # noqa: BLE001 — el chat nunca falla por su caso
                _logger.exception('Zona de Ataque: no pude copiar la etiqueta del chat %s a su caso', chat.id)
        return resultado

    def _resumen_panel(self, sin_leer=None):
        """Las vendedoras ven quién trabaja al cliente en la Zona: «En la Zona · Hillary»."""
        resumen = super()._resumen_panel(sin_leer)
        caso = self.sudo().dcasa_za_caso_id
        zona = None
        if caso and caso._za_en_la_zona():
            ahora = fields.Datetime.now()
            persona = caso.reclamado_por if caso.reclamado_por and caso.reclamado_hasta \
                and caso.reclamado_hasta > ahora else caso.persona_id
            zona = {'caso_id': caso.id, 'persona': persona.name or '', 'abierto': caso.abierto,
                    'texto': self.env._('En la Zona · %s', persona.name) if persona else self.env._('En la Zona')}
        resumen['zona'] = zona
        return resumen

    def _despues_de_mensaje(self, mensaje):
        """Si el cliente escribe, «Perdió interés» se quita (volvió), como «Perdido»."""
        super()._despues_de_mensaje(mensaje)
        conv = self.sudo()
        if mensaje.autor == 'cliente' and conv.etapa_venta == EV.PERDIO_INTERES and conv.desenlace != D.PERDIDO:
            conv._etapa_venta_poner(False)


class ZaCasoEtapaVentaDesdeChat(models.Model):
    _inherit = 'dcasa.za.caso'

    @api.private
    def _za_etapa_venta_desde_chat(self, chat):
        self.ensure_one()
        caso = self.with_context(**{CLAVE_DESDE_CHAT: True}).sudo()
        etapa, auto, usuario = chat.etapa_venta, chat.etapa_venta_auto, chat.etapa_venta_por_id
        if caso.abierto and etapa == EV.PERDIO_INTERES and not auto:
            canal = self.env['dcasa.conversacion']._za_canal_de(usuario) if usuario else 'sistema'
            caso._terminar('perdido', canal, usuario or None, motivo=chat.desenlace_motivo or 'otro',
                           nota=chat.desenlace_nota or None, tipo='descarte', detalle=self.env._(
                               '%(quien)s marcó «❌ Perdió interés» en Conversaciones.',
                               quien=usuario.name or self.env._('Alguien')))
        elif caso.abierto and etapa in EV.PIDEN_NOTA_SIN_COMPRA and not auto and usuario:
            canal = self.env['dcasa.conversacion']._za_canal_de(usuario)
            caso.write({'compro_a_mano': True, 'desenlace_por_id': usuario.id,
                        'desenlace_nota': chat.desenlace_nota or False, 'dormido': False})
            caso._terminar('cerrado', canal, usuario, tipo='cierre', detalle=self.env._(
                '%(quien)s marcó «✅ Compró» en Conversaciones: %(nota)s', quien=usuario.name,
                nota=chat.desenlace_nota or ''))
        caso._za_etapa_venta_poner(etapa or False, auto=auto, usuario=usuario)


class BrianHerramientasEtapaVentaZona(models.AbstractModel):
    _inherit = 'brian.herramientas'

    @api.model
    def _za_herramientas(self):
        return super()._za_herramientas() | HERRAMIENTAS_DE_ETIQUETA

    @api.model
    def _za_fila_para_agente(self, fila):
        salida = super()._za_fila_para_agente(fila)
        etapa = fila.get('etapa_venta') or {}
        salida['etiqueta_de_venta'] = {
            'clave': etapa.get('clave'), 'nombre': etapa.get('nombre') or None,
            'la_puso_el_sistema': bool(etapa.get('auto')), 'despues_de_la_venta': bool(etapa.get('postventa')),
            'que_puedes_poner': list(EV.SUAVES),
        }
        salida['escribio_en'] = fila.get('escribio_en')
        return salida

    @herramienta(
        nombre='poner_etiqueta_del_caso',
        descripcion='Pone la etiqueta de venta de un caso de la Zona (la ven también las vendedoras en '
                    'Conversaciones). Un agente solo pone: atendido, seguimiento (con «fecha» AAAA-MM-DD opcional: se '
                    'esconde de la cola hasta ese día), pensativo, a_punto_de_pagar o ira_a_la_tienda. «Compró» y la '
                    'entrega se ponen solas con el pago; «Perdió interés» es descartar_lead.',
        parametros={'caso_id': PARAM_CASO,
                    'etiqueta': {'type': 'string', 'enum': list(EV.SUAVES), 'description': 'La etiqueta.'},
                    'fecha': {'type': 'string', 'description': 'Solo con «seguimiento», opcional: AAAA-MM-DD.'}},
        requeridos=['caso_id', 'etiqueta'],
        nivel='construccion', categoria='ventas', grupos=GRUPOS_ZONA, agentes=True,
        ejemplos=['el caso 12 dijo que paga hoy → caso_id=12, etiqueta=a_punto_de_pagar'],
    )
    def _h_poner_etiqueta_del_caso(self, caso_id, etiqueta, fecha=None):
        if not EV.puede_poner_agente(etiqueta):
            raise BrianError('Por aquí solo se ponen: ' + ', '.join(EV.SUAVES) + '.')
        if fecha and etiqueta != EV.SEGUIMIENTO:
            raise BrianError('La fecha solo va con «seguimiento».')
        caso = self._za_caso_para_herramienta(caso_id, abierto=True)
        respuesta = self.env['dcasa.za.caso'].za_poner_etapa_venta(caso.id, etiqueta, None, fecha or None, None)
        return {'mensaje': respuesta['resultado'], 'caso_id': caso.id,
                'etiqueta_de_venta': respuesta['etapa_venta']['nombre']}


def migrar_casos(env):
    """Los casos que ya existían reciben su etiqueta (la migración 19.0.1.0.6; idempotente: no toca uno que ya la
    tiene). Descartado → «Perdió interés»; cerrado con una compra de los últimos días → «Compró» (el mantenimiento lo
    avanza por la entrega y sale con «Completado»); cerrado antes → «Completado» (historia: no vuelve a la cola);
    abierto y dormido → «Seguimiento». Los abiertos sin dormir quedan sin etiqueta. Devuelve cuántos."""
    env.cr.execute("""
        UPDATE dcasa_za_caso
           SET etapa_venta = CASE
                   WHEN etapa = 'perdido' THEN 'perdio_interes'
                   WHEN etapa = 'cerrado' AND compro_orden_id IS NOT NULL
                        AND cerrado_en >= (NOW() AT TIME ZONE 'UTC') - make_interval(days => %s) THEN 'compro'
                   WHEN etapa = 'cerrado' THEN 'completado'
                   ELSE 'seguimiento' END,
               etapa_venta_auto = TRUE,
               etapa_venta_en = NOW() AT TIME ZONE 'UTC'
         WHERE etapa_venta IS NULL
           AND (etapa IN ('perdido', 'cerrado') OR COALESCE(dormido, FALSE))""", [EV.DIAS_POSTVENTA_EN_LA_ZONA])
    cuantos = env.cr.rowcount
    env['dcasa.za.caso'].invalidate_model(['etapa_venta', 'etapa_venta_auto', 'etapa_venta_en'])
    return cuantos
