"""La API de servidor de la Zona de Ataque (para la pantalla OWL y, después, para las herramientas MCP).

Métodos públicos de ``dcasa.za.caso`` (por RPC): todos exigen el rol EN EL SERVIDOR (la persona de la Zona, un agente
de IA o
Gerencia; solo Gerencia reanuda), validan cada argumento, trabajan solo con casos de la cola y devuelven diccionarios
sencillos
listos para JSON. Todo lo que cambia algo queda en el libro (``dcasa.za.evento``) con quién y por qué canal.

CONTRATO PARA QUIEN HAGA LA PANTALLA O LAS HERRAMIENTAS
-------------------------------------------------------
* ``za_cola(filtro=None, limite=100, offset=0, texto=None, filtros=None)`` → ``{casos[], total, hay_mas, filtro,
  filtros[], conteos{}, encabezado{}, estado{}, usuario{}}``. Los casos vienen ordenados: primero los que **acaban de
  contestar** (``espera_respuesta``), luego por ``puntuacion`` (lo cotizado o el carrito más el interés), luego los más
  viejos. Filtros (``R.FILTROS_DE_LA_COLA``): ``mios`` · ``todos`` · ``libres`` · ``respondieron`` · ``cotizacion`` ·
  ``calientes`` · ``apartados`` · ``sin_seguimiento`` · ``esperan_persona`` · ``por_escribir`` · ``ya_escritos`` ·
  ``ventana_abierta`` · ``ventana_cerrada``. Como en Conversaciones (pedido del dueño, 2026-12-19): ``filtros`` es una
  LISTA de claves que se combinan con Y; vacía (o sin filtro) = **todos**, también para la persona. ``filtro`` (un
  texto) se sigue aceptando para las herramientas del MCP y la ráfaga. Cada conteo dice cuántos quedarían si se prende
  ese filtro además de los que ya están; ``encabezado.esperan`` cuenta a todos los que esperan, sin búsqueda ni filtros.
* ``za_tarjeta(caso_id)`` → la fila de la cola con todo: eventos, ruta del cliente, cotización con sus líneas, la
ventana del
  WhatsApp oficial y por qué se puede o no escribir. Trae también ``escribe_por`` (``'oficial'`` o ``'qr'``: por dónde
  sale «Enviar» ahora) y ``oficial_ventana_hasta`` (ISO en UTC: hasta cuándo se le escribe por el oficial; ``None`` si
  sale por el QR).
* Cada fila (y la tarjeta) trae ``ventana_24h``: ``{estado: abierta|cerrada|sin_chat_oficial, cierra_a_las,
  cierra_en_minutos, etiqueta, nota, texto}``, la ventana de 24 horas del WhatsApp oficial con la hora de Panamá
  (``ventana.py``). Solo informa.
* ``za_mensajes(caso_id, antes_de_id=None, limite=50)`` → ``{qr{conversacion_id, mensajes[], hay_mas, primer_id},
oficial{…solo
  contexto…}, programados[]}``. Un agente nunca recibe un adjunto sensible (comprobante, cédula) ni su texto.
* ``za_enviar(caso_id, texto, programar_para=None)`` → escribe por el QR (o por el oficial si el cliente contestó por
ahí y la ventana de 24 horas está abierta, 2026-12-17) con todos los frenos: botón rojo,
  candado de turno, «No contactar», «un solo intento», horario y tope de la Zona, guardia de salida (``revisar_texto``;
  si no
  está o no contesta, NO se envía) y un envío repetido no sale dos veces. Con ``programar_para`` (ISO, de 1 minuto a 30
  días)
  queda programado y vuelve a pasar el botón rojo a su hora.
* ``za_tomar(caso_id, minutos=None)`` / ``za_devolver_al_asistente(caso_id, nota=None)`` — el candado de turno: quien
toma un caso lo
  tiene ``minutos_turno`` (cada acción lo renueva); Juan calla mientras la persona lo tiene y vuelve (en modo Zona) al
  devolverlo
  o al vencer la pausa propia de la Zona.
* ``za_descartar(caso_id, motivo, nota=None)`` → motivos rápidos: ``no_le_interesa`` · ``compro_en_otro_lado`` ·
  ``numero_equivocado`` · ``duplicado`` · ``otro``. Un toque, sin pregunta.
* ``za_pausar()`` / ``za_reanudar()`` / ``za_estado()`` — el botón rojo (pausan Gerencia y la persona; reanuda solo
Gerencia).
* ``za_latido()`` / ``za_esfuerzo(dias=7)`` — el latido de la pantalla (horas conectada) y los mensajes por día.

Los errores son ``UserError`` o ``AccessError`` con el texto en español para mostrarlo tal cual.
"""
import logging
from datetime import timedelta

from psycopg2.errors import LockNotAvailable

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM
from odoo.addons.dcasa_conversaciones.models import etapa_venta_reglas as EV
from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.addons.dcasa_conversaciones.models import seguimiento_qr as Q
from odoo.addons.dcasa_conversaciones.models.conversacion_panel import MAX_RESPUESTA
from odoo.exceptions import AccessError, UserError
from odoo.fields import Domain

from . import reglas as R
from .ajustes import es_agente, es_gerencia, es_persona
from .conversacion import (
    CLAVE_A_MANO,
    CLAVE_AVISOS_GUARDIA,
    CLAVE_PERMISO,
    CLAVE_PROGRAMAR,
    ESCRITO_A_MANO,
    MOTIVO_ZONA,
    PERMISO_DE_LA_ZONA,
    AvisosDeLaGuardia,
    ProgramadoPor,
)
from .evento import CLAVE_ACCION_DE_BRIAN

_logger = logging.getLogger(__name__)

LIMITE_COLA = 200
LIMITE_COLA_POR_DEFECTO = 100
# NO es un tope: la cola, sus conteos, el buscador y la ráfaga miran TODOS los casos abiertos. Hasta el 2026-12-21
# era ``limit=3000`` y, con más de 6,000 abiertos tras los «acumulados», los casos más viejos desaparecían de la cola,
# de sus conteos y del buscador (``_order = 'id desc'`` dejaba solo los 3,000 más nuevos: «Mary Perdomo» estaba en la
# Zona y no salía). Pasado este número solo queda un aviso en el log: la cola se pone lenta, pero no esconde a nadie.
MAX_CASOS_EN_LA_COLA = 20000

# Lo que ``za_cola`` lee de cada caso abierto para filtrar y ordenar (y lo que usan sus cálculos): el resto de las
# columnas del caso solo se trae para las filas de la página.
CAMPOS_DE_LA_COLA = ('abierto', 'etapa', 'motivo_ingreso', 'persona_id', 'reclamado_por', 'reclamado_hasta',
                     'espera_persona', 'pasado_en', 'partner_id', 'lead_id', 'conversacion_id',
                     'conversacion_oficial_id', 'etapa_venta')
LIMITE_HILO = 100
LIMITE_HILO_POR_DEFECTO = 50
MAX_NOTA = 300
SEGUNDOS_DOBLE_ENVIO = 60
MAX_MINUTOS_TOMAR = 7 * 24 * 60


def avisar_si_son_muchos(casos, donde):
    """Los mismos ``casos``, con un aviso en el log (nunca un corte) si son más que ``MAX_CASOS_EN_LA_COLA``."""
    if len(casos) > MAX_CASOS_EN_LA_COLA:
        _logger.warning('%s cargó %s casos abiertos (más de %s): la cola de la Zona se está poniendo lenta.',
                        donde, len(casos), MAX_CASOS_EN_LA_COLA)
    return casos


def _entero(valor, nombre, minimo=None, maximo=None, permitir_nulo=False):
    """Un entero de verdad (ni booleano, ni texto) dentro de rango; si no, un error en español."""
    if valor is None and permitir_nulo:
        return None
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise UserError(f'«{nombre}» tiene que ser un número entero.')
    if (minimo is not None and valor < minimo) or (maximo is not None and valor > maximo):
        raise UserError(f'«{nombre}» tiene que estar entre {minimo} y {maximo}.')
    return valor


def _iso(momento):
    return H.a_iso(momento) if momento else None


