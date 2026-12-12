"""Lo que se le pregunta a la persona cuando un agente de IA espera su permiso (Permitir / Rechazar), en español
sencillo y con el NOMBRE del cliente (no «Caso id: 972»).

Cada herramienta de la Zona entrega su RESUMEN PROPIO (``_resumir_<herramienta>``, el punto de extensión de
``brian.politica``): una frase de lo que se haría y lo que pasa si se permite. Cuando quien lo pide es un agente, se
arma una sola pregunta, en una sola voz (la del agente)::

    🤖 El agente «Hark Zona» te pide permiso para descartar a Tomás Arosemena de la cola (motivo: otro). Si lo
    permites, se cierra su caso, se cancela lo que estaba programado, se anulan sus cotizaciones abiertas sin pagar y
    Juan deja de seguirlo. Te lo pregunto porque el agente acaba de leer mensajes de clientes y, después de eso, nada
    se hace sin tu visto bueno.

con los mismos botones Permitir / Rechazar (Telegram manda este texto tal cual: ``notificar_confirmacion_de_agente``).
Las demás herramientas de Brian siguen con el texto genérico (``brian.politica.armar_pregunta``).

También aquí, ``exige_persona``: descartar a un cliente (o darlo por perdido con ``registrar_resultado``) lo decide
SIEMPRE una persona cuando lo pide un agente, no solo si acaba de leer mensajes de clientes.
"""
from datetime import timedelta

from odoo import api, fields, models
from odoo.addons.dcasa_brian.models.politica import PREGUNTA_DE_AGENTE

from . import reglas as R
from .mcp_za import nombre_sin_celular

CONSECUENCIA_DE_DESCARTAR = ('Si lo permites, se cierra su caso, se cancela lo que estaba programado, se anulan sus '
                             'cotizaciones abiertas sin pagar y Juan deja de seguirlo.')
PORQUE_LEYO = 'el agente acaba de leer mensajes de clientes y, después de eso, nada se hace sin tu visto bueno.'
PORQUE_SIEMPRE = 'descartar a un cliente lo decide siempre una persona, nunca un agente.'
ETAPAS = {'contactado': 'contactado', 'respondio': 'respondió', 'cotizado': 'cotizado', 'ganada': 'ganada',
          'perdida': 'perdida'}
FORMAS_DE_PAGO = {'web': 'el enlace de su pedido en el sitio', 'tarjeta': 'pagar con tarjeta',
                  'yappy': 'pagar con Yappy', 'transferencia': 'pagar por transferencia', 'abono': 'pagar en abonos'}
MAX_CITA = 160

HERRAMIENTAS_CON_RESUMEN_PROPIO = frozenset({
    'descartar_lead', 'registrar_resultado', 'escribir_al_cliente', 'atender', 'devolver_al_asistente',
    'pasar_a_persona', 'crear_tarea_de_llamada', 'cotizar', 'quitar_linea_cotizacion_za', 'enviar_cotizacion_por_qr',
    'enviar_foto_por_qr', 'enviar_pago_por_qr', 'enviar_factura_por_qr', 'proponer_comprobante',
})


def _motivo(argumentos):
    return dict(R.MOTIVOS_DE_PERDIDA).get(argumentos.get('motivo'), argumentos.get('motivo') or 'otro').lower()


def _cita(texto):
    return ' '.join(str(texto or '').split())[:MAX_CITA]


def _por_el_qr(cliente, firma, que):
    return (f'mandarle a {cliente} {que} por el WhatsApp de seguimiento',
            f'Si lo permites, sale a nombre de {firma} y pasa por todos los frenos del QR (botón rojo, «No contactar», '
            'un solo intento, la guardia de salida).')


def _resultado(argumentos, cliente, _firma):
    if argumentos.get('etapa') == 'perdida':
        return f'dar por perdido a {cliente} (motivo: {_motivo(argumentos)})', CONSECUENCIA_DE_DESCARTAR
    partes = []
    if argumentos.get('etapa'):
        partes.append(f'pasarlo a «{ETAPAS.get(argumentos["etapa"], argumentos["etapa"])}»')
    if argumentos.get('siguiente_paso'):
        partes.append(f'dejar como siguiente paso «{_cita(argumentos["siguiente_paso"])}»')
    return (f'anotar el resultado de {cliente}: {" y ".join(partes) or "su avance"}',
            'Si lo permites, queda anotado en su caso; no se le escribe nada al cliente.')


