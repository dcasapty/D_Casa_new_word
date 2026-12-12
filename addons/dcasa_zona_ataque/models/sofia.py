"""Sofía y la Zona de Ataque (docs/ZONA_DE_ATAQUE.md, «Sofía» y «La regla de oro»).

En cada revisión Sofía recorre los clientes del WhatsApp oficial cuya ventana de verdad (24 horas) ya venció y, si
cumplen la
regla, los PASA SOLA a la cola de la Zona: crea el caso y deja la propuesta ya aplicada en su historial, con el porqué.
**No manda ningún mensaje**: el primer mensaje sale después, por los frenos del QR. La vendedora no tiene botón ni
aviso: no se
entera.

Pasa si hay al menos una persona de la Zona trabajando (si no, los clientes se quedan con las vendedoras como siempre)
y:

* viene del WhatsApp oficial y ya pasaron 24 horas (``seguimiento_qr.ventana_abierta``, no las 23 con que se proponen
textos);
* tiene un apartado o un carrito sin completar, una cotización sin pagar, o preguntó y no cerró;
* NO lo atiende una vendedora (si lleva más días sin escribirle que los de Ajustes, sí);
* un cliente FRÍO o de ANUNCIOS solo entra con intención de compra (señales de ``data/za.json`` más las de Ajustes); si
no, se
  descarta con su motivo en el historial de Sofía;
* nunca a quien pidió que no lo contacten, ni a empleados, ni si Juan atiende ahora o está por escribirle.

Para quien ya es de la Zona: «Llamarlo» y «Seguir por WhatsApp de seguimiento» salen en la cola ``ataque`` (las ve la
persona de
la Zona y la vendedora no); lo demás que Sofía proponía a la vendedora de ese cliente ya no sale. «Seguir por WhatsApp
de
seguimiento» deja de proponerse a las vendedoras (el QR es de la Zona).
"""
import logging
from datetime import timedelta

from odoo import api, models
from odoo.addons.dcasa_conversaciones.models import seguimiento_qr as Q
from odoo.addons.dcasa_sofia.models.motor import HORAS_EN_CURSO

from . import reglas as R
from .ajustes import es_agente, es_persona

_logger = logging.getLogger(__name__)

MAX_PASES_POR_REVISION = 500        # una revisión no pasa de golpe a miles de clientes viejos: el resto, después
TIPOS_DE_LA_ZONA = ('llamar', 'seguir_qr')


