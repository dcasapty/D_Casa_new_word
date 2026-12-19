"""El botón «Plantilla» de la pantalla de la Zona (2026-12-14, docs/JUAN_CANALES.md › «Plantillas»): la persona de la
Zona le manda a un cliente una plantilla aprobada del WhatsApp oficial, sin pasar por un agente de IA.

* ``za_tarjeta`` suma ``plantilla_oficial``: ``True`` solo si el caso está abierto, tiene conversación del WhatsApp
  oficial, el cliente escribió alguna vez, pasaron más de 24 horas y el piloto está encendido con al menos una
  plantilla Aprobada. Es lo que decide si la pantalla muestra el botón (solo informa: los frenos son del envío).
* ``za_plantillas(caso_id)`` (lectura): las plantillas aprobadas con su texto y qué lleva cada variable, la firma y el
  nombre que van a salir, los productos del caso (de su apartado o su cotización) y, si ya se sabe, por qué no se le
  puede mandar ahora.
* ``za_enviar_plantilla(caso_id, plantilla, producto=None, producto_id=None)``: la manda con los MISMOS frenos que la
  herramienta MCP ``enviar_plantilla_oficial`` (reutiliza ``_za_enviar_plantilla``: botón rojo, caso cerrado, «No
  contactar», candado de turno, «ya compró», el piloto, los topes del día y del mes, y el stock si la plantilla lo
  exige) y queda en el libro de la Zona. No se marca como de una IA: la escribió la persona.

Los permisos se exigen en el servidor (``_za_quien``): la persona de la Zona y Gerencia; un agente de IA solo escribe
por el MCP."""
import logging

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import plantilla_meta as PM
from odoo.addons.dcasa_conversaciones.models import seguimiento_qr as Q
from odoo.exceptions import UserError

from . import reglas as R

_logger = logging.getLogger(__name__)

MAX_PRODUCTOS_DEL_CASO = 8


