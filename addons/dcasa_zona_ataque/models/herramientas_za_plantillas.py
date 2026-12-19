"""Dos herramientas MCP para el agente de ventas de la Zona: las plantillas del WhatsApp oficial (piloto de la API
oficial de Meta, 2026-12-11, docs/JUAN_CANALES.md › «Plantillas»).

* ``plantillas_oficiales`` (lectura): qué plantillas están aprobadas, qué lleva cada variable, si el piloto está
  encendido y cuánto queda del tope del mes. Nada de clientes.
* ``enviar_plantilla_oficial`` (construcción): le manda una plantilla aprobada a UN cliente de la cola que ya le
  escribió al WhatsApp oficial y lleva más de 24 horas sin escribir. Es la única forma de escribirle por ahí fuera
  de la ventana de Meta, y Meta la cobra.

Decisiones de la dueña (2026-12-11): solo para quienes ya escribieron al WhatsApp oficial y pasaron 24 horas; tope
de dinero al mes; apagado de fábrica. TODO el criterio vive en ``dcasa_conversaciones`` (``dcasa.plantilla.meta``);
aquí solo están los frenos de la Zona, los mismos de cualquier envío: el botón rojo, el caso abierto, «No
contactar», el candado de turno y «ya compró» (no se le hace seguimiento a quien ya es cliente: cuesta). Un envío
por plantilla cuenta como mensaje de la Zona para la atribución de 30 días (``atribucion.py``), igual que un texto
por el QR.

Todo lo nuevo es privado (``_h_*``, ``_za_*``): nada nuevo por RPC."""
import re

from odoo import api, models
from odoo.addons.dcasa_brian.models.registro import herramienta
from odoo.addons.dcasa_conversaciones.models import plantilla_meta as PM
from odoo.addons.dcasa_conversaciones.models.mensaje import CLAVE_SISTEMA
from odoo.addons.dcasa_sofia.models import reglas as RS
from odoo.exceptions import UserError

from .herramientas_za import CAMPO_IA, GRUPOS_ZONA, PARAM_CASO

HERRAMIENTAS_DE_PLANTILLAS = frozenset({'plantillas_oficiales', 'enviar_plantilla_oficial'})
# Lo que se pone solo en una variable que el agente no manda.
SI_NO_LA_PONES = {'firma': 'tu nombre de pila', 'nombre': 'el nombre de su ficha'}
# Lo que sí parece un precio en «lo que le interesó»: un símbolo de moneda, la moneda dicha, centavos, miles con
# separador, la palabra «precio» o un número después de «a», «en» o «por» («sofá en 450»).
_PARECE_PRECIO = re.compile(
    r'\$|\bb/\.|\busd\b|d[oó]lar|balboa|\d+[.,]\d{2}\b|\b\d{1,3}(?:[.,]\d{3})+\b|\bprecio|\bcuesta|\bvale\b'
    r'|\b(?:a|en|por)\s+\d', re.IGNORECASE)
_NUMERO_SUELTO = re.compile(r'\b\d{3,}\b')


def interes_de_la_plantilla(producto):
    """Lo que le interesó, listo para la plantilla, o vacío si no se puede decir tal cual. Como el de Sofía (corto, sin
    montos), pero un código de modelo suelto («Cama 6220», «King 6877») NO es un precio (2026-12-17): solo se rechaza
    lo que de verdad parece un precio (``_PARECE_PRECIO``)."""
    texto = ' '.join(str(producto or '').split()).rstrip(' .,;:')
    if not texto or _PARECE_PRECIO.search(texto):
        return ''
    # Los números sueltos que quedan son códigos de modelo: se tapan para que la regla de Sofía no los tome por montos.
    return texto if RS.interes_seguro(_NUMERO_SUELTO.sub('N', texto)) else ''


