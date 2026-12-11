"""La campaña de correo que arma Camila y una persona aprueba (diseño en docs/CAMILA.md).

* **Estados**: borrador → aprobada (alguien tocó «Enviar»: se está subiendo a Resend) → enviada; o cancelada. Desde la
  etapa 2 (decisión de la dueña, 2026-11-06) puede haber **varias abiertas**, para grupos distintos (``publico``): el
  tope de 15 días es **por cliente** y lo lleva ``dcasa.camila.destinatario``.
* Nadie la escribe por RPC: el ACL es de solo lectura y la crean, editan y envían los métodos de ``dcasa.camila``, que
  exigen el grupo en el servidor antes de tocar nada.
* Cada línea guarda el producto con **el precio de la tienda en línea** del día en que se armó o se aprobó (nunca un
  precio escrito por la IA ni a mano).
* ``dcasa.camila.destinatario``: a qué correo (y ficha) le salió qué campaña y cuándo. Con eso el servidor no le manda a
  nadie más de un correo de campaña cada 15 días, aunque haya varias campañas.
* ``dcasa.camila.llegada``: los chats que llegaron con la marca de la campaña («DCN-0007») en el primer mensaje del
  cliente desde que salió.
* ``dcasa.camila.prueba``: cada «Enviarme una prueba» que salió (para el tope por persona; sin datos de clientes).
* **El correo libre y «tus puntos»** (pedido de la dueña, 2026-12-03; ``tipo``): la misma campaña, con el mismo
  permiso, el mismo tope y la misma aprobación, pero en vez de productos lleva UNA imagen, un título y un texto que
  escribe la persona (``libre.py``). El texto puede llevar datos de cada persona (``{nombre}``, ``{puntos}``…):
  ``dcasa.camila.dato`` anota a quién ya se le subieron los suyos a Resend para esa campaña.
"""
from odoo import fields, models

from . import reglas as R

ESTADOS = [
    ('borrador', 'Borrador'),
    ('aprobada', 'Aprobada (enviándose)'),
    ('enviada', 'Enviada'),
    ('cancelada', 'Cancelada'),
]
ABIERTAS = ('borrador', 'aprobada')
FUENTES = [('ia', 'Lo escribió la IA'), ('mixta', 'La IA y el texto fijo'), ('fija', 'Texto fijo'),
           ('persona', 'Lo editó una persona'),
           ('brian', 'Lo preparó Camila con Brian, con el texto que le dio una persona')]
# Qué lleva el correo: productos de la tienda (lo de siempre), o una imagen y un texto libres; «tus puntos» es un
# correo libre que además le dice a cada quien cuántos puntos tiene.
TIPOS = [('productos', 'Con productos'), ('libre', 'Correo libre'), ('puntos', 'Tus puntos')]
LIBRES = ('libre', 'puntos')