# herramienta → (argumentos, nombre del cliente, firma) → (qué se haría, lo que pasa si se permite)
FRASES = {
    'descartar_lead': lambda a, c, f: (f'descartar a {c} de la cola (motivo: {_motivo(a)})', CONSECUENCIA_DE_DESCARTAR),
    'registrar_resultado': _resultado,
    'escribir_al_cliente': lambda a, c, f: (
        f'escribirle a {c} por el WhatsApp de seguimiento: «{_cita(a.get("texto"))}»',
        f'Si lo permites, sale a nombre de {f} y pasa por todos los frenos del QR (botón rojo, «No contactar», un '
        'solo intento, la guardia de salida).'),
    'atender': lambda a, c, f: (
        f'tomar el turno de {c}', 'Si lo permites, Juan se calla en su chat y nadie más lo toca mientras el agente lo '
                                  'tiene.'),
    'devolver_al_asistente': lambda a, c, f: (
        f'devolverle {c} a Juan',
        'Si lo permites, Juan sigue con el cliente en modo Zona y el agente suelta su turno.'),
    'pasar_a_persona': lambda a, c, f: (
        f'pasarle {c} a la persona de la Zona (nota: «{_cita(a.get("nota"))}»)',
        'Si lo permites, le llega el aviso y una tarea, y el agente deja de escribirle en ese chat.'),
    'crear_tarea_de_llamada': lambda a, c, f: (
        f'dejarle a la persona de la Zona una tarea de llamada para {c} ({_cita(a.get("cuando"))})',
        'Si lo permites, la tarea queda en su lista de actividades con el guion que escribió el agente.'),
    'cotizar': lambda a, c, f: (
        f'armar la cotización de {c} con {len(a.get("lineas") or [])} producto(s)',
        'Si lo permites, queda en borrador: el precio sale del catálogo y el descuento no pasa del tope de la Zona.'),
    'quitar_linea_cotizacion_za': lambda a, c, f: (
        f'quitar una línea de la cotización de {c}', 'Si lo permites, la línea sale de la cotización en borrador.'),
    'enviar_cotizacion_por_qr': lambda a, c, f: _por_el_qr(c, f, 'su cotización en PDF'),
    'enviar_foto_por_qr': lambda a, c, f: _por_el_qr(c, f, 'la foto de un producto'),
    'enviar_pago_por_qr': lambda a, c, f: _por_el_qr(
        c, f, f'cómo pagar ({FORMAS_DE_PAGO.get(a.get("como"), a.get("como") or "")})'),
    'enviar_factura_por_qr': lambda a, c, f: _por_el_qr(c, f, 'su factura en PDF'),
    'proponer_comprobante': lambda a, c, f: (
        f'proponer que el comprobante de {c} {"cuadra" if a.get("cuadra") is True else "no cuadra"}',
        'Si lo permites, queda como propuesta para Caja; el agente no valida ni registra ningún pago.'),
}


