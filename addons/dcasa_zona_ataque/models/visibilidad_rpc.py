"""La vendedora que tenía al cliente no se entera de la Zona NI POR RPC (revisión adversarial 2026-12-07).

Las reglas de registro de ``security/za_reglas.xml`` cubren los mensajes, las burbujas y el libro de primeros mensajes.
Aquí está lo que una regla no puede hacer:

* **El resumen de la conversación** (``ultimo_mensaje_texto``, ``ultimo_mensaje_autor``, ``ultimo_mensaje_cliente``,
  ``ultima_actividad`` y ``estado``): son columnas del propio chat, y el chat oficial de un cliente de la Zona sigue a
  la vista de la vendedora (congelado). Para ella esos cinco campos se calculan SOLO con lo que ella puede ver (lo que
  no escondió la Zona), y un chat cuyo último mensaje está escondido «parece apagado» (``cerrada``), igual que en su
  bandeja. Se hace en SQL (``_field_to_sql``), así vale igual al leer (``read``, ``search_read``,
  ``web_search_read``), al buscar (``search_count([('ultimo_mensaje_texto', 'ilike', …)])`` ya no es un oráculo), al
  ordenar y al agrupar (kanban por estado, filtros de la Bandeja). El caché del ORM sigue con lo real (lo usan Juan,
  Sofía y la Zona): solo ``_read_format`` pone lo visible en la respuesta que sale hacia quien llama.
  Quien NO tiene el recorte: la persona de la Zona, los agentes, Gerencia, el sistema (``sudo``) y la vendedora de la
  entrega del caso.
  El orden de la bandeja usa la columna sombra ``dcasa_za_vis_actividad`` (con su índice): ordenar por una expresión
  con subconsultas obligaría a ordenar toda la tabla en cada pantalla.
* **Quién se entera por el bus** de lo que pasa en un chat de la Zona (mensajes, palomitas, presencia): la persona,
  Gerencia y la vendedora de la entrega; no todo el equipo de ventas (``_usuarios_que_ven_en_vivo``).
* **Quién sale en la lista del equipo** (asignar, mencionar): la persona de la Zona y los agentes de IA no salen para
  una vendedora.
* **El resumen con IA** de un chat con lo escondido: lo hecho por quien ve todo no se guarda en el chat (lo leería la
  vendedora) ni se contesta de ahí.
* **La nota automática del CRM** en la oportunidad de la vendedora (la etapa pasó a «Propuesta»…): no lleva el nombre
  de la persona de la Zona ni el número de su cotización.
"""
import contextvars

from odoo import SUPERUSER_ID, api, fields, models
from odoo.tools import SQL, Query
from odoo.tools.sql import column_exists

from .ajustes import es_agente, es_gerencia, es_persona
from .reglas import GRUPOS_DE_LA_ZONA

# Los cinco campos del chat que cuentan «qué pasó por último».
CAMPOS_DEL_RESUMEN = ('ultimo_mensaje_texto', 'ultimo_mensaje_autor', 'ultimo_mensaje_cliente', 'ultima_actividad',
                      'estado')
# Mientras el ORM llena su caché (``_fetch_query``) no se recorta nada: el caché tiene lo real.
_SIN_RECORTE = contextvars.ContextVar('dcasa_za_sin_recorte', default=False)
CLAVE_DE_CACHE = 'dcasa_za_hay_chats_con_ocultos'


def ve_todo_el_chat(entorno):
    """¿Quien llama ve lo escondido de la Zona? La persona, los agentes, Gerencia y el sistema; no una vendedora."""
    if entorno.su:
        return True
    usuario = entorno.user
    return es_gerencia(usuario) or es_persona(usuario) or es_agente(usuario)


