"""Lo que el rediseño de la pantalla (pedido de Hillary, aprobado por el dueño el 2026-12-19) le pide al servidor.

* En cada fila de la cola, ``ultimo_del_cliente``: lo último que escribió el cliente (por el oficial o por el QR), en
  80 caracteres como mucho. Un archivo sale como «📎 nombre» y uno sensible (un comprobante, una cédula) solo como
  «📎 Archivo»: nunca se enseña su nombre ni su contenido. Vacío si el cliente no ha escrito. Y
  ``ultimo_del_cliente_en`` (ISO en UTC): CUÁNDO lo escribió, para el «contestó hace…» de la tarjeta. Solo cuenta lo
  que escribió el cliente, nunca lo que mandamos nosotros ni la hora en que el caso entró a la Zona (auditoría del 19
  dic, E17).
* En cada fila (y en la tarjeta) lo de la lista aprobada el 2026-12-22: ``ultimo_mensaje`` (``{texto, autor, de, en}``:
  lo último que se dijo, de quien sea; ``de`` es «Tú», «Asistente», el nombre de quien lo escribió o vacío si fue el
  cliente), ``sin_leer`` (cuántos mensajes del cliente no ha leído quien mira, desde lo último que le contestamos) y
  ``atiende_por`` (``{tipo: persona|agente|asistente|nadie, id, nombre}``: quién le contesta). Todo con tres consultas
  para la página entera; el orden de la cola no los usa. ``za_marcar_leido`` lo da por leído al abrir el cliente.
* En ``encabezado`` de la cola, las cifras de arriba: ``esperan`` (la pone ``za_cola``), ``cierran_hoy`` (casos
  abiertos con la ventana de 24 h del oficial abierta que se cierra antes de que termine el día de Panamá) y
  ``cotizado_hoy`` (lo que la Zona cotizó hoy, día de Panamá, sin ITBMS: solo cotizaciones ARMADAS por la Zona,
  ``dcasa_za_armada``, ligadas a un caso y no canceladas; las de una vendedora o de Juan no cuentan, E5).
"""
from datetime import timedelta

import pytz

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import horario as H

ZONA_PANAMA = pytz.timezone('America/Panama')

MAX_ULTIMO = 80


def recortar(texto, largo=MAX_ULTIMO):
    texto = ' '.join((texto or '').split())
    return texto if len(texto) <= largo else texto[:largo - 1].rstrip() + '…'


