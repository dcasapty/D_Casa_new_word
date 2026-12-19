"""Plantillas de la API oficial de WhatsApp: ``dcasa.plantilla.meta`` (piloto del 2026-12-11, docs/JUAN_CANALES.md,
«Plantillas»).

Pasadas 24 horas del último mensaje del cliente, Meta solo deja escribirle con una PLANTILLA que ellos aprobaron, y
la cobra. Este registro es el catálogo de las que existen en el Administrador de WhatsApp: el nombre tal cual está
en Meta, su idioma, la categoría (marketing o utilidad), el texto de referencia con sus {{1}}, {{2}}… y qué lleva
cada hueco. El texto lo tiene Meta: aquí es solo la referencia que se ve en pantalla y se anota en el chat de lo que
se mandó.

Decisiones de la dueña (2026-12-11), que esto cumple:

* **Apagado de fábrica** (``plantillas_oficiales_activas``): mientras Meta no apruebe las plantillas y la dueña no
  las encienda, el código no manda nada.
* **Solo a quien ya le escribió al WhatsApp oficial**, pasadas las 24 horas y que no pidió que no le escribamos; o
  (2026-12-18, decisión del dueño) a quien nunca le escribió pero tiene una cotización o un carrito abierto, con un
  tope de ``PRIMER_CONTACTO_POR_DIA`` al día (parámetro ``dcasa_conversaciones.plantillas_primer_contacto_por_dia``).
* **Tope de dinero** al mes (US$75), con el precio por plantilla como AJUSTE editable y rotulado «estimado» (los
  US$0.085 son de tablas de terceros, a confirmar en la tarifa de Meta). El gasto se CALCULA del libro de mensajes:
  no hay una columna de saldo que alguien pueda editar. Al llegar al tope no sale nada más hasta el mes siguiente y
  se avisa UNA vez a Gerencia y a la Zona.
* **Medición por plantilla**: enviadas, respondieron (hasta 24 horas después) y ventas pagadas (hasta 30 días
  después, la misma regla de la atribución de la Zona), para decidir si el piloto sigue (3 ventas o más al mes).
* Un error de aquí **nunca** frena una venta, un pago ni un chat: el envío de una plantilla es una acción aparte que
  quien la pide ve fallar; lo demás no se entera.

Sin métodos públicos: todo lo que hace algo es privado (``_``) y lo llaman las herramientas de la Zona de Ataque,
que ya comprobaron quién es quien pide."""
import logging
import re
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from . import horario as H

_logger = logging.getLogger(__name__)

CATEGORIAS = [('marketing', 'Marketing'), ('utilidad', 'Utilidad')]
ESTADOS = [('pendiente', 'Pendiente de aprobación en Meta'), ('aprobada', 'Aprobada'), ('pausada', 'Pausada')]
# Lo que puede llenar un hueco. Cada uno tiene siempre con qué llenarse (o falla con un mensaje claro): una clave
# inventada le llegaría al cliente vacía.
VARIABLES_POSIBLES = [
    ('nombre', 'El nombre del cliente'),
    ('producto', 'Lo que le interesó'),
    ('firma', 'Quien escribe (su nombre de pila)'),
]
CLAVES_DE_VARIABLES = tuple(clave for clave, _nombre in VARIABLES_POSIBLES)
CANAL_OFICIAL = 'whatsapp_cloud'
# La ventana de Meta: pasadas estas horas del último mensaje del cliente, el texto libre ya no sale.
HORAS_DE_LA_VENTANA = 24
# «Respondieron» y «ventas» (decisión de la dueña, 2026-12-11): una respuesta hasta 24 horas después; una venta pagada
# hasta 30 días después (la misma regla de la atribución de la Zona: ``dcasa_zona_ataque/models/atribucion_reglas.py``).
HORAS_PARA_RESPONDER = 24
DIAS_PARA_COMPRAR = 30
MAX_VARIABLES = 10
MAX_LARGO_VARIABLE = 100
# El candado del tope de dinero (``pg_advisory_xact_lock``): dos envíos a la vez no pueden pasarse del tope juntos.
LLAVE_TOPE = 7303
# Decisión del dueño (2026-12-18): las plantillas también para quien nunca le escribió al WhatsApp oficial pero dejó su
# celular en una cotización o un carrito, con un tope bajo al día para cuidar la calificación del número ante Meta.
PARAM_PRIMER_CONTACTO = 'dcasa_conversaciones.plantillas_primer_contacto_por_dia'
PRIMER_CONTACTO_POR_DIA = 30

