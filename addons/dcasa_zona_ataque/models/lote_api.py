"""La API del envío masivo de la Zona de Ataque (para la pantalla OWL y las herramientas del MCP).

Sofía arma cada mañana una lista en BORRADOR para cada persona de la Zona (``lote.py``); la persona la mira cliente por
cliente y la APRUEBA ELLA SOLA. Métodos públicos de ``dcasa.za.caso`` (por RPC): todos exigen el rol EN EL SERVIDOR (la
persona de la Zona o Gerencia; un agente solo lee), validan cada argumento y devuelven diccionarios sencillos. Los
errores son ``UserError`` o ``AccessError`` con el texto en español.

CONTRATO PARA QUIEN HAGA LA PANTALLA O LAS HERRAMIENTAS
-------------------------------------------------------
* ``za_lote_actual()`` → ``{lote, aviso, limite_por_hora, puede_armar}``: la lista que espera a la persona (la última en
  borrador o, si no hay, la última). ``lote`` trae ``id, nombre, fecha, estado, persona, conteos{por estado},
  plan{salen_ahora, por_hora[{hora, hora_texto, cantidad}], sin_lugar}, puede_aprobar, motivo_no_aprobar``: el plan
  dice cuántos salen ahora y cuándo sale el resto, con el límite por hora de Ajustes. ``None`` si Sofía todavía no
  armó nada.
* ``za_lote_armar()`` → le pide a Sofía armar (o completar) la lista de hoy; lo mismo que hace sola cada mañana.
* ``za_lote_vista_previa(lote_id, limite=100, offset=0)`` → ``{lote, lineas[{id, caso_id, cliente, texto, estado,
  sale_en, sale_texto, motivo_salto}], total, hay_mas}``: el mensaje EXACTO de CADA cliente (con la frase para darse
  de baja) y a qué hora saldría.
* ``za_lote_quitar(linea_id)`` → saca a ese cliente de la lista (no vuelve hoy). Solo antes de que salga.
* ``za_lote_aprobar(lote_id)`` → SOLO la persona de la Zona: el primer toque deja aprobada la lista y envía los primeros
  (hasta ``LINEAS_POR_LLAMADA`` por llamada); cada uno sale por ``_za_enviar`` del núcleo (todos los frenos, la
  guardia de salida y el botón rojo) y gasta un lugar del límite por hora: lo que no cabe queda PROGRAMADO y el
  renglón dice cuándo sale. Devuelve ``{enviadas, programadas, saltadas, faltan, detenido, lote}``; si ``faltan > 0``
  se vuelve a llamar hasta que no falte nada. Sin tope por hora en Ajustes no se aprueba (nadie inventa una cifra).
* ``za_lote_descartar(lote_id)`` → «hoy no»: ya no sale lo que falta (lo que ya estaba programado sigue su camino).
* ``za_lote_resultados(lote_id)`` → ``{lote, totales{enviados, respuestas, ventas, bajas, tasas…}, lineas[]}``: cuántos
  contestaron, cuántos compraron (el hito «Compró» de la ruta del cliente) y cuántos se dieron de baja.

Todo lo que cambia algo queda en el libro de la Zona (``dcasa.za.evento``, tipo «masivo»).
"""
import logging

from psycopg2.errors import LockNotAvailable

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.exceptions import AccessError, UserError
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY

from . import lote as L
from . import rafaga_reglas as RR
from .ajustes import es_gerencia, es_persona
from .caso_api import _entero, _iso

_logger = logging.getLogger(__name__)

LINEAS_POR_LLAMADA = 40   # una aprobación no se come la petición: sigue en otra llamada
LIMITE_DE_VISTA = 300
SIN_TOPE = ('El envío masivo respeta el límite por hora: pon «clientes por hora» en Ajustes › Zona de Ataque para '
            'poder aprobarlo.')