class ZaCasoApi(models.Model):
    _inherit = 'dcasa.za.caso'

    # ------------------------------------------------------------------
    # Permisos y ayudas
    # ------------------------------------------------------------------

    @api.model
    def _za_es_agente_de_ia(self, usuario):
        """¿Es un agente de IA de verdad? Un usuario agente de Brian que no es una persona de la Zona (la persona que
        usa Claude con su llave sigue siendo ella misma cuando trabaja la pantalla)."""
        return bool(usuario._brian_es_agente()) and not es_persona(usuario)

    @api.model
    def _za_quien(self, permitir_agente=True, solo_gerencia=False, escribe=False):
        """El usuario que llama, si es de la Zona (persona, agente o Gerencia). Si no, ``AccessError``.

        Defensa en profundidad con un agente de IA (el controlador del MCP ya rechaza sus llaves globales): con los
        agentes pausados no usa nada, y para ESCRIBIR tiene que venir por una herramienta del MCP (que deja la acción
        de Brian en el contexto), nunca por la API directa. Sus consultas siguen aunque estén pausados."""
        usuario = self.env.user
        if self.env.su:
            return usuario
        if self._za_es_agente_de_ia(usuario) and escribe:
            # Con los agentes pausados no escriben ni cambian nada; sus consultas siguen (como en Brian).
            if self.env['brian.agentes'].pausados():
                raise AccessError(self.env._('Los agentes de IA están pausados: Gerencia los reanuda.'))
            if not isinstance(self.env.context.get(CLAVE_ACCION_DE_BRIAN), models.BaseModel):
                raise AccessError(self.env._('Un agente de IA solo escribe en la Zona por el MCP (sus herramientas).'))
        if solo_gerencia:
            if not es_gerencia(usuario):
                raise AccessError(self.env._('Eso lo hace solo Gerencia.'))
            return usuario
        if es_gerencia(usuario) or es_persona(usuario) or (permitir_agente and es_agente(usuario)):
            return usuario
        raise AccessError(self.env._('La Zona de Ataque es solo para la persona de la Zona, sus agentes y Gerencia.'))

    @api.model
    def _za_solo_agente(self, usuario):
        """¿Entra solo como agente de IA? (sin ser persona ni Gerencia): tiene menos permisos y ve menos."""
        return es_agente(usuario) and not es_persona(usuario) and not es_gerencia(usuario)

    @api.model
    def _za_caso_para(self, caso_id, abierto=True, bloquear=False):
        """El caso pedido, existente (y abierto). Con ``bloquear`` se toma el candado de la base (``FOR UPDATE
        NOWAIT``): dos
        acciones a la vez sobre el mismo cliente no se pisan (la segunda recibe «alguien más…»)."""
        caso_id = _entero(caso_id, 'caso_id', minimo=1)
        caso = self.sudo().browse(caso_id).exists()
        if not caso:
            raise UserError(self.env._('Ese caso ya no existe.'))
        if bloquear:
            try:
                with self.env.cr.savepoint(flush=False):
                    self.env.cr.execute('SELECT id FROM dcasa_za_caso WHERE id = %s FOR UPDATE NOWAIT', [caso.id])
            except LockNotAvailable:
                raise UserError(self.env._('Alguien más está trabajando con este cliente en este momento. Vuelve a '
                                           'mirar en unos segundos.')) from None
            caso.invalidate_recordset()
        if abierto and caso.etapa not in R.ETAPAS_ABIERTAS:
            raise UserError(self.env._('Ese caso ya está cerrado.'))
        return caso

    def _za_exigir_turno(self, usuario, tomar=False):
        """El candado de turno: si otra persona tiene el caso (y su turno no venció), «lo atiende X». Un agente no
        escribe en un
        caso que espera a una persona ni en uno que tiene una persona. Quien lo tiene (o lo toma) renueva su turno."""
        self.ensure_one()
        ahora = fields.Datetime.now()
        ajustes = self.env['dcasa.za.ajustes'].obtener()
        dueno = self.reclamado_por
        solo_agente = self.env['dcasa.za.caso']._za_solo_agente
        # Una persona de la Zona (o Gerencia) siempre le gana el turno a un agente de IA: el chat es suyo (decisión
        # del dueño, 2026-12-18: el agente escribe a nombre de la persona y ella decide si sigue o lo devuelve).
        manda_la_persona = dueno and es_agente(dueno) and not es_persona(dueno) and not solo_agente(usuario)
        # El agente de IA de ESA persona (su cuenta unida) contesta por ella si los Ajustes lo permiten (pedido del
        # dueño, 2026-12-26). Nunca el de otra persona, ni un agente sin persona.
        por_su_persona = ajustes.agente_contesta_por_su_persona and solo_agente(usuario) \
            and es_persona(usuario._za_principal())

        def es_suyo(otro):
            return bool(por_su_persona and otro and otro != usuario
                        and otro._za_principal() == usuario._za_principal())

        if dueno and dueno != usuario and not manda_la_persona and not es_suyo(dueno) and self.reclamado_hasta \
                and self.reclamado_hasta > ahora:
            hora = H.a_local(self.reclamado_hasta, self.env['dcasa.juan.ajustes'].obtener().horario()).strftime('%H:%M')
            raise UserError(self.env._('Lo atiende %(quien)s hasta las %(hora)s. Pídeselo o espera a que termine su '
                                       'turno.', quien=dueno.name, hora=hora))
        if solo_agente(usuario):
            # «Espera a una persona»: solo pasa el agente de la persona a quien se lo pasaron (o, si no dice a quién,
            # de la que lo tiene).
            if self.espera_persona and not es_suyo(self.espera_persona_a_id or dueno):
                raise UserError(self.env._(
                    'Este cliente espera a una persona de la Zona: un agente ya no escribe en ese chat.'))
            if self.atiende == 'persona' and self.reclamado_por != usuario and not es_suyo(dueno) \
                    and not (self.espera_persona and not dueno):
                raise UserError(self.env._(
                    'Este cliente lo tiene una persona de la Zona: un agente ya no escribe en ese chat.'))
            if es_suyo(dueno):
                # El chat sigue a nombre de la persona: su agente solo le renueva el turno.
                self.sudo().write({'reclamado_hasta': ahora + timedelta(minutes=ajustes.minutos_turno)})
                return
            if self.espera_persona:
                return   # sigue esperando a la persona: su agente contesta sin quedarse con el chat
        self.sudo().write({'reclamado_por': usuario.id,
                           'reclamado_hasta': ahora + timedelta(minutes=ajustes.minutos_turno)})

    # ------------------------------------------------------------------
    # Lo que se ve
    # ------------------------------------------------------------------

    def _za_orden_como_dict(self, orden, lineas=False):
        if not orden:
            return None
        datos = {'id': orden.id, 'numero': orden.name, 'total': round(orden.amount_total, 2), 'estado': orden.state,
                 'vence': fields.Date.to_string(orden.validity_date) if orden.validity_date else None}
        if lineas:
            datos['lineas'] = [{'producto': lin.product_id.display_name, 'cantidad': lin.product_uom_qty,
                                'precio': round(lin.price_unit, 2), 'subtotal': round(lin.price_subtotal, 2)}
                               for lin in orden.order_line if not lin.display_type][:30]
        return datos

    @api.model
    def _za_lote_de_fila(self, casos=None, memoria=None):
        """Lo que ``_za_fila`` necesita y no cambia de un caso a otro: los Ajustes de la Zona y de Juan, el horario y
        quiénes firman. Con una lista de casos se busca UNA vez y se pasa a cada fila (``lote=``): antes cada fila lo
        buscaba otra vez (una página de 100 casos hacía unas 600 consultas de más). ``casos``: los de la página, para
        saber de una vez a cuáles se les puede mandar una plantilla oficial (``ventana.py``; apagado de fábrica: nada);
        ``memoria``: la de ``_estado_de_contacto``, para no repetir sus preguntas."""
        ajustes = self.env['dcasa.za.ajustes'].obtener()
        juan = self.env['dcasa.juan.ajustes'].obtener()
        Usuarios = self.env['res.users']
        personas = Usuarios._za_personas() if ajustes.firma_por_usuario else Usuarios
        zona = personas | Usuarios._za_agentes() if ajustes.firma_por_usuario else Usuarios
        ahora = fields.Datetime.now()
        casos = self.browse() if casos is None else casos
        return {'ajustes': ajustes, 'publico': juan.nombre_publico, 'horario': juan.horario(), 'zona': zona,
                'personas': personas, 'firmas': self._za_firmas_de_asistentes(), 'ahora': ahora,
                'plantillas_posibles': set(casos._za_plantillas_posibles(memoria, ahora, juan).ids)}

    def _za_fila(self, contacto, usuario, ordenes=None, lote=None):
        """Un caso como lo pinta la cola. ``contacto``: ``{caso.id: (se_puede, por_qué_no, cuándo)}``. ``lote``: lo de
        ``_za_lote_de_fila`` ya buscado (con muchos casos, para no repetirlo en cada fila)."""
        self.ensure_one()
        lote = lote or self._za_lote_de_fila(self)
        caso = self.sudo()
        partner = caso.partner_id
        oficial = caso.conversacion_oficial_id
        agente = self._za_solo_agente(usuario)
        celular = self.env['dcasa.conversacion']._dcasa_celular_de(partner, oficial or None)
        se_puede, por_que, cuando = contacto.get(caso.id, (False, '', False))
        horario = lote['horario']
        return {
            'id': caso.id, 'cliente': {
                'id': partner.id, 'nombre': partner.display_name,
                'celular': R.mascara_de_celular(celular) if agente else (partner.phone or celular or ''),
            },
            'etapa': caso.etapa, 'etapa_nombre': dict(R.ETAPAS)[caso.etapa],
            'motivo_ingreso': caso.motivo_ingreso,
            'motivo_ingreso_nombre': dict(R.MOTIVOS_DE_INGRESO)[caso.motivo_ingreso],
            'motivo_texto': caso.motivo_texto or '',
            'temperatura': caso.temperatura or '',
            'temperatura_nombre': CRM.NOMBRE_TEMPERATURA.get(caso.temperatura, ''),
            'valor': round(caso.cotizacion_total, 2), 'cantidad': caso.cotizacion_cantidad,
            'cotizacion': self._za_orden_como_dict(caso.cotizacion_id),
            'cotizacion_vence': caso.cotizacion_vence or None,
            'apartado': self._za_orden_como_dict(caso.apartado_id),
            'puntuacion': caso.puntuacion, 'espera_respuesta': caso.espera_respuesta,
            'ultima_interaccion': _iso(caso.ultima_interaccion), 'desde': _iso(caso.desde),
            'pasado_en': _iso(caso.pasado_en),
            'atiende': caso.atiende, 'atiende_nombre': dict(R.ATIENDE)[caso.atiende],
            'reclamado_por': {'id': caso.reclamado_por.id, 'nombre': caso.reclamado_por.name}
            if caso.reclamado_por and caso.reclamado_hasta and caso.reclamado_hasta > fields.Datetime.now() else None,
            'reclamado_hasta': _iso(caso.reclamado_hasta),
            'reclamado_por_mi': bool(caso.reclamado_por == usuario and caso.reclamado_hasta
                                     and caso.reclamado_hasta > fields.Datetime.now()),
            'espera_persona': caso.espera_persona, 'espera_persona_nota': caso.espera_persona_nota or '',
            'proximo_paso': caso.proximo_paso or '', 'proximo_paso_fecha': _iso(caso.proximo_paso_fecha),
            'contacto': {'se_puede': se_puede, 'por_que_no': por_que,
                         'cuando_si': _iso(cuando) if cuando else None,
                         'cuando_si_texto': H.texto_fecha_hora(cuando, horario) if cuando else ''},
            'volvio_oficial_en': _iso(caso.volvio_oficial_en),
            # La ventana de 24 horas del WhatsApp oficial (ventana.py): estado, hora de cierre y las palabras.
            'ventana_24h': caso._za_ventana_24h(lote, se_puede if caso.id in contacto else None),
            'firma': caso._za_firma_de(lote['ajustes'], lote['publico'], lote['zona'], usuario, lote['personas'],
                                       lote['firmas'])[0],
            'origen': caso.origen, 'ingreso_por': caso.ingreso_por,
            'persona': {'id': caso.persona_id.id, 'nombre': caso.persona_id.name} if caso.persona_id else None,
            'conversacion_id': caso.conversacion_id.id or None,
            'conversacion_oficial_id': caso.conversacion_oficial_id.id or None, 'lead_id': caso.lead_id.id or None,
        }

    @api.model
    def _za_contacto_de(self, casos, memoria=None):
        """Si se puede escribir por el QR, por qué no y cuándo sí, de cada caso (con una sola pregunta al Worker)."""
        return casos._estado_de_contacto(memoria=memoria) if casos else {}

    @api.model
    def _za_ya_escrito_en(self, casos, ahora):
        """``caso -> bool``: ¿ya se le escribió por el QR y se espera su respuesta? Es cuando la Zona mandó algo que
        SALIÓ (un mensaje «fallido» no cuenta) hace menos de 2 días y el cliente no ha contestado después (pasado ese
        tiempo se le puede hacer el primer seguimiento). Quien contestó NO está aquí: sube solo. Una
        sola búsqueda para todos los casos."""
        limite = ahora - timedelta(hours=R.HORAS_ESPERANDO_RESPUESTA)
        chats = casos.conversacion_id
        ultimos = {}
        if chats:
            filas = self.env['dcasa.mensaje'].sudo()._read_group(
                [('conversacion_id', 'in', chats.ids), ('tipo', '=', 'mensaje'), ('direccion', '=', 'saliente'),
                 ('estado_envio', '=', 'enviado'), ('ts', '>', limite)], ['conversacion_id'], ['ts:max'])
            ultimos = {chat.id: momento for chat, momento in filas}

        def ya_escrito(caso):
            chat = caso.conversacion_id
            salio = ultimos.get(chat.id) if chat else None
            return bool(salio and (not chat.ultimo_mensaje_cliente or chat.ultimo_mensaje_cliente < salio))
        return ya_escrito

    @api.model
    def _za_filtros_pedidos(self, filtro, filtros):
        """La lista de filtros que se combinan (Y), sin repetidos y en el orden de ``R.FILTROS_DE_LA_COLA``. ``filtros``
        (una lista, la pantalla) manda sobre ``filtro`` (un texto, el MCP y la ráfaga). «todos» no filtra: es como no
        mandar ninguno. Sin nada, ninguno = todos los clientes, también para la persona de la Zona (pedido del dueño,
        2026-12-19: «si deselecciono un filtro deberían aparecer todos, así como en las conversaciones»)."""
        if filtros is None:
            filtros = [] if filtro is None else [filtro]
        elif filtro is not None:
            raise UserError(self.env._('Manda «filtro» o «filtros», no los dos.'))
        if not isinstance(filtros, (list, tuple)) or len(filtros) > len(R.FILTROS_DE_LA_COLA) \
                or any(not isinstance(clave, str) for clave in filtros):
            raise UserError(self.env._('Los filtros van en una lista de nombres.'))
        malos = [clave for clave in filtros if clave not in R.FILTROS_DE_LA_COLA]
        if malos:
            raise UserError(self.env._('Ese filtro no existe. Los que hay: %s.', ', '.join(R.FILTROS_DE_LA_COLA)))
        return [clave for clave in R.FILTROS_DE_LA_COLA if clave in filtros and clave != 'todos']

    @api.model
    def _za_dominio_de_la_cola(self):
        """PUNTO DE EXTENSIÓN. Los casos que ve la cola (``etapa_venta.py`` suma los que compraron y siguen en la
        Zona hasta «Completado» y saca los de «Completado» y «Perdió interés»)."""
        return [('abierto', '=', True)]

    @api.private
    def _za_escribio_en(self):
        """Cuándo escribió el cliente por última vez DESPUÉS de entrar a la Zona (por el QR o por el oficial), o
        ``False`` si no ha escrito. Con eso el caso sube al bloque de arriba de la cola y ahí se queda."""
        self.ensure_one()
        caso = self.sudo()
        momentos = [m for m in (caso.conversacion_id.ultimo_mensaje_cliente,
                                caso.conversacion_oficial_id.ultimo_mensaje_cliente) if m]
        ultimo = max(momentos) if momentos else False
        return ultimo if ultimo and caso.pasado_en and ultimo > caso.pasado_en else False

    @api.model
    def za_cola(self, filtro=None, limite=LIMITE_COLA_POR_DEFECTO, offset=0, texto=None, filtros=None,
                etapa_venta=None):
        """La cola priorizada de la Zona (ver el contrato arriba). Con ``texto`` (el buscador de la pantalla, pedido del
        dueño del 2026-12-18) solo los casos cuyo cliente coincide por nombre (sin tildes) o por los últimos números
        del celular, los que más se parecen primero; los filtros y sus conteos valen dentro de lo encontrado."""
        usuario = self._za_quien()
        rangos = None
        if texto is not None:
            if not isinstance(texto, str):
                raise UserError(self.env._('Escribe un nombre o los últimos números del celular.'))
            # Las mismas reglas que buscar_en_la_cola de los agentes (un solo buscador para la pantalla y el MCP).
            from .herramientas_za_novedades import MAX_BUSQUEDA, MIN_DIGITOS, MIN_LETRAS, interpretar_busqueda
            if texto.strip():
                buscado = interpretar_busqueda(texto[:MAX_BUSQUEDA])
                if not buscado:
                    raise UserError(self.env._(
                        'Escribe al menos %(letras)s letras del nombre o %(numeros)s números del celular.',
                        letras=MIN_LETRAS, numeros=MIN_DIGITOS))
                rangos = {caso.id: rango for rango, caso in
                          self.env['brian.herramientas']._za_casos_que_coinciden(buscado)}
        limite = _entero(limite, 'limite', minimo=1, maximo=LIMITE_COLA)
        offset = _entero(offset, 'offset', minimo=0)
        activos = self._za_filtros_pedidos(filtro, filtros)
        # Solo las columnas con que se filtra y se ordena: el resto (que solo pinta la página) se trae para las filas de
        # la página, no para los miles de casos.
        if etapa_venta is not None and etapa_venta != 'sin' and not EV.es_valida(etapa_venta):
            raise UserError(self.env._('Esa etiqueta de venta no existe.'))
        dominio = Domain(self._za_dominio_de_la_cola())
        if rangos is not None:
            dominio &= Domain('id', 'in', list(rangos))
        abiertos = avisar_si_son_muchos(self.sudo().search_fetch(dominio, CAMPOS_DE_LA_COLA), 'za_cola')
        ahora = fields.Datetime.now()
        # Todo en lote (una búsqueda de cotizaciones, una de apartados): no depende de cuántos casos haya.
        puntos = {c.id: c.puntuacion for c in abiertos}
        ya_escrito_de = self._za_ya_escrito_en(abiertos, ahora)
        # Cada caso se pregunta UNA vez (antes tres: «por escribir», «ya escritos» y el orden).
        escritos = {c.id: ya_escrito_de(c) for c in abiertos}

        def ya_escrito(caso):
            return escritos[caso.id]
        por_filtro = {
            'mios': lambda c: c.persona_id == usuario or (c.reclamado_por == usuario and c.reclamado_hasta
                                                           and c.reclamado_hasta > ahora),
            'por_escribir': lambda c: not ya_escrito(c),
            'ya_escritos': ya_escrito,
            'todos': lambda c: True,
            'libres': lambda c: not c.persona_id,
            'respondieron': lambda c: c.espera_respuesta,
            'cotizacion': lambda c: c.motivo_ingreso == 'cotizacion' or c.etapa == 'cotizado' or bool(c.cotizacion_id),
            'calientes': lambda c: c.temperatura == CRM.CALIENTE,
            'apartados': lambda c: c.motivo_ingreso == 'apartado' or bool(c.apartado_id),
            'sin_seguimiento': lambda c: c.motivo_ingreso == 'sin_seguimiento',
            'esperan_persona': lambda c: c.espera_persona,
            # La ventana de 24 horas del WhatsApp oficial (calculada sobre el chat oficial: sin consulta por fila).
            'ventana_abierta': lambda c: c.ventana_estado == 'abierta',
            'ventana_cerrada': lambda c: c.ventana_estado == 'cerrada',
        }
        # Los filtros prendidos se combinan con Y (como en Conversaciones); cada conteo es lo que quedaría si se prende
        # ese filtro ADEMÁS de los que ya están (el de uno ya prendido es el total).
        def con_filtros(casos):
            for clave in activos:
                casos = casos.filtered(por_filtro[clave])
            return casos
        filtrados = con_filtros(abiertos)
        # Cuántos hay de cada etiqueta de venta con los filtros de arriba (el menú de etiquetas los muestra).
        conteos_etapa = {}
        for caso in filtrados:
            conteos_etapa[caso.etapa_venta or 'sin'] = conteos_etapa.get(caso.etapa_venta or 'sin', 0) + 1
        if etapa_venta:
            abiertos = abiertos.filtered(lambda c: (c.etapa_venta or 'sin') == etapa_venta)
            filtrados = con_filtros(abiertos)
        conteos = {nombre: len(filtrados.filtered(funcion)) for nombre, funcion in por_filtro.items()}
        # La cifra de arriba («N esperan respuesta») no cambia con el buscador ni con los filtros.
        if rangos is None:
            esperan = len(abiertos.filtered('espera_respuesta'))
        else:
            esperan = len(self.sudo().search_fetch([('abierto', '=', True)], CAMPOS_DE_LA_COLA)
                          .filtered('espera_respuesta'))
        # El orden del dueño (2026-12-20, «Super CRM de ventas»): arriba quienes escribieron desde que entraron a la
        # Zona, el que escribió más reciente primero; dentro, primero los que todavía esperan respuesta. Se quedan
        # arriba aunque ya se les contestó, hasta que salen con «Completado» o «Perdió interés». Después, los que
        # compraron y esperan su entrega van al final; los demás, por prioridad como siempre.
        escribio = {c.id: c._za_escribio_en() for c in filtrados}

        def orden(c):
            momento = escribio[c.id]
            return ((rangos or {}).get(c.id, 0), not momento, not c.espera_respuesta,
                    -momento.timestamp() if momento else 0, not c.abierto, ya_escrito(c), -puntos[c.id],
                    c.pasado_en or ahora, c.id)
        elegidos = filtrados.sorted(key=orden)
        pagina = elegidos[offset:offset + limite]
        memoria = {}   # lo que se pregunta del cliente (equipo, ya compró) se pregunta una vez para la página
        contacto = self._za_contacto_de(pagina, memoria)
        lote = self._za_lote_de_fila(pagina, memoria)
        ajustes = lote['ajustes']
        disponible, por_que = self.env['dcasa.conversacion']._dcasa_qr_disponible()
        return {
            'casos': [caso._za_fila(contacto, usuario, lote=lote) for caso in pagina],
            'total': len(elegidos), 'hay_mas': offset + len(pagina) < len(elegidos),
            # ``filtro`` (un texto) para el MCP: el que se pidió, «todos» si no hay ninguno o el único prendido.
            'filtro': filtro if filtro is not None else (activos[0] if len(activos) == 1 else 'todos' if not activos
                                                         else None),
            'filtros': activos,
            'texto': texto.strip() if rangos is not None else '',
            'conteos': conteos,
            'etapa_venta': etapa_venta or None,
            'conteos_etapa': conteos_etapa,
            'etapas_venta': {'opciones': EV.opciones(agente=self._za_solo_agente(usuario)),
                             'motivos': [{'clave': clave, 'nombre': nombre} for clave, nombre in R.MOTIVOS_DE_PERDIDA],
                             'ayuda': EV.AYUDA},
            'encabezado': {'esperan': esperan},
            'estado': {'pausada': ajustes.pausada, 'pausada_por': ajustes.pausada_por.name or '',
                       'pausada_en': _iso(ajustes.pausada_en), 'pausada_motivo': ajustes.pausada_motivo or '',
                       'whatsapp_bloqueado': bool(ajustes.bloqueo_desde), 'qr_disponible': disponible,
                       'qr_por_que_no': por_que, 'primeros_hoy': self._za_primeros_hoy(),
                       'primeros_por_dia': ajustes.primeros_por_dia or None},
            'usuario': self._za_usuario_como_dict(usuario),
        }

    @api.model
    def _za_usuario_como_dict(self, usuario):
        return {'id': usuario.id, 'nombre': usuario.name, 'es_gerencia': es_gerencia(usuario),
                'es_persona': es_persona(usuario), 'es_agente': es_agente(usuario)}

    @api.model
    def za_tarjeta(self, caso_id):
        """Todo lo de un caso: la fila de la cola más sus eventos, su ruta, su cotización y su chat."""
        usuario = self._za_quien()
        caso = self._za_caso_para(caso_id, abierto=False)
        fila = caso._za_fila(self._za_contacto_de(caso), usuario)
        oficial = caso.conversacion_oficial_id.sudo()
        horario = self.env['dcasa.juan.ajustes'].obtener().horario()
        # Por dónde sale «Enviar» ahora (lo mismo que decide ``_za_enviar``): por el WhatsApp oficial mientras la
        # ventana de 24 horas está abierta y el cliente escribió ahí después del pase; si no, por el QR (2026-12-18).
        para_escribir = caso._za_oficial_para_escribir()
        fila.update({
            'escribe_por': 'oficial' if para_escribir else 'qr',
            'oficial_ventana_hasta': _iso(para_escribir.ultimo_mensaje_cliente + Q.VENTANA_24H) if para_escribir
            else None,
            'vendedora_origen': caso.vendedora_origen_id.name or '',
            # Cómo va la entrega del último pedido del cliente (solo lectura; ``None`` si no tiene o sin choferes).
            'entrega': caso._za_entrega_visible(),
            'cotizacion': self._za_orden_como_dict(caso.cotizacion_id, lineas=True),
            'apartado': self._za_orden_como_dict(caso.apartado_id, lineas=True),
            'oficial': {
                'ultimo_mensaje_cliente': _iso(oficial.ultimo_mensaje_cliente),
                'ventana_abierta': bool(oficial and Q.ventana_abierta(oficial.canal, oficial.ultimo_mensaje_cliente,
                                                                       fields.Datetime.now())),
            } if oficial else None,
            'fechas': {nombre: _iso(caso[f'{nombre}_en']) for nombre in
                       ('nuevo', 'contactado', 'respondio', 'cotizado', 'cerrado', 'perdido')},
            'motivo_perdida': caso.motivo_perdida or '', 'motivo_perdida_nota': caso.motivo_perdida_nota or '',
            'eventos': [{'id': e.id, 'tipo': e.tipo, 'tipo_nombre': dict(R.EVENTOS)[e.tipo], 'canal': e.canal,
                         'detalle': e.detalle or '', 'quien': e.usuario_id.name or '', 'cuando': _iso(e.cuando)}
                        for e in self.env['dcasa.za.evento'].sudo().search([('caso_id', '=', caso.id)], limit=30)],
            'ruta': [{'hito': r.hito, 'hito_nombre': dict(R.HITOS)[r.hito], 'cuando': _iso(r.cuando),
                      'texto_cuando': H.texto_fecha_hora(r.cuando, horario)}
                     for r in self.env['dcasa.za.ruta'].sudo().search([('caso_id', '=', caso.id)])],
            'descuento_max_pct': self.env['dcasa.za.ajustes'].obtener().descuento_maximo(),
        })
        return fila

    @api.model
    def za_mensajes(self, caso_id, antes_de_id=None, limite=LIMITE_HILO_POR_DEFECTO):
        """Los mensajes del chat del QR (por tramos hacia atrás) y, solo como contexto, los del WhatsApp oficial de los
        últimos
        días. Un agente no recibe adjuntos sensibles (comprobantes, cédulas) ni su texto."""
        usuario = self._za_quien()
        caso = self._za_caso_para(caso_id, abierto=False)
        limite = _entero(limite, 'limite', minimo=1, maximo=LIMITE_HILO)
        antes_de_id = _entero(antes_de_id, 'antes_de_id', minimo=1, permitir_nulo=True)
        agente = self._za_solo_agente(usuario)
        Mensaje = self.env['dcasa.mensaje'].sudo()

        def lado(chat, dominio_extra=None, desde_id=None):
            if not chat:
                return {'conversacion_id': None, 'mensajes': [], 'hay_mas': False, 'primer_id': None}
            dominio = [('conversacion_id', '=', chat.id), ('estado_envio', '!=', 'programado')] + (dominio_extra or [])
            if desde_id:
                dominio.append(('id', '<', desde_id))
            tramo = Mensaje.search(dominio, order='id desc', limit=limite + 1)
            hay_mas = len(tramo) > limite
            tramo = tramo[:limite].sorted('id')
            return {'conversacion_id': chat.id, 'mensajes': [self._za_mensaje_como_dict(m, agente) for m in tramo],
                    'hay_mas': hay_mas, 'primer_id': tramo[:1].id or None}

        desde = fields.Datetime.now() - timedelta(days=Q.DIAS_DE_CONTEXTO)
        chat_qr = caso.conversacion_id.sudo()
        programados = [self._za_mensaje_como_dict(m, agente) for m in Mensaje.search([
            ('conversacion_id', '=', chat_qr.id), ('estado_envio', '=', 'programado')], order='programado_para, id',
            limit=20)] if chat_qr else []
        return {
            'caso_id': caso.id, 'qr': lado(chat_qr, desde_id=antes_de_id),
            'oficial': lado(caso.conversacion_oficial_id.sudo(), [('ts', '>=', desde), ('tipo', '=', 'mensaje')]),
            'programados': programados,
        }

    @api.model
    def _za_mensaje_como_dict(self, mensaje, agente=False):
        datos = mensaje._como_dict()
        if agente and mensaje.tiene_sensible:
            datos['adjuntos'] = [a for a in datos['adjuntos'] if not a['sensible']]
            datos['texto'] = ''
            datos['sensible'] = True
        return datos

    # ------------------------------------------------------------------
    # Escribir por el QR
    # ------------------------------------------------------------------

    @api.model
    def za_enviar(self, caso_id, texto, programar_para=None, responde_a=None, adjuntos_ids=None):
        """Escribe al cliente por el QR, o por el WhatsApp oficial si contestó por ahí y la ventana de 24 horas está
        abierta, con todos los frenos. Devuelve
        ``{enviado, programado, programado_para, mensaje, conversacion_id, ya_estaba, caso, aviso_guardia}``
        (``aviso_guardia``: en palabras sencillas, si la guardia de salida le quitó algo al mensaje; si no,
        ``None``). ``responde_a``: el id de un mensaje del cliente que se cita («Citar», como en Conversaciones; si el
        canal no sabe su id, sale sin la cita). ``adjuntos_ids``: los archivos subidos con ``za_subir_adjunto`` (fotos o
        documentos propios; ver ``caja_api.py``): salen por el MISMO camino y con los mismos frenos que el texto."""
        usuario = self._za_quien(escribe=True)
        caso = self._za_caso_para(caso_id)
        adjuntos = caso._za_adjuntos_de_la_caja(adjuntos_ids, usuario)
        cita = caso._za_mensaje_a_citar(responde_a)
        # (la llave va siempre, también si solo manda archivos: contestar con una foto es contestar)
        a_mano = self.with_context(**{CLAVE_A_MANO: ESCRITO_A_MANO})
        return a_mano._za_enviar(caso_id, texto, programar_para, usuario, adjuntos=adjuntos, cita=cita)

    @api.private
    @api.model
    def _za_escrito_a_mano(self, texto):
        """``self`` con la llave de «lo escribió a mano» si trae un ``texto`` propio (la
        cotización, la foto o la factura con el mensaje cambiado): si es una persona, la guardia le
        avisa en vez de quitarle oraciones y, si la guardia no contesta, sale igual (como en Conversaciones). Un agente
        sigue con todos los frenos (``_za_a_mano_de_persona`` lo vuelve a mirar). Solo desde la puerta por donde entra
        el texto de quien llama, nunca con un texto del sistema."""
        propio = isinstance(texto, str) and bool(texto.strip())
        return self.with_context(**{CLAVE_A_MANO: ESCRITO_A_MANO}) if propio else self

    @api.private
    @api.model
    def _za_enviar(self, caso_id, texto, programar_para, usuario, brian_accion=None, adjuntos=None, cita=None):
        """El envío de verdad (lo llaman ``za_enviar`` y, después, las herramientas del MCP con su acción de Brian).
        Quien
        llama ya comprobó el rol. Corre con ``sudo``: todos los permisos se miran aquí. ``adjuntos`` (ya validados por
        ``_za_adjuntos_de_la_caja``) y ``cita`` (``_za_mensaje_a_citar``) son de la caja de la pantalla."""
        texto = self._za_texto_valido(texto, adjuntos)
        adjuntos = adjuntos or self.env['ir.attachment']
        cita = cita or self.env['dcasa.mensaje']
        Conversacion = self.env['dcasa.conversacion']
        cuando = Conversacion._hora_de_envio(programar_para) if programar_para else None
        caso = self._za_caso_para(caso_id, bloquear=True)
        contexto_de_brian = {CLAVE_ACCION_DE_BRIAN: brian_accion} if brian_accion else {}
        # Lo que la guardia de salida le quite al mensaje se le dice a quien envió (``aviso_guardia``).
        avisos_guardia = AvisosDeLaGuardia()
        # (el sudo conserva a ``usuario`` como autor)
        caso = caso.with_user(usuario).sudo().with_context(**contexto_de_brian,
                                                           **{CLAVE_AVISOS_GUARDIA: avisos_guardia})
        env = caso.env
        Conversacion = env['dcasa.conversacion']
        # Lo que PROHÍBE escribirle (el botón rojo, el caso cerrado, «No contactar» en cualquiera de sus fichas, alguien
        # del equipo, el cliente que volvió por el WhatsApp oficial) se dice antes que el turno, la espera mínima y el
        # tope de insistencias: una baja nunca sale con el motivo de otro freno (la persona creería que basta esperar).
        # Contestó por el WhatsApp oficial y la ventana de 24 horas está abierta: se le contesta por ahí (2026-12-17).
        # «Volvió por el oficial» solo frena lo que saldría por el QR.
        oficial = caso._za_oficial_para_escribir()
        freno = caso._motivo_de_freno(con_qr=False, volvio=not oficial)
        if freno:
            raise UserError(freno)
        caso._za_exigir_turno(usuario)
        if oficial:
            return self._za_enviar_por_el_oficial(caso, oficial, texto, cuando, usuario, avisos_guardia,
                                                  adjuntos=adjuntos, cita=cita)
        chat = caso.conversacion_id
        Mensaje = env['dcasa.mensaje']
        # Sigue la conversación si el cliente ya escribió por el QR o la Zona ya le escribió primero. Un chat que solo
        # trae una factura mandada por una vendedora NO cuenta: el primer mensaje de la Zona pasa por todos los frenos.
        sigue_la_conversacion = bool(chat) and bool(chat.ultimo_mensaje_cliente or caso.contactado_en)
        # Un doble clic o un reintento (el mismo texto hace un momento, o los archivos ya enviados) no sale dos veces.
        repetido = caso._za_repetido_en_el_qr(chat, texto, adjuntos, usuario, sigue_la_conversacion)
        if repetido:
            return self._za_ya_estaba(caso, repetido, usuario)
        # Lo de quien ya es cliente y lo de insistirle sin respuesta es de lo que la persona escribe, no del material de
        # cierre (la cotización, el pago, la factura), que no pasa por aquí.
        caso._za_exigir_que_no_se_insista(chat, usuario)
        escribio = bool(chat and chat.ultimo_mensaje_cliente)
        if caso._ya_compro() and not self._za_contesta_una_persona(caso, usuario, escribio):
            raise UserError(self.env._(
                '%s ya es cliente (ya compró): la Zona no le hace seguimiento. Atiéndelo por ventas.',
                caso.partner_id.display_name))
        if sigue_la_conversacion:
            if texto:
                texto = Conversacion._za_revisar_texto(caso, texto, usuario=usuario)   # los frenos y la guardia
            else:   # solo archivos: la guardia lee textos; los frenos se vuelven a mirar igual
                caso._za_exigir_sin_freno(con_qr=True, volvio=True)
            mensaje = chat._crear_mensaje_de_odoo(texto, adjuntos or None, usuario=usuario, programado_para=cuando,
                                                  cita=caso._za_cita_de(chat, cita))
            if not cuando:
                mensaje._enviar()
                if not mensaje.exists():   # el Worker ya había registrado su eco y se fusionaron
                    mensaje = Mensaje.search([
                        ('conversacion_id', '=', chat.id), ('usuario_id', '=', usuario.id), ('origen', '=', 'odoo'),
                        ('tipo', '=', 'mensaje')], order='id desc', limit=1)
            resultado = {'mensaje': mensaje._como_dict(), 'enviado': mensaje.estado_envio == 'enviado',
                         'programado': bool(cuando), 'programado_para': _iso(cuando), 'conversacion_id': chat.id}
        else:
            # El PRIMER mensaje también sale completo si lo escribió a mano una persona (la llave ``CLAVE_A_MANO`` sigue
            # en el contexto; aprobado el 2026-12-22): la guardia solo avisa. Los frenos del QR no cambian.
            contexto = {CLAVE_PROGRAMAR: ProgramadoPor(cuando)} if cuando else {}
            resultado = Conversacion.with_context(**contexto)._dcasa_iniciar_en_qr(
                caso.partner_id, texto, MOTIVO_ZONA, origen=caso.conversacion_oficial_id or None,
                adjuntos=adjuntos or None)
            resultado = {'mensaje': resultado.get('mensaje'), 'enviado': bool(resultado.get('enviado')),
                         'programado': bool(resultado.get('programado')),
                         'programado_para': resultado.get('programado_para'),
                         'conversacion_id': resultado.get('conversacion_id')}
        caso.invalidate_recordset()
        # Es un texto libre de la Zona (cuenta para el tope de insistencias; la cotización, el pago y la factura no).
        env['dcasa.mensaje'].sudo().browse((resultado.get('mensaje') or {}).get('id')).exists()._za_marcar_libre()
        resultado.update({'ya_estaba': False, 'caso': caso._za_fila(self._za_contacto_de(caso), usuario),
                          'aviso_guardia': avisos_guardia[0] if avisos_guardia else None})
        return resultado

    @api.model
    def _za_texto_valido(self, texto, adjuntos=None):
        """El texto de un mensaje, sin espacios de más: puede ir vacío solo si lleva archivos."""
        if texto is None and adjuntos:
            texto = ''
        if not isinstance(texto, str):
            raise UserError(self.env._('El mensaje tiene que ser texto.'))
        texto = texto.strip()
        if not texto and not adjuntos:
            raise UserError(self.env._('Escribe el mensaje antes de enviarlo.'))
        if len(texto) > MAX_RESPUESTA:
            raise UserError(self.env._('El mensaje es muy largo (máximo %s letras).', MAX_RESPUESTA))
        return texto

    def _za_repetido_en_el_qr(self, chat, texto, adjuntos, usuario, sigue):
        """El mensaje que ya salió por el QR con esto (un doble clic o un reintento), o vacío. Con archivos se mira si
        ESOS archivos ya salieron; sin archivos, el mismo texto hace un momento (``_za_ya_salio``). El primer mensaje
        con un archivo lleva texto (el saludo)."""
        self.ensure_one()
        if adjuntos:
            repetido = self._za_adjuntos_ya_enviados(adjuntos, usuario)
            if not repetido and not sigue and not texto:
                raise UserError(self.env._('El primer mensaje lleva texto: escribe un saludo para acompañar el '
                                           'archivo.'))
            return repetido
        return self._za_ya_salio(chat, texto, usuario) if sigue else self.env['dcasa.mensaje']

    @api.private
    @api.model
    def _za_contesta_una_persona(self, caso, usuario, el_cliente_escribio):
        """«Ya compró» frena el SEGUIMIENTO de la Zona (escribirle primero, insistir), no que una persona le CONTESTE a
        un cliente que escribió (G9 de la auditoría, 2026-12-19: en Conversaciones una vendedora le contesta a quien ya
        compró). Un agente de IA sigue frenado."""
        return el_cliente_escribio and self.env['dcasa.conversacion']._za_a_mano_de_persona(usuario)

    @api.private
    @api.model
    def _za_enviar_por_el_oficial(self, caso, oficial, texto, cuando, usuario, avisos_guardia, adjuntos=None,
                                  cita=None):
        """Le contesta al cliente por el WhatsApp oficial (la ventana de 24 horas está abierta; ``_za_enviar`` ya miró
        el botón rojo, el caso, «No contactar», el equipo y el turno). Con el permiso de la Zona, la guardia de salida,
        el doble clic, el tope de insistencias y queda como texto libre de la Zona. El chat sigue congelado para ventas
        (lo nuevo nace escondido). No se programa: después la ventana se puede cerrar. ``adjuntos`` y ``cita``: los de
        la caja (``caja_api.py``)."""
        env = caso.env
        if cuando:
            raise UserError(self.env._(
                'Por el WhatsApp oficial no se programa: sale ahora, mientras la ventana de 24 horas está abierta.'))
        chat = oficial.with_env(env).with_context(**{CLAVE_PERMISO: PERMISO_DE_LA_ZONA})
        if adjuntos:
            repetido = caso._za_adjuntos_ya_enviados(adjuntos, usuario)
            if repetido:
                return self._za_ya_estaba(caso, repetido, usuario)
        repetido = self._za_ya_salio(chat, texto, usuario) if not adjuntos else None
        if repetido:
            return {'enviado': repetido.estado_envio == 'enviado', 'programado': False, 'programado_para': None,
                    'mensaje': repetido._como_dict(), 'conversacion_id': chat.id, 'ya_estaba': True,
                    'caso': caso._za_fila(self._za_contacto_de(caso), usuario)}
        caso._za_exigir_que_no_se_insista(chat, usuario)
        # (por el oficial siempre contesta: el cliente escribió ahí después del pase)
        if caso._ya_compro() and not self._za_contesta_una_persona(caso, usuario, True):
            raise UserError(self.env._(
                '%s ya es cliente (ya compró): la Zona no le hace seguimiento. Atiéndelo por ventas.',
                caso.partner_id.display_name))
        Conversacion = env['dcasa.conversacion']
        if texto:
            texto = Conversacion._za_revisar_texto(caso, texto, canal=chat.canal, usuario=usuario, con_qr=False,
                                                   volvio=False)
        else:   # solo archivos: la guardia lee textos; los frenos se vuelven a mirar igual
            caso._za_exigir_sin_freno(con_qr=False, volvio=False)
        mensaje = chat._crear_mensaje_de_odoo(texto, adjuntos or None, usuario=usuario,
                                              cita=caso._za_cita_de(chat, cita))
        mensaje._enviar()
        if not mensaje.exists():   # el Worker ya había registrado su eco y se fusionaron
            mensaje = env['dcasa.mensaje'].search([
                ('conversacion_id', '=', chat.id), ('usuario_id', '=', usuario.id), ('origen', '=', 'odoo'),
                ('tipo', '=', 'mensaje')], order='id desc', limit=1)
        mensaje._za_marcar_libre()   # (el libro lo anota ``_tomar_al_enviar``, con el permiso de la Zona)
        caso.invalidate_recordset()
        return {'mensaje': mensaje._como_dict(), 'enviado': mensaje.estado_envio == 'enviado', 'programado': False,
                'programado_para': None, 'conversacion_id': chat.id, 'ya_estaba': False,
                'caso': caso._za_fila(self._za_contacto_de(caso), usuario),
                'aviso_guardia': avisos_guardia[0] if avisos_guardia else None}

    @api.model
    def _za_ya_salio(self, chat, texto, usuario):
        """El mismo texto, de la misma persona, hace menos de un minuto: un doble clic o un reintento (no sale dos
        veces). Lo guardado ya pasó por la guardia de salida (sin emojis, con «+ ITBMS»), así que se compara también
        con lo que la guardia le haría a este texto (y solo si esa persona escribió algo hace un momento)."""
        desde = fields.Datetime.now() - timedelta(seconds=SEGUNDOS_DOBLE_ENVIO)
        Mensaje = self.env['dcasa.mensaje'].sudo()
        base = [('conversacion_id', '=', chat.id), ('tipo', '=', 'mensaje'), ('usuario_id', '=', usuario.id),
                ('ts', '>=', desde), ('estado_envio', '!=', 'fallido')]
        igual = Mensaje.search(base + [('texto', 'in', Q.textos_posibles(texto))], order='id desc', limit=1)
        if igual:
            return igual
        recientes = Mensaje.search(base, order='id desc', limit=20)
        if not recientes:
            return recientes
        limpio = self.env['dcasa.conversacion']._za_texto_limpio(chat.sudo().dcasa_za_caso_id, texto, usuario)
        if not limpio:
            return Mensaje.browse()
        return recientes.filtered(lambda m: m.texto in Q.textos_posibles(limpio))[:1]

    @api.private
    def _za_exigir_que_no_se_insista(self, chat, usuario=None):
        """«Se le insiste 2 veces» (decisión de la dueña): el primer mensaje y ``seguimientos`` más. Cuenta los textos
        libres de la Zona (la persona, un agente o Juan) desde que el cliente escribió por última vez o desde el
        último material de cierre; el que pase de ahí no sale. Si Gerencia puso un mínimo de horas entre uno y otro
        (``horas_seguimiento_*``), también se respeta (vacío = sin mínimo). Con ``escribir_sin_esperas`` (de fábrica,
        pedido de la dueña, 2026-12-11) una PERSONA no queda sujeta ni a lo uno ni a lo otro (un agente de IA sí): el
        resto de los frenos (el botón rojo, «No contactar», el turno…) ya se miraron antes y no dependen de esto."""
        self.ensure_one()
        if not chat:
            return
        za = self.env['dcasa.za.ajustes'].obtener()
        if za.sin_esperas(usuario):   # «Escribir sin esperas…» (de fábrica sí) y quien escribe es una PERSONA
            return
        n, humanos, ultimo = chat._za_sin_respuesta()
        if n >= 1 + R.cargar_za()['seguimientos']:
            raise UserError(self.env._('Ya le escribiste %s veces sin respuesta: descártalo o pásalo a llamada.', n))
        horas = 0 if za.asistente_libre() else za.horas_del_seguimiento(humanos)
        if humanos and ultimo and horas:
            hasta = ultimo + timedelta(hours=horas)
            if fields.Datetime.now() < hasta:
                horario = self.env['dcasa.juan.ajustes'].obtener().horario()
                raise UserError(self.env._(
                    'Espera hasta el %s para escribirle otra vez: ya le escribiste hace poco y no ha contestado.',
                    H.texto_fecha_hora(hasta, horario)))

    # ------------------------------------------------------------------
    # El candado de turno
    # ------------------------------------------------------------------

    @api.model
    def za_tomar(self, caso_id, minutos=None):
        """Toma el caso (el candado de turno): Juan calla en su chat del QR y en su WhatsApp oficial mientras lo tienes
        (los dos quedan asignados a quien lo toma: salen en sus «Mis conversaciones»). Devuelve la tarjeta."""
        usuario = self._za_quien(escribe=True)
        minutos = _entero(minutos, 'minutos', minimo=0, maximo=MAX_MINUTOS_TOMAR, permitir_nulo=True)
        aviso = None
        if self._za_es_agente_de_ia(usuario):
            # Un agente de IA no deja a Juan mudo más que un turno (el de la Zona), pida lo que pida: se recorta.
            za = self.env['dcasa.za.ajustes'].obtener()
            tope = min(valor for valor in (za.minutos_turno, za.minutos_vuelta_juan, MAX_MINUTOS_TOMAR) if valor)
            if minutos is None or minutos <= 0 or minutos > tope:
                aviso = self.env._(
                    'Tu turno como agente es de máximo %(tope)s minutos (pediste %(pedido)s): Juan vuelve a contestar '
                    'al terminar. Si hace falta más tiempo, que lo tome una persona.',
                    tope=tope, pedido=minutos if minutos else self.env._('el tiempo por omisión'))
                minutos = tope
        caso = self._za_caso_para(caso_id, bloquear=True)
        caso._za_exigir_turno(usuario, tomar=True)
        chat = caso.conversacion_id.sudo()
        if chat:
            chat.with_user(usuario).sudo()._tomar(usuario, minutos)
        else:
            caso.sudo().write({'atiende': 'agente' if self._za_solo_agente(usuario) else 'persona'})
        caso._za_oficial_con(usuario, minutos, toma=True)
        caso.sudo().write({'espera_persona': False, 'espera_persona_nota': False, 'espera_persona_a_id': False})
        self.env['dcasa.za.evento']._anotar(caso, 'tomar', self.env['dcasa.conversacion']._za_canal_de(usuario),
                                            self.env._('%s tomó el caso.', usuario.name), usuario)
        tarjeta = self.za_tarjeta(caso.id)
        if aviso:
            tarjeta['aviso_turno'] = aviso
        return tarjeta

    @api.private
    def _za_oficial_con(self, persona, minutos=None, toma=False):
        """Deja el WhatsApp oficial del caso (si tiene y no está cerrado) con ``persona`` (2026-12-18): Juan calla ahí y
        el chat sale en sus «Mis conversaciones» de Conversaciones (``asignada_a``); muchos casos no tienen chat del QR.
        ``toma``: la persona lo tomó («Tomar»: ``_tomar``, con su aviso y ``minutos`` de turno); si no, se lo pasaron
        (``minutos=0``: sin reloj de vuelta a Juan, como tras una plantilla). Devuelve el chat (o vacío)."""
        self.ensure_one()
        oficial = self.conversacion_oficial_id.sudo()
        if not oficial or oficial.estado == 'cerrada':
            return oficial.browse()
        zona = oficial.with_context(**{CLAVE_PERMISO: PERMISO_DE_LA_ZONA})
        if toma:
            zona._tomar(persona, minutos)
        else:
            zona._poner_en_humano(usuario=persona, minutos=minutos)
            zona._notificar_panel('estado')
            zona._avisar_estado_al_worker()
        return oficial

    @api.model
    def za_devolver_al_asistente(self, caso_id, nota=None):
        """Devuelve el chat a Juan (que sigue en modo Zona: el nombre de la vendedora original, el tope de descuento de
        la
        Zona y sin confirmar pagos). Quien lo tiene lo devuelve; Gerencia, siempre. ``nota``: lo que Juan debe saber."""
        usuario = self._za_quien(escribe=True)
        if nota is not None and not isinstance(nota, str):
            raise UserError(self.env._('La nota para el asistente tiene que ser texto.'))
        caso = self._za_caso_para(caso_id, bloquear=True)
        ahora = fields.Datetime.now()
        dueno = caso.reclamado_por
        # Como al escribir: una persona de la Zona le gana el turno a un agente de IA y lo devuelve cuando quiera.
        manda_la_persona = dueno and es_agente(dueno) and not es_persona(dueno) and not self._za_solo_agente(usuario)
        if dueno and dueno != usuario and caso.reclamado_hasta and caso.reclamado_hasta > ahora \
                and not es_gerencia(usuario) and not manda_la_persona:
            raise UserError(self.env._('Lo atiende %s: pídeselo o espera a que termine su turno.',
                                       caso.reclamado_por.name))
        if self._za_solo_agente(usuario) and caso.atiende == 'persona':
            raise UserError(self.env._('Lo tiene una persona de la Zona: solo ella lo devuelve.'))
        chat = caso.conversacion_id.sudo()
        if chat and chat.estado != 'cerrada':
            chat._devolver(usuario, nota)
        # El WhatsApp oficial que tiene la Zona (tras una plantilla o un «hace falta una persona»): vuelve a Juan, que
        # contesta ahí como siempre (2026-12-17).
        oficial = caso.conversacion_oficial_id.sudo()
        if oficial and oficial.estado == 'humano' and oficial.dcasa_za_corte:
            oficial._devolver(usuario, nota)
        caso.sudo().write({'reclamado_por': False, 'reclamado_hasta': False, 'espera_persona': False,
                           'espera_persona_nota': False, 'espera_persona_a_id': False,
                           'atiende': 'juan' if chat else 'espera'})
        self.env['dcasa.za.evento']._anotar(caso, 'devolver', self.env['dcasa.conversacion']._za_canal_de(usuario),
                                            self.env._('%s devolvió el caso al asistente.', usuario.name), usuario,
                                            datos={'nota': (nota or '')[:MAX_NOTA] or None})
        return self.za_tarjeta(caso.id)

    @api.model
    def za_descartar(self, caso_id, motivo, nota=None):
        """Descarta el caso con un motivo rápido (un toque, sin pregunta). Cancela lo que estaba programado, Juan deja
        de seguirlo por el QR y se anulan sus cotizaciones abiertas sin pagar (las de la Zona y las de Juan; nunca se
        borran: ver ``descarte_cotizaciones``)."""
        usuario = self._za_quien(escribe=True)
        if motivo not in dict(R.MOTIVOS_DE_PERDIDA):
            raise UserError(self.env._('Ese motivo no existe. Los que hay: %s.', ', '.join(dict(R.MOTIVOS_DE_PERDIDA))))
        if nota is not None and not isinstance(nota, str):
            raise UserError(self.env._('La nota tiene que ser texto.'))
        caso = self._za_caso_para(caso_id, bloquear=True)
        dueno = caso.reclamado_por
        if dueno and dueno != usuario and caso.reclamado_hasta and caso.reclamado_hasta > fields.Datetime.now() \
                and not es_gerencia(usuario):
            raise UserError(self.env._('Lo atiende %s: pídeselo o espera a que termine su turno.', dueno.name))
        chat = caso.conversacion_id.sudo()
        if chat:   # (lo programado lo cancela ``_terminar``)
            chat.write({'seguimiento_proximo': False})
        # Sus cotizaciones abiertas sin pagar (las de la Zona y las de Juan) se anulan ANTES de cerrar el caso: así lo
        # que el caso calcula al cerrarse (el valor en juego) ya no las cuenta. Nunca impide descartar.
        cotizaciones = caso._za_anular_cotizaciones(usuario, motivo)
        caso._terminar('perdido', self.env['dcasa.conversacion']._za_canal_de(usuario), usuario, motivo=motivo,
                       nota=(nota or '')[:MAX_NOTA], tipo='descarte',
                       detalle=self.env._('Descartado: %s.', dict(R.MOTIVOS_DE_PERDIDA)[motivo]))
        resultado = self.env._('Descartado.')
        if cotizaciones['anuladas']:
            resultado = self.env._('Descartado. Se anuló %(que)s sin pagar: %(numeros)s.',
                                   que=self.env._('la cotización') if len(cotizaciones['anuladas']) == 1
                                   else self.env._('las %s cotizaciones', len(cotizaciones['anuladas'])),
                                   numeros=', '.join(cotizaciones['anuladas']))
        return {'caso_id': caso.id, 'etapa': 'perdido', 'motivo': motivo, 'resultado': resultado,
                'cotizaciones_anuladas': cotizaciones['anuladas'],
                'cotizaciones_sin_anular': cotizaciones['no_anuladas']}

    # ------------------------------------------------------------------
    # El botón rojo
    # ------------------------------------------------------------------

    @api.model
    def za_estado(self):
        """El botón rojo y lo que hace falta para mostrar el aviso de arriba."""
        usuario = self._za_quien()
        ajustes = self.env['dcasa.za.ajustes'].obtener()
        disponible, por_que = self.env['dcasa.conversacion']._dcasa_qr_disponible()
        return {
            'pausada': ajustes.pausada, 'pausada_por': ajustes.pausada_por.name or '',
            'pausada_en': _iso(ajustes.pausada_en),
            # Si se pausó sola (WhatsApp bloqueó o limitó el número) dice por qué; si la pausó una persona, vacío.
            'pausada_motivo': ajustes.pausada_motivo or '',
            # El puente sigue diciendo que WhatsApp bloqueó el número (lo último que vio el vigilante).
            'whatsapp_bloqueado': bool(ajustes.bloqueo_desde),
            'puede_pausar': not self._za_solo_agente(usuario), 'puede_reanudar': es_gerencia(usuario),
            'qr_disponible': disponible, 'qr_por_que_no': por_que,
            'minutos_turno': ajustes.minutos_turno, 'descuento_max_pct': ajustes.descuento_maximo(),
            'rafaga_por_hora': ajustes.rafaga_por_hora or None, 'primeros_por_dia': ajustes.primeros_por_dia or None,
            # Cuántas personas nuevas recibieron hoy (día de Panamá) su primer mensaje por el QR: solo el número.
            'primeros_hoy': self._za_primeros_hoy(),
            'usuario': self._za_usuario_como_dict(usuario),
        }

    @api.private
    @api.model
    def _za_primeros_hoy(self):
        """Los primeros mensajes ENVIADOS por el QR hoy (día de Panamá): ni los fallidos ni lo que sigue programado."""
        return self.env['dcasa.primer.contacto']._enviados_del_dia()

    @api.model
    def za_pausar(self):
        """El botón rojo: pausa todo lo que sale de la Zona. Lo pausan Gerencia y la persona de la Zona (un agente
        no)."""
        usuario = self._za_quien(permitir_agente=False)
        cambio = self.env['dcasa.za.ajustes'].obtener()._pausar(usuario, canal='pantalla')
        return {**self.za_estado(), 'cambio': cambio}

    @api.model
    def za_reanudar(self):
        """Reanuda la Zona: solo Gerencia."""
        usuario = self._za_quien(solo_gerencia=True)
        cambio = self.env['dcasa.za.ajustes'].obtener()._reanudar(usuario, canal='pantalla')
        return {**self.za_estado(), 'cambio': cambio}

    # ------------------------------------------------------------------
    # El esfuerzo
    # ------------------------------------------------------------------

    @api.model
    def za_latido(self):
        """El latido de la pantalla (cada tanto): suma el tiempo conectada. Solo la persona de la Zona (y Gerencia si
        la usa)."""
        usuario = self._za_quien(permitir_agente=False)
        sesion = self.env['dcasa.za.sesion']._latido(usuario)
        return {'mensajes_hoy': sesion.mensajes, 'horas_conectada_hoy': round(sesion.segundos_conectada / 3600.0, 2)}

    @api.model
    def za_esfuerzo(self, dias=7):
        """Mensajes por día y horas conectada de los últimos ``dias``: la persona, los suyos; Gerencia, los de todas."""
        usuario = self._za_quien(permitir_agente=False)
        dias = _entero(dias, 'dias', minimo=1, maximo=366)
        horario = self.env['dcasa.juan.ajustes'].obtener().horario()
        desde = H.a_local(fields.Datetime.now(), horario).date() - timedelta(days=dias - 1)
        dominio = [('dia', '>=', desde)]
        if not es_gerencia(usuario):
            dominio.append(('usuario_id', '=', usuario.id))
        return [{'usuario': {'id': s.usuario_id.id, 'nombre': s.usuario_id.name}, 'dia': fields.Date.to_string(s.dia),
                 'mensajes': s.mensajes, 'horas_conectada': round(s.segundos_conectada / 3600.0, 2)}
                for s in self.env['dcasa.za.sesion'].sudo().search(dominio, order='dia desc, usuario_id')]