RE_NOMBRE_META = re.compile(r'^[a-z0-9_]{1,512}$')
RE_IDIOMA = re.compile(r'^[a-z]{2,3}(_[A-Z]{2})?$')
RE_HUECO = re.compile(r'\{\{(\d+)\}\}')
# Un monto en lo que llena un hueco: el precio va en la respuesta de Juan, nunca en la plantilla.
RE_DINERO = re.compile(r'\$|\bb/\.|\busd\b|d[oó]lar|balboa', re.IGNORECASE)


# ---------------------------------------------------------------------------
# Lo puro (sin base de datos)
# ---------------------------------------------------------------------------

def huecos_del_texto(texto):
    """Los números de {{n}} del texto, EN EL ORDEN en que aparecen (con repetidos)."""
    return [int(n) for n in RE_HUECO.findall(texto or '')]


def problema_de_huecos(texto):
    """``''`` si los huecos del texto van como Meta los pide ({{1}}, {{2}}… seguidos y en orden de aparición), o por
    qué no. Un texto sin huecos está bien."""
    vistos = []
    for n in huecos_del_texto(texto):
        if n not in vistos:
            vistos.append(n)
    if not vistos:
        return ''
    if vistos != list(range(1, len(vistos) + 1)):
        return ('Las variables van seguidas y en orden: {{1}}, {{2}}, {{3}}… y cada una aparece por primera vez en ese '
                'orden en el texto.')
    if len(vistos) > MAX_VARIABLES:
        return f'Como mucho {MAX_VARIABLES} variables.'
    return ''


def claves_de_variables(valor):
    """«nombre, firma ,producto» → ``['nombre', 'firma', 'producto']`` (sin vacíos)."""
    return [clave.strip().lower() for clave in re.split(r'[,\n;]+', valor or '') if clave.strip()]


def armar_texto(texto, valores):
    """El texto con cada {{n}} reemplazado por ``valores[n - 1]`` (lo que verá el cliente)."""
    def poner(hueco):
        n = int(hueco.group(1))
        return valores[n - 1] if 0 < n <= len(valores) else hueco.group(0)
    return RE_HUECO.sub(poner, texto or '')


def limpiar_valor(valor):
    """Un valor para un hueco: sin saltos de línea ni espacios de más (Meta los rechaza), recortado."""
    texto = re.sub(r'\s+', ' ', str(valor or '')).strip()
    return texto[:MAX_LARGO_VARIABLE].strip()


def nombre_de_pila(nombre):
    """«Hillary-Hark» → «Hillary»; «María del Carmen Pérez» → «María»; «» → «»."""
    partes = [p for p in re.split(r'[\s\-_.@]+', str(nombre or '').strip()) if p]
    return partes[0].capitalize() if partes and partes[0].isupper() else (partes[0] if partes else '')