class SofiaZona(models.AbstractModel):
    _inherit = 'dcasa.sofia'

    # ------------------------------------------------------------------
    # Ganchos de Sofía
    # ------------------------------------------------------------------

    @api.model
    def _za_activa(self, ctx=None):
        """¿Hay alguien trabajando la Zona? Se pregunta una vez por revisión."""
        if ctx is None:
            return self.env['dcasa.za.ajustes'].hay_personas()
        if 'za_activa' not in ctx:
            ctx['za_activa'] = self.env['dcasa.za.ajustes'].hay_personas()
        return ctx['za_activa']

    @api.model
    def _antes_de_proponer(self, leads, ctx):
        super()._antes_de_proponer(leads, ctx)
        Caso = self.env['dcasa.za.caso'].sudo()
        abiertos = Caso.search([('abierto', '=', True)])
        ctx['za_partners'] = set(abiertos.partner_id.ids)
        if self._za_activa(ctx):
            self._za_pasar(leads, abiertos, ctx)

    @api.model
    def _cola_de(self, tipo, propuesta, ctx):
        if tipo in TIPOS_DE_LA_ZONA and propuesta.get('partner_id') in ctx.get('za_partners', ()):
            return 'ataque'
        return super()._cola_de(tipo, propuesta, ctx)

    @api.model
    def _filtrar_candidatas(self, candidatas, ctx):
        """Lo que Sofía le proponía a la vendedora de un cliente que ya es de la Zona ya no sale; solo «Llamarlo» y
        «Seguir
        por WhatsApp de seguimiento», que ahora son de la persona de la Zona (cola ``ataque``)."""
        candidatas = super()._filtrar_candidatas(candidatas, ctx)
        de_la_zona = ctx.get('za_partners') or set()
        if not de_la_zona:
            return candidatas
        return [c for c in candidatas if c.get('partner_id') not in de_la_zona or c['tipo'] in TIPOS_DE_LA_ZONA]

    @api.model
    def _seguir_qr_permitido(self, partner, ctx):
        if not self._za_activa(ctx):
            return super()._seguir_qr_permitido(partner, ctx)
        return partner.id in ctx.get('za_partners', ())

    @api.model
    def _quien_firma(self, propuesta, quien):
        """Los mensajes de la Zona salen con el nombre de la vendedora original del cliente."""
        if propuesta.cola == 'ataque':
            caso = self.env['dcasa.za.caso'].sudo().search([
                ('abierto', '=', True), ('partner_id', '=', propuesta.partner_id.id)], limit=1)
            if caso.vendedora_origen_id:
                return caso.vendedora_origen_id
        return super()._quien_firma(propuesta, quien)

    @api.model
    def _nombre_que_firma(self, propuesta, quien):
        """Los mensajes de la cola de la Zona salen con el nombre que firma ese caso (el usuario de la Zona que lo
        atiende; ver ``dcasa.za.caso._za_firma_de``), no con el de quien aprueba ni el de la vendedora original (salvo
        que no haya otro: con «Firmar con el nombre del usuario» apagado y sin firma de respaldo, es la de antes)."""
        if propuesta.cola == 'ataque':
            caso = self.env['dcasa.za.caso'].sudo().search([
                ('abierto', '=', True), ('partner_id', '=', propuesta.partner_id.id)], limit=1)
            if caso:
                firma, de_alguien = caso._za_firma_de(para=quien)   # quien lo aprueba es quien lo escribe
                if de_alguien:
                    return firma
        return super()._nombre_que_firma(propuesta, quien)

    @api.model
    def _dominio_cola(self):
        """La persona de la Zona ve su cola (y lo suyo de ventas, si lo tiene); los agentes, la de la Zona; las
        vendedoras y
        Gerencia, la de ventas."""
        usuario = self.env.user
        if es_persona(usuario):
            return []
        if es_agente(usuario):
            return [('cola', '=', 'ataque')]
        return [('cola', '=', 'ventas')]

    # ------------------------------------------------------------------
    # El pase
    # ------------------------------------------------------------------

    @api.model
    def _za_pasar(self, leads, abiertos, ctx):
        """Pasa a la Zona (o descarta, con su porqué) a los clientes del WhatsApp oficial que cumplen la regla."""
        ajustes_za = self.env['dcasa.za.ajustes'].obtener()
        Propuesta = self.env['dcasa.sofia.propuesta'].sudo()
        previos = {}
        for caso in self.env['dcasa.za.caso'].sudo().search([('abierto', '=', False)], order='id'):
            fin = caso.cerrado_en or caso.perdido_en
            if fin:
                previos[caso.partner_id.id] = max(previos.get(caso.partner_id.id, fin), fin)
        info = {'abiertos_leads': set(abiertos.lead_id.ids), 'previos': previos, 'za': ajustes_za}
        # La clave dice a qué mensaje del cliente corresponde la decisión: si ya se decidió, no se vuelve a mirar.
        candidatos = []
        for fila in self._uno_por_uno(ctx, 'la oportunidad (Zona)', leads,
                                      lambda lead: self._za_candidato(lead, ctx, info)):
            candidatos.append(fila)
        claves = [f['clave'] for f in candidatos]
        ya_decididas = set(Propuesta.search([('tipo', '=', 'pasar_za'), ('clave', 'in', claves)]).mapped('clave')) \
            if claves else set()
        candidatos = [f for f in candidatos if f['clave'] not in ya_decididas]
        self._za_leer_las_senales(candidatos, ajustes_za, ctx)
        pasados = 0
        for i, fila in enumerate(candidatos):
            try:
                with self.env.cr.savepoint():
                    pasados += 1 if self._za_resolver(fila, ctx, ajustes_za) else 0
            except Exception:   # noqa: BLE001 — lo de un cliente nunca tumba la revisión
                _logger.exception('Zona de Ataque: no pude decidir qué hacer con %s', fila['clave'])
                ctx['omitidas']['errores'] = ctx['omitidas'].get('errores', 0) + 1
            if pasados >= MAX_PASES_POR_REVISION:
                ctx['omitidas']['pasar_za'] = len(candidatos) - i - 1   # los que faltan pasan en la siguiente revisión
                break

    @api.model
    def _za_candidato(self, lead, ctx, info):
        """Los hechos de un cliente que podría pasar (una lista de una fila, o vacía si no aplica ahora)."""
        conv = lead.dcasa_conversacion_ids.filtered(lambda c: c.canal == 'whatsapp_cloud').sorted(
            lambda c: c.ultimo_mensaje_cliente or c.create_date, reverse=True)[:1]
        partner = lead.partner_id or conv.partner_id
        ahora = ctx['ahora']
        if not conv or not partner or not conv.ultimo_mensaje_cliente or lead.id in info['abiertos_leads'] \
                or partner.id in ctx['za_partners'] or not self._abierta(lead):
            return []
        if not self._cliente(partner, ctx, conv):
            return []   # nunca a quien pidió que no lo contacten, ni a empleados
        if partner.sudo()._dcasa_conv_ya_compro():
            return []   # ni a quien ya compró (el mismo criterio de los seguimientos de Juan): ya es cliente
        za = info['za']
        if za.dias_atras_maximo and ahora - conv.ultimo_mensaje_cliente > timedelta(days=za.dias_atras_maximo):
            return []
        previo = info['previos'].get(partner.id)
        if previo and conv.ultimo_mensaje_cliente <= previo:
            return []   # ya pasó por la Zona y no ha vuelto a escribir
        if self._juan_esta_por_escribir(conv, ctx) or self._juan_acaba_de_escribir(conv, ctx):
            return []   # Juan atiende ahora o está por escribirle: se le deja
        if conv.estado != 'humano' and ahora - conv.ultimo_mensaje_cliente < timedelta(hours=HORAS_EN_CURSO):
            return []
        atiende, dias = self._za_vendedora_atiende(conv, ctx)
        apartado = self._apartado(partner, lead, ctx)
        orden = self._cotizacion_abierta(lead, ctx)
        return [{
            'clave': f'pasar_za:lead:{lead.id}:{conv.ultimo_cliente_msg_id or 0}', 'lead': lead, 'conv': conv,
            'partner': partner, 'ventana_abierta': Q.ventana_abierta(conv.canal, conv.ultimo_mensaje_cliente, ahora),
            'tiene_apartado': bool(apartado), 'tiene_cotizacion': bool(orden), 'temperatura': lead.dcasa_temperatura,
            'de_anuncios': R.es_de_anuncios(lead.campaign_id.name, lead.source_id.name, lead.medium_id.name),
            'vendedora_atiende': atiende, 'dias_sin_escribir': dias, 'senales': [],
        }]

    @api.model
    def _za_vendedora_atiende(self, conv, ctx):
        """``(¿una vendedora lo atiende?, días que lleva sin escribirle)``. La atiende quien lo tiene asignado y, o
        tiene el
        chat ahora, o le escribió después del último mensaje del cliente."""
        asignada = conv.asignada_a
        if not asignada or asignada not in self.env['dcasa.reparto']._vendedoras():
            return False, None
        ultimo = self.env['dcasa.mensaje'].sudo().search([
            ('conversacion_id', '=', conv.id), ('autor', '=', 'vendedora'), ('tipo', '=', 'mensaje'),
            ('estado_envio', 'not in', ('programado', 'fallido'))], order='ts desc, id desc', limit=1)
        momentos = [m for m in (ultimo.ts if ultimo else None, conv.traspaso_sin_atender_desde,
                                conv.reparto_desde) if m]
        ultima = max(momentos) if momentos else None
        activa = conv.estado == 'humano' and (not conv.pausada_hasta or conv.pausada_hasta > ctx['ahora'])
        despues_del_cliente = bool(ultima and conv.ultimo_mensaje_cliente and ultima > conv.ultimo_mensaje_cliente)
        if not (activa or despues_del_cliente):
            return False, None
        return True, (ctx['ahora'] - ultima).days if ultima else None

    @api.model
    def _za_leer_las_senales(self, candidatos, ajustes_za, ctx):
        """Solo a los fríos y de anuncios (sin cotización ni apartado) se les buscan señales de intención de compra en
        lo que
        escribieron: una sola consulta para todos."""
        por_mirar = [f for f in candidatos
                     if not (f['tiene_apartado'] or f['tiene_cotizacion'] or f['ventana_abierta'])
                     and (f['temperatura'] in (None, False, '', '1') or f['de_anuncios'])]
        if not por_mirar:
            return
        desde = ctx['ahora'] - timedelta(days=R.DIAS_DE_MENSAJES_PARA_INTENCION)
        textos = {}
        for fila in self.env['dcasa.mensaje'].sudo().search_read([
                ('conversacion_id', 'in', [f['conv'].id for f in por_mirar]), ('autor', '=', 'cliente'),
                ('tipo', '=', 'mensaje'), ('tiene_sensible', '=', False), ('ts', '>=', desde)],
                ['conversacion_id', 'texto'], order='ts desc, id desc',
                limit=R.MAX_MENSAJES_PARA_INTENCION * len(por_mirar)):
            lista = textos.setdefault(fila['conversacion_id'][0], [])
            if len(lista) < R.MAX_MENSAJES_PARA_INTENCION:
                lista.append(fila['texto'])
        for fila in por_mirar:
            fila['senales'] = R.senales_en(textos.get(fila['conv'].id, ()), ajustes_za.senales_extra)

    @api.model
    def _za_resolver(self, fila, ctx, ajustes_za):
        """Decide con ``reglas.decidir_pase`` y, si toca, pasa (o descarta) dejándolo en el historial de Sofía.
        Devuelve si
        pasó."""
        decision, motivo, por_que = R.decidir_pase(
            ventana_abierta=fila['ventana_abierta'], tiene_apartado=fila['tiene_apartado'],
            tiene_cotizacion=fila['tiene_cotizacion'], temperatura=fila['temperatura'],
            de_anuncios=fila['de_anuncios'], senales=fila['senales'], vendedora_atiende=fila['vendedora_atiende'],
            dias_sin_escribir_la_vendedora=fila['dias_sin_escribir'],
            dias_para_pasar=ajustes_za.dias_sin_escribir_vendedora)
        if decision == R.ESPERAR:
            return False
        lead, conv, partner = fila['lead'], fila['conv'], fila['partner']
        ahora = ctx['ahora']
        base = {
            'clave': fila['clave'], 'tipo': 'pasar_za', 'prioridad': 1, 'cola': 'ataque', 'usuario_id': False,
            'lead_id': lead.id, 'conversacion_id': conv.id, 'partner_id': partner.id,
            'temperatura': lead.dcasa_temperatura or False, 'resuelta_por': False, 'resuelta_en': ahora,
            'corrida_id': ctx['corrida'].id if ctx.get('corrida') else False}
        Propuesta = self.env['dcasa.sofia.propuesta'].sudo()
        if decision == R.DESCARTAR:
            Propuesta.create({**base, 'estado': 'descartada', 'titulo': self.env._('No pasa a la Zona de Ataque'),
                              'motivo': por_que, 'resultado': self.env._('Sofía no lo pasó: %s', por_que)[:300],
                              'accion': 'descartar_za'})
            return False
        desde = conv.ultimo_mensaje_cliente + Q.VENTANA_24H
        caso = self.env['dcasa.za.caso']._abrir(
            partner, motivo, lead=lead, oficial=conv, texto=por_que, desde=desde, ingreso_por='sofia', origen='sofia',
            canal='sofia')
        ctx['za_partners'].add(partner.id)
        Propuesta.create({**base, 'estado': 'aplicada', 'titulo': self.env._('Pasó a la Zona de Ataque'),
                          'motivo': por_que, 'resultado': self.env._('Sofía lo pasó a la Zona de Ataque (caso %s).',
                                                                     caso.id)[:300], 'accion': 'pasar_za'})
        return True
