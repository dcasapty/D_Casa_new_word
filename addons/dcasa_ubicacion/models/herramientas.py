"""La ubicación de entrega para Juan (el asistente de clientes) y para Brian (el del equipo, también por MCP).

Juan:
* ``enlace_de_ubicacion``: el enlace de un solo uso para que el cliente marque su punto (Instagram, Messenger, o si no
  puede compartir su ubicación). Cuando lo confirma, Juan le escribe con la zona y el precio.
* ``cotizar_envio`` sin lugar: si el cliente ya tiene un punto de entrega, cotiza con ese punto, nombrando su zona (no
  el lugar de la tabla que pone el precio). Si el punto es de antes (no lo puso ni lo confirmó en este chat en las
  últimas 24 horas), primero ``confirmar_ubicacion``: sin precio ni vendedora, Juan le pregunta si sigue siendo ahí y
  solo con su sí (``confirmada=true``) cotiza con él (en la otra tienda, «me mudé…» y Juan cotizó con la dirección de
  antes, 2026-12-02). Sin punto, ``sin_ubicacion``: Juan le pregunta su barriada por texto y cotiza con ella; la
  ubicación exacta (clip, botón o enlace) se la pide cuando ya dijo que sí (``PRIMERO_LA_BARRIADA``, 2026-12-10).

Brian (todo el equipo; por MCP también):
* ``ubicacion_de_entrega``: el punto de entrega de una venta (zona, referencia, de dónde salió, Waze y Google Maps).
* ``enlace_de_ubicacion_para_cliente``: el mismo enlace de un solo uso, para mandarlo a mano.
* ``poner_ubicacion_de_entrega``: guarda el punto de un enlace de Google Maps o Waze (o coordenadas) que el cliente
  mandó por otro lado.

Las coordenadas nunca salen en lo que ve el modelo de IA: solo la zona y los botones.
"""
from odoo import api, models
from odoo.addons.dcasa_brian.models.registro import BrianError, herramienta
from odoo.addons.dcasa_conversaciones.models.herramientas_juan import GRUPOS, PREFIJO
from odoo.addons.dcasa_conversaciones.models.sale_origen import hoy_en_panama

from ..motor import enlaces_mapa, geo
from .zona import UbicacionInvalida

INTERNO = ('base.group_user',)
# Primero la barriada, la ubicación exacta después (la dueña, 2026-12-10: «puede preguntar antes el nombre exacto de la
# barriada […] y me parece bien la ubicación exacta después»; en la otra tienda casi nadie compartía su ubicación solo
# para preguntar cuánto cuesta el envío). Se cotiza con el lugar que escribe y la ubicación exacta, para el chofer, se
# pide cuando ya dijo que sí: con el clip, el botón o el enlace, como dice la guía de Juan para cada canal.
PRIMERO_LA_BARRIADA = ('pregúntale por texto, en una sola pregunta corta, en qué barriada o sector es la entrega (la '
                       'pregunta de la barriada de tu guía) y cotiza con cotizar_envio con el lugar que escriba '
                       '(lugar=…). La ubicación exacta para el chofer (como dice tu guía para este canal, o con '
                       'enlace_de_ubicacion) pídesela solo cuando ya dijo que sí. Nunca le pidas la dirección exacta '
                       'escrita. Si lo va a retirar en la tienda, nada de esto: ni barriada ni ubicación.')
SIN_UBICACION = 'Todavía no tenemos su ubicación (no es un error): ' + PRIMERO_LA_BARRIADA
# Después de sumar el envío con la barriada que escribió (ya dijo que sí): ahora, la ubicación exacta para el chofer.
UBICACION_EXACTA_TRAS_EL_SI = (' Ya dijo que sí y todavía no tenemos su ubicación exacta: al final de ese mismo '
                               'mensaje pídesela para el chofer, una sola vez, como dice tu guía para este canal (si '
                               'no puede, con enlace_de_ubicacion). Nunca le pidas la dirección exacta escrita.')


