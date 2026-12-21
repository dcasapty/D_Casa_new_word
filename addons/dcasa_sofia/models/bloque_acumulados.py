"""«Asignar en bloque»: los ACUMULADOS (pedido del dueño, 2026-12-20).

«Esos 6000 casos son todos estos meses que se han ido acumulando clientes y que nadie le pudo dar seguimiento»: además
de las propuestas de Sofía (``bloque.py``), el mismo reparto alcanza a las oportunidades que nadie sigue. Se pide con
``tipos = ['acumulados']`` (aparte, nunca de fábrica) y usa la misma maquinaria: primero simula, lotes de ``LOTE``, el
cron que sigue en segundo plano y el trabajo guardado en ``dcasa_sofia.asignar_bloque_trabajo``.

**Qué es un acumulado.** Una oportunidad del CRM abierta (ni ganada ni perdida ni archivada) que nació de una
conversación y que nadie sigue: ni quien atiende su conversación, ni la vendedora de su última cotización o pedido, ni
la de la oportunidad son una vendedora de verdad (equipo de ventas, interna, activa, que no sea Juan ni un asistente
de IA), y que no está ni estuvo en la Zona de Ataque.

**Qué pasa con cada oportunidad** (en este orden; todo se cuenta):

1. Ya está en la Zona (caso abierto) o ya pasó por ella (caso cerrado): no se toca.
2. Tiene vendedora de verdad (chat, última cotización u oportunidad): **se queda con ella**, sin cambiarle nada.
3. No se toca, con su porqué: sin ficha de cliente, alguien del equipo, «No contactar», ya compró (una factura
   pagada: el mismo «ya compró» de los seguimientos de Juan), sin celular, o con movimiento en los últimos
   ``dias_sin_movimiento`` días (si se pide).
4. Repetidos por celular: un solo caso por cliente. Si ese celular ya está en la Zona o ya tiene vendedora en otra
   oportunidad, no se toca; si hay varias oportunidades del mismo celular, va la más nueva.
5. Lo que queda va al **destino**: la Zona de Ataque (se abre su caso y le toca a quien diga el turno de la Zona) o
   una persona. Si esa persona trabaja la Zona (Hillary), se abre su caso a SU nombre y la oportunidad queda con ella;
   si es una vendedora, la oportunidad (y el chat con una persona que nadie atiende) quedan con ella, como en
   ``bloque.py``.

Simular cuenta TODO en una sola pasada (unas pocas consultas para miles de oportunidades, nada por registro) y no
escribe nada. ``limite``: cuántos clientes van al destino como máximo (los demás quedan para otra vuelta); van primero
las oportunidades más nuevas.
"""
import logging
import time
from datetime import timedelta

from markupsafe import escape
from psycopg2.errors import LockNotAvailable

from odoo import api, fields, models
from odoo.addons.dcasa_contactos.models import claves
from odoo.exceptions import UserError
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY
from odoo.tools import SQL

from . import bloque as B

_logger = logging.getLogger(__name__)

MAX_DIAS = 3650
MAX_MUESTRA = 10   # cuántos de los que irían al destino se listan al simular