class BrianHerramientasZonaPlantillas(models.AbstractModel):
    _inherit = 'brian.herramientas'

    @api.private
    @api.model
    def _za_herramientas(self):
        """Los nombres de la Zona más los de las plantillas (los que ve el agente de la Zona y corren «como agente»)."""
        return super()._za_herramientas() | HERRAMIENTAS_DE_PLANTILLAS

    # ------------------------------------------------------------------
    # Lectura: qué hay y cuánto queda
    # ------------------------------------------------------------------

    @herramienta(
        nombre='plantillas_oficiales',
        descripcion='Las plantillas del WhatsApp oficial (Meta) que se pueden mandar: nombre, para qué sirve, texto, '
                    'qué lleva cada variable y cuáles pones tú; si el piloto está encendido y cuántas caben todavía '
                    'este mes (el gasto es un ESTIMADO, no un dato de Meta). Solo sirven para quien ya le escribió al '
                    'WhatsApp oficial y lleva más de 24 horas sin escribir: se mandan con enviar_plantilla_oficial.',
        nivel='lectura', categoria='ventas', grupos=GRUPOS_ZONA, agentes=True,
        ejemplos=['¿qué plantillas oficiales tengo? → sin argumentos'],
    )
    def _h_plantillas_oficiales(self):
        ajustes = self.env['dcasa.juan.ajustes'].obtener()
        motivo = ajustes._plantillas_motivo_general()
        plantillas = self.env['dcasa.plantilla.meta'].sudo().search([('estado', '=', 'aprobada')])
        precio = ajustes.plantillas_precio_usd
        tope = ajustes.plantillas_tope_mensual_usd
        enviadas = ajustes._plantillas_enviadas_del_mes()
        quedan = max(0, int((tope + 1e-9) // precio) - enviadas) if precio > 0 else None
        datos = {
            'encendidas': not motivo,
            'por_que_no': motivo or None,
            'plantillas': [{
                'nombre': p.name, 'para_que_sirve': p.descripcion or None,
                'exige_stock_publicado': p.exige_stock_publicado,
                'categoria': dict(PM.CATEGORIAS)[p.categoria],
                'texto': p.texto, 'variables': [
                    {'hueco': f'{{{{{n}}}}}', 'clave': clave, 'la_pones_tu': clave == 'producto',
                     'si_no_la_pones': SI_NO_LA_PONES.get(clave)}
                    for n, clave in enumerate(PM.claves_de_variables(p.variables), 1)],
            } for p in plantillas] if not motivo else [],
            'este_mes': {
                'enviadas': enviadas, 'gasto_estimado_usd': round(enviadas * precio, 2), 'tope_usd': tope,
                'quedan_aprox': quedan,
                'nota': 'El precio por plantilla es un estimado (Ajustes de Juan), no un dato de Meta.'},
            'quien_puede_recibirla': 'Quien ya le escribió al WhatsApp oficial y lleva más de 24 horas sin escribir, o '
                                     'quien nunca le escribió pero tiene una cotización o un carrito abierto (máximo '
                                     '30 de estos al día). Nunca a quien pidió que no le escribamos, ya compró o tiene '
                                     'otra plantilla sin contestar.',
            'el_precio_no_va_en_la_plantilla': 'Si contesta, Juan le da el precio en su respuesta.',
        }
        if not motivo and not plantillas:
            datos['por_que_no'] = 'Todavía no hay ninguna plantilla aprobada por Meta.'
        return datos

    # ------------------------------------------------------------------
    # Escribir: una plantilla a un cliente de la cola
    # ------------------------------------------------------------------

    @api.private
    @api.model
    def _za_enviar_plantilla(self, caso_id, nombre_de_la_plantilla, producto, nombre=None, producto_id=None,
                             por_ia=True):
        """Los frenos de la Zona y, si todos pasan, el envío (``dcasa.plantilla.meta._enviar_a``). Devuelve lo mínimo
        que necesita el agente. ``producto_id``: el ``product.template`` de lo que le interesó (obligatorio si la
        plantilla exige stock y publicado; sin ``producto`` en palabras, va su nombre). ``por_ia``: ``False`` cuando la
        manda una persona desde la pantalla de la Zona (``za_enviar_plantilla``): el mensaje no se marca como de una
        IA."""
        usuario = self.env.user
        if producto_id is not None and (isinstance(producto_id, bool) or not isinstance(producto_id, int)
                                        or producto_id < 1):
            raise UserError(self.env._('«producto_id» tiene que ser el número de un producto.'))
        producto_de_tienda = (self.env['product.template'].sudo().browse(producto_id).exists() if producto_id
                              else self.env['product.template'])
        if producto_id and not producto_de_tienda:
            raise UserError(self.env._('Ese producto ya no existe.'))
        # El nombre del catálogo va como lo ve el cliente («Cama Roma Queen», no en MAYÚSCULAS).
        if producto_de_tienda and (not (producto or '').strip()
                                   or ' '.join(str(producto).split()).upper() == producto_de_tienda.name.upper()):
            producto = producto_de_tienda._dcasa_nombre_cliente()
        caso = self._za_caso_para_herramienta(caso_id, abierto=True)
        caso = self.env['dcasa.za.caso']._za_caso_para(caso.id, bloquear=True).with_user(usuario).sudo()
        # Lo que PROHÍBE escribirle (el botón rojo, el caso cerrado, «No contactar», alguien del equipo), antes que lo
        # demás.
        freno = caso._motivo_de_freno(con_qr=False)
        if freno:
            raise UserError(freno)
        caso._za_exigir_turno(usuario)
        if caso._ya_compro():
            raise UserError(self.env._(
                '%s ya es cliente (ya compró): la Zona no le hace seguimiento, ni con plantilla. Atiéndelo por ventas.',
                caso.partner_id.display_name))
        chat = caso.conversacion_oficial_id.sudo()
        Plantillas = self.env['dcasa.plantilla.meta'].sudo()
        if not chat and Plantillas._tiene_cotizacion_o_carrito(caso.partner_id):
            # Decisión del dueño (2026-12-18): quien dejó su celular en una cotización o un carrito también recibe la
            # plantilla aunque nunca le escribiera al oficial (con el tope del día de ``plantilla_meta``).
            chat = Plantillas._conversacion_oficial_para(caso.partner_id, crear=True)
            caso.write({'conversacion_oficial_id': chat.id})
        if not chat:
            raise UserError(self.env._(
                'Este cliente no venía por el WhatsApp oficial ni tiene una cotización o un carrito abierto: no se le '
                'manda plantilla. Escríbele por el WhatsApp de seguimiento (escribir_al_cliente).'))
        plantilla = self.env['dcasa.plantilla.meta'].sudo().search(
            [('name', '=', (nombre_de_la_plantilla or '').strip())], order='estado', limit=1)
        if not plantilla:
            raise UserError(self.env._('No existe la plantilla «%s». Mira cuáles hay con plantillas_oficiales.',
                                       nombre_de_la_plantilla))
        # Lo que le interesó va en la plantilla tal cual: corto y sin montos (el precio va en la respuesta de Juan).
        interes = interes_de_la_plantilla(producto)
        # Si el filtro de Sofía tuvo que quitarle algo (un monto), no se manda recortado: se pide de nuevo.
        if not interes or interes != ' '.join(str(producto).split()).rstrip(' .,;:'):
            raise UserError(self.env._(
                'Dime qué le interesó en pocas palabras y sin precios (por ejemplo «Cama King Roma»): va dentro de la '
                'plantilla tal cual.'))
        mensaje = plantilla._enviar_a(
            chat, {'producto': interes, 'nombre': nombre, 'producto_id': producto_de_tienda.id or None},
            usuario=usuario)
        chat_con_ia = self.env['dcasa.conversacion'].sudo().browse(chat.id)
        if mensaje.exists() and por_ia:
            mensaje.sudo().with_context(**{CLAVE_SISTEMA: True}).write({CAMPO_IA: True})
        self.env['dcasa.za.evento']._anotar(
            caso, 'mensaje', chat_con_ia._za_canal_de(usuario),
            self.env._('Le mandó la plantilla «%s» por el WhatsApp oficial.', plantilla.name), usuario,
            datos={'plantilla': plantilla.name, 'mensaje_id': mensaje.id},
            brian_accion=self._za_accion_de_brian())
        enviada = mensaje.estado_envio == 'enviado'
        persona = self.env['res.users']
        if mensaje.estado_envio in ('enviado', 'por_enviar'):
            # La Zona YA le escribió: el caso sale de «Nuevo» (la cola no se lo vuelve a poner arriba al agente) y
            # cuenta como contactado en los resultados.
            caso._subir_a('contactado', canal=chat_con_ia._za_canal_de(usuario), usuario=usuario)
            persona = chat_con_ia._za_callar_a_juan_tras_la_plantilla(caso)
        return {
            'caso_id': caso.id, 'canal': 'whatsapp_cloud', 'plantilla': plantilla.name, 'mensaje_id': mensaje.id,
            'enviado': enviada, 'estado': mensaje.estado_envio, 'texto_enviado': mensaje.texto,
            'escrito_por': usuario.name, 'nota': self._za_nota_de_la_plantilla(mensaje, persona),
        }

    @api.private
    @api.model
    def _za_nota_de_la_plantilla(self, mensaje, persona):
        """Lo que se le dice a quien mandó la plantilla: si salió, quién atiende la respuesta."""
        if mensaje.estado_envio == 'por_enviar':
            return ('Todavía no salió (el Worker no respondió): queda por enviar y se reintenta solo. No la mandes '
                    'otra vez.')
        if mensaje.estado_envio == 'fallido':
            return f'No salió: {mensaje.error_envio or "Meta no la dejó pasar"}. No se cobra.'
        if persona:
            return (f'Salió por el WhatsApp oficial. Si contesta, lo atiende {persona.name} desde la Zona (Juan no '
                    'contesta: el seguimiento es de persona a persona; puede devolvérselo a Juan con '
                    'devolver_al_asistente). No le mandes otra plantilla hasta que conteste.')
        return ('Salió por el WhatsApp oficial. Si contesta, Juan le responde (con el precio, si lo pide); no le '
                'mandes otra plantilla hasta que conteste.')

    @herramienta(
        nombre='enviar_plantilla_oficial',
        descripcion='Le manda una PLANTILLA aprobada por Meta, por el WhatsApp OFICIAL, a un cliente de la cola que ya '
                    'le escribió ahí y lleva más de 24 horas sin escribir. Es la única forma de escribirle por el '
                    'oficial fuera de esas 24 horas, y Meta la cobra (hay un tope al mes). Firma con tu nombre de '
                    'pila. El precio NO va: si contesta, Juan responde. Una plantilla a la vez hasta que conteste. '
                    'Frenos: botón '
                    'rojo, caso cerrado, «No contactar», turno de otra persona, «ya compró», el piloto apagado o sin '
                    'tope (del día o del mes) y, si la plantilla exige stock, un producto_id publicado y con '
                    'existencias. Mira antes plantillas_oficiales.',
        parametros={
            'caso_id': PARAM_CASO,
            'plantilla': {'type': 'string', 'description': 'El nombre de una plantilla aprobada (el «nombre» de '
                                                           'plantillas_oficiales).'},
            'producto': {'type': 'string', 'description': 'Lo que le interesó, corto y sin precios (por ejemplo «Cama '
                                                          'King Roma»): va dentro de la plantilla tal cual.'},
            'nombre': {'type': 'string', 'description': 'Opcional: cómo se llama (su nombre de pila). Sin él, el de su '
                                                        'ficha.'},
            'producto_id': {'type': 'integer', 'description': 'El id del producto de la tienda (plantilla_id de '
                                                              'buscar_productos_za). Obligatorio si la plantilla exige '
                                                              'stock: va su nombre.'},
        },
        requeridos=['caso_id', 'plantilla', 'producto'],
        nivel='construccion', categoria='ventas', grupos=GRUPOS_ZONA, agentes=True, segura_con_adjuntos=True,
        # El envío hace COMMIT por dentro (el Worker llama de vuelta a Odoo): no puede ir en un savepoint.
        confirma=True,
        ejemplos=['mándale la plantilla de seguimiento al caso 12 → caso_id=12, plantilla="seguimiento_interes", '
                  'producto="Cama King Roma"'],
    )
    def _h_enviar_plantilla_oficial(self, caso_id, plantilla, producto, nombre=None, producto_id=None):
        return self._za_enviar_plantilla(caso_id, plantilla, producto, nombre, producto_id=producto_id)


class BrianAgentesZonaPlantillas(models.AbstractModel):
    """Mandar una plantilla es escribirle a un cliente: cae bajo los mismos bloqueos de la Zona (``agentes_za.py``): el
    cliente tiene que tener un caso abierto."""
    _inherit = 'brian.agentes'

    @api.private
    @api.model
    def _za_herramientas_con_cliente(self):
        return super()._za_herramientas_con_cliente() | frozenset({'enviar_plantilla_oficial'})
