"""Sofía pasa a la Zona a los clientes de la web que no tienen chat (docs/ZONA_DE_ATAQUE.md: «también entran los de
la web con intención de compra»).

El pase de ``sofia.py`` mira solo oportunidades con conversación. Aquí se mira lo que NO tiene chat: el formulario
del sitio web que dejó un teléfono, el carrito que quedó sin completar y el apartado sin cobrar (los carritos y
apartados son pedidos del sitio). Con un día sin movimiento y un celular de verdad, Sofía los pasa SOLA a la cola
(como con el chat) o los descarta con su porqué en su historial; no manda ningún mensaje: el primer mensaje sale
después por ``_dcasa_iniciar_en_qr`` con todos los frenos, igual que los demás (la base legal del libro dice que dejó
su teléfono en el sitio).

No pasa a quien pidió que no lo contacten, ni a empleados, ni a quien ya tiene un caso abierto o chat con Juan. Si una
vendedora trae al cliente en sus pendientes (tiene tareas en su oportunidad), se le deja.
"""
import logging
from datetime import timedelta

from odoo import api, fields, models
from odoo.addons.dcasa_contactos.models import claves
from odoo.addons.dcasa_conversaciones.models import celulares
from odoo.addons.dcasa_conversaciones.models import seguimiento_qr as Q
from odoo.exceptions import ValidationError
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY
from odoo.tools import html2plaintext

from . import reglas as R
from . import web_reglas as W
from .sofia import MAX_PASES_POR_REVISION

_logger = logging.getLogger(__name__)


