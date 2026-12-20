"""«Asignar en bloque» (pedido del dueño y de Duet en el chat interno, 2026-12-20).

Las propuestas pendientes de «Darle una vendedora» (``asignar``), «Poner a su vendedora en la oportunidad»
(``sincronizar``) y «Llamarlo» (``llamar``) se resuelven todas de una vez, con la misma regla para cada cliente:

1. **Su vendedora de siempre**, buscada en este orden: quien atiende su conversación, la de su última cotización o
   pedido, la de su oportunidad. Solo cuenta una persona del equipo de ventas activa (usuaria interna, no archivada, ni
   del portal, ni un asistente de IA, ni Juan). Se queda con ella, elija lo que elija quien aprueba.
2. **Si no tiene** («huérfano»), va a donde diga quien aprueba (``destino``): a la **Zona de Ataque** (de fábrica:
   se le abre su caso en la cola de la Zona, como cuando Sofía lo pasa, para que le den seguimiento) o a **una
   vendedora** puntual (persona interna activa, no un asistente de IA). Si la Zona no está instalada o no tiene a nadie
   trabajando, o esa persona no sirve, no se hace NADA y se dice por qué.
3. **No se toca** (y se lista con su porqué): la oportunidad ya cerrada o sin oportunidad, la ficha de alguien del
   equipo, quien pidió que no lo contacten (al llamarlo o al pasarlo a la Zona, que le escribe), la de
   «asignar/sincronizar» a la que alguien ya le cambió la vendedora, y los casos dudosos: su conversación y su última
   cotización dicen dos vendedoras distintas (o, sin vendedora en el chat, la cotización y la oportunidad). Que la
   oportunidad diga otra cosa que el chat NO es dudoso: es justo lo que «Poner a su vendedora» corrige.

Qué hace con cada una (con los permisos de quien aprueba, que es de Gerencia):

* **Con una vendedora** (la suya o la elegida): la oportunidad pasa a ella (nota en su historial, sin correo de «te
  asignaron»), lo demás que Sofía tenía pendiente de esa oportunidad pasa a ella (como «Aprobar» en la pantalla) y, en
  «Llamarlo», la tarea de llamada queda para ella (si ya había una, se le pasa; si no, se crea como en la pantalla). El
  chat: solo si está con una persona y nadie lo atiende (o quien lo atendía ya no está), queda a su nombre; el chat que
  lleva Juan no se toca (es de Juan, como en «Aprobar»).
* **A la Zona**: se abre su caso (``dcasa.za.caso._abrir``, entra «por Gerencia», motivo «Nadie le dio seguimiento»;
  si ya tenía uno abierto, se usa ese). La oportunidad no cambia de vendedora.

La propuesta queda aprobada con la nota «En bloque: …». Sin ``aplicar`` solo simula: dice exactamente lo que haría y
no cambia nada. Para miles de propuestas: lotes de ``LOTE``, cada propuesta en su savepoint (una que falla no frena a
las demás) y lo que no cabe en la primera vuelta lo sigue un cron en segundo plano (``_cron_asignar_en_bloque``), solo
con lo que estaba pendiente en el momento de aprobar.
"""
import json
import logging
import time

from markupsafe import escape
from psycopg2.errors import LockNotAvailable

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import seguimiento_qr as Q
from odoo.exceptions import AccessError, UserError
from odoo.modules import module as modulo_odoo
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY
from odoo.tools import SQL, str2bool

from .ajustes import PARAM_BLOQUE_IA
from .motor import CANDADO
from .panel import GRUPO_GERENCIA, GRUPO_VENDEDORA

_logger = logging.getLogger(__name__)

TIPOS_BLOQUE = ('asignar', 'sincronizar', 'llamar')
ACUMULADOS = 'acumulados'   # los que nadie siguió (``bloque_acumulados.py``): se pide aparte, nunca de fábrica
ZONA = 'zona'
LOTE = 200                   # propuestas por vuelta (y la primera vuelta, la que corre al aprobar)
MAX_EN_LISTA = 30            # cuántos casos «no se pudo decidir» se listan con su porqué
SEGUNDOS_POR_CORRIDA = 90    # lo que trabaja el cron en cada pasada antes de soltar y volver a llamarse
PARAM_TRABAJO = 'dcasa_sofia.asignar_bloque_trabajo'
CRON = 'dcasa_sofia.ir_cron_sofia_asignar_bloque'
TAREA_LLAMAR = 'mail.mail_activity_data_call'
FUENTES = {'conversacion': 'atiende su conversación', 'cotizacion': 'su última cotización',
           'oportunidad': 'su oportunidad'}