class ZaCasoRediseno(models.Model):
    _inherit = 'dcasa.za.caso'

    @api.private
    def _za_ultimo_del_cliente(self):
        """``{caso.id: (texto, momento)}``: lo último que dijo cada cliente y cuándo. Una búsqueda para todos los casos
        de ``self``."""
        casos = self.sudo()
        chats = casos.conversacion_oficial_id | casos.conversacion_id
        if not chats:
            return {}
        Mensaje = self.env['dcasa.mensaje'].sudo()
        ultimos = dict(Mensaje._read_group(
            [('conversacion_id', 'in', chats.ids), ('direccion', '=', 'entrante'), ('tipo', '=', 'mensaje')],
            ['conversacion_id'], ['id:max']))
        mensajes = {m.conversacion_id.id: m for m in Mensaje.browse(list(ultimos.values()))}
        resultado = {}
        for caso in casos:
            candidatos = [mensajes[c.id] for c in (caso.conversacion_oficial_id, caso.conversacion_id)
                          if c and c.id in mensajes]
            if not candidatos:
                continue
            mensaje = max(candidatos, key=lambda m: (m.ts or fields.Datetime.now(), m.id))
            resultado[caso.id] = (self._za_texto_de_cliente(mensaje), mensaje.ts)
        return resultado

    @api.model
    def _za_texto_de_cliente(self, mensaje):
        if mensaje.texto and mensaje.texto.strip():
            return recortar(mensaje.texto)
        if mensaje.adjunto_ids or mensaje.adjuntos_fallidos:
            if mensaje.tiene_sensible or not mensaje.adjunto_ids:
                return '📎 ' + self.env._('Archivo')
            return recortar('📎 ' + (mensaje.adjunto_ids[0].name or self.env._('Archivo')))
        return ''

    @api.private
    def _za_ultimo_mensaje(self, usuario):
        """``{caso.id: {'texto', 'autor', 'de', 'en', 'sin_leer'}}``: el último mensaje de cada caso (el del QR o el del
        oficial, el más reciente), de quien sea, y cuántos del cliente no ha leído ``usuario``. Lo programado y lo que
        no se pudo enviar no cuentan: el cliente no lo ha visto. Dos consultas por índice (``conversacion_id, id``) y la
        lectura de esos mensajes para TODOS los casos de ``self``: nada por fila."""
        pares = [(caso.id, chat.id) for caso in self.sudo()
                 for chat in (caso.conversacion_oficial_id | caso.conversacion_id)]
        if not pares:
            return {}
        Mensaje = self.env['dcasa.mensaje'].sudo()
        Mensaje.flush_model(['conversacion_id', 'tipo', 'direccion', 'estado_envio', 'ts'])
        self.env['dcasa.conversacion.lectura'].flush_model()
        los_casos, los_chats = [p[0] for p in pares], [p[1] for p in pares]
        self.env.cr.execute("""
            SELECT DISTINCT ON (p.caso) p.caso, u.id
              FROM unnest(%s::int[], %s::int[]) AS p(caso, chat)
        CROSS JOIN LATERAL (SELECT m.id, m.ts FROM dcasa_mensaje m
                             WHERE m.conversacion_id = p.chat AND m.tipo = 'mensaje'
                               AND COALESCE(m.estado_envio, '') NOT IN ('programado', 'fallido')
                          ORDER BY m.id DESC LIMIT 1) u
          ORDER BY p.caso, u.ts DESC NULLS LAST, u.id DESC""", [los_casos, los_chats])
        ultimos = dict(self.env.cr.fetchall())
        mensajes = Mensaje.browse(list(ultimos.values()))
        del_cliente = {m.id for m in mensajes if m.autor == 'cliente'}
        esperan = {caso for caso, mensaje in ultimos.items() if mensaje in del_cliente}
        sin_leer = self._za_contar_sin_leer([p for p in pares if p[0] in esperan], usuario)
        agente = self._za_solo_agente(usuario)
        por_id = {m.id: m for m in mensajes}
        return {caso: {**self._za_ultimo_como_dict(por_id[mensaje], usuario, agente), 'sin_leer': sin_leer.get(caso, 0)}
                for caso, mensaje in ultimos.items()}

    @api.model
    def _za_contar_sin_leer(self, pares, usuario):
        """``{caso.id: n}``: los mensajes del cliente posteriores a lo último nuestro (en cualquiera de los chats del
        caso) y a lo último que leyó ``usuario`` (``dcasa.conversacion.lectura``, la misma de Conversaciones)."""
        if not pares:
            return {}
        self.env.cr.execute("""
            WITH par AS (SELECT * FROM unnest(%s::int[], %s::int[]) AS p(caso, chat)),
                 nuestro AS (SELECT par.caso, MAX(s.id) AS id
                               FROM par
                         CROSS JOIN LATERAL (SELECT m.id FROM dcasa_mensaje m
                                              WHERE m.conversacion_id = par.chat AND m.tipo = 'mensaje'
                                                AND m.direccion = 'saliente'
                                                AND COALESCE(m.estado_envio, '') NOT IN ('programado', 'fallido')
                                           ORDER BY m.id DESC LIMIT 1) s
                           GROUP BY par.caso)
            SELECT par.caso, COUNT(*)
              FROM par
         LEFT JOIN nuestro ON nuestro.caso = par.caso
         LEFT JOIN dcasa_conversacion_lectura l ON l.conversacion_id = par.chat AND l.usuario_id = %s
              JOIN dcasa_mensaje m ON m.conversacion_id = par.chat AND m.tipo = 'mensaje' AND m.direccion = 'entrante'
                   AND m.id > GREATEST(COALESCE(nuestro.id, 0), COALESCE(l.ultimo_leido_id, 0))
          GROUP BY par.caso""", [[p[0] for p in pares], [p[1] for p in pares], usuario.id])
        return dict(self.env.cr.fetchall())

    @api.model
    def _za_ultimo_como_dict(self, mensaje, usuario, agente=False):
        if mensaje.autor == 'cliente':
            de = ''
        elif mensaje.autor == 'bot':
            de = self.env._('Asistente')
        elif mensaje.usuario_id == usuario:
            de = self.env._('Tú')
        else:
            de = (mensaje.usuario_id.name or '').split(' ')[0] or self.env._('Equipo')
        # (un agente de IA nunca recibe el texto que acompaña a un comprobante o una cédula, como en ``za_mensajes``)
        texto = '📎 ' + self.env._('Archivo') if agente and mensaje.tiene_sensible \
            else self._za_texto_de_cliente(mensaje)
        return {'texto': texto, 'autor': mensaje.autor, 'de': de, 'en': H.a_iso(mensaje.ts) if mensaje.ts else None}

    @api.private
    def _za_quien_atiende(self, de_la_zona, ahora):
        """Quién le contesta a este cliente ahora, para la etiqueta de la lista y «Atiende» de la ficha: quien tiene el
        turno; si no, a quién está asignado su chat (alguien de la Zona: ``de_la_zona``, ids) o a quién espera; si no,
        el asistente si algún chat es suyo; si no, la persona del caso. Sin consultas propias: lee lo que la página ya
        trajo."""
        self.ensure_one()
        caso = self.sudo()

        def como(usuario):
            return {'tipo': 'agente' if self._za_solo_agente(usuario) else 'persona', 'id': usuario.id,
                    'nombre': usuario.name}
        if caso.reclamado_por and caso.reclamado_hasta and caso.reclamado_hasta > ahora:
            return como(caso.reclamado_por)
        con_asistente = False
        # (uno por uno y no con ``|``: la unión perdería la lectura en lote de la página: una consulta por fila)
        for chat in (caso.conversacion_id, caso.conversacion_oficial_id):
            if not chat:
                continue
            de_persona = chat.estado == 'humano' and not (chat.pausada_hasta and chat.pausada_hasta <= ahora)
            if de_persona and chat.asignada_a.id in de_la_zona:
                return como(chat.asignada_a)
            con_asistente = con_asistente or chat.estado == 'bot' or (chat.estado == 'humano' and not de_persona)
        if caso.espera_persona:
            persona = caso.espera_persona_a_id or caso.persona_id
        else:
            persona = self.env['res.users'] if con_asistente else caso.persona_id
        if persona:
            return como(persona)
        if con_asistente and not caso.espera_persona:
            return {'tipo': 'asistente', 'id': None, 'nombre': self.env._('Asistente')}
        return {'tipo': 'nadie', 'id': None, 'nombre': self.env._('Sin atender')}

    @api.private
    def _za_poner_lo_de_la_lista(self, filas, usuario):
        """Suma a estas filas (de los casos de ``self``) ``ultimo_mensaje``, ``sin_leer`` y ``atiende_por``."""
        ultimos = self._za_ultimo_mensaje(usuario)
        Usuarios = self.env['res.users']
        de_la_zona = set((Usuarios._za_personas() | Usuarios._za_agentes()).ids) | {usuario.id}
        ahora = fields.Datetime.now()
        casos = {caso.id: caso for caso in self}
        for fila in filas:
            ultimo = dict(ultimos.get(fila['id']) or {'texto': '', 'autor': None, 'de': '', 'en': None, 'sin_leer': 0})
            fila['sin_leer'] = ultimo.pop('sin_leer')
            fila['ultimo_mensaje'] = ultimo
            fila['atiende_por'] = casos[fila['id']]._za_quien_atiende(de_la_zona, ahora)

    @api.model
    def za_tarjeta(self, caso_id):
        tarjeta = super().za_tarjeta(caso_id)
        self.browse(tarjeta['id'])._za_poner_lo_de_la_lista([tarjeta], self.env.user)
        return tarjeta

    @api.model
    def za_marcar_leido(self, caso_id):
        """La persona abrió al cliente: sus mensajes de hasta ahora quedan leídos para ELLA (la lista deja de ponerlos
        en negrita). No cambia el orden, el turno ni «Esperan»: eso cambia al contestar."""
        self._za_quien(permitir_agente=False)
        caso = self._za_caso_para(caso_id, abierto=False)
        chats = caso.conversacion_id | caso.conversacion_oficial_id
        if chats:
            self.env['dcasa.conversacion'].sudo().marcar_leida(chats.ids)   # (el sudo conserva quién lee)
        return {'caso_id': caso.id, 'sin_leer': 0}

    @api.model
    def _za_cifras_del_encabezado(self):
        """``(cierran_hoy, cotizado_hoy)`` de los casos que el usuario ve."""
        ahora = fields.Datetime.now()
        abiertos = self.search([('abierto', '=', True), ('ventana_estado', '=', 'abierta')])
        local = pytz.utc.localize(ahora).astimezone(ZONA_PANAMA)
        inicio = local.replace(hour=0, minute=0, second=0, microsecond=0)
        # La ventana cierra 24 h después de lo último que escribió el cliente: «cierra hoy» si eso cae antes de la
        # medianoche de Panamá (lo que dice la cifra: «ventanas cierran hoy»).
        fin = (inicio + timedelta(days=1)).astimezone(pytz.utc).replace(tzinfo=None)
        cierran = len(abiertos.sudo().filtered(
            lambda c: c.conversacion_oficial_id.ultimo_mensaje_cliente
            and c.conversacion_oficial_id.ultimo_mensaje_cliente + timedelta(hours=24) <= fin))
        ordenes = self.env['sale.order'].sudo().search([
            ('dcasa_za_caso_id', '!=', False), ('dcasa_za_armada', '=', True),
            ('create_date', '>=', inicio.astimezone(pytz.utc).replace(tzinfo=None)), ('state', '!=', 'cancel')])
        return cierran, round(sum(ordenes.mapped('amount_untaxed')), 2)

    @api.model
    def za_cola(self, *args, **kwargs):
        datos = super().za_cola(*args, **kwargs)
        ids = [fila['id'] for fila in datos.get('casos', [])]
        if ids:
            casos = self.browse(ids)
            ultimos = casos._za_ultimo_del_cliente()
            # Sin el mensaje guardado (casos viejos), la hora que cada chat anota de lo último del cliente.
            respaldo = {caso.id: max((m for m in (caso.sudo().conversacion_id.ultimo_mensaje_cliente,
                                                  caso.sudo().conversacion_oficial_id.ultimo_mensaje_cliente) if m),
                                     default=None) for caso in casos}
            for fila in datos['casos']:
                texto, momento = ultimos.get(fila['id'], ('', None))
                momento = momento or respaldo.get(fila['id'])
                fila['ultimo_del_cliente'] = texto
                fila['ultimo_del_cliente_en'] = H.a_iso(momento) if momento else None
            casos._za_poner_lo_de_la_lista(datos['casos'], self.env.user)
        cierran, cotizado = self._za_cifras_del_encabezado()
        datos.setdefault('encabezado', {}).update({'cierran_hoy': cierran, 'cotizado_hoy': cotizado})
        return datos
