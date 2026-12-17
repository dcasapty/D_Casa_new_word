"""Las conversaciones de la Zona de Ataque (docs/ZONA_DE_ATAQUE.md, «Traspasos»).

Una conversación está «en la Zona» cuando pertenece a un caso ABIERTO: el chat del QR de ese cliente
(``dcasa_za_oculta``)
o el chat del WhatsApp oficial de donde venía (``dcasa_za_corte``). Aquí se sobrescribe, solo para esas conversaciones:

* quién contesta (``_controla_bot``, ``_normalizar_pausa``, ``_valores_de_pausa``, ``_poner_en_humano``): Juan en MODO
ZONA
  contesta solo en el QR; si una persona escribe, calla el tiempo propio de la Zona y después vuelve;
* qué le dice Odoo al Worker (``_estado_para_worker``): la llave ``zona`` del contrato C1 (solo en el chat del QR);
* los 2 seguimientos del piloto automático (``_motivo_sin_seguimiento``, ``_programar_seguimiento``);
* el primer mensaje (``_dcasa_iniciar_en_qr``): todos los frenos del QR siguen y el tope de personas nuevas pasa a ser
el
  ajuste de la Zona (vacío = sin tope), más el botón rojo, la guardia de salida y «volvió por el oficial»;
* los avisos de «hace falta una persona» van a la persona de la Zona, nunca a la vendedora que tenía al cliente;
  salvo si lo pide por el WhatsApp oficial: ese chat se descongela y pasa a la vendedora de turno (2026-12-17);
* la vendedora que tenía al cliente ve su chat CONGELADO (solo lectura, hasta el día del pase) y nada de lo posterior:
ver
  ``mensaje.py`` (cada mensaje nuevo queda oculto) y ``security/za_security.xml`` (reglas de registro).

La Zona nunca escribe por el WhatsApp oficial. Lo que de verdad sale lo cuenta el libro (``dcasa.za.evento``).
"""
import logging

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.addons.dcasa_conversaciones.models import seguimiento_qr as Q
from odoo.addons.dcasa_conversaciones.models.avisos_texto import armar
from odoo.addons.dcasa_conversaciones.models.seguimiento_qr import MOTIVOS
from odoo.exceptions import AccessError, UserError

from . import reglas as R
from .ajustes import es_agente, es_gerencia, es_persona
from .evento import CLAVE_ACCION_DE_BRIAN
from .reglas import GRUPOS_DE_LA_ZONA

_logger = logging.getLogger(__name__)

# Una llave de contexto de seguridad lleva SIEMPRE un objeto, nunca True: el contexto lo manda quien llama por RPC
# (CONTEXTO_AGENTICO, 2026-12-04) y una llave booleana la fabrica cualquiera. Los objetos no viajan por JSON.
PERMISO_DE_LA_ZONA = object()
CLAVE_PERMISO = 'dcasa_za_permiso'
CLAVE_PROGRAMAR = 'dcasa_za_programar'
# Una lista en el contexto donde ``_za_revisar_texto`` deja el aviso de que la guardia quitó algo (``_za_enviar``).
CLAVE_AVISOS_GUARDIA = 'dcasa_za_avisos_guardia'
SIN_TOPE = 10 ** 6
MOTIVO_ZONA = 'zona'
if MOTIVO_ZONA not in dict(MOTIVOS):   # el motivo del libro de primeros mensajes para lo que escribe la Zona
    MOTIVOS.append((MOTIVO_ZONA, 'Zona de Ataque'))


CAMPOS_DE_AJUSTES_QUE_SE_COPIAN = (
    'zona_horaria', 'horario_inicio', 'horario_fin', 'horario_fin_domingo', 'dia_domingo', 'dia_lunes', 'dia_martes',
    'dia_miercoles', 'dia_jueves', 'dia_viernes', 'dia_sabado', 'qr_primeros_por_dia', 'qr_minutos_entre_primeros',
    'qr_dias_sin_repetir', 'pausa_por_defecto_minutos')


def ajustes_con(ajustes, valores):
    """Una copia de los ajustes de Juan con unos valores distintos (sin escribir nada en la base). Ojo: NO con
    ``new(origin=…)``: dos copias del mismo registro comparten el caché y la segunda hereda los valores de la
    primera."""
    copia = {campo: ajustes[campo] for campo in CAMPOS_DE_AJUSTES_QUE_SE_COPIAN if campo in ajustes._fields}
    return ajustes.new({**copia, **valores})


class ProgramadoPor:
    """La hora a la que la persona quiere que salga un primer mensaje (viaja en el contexto, como el permiso)."""

    def __init__(self, cuando):
        self.cuando = cuando


class DcasaPrimerContacto(models.Model):
    _inherit = 'dcasa.primer.contacto'

    motivo = fields.Selection(selection_add=[(MOTIVO_ZONA, 'Zona de Ataque')], ondelete={MOTIVO_ZONA: 'set null'})


# En el contexto: el aviso es del pase a ventas de un cliente de la Zona (va a la vendedora, no a la Zona).
CLAVE_PASE_A_VENTAS = 'dcasa_za_pase_a_ventas'