class ZaCasoLote(models.Model):
    _inherit = 'dcasa.za.caso'

    # ------------------------------------------------------------------
    # Permisos y ayudas
    # ------------------------------------------------------------------

    @api.model
    def _za_exigir_persona(self, usuario):
        """El envío masivo lo aprueba solo la persona de la Zona (ni un agente ni Gerencia por ella)."""
        if self.env.su or es_persona(usuario):
            return
        raise AccessError(self.env._('El envío masivo lo aprueba solo la persona de la Zona.'))

    @api.model
    def _za_lote_visible_para(self, lote, usuario):
        """Cada persona ve sus listas (y las que no son de nadie); Gerencia y los agentes (solo leen), todas."""
        if self.env.su or es_gerencia(usuario) or not es_persona(usuario):
            return True
        return not lote.persona_id or lote.persona_id == usuario

    @api.model
    def _za_lote_para(self, lote_id, usuario, bloquear=False):
        """La lista pedida (existente y de quien la pide). Con ``bloquear``, el candado de la base (``FOR UPDATE
        NOWAIT``): dos aprobaciones a la vez no se pisan."""
        lote_id = _entero(lote_id, 'lote_id', minimo=1)
        lote = self.env['dcasa.za.lote'].sudo().browse(lote_id).exists()
        if not lote:
            raise UserError(self.env._('Esa lista ya no existe.'))
        if not self._za_lote_visible_para(lote, usuario):
            raise AccessError(self.env._('Esa lista es de %s.', lote.persona_id.name))
        if bloquear:
            try:
                with self.env.cr.savepoint(flush=False):
                    self.env.cr.execute('SELECT id FROM dcasa_za_lote WHERE id = %s FOR UPDATE NOWAIT', [lote.id])
            except LockNotAvailable:
                raise UserError(self.env._('Alguien más está aprobando esta lista en este momento. Vuelve a mirar en '
                                           'unos segundos.')) from None
            lote.invalidate_recordset()
        return lote

    @api.model
    def _za_plan_vivo(self, cantidad, ajustes=None):
        """El plan de salidas de ``cantidad`` mensajes: cuándo sale cada uno con el límite por hora y lo que ya está
        apartado (la ráfaga y otras listas)."""
        ajustes = ajustes or self.env['dcasa.za.ajustes'].obtener()
        horario = self.env['dcasa.juan.ajustes'].obtener().horario()
        ahora = fields.Datetime.now()
        usados = self.env['dcasa.za.cupo']._usados(RR.inicio_de_la_hora(ahora, horario))
        plan = RR.plan_de_salidas(cantidad, ahora, self._za_limite_por_hora(ajustes), usados, horario,
                                  solo_horario_laboral=True)
        return self._za_plan_con_cupo_del_dia(plan, horario, ahora)

    @api.model
    def _za_plan_con_cupo_del_dia(self, plan, horario, ahora):
        """Con el ritmo del WhatsApp de seguimiento encendido y un cupo por día (o su calentamiento), el plan no pone en
        un día más de lo que ese día deja salir (hoy, descontando lo que ya salió y lo que espera en la fila)."""
        juan = self.env['dcasa.juan.ajustes'].obtener()
        if not plan or not juan.qr_ritmo_activo:
            return plan
        hoy = H.a_local(ahora, horario).date()
        cupos = {hoy: self._za_cupo_del_ritmo_hoy(ahora)}
        por_dia = {}
        recortado = []
        for hora, cuando in plan:
            dia = H.a_local(cuando or ahora, horario).date()
            if dia not in cupos:
                cupos[dia] = juan._qr_ritmo_cupo(dia)
            cupo = cupos[dia]
            if cupo is not None and por_dia.get(dia, 0) >= cupo:
                continue
            por_dia[dia] = por_dia.get(dia, 0) + 1
            recortado.append((hora, cuando))
        return recortado

    @api.model
    def _za_puede_aprobar(self, lote, usuario, ajustes):
        """``(puede, por_qué_no)``."""
        if not (self.env.su or es_persona(usuario)):
            return False, self.env._('El envío masivo lo aprueba solo la persona de la Zona.')
        if lote.estado == 'descartado':
            return False, self.env._('Esta lista se descartó.')
        if lote.persona_id and lote.persona_id != usuario and not self.env.su:
            return False, self.env._('Esta lista es de %s.', lote.persona_id.name)
        if not lote.linea_ids.filtered(lambda lin: lin.estado in L.ESTADOS_SIN_ENVIAR):
            return False, self.env._('No queda nadie por enviar en esta lista.')
        if not ajustes.rafaga_por_hora:
            return False, SIN_TOPE
        if ajustes.pausada:
            return False, self.env._('La Zona de Ataque está pausada (botón rojo): nada se envía hasta que Gerencia la '
                                     'reanude.')
        disponible, por_que = self.env['dcasa.conversacion']._dcasa_qr_disponible()
        if not disponible:
            return False, por_que
        return True, ''

    # ------------------------------------------------------------------
    # Lo que se ve
    # ------------------------------------------------------------------

    @api.model
    def _za_lote_como_dict(self, lote, usuario, plan=None):
        lote = lote.sudo()
        ajustes = self.env['dcasa.za.ajustes'].obtener()
        horario = self.env['dcasa.juan.ajustes'].obtener().horario()
        sin_enviar = lote.linea_ids.filtered(lambda lin: lin.estado in L.ESTADOS_SIN_ENVIAR)
        if plan is None:
            plan = self._za_plan_vivo(len(sin_enviar), ajustes) if sin_enviar and ajustes.rafaga_por_hora else []
        por_hora = {}
        for hora, _cuando in plan:
            por_hora.setdefault(hora, 0)
            por_hora[hora] += 1
        puede, por_que = self._za_puede_aprobar(lote, usuario, ajustes)
        return {
            'id': lote.id, 'nombre': lote.name, 'fecha': fields.Date.to_string(lote.fecha), 'estado': lote.estado,
            'estado_nombre': dict(L.ESTADOS_DEL_LOTE)[lote.estado], 'origen': lote.origen,
            'persona': {'id': lote.persona_id.id, 'nombre': lote.persona_id.name} if lote.persona_id else None,
            'aprobado_por': lote.aprobado_por.name or '', 'aprobado_en': _iso(lote.aprobado_en),
            'conteos': lote._conteos(), 'redaccion': lote._redaccion(),
            'plan': {'salen_ahora': sum(1 for _h, cuando in plan if cuando is None),
                     'por_hora': [{'hora': _iso(hora), 'hora_texto': H.texto_fecha_hora(hora, horario),
                                   'cantidad': n} for hora, n in sorted(por_hora.items())],
                     'sin_lugar': max(len(sin_enviar) - len(plan), 0) if ajustes.rafaga_por_hora else len(sin_enviar)},
            'limite_por_hora': self._za_limite_por_hora(ajustes) or None, 'puede_aprobar': puede,
            'motivo_no_aprobar': '' if puede else por_que,
        }

    @api.private
    @api.model
    def _za_envio_masivo_encendido(self):
        """¿Está encendido el envío masivo diario? Apagado salvo que el parámetro diga «1» (decisión del dueño)."""
        valor = self.env['ir.config_parameter'].sudo().get_param(L.PARAM_ENVIO_MASIVO, '0')
        return str(valor).strip().lower() in ('1', 'true', 'si', 'sí')

    @api.private
    @api.model
    def _za_exigir_envio_masivo(self):
        if not self._za_envio_masivo_encendido():
            raise UserError(self.env._('El envío masivo está apagado: los clientes se atienden uno por uno.'))

    @api.model
    def za_lote_actual(self):
        """La lista que espera a la persona (ver el contrato arriba)."""
        usuario = self._za_quien()
        dominio = []
        if es_persona(usuario) and not es_gerencia(usuario):
            dominio = ['|', ('persona_id', '=', usuario.id), ('persona_id', '=', False)]
        Lote = self.env['dcasa.za.lote'].sudo()
        lote = Lote.search(dominio + [('estado', '=', 'borrador')], limit=1) \
            or Lote.search(dominio + [('estado', '=', 'aprobado')], limit=1)
        ajustes = self.env['dcasa.za.ajustes'].obtener()
        return {
            'lote': self._za_lote_como_dict(lote, usuario) if lote else None,
            'aviso': '' if lote else self.env._('Sofía todavía no armó la lista de hoy. La arma sola cada mañana; si '
                                                'quieres, pídesela ahora.'),
            'limite_por_hora': self._za_limite_por_hora(ajustes) or None,
            'puede_armar': not self._za_solo_agente(usuario),
        }

    @api.model
    def za_lote_armar(self):
        """Le pide a Sofía armar (o completar) la lista de hoy. La persona arma la suya; Gerencia, la de todas."""
        usuario = self._za_quien(permitir_agente=False)
        self._za_exigir_envio_masivo()
        persona = usuario if es_persona(usuario) and not es_gerencia(usuario) else None
        lotes = self.env['dcasa.za.lote']._armar(persona=persona, origen='persona')
        for lote in lotes:
            self.env['dcasa.za.evento']._anotar(
                None, 'masivo', self.env['dcasa.conversacion']._za_canal_de(usuario),
                self.env._('%(quien)s le pidió a Sofía armar la lista del envío masivo.', quien=usuario.name), usuario,
                datos={'lote_id': lote.id})
        return {'lotes': [self._za_lote_como_dict(lote, usuario) for lote in lotes],
                'aviso': '' if lotes else self.env._('No hay nadie a quien escribirle ahora: no queda ningún cliente '
                                                     'nuevo al que se pueda contactar.')}

    @api.model
    def za_lote_vista_previa(self, lote_id, limite=100, offset=0):
        """El mensaje exacto de cada cliente de la lista (ver el contrato arriba)."""
        usuario = self._za_quien()
        lote = self._za_lote_para(lote_id, usuario)
        limite = _entero(limite, 'limite', minimo=1, maximo=LIMITE_DE_VISTA)
        offset = _entero(offset, 'offset', minimo=0)
        lineas = lote.linea_ids.sorted(lambda lin: (lin.secuencia, lin.id))
        sin_enviar = lineas.filtered(lambda lin: lin.estado in L.ESTADOS_SIN_ENVIAR)
        ajustes = self.env['dcasa.za.ajustes'].obtener()
        plan = self._za_plan_vivo(len(sin_enviar), ajustes) if sin_enviar and ajustes.rafaga_por_hora else []
        salidas = dict(zip(sin_enviar.ids, plan, strict=False))
        pagina = lineas[offset:offset + limite]
        return {'lote': self._za_lote_como_dict(lote, usuario, plan), 'lineas': [
            lin._como_dict(salidas.get(lin.id)) for lin in pagina], 'total': len(lineas),
            'hay_mas': offset + len(pagina) < len(lineas)}

    # ------------------------------------------------------------------
    # Quitar, descartar
    # ------------------------------------------------------------------

    @api.model
    def za_lote_quitar(self, linea_id):
        """Saca a un cliente de la lista (hoy no). Solo antes de que le salga el mensaje."""
        usuario = self._za_quien(permitir_agente=False)
        linea_id = _entero(linea_id, 'linea_id', minimo=1)
        linea = self.env['dcasa.za.lote.linea'].sudo().browse(linea_id).exists()
        if not linea:
            raise UserError(self.env._('Ese cliente ya no está en la lista.'))
        lote = self._za_lote_para(linea.lote_id.id, usuario, bloquear=True)
        linea.invalidate_recordset()
        if linea.estado not in L.ESTADOS_SIN_ENVIAR:
            raise UserError(self.env._('A %s ya no se le puede quitar: su mensaje ya salió o ya no estaba en la lista.',
                                       linea.partner_id.display_name))
        linea.write({'estado': 'quitada'})
        self.env['dcasa.za.evento']._anotar(
            linea.caso_id, 'masivo', self.env['dcasa.conversacion']._za_canal_de(usuario),
            self.env._('%s lo quitó del envío masivo de hoy.', usuario.name), usuario,
            datos={'lote_id': lote.id, 'linea_id': linea.id})
        return {'linea': linea._como_dict(), 'lote': self._za_lote_como_dict(lote, usuario)}

    @api.model
    def za_lote_descartar(self, lote_id):
        """«Hoy no»: ya no sale lo que falta de la lista. Lo que ya estaba programado sigue su camino (cada mensaje
        programado se puede cancelar desde su chat)."""
        usuario = self._za_quien(permitir_agente=False)
        lote = self._za_lote_para(lote_id, usuario, bloquear=True)
        if lote.estado == 'descartado':
            raise UserError(self.env._('Esa lista ya se descartó.'))
        faltan = lote.linea_ids.filtered(lambda lin: lin.estado in L.ESTADOS_SIN_ENVIAR)
        faltan.write({'estado': 'quitada'})
        lote.write({'estado': 'descartado'})
        self.env['dcasa.za.evento']._anotar(
            None, 'masivo', self.env['dcasa.conversacion']._za_canal_de(usuario),
            self.env._('%(quien)s descartó el envío masivo (%(n)s clientes sin enviar).', quien=usuario.name,
                       n=len(faltan)), usuario, datos={'lote_id': lote.id})
        return {'lote': self._za_lote_como_dict(lote, usuario), 'quitados': len(faltan)}

    # ------------------------------------------------------------------
    # Aprobar
    # ------------------------------------------------------------------

    @api.model
    def za_lote_aprobar(self, lote_id):
        """La persona aprueba la lista (ver el contrato arriba). Idempotente: si quedan renglones sin enviar, se vuelve
        a llamar."""
        usuario = self._za_quien(permitir_agente=False)
        self._za_exigir_persona(usuario)
        self._za_exigir_envio_masivo()
        lote = self._za_lote_para(lote_id, usuario, bloquear=True)
        ajustes = self.env['dcasa.za.ajustes'].obtener()
        puede, por_que = self._za_puede_aprobar(lote, usuario, ajustes)
        if not puede:
            raise UserError(por_que)
        self._za_guardia_disponible()
        canal = self.env['dcasa.conversacion']._za_canal_de(usuario)
        if lote.estado == 'borrador':
            lote.write({'estado': 'aprobado', 'aprobado_por': usuario.id, 'aprobado_en': fields.Datetime.now()})
            lote.linea_ids.filtered(lambda lin: lin.estado == 'borrador').write({'estado': 'pendiente',
                                                                                 'ia_pendiente': False})
            clientes = len(lote.linea_ids.filtered(lambda lin: lin.estado == 'pendiente'))
            self.env['dcasa.za.evento']._anotar(
                None, 'masivo', canal, self.env._('%(quien)s aprobó el envío masivo (%(n)s clientes).',
                                                  quien=usuario.name, n=clientes), usuario,
                datos={'lote_id': lote.id})
        resultado = self._za_lote_enviar_tanda(lote, usuario, ajustes, canal)
        lote.invalidate_recordset()
        resultado['lote'] = self._za_lote_como_dict(lote, usuario)
        return resultado

    @api.model
    def _za_guardia_disponible(self):
        """La guardia de salida de Juan tiene que contestar antes de empezar: si no, no se manda nada (falla
        cerrado)."""
        revisar = getattr(self.env['dcasa.juan.cliente'], 'revisar_texto', None)
        respuesta = revisar('Hola', 'whatsapp_qr', autor='persona') if revisar else None
        if not isinstance(respuesta, dict) or not respuesta.get('ok'):
            raise UserError(self.env._('La guardia de salida no contesta: no se envía nada. Inténtalo en unos '
                                       'minutos.'))

    @api.model
    def _za_linea_ya_no_sirve(self, linea, caso, contacto, cotizaciones, apartados):
        """Por qué a este cliente ya no se le manda el mensaje que se armó en la mañana (``''`` = sale). Entre que Sofía
        armó la lista y la aprobación pudo pasar de todo."""
        if caso.etapa != 'nuevo' or not caso.abierto or caso.contactado_en:
            return self.env._('Ya no es un cliente nuevo de la Zona (ya se le escribió o el caso se cerró).')
        se_puede, por_que = contacto[0], contacto[1]
        if not se_puede:
            return por_que or self.env._('Ya no se le puede escribir.')
        if linea.plantilla == 'masivo_cotizacion' and caso.id not in cotizaciones:
            return self.env._('Ya no tiene una cotización abierta.')
        if linea.plantilla == 'masivo_apartado' and caso.id not in apartados:
            return self.env._('Ya no tiene el apartado vigente.')
        return ''

    @api.model
    def _za_lote_enviar_tanda(self, lote, usuario, ajustes, canal):
        """Envía (o programa) hasta ``LINEAS_POR_LLAMADA`` renglones aprobados. Cada uno pasa por ``_za_enviar``; lo
        que un freno no deja pasar se salta con su porqué."""
        pendientes = lote.linea_ids.filtered(lambda lin: lin.estado == 'pendiente').sorted(
            lambda lin: (lin.secuencia, lin.id))[:LINEAS_POR_LLAMADA]
        cuenta = {'enviadas': 0, 'programadas': 0, 'saltadas': 0}
        detenido = ''
        if pendientes:
            casos = pendientes.caso_id
            contacto = casos._estado_de_contacto()
            cotizaciones, apartados = casos._cotizaciones_abiertas(), casos._apartados()
            cola = list(pendientes)
            plan = self._za_plan_vivo(len(cola), ajustes)
            replanes = 0
            while cola:
                linea, caso = cola[0], cola[0].caso_id
                motivo = self._za_linea_ya_no_sirve(linea, caso, contacto[caso.id], cotizaciones, apartados)
                if not motivo:
                    if not plan:
                        detenido = self.env._('No caben más en los próximos %s días con el límite por hora de '
                                              'Ajustes: vuelve a aprobar mañana.', RR.MAX_DIAS_ADELANTE)
                        break
                    hora, cuando = plan[0]
                    veredicto, dato = self._za_lote_enviar_una(linea, usuario, ajustes, hora, cuando)
                    if veredicto == 'sin_lugar':   # otra ráfaga u otra aprobación llenó esa hora: se calcula de nuevo
                        replanes += 1
                        plan = self._za_plan_vivo(len(cola), ajustes)
                        if replanes > 3 or not plan:
                            detenido = self.env._('El límite por hora se llenó con otros envíos: vuelve a aprobar en '
                                                  'un momento.')
                            break
                        continue
                    if veredicto == 'para':
                        detenido = dato
                        break
                    if veredicto == 'ok':
                        plan.pop(0)
                        programado = self._za_lote_anotar_salida(linea, dato, hora, lote, usuario, canal)
                        cuenta['programadas' if programado else 'enviadas'] += 1
                        cola.pop(0)
                        continue
                    motivo = dato
                self._za_lote_saltar(linea, motivo, lote, usuario, canal)   # ya no sirve, o un freno no lo dejó
                cuenta['saltadas'] += 1
                cola.pop(0)
        faltan = len(lote.linea_ids.filtered(lambda lin: lin.estado == 'pendiente'))
        return {**cuenta, 'faltan': faltan, 'detenido': detenido}

    @api.model
    def _za_lote_enviar_una(self, linea, usuario, ajustes, hora, cuando):
        """Envía el mensaje de un renglón por ``_za_enviar``, apartando su lugar de la hora (``_za_enviar_con_lugar``:
        SIN savepoint, porque un envío inmediato hace un COMMIT de verdad que se lo llevaría; si falla antes de ese
        COMMIT el lugar se devuelve y si falla después queda gastado). Devuelve ``(veredicto, dato)``: ``ok`` con el
        resultado del envío; ``sin_lugar`` si esa hora se llenó; ``salta`` con el porqué; o ``para`` con el porqué si
        el error le va a pasar igual a todos los que siguen."""
        try:
            resultado = self._za_enviar_con_lugar(
                linea.caso_id.id, linea.texto, _iso(cuando) if cuando else None, usuario, hora,
                self._za_limite_por_hora(ajustes))
            if resultado is None:
                return 'sin_lugar', None
            if resultado.get('ya_estaba'):
                raise UserError(self.env._('Ya se le había escrito este mismo mensaje.'))
        except PG_CONCURRENCY_EXCEPTIONS_TO_RETRY:
            raise
        except UserError as error:
            motivo = str(error.args[0] if error.args else error)
            return ('para' if self._za_error_de_todos(motivo) else 'salta'), motivo
        except Exception:   # noqa: BLE001 — lo de un cliente nunca tumba a los demás
            _logger.exception('Zona de Ataque: falló el envío masivo al caso %s', linea.caso_id.id)
            return 'salta', self.env._('No se pudo enviar (error inesperado; quedó anotado para soporte).')
        return 'ok', resultado

    @api.model
    def _za_lote_anotar_salida(self, linea, resultado, hora, lote, usuario, canal):
        """Deja en el renglón cómo salió (enviado o programado, y cuándo) y en el libro. Devuelve si quedó
        programado."""
        caso = linea.caso_id
        asiento = self.env['dcasa.primer.contacto'].sudo().search([
            ('partner_id', '=', caso.partner_id.id), ('motivo', '=', 'zona')], order='id desc', limit=1)
        programado = bool(resultado.get('programado'))
        sale = H.de_iso(resultado['programado_para']) if programado and resultado.get('programado_para') else False
        linea.sudo().write({'estado': 'programada' if programado else 'enviada', 'sale_en': sale, 'hora_cupo': hora,
                            'primer_contacto_id': asiento.id or False, 'motivo_salto': False})
        horario = self.env['dcasa.juan.ajustes'].obtener().horario()
        cuando = self.env._('sale el %s', H.texto_fecha_hora(sale, horario)) if sale else self.env._('salió al aprobar')
        self.env['dcasa.za.evento']._anotar(
            caso, 'masivo', canal, self.env._('Envío masivo: %s.', cuando), usuario,
            datos={'lote_id': lote.id, 'linea_id': linea.id, 'programado': programado})
        return programado

    @api.model
    def _za_lote_saltar(self, linea, motivo, lote, usuario, canal):
        """El renglón no sale: queda «saltada» con su porqué y en el libro."""
        linea.sudo().write({'estado': 'saltada', 'motivo_salto': motivo[:300]})
        self.env['dcasa.za.evento']._anotar(
            linea.caso_id, 'masivo', canal, self.env._('Envío masivo: se saltó (%s).', motivo[:200]), usuario,
            datos={'lote_id': lote.id, 'linea_id': linea.id, 'saltado': True})

    @api.model
    def _za_error_de_todos(self, mensaje):
        """¿Este error le va a pasar igual a todos los que siguen? (el botón rojo, el QR caído o la guardia sin
        contestar): entonces se detiene la aprobación y lo que falta queda sin enviar, no «saltado»."""
        pistas = ('pausada', 'botón rojo', 'no está conectado', 'está apagado', 'no_se_pudo_revisar',
                  'guardia de salida no está disponible')
        return any(pista in mensaje for pista in pistas)

    # ------------------------------------------------------------------
    # La medición
    # ------------------------------------------------------------------

    @api.model
    def za_lote_resultados(self, lote_id):
        """Qué pasó con la lista: cuántos salieron, cuántos contestaron, cuántos compraron y cuántos se dieron de
        baja."""
        usuario = self._za_quien()
        lote = self._za_lote_para(lote_id, usuario)
        ahora = fields.Datetime.now()
        lineas = lote.linea_ids.sorted(lambda lin: (lin.secuencia, lin.id))
        datos = lineas._calcular_resultados()
        salieron = [lin for lin in lineas if datos[lin.id]['salio']]
        enviados = len(salieron)
        compraron = [lin for lin in salieron if datos[lin.id]['ventas']]
        totales = {
            'clientes': len(lineas), 'enviados': enviados,
            'por_salir': len([lin for lin in lineas if lin.estado == 'programada' and not datos[lin.id]['salio']
                              and lin.sale_en and lin.sale_en > ahora]),
            'no_salieron': len([lin for lin in lineas if lin.estado == 'programada' and not datos[lin.id]['salio']
                                and not (lin.sale_en and lin.sale_en > ahora)]),
            'sin_enviar': len([lin for lin in lineas if lin.estado in L.ESTADOS_SIN_ENVIAR]),
            'quitados': len([lin for lin in lineas if lin.estado == 'quitada']),
            'saltados': len([lin for lin in lineas if lin.estado == 'saltada']),
            'respuestas': len([lin for lin in salieron if datos[lin.id]['respondio']]),
            'compraron': len(compraron), 'ventas': sum(datos[lin.id]['ventas'] for lin in salieron),
            'bajas': len([lin for lin in salieron if datos[lin.id]['baja']]),
        }
        for clave, cuenta in (('tasa_respuesta', 'respuestas'), ('tasa_venta', 'compraron'), ('tasa_baja', 'bajas')):
            totales[clave] = round(100.0 * totales[cuenta] / enviados, 1) if enviados else None
        return {
            'lote': self._za_lote_como_dict(lote, usuario), 'totales': totales,
            'lineas': [{'id': lin.id, 'caso_id': lin.caso_id.id, 'cliente': lin.partner_id.display_name,
                        'estado': lin.estado, 'salio': datos[lin.id]['salio'],
                        'salio_en': _iso(datos[lin.id]['salio_en']),
                        'respondio': datos[lin.id]['respondio'], 'respondio_en': _iso(datos[lin.id]['respondio_en']),
                        'ventas': datos[lin.id]['ventas'], 'baja': datos[lin.id]['baja'],
                        'motivo_salto': lin.motivo_salto or ''} for lin in lineas],
        }
