"""La caja de escribir de la Zona con las herramientas de Conversaciones (pedido de la dueña, 2026-12-18: «enviar
cotizaciones, guardar respuestas rápidas, enviar fotos, la varita mágica de escribir… todo lo que una persona en
conversaciones puede hacer») y la calculadora de envíos a un clic («buscar un lugar y poder calcular el envío… sin salir
de la zona… enviar el precio del envío»).

Regla de oro: TODO lo que lee el cliente sale por los caminos de la Zona (``caso_api._za_enviar`` y
``cierre_api._za_mandar``), con todos sus frenos: el botón rojo, «No contactar», el candado de turno, la ventana de 24
horas del WhatsApp oficial o el QR (``_za_oficial_para_escribir``), la guardia de salida y el doble clic. Aquí no se
manda nada por la puerta de Conversaciones.

CONTRATO PARA LA PANTALLA
-------------------------
* ``za_caja(caso_id)`` → ``{rapidas[], equipo[], puede_guardar_rapidas, limites{adjuntos, bytes, respuesta, nota}}``:
  lo que la caja necesita al abrir un cliente. Las respuestas rápidas son LAS MISMAS de Conversaciones
  (``dcasa.respuesta.rapida``): una sola lista para todo el equipo.
* ``za_texto_rapida(caso_id, atajo)`` → ``{atajo, texto}``: el texto ya armado para este cliente (su nombre, el horario,
  la dirección). Va a la caja; sale con «Enviar» (``za_enviar``), nunca directo.
* ``za_guardar_rapida(atajo, texto, descripcion=None)`` → la lista nueva. Quien puede crearlas en Conversaciones
  (Gerencia de ventas) y, desde el 2026-12-19, la PERSONA de la Zona (el dueño: «la persona tiene los mismos poderes;
  los frenos de más, solo para los agentes de IA»). Un agente de IA no. Solo agrega: no cambia ni borra ninguna.
* ``za_reintentar(caso_id, mensaje_id)`` → ``{mensaje, salio, caso}``: «Reintentar» un mensaje de la Zona que no salió
  (como en Conversaciones), con los frenos del caso (botón rojo, «No contactar», candado de turno).
* ``za_subir_adjunto(caso_id, nombre, datos, mimetype=None)`` → ``{adjunto{id, nombre, mime, tamano, tipo}}``: una foto
  o un documento propio (lo mismo que acepta Conversaciones: fotos, PDF, Word, Excel y texto, hasta 10 MB). Queda sin
  enviar hasta que ``za_enviar(…, adjuntos_ids=[…])`` lo manda. ``za_descartar_adjunto(adjunto_id)`` lo quita.
* ``za_nota(caso_id, texto, menciones=None, tarea_para=None)`` → una nota interna en el chat del QR (el cliente nunca
  la ve) y en el libro; ``menciones`` avisa a las compañeras como en Conversaciones (y ``tarea_para``, una tarea).
* ``za_envio_buscar(texto, limite=8)`` → los lugares de la calculadora con su precio, tal como los da el motor
  (``dcasa_envios/motor``: aquí no se calcula nada).
* ``za_envio_precio(caso_id, lugar_id)`` → ``{con_precio, lugar, envio, envio_texto, lleva_itbms, total_con_itbms,
  total_con_itbms_texto, texto, frase, puede_agregar}``: el precio del motor y el ITBMS del producto del transportista
  (el mismo de «Agregar envío»), con el texto que se le mandaría al cliente.
* ``za_enviar_envio(caso_id, lugar_id)`` → lo mismo que ``za_enviar`` más ``envio``: «Mandar el precio al cliente».
  El texto lo arma el servidor con el precio del motor (la pantalla nunca manda un monto) y sale por ``_za_mandar``.
* ``za_envio_a_la_cotizacion(caso_id, lugar_id)`` → la cotización de la Zona con el envío sumado: lo mismo que hace
  «Cerrar venta» (``_za_poner_envio``, con su promoción).
"""
import base64
import binascii
from datetime import timedelta