class DcasaConversacion(models.Model):
    _name = 'dcasa.conversacion'
    _inherit = ['dcasa.conversacion', 'dcasa.za.protegido']
    _za_protegidos = ('dcasa_za_caso_id', 'dcasa_za_oculta', 'dcasa_za_corte', 'dcasa_za_hay_ocultos')

    # Estos campos los leen solo la Zona y Gerencia (la vendedora no se entera): las reglas de registro los usan igual.
    dcasa_za_caso_id = fields.Many2one(
        'dcasa.za.caso', 'Caso de la Zona', copy=False, readonly=True, index='btree_not_null', ondelete='set null',
        groups=GRUPOS_DE_LA_ZONA)
    dcasa_za_oculta = fields.Boolean(
        'Chat de la Zona (escondido a las vendedoras)', copy=False, readonly=True, groups=GRUPOS_DE_LA_ZONA,
        help='El chat del QR de un cliente de la Zona: las vendedoras no lo ven.')
    dcasa_za_corte = fields.Datetime(
        'Congelado hasta', copy=False, readonly=True, groups=GRUPOS_DE_LA_ZONA,
        help='En el chat de donde venía el cliente: lo anterior a este momento sigue a la vista de la vendedora; lo '
             'posterior, mientras el caso esté abierto, no.')
    dcasa_za_hay_ocultos = fields.Boolean(copy=False, readonly=True, groups=GRUPOS_DE_LA_ZONA)

    # ------------------------------------------------------------------
    # De qué caso es
    # ------------------------------------------------------------------

    def _za_caso_abierto(self):
        """El caso ABIERTO de la Zona al que pertenece este chat (el del QR o el oficial), o vacío."""
        self.ensure_one()
        caso = self.sudo().dcasa_za_caso_id
        return caso if caso and caso.abierto else self.env['dcasa.za.caso']

    def _za_chat_qr(self):
        """El caso abierto de la Zona si ESTE es el chat del QR del caso; si no, vacío."""
        caso = self._za_caso_abierto()
        return caso if caso and caso.conversacion_id == self.sudo() else self.env['dcasa.za.caso']

    @api.model
    def _za_caso_del_cliente(self, partner):
        """El caso abierto de este cliente (o de su ficha comercial), o vacío."""
        if not partner:
            return self.env['dcasa.za.caso']
        return self.env['dcasa.za.caso'].sudo().search([
            ('abierto', '=', True), ('partner_id', 'in', (partner | partner.commercial_partner_id).ids)], limit=1)

    @api.model
    def _za_cuando_sale(self, ajustes=None, ahora=None):
        """Cuándo saldría ahora un primer mensaje de la Zona (con los ajustes de la Zona): ``None`` = enseguida."""
        return self.with_context(**{CLAVE_PERMISO: PERMISO_DE_LA_ZONA})._dcasa_cuando_sale(ajustes, ahora)

    def _za_seguro(self, que, hacer):
        """Lo que la Zona agrega a un mensaje que llega (la etapa, el aviso…) nunca tumba la entrada del mensaje."""
        try:
            with self.env.cr.savepoint():
                return hacer()
        except Exception:   # noqa: BLE001
            _logger.exception('Zona de Ataque: falló «%s» en la conversación %s', que, self.id)
            return None

    # ------------------------------------------------------------------
    # Quién contesta
    # ------------------------------------------------------------------

    def _controla_bot(self, ahora=None):
        controla = super()._controla_bot(ahora)
        if controla and self.sudo().dcasa_za_caso_id and self._za_chat_qr() \
                and self.env['dcasa.za.ajustes'].obtener().pausada:
            return False   # con la Zona pausada, tampoco Juan en modo Zona le escribe
        return controla

    def _normalizar_pausa(self):
        """Al vencer la pausa PROPIA de la Zona vuelve Juan en modo Zona (la base ya lo hace; aquí se deja dicho y se
        libera el candado de turno)."""
        ahora = fields.Datetime.now()
        vencidas = self.sudo().filtered(lambda c: c.estado == 'humano' and c.pausada_hasta and c.pausada_hasta <= ahora
                                        and c.dcasa_za_caso_id and c._za_chat_qr())
        super()._normalizar_pausa()
        for conv in vencidas:
            caso = conv._za_chat_qr()
            if caso:
                caso.sudo().write({'reclamado_por': False, 'reclamado_hasta': False, 'espera_persona': False,
                                   'espera_persona_nota': False, 'espera_persona_a_id': False})
                self.env['dcasa.za.evento']._anotar(
                    caso, 'devolver', 'sistema', self.env._('Venció la pausa: vuelve Juan en modo Zona.'), None)
                conv._za_sincronizar_atiende()

    def _valores_de_pausa(self, ajustes, ahora, cambia_a_humano):
        """El tiempo que Juan calla cuando escribe una persona de la Zona es el de la Zona (si está puesto)."""
        if self.sudo().dcasa_za_caso_id and self._za_chat_qr():
            minutos = self.env['dcasa.za.ajustes'].obtener().minutos_vuelta_juan
            if minutos:
                ajustes = ajustes_con(ajustes, {'pausa_por_defecto_minutos': minutos})
        return super()._valores_de_pausa(ajustes, ahora, cambia_a_humano)

    def _poner_en_humano(self, usuario=None, minutos=None):
        for conv in self:
            tiempo = minutos
            if tiempo is None and conv.sudo().dcasa_za_caso_id and conv._za_chat_qr():
                tiempo = self.env['dcasa.za.ajustes'].obtener().minutos_vuelta_juan or None
            super(DcasaConversacion, conv)._poner_en_humano(usuario=usuario, minutos=tiempo)
        self._za_sincronizar_atiende()

    def _devolver(self, usuario, nota=None):
        super()._devolver(usuario, nota)
        self._za_sincronizar_atiende()

    def _cerrar(self, usuario):
        super()._cerrar(usuario)
        self._za_sincronizar_atiende()

    def _tomar_al_enviar(self, mensaje, texto, usuario, ahora):
        super()._tomar_al_enviar(mensaje, texto, usuario, ahora)
        caso = self._za_chat_qr()
        if caso:
            self._za_sincronizar_atiende()
            if es_persona(usuario) or es_agente(usuario):
                self.env['dcasa.za.sesion']._mensaje(usuario)
            self.env['dcasa.za.evento']._anotar(
                caso, 'mensaje', self._za_canal_de(usuario), (texto or self.env._('(adjunto)'))[:200], usuario,
                datos={'mensaje_id': mensaje.id})

    @api.private
    @api.model
    def _za_canal_de(self, usuario):
        """Por dónde escribe esta persona: un agente de IA entra por el MCP; la persona, por la pantalla."""
        return 'mcp' if es_agente(usuario) and not es_persona(usuario) else 'pantalla'

    def _za_sincronizar_atiende(self):
        """Pone en el caso quién tiene el chat del QR según el estado de la conversación."""
        ahora = fields.Datetime.now()
        for conv in self.sudo():
            caso = conv._za_chat_qr()
            if not caso:
                continue
            if conv.estado == 'humano' and (not conv.pausada_hasta or conv.pausada_hasta > ahora):
                usuario = conv.asignada_a
                atiende = 'agente' if usuario and es_agente(usuario) and not es_persona(usuario) else 'persona'
            elif conv.estado == 'bot':
                atiende = 'juan'
            else:
                atiende = 'espera'
            if caso.atiende != atiende:
                caso.sudo().write({'atiende': atiende})

    # ------------------------------------------------------------------
    # Lo que se le dice al Worker (contrato C1)
    # ------------------------------------------------------------------

    def _estado_para_worker(self, ajustes=None):
        estado = super()._estado_para_worker(ajustes)
        caso = self._za_chat_qr() if self.sudo().dcasa_za_caso_id else None
        if caso:
            za = self.env['dcasa.za.ajustes'].obtener()
            if za.pausada:
                estado['bot_activo'] = False
            estado['zona'] = self._za_llave_zona(caso)
        return estado

    def _za_llave_zona(self, caso):
        """La llave ``estado['zona']`` del contrato C1 (la misma que se le manda al Worker de Juan y a su guardia)."""
        conv = self.sudo()
        return {
            'activo': True,
            'firma': caso.firma,
            'descuento_max_pct': self.env['dcasa.za.ajustes'].obtener().descuento_maximo(),
            'puede_confirmar_pagos': False,
            'seguimiento_n': conv.seguimiento_numero_pedido if conv.seguimiento_pedido_en else None,
            'seguimientos_max': R.cargar_za()['seguimientos'],
            'urgencia_solo_con_stock': True,
        }

    # ------------------------------------------------------------------
    # Los 2 seguimientos del piloto automático
    # ------------------------------------------------------------------

    def _motivo_sin_seguimiento(self, ahora=None, ajustes=None):
        caso = self._za_chat_qr() if self.sudo().dcasa_za_caso_id else None
        if not caso:
            return super()._motivo_sin_seguimiento(ahora, ajustes)
        self.ensure_one()
        ahora = ahora or fields.Datetime.now()
        ajustes = ajustes or self.env['dcasa.juan.ajustes'].obtener()
        if self.env['dcasa.za.ajustes'].obtener().pausada:
            return 'la Zona de Ataque está pausada'
        if not ajustes.canal_activo(self.canal):
            return 'el asistente está apagado'
        if ajustes.seguimiento_maximo <= 0:
            return 'el seguimiento está apagado'
        if self.estado == 'cerrada':
            return 'la conversación está cerrada'
        if not self._controla_bot(ahora):
            return 'la atiende una persona'
        if caso.espera_persona:
            return 'espera a una persona de la Zona'
        if caso._ficha_que_pidio_no_contactar():
            return 'pidió que no lo contacten'
        # A diferencia de Juan solo, aquí escribimos NOSOTROS primero: el seguimiento va después de nuestro último
        # mensaje
        # (de Juan o de una persona de la Zona) si el cliente no contestó.
        if self.ultimo_mensaje_autor not in ('bot', 'vendedora'):
            return 'el último mensaje no es nuestro: Juan le contesta'
        if self.seguimientos_enviados >= R.cargar_za()['seguimientos']:
            return 'ya recibió los seguimientos'
        # Sin ``_motivo_por_persona``: el chat oficial del mismo cliente (cerrado por las 24 horas) no le quita el turno
        # ni le gasta los seguimientos al chat de la Zona: los 2 de la Zona son suyos.
        if self._ya_compro():
            return 'ya es cliente: ya compró'
        lead = caso.lead_id.sudo()
        if lead and not (lead.active and lead.won_status == 'pending'):
            return 'su oportunidad ya se cerró'
        return None

    def _programar_seguimiento(self, desde=None):
        zona = self.sudo().filtered(lambda c: c.dcasa_za_caso_id and c._za_chat_qr())
        otros = self.browse([c.id for c in self if c.id not in set(zona.ids)])
        if otros:
            super(DcasaConversacion, otros)._programar_seguimiento(desde)
        if zona:
            zona._za_programar_seguimiento(desde)

    def _za_programar_seguimiento(self, desde=None):
        """Lo mismo que la base, con los 2 seguimientos y los horarios de la Zona (vacío = los de Juan)."""
        ajustes = self.env['dcasa.juan.ajustes'].obtener()
        za = self.env['dcasa.za.ajustes'].obtener()
        horario = ajustes.horario()
        regla = H.ReglaSeguimiento(
            primero_horas=za.horas_seguimiento_1 or ajustes.seguimiento_primero_horas,
            segundo_dias=((za.horas_seguimiento_2 / 24.0) if za.horas_seguimiento_2
                          else ajustes.seguimiento_segundo_dias),
            solo_horario_laboral=ajustes.seguimiento_solo_horario_laboral, maximo=R.cargar_za()['seguimientos'])
        ahora = fields.Datetime.now()
        for conv in self.sudo():
            proximo = False
            if conv.seguimiento_pedido_en:
                proximo = False
            elif conv._motivo_sin_seguimiento(ahora, ajustes) is None:
                base = max(conv.ultima_actividad, desde) if desde and conv.ultima_actividad else (
                    conv.ultima_actividad or desde)
                proximo = H.proximo_seguimiento(
                    conv.seguimientos_enviados, base, conv.ultimo_seguimiento_en, regla, horario) or False
            if not proximo:
                programado = False
            elif proximo == conv.seguimiento_proximo:
                programado = conv.seguimiento_programado_en
            else:
                programado = ahora
            conv.write({'seguimiento_proximo': proximo, 'seguimiento_programado_en': programado})

    # ------------------------------------------------------------------
    # Lo que llega y lo que sale
    # ------------------------------------------------------------------

    @api.model
    def _obtener_o_crear(self, canal, id_externo, nombre=None, celular=None, ts=None):
        conv, creada = super()._obtener_o_crear(canal, id_externo, nombre, celular, ts)
        if canal == Q.CANAL_QR and not conv.dcasa_za_caso_id:
            conv._za_seguro('ligar el chat del QR a su caso', conv._za_ligar_si_es_de_la_zona)
        return conv, creada

    def _za_ligar_si_es_de_la_zona(self):
        """Un cliente con caso abierto le escribió primero al número del QR: ese chat es de la Zona."""
        self.ensure_one()
        caso = self._za_caso_del_cliente(self.sudo().partner_id)
        if caso and not caso.conversacion_id:
            caso._ligar_chat_qr(self)
        return caso

    @api.model
    def _dcasa_conversacion_qr(self, partner, celular=None, crear=False):
        conv = super()._dcasa_conversacion_qr(partner, celular, crear)
        if conv and not conv.dcasa_za_caso_id:
            caso = self._za_caso_del_cliente(partner)
            if caso and not caso.conversacion_id:
                caso._ligar_chat_qr(conv)
        return conv

    def _despues_de_mensaje(self, mensaje):
        super()._despues_de_mensaje(mensaje)
        if self.sudo().dcasa_za_caso_id:
            self._za_seguro('lo que la Zona anota de un mensaje', lambda: self._za_despues_de_mensaje(mensaje))

    def _za_despues_de_mensaje(self, mensaje):
        caso = self._za_caso_abierto()
        if not caso or mensaje.autor != 'cliente':
            return
        Evento = self.env['dcasa.za.evento']
        if self == caso.conversacion_id.sudo():
            caso._subir_a('respondio', usuario=None)
            Evento._anotar(caso, 'respuesta', 'sistema', self.env._('El cliente contestó por el QR.'), None,
                           datos={'mensaje_id': mensaje.id})
            self._za_avisar_a_la_persona(self.env._(
                '💬 %(cliente)s te contestó por el WhatsApp de seguimiento. Ábrelo en CRM › Zona de Ataque.',
                cliente=caso.partner_id.display_name), caso)
        elif self == caso.conversacion_oficial_id.sudo() and mensaje.ts and mensaje.ts > caso.pasado_en:
            caso.sudo().write({'volvio_oficial_en': mensaje.ts})
            Evento._anotar(caso, 'volvio_oficial', 'sistema', self.env._(
                'El cliente volvió a escribir por el WhatsApp oficial: lo atiende Juan o la vendedora; la Zona no '
                'escribe ahí.'), None, datos={'mensaje_id': mensaje.id})

    def _texto_espera(self, minutos, para_quien_lo_tiene):
        """«Un cliente te espera» en un chat de la Zona: no se «atiende» con un botón de las vendedoras; se abre desde
        la Zona de Ataque."""
        if not (self.sudo().dcasa_za_caso_id and self._za_chat_qr()):
            return super()._texto_espera(minutos, para_quien_lo_tiene)
        cliente, cuanto = self._aviso_cliente(), self._cuanto_tiempo(minutos)
        if para_quien_lo_tiene:
            return armar(
                self.env._('⏰ Un cliente te espera'),
                self.env._('%(cliente)s te escribe por el WhatsApp de seguimiento y lleva %(cuanto)s sin respuesta.',
                           cliente=cliente, cuanto=cuanto),
                self.env._('Ábrelo en CRM › Zona de Ataque para contestarle.'))
        atiende = self.sudo().asignada_a
        return armar(
            self.env._('⏰ Un cliente espera respuesta'),
            self.env._('%(cliente)s escribe por el WhatsApp de seguimiento y lleva %(cuanto)s sin respuesta.',
                       cliente=cliente, cuanto=cuanto),
            self.env._('Lo atiende %s.', atiende.name) if atiende else self.env._('Nadie lo tiene todavía.'),
            self.env._('Ábrelo en CRM › Zona de Ataque si lo vas a contestar tú.'))

    def _za_avisar_a_la_persona(self, texto, caso=None):
        """Un aviso corto por Telegram a la persona de la Zona de ese caso (nunca a una vendedora)."""
        caso = caso or self._za_caso_abierto()
        persona = caso.persona_id or self.env['res.users']._za_personas()[:1]
        return self._avisar_por_telegram(texto, usuarios=persona) if persona else 0

    def _marcar_no_contactar(self, motivo):
        super()._marcar_no_contactar(motivo)
        # Se cierra el caso de la ficha y TODO caso ligado a esta conversación: quien escribe la baja no siempre es la
        # ficha del caso (el contacto de una empresa, por ejemplo).
        self._za_seguro('cerrar el caso de quien pidió que no lo contacten', lambda: self.env[
            'dcasa.za.caso']._cerrar_las_de(self.sudo().partner_id, 'no_le_interesa',
                                            self.env._('Pidió que no lo contacten.'), conversaciones=self.sudo()))

    @api.model
    def _dcasa_motivo_para_no_escribir(self, partner, motivo, ajustes=None, ahora=None, origen=None):
        if partner and motivo == MOTIVO_ZONA and self.env['dcasa.za.ajustes'].obtener().sin_esperas() \
                and self._za_caso_del_cliente(partner):
            # «Escribir sin esperas ni topes de insistencia»: lo que escribe una PERSONA a un cliente de la Zona no
            # espera los «días sin volver a escribirle primero» de los Ajustes de Juan (0 = sin espera); un agente de
            # IA sí. «No contactar», el celular y lo demás se siguen mirando abajo igual.
            ajustes = ajustes_con(ajustes or self.env['dcasa.juan.ajustes'].obtener(), {'qr_dias_sin_repetir': 0})
        freno = super()._dcasa_motivo_para_no_escribir(partner, motivo, ajustes, ahora, origen)
        if freno or not partner:
            return freno
        # «No contactar» vale si lo tiene CUALQUIERA de las fichas: la del caso, su empresa y la de quien escribió por
        # el WhatsApp oficial de donde viene.
        fichas = origen.sudo().partner_id if origen else self.env['res.partner']
        caso = self._za_caso_del_cliente(partner)
        if caso:
            fichas |= caso._fichas_del_cliente()
        baja = fichas.filtered('dcasa_no_contactar')[:1]
        return self.env._('%s pidió que no le escribamos.', baja.display_name) if baja else ''

    # --- el primer mensaje por el QR -------------------------------------------------------------------

    @api.model
    def _dcasa_iniciar_en_qr(self, partner, texto, motivo, origen=None, adjuntos=None, resumen=None, tomar_de=None,
                             base_legal=None):
        caso = self._za_caso_del_cliente(partner)
        usuario = self.env.user
        de_la_zona = es_persona(usuario) or es_gerencia(usuario) or es_agente(usuario)
        if caso and motivo not in (MOTIVO_ZONA, 'factura') and not (motivo == 'seguir_qr' and de_la_zona):
            # El asistente de WhatsApp («manual») y Sofía («seguir_qr») no le escriben a un cliente de la Zona: es de la
            # Zona. La propuesta de Sofía que aprueba la persona de la Zona (su cola «ataque») sí sale, con sus frenos.
            # Se dice ANTES de tocar nada (ni conversación ni asiento del libro a medias).
            raise UserError(self.env._(
                '%s es cliente de la Zona de Ataque: se le escribe desde CRM › Zona de Ataque, no desde aquí.',
                partner.sudo().display_name))
        if caso and motivo == 'factura':
            return self._za_factura_por_el_qr(caso, partner, texto, origen, adjuntos, resumen, tomar_de, base_legal)
        if not caso:
            return super()._dcasa_iniciar_en_qr(partner, texto, motivo, origen=origen, adjuntos=adjuntos,
                                                resumen=resumen, tomar_de=tomar_de, base_legal=base_legal)
        za = self.env['dcasa.za.ajustes'].obtener()
        if za.pausada:
            raise UserError(self.env._('La Zona de Ataque está pausada (botón rojo): nada se envía hasta que Gerencia '
                                       'la reanude.'))
        if caso._volvio_por_el_oficial():
            raise UserError(self.env._(
                'El cliente volvió a escribir por el WhatsApp oficial: lo atiende Juan o la vendedora. La Zona no '
                'escribe hasta que se cierre la ventana de 24 horas.'))
        texto = self._za_revisar_texto(caso, texto, usuario=self.env.user, con_qr=False)
        zona = self.with_context(**{CLAVE_PERMISO: PERMISO_DE_LA_ZONA})
        resultado = super(DcasaConversacion, zona)._dcasa_iniciar_en_qr(
            partner, texto, motivo, origen=origen or caso.conversacion_oficial_id.sudo() or None, adjuntos=adjuntos,
            resumen=resumen, tomar_de=tomar_de, base_legal=base_legal)
        programado = resultado.get('programado_para')
        if self._za_el_primero_no_salio(resultado):
            # Un «fallido» (el tope de personas nuevas del puente, un número sin WhatsApp…) NO cuenta como que ya se le
            # escribió: el caso sigue «Nuevo» y se puede intentar otra vez (pedido de la dueña, 2026-12-10).
            self.env['dcasa.za.evento']._anotar(
                caso, 'nota', self._za_canal_de(self.env.user),
                self.env._('El primer mensaje por el QR no salió (%s). No cuenta como intento: se puede volver a '
                           'escribir.', self._za_por_que_no_salio(resultado)),
                self.env.user, datos={'conversacion_id': resultado.get('conversacion_id')})
            return resultado
        caso._subir_a('contactado', canal=self._za_canal_de(self.env.user), usuario=self.env.user)
        self.env['dcasa.za.evento']._anotar(
            caso, 'primer_mensaje', self._za_canal_de(self.env.user),
            self.env._('Primer mensaje por el QR%s.', self.env._(' (sale más tarde)') if programado else ''),
            self.env.user, datos={'conversacion_id': resultado.get('conversacion_id'), 'programado': programado})
        self.env['dcasa.za.ruta']._anotar(
            partner.sudo(), 'zona_escribio', H.de_iso(programado) if programado else None, caso, self.env.user)
        return resultado

    @api.model
    def _za_el_primero_no_salio(self, resultado):
        """¿El mensaje que se acaba de mandar quedó «fallido»? Uno que sigue «por enviar» (el puente tardó, se
        reintenta solo) o «programado» sí cuenta: va a salir."""
        if resultado.get('enviado') or resultado.get('programado_para'):
            return False
        ultimo = self._za_ultimo_saliente(resultado.get('conversacion_id'))
        return bool(ultimo) and ultimo.estado_envio == 'fallido'

    @api.model
    def _za_por_que_no_salio(self, resultado):
        ultimo = self._za_ultimo_saliente(resultado.get('conversacion_id'))
        return ((ultimo.error_envio or '') if ultimo else '') or self.env._('sin motivo')

    @api.model
    def _za_ultimo_saliente(self, chat_id):
        if not isinstance(chat_id, int):
            return self.env['dcasa.mensaje']
        return self.env['dcasa.mensaje'].sudo().search([
            ('conversacion_id', '=', chat_id), ('tipo', '=', 'mensaje'), ('direccion', '=', 'saliente')],
            order='id desc', limit=1)

    def _za_factura_por_el_qr(self, caso, partner, texto, origen, adjuntos, resumen, tomar_de, base_legal):
        """La factura de un cliente de la Zona por el QR (es la puerta de siempre: el asistente de WhatsApp de la
        factura): solo la persona de la Zona, un agente, Gerencia o la vendedora de la ENTREGA de ese cliente; con el
        botón rojo; el texto pasa por la guardia de salida (no es texto libre sin revisar) y el mismo envío repetido no
        sale dos veces. El chat es el de la Zona (escondido y en solo lectura para las vendedoras), así que sale con el
        permiso de la Zona y queda anotado."""
        usuario = self.env.user
        if not (es_gerencia(usuario) or es_persona(usuario) or es_agente(usuario) or caso.sudo().entrega_id == usuario):
            raise AccessError(self.env._(
                'Este cliente es de la Zona de Ataque: su factura la manda la persona de la Zona o la vendedora de su '
                'entrega.'))
        if self.env['dcasa.za.ajustes'].obtener().pausada:
            raise UserError(self.env._('La Zona de Ataque está pausada (botón rojo): nada se envía hasta que Gerencia '
                                       'la reanude.'))
        chat = caso.sudo().conversacion_id
        repetido = self.env['dcasa.za.caso']._za_ya_salio(chat, (texto or '').strip(), usuario) if chat else None
        if repetido:
            return {'mensaje': repetido._como_dict(), 'enviado': repetido.estado_envio == 'enviado',
                    'programado': repetido.estado_envio == 'programado', 'conversacion_id': chat.id,
                    'programado_para': H.a_iso(repetido.programado_para) if repetido.programado_para else None,
                    'ya_estaba': True}
        # (la factura sigue su camino aunque el cliente haya vuelto por el oficial, como en la puerta de siempre)
        texto = self._za_revisar_texto(caso, texto, usuario=usuario, con_qr=False, volvio=False)
        zona = self.sudo().with_context(**{CLAVE_PERMISO: PERMISO_DE_LA_ZONA})
        resultado = super(DcasaConversacion, zona)._dcasa_iniciar_en_qr(
            partner, texto, 'factura', origen=origen, adjuntos=adjuntos, resumen=resumen, tomar_de=tomar_de,
            base_legal=base_legal)
        self.env['dcasa.za.evento']._anotar(
            caso, 'nota', self._za_canal_de(usuario), self.env._('%s mandó una factura por el QR.', usuario.name),
            usuario)
        return resultado

    @api.model
    def _dcasa_cuando_sale(self, ajustes=None, ahora=None):
        """Para la Zona (``CLAVE_PERMISO``): el tope de personas nuevas es el ajuste de la Zona (vacío = sin tope), los
        minutos entre un mensaje y otro también y el horario laboral es opcional. Para todo lo demás, como siempre."""
        if self.env.context.get(CLAVE_PERMISO) is not PERMISO_DE_LA_ZONA:
            return super()._dcasa_cuando_sale(ajustes, ahora)
        ajustes = ajustes or self.env['dcasa.juan.ajustes'].obtener()
        za = self.env['dcasa.za.ajustes'].obtener()
        valores = {'qr_primeros_por_dia': za.primeros_por_dia or SIN_TOPE,
                   'qr_minutos_entre_primeros': za.minutos_entre_primeros}
        if not za.primeros_solo_horario:
            # A cualquier hora, todos los días (domingos y feriados incluidos): un horario de 0:00 a 23:59.
            valores.update({'horario_inicio': 0.0, 'horario_fin': 23.99, 'horario_fin_domingo': 0.0,
                            **{campo: True for campo in ('dia_domingo', 'dia_lunes', 'dia_martes', 'dia_miercoles',
                                                         'dia_jueves', 'dia_viernes', 'dia_sabado')}})
        propio = ajustes_con(ajustes, valores)
        cuando = super()._dcasa_cuando_sale(propio, ahora)
        pedido = self.env.context.get(CLAVE_PROGRAMAR)
        if isinstance(pedido, ProgramadoPor) and (cuando is None or pedido.cuando > cuando):
            return pedido.cuando
        return cuando

    def _dcasa_por_que_ya_no_sale(self, asiento):
        """Un primer mensaje programado de la Zona no sale si la Zona se pausó o el caso ya se cerró."""
        if asiento.motivo in (MOTIVO_ZONA, 'seguir_qr'):
            if self.env['dcasa.za.ajustes'].obtener().pausada and self._za_hay_caso_de_la_zona():
                return self.env._('la Zona de Ataque está pausada')
            if asiento.motivo == MOTIVO_ZONA and not self._za_caso_del_cliente(asiento.partner_id):
                return self.env._('el caso de la Zona ya se cerró')
        return super()._dcasa_por_que_ya_no_sale(asiento)

    def _za_hay_caso_de_la_zona(self):
        return bool(self.sudo().dcasa_za_caso_id) or bool(self._za_caso_del_cliente(self.sudo().partner_id))

    def _za_por_que_ya_no_sale(self, mensaje, reintento=False):
        """Por qué un mensaje de un chat del QR de la Zona ya NO debe salir (``''`` si sí): lo programado a su hora y lo
        «por enviar» en cada reintento vuelven a pasar los mismos frenos que el envío (el botón rojo, el caso cerrado,
        «No contactar» en cualquier ficha, alguien del equipo, el cliente que volvió por el oficial sin contestar por
        el QR). En un reintento, lo que no es texto libre de la Zona (su factura, por ejemplo) todavía sale aunque el
        caso ya esté cerrado."""
        conv = self.sudo()
        caso = conv.dcasa_za_caso_id
        if not caso or caso.conversacion_id != conv:
            return ''
        if not caso.abierto:
            if reintento and not mensaje.sudo().dcasa_za_libre:
                return ''
            return self.env._('el caso de la Zona ya se cerró')
        return caso._motivo_de_freno(con_qr=False).rstrip('.')

    def _despachar_programado(self, mensaje):
        """Lo que la Zona dejó programado vuelve a pasar los frenos a su hora (el botón rojo, el caso, «No contactar»,
        el equipo, «volvió por el oficial»); si ya no debe salir, queda como nota interna y se le avisa a quien lo
        programó."""
        motivo = self._za_por_que_ya_no_sale(mensaje)
        if motivo:
            self._programado_ya_no_sale(mensaje, motivo)
            return self.env['dcasa.mensaje']
        libre = mensaje.sudo().dcasa_za_libre
        nuevo = super()._despachar_programado(mensaje)
        if libre and nuevo:   # el programado se reemplaza por uno nuevo: sigue siendo texto libre de la Zona
            nuevo._za_marcar_libre()
        return nuevo

    def _ritmo_por_que_ya_no_sale(self, mensaje):
        """Lo que esperaba en la fila del ritmo del QR vuelve a pasar los frenos de la Zona al salir (el botón rojo, el
        caso, «No contactar», el equipo, «volvió por el oficial»), como un reintento: la cotización, el pago o la
        factura de un caso que ya se cerró (se vendió) igual salen."""
        return self._za_por_que_ya_no_sale(mensaje, reintento=True) or super()._ritmo_por_que_ya_no_sale(mensaje)

    def _za_sin_respuesta(self):
        """``(cuántos textos libres de la Zona van sin respuesta, cuántos son de una persona o un agente, cuándo fue
        el último de esos)`` en este chat del QR: lo que ya se le mandó (o está por salir) desde que el cliente
        escribió por última vez o desde el último material de cierre (cotización, foto, pago, factura: son la
        respuesta a un paso del cliente y empiezan la cuenta de nuevo). Cuenta lo de Juan también."""
        self.ensure_one()
        chat = self.sudo()
        Mensaje = self.env['dcasa.mensaje'].sudo()
        base = [('conversacion_id', '=', chat.id), ('tipo', '=', 'mensaje'), ('direccion', '=', 'saliente'),
                ('estado_envio', 'in', ('enviado', 'por_enviar', 'programado'))]
        material = Mensaje.search(base + [('autor', '=', 'vendedora'), ('dcasa_za_libre', '=', False)],
                                  order='ts desc, id desc', limit=1)
        desde = max((momento for momento in (chat.ultimo_mensaje_cliente, material.ts) if momento), default=None)
        dominio = base + ['|', ('autor', '=', 'bot'), '&', ('autor', '=', 'vendedora'), ('dcasa_za_libre', '=', True)]
        if desde:
            dominio.append(('ts', '>', desde))
        mensajes = Mensaje.search(dominio, order='ts, id')
        humanos = mensajes.filtered(lambda m: m.autor == 'vendedora')
        return len(mensajes), len(humanos), humanos[-1:].ts if humanos else None

    # ------------------------------------------------------------------
    # La guardia de salida y los frenos de escribir
    # ------------------------------------------------------------------

    @api.model
    def _za_autor_de(self, usuario):
        """Quién escribe, para la guardia de salida: «agente» (estricta: nunca dice que es una persona) siempre que
        escriba un agente de IA, por el MCP o con su usuario; «persona» (puede presentarse con su nombre) si no."""
        por_el_mcp = isinstance(self.env.context.get(CLAVE_ACCION_DE_BRIAN), models.BaseModel) \
            or self.env.context.get('brian_canal') == 'mcp'
        if por_el_mcp or self.env['dcasa.za.caso']._za_es_agente_de_ia(usuario) \
                or (es_agente(usuario) and not es_persona(usuario) and not es_gerencia(usuario)):
            return 'agente'
        return 'persona'

    @api.model
    def _za_pedir_a_la_guardia(self, caso, texto, usuario, canal=Q.CANAL_QR):
        """La respuesta de la guardia de salida de Juan (``dcasa.juan.cliente.revisar_texto``) para este texto, o
        ``None`` si no hay guardia. Le dice quién escribe (``autor``) y la llave ``zona`` del contrato C1 (deja pasar
        un descuento dicho con su porcentaje y dentro del tope que puso Gerencia; sin tope, ninguno)."""
        revisar = getattr(self.env['dcasa.juan.cliente'], 'revisar_texto', None)
        if not revisar:
            return None
        ok_precios = caso._precios_permitidos_en(texto) if caso else []
        # (el primer mensaje todavía no tiene chat: la llave sale igual, sin número de seguimiento)
        zona = (caso.conversacion_id.sudo() or self.env['dcasa.conversacion'])._za_llave_zona(caso) if caso else None
        extras = {}
        if caso and caso._hay_pocas_en_su_pedido(texto):
            extras['disponibilidad_ok'] = ['pocas']   # «quedan pocas» con lo que dice el inventario real
        return revisar(texto, canal, precios_ok=ok_precios, autor=self._za_autor_de(usuario), zona=zona, **extras)

    @api.model
    def _za_texto_limpio(self, caso, texto, usuario):
        """Lo que la guardia dejaría salir de este texto, sin escribir nada en el libro (``''`` si no se puede revisar
        o no deja salir nada): para reconocer un envío repetido por lo que quedó guardado."""
        try:
            respuesta = self._za_pedir_a_la_guardia(caso, (texto or '').strip(), usuario)
        except Exception:   # noqa: BLE001 — sin guardia no hay comparación, y el envío ya se frenará por su lado
            return ''
        if isinstance(respuesta, dict) and respuesta.get('ok'):
            return (respuesta.get('texto') or '').strip()
        return ''

    @api.model
    def _za_revisar_texto(self, caso, texto, canal=Q.CANAL_QR, usuario=None, con_qr=True, volvio=True):
        """Todo lo que lee el cliente de la Zona pasa por aquí (el texto libre, el material de cierre, la factura, el
        primer mensaje): primero los frenos del caso (el botón rojo, «No contactar» en cualquier ficha, el equipo, el
        cliente que volvió por el oficial, el WhatsApp de seguimiento apagado o desconectado), después los marcadores
        sin completar (``[CONFIRMAR…]``) y por último la guardia de salida de Juan: sin precios sin «+ ITBMS», sin
        cifras inventadas, sin promesas, sin «remate». FALLA CERRADO: si no se puede revisar, no sale.
        Devuelve el texto ya limpio; lo que se quitó queda en el libro."""
        texto = (texto or '').strip()
        usuario = usuario or self.env.user
        if caso:
            freno = caso._motivo_de_freno(con_qr=con_qr, volvio=volvio)
            if freno:
                raise UserError(freno)
        faltan = R.marcadores_sin_completar(texto)
        if faltan:
            raise UserError(self.env._('Falta completar: %s. Escríbelo en el mensaje antes de enviarlo.',
                                       ', '.join(faltan)))
        if not getattr(self.env['dcasa.juan.cliente'], 'revisar_texto', None):
            self.env['dcasa.za.evento']._anotar(caso, 'bloqueo', self._za_canal_de(usuario), self.env._(
                'No salió: todavía no hay guardia de salida.'), usuario)
            raise UserError(self.env._('No se pudo revisar el mensaje (la guardia de salida no está disponible): no se '
                                       'envía. Inténtalo más tarde.'))
        respuesta = self._za_pedir_a_la_guardia(caso, texto, usuario, canal)
        if not isinstance(respuesta, dict) or not respuesta.get('ok') or not (respuesta.get('texto') or '').strip():
            causa = (respuesta or {}).get('causa') if isinstance(respuesta, dict) else None
            self.env['dcasa.za.evento']._anotar(caso, 'bloqueo', self._za_canal_de(self.env.user), self.env._(
                'La guardia de salida no dejó enviar (%s).', causa or 'sin respuesta'), self.env.user)
            raise UserError(self.env._('La guardia de salida no dejó enviar el mensaje (%s). No se envió nada.',
                                       causa or self.env._('no se pudo revisar')))
        if respuesta.get('quitado'):
            self.env['dcasa.za.evento']._anotar(
                caso, 'nota', self._za_canal_de(self.env.user),
                self.env._('La guardia de salida quitó algo del mensaje.'), self.env.user,
                datos={'quitado': respuesta['quitado'], 'avisos': respuesta.get('avisos')})
            # Quien envía lo tiene que saber en la pantalla, no solo en el libro: ``_za_enviar`` pasa una lista en el
            # contexto y la devuelve como ``aviso_guardia``.
            pendientes = self.env.context.get(CLAVE_AVISOS_GUARDIA)
            if isinstance(pendientes, list):
                pendientes.append(self._za_aviso_de_la_guardia(respuesta.get('avisos')))
        return respuesta['texto'].strip()

    @api.model
    def _za_aviso_de_la_guardia(self, avisos):
        """En palabras sencillas, para la persona que envió: la guardia le quitó algo a su mensaje (y por qué, si la
        guardia lo dijo)."""
        motivos = [a.strip() for a in (avisos if isinstance(avisos, list) else []) if isinstance(a, str) and a.strip()]
        if motivos:
            return self.env._('Ojo: la guardia de salida quitó una parte de tu mensaje antes de enviarlo (%s). Revisa '
                              'en el chat lo que le llegó al cliente.', '; '.join(motivos[:3]))
        return self.env._('Ojo: la guardia de salida quitó una parte de tu mensaje antes de enviarlo. Revisa en el '
                          'chat lo que le llegó al cliente.')

    def _za_exigir_via_de_la_zona(self, usuario):
        """Quien no es Gerencia no escribe por la puerta de siempre en un chat de la Zona: la vendedora ya no lo tiene
        (solo
        lectura), la persona y el agente escriben desde la Zona (con sus frenos) y nunca por el WhatsApp oficial."""
        self.ensure_one()
        conv = self.sudo()
        caso = conv.dcasa_za_caso_id
        if not caso or not caso.abierto or self.env.su or self.env.context.get(CLAVE_PERMISO) is PERMISO_DE_LA_ZONA \
                or es_gerencia(usuario):
            return
        if es_persona(usuario) or es_agente(usuario):
            if conv == caso.conversacion_oficial_id:
                raise AccessError(self.env._(
                    'La Zona de Ataque no escribe en el WhatsApp oficial: ese chat es de Juan y de las vendedoras. '
                    'Escríbele por el QR desde la Zona de Ataque.'))
            raise AccessError(self.env._(
                'Los chats de la Zona se escriben desde la pantalla de la Zona de Ataque, donde están los frenos '
                '(botón rojo, guardia de salida, candado de turno).'))
        if conv == caso.conversacion_oficial_id and not conv.dcasa_za_corte:
            return   # el cliente pidió una persona por el oficial y el chat pasó a ventas: la vendedora contesta
        raise AccessError(self.env._('Este chat quedó en solo lectura.'))

    @api.model
    def _para_panel(self, conversacion_id, escritura=False):
        if escritura and isinstance(conversacion_id, int) and not isinstance(conversacion_id, bool):
            conv = self.browse(conversacion_id).exists()   # con el entorno de quien llama (el sudo se mira ahí)
            if conv:
                conv._za_exigir_via_de_la_zona(self.env.user)
        return super()._para_panel(conversacion_id, escritura)

    def _crear_mensaje_de_odoo(self, texto, adjuntos=None, usuario=None, programado_para=None, cita=None):
        self._za_exigir_via_de_la_zona(usuario or self.env.user)
        mensaje = super()._crear_mensaje_de_odoo(texto, adjuntos, usuario=usuario, programado_para=programado_para,
                                                 cita=cita)
        if programado_para:
            caso = self._za_chat_qr()
            if caso:
                usuario = usuario or self.env.user
                self.env['dcasa.za.evento']._anotar(
                    caso, 'programado', self._za_canal_de(usuario), self.env._('Mensaje programado para el %s.',
                                                                              programado_para), usuario,
                    datos={'mensaje_id': mensaje.id})
        return mensaje

    # ------------------------------------------------------------------
    # Lo que ve la vendedora que tenía al cliente: el chat congelado
    # ------------------------------------------------------------------

    def _za_congelada_para(self, usuario):
        """¿Este chat está CONGELADO para ``usuario``? Sí si es de una vendedora de ventas (ni persona ni agente ni
        Gerencia ni la vendedora de la entrega) y lo último que pasó en él lo escondió la Zona."""
        self.ensure_one()
        conv = self.sudo()
        if not conv.dcasa_za_hay_ocultos or es_gerencia(usuario) or es_persona(usuario) or es_agente(usuario):
            return False
        if conv.dcasa_za_caso_id.entrega_id == usuario:
            return False
        Mensaje = self.env['dcasa.mensaje']
        ultimo = Mensaje.sudo().search([('conversacion_id', '=', conv.id), ('tipo', '=', 'mensaje')],
                                       order='id desc', limit=1)
        return bool(ultimo) and bool(ultimo.dcasa_za_oculto)

    def _resumen_panel(self, sin_leer=None):
        resumen = super()._resumen_panel(sin_leer)
        if self.sudo().dcasa_za_hay_ocultos and self._za_congelada_para(self.env.user):
            visible = self.env['dcasa.mensaje'].search([('conversacion_id', '=', self.id), ('tipo', '=', 'mensaje')],
                                                       order='id desc', limit=1)
            resumen.update({
                'estado': 'cerrada', 'estado_nombre': dict(self._fields['estado'].selection).get('cerrada'),
                'bot_atiende': False, 'necesita_atencion': False, 'esperando_desde': None, 'sin_leer': 0,
                'pausada_hasta': None, 'por_enviar': 0, 'nota_para_el_bot': None, 'congelada': True,
                'ultimo_mensaje': {'texto': (visible.texto or '')[:140] if visible else '',
                                   'autor': visible.autor if visible else None},
                'ultima_actividad': H.a_iso(visible.ts) if visible else None})
        return resumen

    @api.model
    def _dominio_esperan_respuesta(self):
        """«Sin leer» no cuenta lo de la Zona para quien no es de la Zona (ni Gerencia): su chat congelado no
        espera nada."""
        dominio = super()._dominio_esperan_respuesta()
        usuario = self.env.user
        if es_gerencia(usuario) or es_persona(usuario) or es_agente(usuario):
            return dominio
        congeladas = self.sudo().search([('dcasa_za_hay_ocultos', '=', True)]).ids
        return dominio + [('id', 'not in', congeladas)] if congeladas else dominio

    # ------------------------------------------------------------------
    # Avisos y traspasos a una persona: a la Zona, nunca a la vendedora
    # ------------------------------------------------------------------

    def _avisar_por_telegram(self, texto, usuarios=None, acciones=False, botones=None):
        """Los avisos de un chat de la Zona (el del QR o el oficial de donde venía) van a la persona de la Zona; si no
        hay,
        a Gerencia. Nunca a la vendedora que tenía al cliente. Salvo cuando el cliente pidió una persona por el WhatsApp
        oficial y el chat pasó a ventas (``CLAVE_PASE_A_VENTAS``): ese aviso es para la vendedora de turno."""
        if len(self) == 1 and not self.env.context.get(CLAVE_PASE_A_VENTAS) and self.sudo().dcasa_za_caso_id \
                and self._za_caso_abierto():
            permitidas = self.env['res.users']._za_personas() | self.env['res.users']._za_agentes() \
                | self.env['dcasa.reparto']._gerencia_que_recibe_avisos()
            elegidas = (usuarios & permitidas) if usuarios else self.env['res.users']
            elegidas = elegidas or self.env['res.users']._za_personas() \
                or self.env['dcasa.reparto']._gerencia_que_recibe_avisos()
            if not elegidas:
                return 0
            return super()._avisar_por_telegram(texto, usuarios=elegidas, acciones=False, botones=None)
        return super()._avisar_por_telegram(texto, usuarios=usuarios, acciones=acciones, botones=botones)

    def _za_pasar_oficial_a_ventas(self, caso, motivo, urgencia):
        """El cliente de la Zona pidió una persona por el WhatsApp OFICIAL: pasa a la vendedora de turno como cualquier
        otro chat (2026-12-17).

        Antes solo se avisaba a la persona de la Zona y el chat seguía congelado para ventas; con la Zona parada (QR
        caído) nadie lo atendía y Juan repetía «ya avisé» (11751, 520, 12128 esperó 4 días, 13244). Ese chat es de Juan
        y de las vendedoras: se descongela (lo que llegó después del corte vuelve a la vista de ventas), sigue el
        reparto de siempre y la persona de la Zona se entera. El caso sigue abierto: su atribución no cambia."""
        self.ensure_one()
        conv = self.sudo()
        ocultos = self.env['dcasa.mensaje'].sudo().search([('conversacion_id', '=', conv.id),
                                                           ('dcasa_za_oculto', '=', True)])
        ocultos.write({'dcasa_za_oculto': False})
        conv.write({'dcasa_za_corte': False, 'dcasa_za_hay_ocultos': False})
        self.env['dcasa.za.evento']._anotar(
            caso, 'traspaso', 'juan',
            self.env._('Pidió una persona por el WhatsApp oficial; pasó a ventas: %s', (motivo or '—')[:200]),
            None, datos={'oficial': True, 'a_ventas': True})
        resultado = super(DcasaConversacion, self.with_context(**{CLAVE_PASE_A_VENTAS: True}))._pasar_a_vendedora(
            motivo, urgencia)
        persona = caso.persona_id if caso.persona_id.active else self.env['res.users']._za_personas()[:1]
        if persona:
            cliente = conv.partner_id.display_name or conv.id_externo
            self._avisar_por_telegram(self.env._(
                'ℹ️ %(c)s (caso de la Zona) pidió una persona por el WhatsApp oficial y pasó a la vendedora de turno. '
                'No hace falta que le escribas por ahí.', c=cliente), usuarios=persona)
        return resultado

    def _pasar_a_vendedora(self, motivo, urgencia='normal'):
        """«Hace falta una persona» en un chat de la Zona: la avisada es la persona de la Zona, no la vendedora.

        * En el chat del QR: Juan calla, queda «Espera a una persona» y le toca a la persona del caso.
        * En el WhatsApp oficial (el cliente volvió por ahí): Juan oficial sigue contestando como hoy; la Zona NO
        escribe
          ahí, así que solo se le avisa a la persona (por Telegram y con una tarea) para que lo llame o espere a que se
          cierre la ventana. Sin reparto a vendedoras."""
        caso = self._za_caso_abierto() if self.sudo().dcasa_za_caso_id else None
        if not caso:
            return super()._pasar_a_vendedora(motivo, urgencia)
        self.ensure_one()
        conv = self.sudo()
        if conv != caso.conversacion_id:
            return self._za_pasar_oficial_a_ventas(caso, motivo, urgencia)
        ajustes = self.env['dcasa.juan.ajustes'].obtener()
        ahora = fields.Datetime.now()
        dentro = H.dentro_de_horario(ahora, ajustes.horario())
        persona = caso.persona_id if caso.persona_id.active else self.env['res.users']._za_personas()[:1]
        urgente = urgencia == 'alta'
        if conv == caso.conversacion_id:
            self._poner_en_humano(usuario=persona or None)
            caso.sudo().write({'espera_persona': True, 'espera_persona_nota': (motivo or '')[:200] or False,
                               'espera_persona_a_id': persona.id or False})
            self.env['dcasa.za.evento']._anotar(caso, 'traspaso', 'juan', (motivo or '')[:200], None,
                                                datos={'a': persona.id or False})
        else:
            self.env['dcasa.za.evento']._anotar(
                caso, 'traspaso', 'juan',
                self.env._('Pidió una persona por el WhatsApp oficial: %s', (motivo or '—')[:200]),
                None, datos={'oficial': True})
        cliente = self.partner_id.sudo().display_name or self.id_externo
        por_el_qr = conv == caso.conversacion_id
        resumen = self.env._('%(u)sAtender a %(c)s · %(canal)s', u='URGENTE: ' if urgente else '', c=cliente,
                             canal=self.env._('WhatsApp de seguimiento') if por_el_qr
                             else self.env._('WhatsApp oficial'))
        if persona:
            conv.with_context(mail_activity_quick_update=True).activity_schedule(
                'mail.mail_activity_data_todo', summary=resumen[:200], note=(motivo or '')[:1000] or False,
                user_id=persona.id)
        donde = self.env._('Ábrelo en CRM › Zona de Ataque.') if por_el_qr else self.env._(
            'Lo pidió por el WhatsApp oficial y la Zona no escribe ahí: llámalo, o espera a que se cierre la ventana '
            'de 24 horas para escribirle por el QR.')
        self._avisar_por_telegram(
            f"{'🔴 URGENTE: ' if urgente else '🙋 '}{cliente} pidió una persona.\n{(motivo or '')[:300]}\n{donde}",
            usuarios=persona or None)
        conv._aviso(self.env._('El asistente pasó la conversación a una persona de la Zona. Motivo: %s',
                               (motivo or '—')[:300]))
        self._notificar_panel('estado')
        cuando = H.cuando_atienden(ahora, ajustes.horario())
        if not por_el_qr:
            # El cliente volvió por el WhatsApp oficial: la Zona no escribe ahí, así que la persona le escribe por el
            # otro número o lo llama.
            texto = self.env._('Listo, ya avisé a una persona para que te atienda. Te escribe o te llama en cuanto '
                               'pueda.')
        elif not dentro:
            texto = self.env._('Listo, ya avisé a una persona para que te atienda. Te escribe %s.', cuando.rstrip('.'))
        else:
            texto = self.env._('Listo, ya avisé a una persona para que te atienda por aquí. Te escribe en cuanto '
                               'pueda.')
        return {'texto_para_el_cliente': texto, 'dentro_de_horario': dentro, 'urgente': urgente}