class DcasaPlantillaMeta(models.Model):
    _name = 'dcasa.plantilla.meta'
    _description = 'Plantilla del WhatsApp oficial (Meta)'
    _inherit = ['mail.thread']
    _order = 'estado, name'
    _rec_name = 'name'

    name = fields.Char(
        'Nombre en Meta', required=True, tracking=True,
        help='Tal cual está en el Administrador de WhatsApp: solo minúsculas, números y guion bajo (por ejemplo '
             '«seguimiento_interes»). Meta no deja cambiarlo después de crearla.')
    descripcion = fields.Char('Para qué sirve', help='Una frase para el equipo («Le interesó un producto»).')
    idioma = fields.Char('Idioma', required=True, default='es', tracking=True,
                         help='El código que le diste en Meta: «es» (español), «es_PA»…')
    categoria = fields.Selection(
        CATEGORIAS, 'Categoría', required=True, default='marketing', tracking=True,
        help='La que escogiste (o la que Meta le puso) al crearla. Meta cobra distinto cada una: confírmalo en su '
             'tarifa.')
    texto = fields.Text(
        'Texto en Meta', required=True, tracking=True,
        help='El texto como lo escribiste en Meta, con sus variables {{1}}, {{2}}… Es la referencia que se ve aquí y '
             'lo que queda anotado en el chat de lo que se mandó. Sin precios: el precio va en la respuesta, no en la '
             'plantilla.')
    variables = fields.Char(
        'Qué lleva cada variable', tracking=True,
        help='En orden, separado por comas: la primera es {{1}}, la segunda {{2}}… Cada una es «nombre» (el nombre del '
             'cliente), «producto» (lo que le interesó) o «firma» (quien escribe). Ejemplo: nombre, firma, producto.')
    ejemplos = fields.Text(
        'Ejemplos para Meta',
        help='Meta pide un ejemplo por cada variable al crear la plantilla. Uno por línea, en el mismo orden. Solo de '
             'referencia: no se manda.')
    estado = fields.Selection(
        ESTADOS, 'Estado', required=True, default='pendiente', tracking=True,
        help='«Aprobada» solo cuando Meta ya la aprobó (míralo en el Administrador de WhatsApp). Solo una plantilla '
             'aprobada sale. «Pausada»: no sale aunque Meta la tenga aprobada. Si Meta la rechaza o la pausa, cámbiala '
             'aquí.')
    active = fields.Boolean('Activa', default=True)
    exige_stock_publicado = fields.Boolean(
        'Exige stock y publicado', default=False, tracking=True,
        help='Para las plantillas que le dicen al cliente que el producto está disponible («sí lo tenemos», «ya '
             'llegó»). Marcada, solo sale con un producto que esté publicado en la web, a la venta y con existencias '
             'libres; su nombre va en la variable «producto». Apagado de fábrica.')
    creada_por_id = fields.Many2one('res.users', 'Quién la creó', readonly=True, default=lambda self: self.env.user,
                                    ondelete='set null')
    n_variables = fields.Integer('Cuántas variables', compute='_compute_n_variables')
    texto_de_muestra = fields.Text('Cómo se vería', compute='_compute_texto_de_muestra')
    # La medición (se calcula del libro de mensajes y de las facturas: no se guarda nada).
    enviadas_mes = fields.Integer('Enviadas este mes', compute='_compute_medicion')
    respondieron_mes = fields.Integer('Respondieron este mes', compute='_compute_medicion')
    ventas_mes = fields.Integer('Ventas pagadas este mes', compute='_compute_medicion')
    enviadas_total = fields.Integer('Enviadas en total', compute='_compute_medicion')
    respondieron_total = fields.Integer('Respondieron en total', compute='_compute_medicion')
    ventas_total = fields.Integer('Ventas pagadas en total', compute='_compute_medicion')

    _nombre_unico = models.Constraint(
        'UNIQUE(name, idioma)', 'Ya hay una plantilla con ese nombre e idioma.')

    # ------------------------------------------------------------------
    # Validaciones
    # ------------------------------------------------------------------

    @api.constrains('name', 'idioma')
    def _check_nombre_e_idioma(self):
        for plantilla in self:
            if not RE_NOMBRE_META.match(plantilla.name or ''):
                raise ValidationError(self.env._(
                    'El nombre en Meta solo lleva minúsculas, números y guion bajo (por ejemplo '
                    '«seguimiento_interes»).'))
            if not RE_IDIOMA.match(plantilla.idioma or ''):
                raise ValidationError(self.env._('El idioma es un código de Meta, por ejemplo «es» o «es_PA».'))

    @api.constrains('texto', 'variables')
    def _check_variables(self):
        for plantilla in self:
            problema = problema_de_huecos(plantilla.texto)
            if problema:
                raise ValidationError(problema)
            if RE_DINERO.search(plantilla.texto or ''):
                raise ValidationError(self.env._(
                    'La plantilla no lleva precios ni montos: el precio va en la respuesta, no en la plantilla.'))
            claves = claves_de_variables(plantilla.variables)
            esperadas = len(set(huecos_del_texto(plantilla.texto)))
            desconocidas = [c for c in claves if c not in CLAVES_DE_VARIABLES]
            if desconocidas:
                raise ValidationError(self.env._(
                    'Cada variable es «nombre», «producto» o «firma». No conozco: %s.', ', '.join(desconocidas)))
            if len(claves) != esperadas:
                raise ValidationError(self.env._(
                    'El texto tiene %(huecos)s variable(s) y dijiste qué lleva %(claves)s: tienen que ser las mismas.',
                    huecos=esperadas, claves=len(claves)))

    @api.depends('texto')
    def _compute_n_variables(self):
        for plantilla in self:
            plantilla.n_variables = len(set(huecos_del_texto(plantilla.texto)))

    @api.depends('texto', 'variables', 'ejemplos')
    def _compute_texto_de_muestra(self):
        for plantilla in self:
            ejemplos = [linea.strip() for linea in (plantilla.ejemplos or '').splitlines() if linea.strip()]
            plantilla.texto_de_muestra = armar_texto(plantilla.texto, ejemplos) if ejemplos else plantilla.texto

    # ------------------------------------------------------------------
    # Armar lo que sale
    # ------------------------------------------------------------------

    def _valores_para(self, datos):
        """``(valores, texto)``: lo que llena cada hueco, EN ORDEN, y el texto ya armado, a partir de ``datos`` (un
        dict ``{'nombre': …, 'producto': …, 'firma': …}``). Falla con un mensaje claro si falta alguno, viene vacío o
        trae un monto."""
        self.ensure_one()
        claves = claves_de_variables(self.variables)
        valores = []
        for clave in claves:
            valor = limpiar_valor(datos.get(clave))
            if not valor:
                raise UserError(self.env._('Falta «%(clave)s»: la plantilla «%(plantilla)s» lo lleva.',
                                           clave=clave, plantilla=self.name))
            if RE_DINERO.search(valor):
                raise UserError(self.env._(
                    '«%(clave)s» no puede llevar precios ni montos: el precio va en la respuesta, no en la plantilla.',
                    clave=clave))
            valores.append(valor)
        return valores, armar_texto(self.texto, valores)

    # ------------------------------------------------------------------
    # Quién puede recibirla
    # ------------------------------------------------------------------

    @api.model
    def _motivo_de_la_conversacion(self, conversacion, ahora=None):
        """Por qué a ESTA conversación no se le puede mandar una plantilla (``''`` si sí). Las condiciones de la dueña:
        el cliente le escribió alguna vez al WhatsApp oficial, ya pasaron las 24 horas y no pidió que no le escribamos;
        y, para no insistirle, una sola plantilla hasta que conteste."""
        conversacion = conversacion.sudo()
        ahora = ahora or fields.Datetime.now()
        if conversacion.canal != CANAL_OFICIAL:
            return self.env._('Las plantillas solo salen por el WhatsApp oficial; este chat es de otro canal.')
        ultimo = conversacion.ultimo_mensaje_cliente
        if not ultimo:
            return self._motivo_del_primer_contacto(conversacion, ahora)
        if ahora - ultimo < timedelta(hours=HORAS_DE_LA_VENTANA):
            return self.env._('El cliente escribió hace menos de %s horas: se le puede escribir con texto normal.',
                              HORAS_DE_LA_VENTANA)
        partner = conversacion.partner_id
        if partner and partner.dcasa_no_contactar:
            return self.env._('%s pidió que no le escribamos.', partner.display_name)
        if conversacion._ya_compro():
            # La plantilla cuesta y el seguimiento es para quien quiso comprar y nunca compró (decisión de la dueña).
            return self.env._('%s ya es cliente (ya compró): no se le mandan plantillas, cuestan.',
                              partner.display_name)
        ya = self.env['dcasa.mensaje'].sudo().search_count([
            ('conversacion_id', '=', conversacion.id), ('plantilla_id', '!=', False), ('ts', '>=', ultimo),
            ('estado_envio', 'in', ('por_enviar', 'enviado'))], limit=1)
        if ya:
            return self.env._('Ya se le mandó una plantilla desde su último mensaje: no se le manda otra hasta que '
                              'conteste.')
        return ''

    @api.model
    def _tiene_cotizacion_o_carrito(self, partner):
        """¿El cliente tiene una cotización o un carrito abierto (sin confirmar, con monto)? Es lo que lo hace
        elegible para una plantilla aunque nunca le haya escrito al WhatsApp oficial: dejó su celular para comprar."""
        if not partner:
            return False
        return bool(self.env['sale.order'].sudo().search_count([
            ('partner_id', 'child_of', partner.commercial_partner_id.id), ('state', 'in', ('draft', 'sent')),
            ('amount_total', '>', 0)], limit=1))

    @api.model
    def _primer_contacto_por_dia(self):
        valor = self.env['ir.config_parameter'].sudo().get_param(PARAM_PRIMER_CONTACTO, str(PRIMER_CONTACTO_POR_DIA))
        try:
            return max(int(valor), 0)
        except (TypeError, ValueError):
            return PRIMER_CONTACTO_POR_DIA

    @api.model
    def _motivo_del_primer_contacto(self, conversacion, ahora):
        """Para quien NUNCA le escribió al oficial: solo si tiene cotización o carrito, una sola plantilla hasta que
        conteste, y no más de ``PRIMER_CONTACTO_POR_DIA`` de estas al día (día de Panamá)."""
        partner = conversacion.partner_id
        if not self._tiene_cotizacion_o_carrito(partner):
            return self.env._('Este cliente nunca le escribió al WhatsApp oficial ni tiene una cotización o un carrito '
                              'abierto: no se le manda plantilla.')
        if partner.dcasa_no_contactar:
            return self.env._('%s pidió que no le escribamos.', partner.display_name)
        if conversacion._ya_compro():
            return self.env._('%s ya es cliente (ya compró): no se le mandan plantillas, cuestan.',
                              partner.display_name)
        Mensaje = self.env['dcasa.mensaje'].sudo()
        if conversacion.id and Mensaje.search_count([
                ('conversacion_id', '=', conversacion.id), ('plantilla_id', '!=', False),
                ('estado_envio', 'in', ('por_enviar', 'enviado'))], limit=1):
            return self.env._('Ya se le mandó una plantilla: no se le manda otra hasta que conteste.')
        tope = self._primer_contacto_por_dia()
        horario = self.env['dcasa.juan.ajustes'].obtener().horario()
        hoy = H.a_local(ahora, horario).date()
        desde = ahora - timedelta(hours=36)
        enviados = Mensaje.search([
            ('plantilla_id', '!=', False), ('ts', '>=', desde), ('estado_envio', 'in', ('por_enviar', 'enviado')),
            ('conversacion_id.canal', '=', CANAL_OFICIAL), ('conversacion_id.ultimo_mensaje_cliente', '=', False)])
        de_hoy = enviados.filtered(lambda m: H.a_local(m.ts, horario).date() == hoy)
        if len(de_hoy) >= tope:
            return self.env._('Hoy ya salieron %s plantillas a clientes que nunca le habían escrito al oficial (el '
                              'tope del día, para cuidar el número). Mañana se puede.', tope)
        return ''

    @api.model
    def _conversacion_oficial_para(self, partner, crear=False):
        """La conversación del WhatsApp oficial del cliente (la más reciente); con ``crear``, la abre con SU ficha si
        no tiene, para mandarle la primera plantilla (queda como «la empezamos nosotros»)."""
        Conversacion = self.env['dcasa.conversacion'].sudo()
        conv = Conversacion.search([('partner_id', '=', partner.id), ('canal', '=', CANAL_OFICIAL)],
                                   order='ultimo_mensaje_cliente desc nulls last, id desc', limit=1)
        if conv or not crear:
            return conv
        celular = Conversacion._dcasa_celular_de(partner)
        if not celular:
            raise UserError(self.env._('%s no tiene un celular válido en su ficha.', partner.display_name))
        Conversacion._bloquear(CANAL_OFICIAL, celular)
        conv = Conversacion.search([('canal', '=', CANAL_OFICIAL), ('id_externo', '=', celular)], limit=1)
        if conv:
            return conv
        return Conversacion.with_context(mail_create_nolog=True, mail_create_nosubscribe=True).create({
            'canal': CANAL_OFICIAL, 'id_externo': celular, 'partner_id': partner.id, 'estado': 'bot',
            'dcasa_iniciada_por': 'equipo'})

    @api.model
    def _dominio_de_elegibles(self, ahora=None):
        """Para BUSCAR conversaciones elegibles (sin el «ya se le mandó una», que se mira una por una)."""
        ahora = ahora or fields.Datetime.now()
        return [('canal', '=', CANAL_OFICIAL), ('ultimo_mensaje_cliente', '!=', False),
                ('ultimo_mensaje_cliente', '<=', ahora - timedelta(hours=HORAS_DE_LA_VENTANA)),
                '|', ('partner_id', '=', False), ('partner_id.dcasa_no_contactar', '=', False)]

    @api.model
    def _conversaciones_elegibles(self, ahora=None, limite=200):
        """Las conversaciones del WhatsApp oficial a las que hoy se les puede mandar una plantilla."""
        ahora = ahora or fields.Datetime.now()
        candidatas = self.env['dcasa.conversacion'].sudo().search(
            self._dominio_de_elegibles(ahora), order='ultimo_mensaje_cliente desc', limit=limite)
        return candidatas.filtered(lambda conv: not self._motivo_de_la_conversacion(conv, ahora))

    # ------------------------------------------------------------------
    # Enviar
    # ------------------------------------------------------------------

    def _enviar_a(self, conversacion, datos, usuario=None, ahora=None):
        """Manda esta plantilla a la conversación y devuelve el mensaje. Todos los frenos de aquí (apagada, no
        aprobada, quién puede recibirla, tope de dinero, valores de las variables) fallan con un ``UserError`` en
        palabras sencillas ANTES de crear nada. ``datos``: ``{'nombre', 'producto', 'firma'}``; sin ``firma`` firma el
        nombre de pila de ``usuario``.

        El mensaje es un ``dcasa.mensaje`` de siempre («por enviar», con la plantilla y sus variables): sale por el
        mismo camino que cualquier otro (reintentos con la misma llave, «no se sabe si salió», palomitas, aviso de
        los problemas de la cuenta de Meta). A diferencia de lo que escribe una vendedora, NO toma la conversación ni
        calla a Juan: cuando el cliente contesta, Juan responde."""
        self.ensure_one()
        usuario = usuario or self.env.user
        ahora = ahora or fields.Datetime.now()
        ajustes = self.env['dcasa.juan.ajustes'].obtener()
        conversacion = conversacion.sudo()
        motivo = ajustes._plantillas_motivo_general() or self._motivo_de_la_plantilla()
        if motivo:
            raise UserError(motivo)
        # El candado va ANTES de contar el gasto: dos envíos a la vez no se pasan del tope juntos (el candado se suelta
        # al confirmar, y ``_enviar`` confirma antes de hablar con el Worker).
        self.env.cr.execute('SELECT pg_advisory_xact_lock(%s, %s)', (LLAVE_TOPE, 1))
        motivo = (self._motivo_de_la_conversacion(conversacion, ahora)
                  or ajustes._plantillas_motivo_del_tope(ahora))
        if motivo:
            raise UserError(motivo)
        datos = dict(datos or {})
        if self.exige_stock_publicado:
            datos['producto'] = self._producto_con_stock(datos.get('producto_id'))
        if not limpiar_valor(datos.get('firma')):
            datos['firma'] = nombre_de_pila(usuario.name)
        if not limpiar_valor(datos.get('nombre')):
            datos['nombre'] = nombre_de_pila(conversacion.partner_id.name) if conversacion.partner_id else ''
        valores, texto = self._valores_para(datos)
        Mensaje = self.env['dcasa.mensaje'].sudo()
        mensaje, _creado = Mensaje._crear_si_no_existe({
            'conversacion_id': conversacion.id, 'id_mensaje': Mensaje._id_local(), 'direccion': 'saliente',
            'autor': 'vendedora', 'texto': texto, 'ts': ahora, 'origen': 'odoo', 'usuario_id': usuario.id,
            'estado_envio': 'por_enviar', 'plantilla_id': self.id, 'plantilla_variables': valores})
        conversacion.write({'ultima_actividad': ahora, 'ultimo_mensaje_texto': texto[:140],
                            'ultimo_mensaje_autor': 'vendedora'})
        conversacion._aviso(self.env._('Se le mandó la plantilla «%(plantilla)s» por el WhatsApp oficial (%(quien)s).',
                                       plantilla=self.name, quien=usuario.name))
        mensaje._publicar_en_chatter()
        conversacion._notificar_panel('mensaje', mensaje)
        mensaje._enviar()
        if mensaje.exists():
            ajustes._plantillas_avisar_si_llego_al_tope(ahora)
        return mensaje

    def _producto_con_stock(self, producto_id):
        """El nombre del producto (``product.template``) para una plantilla que exige stock y publicado, o un
        ``UserError`` en palabras sencillas: tiene que venir, estar publicado en la web, a la venta y con existencias
        libres (la misma cuenta que ``dcasa_zona_ataque/models/cotizacion_stock.py``: en existencia menos lo
        reservado, nunca negativo, sumando sus variantes). El nombre sale como lo ve el cliente («Cama Roma Queen»,
        no «CAMA ROMA QUEEN»)."""
        self.ensure_one()
        producto = self.env['product.template']
        if producto_id and isinstance(producto_id, int) and not isinstance(producto_id, bool):
            producto = producto.sudo().browse(producto_id).exists()
        if not producto:
            raise UserError(self.env._(
                'La plantilla «%s» dice que el producto está disponible: escoge el producto (de la tienda) para '
                'comprobar que hay.', self.name))
        if not producto.sale_ok or not producto.active:
            raise UserError(self.env._('«%s» no está a la venta: esta plantilla no sale con él.', producto.name))
        if not producto.is_published:
            raise UserError(self.env._(
                '«%s» no está publicado en la web: esta plantilla no sale con él.', producto.name))
        libres = (sum(max(v.free_qty, 0.0) for v in producto.product_variant_ids)
                  if producto.is_storable else 0)
        if libres <= 0:
            raise UserError(self.env._(
                'No hay existencias libres de «%s»: esta plantilla dice que sí lo tenemos, así que no sale.',
                producto.name))
        return producto._dcasa_nombre_cliente()

    def _motivo_de_la_plantilla(self):
        """Por qué ESTA plantilla no sale (``''`` si sí): solo una aprobada y activa."""
        self.ensure_one()
        if not self.active:
            return self.env._('La plantilla «%s» está archivada.', self.name)
        if self.estado != 'aprobada':
            return self.env._(
                'La plantilla «%(plantilla)s» no sale: está «%(estado)s» (solo salen las aprobadas por Meta).',
                plantilla=self.name, estado=dict(ESTADOS)[self.estado])
        return ''

    # ------------------------------------------------------------------
    # La medición
    # ------------------------------------------------------------------

    @api.model
    def _medir(self, plantillas, desde=None, hasta=None):
        """``{plantilla_id: {'enviadas', 'respondieron', 'ventas', 'monto'}}`` de lo enviado en ``[desde, hasta)`` (UTC;
        sin fechas, todo). Se calcula del libro de mensajes y de las facturas: nada se guarda.

        * **enviadas**: los mensajes de esa plantilla que salieron (``enviado``) y que Meta no dijo que no llegaron.
        * **respondieron**: el cliente le escribió a ese chat hasta 24 horas después de la plantilla.
        * **ventas**: facturas de cliente PAGADAS por completo (con un cobro de verdad) cuyo día de cobro cae hasta
        30 días
          después (días de Panamá) de la plantilla; si hay varias plantillas posibles, la venta es de la más reciente
          antes del cobro. Es atribución, no causalidad: igual que la de la Zona."""
        resultado = {p.id: {'enviadas': 0, 'respondieron': 0, 'ventas': 0, 'monto': 0.0} for p in plantillas}
        if not plantillas:
            return resultado
        Mensaje = self.env['dcasa.mensaje'].sudo()
        dominio = [('plantilla_id', 'in', plantillas.ids), ('estado_envio', '=', 'enviado'),
                   ('estado_canal', '!=', 'fallido')]
        if desde:
            dominio.append(('ts', '>=', desde))
        if hasta:
            dominio.append(('ts', '<', hasta))
        enviados = Mensaje.search_fetch(dominio, ['plantilla_id', 'conversacion_id', 'partner_id', 'ts'])
        if not enviados:
            return resultado
        for mensaje in enviados:
            resultado[mensaje.plantilla_id.id]['enviadas'] += 1
        self._medir_respuestas(enviados, resultado)
        self._medir_ventas(enviados, resultado)
        return resultado

    @api.model
    def _medir_respuestas(self, enviados, resultado):
        espera = timedelta(hours=HORAS_PARA_RESPONDER)
        mensajes_del_cliente = self.env['dcasa.mensaje'].sudo().search_fetch([
            ('conversacion_id', 'in', enviados.conversacion_id.ids), ('direccion', '=', 'entrante'),
            ('autor', '=', 'cliente'), ('tipo', '=', 'mensaje'), ('ts', '>', min(enviados.mapped('ts')))],
            ['conversacion_id', 'ts'])
        por_chat = {}
        for mensaje in mensajes_del_cliente:
            por_chat.setdefault(mensaje.conversacion_id.id, []).append(mensaje.ts)
        for mensaje in enviados:
            if any(mensaje.ts < ts <= mensaje.ts + espera for ts in por_chat.get(mensaje.conversacion_id.id, ())):
                resultado[mensaje.plantilla_id.id]['respondieron'] += 1

    @api.model
    def _medir_ventas(self, enviados, resultado):
        # Los clientes de esas conversaciones (la ficha comercial: una empresa con varios contactos es un cliente).
        por_cliente = {}
        for mensaje in enviados:
            cliente = mensaje.partner_id.commercial_partner_id
            if cliente:
                por_cliente.setdefault(cliente.id, []).append(mensaje)
        if not por_cliente:
            return
        Move = self.env['account.move'].sudo()   # solo facturas de cliente (out_invoice): ver el dominio de abajo
        dominio = [('move_type', '=', 'out_invoice'), ('state', '=', 'posted'),
                   ('payment_state', 'in', ('paid', 'in_payment')), ('commercial_partner_id', 'in', list(por_cliente))]
        if 'dcasa_historica' in Move._fields:
            # Las cargadas del sistema anterior no son ventas del piloto.
            dominio.append(('dcasa_historica', '=', False))
        facturas = Move.search(dominio)
        dias_de_cobro, _notas = Move._dcasa_dias_de_cobro_de(facturas)
        horario = self.env['dcasa.juan.ajustes'].obtener().horario()
        for factura in facturas:
            dia_de_cobro = dias_de_cobro.get(factura.id)
            # Las devoluciones se restan siempre (regla de la Zona): lo devuelto por notas de crédito publicadas de
            # la factura.
            devuelto = sum(abs(nota.amount_untaxed_signed) for nota in factura.reversal_move_ids
                           if nota.state == 'posted' and nota.move_type == 'out_refund')
            neto = max(0.0, factura.amount_untaxed_signed - devuelto)
            if not dia_de_cobro or neto <= 0:
                continue
            candidatas = []
            for mensaje in por_cliente.get(factura.commercial_partner_id.id, ()):
                dia = H.a_local(mensaje.ts, horario).date()
                if dia <= dia_de_cobro <= dia + timedelta(days=DIAS_PARA_COMPRAR):
                    candidatas.append(mensaje)
            if candidatas:
                elegida = max(candidatas, key=lambda m: (m.ts, m.id))
                resultado[elegida.plantilla_id.id]['ventas'] += 1
                resultado[elegida.plantilla_id.id]['monto'] += neto

    @api.depends('name', 'estado')
    def _compute_medicion(self):
        existentes = self.filtered('id')
        todo = del_mes = {}
        try:
            with self.env.cr.savepoint():
                ajustes = self.env['dcasa.juan.ajustes'].obtener()
                inicio, fin, _mes = ajustes._plantillas_el_mes()
                todo = self._medir(existentes) if existentes else {}
                del_mes = self._medir(existentes, inicio, fin) if existentes else {}
        except Exception:   # noqa: BLE001 — abrir la lista de plantillas nunca depende de la medición
            _logger.exception('Juan: no se pudo medir las plantillas.')
            todo = del_mes = {}
        for plantilla in self:
            a, b = todo.get(plantilla.id), del_mes.get(plantilla.id)
            plantilla.enviadas_total, plantilla.respondieron_total, plantilla.ventas_total = (
                (a['enviadas'], a['respondieron'], a['ventas']) if a else (0, 0, 0))
            plantilla.enviadas_mes, plantilla.respondieron_mes, plantilla.ventas_mes = (
                (b['enviadas'], b['respondieron'], b['ventas']) if b else (0, 0, 0))
