"""Sofía revisa el CRM y deja propuestas (pedido de la dueña, 2026-11-05). No cambia nada por su cuenta.

Lo que mira, en este orden (una sola propuesta de mensaje por cliente y por revisión, la más urgente):

1. **Contestar**: clientes que una vendedora tiene y le escribieron hace más de una hora sin respuesta, y los que Juan
   pasó a una persona hace más de una hora sin que nadie del equipo les escribiera (aunque la pausa ya venció).
2. **Su cotización vence** hoy o mañana: un recordatorio amable para el cliente.
3. **Escribirle**: tibios y calientes a los que ninguna vendedora les escribió en 24 horas («A quién escribirle hoy»)
   y que Juan no está atendiendo en este momento. Si Juan está por mandarles su seguimiento automático (en las próximas
   2 horas, o ya lo está mandando) se le deja; si lo tenía para más adelante, la propuesta lo dice: al escribirle una
   persona, la conversación pasa a ella y ese seguimiento ya no sale (como siempre que una vendedora escribe).
4. **Pedir sus datos** (pedido de la dueña, 2026-11-05): a los tibios y calientes cuya ficha no tiene nombre y apellido
   de verdad (un emoji, una frase, una empresa, solo un nombre) o no tiene correo, un mensaje profesional que se los
   pide para avisarle de promociones, del programa Socios y de los beneficios de cumpleaños. Si ya toca escribirle, va
   al final del mismo mensaje. A quien ya se le pidió no se le vuelve a pedir en 30 días.
5. **Guardar sus datos**: el cliente contestó su nombre y apellido, su correo o su cumpleaños (a Sofía, a una
   vendedora o a Juan) y su ficha no los tiene: una tarjeta con todo, que la vendedora revisa y guarda con un toque.
6. **Llamarlo**: por Messenger, Instagram o WhatsApp oficial ya pasaron 24 horas desde su último mensaje (Meta no deja
   escribirle) y tiene celular: una tarea para llamarlo.
6b. **Seguir por WhatsApp de seguimiento** (decisión de la dueña, 2026-12-02): en vez de «Llamarlo», a quien venía por
   el WhatsApp oficial, si el WhatsApp de seguimiento (el número del QR) está encendido y conectado, el cliente está
   caliente (o tibio con una cotización abierta o un apartado), se le puede escribir primero
   (``_dcasa_motivo_para_no_escribir``) y queda cupo de primeros mensajes hoy (los calientes primero). Si no,
   «Llamarlo» como siempre. En el chat del QR que abrimos nosotros y el cliente nunca contestó no se propone otro
   mensaje: sería insistir dos veces.
7. **Repartir** (solo Gerencia): oportunidades tibias o calientes sin vendedora (a su vendedora de siempre o a quien
   lleva menos) y oportunidades cuya vendedora no es la que atiende su chat.

Lo que NO toca: el proceso de Juan (sus conversaciones, su reparto, sus seguimientos), la etapa ni la temperatura.
"""
import logging
from datetime import timedelta

from psycopg2.errors import UniqueViolation

from odoo import api, fields, models
from odoo.addons.dcasa_contactos.models import claves
from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM
from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.addons.dcasa_conversaciones.models import seguimiento_qr as Q
from odoo.addons.dcasa_conversaciones.models.ajustes import CANALES
from odoo.addons.dcasa_conversaciones.models.conversacion import DIAS_ESPERA_A_UNA_PERSONA
from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.tools import SQL

from . import reglas as R
from .propuesta import CON_MENSAJE, SOLO_GERENCIA

_logger = logging.getLogger(__name__)

MAX_OPORTUNIDADES = 3000      # las más recientes; si hay más, se anota cuántas quedaron fuera
MAX_POR_TIPO = 150            # la pantalla muestra las más urgentes de cada tipo; el resto se cuenta
HORAS_SIN_CONTESTAR = 1       # «contestar»: el cliente espera a una persona desde hace al menos una hora…
DIAS_SIN_CONTESTAR = DIAS_ESPERA_A_UNA_PERSONA   # …y desde hace menos de una semana (más ya no es «esperando»)
HORAS_EN_CURSO = 2            # Juan está conversando con el cliente ahora: no se mete nadie
JUAN_POR_ESCRIBIR = timedelta(hours=2)   # Juan está por mandarle su seguimiento automático: se le deja
HORAS_APROBADA = 20           # lo que se aprobó hoy no vuelve en la revisión siguiente del mismo día
DIAS_DATOS = 30               # mensajes del cliente en los que se buscan sus datos (nombre, correo, cumpleaños)
MAX_PEDIDOS_DE_DATOS = 1000   # mensajes del equipo o de Juan que le piden sus datos
MAX_MENSAJES_CON_DATOS = 1000  # mensajes del cliente con algo que se lee siempre (un correo, «me llamo»…)
MAX_MENSAJES_POR_CHAT = 20
HORAS_PARA_CONTESTAR = 48     # lo que el cliente escribe hasta 2 días después de que se le pidieron sus datos…
RESPUESTAS_AL_PEDIDO = 4      # …en sus primeros mensajes («Hola buenas tardes» / «Ana Pérez» / su correo / …)
DIAS_VENCE = 1                # cotizaciones que vencen hoy o mañana
INTERES_POR_DEFECTO = 'nuestros muebles'
CANDADO = 'dcasa_sofia_revision'
# El WhatsApp de seguimiento: la propuesta y la de llamar comparten cliente («…:partner:<id>»). Solo para quien venía
# por el WhatsApp oficial: a quien escribió por Messenger o Instagram no se le salta a WhatsApp sin que lo pida.
SEGUIR_QR = 'seguir_qr:partner:'
LLAMAR = 'llamar:partner:'
CANALES_PARA_SEGUIR_POR_QR = frozenset({'whatsapp_cloud'})


def nombre_de_pila(usuario):
    palabras = (usuario.name or '').split() if usuario else []
    return palabras[0] if palabras else ''