class ZaCasoApiPlantillas(models.Model):
    _inherit = 'dcasa.za.caso'

    @api.private
    def _za_boton_plantilla(self, ahora=None):
        """¿Se muestra el botón «Plantilla» en la ficha de este caso? (ver el docstring del módulo)."""
        self.ensure_one()
        caso = self.sudo()
        juan = self.env['dcasa.juan.ajustes'].obtener()
        if not juan.plantillas_oficiales_activas or caso.etapa not in R.ETAPAS_ABIERTAS:
            return False
        oficial = caso.conversacion_oficial_id
        if not oficial or not oficial.ultimo_mensaje_cliente:
            # Nunca le escribió al oficial: sí, si dejó su celular en una cotización o un carrito (2026-12-18).
            Plantillas = self.env['dcasa.plantilla.meta'].sudo()
            return bool((not oficial or oficial.canal == PM.CANAL_OFICIAL)
                        and Plantillas._tiene_cotizacion_o_carrito(caso.partner_id)
                        and Plantillas.search_count([('estado', '=', 'aprobada')], limit=1))
        if oficial.canal != PM.CANAL_OFICIAL:
            return False
        if Q.ventana_abierta(PM.CANAL_OFICIAL, oficial.ultimo_mensaje_cliente, ahora or fields.Datetime.now()):
            return False
        return bool(self.env['dcasa.plantilla.meta'].sudo().search_count([('estado', '=', 'aprobada')], limit=1))

    @api.model
    def za_tarjeta(self, caso_id):
        fila = super().za_tarjeta(caso_id)
        caso = self.sudo().browse(fila['id'])
        try:
            fila['plantilla_oficial'] = caso._za_boton_plantilla()
        except Exception:   # noqa: BLE001 — la ficha nunca depende del botón de las plantillas
            _logger.exception('Zona: no se pudo saber si va el botón de plantillas del caso %s.', caso.id)
            fila['plantilla_oficial'] = False
        return fila

    @api.private
    def _za_productos_del_caso(self):
        """``[{id, nombre}]``: los productos (``product.template``) de su apartado o, si no, de su cotización, sin
        repetir. El primero es el que se propone para la plantilla."""
        self.ensure_one()
        caso = self.sudo()
        productos = []
        for orden in (caso.apartado_id, caso.cotizacion_id):
            for linea in orden.order_line if orden else ():
                plantilla = linea.product_id.product_tmpl_id
                if linea.display_type or not plantilla or any(p['id'] == plantilla.id for p in productos):
                    continue
                productos.append({'id': plantilla.id, 'nombre': plantilla._dcasa_nombre_cliente()})
            if productos:
                break
        return productos[:MAX_PRODUCTOS_DEL_CASO]

    @api.private
    def _za_motivo_plantilla(self, usuario):
        """Por qué hoy no se le puede mandar una plantilla a este caso (``''`` si, por lo que ya se sabe, sí). Es un
        aviso adelantado: el envío vuelve a mirar todo."""
        self.ensure_one()
        caso = self.sudo()
        juan = self.env['dcasa.juan.ajustes'].obtener()
        if caso.etapa not in R.ETAPAS_ABIERTAS:
            return self.env._('Este caso ya está cerrado.')
        freno = caso._motivo_de_freno(con_qr=False)
        if freno:
            return freno
        if caso._ya_compro():
            return self.env._('%s ya es cliente (ya compró): la Zona no le hace seguimiento, ni con plantilla.',
                              caso.partner_id.display_name)
        dueno = caso.reclamado_por
        if dueno and dueno != usuario and caso.reclamado_hasta and caso.reclamado_hasta > fields.Datetime.now():
            return self.env._('Lo atiende %s: pídeselo o espera a que termine su turno.', dueno.name)
        chat = caso.conversacion_oficial_id
        Plantillas = self.env['dcasa.plantilla.meta']
        if not chat:
            if not Plantillas._tiene_cotizacion_o_carrito(caso.partner_id):
                return self.env._('Este cliente no venía por el WhatsApp oficial ni tiene una cotización o un carrito '
                                  'abierto: no se le manda plantilla.')
            # Nunca le escribió: el chat se abre al mandarla; aquí basta con el tope del día.
            chat = self.env['dcasa.conversacion'].sudo().new({'canal': PM.CANAL_OFICIAL, 'id_externo': '0',
                                                              'partner_id': caso.partner_id.id})
        return (juan._plantillas_motivo_general() or juan._plantillas_motivo_del_tope()
                or Plantillas._motivo_de_la_conversacion(chat))

    @api.model
    def za_plantillas(self, caso_id):
        """Lo que necesita la lista del botón «Plantilla»: ``{plantillas[], valores{nombre, firma}, productos[],
        producto{id, nombre}|None, motivo}``. Solo lee."""
        usuario = self._za_quien()
        caso = self._za_caso_para(caso_id, abierto=False)
        plantillas = self.env['dcasa.plantilla.meta'].sudo().search([('estado', '=', 'aprobada')])
        productos = caso._za_productos_del_caso()
        partner = caso.sudo().partner_id
        return {
            'caso_id': caso.id,
            'plantillas': [{
                'nombre': p.name, 'para_que_sirve': p.descripcion or p.name, 'texto': p.texto,
                'variables': PM.claves_de_variables(p.variables), 'exige_stock': p.exige_stock_publicado,
            } for p in plantillas],
            'valores': {'nombre': PM.nombre_de_pila(partner.name) if partner else '',
                        'firma': PM.nombre_de_pila(usuario.name)},
            'productos': productos,
            'producto': productos[0] if productos else None,
            'motivo': caso._za_motivo_plantilla(usuario) if plantillas else self.env._(
                'Todavía no hay ninguna plantilla aprobada por Meta.'),
        }

    @api.model
    def za_enviar_plantilla(self, caso_id, plantilla, producto=None, producto_id=None):
        """Le manda una plantilla aprobada del WhatsApp oficial al cliente del caso, con los mismos frenos que la
        herramienta del MCP. Devuelve ``{enviado, estado, texto_enviado, nota, caso}``; si no se puede, un
        ``UserError`` en palabras sencillas y no se crea nada."""
        usuario = self._za_quien(escribe=True)
        if not isinstance(plantilla, str) or not plantilla.strip():
            raise UserError(self.env._('Escoge la plantilla que quieres mandar.'))
        if producto is not None and not isinstance(producto, str):
            raise UserError(self.env._('El producto tiene que ser texto.'))
        datos = self.env['brian.herramientas']._za_enviar_plantilla(
            caso_id, plantilla, producto or '', None, producto_id=producto_id, por_ia=False)
        caso = self._za_caso_para(datos['caso_id'], abierto=False)
        caso.invalidate_recordset()
        datos['caso'] = caso._za_fila(self._za_contacto_de(caso), usuario)
        return datos
