"""Un cliente en la cola de la Zona de Ataque (docs/ZONA_DE_ATAQUE.md).

Lo pasa Sofía solo (el cliente venía por el WhatsApp oficial, ya pasaron 24 horas de verdad y la Zona lo puede cerrar) o
lo registra la propia persona (un cliente que consiguió ella). La Zona escribe por el número del QR y, si el cliente le
contesta por el WhatsApp oficial, también por ahí mientras la ventana de 24 horas esté abierta (2026-12-17); solo a
quien Sofía le pasó. La vendedora que tenía al cliente no se entera de que existe una Zona:
ve su chat congelado hasta el día del pase y nada de lo posterior (ver ``conversacion.py`` y las reglas de registro).

* Un solo caso ABIERTO por cliente y por oportunidad (restricción única en la base).
* ``atiende`` dice quién tiene el chat del QR: ``juan`` (el asistente en modo Zona contesta solo), ``persona``,
``agente``
  (un agente de IA) o ``espera`` (nadie lo ha tomado todavía). ``reclamado_por`` / ``reclamado_hasta`` es el candado de
  turno: quien toma un caso lo tiene unos minutos, que cada acción suya renueva.
* La API de la pantalla vive en ``caso_api.py`` (métodos ``za_*``).
"""
import logging

from psycopg2.errors import UniqueViolation

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.addons.dcasa_conversaciones.models import plantilla_meta as PM
from odoo.addons.dcasa_conversaciones.models import seguimiento_qr as Q
from odoo.addons.dcasa_conversaciones.models.res_partner import ResPartner
from odoo.exceptions import UserError
from odoo.fields import Domain

from . import reglas as R
from .ajustes import es_agente, es_persona

_logger = logging.getLogger(__name__)

# El mantenimiento (cada 30 minutos) revisa los casos abiertos por tandas que dan la vuelta: cuántos por corrida y dónde
# quedó la última (el id del último caso revisado).
MAX_CASOS_POR_MANTENIMIENTO = 2000
PARAM_MANTENIMIENTO = 'dcasa_zona_ataque.mantenimiento_ultimo_caso'

CANAL_QR = Q.CANAL_QR
CANAL_OFICIAL = PM.CANAL_OFICIAL   # el WhatsApp oficial (API de Meta)
MOTIVO_EN_EL_LIBRO = 'zona'   # el motivo del libro de primeros mensajes (dcasa.primer.contacto)
# Lo que la cola lee de cada cotización o apartado: solo estas columnas se traen de la base al buscarlas.
# La regla de «ya compró» que ``_za_precargar_la_pagina`` repite de golpe; si alguien la reemplaza, no se usa el atajo.
REGLA_DE_YA_COMPRO = ResPartner._dcasa_conv_ya_compro
CAMPOS_DE_LA_COTIZACION = ('name', 'state', 'amount_total', 'validity_date', 'opportunity_id', 'partner_id')