class CamilaCampana(models.Model):
    _name = 'dcasa.camila.campana'
    _description = 'Campaña de correo de Camila'
    _order = 'id desc'

    name = fields.Char('Campaña', readonly=True)
    estado = fields.Selection(ESTADOS, default='borrador', required=True, readonly=True, index=True)
    asunto = fields.Char(readonly=True)
    entrada = fields.Text(readonly=True)
    linea_ids = fields.One2many('dcasa.camila.linea', 'campana_id', 'Productos', readonly=True)
    fuente = fields.Selection(FUENTES, 'Quién escribió el texto', readonly=True)
    nota = fields.Char('Qué pasó al armarla', readonly=True)
    ia_pendiente = fields.Boolean(
        'La IA todavía tiene que escribir el texto', readonly=True, copy=False,
        help='El borrador nació al instante con el texto fijo y la pantalla le pide a la IA su texto (y, con una idea, '
             'los productos) sin hacer esperar el clic. Si la persona cambia algo antes, se apaga y la IA no lo pisa.')
    html = fields.Text('Vista previa (HTML)', readonly=True)
    huella = fields.Char(readonly=True,
                         help='Huella del HTML que vio quien aprueba: si cambia, se le vuelve a mostrar.')
    precios_del = fields.Datetime('Precios del', readonly=True)
    automatica = fields.Boolean('La armó Camila sola (cron)', readonly=True)
    armada_por = fields.Many2one('res.users', 'La armó', readonly=True, ondelete='set null')
    editada_por = fields.Many2one('res.users', 'La editó', readonly=True, ondelete='set null')
    aprobada_por = fields.Many2one('res.users', 'La aprobó', readonly=True, ondelete='set null')
    aprobada_en = fields.Datetime('Aprobada el', readonly=True)
    enviando_desde = fields.Datetime(readonly=True)
    enviada_en = fields.Datetime('Enviada el', readonly=True, index='btree_not_null')
    destinatarios = fields.Integer('Clientes a los que se envió', readonly=True)
    resend_broadcast_id = fields.Char('Campaña en Resend', readonly=True, copy=False)
    # Se confirma ANTES de llamar a «send»: desde ahí el registro del tope ya no se suelta (pudo salir aunque Resend
    # conteste un error o su estado tarde en cambiar).
    envio_intentado = fields.Datetime('Se mandó a Resend el', readonly=True, copy=False)
    error = fields.Char('Último error', readonly=True)
    prueba_a = fields.Char('Última prueba a', readonly=True)
    prueba_en = fields.Datetime('Última prueba el', readonly=True)
    cancelada_por = fields.Many2one('res.users', 'La descartó', readonly=True, ondelete='set null')
    # Resultados que da Resend (si los da: GET /broadcasts/{id}/recipients); las aperturas pueden no ser exactas.
    entregados = fields.Integer(readonly=True)
    abiertos = fields.Integer(readonly=True)
    clics = fields.Integer('Tocaron un enlace', readonly=True)
    bajas = fields.Integer('Se dieron de baja', readonly=True)
    resultados_en = fields.Datetime('Resultados de Resend al', readonly=True)
    llegada_ids = fields.One2many('dcasa.camila.llegada', 'campana_id', 'Chats que llegaron', readonly=True)
    destinatario_ids = fields.One2many('dcasa.camila.destinatario', 'campana_id', 'A quién le salió', readonly=True)
    marca = fields.Char(compute='_compute_marca', help='Lo que lleva el mensaje de WhatsApp para saber que vino del '
                                                         'correo.')
    # Etapa 2: a quién va, de dónde salió y la idea que guía a la IA.
    publico = fields.Char('A quién va', readonly=True, default='todos',
                          help='Los grupos elegidos (se suman), siempre cruzados con el permiso, la baja y el tope de '
                               '15 días por cliente.')
    tema = fields.Selection(R.TEMAS, 'De dónde salió', readonly=True, default='mezcla')
    idea = fields.Text('Idea de la campaña', readonly=True,
                       help='Lo que el equipo quiere decir: la IA escribe el asunto y la entrada con esto (no lleva '
                            'datos de clientes).')
    # Los botones y enlaces del correo (decisión de la dueña, 2026-11-06): WhatsApp, la tienda en línea o los dos (al
    # menos uno); los enlaces a la web llevan UTM con la marca de la campaña; las redes del sitio al pie, si se quiere.
    boton_whatsapp = fields.Boolean('Botón «Escríbenos por WhatsApp»', default=True, readonly=True)
    boton_web = fields.Boolean('Botón «Visita nuestra tienda en línea»', default=False, readonly=True)
    enlaces_productos = fields.Boolean('La foto y el nombre llevan a la página del producto', default=True,
                                       readonly=True)
    redes = fields.Boolean('Redes sociales al pie', default=False, readonly=True)
    # El correo libre y «tus puntos» (2026-12-03): una imagen, un título y el texto que escribe la persona. Nada de
    # esto lo escribe la IA. La imagen se guarda ya convertida a JPEG (como adjunto: en producción, en R2) y se sirve
    # por una dirección pública con su versión (``controllers/main.py``).
    tipo = fields.Selection(TIPOS, 'Qué lleva', default='productos', required=True, readonly=True, index=True)
    preencabezado = fields.Char('Lo que se lee junto al asunto', readonly=True)
    titulo = fields.Char('Título', readonly=True)
    texto = fields.Text('Texto', readonly=True)
    imagen = fields.Binary('Imagen', attachment=True, readonly=True, copy=False)
    imagen_version = fields.Char('Versión de la imagen', readonly=True, copy=False)
    imagen_ancho = fields.Integer(readonly=True, copy=False)
    imagen_alto = fields.Integer(readonly=True, copy=False)
    imagen_alt = fields.Char('Qué se ve en la imagen', readonly=True)
    boton_texto = fields.Char('Texto del botón con enlace', readonly=True)
    boton_url = fields.Char('A dónde lleva el botón', readonly=True,
                            help="Solo una página de la web de D'CASA. Vacío con «Escríbenos por WhatsApp» apagado: "
                                 'el correo va sin botón.')
    nombre_si_falta = fields.Char('Si no sabemos su nombre', readonly=True,
                                  help='Lo que va en lugar de {nombre} cuando la ficha no tiene un nombre que se pueda '
                                       'usar. Vacío: a esa persona no le llega.')
    dato_ids = fields.One2many('dcasa.camila.dato', 'campana_id', 'Datos subidos a Resend', readonly=True)

    def _compute_marca(self):
        for campana in self:
            campana.marca = R.marca(campana.id) if campana.id else ''