from odoo import api, fields, models
from odoo.addons.dcasa_brian.models.registro import BrianError
from odoo.addons.dcasa_conversaciones.models import adjuntos as A
from odoo.addons.dcasa_conversaciones.models.conversacion import MAX_NOTA as MAX_NOTA_INTERNA
from odoo.addons.dcasa_conversaciones.models.conversacion_panel import MAX_RESPUESTA
from odoo.addons.dcasa_conversaciones.models.conversacion_panel_extra import (
    HORAS_DE_UNA_SUBIDA_SIN_USAR,
    MAX_PENDIENTES,
    tipo_de_archivo,
)
from odoo.addons.dcasa_conversaciones.models.mensaje import adjunto_como_dict
from odoo.exceptions import AccessError, UserError

from .ajustes import es_persona
from .caso_api import _entero, _iso
from .conversacion import CLAVE_PERMISO, PERMISO_DE_LA_ZONA
from .cotizacion_api import ESTADOS_EDITABLES

MODELO_DE_LA_CAJA = 'dcasa.za.caso'
MAX_TEXTO_RAPIDA = 4000
MAX_LUGARES = 20
MAX_TEXTO_LUGAR = 120


class MontosDelEnvio(frozenset):
    """Los montos del envío que el motor acaba de dar y que la guardia de salida puede dejar pasar en ESTE envío.

    Viaja en el contexto como objeto (no como texto): por RPC solo llega JSON, así que nadie puede colarle a la guardia
    un monto desde afuera (mismo truco que ``PERMISO_DE_LA_ZONA``)."""


CLAVE_MONTOS_DEL_ENVIO = 'dcasa_za_montos_del_envio'


def dinero(valor):
    """«$1,234.50»: como los demás montos que la Zona declara a la guardia (``_precios_permitidos``)."""
    return f'${valor:,.2f}'