class BrianPoliticaZona(models.AbstractModel):
    _inherit = 'brian.politica'

    @api.private
    @api.model
    def exige_persona(self, spec, argumentos):
        """Descartar a un cliente, o darlo por perdido con ``registrar_resultado``, lo decide SIEMPRE una persona. Solo
        cuando hay algo que decidir: un caso abierto y un motivo que existe; si no, la herramienta contesta su propio
        error («ese caso ya está cerrado», «ese motivo no existe») en vez de molestar a una persona."""
        argumentos = argumentos or {}
        nombre = spec.get('nombre')
        if super().exige_persona(spec, argumentos):
            return True
        if nombre == 'descartar_lead' or (nombre == 'registrar_resultado' and argumentos.get('etapa') == 'perdida'):
            caso = self._za_caso_de_la_llamada(argumentos)
            hay_algo_que_decidir = bool(
                caso and caso.abierto and argumentos.get('motivo') in dict(R.MOTIVOS_DE_PERDIDA))
            return hay_algo_que_decidir and not self._za_descarte_claro(spec, argumentos)
        return False

    @api.private
    @api.model
    def sin_permiso_aunque_haya_leido(self, spec, argumentos):
        """Descartar con un motivo claro se hace solo, aunque el agente acabe de leer lo que el cliente escribió."""
        return super().sin_permiso_aunque_haya_leido(spec, argumentos) or self._za_descarte_claro(spec, argumentos)

    @api.private
    @api.model
    def _za_descarte_claro(self, spec, argumentos):
        """``descartar_lead`` de un agente con un motivo de ``MOTIVOS_CLAROS_PARA_DESCARTAR``, una nota (lo que dijo el
        cliente), un caso abierto y menos de ``MAX_DESCARTES_SOLOS_POR_HORA`` descartes de ese agente en la última
        hora. Solo ``descartar_lead``: ``registrar_resultado`` no tiene nota y por eso sigue pidiendo permiso."""
        argumentos = argumentos or {}
        if spec.get('nombre') != 'descartar_lead' or argumentos.get('motivo') not in R.MOTIVOS_CLAROS_PARA_DESCARTAR:
            return False
        if not str(argumentos.get('nota') or '').strip():
            return False
        caso = self._za_caso_de_la_llamada(argumentos)
        if not (caso and caso.abierto):
            return False
        hace_una_hora = fields.Datetime.now() - timedelta(hours=1)
        ya_hechos = self.env['dcasa.za.evento'].sudo().search_count([
            ('tipo', '=', 'descarte'), ('usuario_id', '=', self.env.user.id), ('cuando', '>=', hace_una_hora)])
        return ya_hechos < R.MAX_DESCARTES_SOLOS_POR_HORA

    # ------------------------------------------------------------------

    @api.private
    @api.model
    def _za_caso_de_la_llamada(self, argumentos):
        """El caso de lo que pide la herramienta (por su «caso_id» o por el comprobante), o vacío."""
        Caso = self.env['dcasa.za.caso'].sudo()
        caso_id = argumentos.get('caso_id')
        if isinstance(caso_id, int) and not isinstance(caso_id, bool):
            return Caso.browse(caso_id).exists()
        comprobante_id = argumentos.get('comprobante_id')
        if isinstance(comprobante_id, int) and not isinstance(comprobante_id, bool):
            return self.env['dcasa.za.comprobante'].sudo().browse(comprobante_id).exists().caso_id
        return Caso

    @api.private
    @api.model
    def _za_partes(self, nombre, argumentos):
        """``(qué se haría, lo que pasa si se permite)``, con el nombre del cliente."""
        caso = self._za_caso_de_la_llamada(argumentos)
        cliente = nombre_sin_celular(caso.partner_id.display_name) if caso else 'ese cliente'
        firma = caso.firma if caso else "el equipo de D'CASA"
        return FRASES[nombre](argumentos, cliente, firma)

    @api.private
    @api.model
    def _za_resumen(self, nombre, argumentos):
        """La tarjeta de una persona (el panel de Brian): las dos frases juntas, con mayúscula."""
        frase, consecuencia = self._za_partes(nombre, argumentos or {})
        return f'{frase[:1].upper()}{frase[1:]}. {consecuencia}'

    @api.private
    @api.model
    def armar_pregunta(self, spec, argumentos, resumen, por_adjuntos=False):
        """La pregunta ENTERA, en voz del agente, para las herramientas de la Zona (ver el encabezado del archivo)."""
        usuario = self.env.user
        nombre = spec.get('nombre')
        if not usuario._brian_es_agente() or nombre not in HERRAMIENTAS_CON_RESUMEN_PROPIO:
            return super().armar_pregunta(spec, argumentos, resumen, por_adjuntos)
        frase, consecuencia = self._za_partes(nombre, argumentos or {})
        leyo = bool((self.env.context.get('brian_turno_estado') or {}).get('texto_externo'))
        porque = PORQUE_SIEMPRE if self.exige_persona(spec, argumentos) and not leyo else PORQUE_LEYO
        return (f'{PREGUNTA_DE_AGENTE}{usuario.name}» te pide permiso para {frase}. {consecuencia} '
                f'Te lo pregunto porque {porque}')

    # --- Una tarjeta por herramienta (``brian.politica.resumir`` busca ``_resumir_<nombre>``) -----------------------

    @api.private
    @api.model
    def _resumir_descartar_lead(self, argumentos):
        return self._za_resumen('descartar_lead', argumentos)

    @api.private
    @api.model
    def _resumir_registrar_resultado(self, argumentos):
        return self._za_resumen('registrar_resultado', argumentos)

    @api.private
    @api.model
    def _resumir_escribir_al_cliente(self, argumentos):
        return self._za_resumen('escribir_al_cliente', argumentos)

    @api.private
    @api.model
    def _resumir_atender(self, argumentos):
        return self._za_resumen('atender', argumentos)

    @api.private
    @api.model
    def _resumir_devolver_al_asistente(self, argumentos):
        return self._za_resumen('devolver_al_asistente', argumentos)

    @api.private
    @api.model
    def _resumir_pasar_a_persona(self, argumentos):
        return self._za_resumen('pasar_a_persona', argumentos)

    @api.private
    @api.model
    def _resumir_crear_tarea_de_llamada(self, argumentos):
        return self._za_resumen('crear_tarea_de_llamada', argumentos)

    @api.private
    @api.model
    def _resumir_cotizar(self, argumentos):
        return self._za_resumen('cotizar', argumentos)

    @api.private
    @api.model
    def _resumir_quitar_linea_cotizacion_za(self, argumentos):
        return self._za_resumen('quitar_linea_cotizacion_za', argumentos)

    @api.private
    @api.model
    def _resumir_enviar_cotizacion_por_qr(self, argumentos):
        return self._za_resumen('enviar_cotizacion_por_qr', argumentos)

    @api.private
    @api.model
    def _resumir_enviar_foto_por_qr(self, argumentos):
        return self._za_resumen('enviar_foto_por_qr', argumentos)

    @api.private
    @api.model
    def _resumir_enviar_pago_por_qr(self, argumentos):
        return self._za_resumen('enviar_pago_por_qr', argumentos)

    @api.private
    @api.model
    def _resumir_enviar_factura_por_qr(self, argumentos):
        return self._za_resumen('enviar_factura_por_qr', argumentos)

    @api.private
    @api.model
    def _resumir_proponer_comprobante(self, argumentos):
        return self._za_resumen('proponer_comprobante', argumentos)