class SofiaBloqueAcumulados(models.AbstractModel):
    _inherit = 'dcasa.sofia'

    # ------------------------------------------------------------------
    # El plan: qué pasaría con cada oportunidad (solo lee)
    # ------------------------------------------------------------------

    @api.model
    def _acum_dominio(self, hasta_id=None):
        dominio = [('type', '=', 'opportunity'), ('active', '=', True), ('won_status', '=', 'pending'),
                   ('dcasa_conversacion_ids', '!=', False)]
        if hasta_id:
            dominio.append(('id', '<=', hasta_id))
        return dominio

    @api.model
    def _acum_casos_de_la_zona(self):
        """``(oportunidades y fichas con caso abierto, con caso cerrado, fichas con caso abierto)``; vacío sin la
        Zona instalada."""
        abiertos, cerrados, fichas = set(), set(), set()
        if 'dcasa.za.caso' not in self.env:
            return abiertos, cerrados, fichas
        for caso in self.env['dcasa.za.caso'].sudo().search_read([], ['partner_id', 'lead_id', 'abierto'], load=None):
            destino = abiertos if caso['abierto'] else cerrados
            if caso['lead_id']:
                destino.add(('l', caso['lead_id']))
            if caso['partner_id']:
                destino.add(('p', caso['partner_id']))
                if caso['abierto']:
                    fichas.add(caso['partner_id'])
        return abiertos, cerrados, fichas

    @api.model
    def _acum_ya_compraron(self, comerciales):
        """Las fichas comerciales con una factura de cliente pagada (``res.partner._dcasa_conv_ya_compro``), en una
        sola consulta."""
        if not comerciales:
            return set()
        grupos = self.env['account.move'].sudo()._read_group([
            ('move_type', '=', 'out_invoice'), ('state', '=', 'posted'),
            ('payment_state', 'in', ('paid', 'in_payment')), ('commercial_partner_id', 'in', list(comerciales))],
            ['commercial_partner_id'])
        return {ficha.id for (ficha,) in grupos}

    @api.model
    def _acum_datos(self, hasta_id=None):
        """Todo lo que hace falta para decidir, en unas pocas consultas (nada por registro): las oportunidades (la más
        nueva primero), sus chats, las fichas, la vendedora de la última cotización, quién ya compró y la Zona."""
        leads = self.env['crm.lead'].sudo().search_read(
            self._acum_dominio(hasta_id), ['user_id', 'partner_id', 'create_date'], order='id desc', load=None)
        chats = {}
        for conv in self.env['dcasa.conversacion'].sudo().search_read(
                [('oportunidad_id', 'in', [fila['id'] for fila in leads])],
                ['oportunidad_id', 'canal', 'id_externo', 'partner_id', 'asignada_a', 'ultima_actividad',
                 'ultimo_mensaje_cliente'], order='id desc', load=None) if leads else ():
            chats.setdefault(conv['oportunidad_id'], []).append(conv)
        abiertos, cerrados, fichas_en_zona = self._acum_casos_de_la_zona()
        ids_fichas = {fila['partner_id'] for fila in leads if fila['partner_id']} | fichas_en_zona
        ids_fichas.update(c['partner_id'] for lista in chats.values() for c in lista if c['partner_id'])
        fichas = {f['id']: f for f in self.env['res.partner'].sudo().with_context(active_test=False).search_read(
            [('id', 'in', list(ids_fichas))],
            ['commercial_partner_id', 'dcasa_no_contactar', 'dcasa_telefono_llave', 'dcasa_celular'], load=None)}
        comerciales = {f['commercial_partner_id'] for f in fichas.values() if f['commercial_partner_id']}
        return {'leads': leads, 'chats': chats, 'fichas': fichas, 'abiertos': abiertos, 'cerrados': cerrados,
                'celulares_en_zona': {ll for ll in (self._acum_llave(fichas.get(i)) for i in fichas_en_zona) if ll},
                'cotizacion': self._bloque_cotizaciones(list(comerciales)),
                'compraron': self._acum_ya_compraron(comerciales)}

    @api.model
    def _acum_llave(self, ficha, convs=()):
        """La llave del celular del cliente (``pa:60261919``): la de su ficha o, si no tiene, la de su WhatsApp."""
        llave = ficha and (claves.llave_telefono(ficha['dcasa_celular']) or ficha['dcasa_telefono_llave'])
        if not llave:
            llave = next((ll for ll in (claves.llave_telefono(c['id_externo']) for c in convs
                                        if (c['canal'] or '').startswith('whatsapp')) if ll), None)
        return llave or None

    @api.model
    def _acum_motivo(self, fila, convs, fichas_suyas, llave, datos, ctx, corte, dias):
        """Por qué esta oportunidad sin vendedora no se toca (o ``None``: va al destino si su celular no se repite)."""
        ficha = fichas_suyas[0] if fichas_suyas else None
        comercial = ficha and ficha['commercial_partner_id']
        if ({('l', fila['id'])} | {('p', f['id']) for f in fichas_suyas}) & datos['cerrados']:
            return self.env._('Ya pasó por la Zona de Ataque.')
        if not ficha:
            return self.env._('No tiene ficha de cliente.')
        if {ficha['id'], comercial} & ctx['equipo']:
            return self.env._('Es alguien del equipo, no un cliente.')
        if any(f['dcasa_no_contactar'] for f in fichas_suyas):
            return self.env._('Pidió que no lo contacten.')
        if comercial in datos['compraron']:
            return self.env._('Ya compró (tiene una venta pagada).')
        if not llave:
            return self.env._('No tiene celular.')
        if corte and max([c['ultima_actividad'] or c['ultimo_mensaje_cliente'] or fila['create_date']
                          for c in convs] or [fila['create_date']]) > corte:
            return self.env._('Tuvo movimiento en los últimos %s días.', dias)
        return None

    @api.model
    def _acum_plan(self, ctx, dias=None, hasta_id=None):
        """Qué pasaría con cada oportunidad abierta nacida de una conversación. Devuelve ``{total, max_id, suya:
        {usuario: n}, nada: {motivo: n}, casos: [(oportunidad, motivo)], destino: [oportunidades, la más nueva
        primero]}``."""
        datos = self._acum_datos(hasta_id)
        leads, fichas, validas = datos['leads'], datos['fichas'], ctx['vendedoras']
        plan = {'total': len(leads), 'max_id': leads[0]['id'] if leads else 0, 'suya': {}, 'nada': {}, 'casos': [],
                'destino': []}
        corte = fields.Datetime.now() - timedelta(days=dias) if dias else None

        def nada(fila, motivo):
            plan['nada'][motivo] = plan['nada'].get(motivo, 0) + 1
            if len(plan['casos']) < B.MAX_EN_LISTA:
                plan['casos'].append((fila['id'], motivo))

        celulares_con_vendedora, sueltos = set(), []
        for fila in leads:
            convs = datos['chats'].get(fila['id'], [])
            # La ficha de la oportunidad primero; después, las de sus chats (pueden ser distintas).
            suyas = [fichas[i] for i in dict.fromkeys([fila['partner_id'], *(c['partner_id'] for c in convs)])
                     if i in fichas]
            comercial = suyas[0]['commercial_partner_id'] if suyas else None
            llave = self._acum_llave(suyas[0] if suyas else None, convs)
            if ({('l', fila['id'])} | {('p', f['id']) for f in suyas}) & datos['abiertos']:
                nada(fila, self.env._('Ya está en la Zona de Ataque.'))
                continue
            de_cotizacion = datos['cotizacion'].get(comercial)
            suya = next((c['asignada_a'] for c in convs if c['asignada_a'] in validas), None) \
                or (de_cotizacion if de_cotizacion in validas else None) \
                or (fila['user_id'] if fila['user_id'] in validas else None)
            if suya:
                plan['suya'][suya] = plan['suya'].get(suya, 0) + 1
                if llave:
                    celulares_con_vendedora.add(llave)
                continue
            motivo = self._acum_motivo(fila, convs, suyas, llave, datos, ctx, corte, dias)
            if motivo:
                nada(fila, motivo)
            else:
                sueltos.append((fila, llave))
        vistos = set()
        for fila, llave in sueltos:   # un solo caso por celular: la oportunidad más nueva
            if llave in datos['celulares_en_zona']:
                nada(fila, self.env._('Repetido: ese celular ya está en la Zona de Ataque.'))
            elif llave in celulares_con_vendedora:
                nada(fila, self.env._('Repetido: ese celular ya tiene vendedora en otra oportunidad.'))
            elif llave in vistos:
                nada(fila, self.env._('Repetido: el mismo celular en otra oportunidad (va una sola).'))
            else:
                vistos.add(llave)
                plan['destino'].append(fila['id'])
        return plan

    # ------------------------------------------------------------------
    # Aplicar una
    # ------------------------------------------------------------------

    @api.model
    def _acum_aplicar_una(self, lead_id, ctx):
        """Manda una oportunidad acumulada al destino (con los permisos de quien aplica). Lanza ``UserError`` si ya no
        se puede."""
        try:
            with self.env.cr.savepoint(flush=False):
                self.env.cr.execute(SQL('SELECT id FROM crm_lead WHERE id = %s FOR UPDATE NOWAIT', lead_id))
        except LockNotAvailable:
            raise UserError(self.env._('Alguien más la está tocando en este momento.')) from None
        lead = self.env['crm.lead'].sudo().browse(lead_id)
        if not self._abierta(lead):
            raise UserError(self.env._('La oportunidad ya se cerró.'))
        convs = lead.dcasa_conversacion_ids
        partner = lead.partner_id or convs.partner_id[:1]
        destino, quien = ctx['destino'], self.env.user.name
        # La Zona marca estos casos «del acumulado» (Resultados › Entradas por mes); sin la Zona, la clave no se lee.
        marcado = self.with_context(dcasa_za_ingreso_tipo='acumulado')
        if destino['zona']:
            marcado._bloque_abrir_caso(lead, convs, partner, self.env._(
                'Asignar en bloque (acumulados): nadie le dio seguimiento; lo pasó %s.', quien))
            return
        usuario = destino['usuario']
        if ctx.get('destino_en_la_zona'):
            marcado._bloque_abrir_caso(lead, convs, partner, self.env._(
                'Asignar en bloque (acumulados): nadie le dio seguimiento; %(quien)s se lo dio a %(persona)s.',
                quien=quien, persona=usuario.name), persona=usuario)
        suya = self.env['crm.lead'].browse(lead_id).with_context(
            mail_auto_subscribe_no_notify=True, mail_activity_quick_update=True)
        if suya.user_id != usuario:
            antes = suya.user_id.name or self.env._('nadie')
            suya.write({'user_id': usuario.id})
            suya.message_post(body=escape(self.env._(
                'Asignar en bloque (acumulados): nadie le daba seguimiento; pasa de %(antes)s a %(ahora)s. Lo aplicó '
                '%(quien)s.', antes=antes, ahora=usuario.name, quien=quien)), subtype_xmlid='mail.mt_note')
        if ctx.get('destino_en_la_zona'):
            return   # el chat lo lleva la Zona con sus reglas
        for conv in convs.filtered(lambda c: c.estado == 'humano' and (not c.asignada_a or not c.asignada_a.active)):
            anterior = conv.asignada_a
            self.env['dcasa.conversacion'].browse(conv.id).write({'asignada_a': usuario.id})
            conv._registrar_asignacion_a_mano(usuario, anterior=anterior or None)

    # ------------------------------------------------------------------
    # La vuelta (primera pasada y cron)
    # ------------------------------------------------------------------

    @api.model
    def _acum_vuelta(self, cursor, hasta_id, tope, ctx, resumen, dias, segundos=None, lotes=None):
        """Aplica por lotes, de la oportunidad más nueva a la más vieja, desde ``cursor`` (la última que se revisó;
        vacío al empezar). El plan se vuelve a calcular en cada lote: lo que ya entró o cambió no se repite. Devuelve
        ``(cursor, tope que queda, cuántas quedan)``."""
        inicio = time.monotonic()
        clave = 'a_la_zona' if ctx['destino']['zona'] else 'a_la_elegida'
        quedan = 0
        while True:
            pendientes = [i for i in self._acum_plan(ctx, dias, hasta_id)['destino'] if not cursor or i < cursor]
            quedan = len(pendientes) if tope is None else min(len(pendientes), max(tope, 0))
            if not quedan or (lotes is not None and lotes <= 0) \
                    or (segundos is not None and time.monotonic() - inicio > segundos):
                break
            lote = pendientes[:min(B.LOTE, quedan)]
            for lead_id in lote:
                try:
                    with self.env.cr.savepoint():
                        self._acum_aplicar_una(lead_id, ctx)
                    resumen[clave] += 1
                except PG_CONCURRENCY_EXCEPTIONS_TO_RETRY:
                    raise
                except UserError as error:
                    self._acum_no_se_pudo(resumen, lead_id, str(error.args[0] if error.args else error))
                except Exception:   # noqa: BLE001 — lo de una no frena a las demás
                    _logger.exception('Sofía: asignar en bloque (acumulados) falló en la oportunidad %s; sigo.',
                                      lead_id)
                    resumen['errores'] += 1
                    self._acum_no_se_pudo(resumen, lead_id, self.env._('Error inesperado (quedó en el registro).'))
            cursor = lote[-1]
            if tope is not None:
                tope -= len(lote)
            if lotes is not None:
                lotes -= 1
            self._bloque_guardar_progreso(cursor, tope, resumen)
            self.env.invalidate_all()
        return cursor, tope, quedan

    @api.model
    def _acum_no_se_pudo(self, resumen, lead_id, motivo):
        resumen['sin_decidir'] += 1
        resumen['por_motivo'][motivo] = resumen['por_motivo'].get(motivo, 0) + 1
        if len(resumen['casos']) < B.MAX_EN_LISTA:
            resumen['casos'].append({'oportunidad': lead_id, 'por_que': motivo})

    # ------------------------------------------------------------------
    # Lo que se cuenta y lo que se devuelve
    # ------------------------------------------------------------------

    @api.model
    def _acum_resumen(self, plan):
        """El plan en el formato del resumen del bloque (lo que se guarda en el trabajo y se le dice a quien pide)."""
        resumen = self._bloque_resumen_vacio()
        nombres = {u.id: u.name for u in self.env['res.users'].sudo().with_context(active_test=False).browse(
            list(plan['suya']))}
        clientes = {lead.id: lead.partner_id.display_name or lead.name or ''
                    for lead in self.env['crm.lead'].sudo().browse([i for i, _motivo in plan['casos']])}
        resumen.update({
            'revisadas': plan['total'], 'sin_seguimiento': len(plan['destino']),
            'con_su_vendedora': sum(plan['suya'].values()),
            'por_vendedora': {nombres.get(uid, str(uid)): n for uid, n in plan['suya'].items()},
            'sin_decidir': sum(plan['nada'].values()), 'por_motivo': dict(plan['nada']),
            'casos': [{'oportunidad': i, 'cliente': clientes.get(i, ''), 'por_que': motivo}
                      for i, motivo in plan['casos']]})
        return resumen

    @api.model
    def _acum_salida(self, resumen, aplicar, quedan, ctx, extra=None):
        destino = ctx['destino']
        van = resumen['a_la_zona'] + resumen['a_la_elegida']
        mensaje = self.env._(
            '%(hace)s (acumulados): de %(total)s oportunidades abiertas, %(n)s que nadie seguía a %(destino)s; '
            '%(suya)s se quedan con su vendedora y %(nada)s no se tocan.',
            hace=self.env._('Hice') if aplicar else self.env._('Haría'), total=resumen['revisadas'], n=van,
            destino=destino['nombre'], suya=resumen['con_su_vendedora'], nada=resumen['sin_decidir'])
        salida = {
            'modo': 'aplicado' if aplicar else 'simulacion (no cambió nada)',
            'alcance': 'acumulados: oportunidades abiertas nacidas de una conversación',
            'mensaje': mensaje,
            'revisadas': resumen['revisadas'],
            'con_su_vendedora': {'total': resumen['con_su_vendedora'],
                                 'por_vendedora': dict(sorted(resumen['por_vendedora'].items(),
                                                              key=lambda x: -x[1]))},
            'sin_vendedora': {'destino': destino['nombre'], 'encontrados': resumen.get('sin_seguimiento', van),
                              'a_la_zona': resumen['a_la_zona'], 'a_la_vendedora_elegida': resumen['a_la_elegida']},
            'no_se_pudo_decidir': {'total': resumen['sin_decidir'],
                                   'por_motivo': dict(sorted(resumen['por_motivo'].items(), key=lambda x: -x[1])),
                                   'casos': resumen['casos'], 'nota': f'Se listan hasta {B.MAX_EN_LISTA}.'},
            'errores': resumen['errores'],
            'quedan': quedan,
        }
        if ctx['problema']:
            salida['problema'] = ctx['problema']
        salida.update(extra or {})
        return salida

    @api.model
    def _acum_muestra(self, plan):
        """Unos pocos de los que irían al destino (los más nuevos), para que quien simula vea de qué se trata."""
        leads = self.env['crm.lead'].sudo().browse(plan['destino'][:MAX_MUESTRA])
        return [{'oportunidad': lead.id, 'cliente': lead.partner_id.display_name or lead.name or '',
                 'creada': fields.Date.to_string(lead.create_date)} for lead in leads]

    # ------------------------------------------------------------------
    # Lo que llama ``_asignar_en_bloque``
    # ------------------------------------------------------------------

    @api.model
    def _acum_en_bloque(self, limite=None, aplicar=False, destino=None, dias=None):
        """Los acumulados. Sin ``aplicar`` solo simula (cuenta todo, no escribe). Con ``aplicar`` corre el primer lote
        aquí y deja lo demás al cron. Quien llama (``_asignar_en_bloque``) ya exigió Gerencia y validó ``limite``."""
        if dias is not None and (isinstance(dias, bool) or not isinstance(dias, int) or not 1 <= dias <= MAX_DIAS):
            raise UserError(self.env._('«dias_sin_movimiento» es un número entero de días, de 1 a %s.', MAX_DIAS))
        ctx = self._bloque_contexto(destino)
        trabajo = self._bloque_trabajo()
        en_curso = {}
        if trabajo:
            en_curso = {'ultimo_trabajo' if trabajo.get('terminado') else 'en_segundo_plano':
                        self._bloque_trabajo_legible(trabajo)}
        plan = self._acum_plan(ctx, dias)
        resumen = self._acum_resumen(plan)
        clave = 'a_la_zona' if ctx['destino']['zona'] else 'a_la_elegida'
        if not aplicar:
            resumen[clave] = min(len(plan['destino']), limite or len(plan['destino']))
            en_curso['muestra'] = self._acum_muestra(plan)
            return self._acum_salida(resumen, False, len(plan['destino']) - resumen[clave], ctx, en_curso)
        if ctx['problema']:
            raise UserError(ctx['problema'])
        if trabajo and not trabajo.get('terminado'):
            raise UserError(self.env._('Ya hay una asignación en bloque siguiendo en segundo plano: espera a que '
                                       'termine (la simulación dice cómo va).'))
        if not plan['destino']:
            return self._acum_salida(resumen, True, 0, ctx)
        cursor, tope, extra = None, limite, {}
        if self._bloque_candado():
            cursor, tope, quedan = self._acum_vuelta(None, plan['max_id'], limite, ctx, resumen, dias, lotes=1)
        else:
            extra['aviso'] = self.env._('Sofía estaba revisando el CRM en este momento: todo sigue en segundo plano.')
            quedan = min(len(plan['destino']), limite or len(plan['destino']))
        if quedan:
            self._bloque_encolar({
                'uid': self.env.uid, 'tipos': [B.ACUMULADOS],
                'destino': destino if destino not in (None, False) else B.ZONA, 'dias': dias,
                'desde_id': cursor, 'hasta_id': plan['max_id'], 'tope': tope, 'resumen': resumen,
                'empezo': fields.Datetime.to_string(fields.Datetime.now())})
            extra['en_segundo_plano'] = self.env._(
                'Quedan %(n)s: siguen solas en segundo plano (de a %(lote)s). Vuelve a pedir la simulación para ver '
                'cómo va.', n=quedan, lote=B.LOTE)
        return self._acum_salida(resumen, True, quedan, ctx, extra)