def _rellenar_la_actividad_visible(cr):
    """Pone ``dcasa_za_vis_actividad`` a los chats que ya tenían mensajes escondidos antes de existir la columna.

    Odoo prepara las tablas modelo por modelo: al llegar el ``init()`` de la conversación puede que la columna
    ``dcasa_za_oculto`` del mensaje aún no exista (instalación en una base nueva o primera vez que se instala la Zona
    en una con datos). Por eso lo corren los dos ``init()`` y lo hace el que llega cuando ya están las dos columnas;
    es seguro repetirlo (solo toca los chats que aún no tienen la columna llena)."""
    if not (column_exists(cr, 'dcasa_mensaje', 'dcasa_za_oculto')
            and column_exists(cr, 'dcasa_conversacion', 'dcasa_za_vis_actividad')
            and column_exists(cr, 'dcasa_conversacion', 'dcasa_za_hay_ocultos')):
        return
    cr.execute("""
        UPDATE dcasa_conversacion c SET dcasa_za_vis_actividad = COALESCE(
            (SELECT MAX(m.ts) FROM dcasa_mensaje m WHERE m.conversacion_id = c.id AND m.tipo = 'mensaje'
                AND m.dcasa_za_oculto IS NOT TRUE), c.create_date)
         WHERE c.dcasa_za_hay_ocultos IS TRUE AND c.dcasa_za_vis_actividad IS NULL""")


