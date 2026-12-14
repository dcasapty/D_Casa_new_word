"""El modo RÁFAGA de la Zona de Ataque: hasta 20 clientes seguidos, un toque cada uno, con un LÍMITE POR HORA.

CONTRATO PARA QUIEN HAGA LA PANTALLA O LAS HERRAMIENTAS (todo exige el rol en el servidor: la persona de la Zona, un
agente o Gerencia; los errores son ``UserError`` o ``AccessError`` en español):

* ``za_rafaga_siguiente(filtro=None)`` → el siguiente cliente de la cola con su mensaje sugerido (la versión «medio»
  de las tres de ``za_sugerencias``; si la IA no está y es un primer mensaje, el texto del envío masivo; nunca un
  texto inventado): ``{activa, aviso, pausada, caso, sugerido{ok, tono, texto, origen, causa, aviso, avisos},
  contexto[], tanda{enviados, maximo, quedan, terminada}, hora{tope, enviados, quedan, abre_en, abre_en_texto}}``.
  ``caso`` es ``None`` cuando no hay quien (``aviso`` dice por qué). Sin tope por hora en Ajustes la ráfaga está
  APAGADA (``activa=False``): nadie inventa una cifra. Solo entran los clientes a quienes nadie les ha escrito y los
  que acaban de contestar, y a los que se puede escribir ahora por el QR: la ráfaga nunca le insiste a quien no ha
  contestado.
* ``za_rafaga_enviar(caso_id, texto, tono)`` → UN toque: el mensaje sale por ``_za_enviar`` del núcleo (todos los
  frenos, la guardia de salida y el botón rojo) y gasta un lugar del límite por hora (hora de Panamá). ``tono`` ∈
  suave · medio · directo · propio (si ella lo escribió o lo cambió). Un doble clic no sale dos veces ni gasta dos
  lugares. Devuelve lo de ``za_enviar`` más ``tanda`` y ``hora``.
* ``za_rafaga_saltar(caso_id)`` → deja a ese cliente para después (no vuelve a salir en esta tanda).
  ``za_rafaga_terminar()`` → termina la tanda.

El límite por hora lo cuenta ``dcasa.za.cupo`` (un solo ``UPDATE`` con condición: dos clics a la vez, o una ráfaga y
un envío masivo a la vez, no se pasan del tope). Todo envío queda en el libro (``dcasa.za.evento``, tipo «rafaga»).
"""
from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM
from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.exceptions import UserError

from . import rafaga_reglas as RR
from . import reglas as R
from .ajustes import es_gerencia, es_persona
from .caso_api import MAX_CASOS_EN_LA_COLA, _entero, _iso

APAGADA = ('La ráfaga está apagada: pon un tope por hora en Ajustes › Zona de Ataque (clientes por hora) para '
           'encenderla.')
CASOS_POR_REVISION = 25   # de a cuántos se les pregunta si se les puede escribir (una pregunta al Worker por tanda)
MAX_CASOS_A_REVISAR = 200
MAX_CONTEXTO = 3          # los últimos mensajes que se le enseñan a quien va a tocar «enviar»