class CamilaLinea(models.Model):
    _name = 'dcasa.camila.linea'
    _description = 'Producto de una campaña de Camila'
    _order = 'secuencia, id'

    campana_id = fields.Many2one('dcasa.camila.campana', required=True, ondelete='cascade', index=True,
                                 readonly=True)
    secuencia = fields.Integer(readonly=True)
    producto_id = fields.Many2one('product.template', 'Producto', ondelete='set null', readonly=True, index=True)
    nombre = fields.Char(readonly=True)
    texto = fields.Char('Línea', readonly=True)
    grupo = fields.Selection(R.GRUPOS, readonly=True)
    precio = fields.Float('Precio de la tienda', readonly=True, digits='Product Price')
    precio_texto = fields.Char('Precio como se ve', readonly=True)
    mas_itbms = fields.Boolean('+ ITBMS', readonly=True)
    imagen = fields.Char('Foto (URL pública)', readonly=True)


class CamilaLlegada(models.Model):
    _name = 'dcasa.camila.llegada'
    _description = 'Chat que llegó por una campaña de Camila'
    _order = 'ts desc, id desc'

    campana_id = fields.Many2one('dcasa.camila.campana', required=True, ondelete='cascade', index=True,
                                 readonly=True)
    conversacion_id = fields.Many2one('dcasa.conversacion', ondelete='cascade', readonly=True, index=True)
    partner_id = fields.Many2one('res.partner', 'Cliente', ondelete='set null', readonly=True, index=True)
    mensaje_id = fields.Many2one('dcasa.mensaje', ondelete='set null', readonly=True)
    ts = fields.Datetime('Llegó el', readonly=True)

    _una_por_chat = models.Constraint('UNIQUE(campana_id, conversacion_id)',
                                      'Ese chat ya está contado en esa campaña.')


class CamilaDestinatario(models.Model):
    """A qué correo le salió qué campaña y cuándo: el registro del tope de 15 días POR CLIENTE (decisión de la dueña,
    2026-11-06). Lo escribe el envío antes de mandar (y lo borra si Resend no llegó a mandarlo). Vive solo en Odoo."""
    _name = 'dcasa.camila.destinatario'
    _description = 'A quién le salió una campaña de Camila'
    _order = 'enviada_en desc, id desc'

    campana_id = fields.Many2one('dcasa.camila.campana', required=True, ondelete='cascade', index=True,
                                 readonly=True)
    correo = fields.Char(required=True, index=True, readonly=True)
    partner_id = fields.Many2one('res.partner', 'Cliente', ondelete='set null', readonly=True, index=True)
    enviada_en = fields.Datetime('Le salió el', required=True, index=True, readonly=True)

    _uno_por_campana = models.Constraint('UNIQUE(campana_id, correo)', 'Ese correo ya está en esa campaña.')


class CamilaPrueba(models.Model):
    """Las pruebas que salieron (salen por el mismo cupo que los correos de las facturas): una cada 2 minutos por
    persona y pocas en 24 horas (``envio.py``). Solo las escribe el sistema."""
    _name = 'dcasa.camila.prueba'
    _description = 'Prueba de una campaña de Camila (para el tope)'
    _order = 'enviada_en desc, id desc'

    usuario_id = fields.Many2one('res.users', required=True, ondelete='cascade', index=True, readonly=True)
    campana_id = fields.Many2one('dcasa.camila.campana', ondelete='set null', readonly=True)
    enviada_en = fields.Datetime(required=True, default=fields.Datetime.now, index=True, readonly=True)


class CamilaDato(models.Model):
    """A qué correo ya se le subieron a Resend sus datos (su nombre de pila, sus puntos) para ESTA campaña, con la
    huella de lo que se subió. Si sus puntos cambian antes de enviar, la huella ya no coincide y se suben otra vez: el
    correo sale con lo que dice el libro de Socios al momento de enviar. Aquí no se guarda ningún dato de la persona
    (solo la huella); lo escribe el envío."""
    _name = 'dcasa.camila.dato'
    _description = 'Datos de una persona subidos a Resend para una campaña de Camila'
    _order = 'id'

    campana_id = fields.Many2one('dcasa.camila.campana', required=True, ondelete='cascade', index=True,
                                 readonly=True)
    correo = fields.Char(required=True, index=True, readonly=True)
    huella = fields.Char(required=True, readonly=True)
    subido_en = fields.Datetime('Se subió el', required=True, readonly=True)

    _uno_por_campana = models.Constraint('UNIQUE(campana_id, correo)', 'Ese correo ya está en esa campaña.')