class ZaCasoCaja(models.Model):
    _inherit = 'dcasa.za.caso'

    # ------------------------------------------------------------------
    # Ayudas del envío por la caja (las usa ``caso_api._za_enviar``)
    # ------------------------------------------------------------------

    def _za_adjuntos_de_la_caja(self, adjuntos_ids, usuario):
        """Los archivos que ``usuario`` subió para ESTE caso con ``za_subir_adjunto`` (o que ya salieron en un mensaje
        suyo hace un momento: el doble clic). Hasta cinco, como en Conversaciones."""
        self.ensure_one()
        Adjunto = self.env['ir.attachment'].sudo()
        if not adjuntos_ids:
            return Adjunto
        if not isinstance(adjuntos_ids, (list, tuple)) or len(adjuntos_ids) > A.MAX_ADJUNTOS:
            raise UserError(self.env._('Puedes adjuntar hasta %s archivos por mensaje.', A.MAX_ADJUNTOS))
        ids = [_entero(i, 'adjuntos_ids', minimo=1) for i in adjuntos_ids]
        adjuntos = Adjunto.browse(list(dict.fromkeys(ids))).exists()
        if len(adjuntos) != len(set(ids)):
            raise UserError(self.env._('Alguno de los archivos ya no existe. Súbelo otra vez.'))
        chats = (self.conversacion_id | self.conversacion_oficial_id).sudo()
        for adjunto in adjuntos:
            if adjunto.create_uid != usuario:
                raise UserError(self.env._('Solo puedes mandar los archivos que subiste tú.'))
            pendiente = adjunto.res_model == MODELO_DE_LA_CAJA and adjunto.res_id == self.id
            enviado = adjunto.res_model == 'dcasa.mensaje' and \
                self.env['dcasa.mensaje'].sudo().browse(adjunto.res_id).exists().conversacion_id in chats
            if not (pendiente or enviado):
                raise UserError(self.env._('Ese archivo no es de este cliente. Súbelo otra vez aquí.'))
        return adjuntos

    def _za_adjuntos_ya_enviados(self, adjuntos, usuario):
        """El mensaje en el que ya salieron estos archivos (un doble clic o un reintento), o vacío."""
        self.ensure_one()
        Mensaje = self.env['dcasa.mensaje'].sudo()
        if not adjuntos or any(a.res_model != 'dcasa.mensaje' for a in adjuntos):
            return Mensaje
        mensajes = Mensaje.browse(set(adjuntos.mapped('res_id'))).exists()
        if len(mensajes) == 1 and mensajes.usuario_id == usuario:
            return mensajes
        raise UserError(self.env._('Esos archivos ya salieron en otro mensaje. Súbelos otra vez para mandarlos.'))

    @api.model
    def _za_ya_estaba(self, caso, mensaje, usuario):
        """Lo que devuelve un envío que ya había salido (no sale dos veces)."""
        return {'enviado': mensaje.estado_envio == 'enviado', 'programado': mensaje.estado_envio == 'programado',
                'programado_para': _iso(mensaje.programado_para), 'mensaje': mensaje._como_dict(),
                'conversacion_id': mensaje.conversacion_id.id, 'ya_estaba': True,
                'caso': caso._za_fila(self._za_contacto_de(caso), usuario), 'aviso_guardia': None}

    def _za_mensaje_a_citar(self, responde_a):
        """«Citar»: el mensaje del CLIENTE de este caso (del QR o del oficial) al que se responde; si no, un error."""
        self.ensure_one()
        Mensaje = self.env['dcasa.mensaje'].sudo()
        if responde_a in (None, False):
            return Mensaje
        mensaje = Mensaje.browse(_entero(responde_a, 'responde_a', minimo=1)).exists()
        chats = self.conversacion_id | self.conversacion_oficial_id
        if not mensaje or mensaje.conversacion_id not in chats or mensaje.tipo != 'mensaje' \
                or mensaje.autor != 'cliente':
            raise UserError(self.env._('Solo se puede citar un mensaje del cliente de este caso.'))
        return mensaje

    def _za_cita_de(self, chat, cita):
        """La cita solo viaja si es del chat por donde sale el mensaje (una cita del oficial no se puede mostrar en el
        QR): si no, el mensaje sale igual, sin la cita (como en Conversaciones cuando el canal no sabe su id)."""
        return cita if cita and cita.conversacion_id.id == chat.id else self.env['dcasa.mensaje']

    def _za_exigir_sin_freno(self, con_qr=True, volvio=True):
        """Los frenos del caso (botón rojo, caso cerrado, «No contactar», equipo…) para lo que no pasa por la guardia
        (un mensaje que es solo un archivo, o lo que se prepara antes de enviar)."""
        self.ensure_one()
        freno = self._motivo_de_freno(con_qr=con_qr, volvio=volvio)
        if freno:
            raise UserError(freno)

    def _precios_permitidos_en(self, texto):
        """Además de lo de siempre, los montos del envío que el motor acaba de dar para ESTE envío
        (``za_enviar_envio``): sin ellos la guardia de salida borraría el precio del envío por «cifra inventada»."""
        montos = super()._precios_permitidos_en(texto)
        extra = self.env.context.get(CLAVE_MONTOS_DEL_ENVIO)
        if isinstance(extra, MontosDelEnvio):
            montos = sorted(set(montos) | set(extra))
        return montos

    # ------------------------------------------------------------------
    # Lo que la caja necesita al abrir un cliente
    # ------------------------------------------------------------------

    @api.model
    def _za_rapidas(self):
        """Las respuestas rápidas activas (las MISMAS de Conversaciones), sin armar."""
        return [{'id': r.id, 'atajo': r.atajo, 'texto': r.texto, 'descripcion': r.descripcion or ''}
                for r in self.env['dcasa.respuesta.rapida'].sudo().search([('activa', '=', True)])]

    @api.model
    def za_caja(self, caso_id):
        """Lo que la caja de escribir necesita: las respuestas rápidas, a quién se puede mencionar en una nota y los
        límites de los archivos."""
        usuario = self._za_quien()
        self._za_caso_para(caso_id, abierto=False)
        equipo = self.env['dcasa.conversacion']._usuarios_del_panel() - usuario
        return {
            'rapidas': self._za_rapidas(),
            'equipo': [{'id': u.id, 'nombre': u.name} for u in equipo.sorted('name')],
            'puede_guardar_rapidas': self._za_puede_guardar_rapidas(usuario),
            # «✨ Resumen ▾» de la ficha: el resumen con IA de Conversaciones (su interruptor, en Ajustes de Juan).
            'resumen_ia': bool(self.env['dcasa.juan.ajustes'].sudo().obtener().resumen_ia_activo),
            'limites': {'adjuntos': A.MAX_ADJUNTOS, 'bytes': A.MAX_BYTES, 'respuesta': MAX_RESPUESTA,
                        'nota': MAX_NOTA_INTERNA},
        }

    # ------------------------------------------------------------------
    # Respuestas rápidas
    # ------------------------------------------------------------------

    @api.model
    def za_texto_rapida(self, caso_id, atajo):
        """El texto de una respuesta rápida ya armado para este cliente. Va a la caja: sale solo con «Enviar»."""
        self._za_quien(escribe=True)
        caso = self._za_caso_para(caso_id)
        caso.sudo()._za_exigir_sin_freno(con_qr=False, volvio=False)
        Rapida = self.env['dcasa.respuesta.rapida'].sudo()
        respuesta = Rapida.search([('atajo', '=', Rapida._limpiar_atajo(str(atajo or ''))), ('activa', '=', True)],
                                  limit=1)
        if not respuesta:
            raise UserError(self.env._('No existe la respuesta rápida «%s».', atajo))
        chat = (caso.conversacion_id or caso.conversacion_oficial_id).sudo()
        return {'atajo': respuesta.atajo, 'texto': respuesta._armar(chat)}

    @api.model
    def _za_puede_guardar_rapidas(self, usuario):
        """¿Puede guardar respuestas rápidas? Quien puede crearlas en Conversaciones (Gerencia de ventas) y la persona
        de la Zona (2026-12-19); nunca un agente de IA."""
        if self._za_es_agente_de_ia(usuario):
            return False
        return bool(self.env['dcasa.respuesta.rapida'].has_access('create') or es_persona(usuario))

    @api.model
    def za_guardar_rapida(self, atajo, texto, descripcion=None):
        """Guarda una respuesta rápida nueva para TODO el equipo (la misma lista de Conversaciones): Gerencia de ventas
        y la persona de la Zona; un agente de IA no. Solo agrega una nueva: no cambia ni borra las que hay."""
        usuario = self._za_quien(permitir_agente=False)
        if not all(isinstance(v, str) for v in (atajo, texto)) or (descripcion is not None
                                                                     and not isinstance(descripcion, str)):
            raise UserError(self.env._('El atajo, el texto y la descripción son texto.'))
        Rapida = self.env['dcasa.respuesta.rapida']
        if not self._za_puede_guardar_rapidas(usuario):
            raise AccessError(self.env._('Las respuestas rápidas las guardan Gerencia de ventas y la persona de la '
                                         'Zona (las usa todo el equipo).'))
        if len(texto.strip()) > MAX_TEXTO_RAPIDA:
            raise UserError(self.env._('La respuesta rápida es muy larga (máximo %s letras).', MAX_TEXTO_RAPIDA))
        if Rapida.sudo().search_count([('atajo', '=', Rapida._limpiar_atajo(atajo))], limit=1):
            raise UserError(self.env._('Ya existe una respuesta rápida con el atajo «%s».',
                                       Rapida._limpiar_atajo(atajo)))
        # La persona no tiene permiso de crear en el modelo (es de Gerencia): se crea con ``sudo``, ya revisado arriba;
        # ``create_uid`` sigue siendo ella (sudo no cambia el usuario).
        Rapida = Rapida if Rapida.has_access('create') else Rapida.sudo()
        nueva = Rapida.create({'atajo': atajo, 'texto': texto.strip(),
                               'descripcion': (descripcion or '').strip()[:120] or False})
        return {'rapida': {'id': nueva.id, 'atajo': nueva.atajo}, 'rapidas': self._za_rapidas()}

    # ------------------------------------------------------------------
    # «Reintentar» lo que no salió (como en Conversaciones)
    # ------------------------------------------------------------------

    @api.model
    def za_reintentar(self, caso_id, mensaje_id):
        """Vuelve a mandar un mensaje de la Zona que quedó «por enviar» o «no se pudo enviar». Ya pasó por la guardia
        cuando se escribió; aquí se miran otra vez los frenos del caso (botón rojo, «No contactar», el turno)."""
        usuario = self._za_quien(escribe=True)
        mensaje_id = _entero(mensaje_id, 'mensaje_id', minimo=1)
        caso = self._za_caso_para(caso_id, bloquear=True)
        caso = self._za_como(caso, usuario)
        env = caso.env
        if env['dcasa.za.ajustes'].obtener().pausada:
            raise UserError(env._('La Zona de Ataque está pausada (botón rojo): nada se envía hasta que Gerencia la '
                                  'reanude.'))
        if caso.partner_id.dcasa_no_contactar:
            raise UserError(env._('%s pidió que no le escribamos.', caso.partner_id.display_name))
        caso._za_exigir_turno(usuario)
        chats = caso.conversacion_id | caso.conversacion_oficial_id
        mensaje = env['dcasa.mensaje'].browse(mensaje_id).exists()
        es_de_la_zona = bool(mensaje) and mensaje.conversacion_id in chats and mensaje.origen == 'odoo' \
            and mensaje.tipo == 'mensaje' and (mensaje.conversacion_id == caso.conversacion_id
                                               or (caso.pasado_en and mensaje.create_date >= caso.pasado_en))
        if not es_de_la_zona:
            raise UserError(env._('Ese mensaje no es de este cliente en la Zona.'))
        if mensaje.estado_envio not in ('por_enviar', 'fallido'):
            raise UserError(env._('Ese mensaje ya salió: no hace falta reintentarlo.'))
        mensaje.with_context(**{CLAVE_PERMISO: PERMISO_DE_LA_ZONA}).action_reintentar()
        mensaje.invalidate_recordset()
        env['dcasa.za.evento']._anotar(
            caso, 'nota', env['dcasa.conversacion']._za_canal_de(usuario),
            env._('Reintentó un mensaje que no había salido.'), usuario, datos={'mensaje_id': mensaje.id})
        caso.invalidate_recordset()
        return {'mensaje': self._za_mensaje_como_dict(mensaje) if mensaje.exists() else None,
                'salio': bool(mensaje.exists()) and mensaje.estado_envio == 'enviado',
                'caso': caso._za_fila(self._za_contacto_de(caso), usuario)}

    # ------------------------------------------------------------------
    # Archivos propios (fotos y documentos)
    # ------------------------------------------------------------------

    @api.model
    def za_subir_adjunto(self, caso_id, nombre, datos, mimetype=None):
        """Sube una foto o un documento (``datos`` en base64) para mandarlo con el próximo mensaje de ESTE caso. Lo
        mismo que acepta Conversaciones (el contenido se revisa, no solo el nombre). Con la Zona en pausa, el caso
        cerrado o «No contactar», no se sube: no saldría."""
        usuario = self._za_quien(escribe=True)
        caso = self._za_caso_para(caso_id)
        caso.sudo()._za_exigir_sin_freno(con_qr=False, volvio=False)
        if not isinstance(nombre, str) or not isinstance(datos, str) or not datos:
            raise UserError(self.env._('Falta el archivo.'))
        if len(datos) > (A.MAX_BYTES * 4) // 3 + 16:
            raise UserError(self.env._('«%s» pesa demasiado (máximo 10 MB).', A.nombre_seguro(nombre)))
        try:
            contenido = base64.b64decode(datos.partition(',')[2] if datos.startswith('data:') else datos,
                                         validate=True)
        except (binascii.Error, ValueError):
            raise UserError(self.env._('No pude leer el archivo. Súbelo otra vez.')) from None
        nombre = A.nombre_seguro(nombre)
        if not contenido:
            raise UserError(self.env._('«%s» está vacío.', nombre))
        if len(contenido) > A.MAX_BYTES:
            raise UserError(self.env._('«%s» pesa demasiado (máximo 10 MB).', nombre))
        tipo = tipo_de_archivo(nombre, contenido)
        if not tipo:
            raise UserError(self.env._(
                '«%s» no se puede enviar. Adjunta una foto (JPG, PNG, WebP), un PDF, un Word, un Excel o un texto.',
                nombre))
        Adjunto = self.env['ir.attachment'].sudo()
        pendientes = Adjunto.search_count([('res_model', '=', MODELO_DE_LA_CAJA), ('res_id', '=', caso.id),
                                           ('create_uid', '=', usuario.id)])
        if pendientes >= MAX_PENDIENTES:
            raise UserError(self.env._('Tienes muchos archivos sin enviar con este cliente. Envíalos o quítalos antes '
                                       'de subir más.'))
        # (con sudo el autor sigue siendo quien sube: ``create_uid`` es suyo)
        adjunto = Adjunto.create({'name': nombre, 'raw': contenido, 'mimetype': tipo, 'res_model': MODELO_DE_LA_CAJA,
                                  'res_id': caso.id, 'public': False})
        return {'adjunto': adjunto_como_dict(adjunto)}

    @api.model
    def za_descartar_adjunto(self, adjunto_id):
        """Quita un archivo que se subió y todavía no salió (el que ya salió en un mensaje no se toca)."""
        usuario = self._za_quien(escribe=True)
        adjunto_id = _entero(adjunto_id, 'adjunto_id', minimo=1)
        adjunto = self.env['ir.attachment'].sudo().browse(adjunto_id).exists()
        if not adjunto or adjunto.res_model != MODELO_DE_LA_CAJA or adjunto.create_uid != usuario:
            raise UserError(self.env._('Ese archivo no se puede quitar.'))
        adjunto.unlink()
        return {'quitado': adjunto_id}

    # ------------------------------------------------------------------
    # Nota interna y mencionar a una compañera
    # ------------------------------------------------------------------

    @api.model
    def za_nota(self, caso_id, texto, menciones=None, tarea_para=None):
        """Una nota interna (el cliente JAMÁS la ve): en el chat del QR del caso, en la ficha del cliente y en el libro
        de la Zona. ``menciones`` (ids del equipo de ventas) les avisa como en Conversaciones; ``tarea_para``
        (``AAAA-MM-DD``) les deja además una tarea. Sin chat del QR, queda en el libro (y no se puede mencionar)."""
        usuario = self._za_quien(escribe=True)
        caso = self._za_caso_para(caso_id, abierto=False)
        if not isinstance(texto, str) or not texto.strip():
            raise UserError(self.env._('Escribe la nota.'))
        texto = texto.strip()
        if len(texto) > MAX_NOTA_INTERNA:
            raise UserError(self.env._('La nota es muy larga (máximo %s letras).', MAX_NOTA_INTERNA))
        Conversacion = self.env['dcasa.conversacion']
        mencionadas = Conversacion._mencionadas_validas(menciones)
        fecha = None
        if tarea_para not in (None, ''):
            try:
                fecha = fields.Date.to_date(tarea_para) if isinstance(tarea_para, str) else None
            except (ValueError, TypeError):
                fecha = None
            hoy = fields.Date.context_today(self)
            if not fecha or fecha < hoy or fecha > hoy + timedelta(days=366):
                raise UserError(self.env._('La fecha de la tarea no es válida.'))
            if not mencionadas:
                raise UserError(self.env._('Para crear una tarea, menciona con @ a quien la va a hacer.'))
        # Solo en el chat del QR: el WhatsApp oficial lo ve la vendedora de antes, que no se entera de la Zona.
        chat = caso.sudo().conversacion_id
        if mencionadas and not chat:
            raise UserError(self.env._('Este cliente todavía no tiene chat por el QR: la nota se guarda, pero para '
                                       'avisarle a una compañera escríbele primero (o quita la mención).'))
        resultado = {'mensaje': None, 'mencionadas': len(mencionadas), 'telegram': 0, 'tareas': 0}
        if chat:
            nota = self.env['dcasa.mensaje'].sudo()._crear_interno(chat, 'nota', texto, usuario,
                                                                    menciones=mencionadas)
            nota._publicar_en_chatter()
            chat._notificar_panel('mensaje', nota)
            if mencionadas:
                resultado.update(chat.with_user(usuario).sudo()._avisar_mencion(nota, mencionadas, fecha))
            resultado['mensaje'] = nota._como_dict()
        self.env['dcasa.za.evento']._anotar(
            caso, 'nota', Conversacion._za_canal_de(usuario), self.env._('Nota interna: %s', texto[:250]), usuario,
            datos={'menciones': mencionadas.ids or None})
        return resultado

    # ------------------------------------------------------------------
    # El envío: la calculadora a un clic
    # ------------------------------------------------------------------

    @api.model
    def za_envio_buscar(self, texto, limite=8):
        """Busca el lugar como lo dice el cliente en la calculadora de envíos (el motor del servidor: el precio, el
        desglose y la ruta). Solo lectura."""
        self._za_quien()
        if not isinstance(texto, str):
            raise UserError(self.env._('Escribe a dónde va el envío.'))
        limite = _entero(limite, 'limite', minimo=1, maximo=MAX_LUGARES)
        return self.env['dcasa.envio.lugar'].sudo().buscar_para_cotizar(texto[:MAX_TEXTO_LUGAR], limite=limite)

    @api.model
    def _za_cotizacion_de_la_zona(self, caso):
        """La cotización que la Zona arma para este caso (la de «Cerrar venta») y todavía se puede cambiar, o vacía."""
        return self.env['sale.order'].sudo().search([
            ('dcasa_za_caso_id', '=', caso.id), ('state', 'in', ESTADOS_EDITABLES), ('locked', '=', False)],
            order='id desc', limit=1)

    @api.model
    def _za_envio_cifras(self, caso, lugar_id):
        """El precio del envío a ``lugar_id`` como lo da el motor (``dcasa_envios/motor``), el ITBMS del producto del
        transportista (el mismo de «Agregar envío») y el texto para el cliente. Nada se calcula en la pantalla."""
        if not self.env['dcasa.envio.tarifa'].sudo()._estado_publico()['aprobada']:
            raise UserError(self.env._('La tarifa de envíos todavía no está aprobada por Gerencia: no hay precio de '
                                       'envío todavía.'))
        herramientas = self.env['brian.herramientas'].sudo()
        try:
            tarjeta = herramientas._j_envio_tarjeta(herramientas._j_envio_lugar(lugar_id))
        except BrianError as error:
            raise UserError(str(error)) from None
        lugar = herramientas._j_envio_como_lo_ve(tarjeta)
        datos = {'lugar_id': tarjeta['id'], 'lugar': lugar, 'zona': tarjeta.get('zona') or '',
                 'puede_agregar': bool(self._za_cotizacion_de_la_zona(caso))}
        sin_precio = herramientas._j_envio_sin_precio_para_el_cliente(tarjeta)
        if sin_precio:
            return {**datos, 'con_precio': False, 'texto': '',
                    'frase': sin_precio.get('por_que') or sin_precio.get('frase_para_el_cliente') or ''}
        total = tarjeta['total']
        Orden = self.env['sale.order'].sudo()
        transportista = Orden._dcasa_envio_transportista()
        empresa = self.env.company
        impuestos = transportista.product_id.taxes_id._filter_taxes_by_company(empresa) if transportista \
            else self.env['account.tax']
        lleva_itbms = bool(impuestos.flatten_taxes_hierarchy().filtered('amount'))
        con_itbms = total
        if lleva_itbms:
            calculo = impuestos.compute_all(total, currency=empresa.currency_id, quantity=1.0,
                                            product=transportista.product_id)
            con_itbms = round(calculo['total_included'], 2)
        if lleva_itbms:
            texto = self.env._('El envío a %(lugar)s cuesta %(total)s con ITBMS.', lugar=lugar, total=dinero(con_itbms))
        else:
            texto = self.env._('El envío a %(lugar)s cuesta %(total)s.', lugar=lugar, total=dinero(con_itbms))
        return {**datos, 'con_precio': True, 'envio': total, 'envio_texto': tarjeta.get('total_txt') or dinero(total),
                'lleva_itbms': lleva_itbms, 'total_con_itbms': con_itbms, 'total_con_itbms_texto': dinero(con_itbms),
                'desglose': [f"{fila['texto']}: {fila['monto']}" for fila in tarjeta.get('desglose') or []],
                'frase': '', 'texto': texto}

    @api.model
    def za_envio_precio(self, caso_id, lugar_id):
        """El precio del envío a un lugar para este cliente y el texto que se le mandaría (no manda nada)."""
        self._za_quien()
        caso = self._za_caso_para(caso_id, abierto=False)
        return self._za_envio_cifras(caso, lugar_id)

    @api.model
    def za_enviar_envio(self, caso_id, lugar_id):
        """«Mandar el precio al cliente»: el texto con el lugar y el total del motor (con ITBMS si lo lleva) sale por el
        camino de la Zona (``_za_mandar``) con todos sus frenos. La guardia de salida deja pasar ESE monto y solo
        ese."""
        usuario = self._za_quien(escribe=True)
        caso = self._za_caso_para(caso_id)
        cifras = self._za_envio_cifras(caso, lugar_id)
        if not cifras['con_precio']:
            raise UserError(self.env._('El envío a %(lugar)s no tiene precio en la tabla (%(porque)s): se cotiza '
                                       'aparte.', lugar=cifras['lugar'], porque=cifras['frase'] or '-'))
        montos = MontosDelEnvio({cifras['total_con_itbms_texto']})
        cuerpo = cifras['texto']

        def armar_texto(caso_, sigue):
            return cuerpo if sigue else f'{caso_._za_saludo(usuario)} {cuerpo}'

        resultado = self.with_context(**{CLAVE_MONTOS_DEL_ENVIO: montos})._za_mandar(
            caso_id, armar_texto, usuario, None, None, esencial=(cifras['total_con_itbms_texto'],))
        if not resultado['ya_estaba']:
            caso = self._za_como(self._za_caso_para(caso_id), usuario)
            caso.env['dcasa.za.evento']._anotar(
                caso, 'nota', caso.env['dcasa.conversacion']._za_canal_de(usuario),
                self.env._('Le mandó el precio del envío a %(lugar)s (%(total)s).', lugar=cifras['lugar'],
                           total=cifras['total_con_itbms_texto']), usuario,
                datos={'lugar_id': cifras['lugar_id'], 'total': cifras['total_con_itbms']})
        return {**resultado, 'envio': cifras}

    @api.model
    def za_envio_a_la_cotizacion(self, caso_id, lugar_id):
        """«Agregar a la cotización»: suma el envío a la cotización de la Zona con la calculadora y su promoción, igual
        que «Cerrar venta». No le manda nada al cliente."""
        usuario = self._za_quien(escribe=True)
        lugar_id = _entero(lugar_id, 'lugar_id', minimo=1)
        caso = self._za_caso_para(caso_id, bloquear=True)
        caso = self._za_como(caso, usuario)
        caso._za_exigir_turno(usuario)
        orden = self._za_cotizacion_de_la_zona(caso).with_env(caso.env)
        if not orden:
            raise UserError(self.env._('Primero arma la cotización en «Cerrar venta» (con al menos un producto): el '
                                       'envío se suma a ella.'))
        resultado = caso._za_poner_envio(orden, {'lugar_id': lugar_id})
        if resultado.get('agregado'):
            caso.env['dcasa.za.evento']._anotar(
                caso, 'nota', caso.env['dcasa.conversacion']._za_canal_de(usuario),
                self.env._('Sumó el envío a la cotización %s.', orden.name), usuario,
                datos={'orden_id': orden.id, 'lugar_id': lugar_id})
        caso.invalidate_recordset()
        return caso._za_cotizacion_como_dict(orden, envio=resultado)


class ConversacionSubidasDeLaZona(models.Model):
    _inherit = 'dcasa.conversacion'

    @api.model
    def _cron_limpiar_subidas(self):
        """También los archivos que se subieron en la Zona y nunca salieron (más de 48 h)."""
        quitados = super()._cron_limpiar_subidas()
        limite = fields.Datetime.now() - timedelta(hours=HORAS_DE_UNA_SUBIDA_SIN_USAR)
        viejos = self.env['ir.attachment'].sudo().search([('res_model', '=', MODELO_DE_LA_CAJA),
                                                          ('create_date', '<', limite)])
        viejos.unlink()
        return (quitados or 0) + len(viejos)