class DcasaConversacionVisibilidad(models.Model):
    _inherit = 'dcasa.conversacion'

    dcasa_za_vis_actividad = fields.Datetime(
        'Última actividad que ve la vendedora', copy=False, readonly=True, groups=GRUPOS_DE_LA_ZONA,
        help='Solo en un chat con mensajes escondidos: la hora del último mensaje que la Zona no escondió. Sirve para '
             'ORDENAR la bandeja de una vendedora sin que un chat congelado suba cada vez que el cliente escribe. Lo '
             'mantiene el sistema.')

    def init(self):
        """El índice de la bandeja de una vendedora (``ORDER BY COALESCE(visible, real)``) y los chats que ya tenían lo
        escondido antes de existir este campo."""
        super().init()
        self.env.cr.execute("""
            CREATE INDEX IF NOT EXISTS dcasa_conversacion_za_actividad_idx ON dcasa_conversacion
                ((COALESCE(dcasa_za_vis_actividad, ultima_actividad)) DESC NULLS LAST, id DESC)""")
        _rellenar_la_actividad_visible(self.env.cr)

    @api.private
    def _za_guardar_la_actividad_visible(self):
        """Pone al día ``dcasa_za_vis_actividad`` de estos chats (los que tienen lo escondido)."""
        ids = self.sudo().filtered('dcasa_za_hay_ocultos').ids
        if not ids:
            return
        self.env['dcasa.mensaje'].flush_model(['conversacion_id', 'tipo', 'dcasa_za_oculto', 'ts'])
        self.env.cr.execute("""
            UPDATE dcasa_conversacion c SET dcasa_za_vis_actividad = COALESCE(
                (SELECT MAX(m.ts) FROM dcasa_mensaje m WHERE m.conversacion_id = c.id AND m.tipo = 'mensaje'
                    AND m.dcasa_za_oculto IS NOT TRUE), c.create_date)
             WHERE c.id IN %s""", [tuple(ids)])
        self.invalidate_recordset(['dcasa_za_vis_actividad'])

    # ------------------------------------------------------------------
    # El resumen del chat, solo con lo visible (SQL: vale al leer, buscar, ordenar y agrupar)
    # ------------------------------------------------------------------

    @api.private
    def _za_recorta_el_resumen(self):
        """¿Hay que recortar los cinco campos del resumen para quien llama? Solo una vendedora ajena, y solo si existe
        algún chat de un caso con lo escondido (así, sin Zona trabajando, las consultas no cambian). La pregunta se
        hace una
        vez por transacción y se olvida cuando un chat gana o pierde su caso o sus mensajes escondidos."""
        if _SIN_RECORTE.get() or ve_todo_el_chat(self.env):
            return False
        cache = self.env.cr.cache
        if CLAVE_DE_CACHE not in cache:
            self.flush_model(['dcasa_za_caso_id', 'dcasa_za_hay_ocultos'])
            self.env.cr.execute("""
                SELECT 1 FROM dcasa_conversacion
                 WHERE dcasa_za_caso_id IS NOT NULL AND dcasa_za_hay_ocultos IS TRUE LIMIT 1""")
            cache[CLAVE_DE_CACHE] = bool(self.env.cr.fetchone())
        return cache[CLAVE_DE_CACHE]

    @api.model
    def _create(self, data_list):
        # (``_create`` y ``_write`` son privados: no suman nada a la superficie RPC)
        self.env.cr.cache.pop(CLAVE_DE_CACHE, None)
        return super()._create(data_list)

    def _write(self, vals):
        if 'dcasa_za_hay_ocultos' in vals or 'dcasa_za_caso_id' in vals:
            self.env.cr.cache.pop(CLAVE_DE_CACHE, None)
        return super()._write(vals)

    @api.private
    def _za_sql_aplica(self, alias):
        """La condición, fila por fila: el chat tiene lo escondido y la persona que llama no es la vendedora de la
        entrega
        del caso (esa lo ve todo)."""
        return SQL(
            "(%(ocultos)s IS TRUE AND NOT EXISTS (SELECT 1 FROM dcasa_za_caso k WHERE k.id = %(caso)s "
            "AND k.entrega_id = %(uid)s))",
            ocultos=SQL.identifier(alias, 'dcasa_za_hay_ocultos'), caso=SQL.identifier(alias, 'dcasa_za_caso_id'),
            uid=self.env.uid,
            to_flush=[self._fields['dcasa_za_hay_ocultos'], self._fields['dcasa_za_caso_id'],
                      self.env['dcasa.za.caso']._fields['entrega_id']])

    @api.private
    def _za_sql_visible(self, alias, fname, real):
        """El campo ``fname`` calculado solo con los mensajes que la Zona no escondió (como ``_resumen_panel``)."""
        chat = SQL.identifier(alias, 'id')
        Mensaje = self.env['dcasa.mensaje']
        visibles = SQL("m.conversacion_id = %s AND m.tipo = 'mensaje' AND m.dcasa_za_oculto IS NOT TRUE", chat,
                       to_flush=[Mensaje._fields['dcasa_za_oculto'], Mensaje._fields['ts'], Mensaje._fields['texto'],
                                 Mensaje._fields['autor']])
        if fname == 'estado':
            ultimo_escondido = SQL(
                "COALESCE((SELECT m.dcasa_za_oculto FROM dcasa_mensaje m WHERE m.conversacion_id = %s "
                "AND m.tipo = 'mensaje' ORDER BY m.id DESC LIMIT 1), FALSE)", chat)
            return SQL("CASE WHEN %s AND %s THEN 'cerrada' ELSE %s END", self._za_sql_aplica(alias), ultimo_escondido,
                       real)
        if fname == 'ultimo_mensaje_texto':
            visible = SQL("(SELECT COALESCE(NULLIF(LEFT(m.texto, 140), ''), %s) FROM dcasa_mensaje m WHERE %s "
                          "ORDER BY m.id DESC LIMIT 1)", self.env._('(adjunto)'), visibles)
        elif fname == 'ultimo_mensaje_autor':
            visible = SQL("(SELECT m.autor FROM dcasa_mensaje m WHERE %s ORDER BY m.id DESC LIMIT 1)", visibles)
        elif fname == 'ultimo_mensaje_cliente':
            visible = SQL("(SELECT MAX(m.ts) FROM dcasa_mensaje m WHERE %s AND m.autor = 'cliente')", visibles)
        else:   # ultima_actividad
            visible = SQL("COALESCE((SELECT MAX(m.ts) FROM dcasa_mensaje m WHERE %s), %s)", visibles,
                          SQL.identifier(alias, 'create_date'))
        return SQL("CASE WHEN %s THEN %s ELSE %s END", self._za_sql_aplica(alias), visible, real)

    def _field_to_sql(self, alias, field_expr, query=None):
        sql = super()._field_to_sql(alias, field_expr, query)
        if field_expr in CAMPOS_DEL_RESUMEN and self._za_recorta_el_resumen():
            return self._za_sql_visible(alias, field_expr, sql)
        return sql

    def _order_field_to_sql(self, alias, field_name, direction, nulls, query):
        """La bandeja de una vendedora se ordena por la actividad que ELLA ve (si no, un chat congelado subiría cada vez
        que
        el cliente escribe después del pase). Con la columna sombra y su índice, sin ordenar toda la tabla."""
        if field_name == 'ultima_actividad' and self._za_recorta_el_resumen():
            visible = SQL("COALESCE(%s, %s)", SQL.identifier(alias, 'dcasa_za_vis_actividad'),
                          SQL.identifier(alias, 'ultima_actividad'),
                          to_flush=[self._fields['dcasa_za_vis_actividad'], self._fields['ultima_actividad']])
            return SQL("%s %s %s", visible, direction, nulls)
        return super()._order_field_to_sql(alias, field_name, direction, nulls, query)

    def _fetch_query(self, query, fields):
        """El caché del ORM se llena con lo REAL (lo usa el servidor para decidir: la ventana de 24 horas, quién
        contesta,
        los seguimientos). Lo recortado sale solo en ``_read_format``."""
        token = _SIN_RECORTE.set(True)
        try:
            return super()._fetch_query(query, fields)
        finally:
            _SIN_RECORTE.reset(token)

    def _read_format(self, fnames, load='_classic_read'):
        resultado = super()._read_format(fnames, load)
        pedidos = [nombre for nombre in fnames if nombre in CAMPOS_DEL_RESUMEN]
        if not (pedidos and resultado) or not self._za_recorta_el_resumen():
            return resultado
        visibles = self._za_valores_visibles([fila['id'] for fila in resultado], pedidos)
        for fila in resultado:
            for nombre, valor in visibles.get(fila['id'], {}).items():
                fila[nombre] = self._fields[nombre].convert_to_read(
                    valor if valor is not None else False, self.browse(fila['id']), load == '_classic_read')
        return resultado

    @api.private
    def _za_valores_visibles(self, ids, nombres):
        """``{id: {campo: valor}}`` de los chats con lo escondido, con el valor que ve quien llama."""
        consulta = Query(self.env, self._table, self._table_sql)
        consulta.add_where(SQL('%s IN %s', SQL.identifier(self._table, 'id'), tuple(ids)))
        columnas = [SQL.identifier(self._table, 'id'), self._za_sql_aplica(self._table)]
        columnas += [self._field_to_sql(self._table, nombre, consulta) for nombre in nombres]
        salida = {}
        for id_, aplica, *valores in self.env.execute_query(consulta.select(*columnas)):
            if aplica:
                salida[id_] = dict(zip(nombres, valores, strict=True))
        return salida

    # ------------------------------------------------------------------
    # Quién se entera por el bus
    # ------------------------------------------------------------------

    def _usuarios_que_ven_en_vivo(self, todos=None):
        """Un chat de un caso abierto o escondido (el del QR) solo se lo avisa a la persona de la Zona, a Gerencia y a
        la vendedora de la entrega: ni lo que escribe la Zona ni lo que contesta el cliente le llega a las demás
        vendedoras."""
        todos = super()._usuarios_que_ven_en_vivo(todos)
        chat = self.sudo()
        caso = chat.dcasa_za_caso_id
        if not caso or not (chat.dcasa_za_oculta or caso.abierto):
            return todos
        entrega = caso.entrega_id
        return todos.filtered(lambda u: u == entrega or es_gerencia(u) or es_persona(u))

    # ------------------------------------------------------------------
    # La lista del equipo (asignar, mencionar)
    # ------------------------------------------------------------------

    @api.model
    def _equipo_del_panel(self, de_piso=None):
        """Una vendedora no ve en la lista del equipo a la persona de la Zona ni a los agentes de IA."""
        equipo = super()._equipo_del_panel(de_piso)
        if ve_todo_el_chat(self.env):
            return equipo
        ocultos = self.env['res.users']._za_personas() | self.env['res.users']._za_agentes()
        ocultos |= self.env['res.users'].sudo().browse([fila['id'] for fila in equipo]).filtered(
            lambda u: u._brian_es_agente())
        return [fila for fila in equipo if fila['id'] not in ocultos.ids]

    # ------------------------------------------------------------------
    # El resumen con IA: lo hecho con lo escondido no se queda en el chat
    # ------------------------------------------------------------------

    def _resumen_ia_compartido(self):
        """Un chat con mensajes escondidos: lo que resume quien los ve (la persona, Gerencia) no se guarda ni se
        contesta de lo guardado, porque la vendedora que tenía al cliente lo leería (``resumen_ia`` y «Resumir»)."""
        if self.sudo().dcasa_za_hay_ocultos and ve_todo_el_chat(self.env):
            return False
        return super()._resumen_ia_compartido()