class BrianHerramientasUbicacion(models.AbstractModel):
    _inherit = 'brian.herramientas'

    # ------------------------------------------------------------------
    # Juan: cotizar_envio sin lugar (con el punto guardado)
    # ------------------------------------------------------------------

    @api.model
    def _j_cotizar_envio(self, lugar=None, lugar_id=None, confirmada=False, destino=None):
        sin_lugar = lugar_id is None and not (isinstance(lugar, str) and lugar.strip())
        conv = self._j_conversacion_opcional() if sin_lugar else None
        if not conv:
            return super()._j_cotizar_envio(lugar=lugar, lugar_id=lugar_id, confirmada=confirmada, destino=destino)
        ficha = conv._dcasa_ubic_destino()
        apagado = self._j_envios_encendidos()
        if apagado:
            return dict(apagado, por_ubicacion=True)
        if not ficha or not ficha._dcasa_ubic_punto():
            # Sin lugar y sin punto guardado no es un error (Juan lo llama primero para ofrecer «como la vez pasada»):
            # que le pregunte su barriada por texto y cotice con ella (la ubicación exacta, cuando ya diga que sí).
            return {'estado': 'sin_ubicacion', 'instruccion': SIN_UBICACION}
        donde = ficha._dcasa_ubic_donde()
        if confirmada is True:
            conv._dcasa_ubic_confirmar_punto(ficha)
        elif not conv._dcasa_ubic_punto_de_este_chat(ficha):
            # Un punto de antes (una compra de hace semanas): primero se le pregunta si sigue ahí. Sin precio y sin
            # pasar a una vendedora: puede haberse mudado.
            return self._j_envio_confirmar_ubicacion(donde)
        if not ficha.dcasa_ubic_lugar_id:
            return self._j_envio_sin_lugar_cerca()
        # Nombrado con SU zona: el lugar de la tabla que pone el precio puede ser un sitio conocido cercano.
        datos = super()._j_cotizar_envio(lugar_id=ficha.dcasa_ubic_lugar_id.id, destino=donde or None)
        datos['por_ubicacion'] = True
        return datos

    @staticmethod
    def _j_envio_confirmar_ubicacion(donde):
        """El punto guardado es de antes: que Juan le pregunte si el envío va ahí antes de dar un precio."""
        donde = donde or 'la ubicación que nos diste la vez pasada'
        return {
            'estado': 'confirmar_ubicacion',
            'ubicacion_guardada': donde,
            'instruccion': f'Tenemos guardada su ubicación de antes, en {donde} (no es la dirección exacta: no '
                           'le pidas más). Todavía no des ningún precio ni pases la conversación: pregúntale primero '
                           'si el envío es ahí, como la vez pasada (con la pregunta de la vez pasada de tu guía). Si '
                           'dice que sí, vuelve a llamar a cotizar_envio sin lugar con confirmada=true. Si dice que '
                           'no, que se mudó o que está en otro sitio, no uses esta: ' + PRIMERO_LA_BARRIADA,
        }

    @api.model
    def _j_envio_tras_sumar(self, conv, previa, lugar=None):
        """Después de sumar el envío a ``lugar``: si el precio salió de la barriada que escribió y todavía no tenemos su
        ubicación exacta de este chat, que Juan se la pida ya (dijo que sí). Si el precio salió de su punto, o el punto
        es de este chat (lo compartió o lo confirmó en las últimas 24 horas) y cae en ese mismo lugar de la tabla, nada.
        Un punto de hoy en otro lugar (el trabajo, la casa de la mamá) no es el de esta entrega: se le pide (revisión
        del 2026-12-10)."""
        if (previa or {}).get('por_ubicacion'):
            return ''
        ficha = conv._dcasa_ubic_destino()
        if ficha and ficha._dcasa_ubic_punto() and conv._dcasa_ubic_punto_de_este_chat(ficha) \
                and (lugar is None or ficha.dcasa_ubic_lugar_id == lugar):
            return ''
        return UBICACION_EXACTA_TRAS_EL_SI

    # ------------------------------------------------------------------
    # Juan: enlace_de_ubicacion
    # ------------------------------------------------------------------

    @herramienta(
        nombre=PREFIJO + 'enlace_de_ubicacion',
        descripcion='Enlace de un solo uso (24 horas) para que el cliente marque su casa en un mapa. Al confirmarlo, '
                    'la tienda le escribe sola con la zona y el precio del envío: no le pidas que copie ni pegue '
                    'nada.',
        parametros={'para_otra_casa': {'type': 'boolean', 'description': 'true si el pedido va a otra persona u otro '
                                                                         'lugar (un regalo, la abuela, el trabajo), no '
                                                                         'a donde está el cliente ahora.'}},
        nivel='construccion', categoria='ventas', grupos=GRUPOS,
        ejemplos=['«¿cómo le paso mi dirección?» en Instagram → enlace_de_ubicacion()',
                  '«es para mi mamá, vive en Arraiján» → enlace_de_ubicacion(para_otra_casa=true)'],
        privado=True,
    )
    def _juan_enlace_de_ubicacion(self, para_otra_casa=False):
        conv = self._j_conversacion()
        partner = conv.partner_id.sudo()
        if not partner:
            raise BrianError('Esta conversación todavía no tiene ficha de cliente.')
        otra_casa = para_otra_casa is True or str(para_otra_casa).strip().lower() == 'true'
        # Si hoy se le avisó por el chat que su pedido sale («🚚 Sale hoy», models/avisos.py) y quiere cambiar el
        # lugar, el enlace va ligado a esa venta: el punto queda en su dirección de entrega y el equipo lo ve ahí.
        avisada = None if otra_casa else self._ubic_venta_avisada_hoy(partner)
        destino = (avisada.partner_shipping_id or avisada.partner_id).sudo() if avisada else partner
        # Si ya sumó el envío con la barriada que escribió, el enlace lleva esa cotización: al marcar el punto, el
        # envío se pone al día con él (revisión del 2026-12-10, ``_dcasa_ubic_envio_escrito_al_punto``).
        orden = avisada or self._ubic_cotizacion_con_envio(conv)
        _enlace, url = self.env['dcasa.ubicacion.enlace']._crear(destino, conversacion=conv, creado_por='juan',
                                                                  orden=orden or None, para_otra_casa=otra_casa)
        # Tres pasos con íconos (el dueño, 2026-11-25): se entiende sin leer, uno por línea (el Worker conserva así sus
        # íconos). WhatsApp muestra la vista previa con un pin en un mapa (og:image de la página). Para otra casa, «Mi
        # ubicación» marcaría donde está el teléfono: se busca la barriada o se mueve el mapa.
        paso_2 = '2️⃣ Busca la barriada o mueve el mapa hasta esa casa' if otra_casa \
            else '2️⃣ Toca «Mi ubicación» y permite'
        frase = (f'📍 Para llevártelo exacto:\n1️⃣ Abre este enlace: {url}\n{paso_2}\n'
                 '3️⃣ Escribe el número de casa y toca «Sí, aquí es»')
        datos = {
            'enlace': url,
            'vence_en_horas': 24,
            'frase_para_el_cliente': frase,
            'instruccion': 'Mándale la frase tal cual (no cambies el enlace ni los pasos). Cuando marque su punto, la '
                           'tienda le escribe sola con la zona y el precio del envío.',
        }
        if conv.canal == 'whatsapp_cloud' and not otra_casa:
            # El Worker manda además el botón nativo «Enviar ubicación» de WhatsApp (location_request_message). Para
            # otra casa no: mandaría la ubicación del teléfono.
            datos['boton_whatsapp'] = True
        return datos

    @api.model
    def _ubic_cotizacion_con_envio(self, conv):
        """La cotización abierta más reciente de esta conversación que ya tiene el envío a un lugar de la tabla, o un
        registro vacío."""
        return self._j_cotizaciones_de_la_conversacion(conv).filtered(
            lambda o: o.order_line.filtered(lambda ln: ln.is_delivery and ln.dcasa_envio_lugar_id))[:1]

    @api.model
    def _ubic_venta_avisada_hoy(self, partner):
        """La venta confirmada de esta cliente a la que hoy se le avisó por el chat que sale, o un registro vacío."""
        return self.env['sale.order'].sudo().search([
            ('state', '=', 'sale'), ('dcasa_aviso_sale_hoy_el', '=', hoy_en_panama()),
            ('dcasa_aviso_sale_hoy_por', '=', 'chat'),
            '|', ('partner_id', '=', partner.id), ('partner_shipping_id', '=', partner.id)], order='id desc', limit=1)

    # ------------------------------------------------------------------
    # Juan: guardar_indicaciones
    # ------------------------------------------------------------------

    @herramienta(
        nombre=PREFIJO + 'guardar_indicaciones',
        descripcion='Guarda el número de casa y las indicaciones para el chofer que dio el cliente («casa 24, '
                    'portón negro, frente al súper»). Úsala apenas las diga, después de tener su ubicación.',
        parametros={'texto': {'type': 'string', 'description': 'El número de casa y las indicaciones, como las dijo '
                                                              '(hasta 200 letras).'}},
        requeridos=['texto'], nivel='construccion', categoria='ventas', grupos=GRUPOS,
        ejemplos=['«es la casa 24, la del portón negro» → guardar_indicaciones(texto=casa 24, portón negro)'],
        privado=True,
    )
    def _juan_guardar_indicaciones(self, texto):
        conv = self._j_conversacion()
        partner = conv._dcasa_ubic_destino() if conv.partner_id else conv.partner_id.sudo()
        if not partner:
            raise BrianError('Esta conversación todavía no tiene ficha de cliente.')
        limpio = geo.texto_corto(texto, geo.MAX_REFERENCIA)
        if not limpio:
            raise BrianError('Pídele al cliente el número de casa y cómo reconocer el sitio.')
        partner.write({'dcasa_referencia': limpio})
        partner._dcasa_ubic_al_dia_en_ventas()
        conv._aviso(self.env._('🏠 Indicaciones para el chofer: %s.', limpio))
        return {
            'guardado': True, 'indicaciones': limpio,
            'instruccion': 'Confírmale en una línea que quedó anotado (sin repetir coordenadas ni datos de más).'
                           + ('' if partner._dcasa_ubic_punto() else ' Todavía no tenemos su ubicación: pídesela '
                              'con enlace_de_ubicacion.'),
        }

    # ------------------------------------------------------------------
    # Brian (equipo y MCP)
    # ------------------------------------------------------------------

    @api.model
    def _ubic_venta(self, venta):
        texto = str(venta or '').strip()
        if not texto:
            raise BrianError('Dime el número de la venta (p. ej. S00042).')
        orden = self.env['sale.order'].search([('name', '=ilike', texto)], limit=1)
        if not orden:
            raise BrianError(f'No encuentro la venta «{texto[:40]}».')
        return orden

    @api.model
    def _ubic_cliente(self, cliente):
        texto = str(cliente or '').strip()
        if not texto:
            raise BrianError('Dime el cliente (nombre, celular o correo).')
        Partner = self.env['res.partner']
        encontrados = Partner.search(['|', '|', ('name', 'ilike', texto), ('phone', 'ilike', texto),
                                      ('email', '=ilike', texto)], limit=6)
        if not encontrados:
            raise BrianError(f'No encuentro a «{texto[:40]}».')
        if len(encontrados) > 1:
            nombres = '; '.join(f'{p.name} ({p.phone or p.email or "sin contacto"})' for p in encontrados[:5])
            raise BrianError(f'Hay varios: {nombres}. Dime el celular para saber cuál.')
        return encontrados

    @herramienta(
        nombre='ubicacion_de_entrega',
        descripcion='El punto de entrega de una venta: la zona, la dirección, la referencia, de dónde salió el punto '
                    '(GPS, mapa, chat, enlace o escrita) y un botón para abrir la venta con la ruta del chofer.',
        parametros={'venta': {'type': 'string', 'description': 'El número de la venta (p. ej. S00042).'}},
        requeridos=['venta'], nivel='lectura', categoria='ventas', grupos=INTERNO,
        ejemplos=['«¿a dónde va el pedido S00042?» → ubicacion_de_entrega(venta=S00042)'],
        privado=True, texto_externo=True,
    )
    def _brian_ubicacion_de_entrega(self, venta):
        orden = self._ubic_venta(venta)
        destino = orden.partner_shipping_id or orden.partner_id
        resumen = destino._dcasa_ubic_resumen()
        # Ni las coordenadas (van en los enlaces de Waze y Google Maps) ni el secreto de la página del chofer van
        # al modelo de IA (auditoría 1): la persona los abre desde la venta, con el botón «Ruta del chofer».
        resumen.pop('enlaces', None)
        resumen['venta'] = orden.name
        resumen['va_a_domicilio'] = orden._dcasa_va_a_domicilio()
        resumen['abrir'] = {'modelo': 'sale.order', 'res_id': orden.id,
                            'titulo': self.env._('Abrir %s (Ruta del chofer)', orden.name)}
        if not resumen['tiene_punto']:
            resumen['aviso'] = 'Sin punto en el mapa: el chofer tiene que llamar antes de salir.'
        elif not resumen['confiable']:
            resumen['aviso'] = 'El punto es aproximado: conviene confirmarlo con el cliente.'
        return resumen

    @herramienta(
        nombre='enlace_de_ubicacion_para_cliente',
        descripcion='Crea un enlace de un solo uso (vence en 24 horas) para que el cliente marque su punto de entrega '
                    'en un mapa. Es para mandarlo a mano (por WhatsApp, correo…); cuando lo marque, queda en su ficha.',
        parametros={'cliente': {'type': 'string', 'description': 'Nombre, celular o correo del cliente.'}},
        requeridos=['cliente'], nivel='construccion', categoria='ventas', grupos=INTERNO,
        ejemplos=['«mándale a Ana el enlace para que ponga su ubicación» → '
                  'enlace_de_ubicacion_para_cliente(cliente=Ana)'],
        privado=True,
    )
    def _brian_enlace_de_ubicacion_para_cliente(self, cliente):
        partner = self._ubic_cliente(cliente)
        partner.check_access('write')
        _enlace, url = self.env['dcasa.ubicacion.enlace']._crear(partner.sudo(), creado_por='equipo')
        return {'cliente': partner.name, 'enlace': url, 'vence_en_horas': 24,
                'texto_para_mandar': f'📍 Toca aquí y marca tu casa en el mapa: {url}'}

    @herramienta(
        nombre='poner_ubicacion_de_entrega',
        descripcion='Guarda el punto de entrega de un cliente a partir de un enlace de Google Maps o Waze que mandó (o '
                    'de coordenadas). Deduce la zona con la tabla de envíos.',
        parametros={
            'cliente': {'type': 'string', 'description': 'Nombre, celular o correo del cliente.'},
            'enlace_mapa': {'type': 'string', 'description': 'El enlace de Google Maps, Waze o Apple Maps.'},
            'latitud': {'type': 'number', 'description': 'Solo si no hay enlace.'},
            'longitud': {'type': 'number', 'description': 'Solo si no hay enlace.'},
            'referencia': {'type': 'string', 'description': 'Cómo reconocer el sitio (opcional).'},
        },
        requeridos=['cliente'], nivel='construccion', categoria='ventas', grupos=INTERNO,
        ejemplos=['«guarda esta ubicación de Ana: https://maps.app.goo.gl/…» → poner_ubicacion_de_entrega(cliente=Ana, '
                  'enlace_mapa=…)'],
        privado=True,
    )
    def _brian_poner_ubicacion_de_entrega(self, cliente, enlace_mapa=None, latitud=None, longitud=None,
                                          referencia=None):
        partner = self._ubic_cliente(cliente)
        partner.check_access('write')
        if enlace_mapa:
            punto = enlaces_mapa.coordenadas(enlace_mapa, resolver_cortos=True)
            if not punto:
                raise BrianError('Ese enlace no trae el punto (puede ser una búsqueda por nombre). Pídele al cliente '
                                 'que comparta su ubicación o mándale el enlace de un solo uso.')
            origen = 'enlace'
        elif latitud is not None and longitud is not None:
            punto, origen = (latitud, longitud), 'pin'
        else:
            raise BrianError('Necesito el enlace del mapa o la latitud y la longitud.')
        try:
            zona = partner._dcasa_poner_ubicacion(*punto, origen, referencia=referencia, confirmada=True)
        except UbicacionInvalida as error:
            raise BrianError(str(error.args[0])) from None
        precio = self.env['dcasa.ubicacion']._precio(zona['lugar'])
        return {'cliente': partner.name, 'zona': zona['texto'] or 'sin lugar de la tabla cerca',
                'origen': geo.etiqueta(origen),
                'envio': precio['total_txt'] if precio['con_precio']
                else 'a esa zona no vamos (lo decidió Gerencia)' if precio['motivo'] == 'no_vamos' else 'por cotizar'}