class SofiaZonaWeb(models.AbstractModel):
    _inherit = 'dcasa.sofia'

    @api.model
    def _antes_de_proponer(self, leads, ctx):
        ultimo = self.env['dcasa.za.caso'].sudo().search([], order='id desc', limit=1).id or 0
        super()._antes_de_proponer(leads, ctx)
        if self._za_activa(ctx):
            self._za_pasar_web(ctx)
        self._za_avisar_los_pasados(ultimo)

    @api.model
    def _za_avisar_los_pasados(self, desde_id):
        """Cuando Sofía pasó clientes a la cola de una persona (los de esta revisión, con chat o de la web), se lo dice
        por Telegram: cuántos, UNA VEZ POR DÍA para cada persona (la primera revisión del día que le pase alguno). Es un
        extra: nunca hace fallar la revisión de Sofía."""
        try:
            Caso = self.env['dcasa.za.caso'].sudo()
            nuevos = Caso.search([('id', '>', desde_id), ('ingreso_por', '=', 'sofia'), ('abierto', '=', True)])
            if not nuevos:
                return
            hoy = fields.Date.to_string(self.env['dcasa.za.lote']._hoy())
            Param = self.env['ir.config_parameter'].sudo()
            for persona in nuevos.persona_id:
                clave = f'dcasa_zona_ataque.aviso_pase.{persona.id}'
                if Param.get_param(clave) == hoy:
                    continue
                cuantos = len(nuevos.filtered(lambda c, persona=persona: c.persona_id == persona))
                texto = self.env._('📥 Sofía pasó %(cuantos)s a tu cola de la Zona de Ataque. Míralos en CRM › Zona de '
                                   'Ataque.', cuantos=self.env._('1 cliente') if cuantos == 1 else self.env._(
                                       '%s clientes', cuantos))
                if Caso._za_avisar_a(persona, texto):
                    Param.set_param(clave, hoy)
        except PG_CONCURRENCY_EXCEPTIONS_TO_RETRY:
            raise
        except Exception:   # noqa: BLE001 — el aviso es un extra
            _logger.warning('Zona de Ataque: no se pudo avisar de los clientes que Sofía pasó.', exc_info=True)

    # ------------------------------------------------------------------
    # Quiénes podrían pasar
    # ------------------------------------------------------------------

    @api.model
    def _za_pasar_web(self, ctx):
        """Pasa a la Zona (o descarta, con su porqué) a los clientes de la web sin chat que cumplen la regla."""
        ajustes_za = self.env['dcasa.za.ajustes'].obtener()
        Propuesta = self.env['dcasa.sofia.propuesta'].sudo()
        previos = {}
        for caso in self.env['dcasa.za.caso'].sudo().search([('abierto', '=', False)], order='id'):
            fin = caso.cerrado_en or caso.perdido_en
            if fin:
                previos[caso.partner_id.id] = max(previos.get(caso.partner_id.id, fin), fin)
        candidatos = self._za_candidatos_web(ctx, ajustes_za, previos)
        claves_ = [f['clave'] for f in candidatos]
        ya_decididas = set(Propuesta.search([('tipo', '=', 'pasar_za'), ('clave', 'in', claves_)]).mapped('clave')) \
            if claves_ else set()
        pasados = 0
        for i, fila in enumerate(f for f in candidatos if f['clave'] not in ya_decididas):
            try:
                with self.env.cr.savepoint():
                    pasados += 1 if self._za_resolver_web(fila, ctx, ajustes_za) else 0
            except Exception:   # noqa: BLE001 — lo de un cliente nunca tumba la revisión
                _logger.exception('Zona de Ataque: no pude decidir qué hacer con %s', fila['clave'])
                ctx['omitidas']['errores'] = ctx['omitidas'].get('errores', 0) + 1
            if pasados >= MAX_PASES_POR_REVISION:
                ctx['omitidas']['pasar_za_web'] = len(candidatos) - i - 1
                break

    @api.model
    def _za_candidatos_web(self, ctx, ajustes_za, previos):
        """Los hechos de cada cliente de la web sin chat que podría pasar (formularios, carritos y apartados), de lo más
        reciente a lo más viejo, sin repetir al mismo cliente."""
        ahora = ctx['ahora']
        desde = ahora - timedelta(days=ajustes_za.dias_atras_maximo) if ajustes_za.dias_atras_maximo else None
        corte = ahora - timedelta(hours=W.HORAS_SIN_MOVIMIENTO)
        candidatos, vistos = [], set(ctx['za_partners'])
        abiertos = self.env['dcasa.za.caso'].sudo().search([('abierto', '=', True)])
        leads_abiertos = set(abiertos.lead_id.ids)
        for fila in (*self._za_leads_web(ctx, ajustes_za, corte, desde, leads_abiertos),
                     *self._za_pedidos_web(ctx, corte, desde)):
            partner = fila['partner']
            if partner and (partner.id in vistos or not self._cliente(partner, ctx)
                            or self._za_tiene_chat(partner)):
                continue
            previo = previos.get(partner.id) if partner else None
            if previo and fila['movimiento'] <= previo:
                continue   # ya pasó por la Zona y no ha vuelto a moverse
            if partner:
                vistos.add(partner.id)
            else:
                clave_celular = claves.llave_telefono(fila['celular'])
                if clave_celular in vistos:
                    continue
                vistos.add(clave_celular)
            candidatos.append(fila)
            if len(candidatos) >= W.MAX_CANDIDATOS_WEB:
                break
        return candidatos

    @api.model
    def _za_tiene_chat(self, partner):
        """¿Ya habló con nosotros por algún canal? Entonces es de los de chat (``sofia.py``), no de la web sin chat."""
        return bool(self.env['dcasa.conversacion'].sudo().search_count([('partner_id', '=', partner.id)], limit=1))

    @api.model
    def _za_leads_web(self, ctx, ajustes_za, corte, desde, leads_abiertos):
        """Los formularios del sitio (oportunidades o iniciativas sin ninguna conversación) con un celular de verdad."""
        Lead = self.env['crm.lead'].sudo()
        dominio = [('active', '=', True), ('won_status', '=', 'pending'), ('dcasa_conversacion_ids', '=', False),
                   ('dcasa_za_caso_id', '=', False), ('create_date', '<=', corte)]
        web = [('medium_id.name', 'ilike', 'website')]
        if 'visitor_ids' in Lead._fields:
            web = ['|', ('visitor_ids', '!=', False)] + web
        if desde:
            dominio.append(('create_date', '>=', desde))
        salida = []
        for lead in Lead.search(dominio + web, order='id desc', limit=W.MAX_CANDIDATOS_WEB):
            if lead.id in leads_abiertos:
                continue
            partner = lead.partner_id.sudo()
            celular = Q.celular_e164(partner.dcasa_celular, partner.phone, lead.phone)
            if not celular:
                continue
            if not partner:
                partner = self._za_ficha_existente(celular, lead.email_from)
            cotizacion = self._cotizacion_abierta(lead, ctx)
            textos = [lead.name or '', html2plaintext(lead.description or '')]
            salida.append({
                'clave': f'pasar_za:web:lead:{lead.id}', 'lead': lead, 'orden': cotizacion, 'partner': partner,
                'celular': celular, 'nombre': lead.contact_name or lead.partner_name or '', 'correo': lead.email_from,
                'movimiento': lead.create_date, 'horas': (ctx['ahora'] - lead.create_date).total_seconds() / 3600,
                'tiene_apartado': bool(partner and self._apartado(partner, lead, ctx)),
                'tiene_carrito': False, 'tiene_cotizacion': bool(cotizacion), 'textos': textos,
                'vendedora_lo_trae': bool(lead.activity_ids), 'senales': []})
        return salida

    @api.model
    def _za_pedidos_web(self, ctx, corte, desde):
        """Los carritos y apartados del sitio que quedaron sin completar: pedidos del sitio de alguien con ficha y
        celular. Sin ``website_sale`` (o sin los apartados) no hay nada."""
        Orden = self.env['sale.order'].sudo()
        if 'website_id' not in Orden._fields:
            return []
        publicos = self.env['website'].sudo().search([]).user_id.partner_id
        dominio = [('website_id', '!=', False), ('partner_id', 'not in', publicos.ids), ('amount_total', '>', 0),
                   ('write_date', '<=', corte)]
        if desde:
            dominio.append(('write_date', '>=', desde))
        carritos = Orden.search(dominio + [('state', '=', 'draft'), ('order_line', '!=', False)], order='id desc',
                                limit=W.MAX_CANDIDATOS_WEB)
        apartados = Orden.browse()
        if 'dcasa_apartado_vence' in Orden._fields:
            apartados = Orden.search(dominio + [('state', 'in', ('sent', 'sale')),
                                                ('dcasa_apartado_vence', '>=', ctx['hoy'])],
                                     order='id desc', limit=W.MAX_CANDIDATOS_WEB).filtered(
                lambda o: not o._dcasa_apartado_reclamado())
        salida = []
        for orden, es_apartado in [*((o, True) for o in apartados), *((o, False) for o in carritos - apartados)]:
            partner = orden.partner_id.sudo()
            celular = Q.celular_e164(partner.dcasa_celular, partner.phone)
            if not partner or not celular:
                continue
            salida.append({
                'clave': f'pasar_za:web:orden:{orden.id}', 'lead': self.env['crm.lead'], 'orden': orden,
                'partner': partner, 'celular': celular, 'nombre': partner.name, 'correo': partner.email,
                'movimiento': orden.write_date, 'horas': (ctx['ahora'] - orden.write_date).total_seconds() / 3600,
                'tiene_apartado': es_apartado, 'tiene_carrito': not es_apartado, 'tiene_cotizacion': False,
                'textos': [], 'vendedora_lo_trae': False, 'senales': []})
        return salida

    # ------------------------------------------------------------------
    # Decidir y pasar
    # ------------------------------------------------------------------

    @api.model
    def _za_resolver_web(self, fila, ctx, ajustes_za):
        """Decide con ``web_reglas.decidir_pase_web`` y, si toca, pasa (o descarta) dejándolo en el historial de Sofía.
        Devuelve si pasó."""
        senales = R.senales_en(fila['textos'], ajustes_za.senales_extra) if fila['textos'] else []
        decision, motivo, por_que = W.decidir_pase_web(
            horas_sin_movimiento=fila['horas'], tiene_apartado=fila['tiene_apartado'],
            tiene_carrito=fila['tiene_carrito'], tiene_cotizacion=fila['tiene_cotizacion'], senales=senales,
            lo_atiende_una_vendedora=fila['vendedora_lo_trae'])
        if decision == R.ESPERAR:
            return False
        lead, orden, ahora = fila['lead'], fila['orden'], ctx['ahora']
        partner = fila['partner']
        base = {
            'clave': fila['clave'], 'tipo': 'pasar_za', 'prioridad': 1, 'cola': 'ataque', 'usuario_id': False,
            'lead_id': lead.id or False, 'conversacion_id': False, 'orden_id': orden.id or False,
            'temperatura': lead.dcasa_temperatura or False, 'resuelta_por': False, 'resuelta_en': ahora,
            'corrida_id': ctx['corrida'].id if ctx.get('corrida') else False}
        Propuesta = self.env['dcasa.sofia.propuesta'].sudo()
        if decision == R.DESCARTAR:
            Propuesta.create({**base, 'partner_id': partner.id or False, 'estado': 'descartada',
                              'titulo': self.env._('No pasa a la Zona de Ataque'), 'motivo': por_que,
                              'resultado': self.env._('Sofía no lo pasó: %s', por_que)[:300],
                              'accion': 'descartar_za'})
            return False
        partner = partner or self._za_ficha_para_web(fila)
        caso = self.env['dcasa.za.caso']._abrir(
            partner, motivo, lead=lead or None, oficial=None, texto=por_que, desde=None, ingreso_por='sofia',
            origen='sofia', canal='sofia')
        self.env['dcasa.za.evento']._anotar(
            caso, 'nota', 'sofia', self.env._('Vino del sitio web sin chat: nunca escribió por WhatsApp.'), None)
        ctx['za_partners'].add(partner.id)
        Propuesta.create({**base, 'partner_id': partner.id, 'estado': 'aplicada',
                          'titulo': self.env._('Pasó a la Zona de Ataque'), 'motivo': por_que,
                          'resultado': self.env._('Sofía lo pasó a la Zona de Ataque (caso %s).', caso.id)[:300],
                          'accion': 'pasar_za'})
        return True

    @api.model
    def _za_ficha_existente(self, celular, correo):
        """La ficha que ya tiene ese celular (también la de alguien del equipo: así nunca se crea una ficha nueva con el
        número de un empleado) o, si no, ese correo; vacío si no hay."""
        Partner = self.env['res.partner']
        return Partner._dcasa_conv_buscar(celular) or Partner._dcasa_buscar_ficha(correo=correo)

    @api.model
    def _za_ficha_para_web(self, fila):
        """La ficha de un formulario que no traía cliente: la que ya tiene ese celular o ese correo, o una nueva con
        lo que escribió (sin tocar la oportunidad)."""
        Partner = self.env['res.partner'].sudo()
        ficha = self._za_ficha_existente(fila['celular'], fila['correo'])
        if ficha:
            return ficha
        tipo, valor = celulares.interpretar(fila['celular'])
        valores = {'name': ' '.join((fila['nombre'] or '').split())[:100]
                   or Partner._dcasa_conv_nombre_provisional(Q.CANAL_QR, fila['celular']),
                   'phone': celulares.para_mostrar(tipo, valor), 'dcasa_creado_por': 'zona'}
        contexto = Partner.with_context(mail_create_nolog=True, mail_create_nosubscribe=True, tracking_disable=True)
        correo = claves.llave_correo(fila['correo'])
        try:
            with self.env.cr.savepoint():
                return contexto.create({**valores, 'email': correo} if correo else valores)
        except ValidationError:   # su correo ya es de otra ficha o está mal escrito: se crea sin él
            return contexto.create(valores)