class DcasaMensajeVisibilidad(models.Model):
    _inherit = 'dcasa.mensaje'

    def init(self):
        """Si la tabla del mensaje llegó después que la de la conversación, aquí se llena la actividad visible."""
        super().init()
        _rellenar_la_actividad_visible(self.env.cr)

    @api.model
    def _crear_si_no_existe(self, valores):
        """Un mensaje nuevo en un chat con lo escondido mueve «la actividad que ve la vendedora» solo si ella lo ve."""
        mensaje, creado = super()._crear_si_no_existe(valores)
        if creado:
            mensaje.sudo().conversacion_id._za_guardar_la_actividad_visible()
        return mensaje, creado


class CrmLeadVisibilidad(models.Model):
    _inherit = 'crm.lead'

    def _za_de_un_caso_abierto(self):
        self.ensure_one()
        caso = self.sudo().dcasa_za_caso_id
        return bool(caso and caso.abierto)

    def _dcasa_nombre_de_la_cotizacion(self, orden):
        """Ni el número de la cotización de la Zona se le dice a la vendedora dueña de la oportunidad."""
        if self._za_de_un_caso_abierto():
            return self.env._('una cotización')
        return super()._dcasa_nombre_de_la_cotizacion(orden)

    def _dcasa_publicar_nota(self, cuerpo):
        """La nota automática en la oportunidad de un caso de la Zona abierto la deja el sistema (OdooBot), no la
        persona de la Zona: el hilo de la oportunidad lo lee la vendedora que tenía al cliente."""
        if self._za_de_un_caso_abierto():
            return super(CrmLeadVisibilidad, self.with_user(SUPERUSER_ID))._dcasa_publicar_nota(cuerpo)
        return super()._dcasa_publicar_nota(cuerpo)

    def _dcasa_al_cotizar(self, orden):
        """Al cotizar, la oportunidad cambia de etapa y de temperatura, y cada cambio deja su renglón en el hilo a
        nombre de quien lo hizo: con un caso de la Zona abierto lo hace el sistema."""
        de_la_zona = self.filtered(lambda lead: lead._za_de_un_caso_abierto())
        if de_la_zona:
            super(CrmLeadVisibilidad, de_la_zona.with_user(SUPERUSER_ID))._dcasa_al_cotizar(orden)
        return super(CrmLeadVisibilidad, self - de_la_zona)._dcasa_al_cotizar(orden)