class Sofia(models.AbstractModel):
    _name = 'dcasa.sofia'
    _description = 'Sofía, la asistente del CRM'

    # ------------------------------------------------------------------
    # La revisión
    # ------------------------------------------------------------------

    @api.model
    def _analizar(self, origen='boton'):
        """Revisa el CRM y deja las propuestas al día. Devuelve la revisión (``dcasa.sofia.corrida``).

        Solo una a la vez (candado de la base): si otra persona ya pidió una revisión, esta espera su turno o avisa.
        """
        self.env.cr.execute(SQL('SELECT pg_try_advisory_xact_lock(hashtext(%s))', CANDADO))
        if not self.env.cr.fetchone()[0]:
            raise UserError(self.env._('Sofía ya está revisando el CRM. Espera unos segundos y vuelve a mirar.'))
        Reparto = self.env['dcasa.reparto']
        ctx = {
            'ahora': fields.Datetime.now(),
            'hoy': Reparto._hoy(),
            'ajustes': self.env['dcasa.juan.ajustes'].obtener(),
            'juan': self.env.ref('dcasa_conversaciones.user_juan', raise_if_not_found=False) or self.env['res.users'],
            'equipo_partners': set(self.env['res.partner']._dcasa_contactos_del_equipo().ids),
            'con_mensaje': set(),      # ('p', cliente) y ('c', chat) que ya tienen un mensaje en esta revisión
            'datos_pedidos': self._datos_pedidos_hace_poco(),
            'omitidas': {},
            'qr': None,   # (¿conectado?, por qué no): se le pregunta al Worker una sola vez y solo si hace falta
        }
        ctx['suprimidas'] = self._claves_suprimidas(ctx)
        # Los chats donde alguien (Sofía, una vendedora o Juan) ya le pidió sus datos, y los que pueden traerlos.
        ctx['pedidos_en_chat'], ctx['chats_con_datos'] = self._chats_con_datos(ctx)
        corrida = self.env['dcasa.sofia.corrida'].sudo().create({
            'origen': origen, 'usuario_id': self.env.uid if origen == 'boton' else False, 'dia': ctx['hoy']})
        leads = self._oportunidades(ctx)
        candidatas = []
        candidatas += self._contestar(ctx)
        candidatas += self._vencen(ctx)
        candidatas += self._escribir_y_pedir_datos(leads, ctx)
        candidatas += self._guardar_datos(ctx)
        candidatas += self._repartir(leads, ctx)
        candidatas = self._cupo_qr(candidatas, ctx)
        cuentas = self._guardar(candidatas, corrida, ctx)
        corrida.write({'fin': fields.Datetime.now(), **cuentas, 'omitidas': ctx['omitidas'] or False})
        return corrida

    @api.model
    def _oportunidades(self, ctx):
        """Pendientes, abiertas y de una conversación: las que Sofía mira (las más recientes, con tope)."""
        Lead = self.env['crm.lead'].sudo()
        dominio = [('type', '=', 'opportunity'), ('active', '=', True), ('won_status', '=', 'pending'),
                   ('dcasa_conversacion_ids', '!=', False)]
        total = Lead.search_count(dominio)
        if total > MAX_OPORTUNIDADES:
            ctx['omitidas']['oportunidades'] = total - MAX_OPORTUNIDADES
            _logger.warning('Sofía: %s oportunidades; reviso las %s más recientes.', total, MAX_OPORTUNIDADES)
        return Lead.search(dominio, order='id desc', limit=MAX_OPORTUNIDADES)

    # ------------------------------------------------------------------
    # Ayudas
    # ------------------------------------------------------------------

    @api.model
    def _vale_como_vendedora(self, usuario, ctx):
        return bool(usuario) and usuario.active and not usuario.share and usuario != ctx['juan']

    @api.model
    def _para_quien(self, ctx, *usuarios):
        """La primera persona del equipo de la lista (la de la cotización, la de la oportunidad, la del chat)."""
        for usuario in usuarios:
            if self._vale_como_vendedora(usuario, ctx):
                return usuario
        return self.env['res.users']

    @api.model
    def _datos_pedidos_hace_poco(self):
        """Clientes a los que ya se les pidió su nombre o su correo en los días de Ajustes (para no insistir).

        Solo cuenta si el mensaje salió de verdad: con «Enviar ya», o con «Abrir el chat» y después una vendedora le
        escribió en ese chat. Aprobar con «Crear tarea» o abrir el chat sin escribir no cuenta como pedido."""
        dias = self.env['dcasa.juan.ajustes'].obtener().sofia_dias_datos or 30
        desde = fields.Datetime.now() - timedelta(days=dias)
        propuestas = self.env['dcasa.sofia.propuesta'].sudo().search([
            ('pide_datos', '=', True), ('estado', '=', 'aplicada'), ('resuelta_en', '>=', desde),
            ('accion', 'in', ('enviar', 'chat'))])
        pedidos = set(propuestas.filtered(lambda p: p.accion == 'enviar').partner_id.ids)
        Mensaje = self.env['dcasa.mensaje'].sudo()
        for propuesta in propuestas.filtered(lambda p: p.accion == 'chat' and p.conversacion_id):
            if Mensaje.search_count([
                    ('conversacion_id', '=', propuesta.conversacion_id.id), ('autor', '=', 'vendedora'),
                    ('tipo', '=', 'mensaje'), ('ts', '>=', propuesta.resuelta_en),
                    ('estado_envio', 'not in', ('programado', 'fallido'))], limit=1):
                pedidos.add(propuesta.partner_id.id)
        return pedidos

    @api.model
    def _claves_suprimidas(self, ctx):
        """Lo que no se vuelve a proponer todavía: lo descartado en los días de Ajustes y lo aprobado hace menos de
        20 horas. Se mira ANTES de apartar el mensaje del cliente: algo descartado no le quita lugar a lo demás.

        El WhatsApp de seguimiento no se repite en los días de «Días sin volver a escribirle primero» (aprobado o
        descartado). Y lo aprobado hace menos de 20 horas vale para los dos caminos del mismo cliente: quien acaba de
        seguirlo por el otro número no recibe además «Llámalo» ese día, ni al revés."""
        dias = ctx['ajustes'].sofia_dias_sin_repetir or 7
        dias_qr = ctx['ajustes'].qr_dias_sin_repetir or 30
        desde = ctx['ahora'] - timedelta(days=dias)
        aprobada = ctx['ahora'] - timedelta(hours=HORAS_APROBADA)
        suprimidas = set()
        for fila in self.env['dcasa.sofia.propuesta'].sudo().search_read(
                [('estado', 'in', ('aplicada', 'descartada')),
                 ('resuelta_en', '>=', ctx['ahora'] - timedelta(days=max(dias, dias_qr)))],
                ['clave', 'estado', 'resuelta_en']):
            clave, reciente = fila['clave'], fila['estado'] == 'aplicada' and fila['resuelta_en'] >= aprobada
            if clave.startswith(SEGUIR_QR):
                suprimidas.add(clave)
            elif fila['resuelta_en'] >= desde and (fila['estado'] == 'descartada' or reciente):
                suprimidas.add(clave)
            if reciente and clave.startswith(SEGUIR_QR):
                suprimidas.add(LLAMAR + clave.removeprefix(SEGUIR_QR))
            elif reciente and clave.startswith(LLAMAR):
                suprimidas.add(SEGUIR_QR + clave.removeprefix(LLAMAR))
        return suprimidas

    @api.model
    def _ocupado(self, ctx, partner, conv):
        """¿Ese cliente o ese chat ya tienen un mensaje propuesto en esta revisión? (uno solo, el más urgente)"""
        return ('p', partner.id) in ctx['con_mensaje'] or ('c', conv.id) in ctx['con_mensaje']

    @api.model
    def _ocupar(self, ctx, partner, conv):
        ctx['con_mensaje'].update({('p', partner.id), ('c', conv.id)})

    @api.model
    def _abierta(self, lead):
        """La oportunidad si sigue abierta (ni ganada ni perdida); si no, vacío."""
        return lead if lead and lead.active and lead.won_status == 'pending' else lead.browse()

    @api.model
    def _cliente(self, partner, ctx, conv=None):
        """¿Es un cliente al que se le puede escribir? (no del equipo, no pidió que no lo contacten). Se mira la ficha
        y también la del chat (pueden ser distintas: el contacto de una empresa)."""
        fichas = [f for f in (partner, conv.partner_id if conv else None) if f]
        return bool(partner) and all(
            f.id not in ctx['equipo_partners'] and not f.dcasa_no_contactar for f in fichas)

    @api.model
    def _provisionales(self, conv):
        return (self.env['res.partner']._dcasa_conv_nombre_provisional(conv.canal, conv.id_externo),)

    @api.model
    def _celular(self, partner, conv):
        return partner.phone or conv.celular or ''

    @api.model
    def _canal(self, conv):
        return dict(CANALES).get(conv.canal, conv.canal or '')

    @api.model
    def _faltan_datos(self, partner, conv, ctx):
        """``(sin_nombre, sin_correo, motivo)``: los datos de contacto que le faltan a su ficha (o ``False`` si ya se le
        pidieron hace poco o no falta nada)."""
        if partner.id in ctx['datos_pedidos'] or self._se_los_pidieron_en_el_chat(conv, ctx):
            return False, False, ''
        sin_nombre = R.falta_el_nombre(partner.name, self._provisionales(conv))
        sin_correo = R.falta_el_correo(partner.email)
        partes = []
        if sin_nombre:
            partes.append(sin_nombre)
        if sin_correo:
            partes.append('no tiene correo' if not partner.email else 'su correo está mal escrito')
        return bool(sin_nombre), sin_correo, ', '.join(partes)

    @api.model
    def _se_los_pidieron_en_el_chat(self, conv, ctx):
        """¿Alguien del equipo (o Juan) ya le pidió sus datos en ese chat en los días de Ajustes? Entonces no se le
        vuelven a pedir: si contestó, «Guarda sus datos» lo propone; si no, no se le insiste."""
        pedido = ctx.get('pedidos_en_chat', {}).get(conv.id) if conv else None
        dias = ctx['ajustes'].sofia_dias_datos or 30
        return bool(pedido and pedido[0] >= ctx['ahora'] - timedelta(days=dias))

    @api.model
    def _valores(self, partner, conv, lead=None, orden=None):
        """Los datos para llenar la plantilla (todo menos {vendedora}, que es quien la envía)."""
        # Lo que anotó Juan y lo que dijo el cliente pueden traer un precio: entonces no se usa (nunca cifras).
        interes = R.sin_montos(R.sin_canal(conv._interes() if conv and conv.oportunidad_id else '',
                                           [nombre for _clave, nombre in CANALES]))
        return {
            'nombre': R.primer_nombre(partner.name, self._provisionales(conv)) if conv else '',
            'interes': (interes or INTERES_POR_DEFECTO)[:80],
            'cotizacion': orden.name if orden else '',
            'vence': orden.validity_date.strftime('%d/%m/%Y') if orden and orden.validity_date else '',
            'para_cuando': R.sin_montos(lead.dcasa_para_cuando) if lead else '',
        }

    @api.model
    def _base(self, tipo, clave, ctx, **valores):
        """Una propuesta candidata con lo común ya puesto."""
        propuesta = {
            'tipo': tipo, 'clave': clave, 'solo_gerencia': tipo in SOLO_GERENCIA,
            'prioridad': R.prioridad(tipo, valores.get('temperatura'), valores.pop('vence_hoy', False)),
        }
        propuesta.update(valores)
        return propuesta

    @api.model
    def _juan_esta_por_escribir(self, conv, ctx):
        """¿Juan ya está mandando su seguimiento automático o lo manda en las próximas 2 horas? Entonces se le deja:
        dos mensajes seguidos (el de Juan y el de la vendedora) se verían mal."""
        proximo = conv.seguimiento_proximo
        return bool(conv.seguimiento_pedido_en) or bool(proximo and proximo <= ctx['ahora'] + JUAN_POR_ESCRIBIR)

    @api.model
    def _nota_de_juan(self, conv, ctx):
        """Si Juan tenía un seguimiento automático para más adelante: que quien aprueba sepa que ya no saldrá (al
        escribirle una persona, la conversación pasa a ella y Juan calla, como siempre)."""
        if not conv.seguimiento_proximo:
            return ''
        local = H.a_local(conv.seguimiento_proximo, ctx['ajustes'].horario())
        return self.env._(' Juan le iba a escribir solo el %s; si le escribes tú, ese seguimiento ya no sale.',
                          local.strftime('%d/%m'))

    @api.model
    def _qr_sin_respuesta(self, conv):
        """¿Es un chat del WhatsApp de seguimiento que abrimos nosotros y el cliente nunca contestó? Ahí no se le
        propone otro mensaje (contestar, su cotización vence, escribirle): sería insistir dos veces."""
        return conv.canal == Q.CANAL_QR and conv.dcasa_iniciada_por == 'equipo' and not conv.ultimo_mensaje_cliente

    @api.model
    def _chat_para_proponer(self, conversaciones):
        """El chat más reciente donde tiene sentido proponerle algo (sin los del seguimiento que no contestó)."""
        return conversaciones.filtered(lambda conv: not self._qr_sin_respuesta(conv))[:1]

    @api.model
    def _qr_disponible(self, ajustes):
        """``(True, '')`` si el WhatsApp de seguimiento está encendido y conectado; si no, ``(False, por qué)``. Un
        problema al preguntarle al Worker nunca hace fallar la revisión ni la pantalla: se toma como «no conectado»."""
        try:
            return self.env['dcasa.conversacion']._dcasa_qr_disponible(ajustes)
        except Exception:   # la revisión sigue: se propone «Llamarlo» como siempre
            _logger.warning('Sofía: no se pudo saber si el WhatsApp de seguimiento está conectado.', exc_info=True)
            return False, self.env._('No se pudo saber si el WhatsApp de seguimiento está conectado.')

    @api.model
    def _qr_de_la_revision(self, ctx):
        if ctx.get('qr') is None:
            ctx['qr'] = self._qr_disponible(ctx['ajustes'])
        return ctx['qr']

    @api.model
    def _apartado(self, partner, lead, ctx):
        """El pedido apartado (sin cobrar, con fecha de vencimiento que no ha pasado) del cliente o de su oportunidad.
        Los apartados son de ``website_dcasa``: sin ese módulo no hay ninguno."""
        Orden = self.env['sale.order'].sudo()
        if 'dcasa_apartado_vence' not in Orden._fields:
            return Orden
        suyo = Domain('partner_id', 'child_of', partner.commercial_partner_id.id)
        if lead:
            suyo |= Domain('opportunity_id', '=', lead.id)
        dominio = Domain('state', 'in', ('sent', 'sale')) & Domain('dcasa_apartado_vence', '>=', ctx['hoy']) & suyo
        return Orden.search(dominio, order='dcasa_apartado_vence, id', limit=1)

    @api.model
    def _cotizacion_abierta(self, lead, ctx):
        """La cotización sin confirmar de la oportunidad que todavía vale (borrador o enviada, sin vencer)."""
        if not lead:
            return self.env['sale.order']
        return lead.order_ids.filtered(lambda o: o.state in ('draft', 'sent') and not o.locked
                                       and (not o.validity_date or o.validity_date >= ctx['hoy']))[:1]

    @api.model
    def _llamar_o_seguir_qr(self, conv, partner, usuario, lead, ctx, motivo, orden=None):
        """Ya no se le puede escribir por su canal (ventana de 24 horas de Meta). Si se puede, se le sigue por el
        WhatsApp de seguimiento (otro número); si no, como siempre: una tarea para llamarlo, si tiene celular."""
        llamar = self._llamar_o_nada(conv, partner, usuario, lead, ctx, motivo)
        seguir = self._seguir_por_qr(conv, partner, usuario, lead, ctx, motivo, orden, llamar[0] if llamar else None)
        if not seguir:
            return llamar
        self._ocupar(ctx, partner, conv)
        return [seguir]

    @api.model
    def _seguir_por_qr(self, conv, partner, usuario, lead, ctx, motivo, orden, llamar):
        """La propuesta de seguirlo por el WhatsApp de seguimiento, o ``None``. Solo a quien venía por el WhatsApp
        oficial y está caliente, o tibio con una cotización abierta o un apartado; con el QR conectado y si se le puede
        escribir primero. Si el QR está conectado pero a este cliente no se le puede escribir, «Llámalo» dice por qué.
        El cupo del día se reparte al final (``_cupo_qr``): si no cabe, vuelve a ser «Llámalo» (``llamar``)."""
        clave = f'{SEGUIR_QR}{partner.id}'
        temperatura = lead.dcasa_temperatura if lead else False
        if conv.canal not in CANALES_PARA_SEGUIR_POR_QR or temperatura not in (CRM.TIBIO, CRM.CALIENTE) \
                or not self._qr_de_la_revision(ctx)[0]:
            return None
        apartado = self._apartado(partner, lead, ctx)
        orden = orden if orden and orden.state in ('draft', 'sent') else self._cotizacion_abierta(lead, ctx)
        if temperatura == CRM.TIBIO and not (orden or apartado):
            return None
        freno = self.env['dcasa.conversacion']._dcasa_motivo_para_no_escribir(
            partner, 'seguir_qr', ctx['ajustes'], ctx['ahora'], origen=conv)
        if freno and llamar:
            llamar['motivo'] += self.env._(' No se le escribe por el WhatsApp de seguimiento: %s', freno)
        if freno or clave in ctx['suprimidas']:
            return None
        valores = self._valores(partner, conv, lead, orden)
        plantilla, tiene = 'seguir_qr_interes', ''
        if apartado:
            plantilla, tiene = 'seguir_qr_apartado', self.env._(' y tiene un apartado (%s)', apartado.name)
            valores.update(apartado=apartado.name, vence=apartado.dcasa_apartado_vence.strftime('%d/%m/%Y'))
        elif orden:
            plantilla, tiene = 'seguir_qr_cotizacion', self.env._(' y tiene la cotización %s', orden.name)
        nivel = CRM.NOMBRE_TEMPERATURA.get(temperatura, '').lower()
        return self._base(
            'seguir_qr', clave, ctx, temperatura=temperatura, usuario_id=usuario.id or False,
            lead_id=lead.id, conversacion_id=conv.id, partner_id=partner.id, orden_id=orden.id or False,
            plantilla=plantilla, titulo=self.env._('Síguelo por el WhatsApp de seguimiento'),
            motivo=self.env._(
                '%(motivo)s. Por %(canal)s ya pasaron 24 horas desde su último mensaje y Meta no deja escribirle. '
                'Está %(nivel)s%(tiene)s: se le puede escribir desde el WhatsApp de seguimiento (el otro número). El '
                'mensaje dice quién le escribe y por qué desde ahí, y cómo pedir que no le escribamos.',
                motivo=motivo.rstrip('.'), canal=self._canal(conv), nivel=nivel, tiene=tiene),
            datos={'valores': valores, 'apartado_id': apartado.id or False}, _llamar=llamar)

    @api.model
    def _cupo_qr(self, candidatas, ctx):
        """El WhatsApp de seguimiento tiene un tope de primeros mensajes por día (Ajustes de Juan): Sofía no propone
        más de los que quedan hoy, los calientes primero. Los que no caben vuelven a ser «Llámalo» (si tiene
        celular), con el porqué."""
        seguir = [c for c in candidatas if c['tipo'] == 'seguir_qr']
        if not seguir:
            return candidatas
        cupo = self._cupo_qr_de_hoy(ctx)
        # Estable: con la misma temperatura, en el orden de la revisión (quien espera respuesta, su cotización vence…).
        seguir.sort(key=lambda c: (-int(c.get('temperatura') or 0), -c['prioridad']))
        entran = {id(c) for c in seguir[:cupo]}
        salida = []
        for c in candidatas:
            if c['tipo'] != 'seguir_qr':
                salida.append(c)
                continue
            llamar = c.pop('_llamar', None)
            if id(c) in entran:
                salida.append(c)
            elif llamar:
                llamar['motivo'] += self.env._(
                    ' Hoy ya no quedan primeros mensajes del WhatsApp de seguimiento (tope de %s por día).',
                    ctx['ajustes'].qr_primeros_por_dia)
                salida.append(llamar)
        return salida

    @api.model
    def _cupo_qr_de_hoy(self, ctx):
        """Cuántos primeros mensajes por el WhatsApp de seguimiento quedan hoy (hora de Panamá): el tope de Ajustes
        menos los del libro que salen (o salieron) hoy."""
        ajustes = ctx['ajustes']
        horario = ajustes.horario()
        reciente = ctx['ahora'] - timedelta(days=2)
        hoy = sum(1 for contacto in self.env['dcasa.primer.contacto'].sudo().search(
            ['|', ('create_date', '>=', reciente), ('sale_en', '>=', reciente)])
            if H.a_local(contacto.sale_en or contacto.create_date, horario).date() == ctx['hoy'])
        return max(ajustes.qr_primeros_por_dia - hoy, 0)

    @api.model
    def _llamar_o_nada(self, conv, partner, usuario, lead, ctx, motivo):
        """Ya no se le puede escribir por su canal (ventana de 24 horas de Meta): una tarea para llamarlo, si tiene
        celular. Si no lo tiene, no hay nada que proponer."""
        celular = self._celular(partner, conv)
        clave = f'{LLAMAR}{partner.id}'
        if not celular or clave in ctx['suprimidas']:
            return []
        self._ocupar(ctx, partner, conv)
        return [self._base(
            'llamar', clave, ctx, temperatura=lead.dcasa_temperatura if lead else False,
            usuario_id=usuario.id or False, lead_id=lead.id if lead else False, conversacion_id=conv.id,
            partner_id=partner.id, titulo=self.env._('Llámalo al %s', celular),
            motivo=self.env._('%(motivo)s. Por %(canal)s ya pasaron 24 horas desde su último mensaje y no se le '
                              'puede escribir hasta que vuelva a escribir.', motivo=motivo, canal=self._canal(conv)),
            datos={'celular': celular})]

    # ------------------------------------------------------------------
    # 1. Contestar
    # ------------------------------------------------------------------

    @api.model
    def _contestar(self, ctx):
        ahora = ctx['ahora']
        Conversacion = self.env['dcasa.conversacion'].sudo()
        escribio = Conversacion.search([
            ('estado', '=', 'humano'), ('ultimo_mensaje_autor', '=', 'cliente'),
            ('ultimo_mensaje_cliente', '<=', ahora - timedelta(hours=HORAS_SIN_CONTESTAR)),
            ('ultimo_mensaje_cliente', '>=', ahora - timedelta(days=DIAS_SIN_CONTESTAR))])
        # Juan se la pasó a una persona y nadie le escribió (issue #25): aunque la pausa venza y la conversación vuelva
        # a Juan, el cliente sigue esperando a una persona (y Juan ya no le manda su seguimiento).
        traspasadas = Conversacion.search([
            ('traspaso_sin_atender_desde', '<=', ahora - timedelta(hours=HORAS_SIN_CONTESTAR)),
            ('traspaso_sin_atender_desde', '>=', ahora - timedelta(days=DIAS_SIN_CONTESTAR)),
            ('estado', '!=', 'cerrada')])
        salida = []
        for conv in escribio | traspasadas:
            partner = conv.partner_id
            if not self._cliente(partner, ctx, conv) or self._ocupado(ctx, partner, conv) \
                    or self._qr_sin_respuesta(conv):
                continue
            lead = self._abierta(conv.oportunidad_id)   # quien ya compró también espera respuesta
            usuario = self._para_quien(ctx, conv.asignada_a, conv.oportunidad_id.user_id)
            if conv in escribio:
                espera = self.env['dcasa.reparto']._hace_cuanto(conv.ultimo_mensaje_cliente)
                horas = int((ahora - conv.ultimo_mensaje_cliente).total_seconds() // 3600)
                motivo = self.env._('Te escribió %(cuando)s (hace %(horas)s h) y espera respuesta.',
                                    cuando=espera, horas=horas)
            else:
                espera = self.env['dcasa.reparto']._hace_cuanto(conv.traspaso_sin_atender_desde)
                horas = int((ahora - conv.traspaso_sin_atender_desde).total_seconds() // 3600)
                motivo = self.env._('Juan se la pasó a una persona %(cuando)s (hace %(horas)s h) y nadie le ha '
                                    'escrito: espera respuesta.', cuando=espera, horas=horas)
            if not R.ventana_abierta(conv.canal, conv.ultimo_mensaje_cliente, ahora):
                salida += self._llamar_o_seguir_qr(conv, partner, usuario, lead, ctx, motivo)
                continue
            # Cada vez que el cliente le vuelve a escribir a una persona es otra espera: descartar una no esconde las
            # siguientes. Pero mientras la conversación sigue marcada «espera a una persona» es UNA espera, hasta el
            # próximo traspaso: aunque el cliente siga escribiendo (y Juan le conteste), lo descartado no vuelve.
            if conv in traspasadas:
                clave = f'contestar:traspaso:{conv.id}:{int(conv.traspaso_sin_atender_desde.timestamp())}'
            else:
                clave = f'contestar:conv:{conv.id}:{conv.ultimo_cliente_msg_id or 0}'
            if clave in ctx['suprimidas']:
                continue
            self._ocupar(ctx, partner, conv)
            salida.append(self._base(
                'contestar', clave, ctx, temperatura=lead.dcasa_temperatura or False,
                usuario_id=usuario.id or False, lead_id=lead.id or False, conversacion_id=conv.id,
                partner_id=partner.id, titulo=self.env._('Contéstale: espera respuesta'), motivo=motivo))
        return salida

    # ------------------------------------------------------------------
    # 2. Su cotización vence
    # ------------------------------------------------------------------

    @api.model
    def _vencen(self, ctx):
        hoy = ctx['hoy']
        ordenes = self.env['sale.order'].sudo().search([
            ('state', 'in', ('draft', 'sent')), ('locked', '=', False), ('validity_date', '>=', hoy),
            ('validity_date', '<=', hoy + timedelta(days=DIAS_VENCE)), ('amount_total', '>', 0)],
            order='validity_date, id', limit=MAX_POR_TIPO * 2)
        salida = []
        Conversacion = self.env['dcasa.conversacion'].sudo()
        for orden in ordenes:
            partner = orden.partner_id.commercial_partner_id if orden.partner_id.parent_id else orden.partner_id
            clave = f'vence:orden:{orden.id}'
            if clave in ctx['suprimidas']:
                continue
            lead = self._abierta(orden.opportunity_id)
            conv = self._chat_para_proponer(orden.opportunity_id.dcasa_conversacion_ids if orden.opportunity_id
                                            else Conversacion) \
                or self._chat_para_proponer(Conversacion.search([('partner_id', '=', partner.id)], limit=5))
            if not conv or not self._cliente(partner, ctx, conv) or self._ocupado(ctx, partner, conv):
                continue
            if self._juan_esta_por_escribir(conv, ctx):
                continue   # si Juan está por escribirle, se le deja
            usuario = self._para_quien(ctx, orden.user_id, orden.opportunity_id.user_id, conv.asignada_a)
            vence_hoy = orden.validity_date == hoy
            cuando = self.env._('hoy') if vence_hoy else self.env._('mañana')
            motivo = self.env._('Su cotización %(n)s vence %(cuando)s y no la ha confirmado.', n=orden.name,
                                cuando=cuando)
            if not R.ventana_abierta(conv.canal, conv.ultimo_mensaje_cliente, ctx['ahora']):
                salida += self._llamar_o_seguir_qr(conv, partner, usuario, lead, ctx, motivo, orden)
                continue
            self._ocupar(ctx, partner, conv)
            sin_nombre, sin_correo, falta = self._faltan_datos(partner, conv, ctx)
            valores = self._valores(partner, conv, lead, orden)
            valores['que_falta'] = R.que_falta(sin_nombre, sin_correo)
            salida.append(self._base(
                'vence', clave, ctx, vence_hoy=vence_hoy,
                temperatura=lead.dcasa_temperatura or False, usuario_id=usuario.id or False, lead_id=lead.id or False,
                conversacion_id=conv.id, partner_id=partner.id, orden_id=orden.id,
                titulo=self.env._('Recuérdale su cotización (vence %s)', cuando),
                motivo=motivo + (self.env._(' Además, %s.', falta) if falta else '') + self._nota_de_juan(conv, ctx),
                plantilla='cotizacion_por_vencer', pide_datos=bool(sin_nombre or sin_correo),
                datos={'valores': valores, 'vence_el': fields.Date.to_string(orden.validity_date)}))
        return salida

    # ------------------------------------------------------------------
    # 3 y 4. Escribirle y pedir sus datos
    # ------------------------------------------------------------------

    @api.model
    def _escribir_y_pedir_datos(self, leads, ctx):
        ahora = ctx['ahora']
        tibias = leads.filtered(lambda lead: lead.dcasa_temperatura in (CRM.TIBIO, CRM.CALIENTE))
        para_hoy = set(self.env['crm.lead'].sudo()._search(
            Domain(self.env['crm.lead']._dcasa_dominio_para_hoy()) & Domain('id', 'in', tibias.ids)))
        salida = []
        for lead in tibias:
            conv = self._chat_para_proponer(lead.dcasa_conversacion_ids)
            partner = lead.partner_id or conv.partner_id
            if not conv or not self._cliente(partner, ctx, conv) or self._ocupado(ctx, partner, conv):
                continue
            if conv.estado == 'humano' and conv.ultimo_mensaje_autor == 'cliente':
                continue   # le está esperando a una persona: eso es «contestar»
            if conv.estado != 'humano' and conv.ultimo_mensaje_cliente \
                    and ahora - conv.ultimo_mensaje_cliente < timedelta(hours=HORAS_EN_CURSO):
                continue   # Juan está conversando con él ahora mismo: nadie se mete
            if self._juan_esta_por_escribir(conv, ctx):
                continue   # Juan está por mandarle su seguimiento (o ya lo está mandando): se le deja
            if f'escribir:lead:{lead.id}' in ctx['suprimidas']:
                continue   # alguien descartó (o acaba de aprobar) escribirle: tampoco se le piden datos aparte
            sin_nombre, sin_correo, falta = self._faltan_datos(partner, conv, ctx)
            pide = sin_nombre or sin_correo
            toca_escribir = lead.id in para_hoy
            if not toca_escribir and (not pide or f'pedir_datos:partner:{partner.id}' in ctx['suprimidas']):
                continue
            usuario = self._para_quien(ctx, lead.user_id, conv.asignada_a)
            temperatura = lead.dcasa_temperatura
            nivel = CRM.NOMBRE_TEMPERATURA.get(temperatura, '').lower()
            if not R.ventana_abierta(conv.canal, conv.ultimo_mensaje_cliente, ahora):
                if toca_escribir:
                    salida += self._llamar_o_seguir_qr(conv, partner, usuario, lead, ctx, self.env._(
                        'Está %(nivel)s y nadie del equipo le ha escrito en 24 horas', nivel=nivel))
                continue
            self._ocupar(ctx, partner, conv)
            orden = lead.order_ids.filtered(lambda o: o.state in ('draft', 'sent'))[:1]
            valores = self._valores(partner, conv, lead, orden)
            valores['que_falta'] = R.que_falta(sin_nombre, sin_correo)
            comun = {'temperatura': temperatura, 'usuario_id': usuario.id or False, 'lead_id': lead.id,
                     'conversacion_id': conv.id, 'partner_id': partner.id, 'orden_id': orden.id or False,
                     'pide_datos': bool(pide), 'datos': {'valores': valores}}
            if toca_escribir:
                plantilla = ('seguimiento_cotizacion' if orden else
                             'seguimiento_cuando' if valores['para_cuando'] else 'seguimiento_interes')
                motivo = self.env._('Está %(nivel)s (%(por_que)s) y nadie del equipo le ha escrito en 24 horas.',
                                    nivel=nivel, por_que=lead.dcasa_temperatura_motivo or nivel)
                salida.append(self._base(
                    'escribir', f'escribir:lead:{lead.id}', ctx, plantilla=plantilla,
                    titulo=self.env._('Escríbele: está %s', nivel),
                    motivo=motivo + (self.env._(' Además, %s: el mensaje le pide sus datos.', falta) if pide else '')
                    + self._nota_de_juan(conv, ctx),
                    **comun))
            else:
                salida.append(self._base(
                    'pedir_datos', f'pedir_datos:partner:{partner.id}', ctx, plantilla='pedir_datos',
                    titulo=self.env._('Pídele sus datos: está %s', nivel),
                    motivo=self.env._('Está %(nivel)s y %(falta)s. Con su nombre y su correo se le puede avisar de '
                                      'promociones, del programa Socios y de su cumpleaños.', nivel=nivel, falta=falta)
                    + self._nota_de_juan(conv, ctx),
                    **comun))
        return salida

    # ------------------------------------------------------------------
    # 5. Guardar sus datos (lo que el cliente contestó)
    # ------------------------------------------------------------------

    @api.model
    def _chats_con_datos(self, ctx):
        """``(pedidos, chats)``: cuándo se le pidieron los datos en cada chat (Sofía, una vendedora o Juan) y si se le
        pidió también su cumpleaños (``{chat: (cuando, cumple)}``), y los chats donde puede haber datos que el cliente
        escribió."""
        Mensaje = self.env['dcasa.mensaje'].sudo()
        desde = ctx['ahora'] - timedelta(days=DIAS_DATOS)
        # Los pedidos, en los días de Ajustes («no volver a pedir sus datos en»), si son más.
        pedidos_desde = min(desde, ctx['ahora'] - timedelta(days=ctx['ajustes'].sofia_dias_datos or DIAS_DATOS))
        pedidos = {}
        for fila in Mensaje.search_read([
                ('autor', 'in', ('vendedora', 'bot')), ('tipo', '=', 'mensaje'), ('ts', '>=', pedidos_desde),
                ('estado_envio', 'not in', ('programado', 'fallido')),
                '|', '|', '|', '|', ('texto', 'ilike', 'nombre'), ('texto', 'ilike', 'apellido'),
                ('texto', 'ilike', 'correo'), ('texto', 'ilike', 'mail'), ('texto', 'ilike', 'cumplea')],
                ['conversacion_id', 'ts', 'texto'], order='ts desc', limit=MAX_PEDIDOS_DE_DATOS):
            if R.pide_datos(fila['texto']):
                pedidos.setdefault(fila['conversacion_id'][0], (fila['ts'], R.pide_el_cumple(fila['texto'])))
        claros = Mensaje.search_read([
            ('autor', '=', 'cliente'), ('tipo', '=', 'mensaje'), ('tiene_sensible', '=', False), ('ts', '>=', desde),
            '|', '|', '|', '|', ('texto', 'ilike', '@'), ('texto', 'ilike', 'llamo'), ('texto', 'ilike', 'nombre'),
            ('texto', 'ilike', 'cumpl'), ('texto', 'ilike', 'nac')],
            ['conversacion_id'], order='ts desc', limit=MAX_MENSAJES_CON_DATOS)
        chats = set(pedidos) | {fila['conversacion_id'][0] for fila in claros}
        return pedidos, sorted(chats, reverse=True)

    @api.model
    def _datos_del_chat(self, conv, pedido, ctx, correos_del_equipo=()):
        """Lo que el cliente escribió en ese chat (``{nombre, correo, cumple}``). Su respuesta a quien le pidió sus
        datos (sus primeros mensajes después del pedido, o uno con su correo, hasta 48 horas después) se lee con más
        soltura (una línea que es solo un nombre); lo demás, solo frases claras. La gente contesta en varios mensajes:
        «Hola buenas tardes», «Ana Pérez», su correo (caso real del 2026-11-05)."""
        mensajes = self.env['dcasa.mensaje'].sudo().search_read([
            ('conversacion_id', '=', conv.id), ('autor', '=', 'cliente'), ('tipo', '=', 'mensaje'),
            ('tiene_sensible', '=', False), ('ts', '>=', ctx['ahora'] - timedelta(days=DIAS_DATOS))],
            ['texto', 'ts'], order='ts desc, id desc', limit=MAX_MENSAJES_POR_CHAT)
        cuando, pidio_el_cumple = pedido or (None, False)
        respuestas = [fila for fila in mensajes
                      if cuando and cuando <= fila['ts'] <= cuando + timedelta(hours=HORAS_PARA_CONTESTAR)]
        # vienen del más nuevo al más viejo: las primeras respuestas son las últimas de la lista
        primeras = {fila['id'] for fila in respuestas[-RESPUESTAS_AL_PEDIDO:]}
        leidos = []
        for fila in mensajes:
            texto = fila['texto'] or ''
            contesta = fila in respuestas and (fila['id'] in primeras or '@' in texto)
            leidos.append((texto, contesta, contesta and pidio_el_cumple))
        return R.datos_en(leidos, correos_del_equipo)

    @api.model
    def _guardar_datos(self, ctx):
        """Los datos que el cliente contestó y su ficha no tiene: UNA tarjeta con todo («Guarda sus datos»).

        Nunca crea fichas ni pisa un dato bueno: el nombre solo si el de la ficha no sirve (un emoji, una frase, solo
        un nombre) y el nuevo es mejor; el correo solo si falta y no es de otra ficha (si lo es, la tarjeta lo dice
        para que Gerencia las una); el cumpleaños solo si falta."""
        pedidos, chats = ctx['pedidos_en_chat'], ctx['chats_con_datos']
        correos_del_equipo = self.env['res.partner']._dcasa_correos_del_equipo()
        salida, vistos = [], set()
        for conv in self.env['dcasa.conversacion'].sudo().browse(chats):
            partner = conv.partner_id
            clave = f'guardar_datos:partner:{partner.id}'
            # La ficha de una empresa no recibe el nombre, el correo ni el cumpleaños de la persona que escribe.
            if not partner or partner.is_company or partner.id in vistos or clave in ctx['suprimidas'] \
                    or not self._cliente(partner, ctx, conv):
                continue
            provisionales = self._provisionales(conv)
            faltan = {'nombre': bool(R.falta_el_nombre(partner.name, provisionales)),
                      'correo': R.falta_el_correo(partner.email), 'cumple': not partner.dcasa_cumple}
            if not any(faltan.values()):
                continue
            datos = self._datos_del_chat(conv, pedidos.get(conv.id), ctx, correos_del_equipo)
            campos, aviso = {}, ''
            if faltan['nombre'] and R.mejora_el_nombre(partner.name, datos.get('nombre'), provisionales):
                campos['nombre'] = datos['nombre']
            if faltan['correo'] and datos.get('correo'):
                llave = claves.llave_correo(datos['correo'])
                otra = llave and partner._dcasa_otra_ficha('correo', llave)
                if otra:
                    aviso = self.env._(
                        'El correo %(correo)s ya es de «%(otra)s»: si es la misma persona, Gerencia las une en '
                        'Posibles duplicados.', correo=datos['correo'], otra=otra.display_name)
                else:
                    campos['correo'] = datos['correo']
            if faltan['cumple'] and datos.get('cumple'):
                campos['cumple'] = datos['cumple']
            if not campos:
                continue
            vistos.add(partner.id)
            lead = self._abierta(conv.oportunidad_id)
            usuario = self._para_quien(ctx, conv.oportunidad_id.user_id, conv.asignada_a)
            partes = [campos.get('nombre'), campos.get('correo'),
                      self.env._('cumpleaños %s', R.cumple_para_mostrar(campos['cumple'])) if 'cumple' in campos
                      else None]
            salida.append(self._base(
                'guardar_datos', clave, ctx, temperatura=lead.dcasa_temperatura or False,
                usuario_id=usuario.id or False, lead_id=lead.id or False, conversacion_id=conv.id,
                partner_id=partner.id, titulo=self.env._('Guarda sus datos: %s', ' · '.join(p for p in partes if p)),
                motivo=self.env._('Los escribió en el chat y su ficha no los tiene. Revísalos antes de guardar.'),
                datos={'campos': campos, 'aviso': aviso,
                       'antes': {'nombre': partner.name or '', 'correo': partner.email or '',
                                 'cumple': partner.dcasa_cumple or ''}}))
        return salida

    # ------------------------------------------------------------------
    # 7. Repartir (solo Gerencia)
    # ------------------------------------------------------------------

    @api.model
    def _repartir(self, leads, ctx):
        Reparto = self.env['dcasa.reparto']
        vendedoras = Reparto._vendedoras()
        equipo = Reparto._equipo(ctx['hoy'])
        disponibles = equipo.filtered('dcasa_disponible') or equipo
        dias = ctx['ajustes'].reparto_dias_misma_vendedora
        carga = {u.id: 0 for u in equipo}
        if equipo:
            for usuario, cuenta in self.env['crm.lead'].sudo()._read_group(
                    [('type', '=', 'opportunity'), ('active', '=', True), ('won_status', '=', 'pending'),
                     ('user_id', 'in', equipo.ids)], ['user_id'], ['__count']):
                carga[usuario.id] = cuenta
        salida = []
        for lead in leads:
            conv = lead.dcasa_conversacion_ids.filtered(lambda c: c.asignada_a in vendedoras)[:1]
            asignada = conv.asignada_a
            temperatura = lead.dcasa_temperatura
            if asignada and lead.user_id != asignada:
                if f'sincronizar:lead:{lead.id}' in ctx['suprimidas']:
                    continue
                antes = lead.user_id.name or self.env._('nadie')
                salida.append(self._base(
                    'sincronizar', f'sincronizar:lead:{lead.id}', ctx, temperatura=temperatura, lead_id=lead.id,
                    conversacion_id=conv.id, partner_id=(lead.partner_id or conv.partner_id).id or False,
                    destino_id=asignada.id,
                    titulo=self.env._('Pon a %s en la oportunidad', asignada.name),
                    motivo=self.env._('%(ella)s atiende su chat, pero la oportunidad dice «%(antes)s».',
                                      ella=asignada.name, antes=antes),
                    datos={'antes': lead.user_id.id or False}))
                continue
            if temperatura not in (CRM.TIBIO, CRM.CALIENTE) or self._vale_como_vendedora(lead.user_id, ctx):
                continue
            if not disponibles or f'asignar:lead:{lead.id}' in ctx['suprimidas']:
                continue
            conv = lead.dcasa_conversacion_ids[:1]
            destino, momento = Reparto._vendedora_de_siempre(conv, equipo, dias)
            if destino:
                razon = self.env._('Era su vendedora de siempre (lo atendió %s).', Reparto._hace_cuanto(momento))
            else:
                destino = disponibles.sorted(lambda u: (carga.get(u.id, 0), u.dcasa_turno, u.id))[0]
                razon = self.env._('Es quien lleva menos oportunidades abiertas (%s).', carga.get(destino.id, 0))
            carga[destino.id] = carga.get(destino.id, 0) + 1
            nivel = CRM.NOMBRE_TEMPERATURA.get(temperatura, '').lower()
            salida.append(self._base(
                'asignar', f'asignar:lead:{lead.id}', ctx, temperatura=temperatura, lead_id=lead.id,
                conversacion_id=conv.id or False, partner_id=(lead.partner_id or conv.partner_id).id or False,
                destino_id=destino.id, titulo=self.env._('Dásela a %s', destino.name),
                motivo=self.env._('Está %(nivel)s y no tiene vendedora. %(razon)s', nivel=nivel, razon=razon),
                datos={'antes': lead.user_id.id or False}))
        return salida

    # ------------------------------------------------------------------
    # Guardar: poner al día las propuestas pendientes
    # ------------------------------------------------------------------

    @api.model
    def _guardar(self, candidatas, corrida, ctx):
        """Crea las nuevas, pone al día las que siguen y deja «ya no hacía falta» las que no. Devuelve las cuentas."""
        Propuesta = self.env['dcasa.sofia.propuesta'].sudo()
        ahora = ctx['ahora']
        pendientes = {p.clave: p for p in Propuesta.search([('estado', '=', 'pendiente')])}
        # Las más urgentes primero; por tipo, solo hasta el tope (el resto se cuenta, no se esconde en silencio).
        candidatas.sort(key=lambda c: (-c['prioridad'], -int(c.get('temperatura') or 0)))
        por_tipo, vistas, quedan = {}, set(), []
        siguen = set()
        for c in candidatas:
            if c['clave'] in vistas or c['clave'] in ctx['suprimidas']:
                continue
            vistas.add(c['clave'])
            por_tipo[c['tipo']] = por_tipo.get(c['tipo'], 0) + 1
            if por_tipo[c['tipo']] > MAX_POR_TIPO:
                ctx['omitidas'][c['tipo']] = ctx['omitidas'].get(c['tipo'], 0) + 1
                if c['clave'] in pendientes:
                    siguen.add(pendientes[c['clave']].id)   # sigue haciendo falta: no se marca «ya no hacía falta»
                continue
            quedan.append(c)
        nuevas = 0
        for c in quedan:
            valores = dict(c)
            valores.setdefault('plantilla', False)
            valores.setdefault('pide_datos', False)
            for campo in ('usuario_id', 'lead_id', 'conversacion_id', 'partner_id', 'orden_id', 'destino_id'):
                valores.setdefault(campo, False)
            existente = pendientes.get(c['clave'])
            if existente:
                siguen.add(existente.id)
                cambios = self._cambios(existente, valores)
                if cambios:   # solo lo que cambió: menos choques con quien la está aprobando
                    existente.write(cambios)
                continue
            try:
                # Otra revisión (de una foto de la base anterior) pudo crearla un instante antes: no es un error.
                with self.env.cr.savepoint():
                    Propuesta.create({**valores, 'corrida_id': corrida.id})
                nuevas += 1
            except UniqueViolation:
                _logger.info('Sofía: la propuesta %s ya la había creado otra revisión.', c['clave'])
        sobran = Propuesta.browse([p.id for p in pendientes.values() if p.id not in siguen])
        if sobran:
            sobran._resolver('vencida', self.env._('Ya no hacía falta en la revisión de %s.',
                                                   self.env['dcasa.reparto']._hace_cuanto(ahora)))
        resumen = {}
        for c in quedan:
            resumen[c['tipo']] = resumen.get(c['tipo'], 0) + 1
        return {'total': len(quedan), 'nuevas': nuevas, 'vencidas': len(sobran), 'resumen': resumen}

    @api.model
    def _cambios(self, propuesta, valores):
        """Los campos de ``valores`` que difieren de lo que ya tiene la propuesta."""
        cambios = {}
        for campo, valor in valores.items():
            actual = propuesta[campo]
            if propuesta._fields[campo].type == 'many2one':
                actual = actual.id or False
            if actual != valor and not (not actual and not valor):
                cambios[campo] = valor
        return cambios

    # ------------------------------------------------------------------
    # El mensaje que se propone
    # ------------------------------------------------------------------

    @api.model
    def _texto(self, propuesta, quien, textos=None):
        """El mensaje de una propuesta, armado con las plantillas vigentes y el nombre de quien lo enviará."""
        if propuesta.tipo not in CON_MENSAJE or not propuesta.plantilla:
            return ''
        textos = textos if textos is not None else self.env['dcasa.sofia.plantilla']._textos()
        valores = dict((propuesta.datos or {}).get('valores') or {})
        valores['vendedora'] = nombre_de_pila(quien)
        texto = R.rellenar(textos.get(propuesta.plantilla, ''), valores)
        if propuesta.tipo == 'seguir_qr':
            # Lo que de verdad sale: el primer mensaje por el otro número siempre dice cómo dejar de recibir.
            return Q.con_frase_de_baja(texto)
        if propuesta.pide_datos and propuesta.tipo != 'pedir_datos' and textos.get('posdata_datos'):
            texto = f"{texto}\n\n{R.rellenar(textos['posdata_datos'], valores)}"
        return texto