class ZaCasoRafaga(models.Model):
    _inherit = 'dcasa.za.caso'

    # ------------------------------------------------------------------
    # Lo que se ve
    # ------------------------------------------------------------------

    @api.model
    def _za_hora_de_la_rafaga(self, ajustes=None, ahora=None):
        """Cuántos van en esta hora de Panamá, cuántos caben y, si ya se llenó, cuándo vuelve a haber lugar."""
        ajustes = ajustes or self.env['dcasa.za.ajustes'].obtener()
        horario = self.env['dcasa.juan.ajustes'].obtener().horario()
        ahora = ahora or fields.Datetime.now()
        limite = self._za_limite_por_hora(ajustes)
        hora = RR.inicio_de_la_hora(ahora, horario)
        usados = self.env['dcasa.za.cupo']._usados(hora)
        enviados = usados.get(hora, 0)
        abre = RR.cuando_abre(ahora, horario, limite, usados) if limite and enviados >= limite else None
        quedan = max(limite - enviados, 0) if limite else 0
        cupo_hoy = self._za_cupo_del_ritmo_hoy(ahora)
        if cupo_hoy is not None and quedan > cupo_hoy:
            quedan = cupo_hoy   # el ritmo del QR ya no deja salir más hoy: la pantalla no promete de más
        return {'tope': limite or None, 'enviados': enviados, 'quedan': quedan,
                'desde': _iso(hora), 'abre_en': _iso(abre),
                'abre_en_texto': H.texto_hora_amable(H.a_local(abre, horario).time()) if abre else ''}

    @api.model
    def _za_limite_por_hora(self, ajustes=None):
        """Los clientes por hora de la ráfaga y del envío masivo: «Clientes por hora» de la Zona y, si el ritmo del
        WhatsApp de seguimiento está encendido con tope por hora (Ajustes de Juan), el menor de los dos: la pantalla no
        promete más de lo que va a salir. 0 = apagados, como siempre."""
        ajustes = ajustes or self.env['dcasa.za.ajustes'].obtener()
        limite = ajustes.rafaga_por_hora
        juan = self.env['dcasa.juan.ajustes'].obtener()
        if limite and juan.qr_ritmo_activo and juan.qr_tope_hora:
            limite = min(limite, juan.qr_tope_hora)
        return limite

    @api.model
    def _za_cupo_del_ritmo_hoy(self, ahora=None):
        """Cuántos mensajes más deja salir hoy el ritmo del QR (lo que falta del cupo del día, descontando lo que ya
        espera en su fila), o ``None`` si no hay ritmo o no tiene tope del día."""
        juan = self.env['dcasa.juan.ajustes'].obtener()
        if not juan.qr_ritmo_activo:
            return None
        Mensaje = self.env['dcasa.mensaje'].sudo()
        estado = Mensaje._ritmo_estado(juan, ahora)
        if estado['cupo_dia'] is None:
            return None
        en_fila = Mensaje.search_count([('dcasa_ritmo_retenido', '=', True), ('estado_envio', '=', 'programado')])
        return max(estado['cupo_dia'] - estado['en_dia'] - en_fila, 0)

    @api.model
    def _za_texto_del_tope(self, hora):
        return self.env._('Llegaste al tope de %(tope)s clientes por hora. Puedes seguir a las %(hora)s (hora de '
                          'Panamá).', tope=hora['tope'], hora=hora['abre_en_texto'])

    # ------------------------------------------------------------------
    # El siguiente de la cola
    # ------------------------------------------------------------------

    @api.model
    def za_rafaga_siguiente(self, filtro=None):
        """El siguiente cliente de la ráfaga, con su mensaje sugerido (ver el contrato arriba)."""
        usuario = self._za_quien()
        ajustes = self.env['dcasa.za.ajustes'].obtener()
        if filtro is None:
            filtro = 'mios' if es_persona(usuario) and not es_gerencia(usuario) else 'todos'
        if filtro not in R.FILTROS_DE_LA_COLA:
            raise UserError(self.env._('Ese filtro no existe. Los que hay: %s.', ', '.join(R.FILTROS_DE_LA_COLA)))
        tanda = self.env['dcasa.za.tanda']._abierta_de(usuario, crear=bool(ajustes.rafaga_por_hora))
        respuesta = {'activa': bool(ajustes.rafaga_por_hora), 'aviso': '', 'pausada': bool(ajustes.pausada),
                     'caso': None, 'sugerido': None, 'contexto': [], 'tanda': tanda._como_dict(),
                     'hora': self._za_hora_de_la_rafaga(ajustes)}
        if not ajustes.rafaga_por_hora:
            respuesta['aviso'] = APAGADA
            return respuesta
        if ajustes.pausada:
            respuesta['aviso'] = self.env._('La Zona de Ataque está pausada (botón rojo): nada se envía hasta que '
                                            'Gerencia la reanude.')
            return respuesta
        disponible, por_que = self.env['dcasa.conversacion']._dcasa_qr_disponible()
        if not disponible:
            respuesta['aviso'] = por_que
            return respuesta
        if not respuesta['hora']['quedan']:
            respuesta['aviso'] = self._za_texto_del_tope(respuesta['hora'])
            return respuesta
        caso = self._za_rafaga_elegir(usuario, filtro, tanda)
        if not caso:
            respuesta['aviso'] = self.env._('No queda nadie para la ráfaga: los que faltan ya tienen mensaje o esperan '
                                            'a que contesten.')
            return respuesta
        mensajes = caso._za_mensajes_para_sugerir()
        respuesta.update({'caso': caso._za_fila(self._za_contacto_de(caso), usuario),
                          'sugerido': caso._za_rafaga_sugerido(),
                          'contexto': [{'autor': m['autor'], 'texto': m['texto'], 'ts': m['ts']}
                                       for m in mensajes[-MAX_CONTEXTO:]]})
        return respuesta

    @api.model
    def _za_rafaga_elegir(self, usuario, filtro, tanda):
        """El primer caso de la cola que la ráfaga puede tocar: abierto, sin esperar a una persona, que nadie más tiene
        tomado, que no se vio ya en esta tanda y al que se le puede escribir ahora por el QR. Solo si nadie le ha
        escrito todavía o si acaba de contestar (nunca se le insiste a quien no ha contestado)."""
        ahora = fields.Datetime.now()
        abiertos = self.sudo().search([('abierto', '=', True), ('espera_persona', '=', False)],
                                      limit=MAX_CASOS_EN_LA_COLA) - tanda.sudo().caso_ids
        ya_escrito = self._za_ya_escrito_en(abiertos, ahora)
        por_filtro = {
            'mios': lambda c: c.persona_id == usuario or (c.reclamado_por == usuario and c.reclamado_hasta
                                                          and c.reclamado_hasta > ahora),
            'por_escribir': lambda c: not ya_escrito(c), 'ya_escritos': ya_escrito,
            'todos': lambda c: True, 'libres': lambda c: not c.persona_id,
            'respondieron': lambda c: c.espera_respuesta,
            'cotizacion': lambda c: c.motivo_ingreso == 'cotizacion' or c.etapa == 'cotizado' or bool(c.cotizacion_id),
            'calientes': lambda c: c.temperatura == CRM.CALIENTE,
            'apartados': lambda c: c.motivo_ingreso == 'apartado' or bool(c.apartado_id),
            'sin_seguimiento': lambda c: c.motivo_ingreso == 'sin_seguimiento',
            'esperan_persona': lambda c: c.espera_persona,
            'ventana_abierta': lambda c: c.ventana_estado == 'abierta',
            'ventana_cerrada': lambda c: c.ventana_estado == 'cerrada',
        }
        solo_agente = self._za_solo_agente(usuario)

        def le_toca(caso):
            dueno = caso.reclamado_por
            if dueno and dueno != usuario and caso.reclamado_hasta and caso.reclamado_hasta > ahora:
                return False
            if solo_agente and caso.atiende == 'persona' and caso.reclamado_por != usuario:
                return False
            return caso.etapa == 'nuevo' or caso.espera_respuesta

        candidatos = abiertos.filtered(por_filtro[filtro]).filtered(le_toca).sorted(
            key=lambda c: (not c.espera_respuesta, -c.puntuacion, c.pasado_en or ahora, c.id))
        for inicio in range(0, min(len(candidatos), MAX_CASOS_A_REVISAR), CASOS_POR_REVISION):
            tanda_de_casos = candidatos[inicio:inicio + CASOS_POR_REVISION]
            contacto = tanda_de_casos._estado_de_contacto()
            for caso in tanda_de_casos:
                if contacto[caso.id][0]:
                    return caso
        return self.browse()

    def _za_rafaga_sugerido(self):
        """El mensaje que se le propone a la persona: la versión «medio» de las tres. Si la IA no contesta y es un
        primer mensaje, el texto del envío masivo con su nombre y su producto (de Gerencia, con los datos de la
        ficha); si no, sin texto y con la causa: nunca se inventa uno."""
        self.ensure_one()
        versiones = self._za_versiones()
        if versiones['ok']:
            elegida = next((v for v in versiones['versiones'] if v['tono'] == RR.TONO_MEDIO), versiones['versiones'][0])
            return {'ok': True, 'tono': elegida['tono'], 'texto': elegida['texto'], 'origen': 'ia',
                    'causa': None, 'aviso': '', 'avisos': versiones['avisos']}
        primer_mensaje = self.etapa == 'nuevo' and not self.conversacion_id.sudo().ultimo_mensaje_cliente
        texto = self._za_primer_mensaje() if primer_mensaje else ''
        if texto:
            return {'ok': True, 'tono': RR.TONO_MEDIO, 'texto': texto, 'origen': 'plantilla',
                    'causa': versiones['causa'], 'avisos': [],
                    'aviso': self.env._('La IA no escribió el mensaje (%s): este es el texto de siempre con su '
                                        'nombre y su producto.', versiones['aviso'].rstrip('.'))}
        return {'ok': False, 'tono': None, 'texto': '', 'origen': None, 'causa': versiones['causa'],
                'aviso': versiones['aviso'], 'avisos': []}

    # ------------------------------------------------------------------
    # Un toque
    # ------------------------------------------------------------------

    @api.model
    def za_rafaga_enviar(self, caso_id, texto, tono):
        """Envía el mensaje a este cliente (un toque de la ráfaga). Ver el contrato arriba."""
        usuario = self._za_quien(escribe=True)
        ajustes = self.env['dcasa.za.ajustes'].obtener()
        if not ajustes.rafaga_por_hora:
            raise UserError(APAGADA)
        if tono not in RR.TONOS_VALIDOS:
            raise UserError(self.env._('El tono tiene que ser uno de: %s.', ', '.join(RR.TONOS_VALIDOS)))
        caso_id = _entero(caso_id, 'caso_id', minimo=1)
        if not isinstance(texto, str) or not texto.strip():
            raise UserError(self.env._('Escribe el mensaje antes de enviarlo.'))
        texto = texto.strip()
        caso = self._za_caso_para(caso_id)
        Tanda = self.env['dcasa.za.tanda']
        tanda = Tanda._abierta_de(usuario, crear=True)
        if tanda.enviados >= RR.CLIENTES_POR_TANDA:
            tanda._cerrar()
            raise UserError(self.env._('Ya enviaste los %s de esta tanda. Empieza otra con «Siguiente».',
                                       RR.CLIENTES_POR_TANDA))
        chat = caso.conversacion_id.sudo()
        repetido = bool(chat) and bool(self._za_ya_salio(chat, texto, usuario))
        if not repetido and self._za_enviado_en_la_tanda(tanda, caso):
            raise UserError(self.env._('A este cliente ya le escribiste en esta tanda.'))
        horario = self.env['dcasa.juan.ajustes'].obtener().horario()
        hora = RR.inicio_de_la_hora(fields.Datetime.now(), horario)
        if repetido:   # el doble clic de algo que ya salió no gasta lugar: ``_za_enviar`` devuelve lo de la primera vez
            resultado = self._za_enviar(caso_id, texto, None, usuario)
        else:
            resultado = self._za_enviar_con_lugar(caso_id, texto, None, usuario, hora,
                                                  self._za_limite_por_hora(ajustes))
            if resultado is None:
                raise UserError(self._za_texto_del_tope(self._za_hora_de_la_rafaga(ajustes)))
        if not resultado.get('ya_estaba'):
            tanda = tanda.sudo()
            tanda.write({'enviados': tanda.enviados + 1, 'caso_ids': [(4, caso.id)]})
            self.env['dcasa.za.evento']._anotar(
                caso, 'rafaga', self.env['dcasa.conversacion']._za_canal_de(usuario),
                self.env._('Ráfaga: mensaje %(n)s de %(max)s, tono «%(tono)s».', n=tanda.enviados,
                           max=RR.CLIENTES_POR_TANDA, tono=tono), usuario,
                datos={'tono': tono, 'tanda_id': tanda.id, 'numero': tanda.enviados})
            if tanda.enviados >= RR.CLIENTES_POR_TANDA:
                tanda._cerrar()
        resultado.update({'tanda': tanda.sudo()._como_dict(), 'hora': self._za_hora_de_la_rafaga(ajustes)})
        return resultado

    @api.private
    @api.model
    def _za_enviar_con_lugar(self, caso_id, texto, programar_para, usuario, hora, limite):
        """Aparta un lugar de la hora que empieza en ``hora`` y envía por ``_za_enviar`` del núcleo (la ráfaga y el
        envío masivo pasan por aquí). Devuelve lo de ``_za_enviar`` o ``None`` si esa hora ya no tiene lugar.

        SIN SAVEPOINT: un envío inmediato por el QR hace un COMMIT de verdad (``transaccion.confirmar``) y se lleva
        cualquier savepoint abierto (el RELEASE de después revienta aunque el mensaje salió). El lugar se aparta y se
        confirma solo (``dcasa.za.cupo._apartar``) y, si el envío falla, ``_devolver_tras_fallo`` lo devuelve cuando el
        mensaje no quedó en la base (un freno, la guardia, el botón rojo: todo pasa antes del COMMIT del envío) y lo
        deja gastado cuando sí quedó (el error vino después: el mensaje está «por enviar»; el límite no se pasa por
        error). Si el mensaje ya había salido antes (``ya_estaba``, un reintento) el lugar de ahora sobra y se
        devuelve."""
        Cupo = self.env['dcasa.za.cupo']
        if not Cupo._apartar(hora, 1, limite):
            return None
        ultimo = self.env['dcasa.mensaje'].sudo().search([], order='id desc', limit=1).id or 0
        try:
            resultado = self._za_enviar(caso_id, texto, programar_para, usuario)
        except Exception:
            Cupo._devolver_tras_fallo(hora, 1, lambda: self._za_quedo_un_mensaje(caso_id, usuario, ultimo))
            raise
        if resultado.get('ya_estaba'):
            Cupo._liberar(hora, 1)
        return resultado

    @api.private
    @api.model
    def _za_quedo_un_mensaje(self, caso_id, usuario, despues_de):
        """¿Quedó en la base un mensaje de ``usuario`` para este cliente por el QR, posterior al id ``despues_de``?
        (con eso se sabe, tras un fallo y su rollback, si el lugar de la hora se gastó de verdad)."""
        caso = self.sudo().browse(caso_id).exists()
        chat = self.env['dcasa.conversacion']._dcasa_conversacion_qr(caso.partner_id.sudo()) if caso else False
        return bool(chat) and bool(self.env['dcasa.mensaje'].sudo().search_count([
            ('id', '>', despues_de), ('conversacion_id', '=', chat.id), ('usuario_id', '=', usuario.id),
            ('tipo', '=', 'mensaje'), ('estado_envio', '!=', 'fallido')], limit=1))

    @api.model
    def _za_enviado_en_la_tanda(self, tanda, caso):
        """¿Ya se le escribió a este cliente por la ráfaga de esta tanda? (el libro lo dice)."""
        return bool(self.env['dcasa.za.evento'].sudo().search_count([
            ('caso_id', '=', caso.id), ('tipo', '=', 'rafaga'), ('cuando', '>=', tanda.sudo().inicio)], limit=1))

    @api.model
    def za_rafaga_saltar(self, caso_id):
        """Deja a este cliente para después: no vuelve a salir en esta tanda. Devuelve la tanda."""
        usuario = self._za_quien(escribe=True)
        caso = self._za_caso_para(caso_id, abierto=False)
        tanda = self.env['dcasa.za.tanda']._abierta_de(usuario, crear=True).sudo()
        if caso not in tanda.caso_ids:
            tanda.write({'saltados': tanda.saltados + 1, 'caso_ids': [(4, caso.id)]})
        return tanda._como_dict()

    @api.model
    def za_rafaga_terminar(self):
        """Termina la tanda abierta (la próxima empieza de cero). Devuelve la tanda tal como quedó."""
        usuario = self._za_quien()
        tanda = self.env['dcasa.za.tanda']._abierta_de(usuario)
        datos = tanda._como_dict()
        tanda._cerrar()
        datos['terminada'] = True
        return datos