class PanelJuanSinLaZona(models.AbstractModel):
    """Revisión de permisos B8: el Resumen de Juan (que ven las vendedoras) no cuenta los mensajes que la Zona escondió;
    su trabajo se mide en la pantalla de Resultados de la Zona."""
    _inherit = 'dcasa.juan.panel'

    @api.model
    def _mensajes_que_no_cuentan(self, alias=''):
        columna = f'{alias}.dcasa_za_oculto' if alias else 'dcasa_za_oculto'
        return super()._mensajes_que_no_cuentan(alias) + f' AND {columna} IS NOT TRUE'

    @api.model
    def _facturado_de_la_zona(self, desde, hasta, por_mes):
        """Lo que la Zona atribuye por día (o mes) para la serie del Resumen: solo para Gerencia y los administradores,
        como su pantalla de Resultados; para el equipo de ventas, ``None`` (no se les abre lo que el Resumen les
        esconde). Solo suma montos de la misma definición de ``za_resultados`` (``_res_dominio_de_ventas``,
        ``neto_final_centavos``: sin ITBMS y con las devoluciones restadas); nunca lee un texto de un cliente."""
        if not self.env.su and not es_gerencia(self.env.user):
            return None
        grupos = self.env['dcasa.za.atribucion'].sudo()._read_group(
            self.env['dcasa.za.caso']._res_dominio_de_ventas(desde, hasta),
            ['pagada_el:month' if por_mes else 'pagada_el:day'], ['neto_final_centavos:sum'])
        return {dia: round((centavos or 0) / 100.0, 2) for dia, centavos in grupos if dia}   # como ``dinero``