class SofiaBloque(models.AbstractModel):
    _inherit = 'dcasa.sofia'

    # ------------------------------------------------------------------
    # Quién
    # ------------------------------------------------------------------

    @api.model
    def _bloque_es_ia(self, usuario):
        """¿Es Juan o un asistente de IA (un usuario agente de Brian)? ``dcasa_brian`` no es dependencia de Sofía: si
        está, su marca manda."""
        usuario = usuario.sudo()
        if usuario == self.env.ref('dcasa_conversaciones.user_juan', raise_if_not_found=False):
            return True
        es_agente = getattr(usuario, '_brian_es_agente', None)
        return bool(es_agente and es_agente())

    @api.model
    def _bloque_es_juan(self, usuario):
        return usuario.sudo() == self.env.ref('dcasa_conversaciones.user_juan', raise_if_not_found=False)

    @api.model
    def _bloque_ia_permitida(self):
        """«Los asistentes de IA de Gerencia pueden aplicar la asignación en bloque» (Ajustes de Juan › Sofía;
        encendido de fábrica por decisión del dueño, 2026-12-20: «Duet necesita todos los permisos para poder
        asignarlos»)."""
        valor = self.env['ir.config_parameter'].sudo().get_param(PARAM_BLOQUE_IA)
        return str2bool(valor or 'True', default=True)

    @api.model
    def _bloque_exigir_gerencia(self, aplicar=False):
        """Solo Gerencia. Juan (el asistente de los clientes), nunca. Aplicar: una persona de Gerencia o, con el
        interruptor encendido, un asistente de IA que tenga Gerencia de ventas (queda auditado en Brian y deja su
        resumen en el chat interno con su nombre)."""
        usuario = self.env.user
        if self._bloque_es_juan(usuario):
            raise AccessError(self.env._('Juan no asigna en bloque: es de Gerencia.'))
        if not usuario.has_group(GRUPO_GERENCIA):
            raise AccessError(self.env._('Asignar en bloque es de Gerencia.'))
        if aplicar and self._bloque_es_ia(usuario) and not self._bloque_ia_permitida():
            raise AccessError(self.env._('Un asistente de IA no aplica la asignación en bloque: la aprueba una '
                                         'persona de Gerencia (o Gerencia lo permite en Ajustes de Juan › Sofía).'))

    @api.model
    def _bloque_vendedoras(self):
        """Los ids de quienes cuentan como «su vendedora»: equipo de ventas, internas, activas, no IA."""
        usuarios = self.env['res.users'].sudo().search([
            ('active', '=', True), ('share', '=', False),
            ('all_group_ids', 'in', self.env.ref(GRUPO_VENDEDORA).ids)])
        return {u.id for u in usuarios if not self._bloque_es_ia(u)}

    @api.model
    def _bloque_destino(self, destino):
        """``({'zona': bool, 'usuario': res.users, 'nombre': str}, problema)``: a dónde van los que no tienen vendedora.
        ``destino``: «zona» (o vacío) o una persona (su número de usuario o su nombre). ``problema`` dice por qué no se
        puede (y entonces no se hace nada)."""
        Usuarios = self.env['res.users'].sudo()
        texto = str(destino if destino not in (None, False) else '').strip()
        if not texto or texto.lower() in (ZONA, 'zona de ataque', 'la zona'):
            nombre = self.env._('la Zona de Ataque')
            if 'dcasa.za.caso' not in self.env:
                return {'zona': True, 'usuario': Usuarios, 'nombre': nombre}, self.env._(
                    'La Zona de Ataque no está instalada en este sistema: no hice nada. Elige una vendedora como '
                    'destino.')
            if not Usuarios._za_personas():
                return {'zona': True, 'usuario': Usuarios, 'nombre': nombre}, self.env._(
                    'Nadie trabaja la Zona de Ataque ahora (ningún usuario activo con su rol): no hice nada.')
            return {'zona': True, 'usuario': Usuarios, 'nombre': nombre}, None
        if texto.isdigit():
            candidatas = Usuarios.browse(int(texto)).exists()
        else:
            candidatas = Usuarios.search([('active', '=', True), ('share', '=', False), ('name', 'ilike', texto)])
            exacta = candidatas.filtered(lambda u: (u.name or '').strip().lower() == texto.lower())
            candidatas = exacta or candidatas
        candidatas = candidatas.filtered(lambda u: u.active and not u.share and not self._bloque_es_ia(u))
        if len(candidatas) != 1:
            return {'zona': False, 'usuario': Usuarios, 'nombre': texto}, self.env._(
                '«%(texto)s» no es una sola persona del equipo (activa, interna y que no sea un asistente de IA): '
                'encontré %(n)s. No hice nada; escribe su nombre completo o su número de usuario.',
                texto=texto, n=len(candidatas))
        return {'zona': False, 'usuario': candidatas, 'nombre': candidatas.name}, None

    # ------------------------------------------------------------------
    # Decidir
    # ------------------------------------------------------------------

    @api.model
    def _bloque_dominio(self, tipos, desde_id=0, hasta_id=None):
        dominio = [('estado', '=', 'pendiente'), ('tipo', 'in', list(tipos)), ('id', '>', desde_id)]
        if hasta_id:
            dominio.append(('id', '<=', hasta_id))
        return dominio

    @api.model
    def _bloque_cotizaciones(self, fichas):
        """{ficha comercial: vendedora de su última cotización o pedido (no cancelado)}, en una sola consulta."""
        if not fichas:
            return {}
        self.env['sale.order'].flush_model(['partner_id', 'user_id', 'state', 'date_order'])
        self.env['res.partner'].flush_model(['commercial_partner_id'])
        self.env.cr.execute(SQL("""
            SELECT DISTINCT ON (p.commercial_partner_id) p.commercial_partner_id, o.user_id
              FROM sale_order o JOIN res_partner p ON p.id = o.partner_id
             WHERE p.commercial_partner_id = ANY(%s) AND o.state != 'cancel'
             ORDER BY p.commercial_partner_id, o.date_order DESC NULLS LAST, o.id DESC""", list(fichas)))
        return dict(self.env.cr.fetchall())

    @api.model
    def _bloque_no_se_toca(self, p, lead, ficha, no_contactar, equipo):
        """El porqué de no tocarla (o ``None``): lo que ya no aplica o no es de un cliente."""
        if not lead:
            return self.env._('No tiene oportunidad.')
        if not self._abierta(lead):
            return self.env._('La oportunidad ya se cerró.')
        if ficha and ficha.id in equipo:
            return self.env._('Es alguien del equipo, no un cliente.')
        if p.tipo == 'llamar' and no_contactar:
            return self.env._('Pidió que no lo contacten.')
        if p.tipo in ('asignar', 'sincronizar') and \
                (lead.user_id.id or False) != ((p.datos or {}).get('antes') or False):
            return self.env._('Alguien ya le cambió la vendedora.')
        return None

    @api.model
    def _bloque_decidir(self, propuestas, ctx):
        """``[{propuesta, que, usuario, fuente, motivo}]``: ``que`` es «suya», «zona», «elegida» (la vendedora que
        eligió quien aprueba para los huérfanos) o «nada»."""
        propuestas = propuestas.sudo()
        leads = propuestas.lead_id
        convs = propuestas.conversacion_id | leads.dcasa_conversacion_ids
        fichas = (propuestas.partner_id | leads.partner_id | convs.partner_id).commercial_partner_id
        cotizacion = self._bloque_cotizaciones(fichas.ids)
        validas, equipo, destino = ctx['vendedoras'], ctx['equipo'], ctx['destino']
        Usuarios = self.env['res.users'].sudo()
        salida = []
        for p in propuestas:
            lead = p.lead_id
            conv = p.conversacion_id or lead.dcasa_conversacion_ids[:1]
            ficha = (p.partner_id or lead.partner_id or conv.partner_id).commercial_partner_id
            no_contactar = p.partner_id.dcasa_no_contactar or conv.partner_id.dcasa_no_contactar

            def nada(motivo, p=p):
                return {'propuesta': p, 'que': 'nada', 'usuario': Usuarios, 'fuente': None, 'motivo': motivo}

            motivo = self._bloque_no_se_toca(p, lead, ficha, no_contactar, equipo)
            if motivo:
                salida.append(nada(motivo))
                continue
            de_conv = conv.asignada_a if conv.asignada_a.id in validas else Usuarios
            de_cot = Usuarios.browse(cotizacion.get(ficha.id) or [])
            de_cot = de_cot if de_cot.id in validas else Usuarios
            de_opp = lead.user_id if lead.user_id.id in validas else Usuarios
            dudoso = ''
            if de_conv and de_cot and de_conv != de_cot:
                dudoso = self.env._('Dudoso: su chat lo atiende %(a)s y su última cotización es de %(b)s.',
                                    a=de_conv.name, b=de_cot.name)
            elif not de_conv and de_cot and de_opp and de_cot != de_opp:
                dudoso = self.env._('Dudoso: su última cotización es de %(a)s y su oportunidad de %(b)s.',
                                    a=de_cot.name, b=de_opp.name)
            if dudoso and not ctx.get('dudosos_al_destino'):
                salida.append(nada(dudoso))
                continue
            # Con ``dudosos`` (pedido del dueño, 2026-12-20) el dudoso va al mismo destino que los que no tienen
            # vendedora: la persona de la Zona (o la elegida) decide después con quién sigue.
            elegida = None if dudoso else next(((u, f) for u, f in ((de_conv, 'conversacion'), (de_cot, 'cotizacion'),
                                                                     (de_opp, 'oportunidad')) if u), None)
            if elegida:
                salida.append({'propuesta': p, 'que': 'suya', 'usuario': elegida[0], 'fuente': elegida[1],
                               'motivo': ''})
            elif destino['zona']:
                if no_contactar:
                    salida.append(nada(self.env._('Pidió que no lo contacten (la Zona le escribiría).')))
                else:
                    salida.append({'propuesta': p, 'que': 'zona', 'usuario': Usuarios, 'fuente': None, 'motivo': ''})
            else:
                salida.append({'propuesta': p, 'que': 'elegida', 'usuario': destino['usuario'], 'fuente': None,
                               'motivo': ''})
        return salida

    # ------------------------------------------------------------------
    # Aplicar
    # ------------------------------------------------------------------

    @api.model
    def _bloque_tomar(self, p):
        """Bloquea la propuesta (nadie la resuelve a la vez) y comprueba que siga pendiente."""
        try:
            with self.env.cr.savepoint(flush=False):
                self.env.cr.execute(SQL('SELECT id FROM dcasa_sofia_propuesta WHERE id = %s FOR UPDATE NOWAIT', p.id))
        except LockNotAvailable:
            raise UserError(self.env._('Alguien más la está resolviendo en este momento.')) from None
        p.invalidate_recordset(['estado'])
        if p.estado != 'pendiente':
            raise UserError(self.env._('Ya se había resuelto.'))

    @api.model
    def _bloque_aplicar_una(self, d):
        """Aplica una decisión (con los permisos de quien aprueba). Devuelve el texto de lo que pasó, o lanza
        ``UserError`` si ya no se puede (alguien la resolvió o la está resolviendo)."""
        p = d['propuesta'].sudo()
        self._bloque_tomar(p)
        if d['que'] == 'zona':
            resultado = self._bloque_a_la_zona(p)
            p._resolver('aplicada', resultado, self.env.user, 'pasar_za')
            return resultado
        usuario = d['usuario']
        lead = self.env['crm.lead'].browse(p.lead_id.id).with_context(
            mail_auto_subscribe_no_notify=True, mail_activity_quick_update=True)
        if d['que'] == 'suya':
            porque = self.env._('su vendedora (%s)', FUENTES[d['fuente']])
        else:
            porque = self.env._('no tenía vendedora; la eligió %s', self.env.user.name)
        if lead.user_id != usuario:
            antes = lead.user_id.name or self.env._('nadie')
            lead.write({'user_id': usuario.id})
            lead.message_post(body=escape(self.env._(
                'Asignar en bloque (Sofía): pasa de %(antes)s a %(ahora)s, %(porque)s. Lo aprobó %(quien)s.',
                antes=antes, ahora=usuario.name, porque=porque, quien=self.env.user.name)),
                subtype_xmlid='mail.mt_note')
        conv = (p.conversacion_id or p.lead_id.dcasa_conversacion_ids[:1]).sudo()
        if conv and conv.estado == 'humano' and (not conv.asignada_a or not conv.asignada_a.active):
            anterior = conv.asignada_a
            self.env['dcasa.conversacion'].browse(conv.id).write({'asignada_a': usuario.id})
            conv._registrar_asignacion_a_mano(usuario, anterior=anterior or None)
        # Lo demás que Sofía tenía pendiente de esa oportunidad pasa a ella (como «Aprobar» en la pantalla).
        self.env['dcasa.sofia.propuesta'].sudo().search([
            ('lead_id', '=', lead.id), ('estado', '=', 'pendiente'), ('solo_gerencia', '=', False),
            ('id', '!=', p.id)]).write({'usuario_id': usuario.id})
        resultado = self.env._('En bloque: queda con %(quien)s, %(porque)s.', quien=usuario.name, porque=porque)
        if p.tipo == 'llamar':
            resultado += ' ' + self._bloque_tarea_llamar(p, lead, usuario)
        p._resolver('aplicada', resultado, self.env.user, 'tarea' if p.tipo == 'llamar' else 'asignar')
        return resultado

    @api.model
    def _bloque_tarea_llamar(self, p, lead, usuario):
        """La tarea de llamada queda para ``usuario``: si ya había una abierta, se le pasa; si no, se crea (como
        «Crear tarea» en la pantalla de Sofía)."""
        tipo = self.env.ref(TAREA_LLAMAR, raise_if_not_found=False)
        abiertas = lead.activity_ids.filtered(lambda a: tipo and a.activity_type_id == tipo)
        if abiertas.filtered(lambda a: a.user_id == usuario):
            return self.env._('Ya tenía su tarea de llamada.')
        if abiertas:
            abiertas[:1].write({'user_id': usuario.id})
            return self.env._('La tarea de llamada pasó a %s.', usuario.name)
        lead.activity_schedule(
            TAREA_LLAMAR, date_deadline=self.env['dcasa.reparto']._hoy(), summary=(p.titulo or '')[:120],
            note=escape(p.motivo or ''), user_id=usuario.id)
        return self.env._('Tarea de llamada creada para %s.', usuario.name)

    @api.model
    def _bloque_a_la_zona(self, p):
        """Le abre su caso en la Zona de Ataque (el mismo ``_abrir`` del pase de Sofía), entrando «por Gerencia». Si ya
        tenía uno abierto, se usa ese. ``dcasa_zona_ataque`` no es dependencia: quien llama ya comprobó que está."""
        lead = p.lead_id.sudo()
        convs = (p.conversacion_id | lead.dcasa_conversacion_ids).sudo()
        caso = self._bloque_abrir_caso(
            lead, convs, p.partner_id or lead.partner_id or convs.partner_id[:1],
            self.env._('Asignar en bloque: no tenía vendedora; lo pasó %s.', self.env.user.name))
        return self.env._('En bloque: no tenía vendedora; pasó a la Zona de Ataque (caso %s).', caso.id)

    @api.model
    def _bloque_abrir_caso(self, lead, convs, partner, texto, persona=None):
        """El caso de la Zona de ese cliente (``dcasa.za.caso._abrir``: no duplica), «por Gerencia» y con el motivo
        «Nadie le dio seguimiento». ``persona``: la persona de la Zona que lo lleva; sin ella, le toca a quien diga
        el turno de la Zona."""
        if not partner:
            raise UserError(self.env._('No tiene ficha de cliente.'))
        oficial = convs.filtered(lambda c: c.canal == 'whatsapp_cloud').sorted(
            lambda c: c.ultimo_mensaje_cliente or c.create_date, reverse=True)[:1]
        desde = False
        if oficial and oficial.ultimo_mensaje_cliente:
            desde = oficial.ultimo_mensaje_cliente + Q.VENTANA_24H
        return self.env['dcasa.za.caso']._abrir(
            partner, 'sin_seguimiento', lead=lead, oficial=oficial or None, texto=texto, desde=desde,
            ingreso_por='gerencia', origen='sofia', usuario=self.env.user, canal='sofia', persona=persona)

    # ------------------------------------------------------------------
    # La vuelta
    # ------------------------------------------------------------------

    @api.model
    def _bloque_resumen_vacio(self):
        return {'con_su_vendedora': 0, 'por_vendedora': {}, 'a_la_zona': 0, 'a_la_elegida': 0, 'sin_decidir': 0,
                'por_motivo': {}, 'casos': [], 'errores': 0, 'revisadas': 0}

    @api.model
    def _bloque_sumar(self, resumen, d, motivo=None):
        p = d['propuesta']
        resumen['revisadas'] += 1
        if motivo is None and d['que'] == 'suya':
            resumen['con_su_vendedora'] += 1
            nombre = d['usuario'].name
            resumen['por_vendedora'][nombre] = resumen['por_vendedora'].get(nombre, 0) + 1
            return
        if motivo is None and d['que'] in ('zona', 'elegida'):
            resumen['a_la_zona' if d['que'] == 'zona' else 'a_la_elegida'] += 1
            return
        motivo = motivo or d['motivo']
        resumen['sin_decidir'] += 1
        # El porqué sin nombres, para agrupar («Dudoso: …» con nombres va solo en la lista de casos).
        clave = motivo.split(':')[0] if motivo.startswith('Dudoso') else motivo
        resumen['por_motivo'][clave] = resumen['por_motivo'].get(clave, 0) + 1
        if len(resumen['casos']) < MAX_EN_LISTA:
            resumen['casos'].append({'propuesta': p.id, 'tipo': p.tipo,
                                     'cliente': p.sudo().partner_id.display_name or p.sudo().lead_id.name or '',
                                     'por_que': motivo})

    @api.model
    def _bloque_contexto(self, destino=None, dudosos=False):
        elegido, problema = self._bloque_destino(destino)
        usuario = elegido['usuario']
        # La persona elegida trabaja la Zona (Hillary): los acumulados entran como caso suyo (``bloque_acumulados``).
        en_la_zona = bool(usuario and 'dcasa.za.caso' in self.env
                          and usuario in self.env['res.users']._za_personas())
        return {'vendedoras': self._bloque_vendedoras(),
                'equipo': set(self.env['res.partner']._dcasa_contactos_del_equipo().commercial_partner_id.ids),
                'destino': elegido, 'problema': problema, 'dudosos_al_destino': bool(dudosos),
                'destino_en_la_zona': en_la_zona}

    @api.model
    def _bloque_vuelta(self, tipos, desde_id, hasta_id, tope, aplicar, ctx, resumen, segundos=None):
        """Revisa (y si ``aplicar``, aplica) por lotes desde ``desde_id``. Devuelve ``(último id revisado, tope que
        queda)``."""
        Propuesta = self.env['dcasa.sofia.propuesta'].sudo()
        inicio = time.monotonic()
        while tope is None or tope > 0:
            if segundos is not None and time.monotonic() - inicio > segundos:
                break
            cuantas = LOTE if tope is None else min(LOTE, tope)
            lote = Propuesta.search(self._bloque_dominio(tipos, desde_id, hasta_id), order='id', limit=cuantas)
            if not lote:
                break
            for d in self._bloque_decidir(lote, ctx):
                if not aplicar or d['que'] == 'nada':
                    self._bloque_sumar(resumen, d)
                    continue
                try:
                    with self.env.cr.savepoint():
                        self._bloque_aplicar_una(d)
                    self._bloque_sumar(resumen, d)
                except PG_CONCURRENCY_EXCEPTIONS_TO_RETRY:
                    raise
                except UserError as error:
                    self._bloque_sumar(resumen, d, str(error.args[0] if error.args else error))
                except Exception:   # noqa: BLE001 — lo de una no frena a las demás
                    _logger.exception('Sofía: asignar en bloque falló en la propuesta %s; sigo.', d['propuesta'].id)
                    resumen['errores'] += 1
                    self._bloque_sumar(resumen, d, self.env._('Error inesperado (quedó en el registro).'))
            desde_id = lote[-1].id
            if tope is not None:
                tope -= len(lote)
            if aplicar:
                self._bloque_guardar_progreso(desde_id, tope, resumen)
            self.env.invalidate_all()
        return desde_id, tope

    @api.model
    def _bloque_guardar_progreso(self, desde_id, tope, resumen):
        """En el cron (con el trabajo en el contexto): deja escrito hasta dónde llegó y confirma el lote. Si el
        contenedor se reinicia, sigue desde ahí y no repite nada (lo ya aprobado ya no está pendiente)."""
        trabajo = self.env.context.get('dcasa_sofia_bloque_trabajo')
        if trabajo is None:
            return
        trabajo.update({'desde_id': desde_id, 'tope': tope, 'resumen': resumen})
        self.env['ir.config_parameter'].sudo().set_param(PARAM_TRABAJO, json.dumps(trabajo, default=str))
        if not modulo_odoo.current_test:
            self.env.cr.commit()
            self._bloque_candado()   # el COMMIT soltó el candado de la revisión: se vuelve a tomar

    @api.model
    def _bloque_tipos(self, tipos):
        tipos = [t for t in (tipos or TIPOS_BLOQUE) if t]
        if ACUMULADOS in tipos:
            if set(tipos) != {ACUMULADOS}:
                raise UserError(self.env._('«acumulados» se pide aparte, sin los otros tipos.'))
            return [ACUMULADOS]
        malos = [t for t in tipos if t not in TIPOS_BLOQUE]
        if malos or not tipos:
            raise UserError(self.env._('Tipos válidos: %s (o «acumulados», aparte).', ', '.join(TIPOS_BLOQUE)))
        return list(dict.fromkeys(tipos))

    @api.model
    def _bloque_entrada(self, tipos, limite, aplicar):
        """El permiso y los argumentos, antes de mirar nada. Devuelve los tipos ya revisados."""
        self._bloque_exigir_gerencia(aplicar)
        if limite is not None and (isinstance(limite, bool) or not isinstance(limite, int) or limite < 1):
            raise UserError(self.env._('«limite» es un número entero mayor que cero.'))
        return self._bloque_tipos(tipos)

    @api.model
    def _bloque_trabajo(self):
        texto = self.env['ir.config_parameter'].sudo().get_param(PARAM_TRABAJO) or ''
        try:
            return json.loads(texto) if texto else {}
        except ValueError:
            return {}

    @api.model
    def _bloque_salida(self, resumen, aplicar, quedan, ctx, extra=None):
        destino = ctx['destino']
        hace = self.env._('Hice') if aplicar else self.env._('Haría')
        huerfanos = resumen['a_la_zona'] + resumen['a_la_elegida']
        mensaje = self.env._(
            '%(hace)s: %(suya)s con su vendedora, %(n)s sin vendedora a %(destino)s y %(nada)s sin tocar (no se pudo '
            'decidir).', hace=hace, suya=resumen['con_su_vendedora'], n=huerfanos, destino=destino['nombre'],
            nada=resumen['sin_decidir'])
        salida = {
            'modo': 'aplicado' if aplicar else 'simulacion (no cambió nada)',
            'mensaje': mensaje,
            'revisadas': resumen['revisadas'],
            'con_su_vendedora': {'total': resumen['con_su_vendedora'],
                                 'por_vendedora': dict(sorted(resumen['por_vendedora'].items(),
                                                              key=lambda x: -x[1]))},
            'sin_vendedora': {'destino': destino['nombre'], 'a_la_zona': resumen['a_la_zona'],
                              'a_la_vendedora_elegida': resumen['a_la_elegida']},
            'no_se_pudo_decidir': {'total': resumen['sin_decidir'], 'por_motivo': resumen['por_motivo'],
                                   'casos': resumen['casos'], 'nota': f'Se listan hasta {MAX_EN_LISTA}.'},
            'errores': resumen['errores'],
            'quedan': quedan,
        }
        if ctx['problema']:
            salida['problema'] = ctx['problema']
        salida.update(extra or {})
        return salida

    @api.model
    def _asignar_en_bloque(self, tipos=None, limite=None, aplicar=False, destino=None, dudosos=False,
                           dias_sin_movimiento=None):
        """Lo que llama Brian (``asignar_vendedora_en_bloque``). Sin ``aplicar``, solo simula (no escribe nada).

        Con ``aplicar`` corre la primera vuelta (hasta ``LOTE``) aquí mismo y deja lo demás al cron, solo con lo que
        estaba pendiente en este momento (``hasta_id``)."""
        tipos = self._bloque_entrada(tipos, limite, aplicar)
        if tipos == [ACUMULADOS]:
            return self._acum_en_bloque(limite, aplicar, destino, dias_sin_movimiento)
        Propuesta = self.env['dcasa.sofia.propuesta'].sudo()
        ctx = self._bloque_contexto(destino, dudosos)
        trabajo = self._bloque_trabajo()
        if trabajo:
            en_curso = {'ultimo_trabajo' if trabajo.get('terminado') else 'en_segundo_plano':
                        self._bloque_trabajo_legible(trabajo)}
        else:
            en_curso = {}
        resumen = self._bloque_resumen_vacio()
        if not aplicar:
            desde, _tope = self._bloque_vuelta(tipos, 0, None, limite, False, ctx, resumen)
            quedan = Propuesta.search_count(self._bloque_dominio(tipos, desde))
            return self._bloque_salida(resumen, False, quedan, ctx, en_curso)
        if ctx['problema']:
            raise UserError(ctx['problema'])
        if trabajo and not trabajo.get('terminado'):
            raise UserError(self.env._('Ya hay una asignación en bloque siguiendo en segundo plano: espera a que '
                                       'termine (la simulación dice cómo va).'))
        ultima = Propuesta.search(self._bloque_dominio(tipos), order='id desc', limit=1)
        if not ultima:
            return self._bloque_salida(resumen, True, 0, ctx)
        hasta_id = ultima.id
        desde_id, tope = 0, limite
        extra = {}
        if self._bloque_candado():
            desde_id, _resto = self._bloque_vuelta(tipos, 0, hasta_id, min(limite or LOTE, LOTE), True, ctx, resumen)
            if limite is not None:
                tope = limite - resumen['revisadas']
        else:
            extra['aviso'] = self.env._('Sofía estaba revisando el CRM en este momento: todo sigue en segundo plano.')
        quedan = Propuesta.search_count(self._bloque_dominio(tipos, desde_id, hasta_id))
        if tope is not None:
            quedan = min(quedan, tope)
        if quedan:
            self._bloque_encolar({
                'uid': self.env.uid, 'tipos': tipos, 'destino': destino if destino not in (None, False) else ZONA,
                'dudosos': bool(dudosos),
                'desde_id': desde_id, 'hasta_id': hasta_id, 'tope': tope, 'resumen': resumen,
                'empezo': fields.Datetime.to_string(fields.Datetime.now())})
            extra['en_segundo_plano'] = self.env._(
                'Quedan %(n)s: siguen solas en segundo plano (de a %(lote)s). Vuelve a pedir la simulación para ver '
                'cómo va.', n=quedan, lote=LOTE)
        return self._bloque_salida(resumen, True, quedan, ctx, extra)

    @api.model
    def _bloque_trabajo_legible(self, trabajo):
        resumen = trabajo.get('resumen') or {}
        datos = {'empezo': trabajo.get('empezo'), 'destino': trabajo.get('destino'),
                 'con_su_vendedora': resumen.get('con_su_vendedora', 0), 'a_la_zona': resumen.get('a_la_zona', 0),
                 'a_la_vendedora_elegida': resumen.get('a_la_elegida', 0),
                 'sin_decidir': resumen.get('sin_decidir', 0), 'quedan': trabajo.get('quedan')}
        for clave in ('terminado', 'se_detuvo'):
            if trabajo.get(clave):
                datos[clave] = trabajo[clave]
        return datos

    @api.model
    def _bloque_candado(self):
        """El candado de la revisión de Sofía (que no ponga al día las mismas propuestas a la vez). ``False`` si está
        revisando ahora."""
        self.env.cr.execute(SQL('SELECT pg_try_advisory_xact_lock(hashtext(%s))', CANDADO))
        return self.env.cr.fetchone()[0]

    @api.model
    def _bloque_encolar(self, trabajo):
        self.env['ir.config_parameter'].sudo().set_param(PARAM_TRABAJO, json.dumps(trabajo, default=str))
        cron = self.env.ref(CRON, raise_if_not_found=False)
        if cron:
            cron.sudo()._trigger()

    # ------------------------------------------------------------------
    # El cron que sigue en segundo plano
    # ------------------------------------------------------------------

    @api.model
    def _cron_asignar_en_bloque(self, segundos=SEGUNDOS_POR_CORRIDA):
        """Sigue la asignación en bloque que alguien de Gerencia aprobó, con SUS permisos, por lotes, confirmando
        entre lotes. Si no termina en ``segundos``, se vuelve a llamar. Devuelve si trabajó."""
        trabajo = self._bloque_trabajo()
        if not trabajo or trabajo.get('terminado'):
            return False
        Parametros = self.env['ir.config_parameter'].sudo()
        usuario = self.env['res.users'].sudo().browse(trabajo.get('uid') or []).exists()
        Sofia = self.with_user(usuario) if usuario else self
        try:
            if not usuario or not usuario.active:
                raise AccessError(self.env._('Quien la aprobó ya no está.'))
            Sofia._bloque_exigir_gerencia(aplicar=True)
            ctx = Sofia._bloque_contexto(trabajo.get('destino'), trabajo.get('dudosos'))
            if ctx['problema']:
                raise UserError(ctx['problema'])
        except (AccessError, UserError) as error:
            trabajo.update({'terminado': fields.Datetime.to_string(fields.Datetime.now()),
                            'se_detuvo': str(error.args[0] if error.args else error)})
            Parametros.set_param(PARAM_TRABAJO, json.dumps(trabajo, default=str))
            return False
        cron = self.env.ref(CRON).sudo()
        if not Sofia._bloque_candado():
            cron._trigger(fields.Datetime.add(fields.Datetime.now(), minutes=2))   # Sofía está revisando
            return False
        resumen = trabajo.get('resumen') or self._bloque_resumen_vacio()
        Sofia = Sofia.with_context(dcasa_sofia_bloque_trabajo=trabajo)
        if trabajo['tipos'] == [ACUMULADOS]:
            desde_id, tope, quedan = Sofia._acum_vuelta(
                trabajo.get('desde_id'), trabajo['hasta_id'], trabajo.get('tope'), ctx, resumen,
                trabajo.get('dias'), segundos=segundos)
        else:
            desde_id, tope = Sofia._bloque_vuelta(trabajo['tipos'], trabajo.get('desde_id') or 0,
                                                  trabajo['hasta_id'], trabajo.get('tope'), True, ctx, resumen,
                                                  segundos=segundos)
            quedan = self.env['dcasa.sofia.propuesta'].sudo().search_count(
                self._bloque_dominio(trabajo['tipos'], desde_id, trabajo['hasta_id']))
            if tope is not None:
                quedan = min(quedan, tope)
        trabajo.update({'desde_id': desde_id, 'tope': tope, 'resumen': resumen, 'quedan': quedan})
        if not quedan:
            trabajo['terminado'] = fields.Datetime.to_string(fields.Datetime.now())
            _logger.info('Sofía: asignar en bloque terminó: %s con su vendedora, %s a la Zona, %s a la elegida, %s '
                         'sin decidir.', resumen['con_su_vendedora'], resumen['a_la_zona'], resumen['a_la_elegida'],
                         resumen['sin_decidir'])
        Parametros.set_param(PARAM_TRABAJO, json.dumps(trabajo, default=str))
        if quedan:
            cron._trigger()
        else:
            Sofia._bloque_avisar_que_termino(trabajo, ctx)
        return True

    @api.model
    def _bloque_avisar_que_termino(self, trabajo, ctx):
        """Lo que siguió en segundo plano terminó: el resumen final va al chat interno, con quien la aplicó (lo deja
        la herramienta de Brian, ``_bloque_dejar_resumen``; si no está o falla, no frena nada)."""
        Herramientas = self.env.get('brian.herramientas')
        if Herramientas is None or not hasattr(Herramientas, '_bloque_dejar_resumen'):
            return
        try:
            with self.env.cr.savepoint():
                if trabajo['tipos'] == [ACUMULADOS]:
                    salida = self._acum_salida(trabajo['resumen'], True, 0, ctx)
                else:
                    salida = self._bloque_salida(trabajo['resumen'], True, 0, ctx)
                salida['mensaje'] = self.env._('Terminó lo que seguía en segundo plano. %s', salida['mensaje'])
                Herramientas._bloque_dejar_resumen(salida)
        except PG_CONCURRENCY_EXCEPTIONS_TO_RETRY:
            raise
        except Exception:   # noqa: BLE001 — el aviso no puede tumbar el trabajo ya hecho
            _logger.exception('Sofía: no pude dejar en el chat interno el resumen final de asignar en bloque.')