class ZaCaso(models.Model):
    _name = 'dcasa.za.caso'
    _description = 'Cliente de la Zona de Ataque'
    _order = 'id desc'
    _rec_name = 'name'

    name = fields.Char('Caso', compute='_compute_name', store=True)
    partner_id = fields.Many2one('res.partner', 'Cliente', required=True, readonly=True, index=True,
                                 ondelete='restrict')
    lead_id = fields.Many2one('crm.lead', 'Oportunidad', readonly=True, index='btree_not_null', ondelete='set null')
    conversacion_oficial_id = fields.Many2one(
        'dcasa.conversacion', 'Chat del WhatsApp oficial', readonly=True, ondelete='set null', index='btree_not_null',
        help='De donde venía el cliente. La Zona nunca escribe ahí.')
    conversacion_id = fields.Many2one(
        'dcasa.conversacion', 'Chat del QR', readonly=True, ondelete='set null', index='btree_not_null',
        help='El chat del número de seguimiento (el QR): el único donde escribe la Zona. Se crea con el primer '
             'mensaje.')
    motivo_ingreso = fields.Selection(R.MOTIVOS_DE_INGRESO, 'Por qué cayó aquí', required=True, readonly=True)
    motivo_texto = fields.Char('Por qué (con palabras)', readonly=True)
    desde = fields.Datetime('Sin respuesta desde', readonly=True,
                            help='Cuándo se venció la ventana de 24 horas del WhatsApp oficial.')
    pasado_en = fields.Datetime('Pasó a la Zona', required=True, readonly=True, default=fields.Datetime.now,
                                help='El momento del pase: la vendedora que lo tenía ve su chat congelado hasta aquí.')
    ingreso_por = fields.Selection(R.INGRESO_POR, 'Quién lo pasó', required=True, readonly=True, default='sofia')
    origen = fields.Selection(R.ORIGENES, 'Cómo llegó', required=True, readonly=True, default='sofia')
    vendedora_origen_id = fields.Many2one(
        'res.users', 'Vendedora de origen', readonly=True, ondelete='set null',
        help='De quién era el cliente: con su nombre firma la Zona («Buenos días, soy Hillary de D\'CASA»).')
    firma = fields.Char('Firma', compute='_compute_firma')
    persona_id = fields.Many2one(
        'res.users', 'Persona de la Zona', readonly=True, ondelete='set null', index='btree_not_null',
        help='A quién le tocó por turno (parejo entre las personas de la Zona).')

    # --- Quién lo tiene ahora -------------------------------------------------------------------------
    atiende = fields.Selection(R.ATIENDE, 'Lo atiende', default='espera', required=True, readonly=True, index=True)
    reclamado_por = fields.Many2one('res.users', 'Tomado por', readonly=True, ondelete='set null')
    reclamado_hasta = fields.Datetime('Lo tiene hasta', readonly=True,
                                      help='Candado de turno: cada acción de quien lo tiene lo renueva.')
    espera_persona = fields.Boolean(
        'Espera a una persona', readonly=True,
        help='Un agente (o Juan) lo pasó a una persona de la Zona o a Gerencia: el agente ya no escribe en ese chat.')
    espera_persona_nota = fields.Char('Nota para la persona', readonly=True)
    espera_persona_a_id = fields.Many2one('res.users', 'Se lo pasaron a', readonly=True, ondelete='set null')

    # --- Embudo ---------------------------------------------------------------------------------------
    etapa = fields.Selection(R.ETAPAS, 'Etapa', default='nuevo', required=True, readonly=True, index=True)
    nuevo_en = fields.Datetime('Nuevo desde', readonly=True, default=fields.Datetime.now)
    contactado_en = fields.Datetime('Contactado el', readonly=True)
    respondio_en = fields.Datetime('Respondió el', readonly=True)
    cotizado_en = fields.Datetime('Cotizado el', readonly=True)
    cerrado_en = fields.Datetime('Cerrado el', readonly=True)
    perdido_en = fields.Datetime('Perdido el', readonly=True)
    abierto = fields.Boolean('Abierto', compute='_compute_abierto', store=True, index=True)
    motivo_perdida = fields.Selection(R.MOTIVOS_DE_PERDIDA, 'Por qué se perdió', readonly=True)
    motivo_perdida_nota = fields.Char('Nota de la pérdida', readonly=True)
    proximo_paso = fields.Char('Próximo paso')
    proximo_paso_fecha = fields.Datetime('Para cuándo')
    volvio_oficial_en = fields.Datetime(
        'Volvió por el oficial', readonly=True,
        help='El cliente volvió a escribir por el WhatsApp oficial después del pase: Juan le contesta y la Zona puede '
             'contestarle por ahí mientras la ventana de 24 horas esté abierta (por el QR, no hasta que se cierre).')
    entrega_id = fields.Many2one(
        'res.users', 'Vendedora de la entrega', readonly=True, ondelete='set null',
        help='Si la Zona cerró la venta, la vendedora a quien el reparto le dio la logística: ve el chat del QR para '
             'coordinar la entrega.')
    orden_ids = fields.One2many('sale.order', 'dcasa_za_caso_id', 'Ventas atribuidas', readonly=True)

    # --- Calculados -----------------------------------------------------------------------------------
    temperatura = fields.Selection(related='lead_id.dcasa_temperatura', string='Temperatura')
    # (Lo que la cola mira en TODOS los casos abiertos se calcula aparte de lo que solo pinta la página: ver
    # ``_compute_cotizacion_y_puntos`` y ``_compute_valor``.)
    cotizacion_id = fields.Many2one('sale.order', 'Cotización abierta', compute='_compute_cotizacion_y_puntos')
    cotizacion_total = fields.Float('Valor cotizado', compute='_compute_valor', digits=(12, 2))
    cotizacion_cantidad = fields.Float('Piezas cotizadas', compute='_compute_valor')
    cotizacion_vence = fields.Selection(
        [(R.VENCE_HOY, 'Vence hoy'), (R.VENCE_MANANA, 'Vence mañana')], 'La cotización vence', compute='_compute_valor',
        help='Si la cotización abierta vence hoy o mañana (hora de Panamá): sube en el orden de la cola '
             '(Ajustes de la Zona › peso de «la cotización vence hoy o mañana»). Vacío si vence después o no tiene '
             'fecha.')
    apartado_id = fields.Many2one('sale.order', 'Apartado', compute='_compute_cotizacion_y_puntos')
    ultima_interaccion = fields.Datetime('Última interacción', compute='_compute_ultima_interaccion')
    espera_respuesta = fields.Boolean('El cliente contestó y espera', compute='_compute_espera_respuesta')
    puntuacion = fields.Float(
        'Puntuación de la cola', compute='_compute_cotizacion_y_puntos', digits=(8, 3),
        help='Mezcla lo cotizado (o el carrito) y el interés, contra lo más alto de los casos que se miran juntos.')
    se_puede_escribir = fields.Boolean('Se puede escribir por el QR', compute='_compute_contacto')
    por_que_no_escribir = fields.Char('Por qué no', compute='_compute_contacto')
    cuando_se_puede = fields.Datetime('Cuándo sí', compute='_compute_contacto')

    # Un solo caso abierto por cliente y por oportunidad.
    _un_abierto_por_cliente = models.UniqueIndex(
        "(partner_id) WHERE etapa NOT IN ('cerrado', 'perdido')", 'Ese cliente ya tiene un caso abierto en la Zona.')
    _un_abierto_por_oportunidad = models.UniqueIndex(
        "(lead_id) WHERE lead_id IS NOT NULL AND etapa NOT IN ('cerrado', 'perdido')",
        'Esa oportunidad ya tiene un caso abierto en la Zona.')

    # ------------------------------------------------------------------
    # Calculados
    # ------------------------------------------------------------------

    @api.depends('partner_id.name', 'etapa')
    def _compute_name(self):
        etapas = dict(R.ETAPAS)
        for caso in self:
            caso.name = f'{caso.partner_id.display_name or ""} · {etapas.get(caso.etapa, "")}'

    @api.depends('etapa')
    def _compute_abierto(self):
        for caso in self:
            caso.abierto = caso.etapa in R.ETAPAS_ABIERTAS

    @api.depends('vendedora_origen_id.name', 'persona_id', 'reclamado_por', 'reclamado_hasta')
    def _compute_firma(self):
        ajustes = self.env['dcasa.za.ajustes'].obtener()
        publico = self.env['dcasa.juan.ajustes'].obtener().nombre_publico
        zona = self._za_usuarios_que_firman(ajustes)
        firmas = self._za_firmas_de_asistentes()
        for caso in self:
            caso.firma = caso._za_firma_de(ajustes, publico, zona, firmas=firmas)[0]

    @api.private
    @api.model
    def _za_usuarios_que_firman(self, ajustes=None):
        """Los usuarios de la Zona que pueden firmar un caso (las personas y los agentes de IA); vacío con «Firmar con
        el nombre del usuario» apagado."""
        ajustes = ajustes or self.env['dcasa.za.ajustes'].obtener()
        if not ajustes.firma_por_usuario:
            return self.env['res.users']
        return self.env['res.users']._za_personas() | self.env['res.users']._za_agentes()

    @api.private
    @api.model
    def _za_firmas_de_asistentes(self):
        """Las firmas del chat interno (Claude, Grok, Claude Duet, Stacy y las que se sumen en el ajuste
        ``dcasa_brian.firmas_chat_interno_extra``): nombres de asistentes de IA que firman SOLO el chat interno y que
        jamás le llegan a un cliente (ver ``_za_firma_de``)."""
        return self.env['brian.herramientas']._firmas_del_chat_interno()

    @api.private
    def _za_firmante(self, zona=None, para=None):
        """El usuario de la Zona que firma este caso (decisión de la dueña, 2026-12-11): quien lo atiende ahora (su
        turno sigue vivo: una persona o un agente de IA) o, si nadie lo tiene tomado, la persona a quien le tocó por
        turno. Gerencia, el administrador o el asistente que lo tocan no firman: no son de la Zona. Vacío si no hay
        ninguno (o si «Firmar con el nombre del usuario» está apagado).

        ``zona``: lo que devuelve ``_za_usuarios_que_firman``, para calcularlo una sola vez con muchos casos. ``para``:
        quien está mirando el caso para escribirle (la pantalla y las herramientas dicen «escribes como…»): si nadie lo
        tiene tomado y ``para`` es de la Zona, es quien firmaría, porque al escribir toma el turno."""
        self.ensure_one()
        zona = self._za_usuarios_que_firman() if zona is None else zona
        if not zona:
            return self.env['res.users']
        caso = self.sudo()
        atiende = caso.reclamado_por
        if atiende and atiende in zona and caso.reclamado_hasta and caso.reclamado_hasta > fields.Datetime.now():
            return atiende
        if para and para in zona:
            return para
        return caso.persona_id if caso.persona_id in zona else self.env['res.users']

    @api.private
    def _za_firma_de(self, ajustes=None, publico=None, zona=None, para=None, personas=None, firmas=None):
        """``(firma, es_de_alguien)``: el nombre con el que se escribe este caso y si es el de una persona (de la Zona,
        la firma de respaldo o la vendedora original) o, sin ninguna, el equipo (entonces el saludo no dice «soy …»).
        Orden: el usuario que atiende (ver ``_za_firmante``), la «Firma de la Zona» de los Ajustes, la vendedora
        original, el equipo.

        ``ajustes``, ``publico``, ``zona``, ``personas`` (las personas de la Zona, de las que sale ``zona``) y
        ``firmas``: lo que no cambia de un caso a otro, para buscarlo UNA vez con muchos casos
        (``_za_lote_de_fila``) y no una vez por caso. Quien firma está en ``zona``, así que, dadas ``personas``, es un
        agente de IA si no es una de ellas.

        La firma de un asistente de IA NUNCA llega al cliente (la dueña, 2026-12-11: «Stacy» —el bot de Hillary—,
        «Claude», «Grok» y «Claude Duet» firman solo el chat interno; ante el cliente firma Hillary): si el nombre de
        pila del usuario (o su nombre entero) es una firma del chat interno (sin mayúsculas ni tildes; ver
        ``_za_firmas_de_asistentes``), no se usa y se cae al respaldo; tampoco se usa un respaldo que sea una de ellas.
        ``firmas``: esa lista."""
        self.ensure_one()
        ajustes = ajustes or self.env['dcasa.za.ajustes'].obtener()
        firmas = self._za_firmas_de_asistentes() if firmas is None else firmas
        usuario = self._za_firmante(zona, para)
        if usuario:
            completo = usuario.sudo().name
            if personas is not None:
                de_agente = usuario not in personas
            else:
                de_agente = es_agente(usuario) and not es_persona(usuario)
            nombre = R.nombre_de_pila(completo, es_agente=de_agente)
            if nombre and not R.es_firma_de_asistente(nombre, firmas) \
                    and not R.es_firma_de_asistente(completo, firmas):
                return nombre, True
        fija = R.primer_nombre(ajustes.firma_de_la_zona)
        if fija and not R.es_firma_de_asistente(fija, firmas) \
                and not R.es_firma_de_asistente(ajustes.firma_de_la_zona, firmas):
            return fija, True
        vendedora = R.primer_nombre(self.vendedora_origen_id.sudo().name)
        if vendedora:
            return vendedora, True
        if publico is None:
            publico = self.env['dcasa.juan.ajustes'].obtener().nombre_publico
        return publico or "el equipo de D'CASA", False

    def _cotizaciones_abiertas(self):
        """``{caso.id: orden}``: la cotización sin confirmar más reciente del cliente (de su oportunidad o suya). Una
        sola
        búsqueda para todos los casos de ``self``."""
        if not self:
            return {}
        Orden = self.env['sale.order'].sudo()
        hoy = self.env['dcasa.reparto']._hoy()
        fichas = self.partner_id
        fichas.fetch(['commercial_partner_id'])   # solo esa columna de las fichas, no las cien de ``res.partner``
        leads, partners = self.lead_id.ids, fichas.commercial_partner_id.ids
        dominio = Domain('state', 'in', ('draft', 'sent')) & Domain('locked', '=', False) \
            & Domain('amount_total', '>', 0) \
            & (Domain('validity_date', '=', False) | Domain('validity_date', '>=', hoy))
        suyas = Domain('partner_id', 'child_of', partners)
        if leads:
            suyas |= Domain('opportunity_id', 'in', leads)
        # Solo se traen las columnas que la cola mira: sin decirlo, el primer ``orden.amount_total`` leía TODAS las de
        # ``sale.order`` (más de cien) de hasta mil cotizaciones.
        ordenes = Orden.search_fetch(dominio & suyas, CAMPOS_DE_LA_COTIZACION, order='id desc',
                                     limit=max(len(self) * 5, 50))
        return self._primera_orden_de_cada_caso(ordenes)

    def _primera_orden_de_cada_caso(self, ordenes):
        """``{caso.id: orden}``: de ``ordenes`` (ya en el orden en que se prefieren), la PRIMERA que es de cada caso:
        la de su oportunidad o la de su cliente (la ficha comercial). Es lo mismo que recorrer las órdenes por cada
        caso, pero con un solo recorrido de las órdenes y uno de los casos: con miles de casos y cientos de
        cotizaciones, lo de antes (casos × órdenes, cuatro veces por cada vez que se abre la cola) tardaba segundos de
        procesador con la pantalla de la Zona pidiéndolo cada 20 segundos. Los datos de casos y órdenes se leen de
        golpe (``read``) en vez de caso por caso."""
        if not self or not ordenes:
            return {}
        de_orden = {fila['id']: fila for fila in ordenes.read(['opportunity_id', 'partner_id'], load=None)}
        de_caso = {fila['id']: fila for fila in self.read(['lead_id', 'partner_id'], load=None)}
        fichas = {fila['partner_id'] for fila in de_orden.values()} | {fila['partner_id'] for fila in de_caso.values()}
        comercial = {fila['id']: fila['commercial_partner_id'] for fila in
                     self.env['res.partner'].sudo().browse(sorted(f for f in fichas if f)).read(
                         ['commercial_partner_id'], load=None)}
        por_oportunidad, por_cliente = {}, {}
        for posicion, orden in enumerate(ordenes):
            fila = de_orden[orden.id]
            if fila['opportunity_id']:
                por_oportunidad.setdefault(fila['opportunity_id'], (posicion, orden))
            por_cliente.setdefault(comercial.get(fila['partner_id'], False), (posicion, orden))
        salida = {}
        for caso_id in self._ids:
            fila = de_caso[caso_id]
            candidatas = [por_cliente.get(comercial.get(fila['partner_id'], False))]
            if fila['lead_id']:
                candidatas.append(por_oportunidad.get(fila['lead_id']))
            candidatas = [candidata for candidata in candidatas if candidata]
            if candidatas:
                salida[caso_id] = min(candidatas, key=lambda candidata: candidata[0])[1]
        return salida

    def _apartados(self):
        """``{caso.id: orden}``: el pedido apartado vigente (sin cobrar) del cliente o de su oportunidad. Los apartados
        son de
        ``website_dcasa``: sin ese módulo no hay ninguno. Una sola búsqueda para todos los casos."""
        Orden = self.env['sale.order'].sudo()
        if not self or 'dcasa_apartado_vence' not in Orden._fields:
            return {}
        hoy = self.env['dcasa.reparto']._hoy()
        suyas = Domain('partner_id', 'child_of', self.partner_id.commercial_partner_id.ids)
        if self.lead_id:
            suyas |= Domain('opportunity_id', 'in', self.lead_id.ids)
        dominio = Domain('state', 'in', ('sent', 'sale')) & Domain('dcasa_apartado_vence', '>=', hoy) & suyas
        ordenes = Orden.search_fetch(
            dominio, CAMPOS_DE_LA_COTIZACION + ('dcasa_apartado_vence',), order='dcasa_apartado_vence, id',
            limit=max(len(self) * 5, 50)).filtered(lambda orden: not orden._dcasa_apartado_reclamado())
        return self._primera_orden_de_cada_caso(ordenes)

    @api.private
    def _za_asignar_por_valor(self, campo, valores):
        """Pone ``campo`` a los casos de ``self`` de un golpe por cada valor DISTINTO (``valores``: ``{caso.id:
        valor}``; en un Many2one, el id o ``False``) y no caso por caso: en una página de la cola casi todos los casos
        valen lo mismo (sin cotización, sin apartado, la misma temperatura) y cada ``caso.campo = valor`` suelto
        cuesta unos 50 microsegundos, que con 2,000 casos y varios campos eran 200 milisegundos de cada vuelta."""
        por_valor = {}
        for caso_id in self._ids:
            por_valor.setdefault(valores[caso_id], []).append(caso_id)
        for valor, ids in por_valor.items():
            self.browse(ids)[campo] = valor

    @api.private
    def _za_piezas_por_orden(self, orden_ids):
        """``{orden.id: piezas}``: la suma de las cantidades de las líneas de producto (sin secciones ni notas) de cada
        orden, en una sola búsqueda y sumadas en el mismo orden que ``orden.order_line`` (el decimal de siempre)."""
        piezas = dict.fromkeys(orden_ids, 0.0)
        if not piezas:
            return piezas
        lineas = self.env['sale.order.line'].sudo().search_fetch(
            [('order_id', 'in', list(piezas))], ['order_id', 'product_uom_qty', 'display_type'],
            order='order_id, sequence, id')
        for linea in lineas:
            if not linea.display_type:
                piezas[linea.order_id.id] += linea.product_uom_qty
        return piezas

    @api.private
    def _za_temperaturas(self):
        """``{caso.id: temperatura del CRM de su oportunidad}`` (``False`` si no tiene oportunidad o temperatura)."""
        leads = {fila['id']: fila['dcasa_temperatura'] for fila in
                 self.lead_id.sudo().read(['dcasa_temperatura'], load=None)}
        return {fila['id']: leads.get(fila['lead_id'], False) for fila in self.read(['lead_id'], load=None)}

    @api.depends('lead_id', 'partner_id', 'etapa', 'lead_id.dcasa_temperatura')
    def _compute_cotizacion_y_puntos(self):
        """La cotización abierta, el apartado y la puntuación de cada caso. Es lo que la cola mira en TODOS los casos
        abiertos (los filtros y el orden), así que va aparte de lo que solo pinta la página (``_compute_valor``) y se
        calcula con una búsqueda de cotizaciones, una de apartados, una de líneas y una de temperaturas para todo el
        grupo, sin pasar por el ORM caso por caso: con 2,000 casos abiertos, esto y ``espera_respuesta`` eran casi
        todo el medio segundo que costaba cada vuelta de la cola. La puntuación sigue midiéndose contra lo más alto
        del grupo que se calcula junto (``reglas.puntuaciones``)."""
        ajustes = self.env['dcasa.za.ajustes'].obtener()
        cotizaciones = self._cotizaciones_abiertas()
        apartados = self._apartados()
        hoy = self.env['dcasa.reparto']._hoy()
        piezas = self._za_piezas_por_orden({orden.id for orden in cotizaciones.values()})
        temperaturas = self._za_temperaturas()
        filas = []
        for caso_id in self._ids:
            orden = cotizaciones.get(caso_id)
            filas.append({
                'id': caso_id, 'temperatura': temperaturas[caso_id],
                'valor': orden.amount_total if orden else 0.0,
                'cantidad': piezas[orden.id] if orden else 0.0,
                # la cotización que vence hoy o mañana sube (el peso es un ajuste; 0 = no cuenta)
                'vence_pronto': bool(orden and R.vence_pronto(orden.validity_date, hoy))})
        puntos = R.puntuaciones(filas, ajustes.peso_valor, ajustes.peso_interes, ajustes.peso_vence_pronto)
        self._za_asignar_por_valor('puntuacion', {caso_id: puntos.get(caso_id, 0.0) for caso_id in self._ids})
        self._za_asignar_por_valor(
            'cotizacion_id', {caso_id: cotizaciones[caso_id].id if caso_id in cotizaciones else False
                              for caso_id in self._ids})
        self._za_asignar_por_valor(
            'apartado_id', {caso_id: apartados[caso_id].id if caso_id in apartados else False
                            for caso_id in self._ids})

    @api.depends('cotizacion_id', 'apartado_id')
    def _compute_valor(self):
        """Lo que vale lo que el caso tiene en juego, de la cotización abierta o del apartado (ya calculados juntos
        en ``_compute_cotizacion_y_puntos``). Solo lo pide la página de la cola."""
        hoy = self.env['dcasa.reparto']._hoy()
        for caso in self:
            orden = caso.cotizacion_id
            apartado = caso.apartado_id
            caso.cotizacion_vence = (R.vence_pronto(orden.validity_date, hoy) or False) if orden else False
            # Lo que vale lo que tiene en juego: la cotización o el apartado, el que sea más grande.
            base = max((o for o in (orden, apartado) if o), key=lambda o: o.amount_total, default=None)
            caso.cotizacion_total = base.amount_total if base else 0.0
            caso.cotizacion_cantidad = sum(
                linea.product_uom_qty for linea in base.order_line if not linea.display_type) if base else 0.0

    @api.depends('conversacion_id.ultimo_mensaje_autor', 'conversacion_id.ultima_actividad',
                 'conversacion_oficial_id.ultimo_mensaje_cliente', 'pasado_en')
    def _compute_ultima_interaccion(self):
        for caso in self:
            qr, oficial = caso.conversacion_id.sudo(), caso.conversacion_oficial_id.sudo()
            momentos = [m for m in (qr.ultima_actividad, oficial.ultimo_mensaje_cliente, caso.pasado_en) if m]
            caso.ultima_interaccion = max(momentos) if momentos else False

    @api.depends('conversacion_id.ultimo_mensaje_autor', 'conversacion_id.ultima_actividad',
                 'conversacion_oficial_id.ultimo_mensaje_autor', 'conversacion_oficial_id.ultimo_mensaje_cliente',
                 'pasado_en', 'contactado_en')
    def _compute_espera_respuesta(self):
        """Si el cliente contestó y espera: por el QR, o por el WhatsApp oficial cuando la Zona ya le escribió (por el
        QR o con una plantilla) y lo último de ese chat, después del pase, es suyo (decisión de la dueña, 2026-12-17: lo
        que contesta un cliente de la Zona se queda en la Zona). La cola lo mira en todos los casos abiertos: se lee de
        golpe y se asigna por grupos (sí / no), no caso por caso."""
        casos = {fila['id']: fila for fila in self.read(
            ['abierto', 'conversacion_id', 'conversacion_oficial_id', 'pasado_en', 'contactado_en'], load=None)}
        chats = self.conversacion_id | self.conversacion_oficial_id
        filas = {fila['id']: fila for fila in chats.sudo().read(
            ['ultimo_mensaje_autor', 'ultimo_mensaje_cliente'], load=None)}

        def contesto_por_el_oficial(fila):
            oficial = filas.get(fila['conversacion_oficial_id']) if fila['conversacion_oficial_id'] else None
            return bool(oficial and oficial['ultimo_mensaje_autor'] == 'cliente' and oficial['ultimo_mensaje_cliente']
                        and fila['pasado_en'] and oficial['ultimo_mensaje_cliente'] > fila['pasado_en'])

        # Solo para los que contestaron por el oficial sin que la Zona les escribiera por el QR: ¿les salió una
        # plantilla? (una sola búsqueda para todos)
        sin_contacto = {fila['conversacion_oficial_id'] for fila in casos.values()
                        if fila['abierto'] and not fila['contactado_en'] and contesto_por_el_oficial(fila)}
        con_plantilla = set()
        if sin_contacto:
            con_plantilla = {conv.id for [conv] in self.env['dcasa.mensaje'].sudo()._read_group(
                [('conversacion_id', 'in', list(sin_contacto)), ('plantilla_id', '!=', False),
                 ('direccion', '=', 'saliente')], ['conversacion_id'])}

        def espera(fila):
            if not fila['abierto']:
                return False
            qr = filas.get(fila['conversacion_id']) if fila['conversacion_id'] else None
            if qr and qr['ultimo_mensaje_autor'] == 'cliente':
                return True
            return contesto_por_el_oficial(fila) and bool(
                fila['contactado_en'] or fila['conversacion_oficial_id'] in con_plantilla)

        self._za_asignar_por_valor('espera_respuesta', {caso_id: espera(fila) for caso_id, fila in casos.items()})

    @api.depends('etapa', 'conversacion_id.ultimo_mensaje_cliente', 'conversacion_oficial_id.ultimo_mensaje_cliente',
                 'volvio_oficial_en')
    def _compute_contacto(self):
        estados = self._estado_de_contacto()
        for caso in self:
            se_puede, por_que, cuando = estados[caso.id]
            caso.se_puede_escribir, caso.por_que_no_escribir, caso.cuando_se_puede = se_puede, por_que, cuando

    def _fichas_del_cliente(self):
        """Todas las fichas con las que este cliente puede estar en el sistema: la del caso, su ficha comercial (la
        empresa), la de la oportunidad y la de quien escribió por cada chat (el contacto de la empresa)."""
        self.ensure_one()
        fichas = (self.partner_id | self.lead_id.partner_id | self.conversacion_oficial_id.partner_id
                  | self.conversacion_id.partner_id).sudo()
        return fichas | fichas.commercial_partner_id

    def _ficha_que_pidio_no_contactar(self):
        """La ficha que pidió que no le escribamos (vacía si ninguna). «No contactar» vale si lo tiene CUALQUIERA de
        las fichas del cliente: la baja la da quien escribe, que no siempre es la ficha del caso."""
        self.ensure_one()
        return self._fichas_del_cliente().filtered('dcasa_no_contactar')[:1]

    def _ya_compro(self):
        """¿Ya es cliente? El mismo criterio de los seguimientos de Juan (una factura pagada, de cuando sea): la Zona
        es para quien quiso comprar y nunca compró."""
        self.ensure_one()
        return bool(self.partner_id) and self.partner_id.sudo()._dcasa_conv_ya_compro()

    @api.private
    def _za_precargar_la_pagina(self, memoria):
        """Trae de UNA vez lo que ``_freno_de_la_ficha`` pregunta de cada caso de ``self`` (una página de la cola): las
        fichas de cada cliente (la del caso, la de su oportunidad, la de cada chat y sus fichas comerciales) y quiénes
        ya compraron (en ``memoria``, la de ``_freno_de_la_ficha``). Sin esto cada fila hacía su consulta de fichas y su
        consulta de facturas (100 filas = 200 consultas). Lo de las facturas es la misma regla de
        ``res.partner._dcasa_conv_ya_compro`` (factura de cliente publicada y pagada de la ficha comercial), de golpe;
        una prueba vigila que den lo mismo (si esa regla cambia, cambia aquí también). Solo con varios casos: uno solo
        sigue preguntando por ``_ya_compro``."""
        fichas = (self.partner_id | self.lead_id.partner_id | self.conversacion_oficial_id.partner_id
                  | self.conversacion_id.partner_id).sudo()
        (fichas | fichas.commercial_partner_id).fetch()
        if type(self.env['res.partner'])._dcasa_conv_ya_compro is not REGLA_DE_YA_COMPRO:
            return   # otro módulo (o una prueba) cambió la regla: se pregunta caso por caso, como siempre
        propias = self.partner_id.sudo().filtered(lambda ficha: ('compro', ficha.id) not in memoria)
        if not propias:
            return
        comerciales = {ficha.id: ficha.commercial_partner_id.id for ficha in propias}
        filas = self.env['account.move'].sudo()._read_group(
            [('move_type', '=', 'out_invoice'), ('state', '=', 'posted'),
             ('payment_state', 'in', ('paid', 'in_payment')),
             ('commercial_partner_id', 'in', sorted(set(comerciales.values())))],
            ['commercial_partner_id'])
        pagaron = {comercial.id for (comercial,) in filas}
        for ficha_id, comercial_id in comerciales.items():
            memoria[('compro', ficha_id)] = comercial_id in pagaron

    def _es_del_equipo(self, equipo=None):
        """¿El cliente del caso es del equipo (usuario, empleado o empresa propia)? A ellos no se les escribe."""
        self.ensure_one()
        equipo = equipo if equipo is not None else self.env['res.partner']._dcasa_contactos_del_equipo()
        return bool((self.partner_id | self.partner_id.commercial_partner_id) & equipo)

    def _freno_de_la_ficha(self, memoria=None, contesta=False):
        """Por qué no se le escribe a este cliente por QUIÉN ES (``''`` si nada lo frena): una de sus fichas pidió que
        no le escribamos, es del equipo o ya es cliente (compró). ``memoria``: un diccionario para no repetir las
        preguntas con muchos casos. ``contesta``: el cliente escribió y se le contesta; «ya compró» no frena eso (lo
        que una vendedora hace en Conversaciones; el envío vuelve a frenar a un agente de IA)."""
        self.ensure_one()
        memoria = {} if memoria is None else memoria
        partner = self.partner_id.sudo()
        baja = self._ficha_que_pidio_no_contactar()
        if baja:
            return self.env._('%s pidió que no le escribamos.', baja.display_name)
        if 'equipo' not in memoria:
            memoria['equipo'] = self.env['res.partner']._dcasa_contactos_del_equipo()
        if self._es_del_equipo(memoria['equipo']):
            return self.env._('%s es del equipo de D\'CASA: no se le escribe como cliente.', partner.display_name)
        if contesta:
            return ''   # «ya compró» frena el seguimiento, no que una persona le conteste (G9, 2026-12-19)
        if ('compro', partner.id) not in memoria:
            memoria[('compro', partner.id)] = self._ya_compro()
        if memoria[('compro', partner.id)]:
            return self.env._('%s ya es cliente (ya compró): la Zona no le hace seguimiento. Atiéndelo por ventas.',
                              partner.display_name)
        return ''

    @api.private
    def _estado_de_contacto(self, ajustes=None, ahora=None, memoria=None):
        """``{caso.id: (se_puede, por_qué_no, cuándo_sí)}``: si se le puede escribir por el QR ahora, y si no, por qué y
        cuándo sí. Une los frenos de siempre del QR (``_dcasa_qr_disponible`` y ``_dcasa_motivo_para_no_escribir``), el
        botón
        rojo y «volvió por el oficial». Una sola pregunta al Worker (la salud del puente) para todos los casos. Si se
        puede pero no sale enseguida (los minutos entre mensajes, el horario), ``cuándo_sí`` es cuándo sale.
        ``memoria``: el diccionario donde se guarda lo del equipo y quién ya compró; la página de la cola lo comparte
        con la etiqueta de la ventana de 24 horas (``ventana.py``) para no preguntar dos veces lo mismo."""
        Conversacion = self.env['dcasa.conversacion']
        ajustes_juan = ajustes or self.env['dcasa.juan.ajustes'].obtener()
        za = self.env['dcasa.za.ajustes'].obtener()
        ahora = ahora or fields.Datetime.now()
        horario = ajustes_juan.horario()
        qr = None
        cuando_sale = False
        # (lo del equipo y lo de quién ya compró se pregunta una vez, no por caso)
        memoria = {} if memoria is None else memoria
        salida = {}
        if len(self) > 1 and not za.pausada:   # con un solo caso no hay nada que ahorrar
            self._za_precargar_la_pagina(memoria)   # las fichas y quién ya compró, de todos a la vez
        for caso in self:
            antes_del_qr = caso._za_contacto_antes_del_qr(za, ahora, memoria)
            if antes_del_qr:
                salida[caso.id] = antes_del_qr
                continue
            if qr is None:
                qr = Conversacion._dcasa_qr_disponible(ajustes_juan)
            if not qr[0]:
                salida[caso.id] = (False, qr[1], False)
                continue
            partner = caso.partner_id.sudo()
            oficial, chat_qr = caso.conversacion_oficial_id.sudo(), caso.conversacion_id.sudo()
            freno = caso._freno_de_la_ficha(memoria, contesta=bool(chat_qr and chat_qr.ultimo_mensaje_cliente))
            if freno:
                salida[caso.id] = (False, freno, False)
                continue
            volvio = caso._volvio_por_el_oficial(ahora)
            if volvio:
                salida[caso.id] = (False, self.env._(
                    'Volvió a escribir por el WhatsApp oficial el %s y la Zona no le contesta por ese canal. Cuando '
                    'se cierre la ventana de 24 horas se le puede escribir por el QR.',
                    H.texto_fecha_hora(oficial.ultimo_mensaje_cliente, horario)),
                    oficial.ultimo_mensaje_cliente + Q.VENTANA_24H)
                continue
            if chat_qr and chat_qr.ultimo_mensaje_cliente:
                salida[caso.id] = (True, '', False)   # ya contestó por este número: no es un primer mensaje
                continue
            if chat_qr and caso.contactado_en:
                # Ya se le escribió y no ha contestado: ahora toca un SEGUIMIENTO (a los 2 días el primero, a los 3 el
                # segundo; no hay que esperar los 30 días de un primer mensaje nuevo).
                salida[caso.id] = caso._estado_de_seguimiento(chat_qr, za, horario, ahora)
                continue
            freno = Conversacion._dcasa_motivo_para_no_escribir(partner, MOTIVO_EN_EL_LIBRO, ajustes_juan, ahora,
                                                                origen=oficial or None)
            if freno:
                salida[caso.id] = (False, freno, False)
                continue
            if cuando_sale is False:
                cuando_sale = Conversacion._za_cuando_sale(ajustes_juan, ahora)
            salida[caso.id] = (True, '', cuando_sale)
        return salida

    def _za_contacto_antes_del_qr(self, za, ahora, memoria):
        """Lo de ``_estado_de_contacto`` que no depende del QR: el caso cerrado, la Zona pausada y el cliente que
        contestó por el WhatsApp oficial con la ventana de 24 horas abierta (se le contesta por ahí: no hace falta el
        QR). ``None`` si nada de eso decide."""
        self.ensure_one()
        if self.etapa not in R.ETAPAS_ABIERTAS:
            return (False, self.env._('El caso ya está cerrado.'), False)
        if za.pausada:
            return (False, self.env._('La Zona está pausada (botón rojo).'), False)
        if self._za_oficial_para_escribir(ahora):
            freno = self._freno_de_la_ficha(memoria, contesta=True)   # escribió por el oficial: se le contesta
            return (False, freno, False) if freno else (True, '', False)
        return None

    def _za_oficial_para_escribir(self, ahora=None):
        """El chat del WhatsApp oficial si la Zona le puede contestar por ahí AHORA, o vacío (decisión de la dueña,
        2026-12-17: lo que contesta un cliente de la Zona se queda en la Zona). Sí cuando el caso está abierto, el chat
        es del WhatsApp oficial, el cliente escribió ahí después del pase, hace menos de 24 horas (la ventana de Meta
        está abierta) y no contestó después por el QR (entonces se sigue por el QR)."""
        self.ensure_one()
        vacio = self.env['dcasa.conversacion']
        oficial, qr = self.conversacion_oficial_id.sudo(), self.conversacion_id.sudo()
        if not oficial or oficial.canal != CANAL_OFICIAL or self.etapa not in R.ETAPAS_ABIERTAS:
            return vacio
        ultimo = oficial.ultimo_mensaje_cliente
        if not ultimo or ultimo <= self.pasado_en \
                or not Q.ventana_abierta(oficial.canal, ultimo, ahora or fields.Datetime.now()):
            return vacio
        if qr and qr.ultimo_mensaje_cliente and qr.ultimo_mensaje_cliente > ultimo:
            return vacio
        return oficial

    def _volvio_por_el_oficial(self, ahora=None):
        """¿El cliente está activo por el WhatsApp oficial (ventana de 24 horas abierta) y escribió ahí después que por
        el QR? Entonces la Zona no le escribe por el QR: le contesta por el oficial (``_za_oficial_para_escribir``)."""
        self.ensure_one()
        ahora = ahora or fields.Datetime.now()
        oficial, qr = self.conversacion_oficial_id.sudo(), self.conversacion_id.sudo()
        ultimo = oficial.ultimo_mensaje_cliente
        if not ultimo or not Q.ventana_abierta(oficial.canal, ultimo, ahora):
            return False
        contesto_por_el_qr = bool(qr and qr.ultimo_mensaje_cliente and qr.ultimo_mensaje_cliente >= ultimo)
        return ultimo > self.pasado_en and not contesto_por_el_qr

    @api.private
    def _motivo_de_freno(self, con_qr=True, volvio=True):
        """Por qué NO se le puede escribir al cliente de este caso por el QR ahora (``''`` si sí). Es la lista de TODO
        lo que sale por la Zona (el texto libre, el material de cierre, lo programado, el reintento): el botón rojo,
        el caso cerrado, «No contactar» en CUALQUIERA de sus fichas, alguien del equipo, el cliente que volvió por el
        WhatsApp oficial sin contestar por el QR y, con ``con_qr``, que el WhatsApp de seguimiento esté encendido y
        conectado. ``volvio=False`` salta lo de «volvió por el oficial» (la factura sale igual, como en la puerta de
        siempre)."""
        self.ensure_one()
        if self.env['dcasa.za.ajustes'].obtener().pausada:
            return self.env._('La Zona de Ataque está pausada (botón rojo): nada se envía hasta que Gerencia la '
                              'reanude.')
        if self.etapa not in R.ETAPAS_ABIERTAS:
            return self.env._('El caso ya está cerrado.')
        baja = self._ficha_que_pidio_no_contactar()
        if baja:
            return self.env._('%s pidió que no le escribamos.', baja.display_name)
        if self._es_del_equipo():
            return self.env._('%s es del equipo de D\'CASA: no se le escribe como cliente.',
                              self.partner_id.sudo().display_name)
        chat = self.conversacion_id.sudo()
        if volvio and self._volvio_por_el_oficial() and not (chat and chat.ultimo_mensaje_cliente):
            return self.env._('El cliente volvió a escribir por el WhatsApp oficial: contéstale por ahí desde la Zona '
                              'mientras la ventana de 24 horas esté abierta. Por el QR no se le escribe hasta que se '
                              'cierre.')
        if con_qr:
            disponible, por_que = self.env['dcasa.conversacion']._dcasa_qr_disponible()
            if not disponible:
                return por_que
        return ''

    def _precios_permitidos(self):
        """Los montos que la guardia de salida deja decir de este caso: solo los de SU cotización o SU apartado de Odoo
        (el total, el subtotal, el ITBMS y, de cada línea, el precio de lista, el unitario con su ITBMS y descuento, el
        subtotal y el total con ITBMS), con el formato «$1,234.00». Antes faltaban los montos con ITBMS de cada línea
        y el ITBMS de la orden, y la guardia borraba esos precios legítimos (2026-12-14)."""
        self.ensure_one()
        montos = set()
        for orden in (self.cotizacion_id | self.apartado_id).sudo():
            valores = [orden.amount_total, orden.amount_untaxed, orden.amount_tax]
            for linea in orden.order_line.filtered(lambda lin: not lin.display_type):
                valores += [linea.price_unit, linea.price_subtotal, linea.price_total, linea.price_reduce_taxinc]
            montos.update(f'${valor:,.2f}' for valor in valores if valor)
        return sorted(montos)

    # ------------------------------------------------------------------
    # Abrir un caso
    # ------------------------------------------------------------------

    @api.private
    @api.model
    def _persona_por_turno(self):
        """A quién le toca el caso nuevo: por turnos y parejo entre las personas de la Zona que reciben (la que lleva
        menos
        casos abiertos; con empate, la que lleva más tiempo sin recibir)."""
        personas = self.env['res.users']._za_personas()
        recibe = personas.filtered('dcasa_disponible') or personas
        if not recibe:
            return personas
        cuentas = {u.id: 0 for u in recibe}
        for persona, n in self._read_group([('abierto', '=', True), ('persona_id', 'in', recibe.ids)],
                                           ['persona_id'], ['__count']):
            cuentas[persona.id] = n
        ultima = {}
        for fila in self.sudo().search_read([('persona_id', 'in', recibe.ids)], ['persona_id', 'id'],
                                            order='id desc', limit=200):
            ultima.setdefault(fila['persona_id'][0], fila['id'])
        return min(recibe, key=lambda u: (cuentas[u.id], ultima.get(u.id, 0), u.id))

    @api.private
    @api.model
    def _vendedora_de_origen(self, lead, conv):
        """De quién era el cliente: la vendedora de su oportunidad o la que atendía su chat; si no, la última que le
        escribió. Con ella firma la Zona. Vacío si nunca lo tuvo una vendedora (firma «el equipo de D'CASA»)."""
        personas = self.env['res.users']._za_personas() | self.env['res.users']._za_agentes()
        juan = self.env.ref('dcasa_conversaciones.user_juan', raise_if_not_found=False)
        candidatas = [lead.user_id if lead else None, conv.asignada_a if conv else None]
        if conv:
            ultimo = self.env['dcasa.mensaje'].sudo().search([
                ('conversacion_id', '=', conv.id), ('autor', '=', 'vendedora'), ('tipo', '=', 'mensaje'),
                ('usuario_id', '!=', False)], order='id desc', limit=1)
            candidatas.append(ultimo.usuario_id)
        for usuario in candidatas:
            if usuario and usuario.active and not usuario.share and usuario != juan and usuario not in personas:
                return usuario
        return self.env['res.users']

    @api.private
    @api.model
    def _abrir(self, partner, motivo, lead=None, oficial=None, texto=None, desde=None, ingreso_por='sofia',
               origen='sofia', usuario=None, canal='sofia', persona=None):
        """Abre un caso en la cola (con sudo: quien llama ya comprobó que se puede). Si el cliente ya tiene uno abierto,
        devuelve ese (no duplica). Deja el pase en el libro, los hitos de la ruta y el chat oficial «congelado» para la
        vendedora."""
        Caso = self.sudo()
        dominio = [('abierto', '=', True)]
        dominio += ['|', ('partner_id', '=', partner.id), ('lead_id', '=', lead.id)] if lead \
            else [('partner_id', '=', partner.id)]
        abierto = Caso.search(dominio, limit=1)
        if abierto:
            return abierto
        origen_vendedora = self._vendedora_de_origen(lead, oficial) if origen == 'sofia' else self.env['res.users']
        persona = persona if persona is not None else self._persona_por_turno()
        ahora = fields.Datetime.now()
        valores = {
            'partner_id': partner.id, 'lead_id': lead.id if lead else False,
            'conversacion_oficial_id': oficial.id if oficial else False, 'motivo_ingreso': motivo,
            'motivo_texto': (texto or '')[:300] or False, 'desde': desde or False, 'pasado_en': ahora,
            'nuevo_en': ahora,
            'ingreso_por': ingreso_por, 'origen': origen, 'vendedora_origen_id': origen_vendedora.id or False,
            'persona_id': persona.id if persona else False,
        }
        try:
            with self.env.cr.savepoint():
                caso = Caso.create(valores)
        except UniqueViolation:   # otra revisión lo abrió un instante antes: no es un error
            return Caso.search([('abierto', '=', True), ('partner_id', '=', partner.id)], limit=1)
        if oficial:
            oficial.sudo().write({'dcasa_za_caso_id': caso.id, 'dcasa_za_corte': ahora, 'dcasa_za_oculta': False})
        if lead:
            lead.sudo().write({'dcasa_za_caso_id': caso.id})
        # Si el cliente ya tenía chat por el QR (le mandaron una factura, por ejemplo), es el de la Zona.
        chat_qr = self.env['dcasa.conversacion']._dcasa_conversacion_qr(partner)
        if chat_qr:
            caso._ligar_chat_qr(chat_qr)
        Evento = self.env['dcasa.za.evento']
        Evento._anotar(caso, 'ingreso', canal, texto or dict(R.MOTIVOS_DE_INGRESO).get(motivo), usuario,
                       datos={'motivo': motivo, 'origen': origen, 'ingreso_por': ingreso_por})
        if persona:
            Evento._anotar(caso, 'asignacion', 'sistema', self.env._('Le tocó a %s por turno.', persona.name), persona)
        caso._anotar_la_ruta(oficial, ahora, usuario)
        return caso

    def _anotar_la_ruta(self, oficial, ahora, usuario=None):
        """Los hitos del recorrido hasta aquí: llegó por Juan, pasó a una vendedora, venció la ventana y entró."""
        self.ensure_one()
        Ruta = self.env['dcasa.za.ruta']
        partner = self.partner_id
        if oficial:
            Ruta._anotar(partner, 'llego_juan', oficial.inicio or oficial.create_date, self, detalle=oficial.canal)
            reparto = self.env['dcasa.reparto'].sudo().search([('conversacion_id', '=', oficial.id)], order='id',
                                                              limit=1)
            if reparto:
                Ruta._anotar(partner, 'paso_vendedora', reparto.momento, self, reparto.usuario_id)
            elif self.vendedora_origen_id:
                Ruta._anotar(partner, 'paso_vendedora', oficial.inicio or oficial.create_date, self,
                             self.vendedora_origen_id)
        if self.desde:
            Ruta._anotar(partner, 'vencio_ventana', self.desde, self)
        Ruta._anotar(partner, 'entro_zona', ahora, self, usuario)

    @api.private
    def _ligar_chat_qr(self, chat):
        """El chat del QR de este cliente es el de la Zona: se liga al caso y se esconde del equipo de ventas."""
        self.ensure_one()
        chat = chat.sudo()
        if self.conversacion_id and self.conversacion_id != chat:
            return
        chat.write({'dcasa_za_caso_id': self.id, 'dcasa_za_oculta': True, 'dcasa_za_corte': fields.Datetime.now()})
        if self.conversacion_id != chat:
            self.sudo().write({'conversacion_id': chat.id})

    # ------------------------------------------------------------------
    # Cambios de etapa
    # ------------------------------------------------------------------

    @api.private
    def _subir_a(self, etapa, canal='sistema', usuario=None, detalle=None):
        """Sube el caso a ``etapa`` si es un paso adelante (el embudo nunca retrocede) y deja la fecha y el libro."""
        self.ensure_one()
        if self.etapa in R.ETAPAS_FINALES or R.ORDEN_DE_ETAPA[etapa] <= R.ORDEN_DE_ETAPA[self.etapa]:
            return False
        antes = self.etapa
        self.sudo().write({'etapa': etapa, f'{etapa}_en': fields.Datetime.now()})
        self.env['dcasa.za.evento']._anotar(self, 'etapa', canal, detalle or self.env._(
            'De «%(antes)s» a «%(ahora)s».', antes=dict(R.ETAPAS)[antes], ahora=dict(R.ETAPAS)[etapa]), usuario,
            datos={'de': antes, 'a': etapa})
        return True

    @api.private
    def _terminar(self, etapa, canal='sistema', usuario=None, motivo=None, nota=None, detalle=None, tipo='cierre'):
        """Cierra el caso (``cerrado`` = se vendió, ``perdido`` = se descartó). Libera el candado y, si la Zona lo
        perdió por una razón, la deja escrita. El chat y el historial no se tocan."""
        self.ensure_one()
        if self.etapa in R.ETAPAS_FINALES:
            return False
        valores = {'etapa': etapa, f'{etapa}_en': fields.Datetime.now(), 'reclamado_por': False,
                   'reclamado_hasta': False, 'espera_persona': False, 'espera_persona_nota': False,
                   'espera_persona_a_id': False}
        if etapa == 'perdido':
            valores.update({'motivo_perdida': motivo or 'otro', 'motivo_perdida_nota': (nota or '')[:200] or False})
        self.sudo().write(valores)
        self.env['dcasa.za.evento']._anotar(
            self, tipo, canal, detalle or (dict(R.MOTIVOS_DE_PERDIDA).get(motivo) if etapa == 'perdido' else
                                           self.env._('Se cerró la venta.')), usuario,
            datos={'etapa': etapa, 'motivo': motivo, 'nota': nota})
        self._cancelar_lo_programado(self.env._('se descartó el caso') if tipo == 'descarte'
                                     else self.env._('el caso de la Zona se cerró'))
        return True

    @api.private
    def _cancelar_lo_programado(self, motivo):
        """Lo que la Zona dejó programado en el chat del QR de este caso ya no sale: queda como nota interna con su
        texto y se le avisa a quien lo programó. Nunca tumba el cierre del caso. Devuelve cuántos canceló."""
        self.ensure_one()
        chat = self.conversacion_id.sudo()
        if not chat:
            return 0
        cancelados = 0
        for programado in self.env['dcasa.mensaje'].sudo().search([
                ('conversacion_id', '=', chat.id), ('estado_envio', '=', 'programado')]):
            try:
                with self.env.cr.savepoint():
                    chat._programado_ya_no_sale(programado, motivo)
                    cancelados += 1
            except Exception:   # noqa: BLE001 — cerrar el caso no depende de que se pueda avisar
                _logger.exception('Zona de Ataque: no pude cancelar el mensaje programado %s', programado.id)
        return cancelados

    # ------------------------------------------------------------------
    # El mantenimiento (cada 30 minutos)
    # ------------------------------------------------------------------

    @api.model
    def _cron_mantenimiento(self):
        """Pone al día los casos abiertos con lo que pasó fuera de la Zona: si su oportunidad se ganó o se perdió, el
        caso se cierra; si se cotizó, sube a «Cotizado». Nunca falla por un caso raro. Devuelve cuántos movió.

        Por tandas de ``MAX_CASOS_POR_MANTENIMIENTO`` que RECORREN todos los abiertos (2026-12-21): cada corrida sigue
        donde quedó la anterior (por id, el último guardado en ``PARAM_MANTENIMIENTO``) y, al llegar al final, vuelve
        a empezar. Antes eran «los 2,000 más nuevos» y, con más de 6,000 abiertos, los viejos nunca se ponían al día."""
        movidos = 0
        for caso in self._za_tanda_de_mantenimiento():
            try:
                with self.env.cr.savepoint():
                    movidos += 1 if caso._sincronizar() else 0
            except Exception:   # noqa: BLE001 — un caso raro no deja a los demás sin revisar
                _logger.exception('Zona de Ataque: no pude poner al día el caso %s', caso.id)
        return movidos

    @api.private
    @api.model
    def _za_tanda_de_mantenimiento(self):
        """La tanda de esta corrida: los abiertos con id mayor al último revisado, en orden de id; si no alcanzan, se
        completa desde el principio (sin repetir). Guarda dónde quedó. Así ningún caso abierto se queda sin revisar:
        con N abiertos, cada uno se revisa al menos una vez cada ``ceil(N / tanda)`` corridas."""
        Parametro = self.env['ir.config_parameter'].sudo()
        tamano = MAX_CASOS_POR_MANTENIMIENTO
        try:
            ultimo = int(Parametro.get_param(PARAM_MANTENIMIENTO) or 0)
        except ValueError:
            ultimo = 0
        Caso = self.sudo()
        tanda = Caso.search([('abierto', '=', True), ('id', '>', ultimo)], order='id', limit=tamano)
        if len(tanda) < tamano and ultimo:
            tanda |= Caso.search([('abierto', '=', True), ('id', '<=', ultimo)], order='id',
                                 limit=tamano - len(tanda))
        # Dónde quedó: el último de la tanda en el recorrido (si dio la vuelta, el último de la vuelta nueva).
        vuelta = tanda.filtered(lambda caso: caso.id <= ultimo) if ultimo else Caso
        fin = (vuelta or tanda)[-1:].id if tanda else 0
        Parametro.set_param(PARAM_MANTENIMIENTO, str(fin))
        return tanda

    @api.private
    def _sincronizar(self):
        """Lo que pasó con su oportunidad: ganada = «Cerrado»; perdida o archivada = «Perdido» (otro). Si ya tiene una
        cotización abierta hecha después del pase, sube a «Cotizado»."""
        self.ensure_one()
        lead = self.lead_id
        if lead:
            if lead.won_status == 'won':
                return self._terminar('cerrado', detalle=self.env._('La oportunidad se ganó.'), tipo='venta')
            if lead.won_status == 'lost' or not lead.active:
                return self._terminar('perdido', motivo='otro', nota=self.env._('La oportunidad se cerró.'))
        orden = self._cotizaciones_abiertas().get(self.id)
        if orden and orden.create_date and orden.create_date >= self.pasado_en:
            return self._subir_a('cotizado', detalle=self.env._('Tiene la cotización %s.', orden.name))
        return False

    @api.private
    def _cerrar_las_de(self, partner, motivo='otro', nota=None, canal='sistema', conversaciones=None):
        """Cierra los casos abiertos de ``partner`` (pidió que no lo contacten, compró por otro lado…) y los ligados a
        esas ``conversaciones``: quien pide la baja es quien escribe por el chat, que no siempre es la ficha del
        caso (el contacto de una empresa)."""
        dominio = [('partner_id', 'in', (partner | partner.commercial_partner_id).ids)]
        if conversaciones:
            dominio = ['|', '|'] + dominio + [('conversacion_oficial_id', 'in', conversaciones.ids),
                                             ('conversacion_id', 'in', conversaciones.ids)]
        for caso in self.sudo().search([('abierto', '=', True)] + dominio):
            caso._terminar('perdido', canal, motivo=motivo, nota=nota)

    @api.private
    def _error_si_cerrado(self):
        self.ensure_one()
        if self.etapa not in R.ETAPAS_ABIERTAS:
            raise UserError(self.env._('Ese caso ya está cerrado.'))
