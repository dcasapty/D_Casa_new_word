"""Los bloqueos propios de la Zona de Ataque para los agentes de IA (decisión de la dueña, 2026-12-06).

Un agente (Hark, Claude, Muse, Grok Bot…) puede hacer todo MENOS esto, y queda bloqueado SIEMPRE:

1. confirmar pagos y borrar o editar el historial → ya están en ``brian.agentes`` (``dcasa_brian``);
2. **dar un descuento sobre el tope de la Zona** (``dcasa.za.ajustes.descuento_max_pct``; vacío = ninguno) y poner un
   precio a mano que no salga del catálogo;
3. **escribirle o cotizarle a un cliente que Sofía no pasó** a la Zona (sin un caso ABIERTO), ni por el WhatsApp
   oficial.

Los de este archivo (2 y 3, más ``confirmar_venta`` y lo que mueve dinero o manda correo, que siguen cerrados para el
agente de la Zona) se enganchan donde ya vive todo lo demás que se le cierra a un agente:
``brian.agentes.motivo_bloqueo``. La política de Brian lo revisa en CADA llamada (``verificar_agente``) y también
cuando una persona permite una acción sensible del agente (``confirmar_de_agente``); además decide qué herramientas
se ven.

PUNTO DE EXTENSIÓN (sin copiar código): ``_za_bloqueos`` devuelve los nombres de las comprobaciones, cada una
``(spec, argumentos, usuario) -> motivo``; una pieza nueva (cierre, comprobantes…) suma la suya con ``_inherit`` y
``super()``. ``_za_herramientas_de_cotizacion`` y ``_za_herramientas_con_cliente`` dicen qué herramientas cotizan o
mandan algo a un cliente: ``cotizar`` y los envíos por el QR del cierre (``herramientas_za_cierre.py``) se anotan ahí
y caen bajo las mismas reglas.

Un usuario con DOS perfiles (agente de la Zona y además Gerencia o administración) se rige por LO MÁS RESTRICTIVO cuando
actúa como agente: si tiene el grupo «Agente de Zona de Ataque», es el agente de la Zona (ver ``es_agente_de_la_zona``).
"""
import json
import re

from odoo import api, models
from odoo.addons.dcasa_brian.models.herramientas_comun import leer_lineas
from odoo.addons.dcasa_brian.models.registro import BrianError, normalizar

from .ajustes import es_agente

# Lo que dice el contexto de una llamada que hace un agente de IA por el MCP (lo pone ``_correr``, nunca el cliente):
# quien escribe es un agente aunque su usuario también sea de Gerencia o persona de la Zona.
CLAVE_COMO_AGENTE = 'dcasa_za_como_agente'

MENSAJE_SIN_CASO = ('Ese cliente no está en la cola de la Zona: Sofía no lo pasó. Un agente solo trabaja con los '
                    'clientes que Sofía pasó a la Zona (con un caso abierto).')
MENSAJE_NO_ENCONTRADO = ('No encontré a ese cliente o esa cotización entre los de la cola de la Zona. Un agente solo '
                         'trabaja con los clientes que Sofía pasó (con un caso abierto): búscalo con cola_de_ataque.')
MENSAJE_DESCUENTO_SIN_TOPE = ('La Zona de Ataque no tiene un descuento autorizado (Gerencia lo pone en los Ajustes de '
                              'la Zona): un agente no ofrece ningún descuento.')
MENSAJE_PRECIO_A_MANO = ('Un agente no pone precios a mano: el precio sale del catálogo. Quita el «precio» y, si hace '
                         'falta una rebaja, pídela a una persona.')
MENSAJE_PAUSA_DE_LA_ZONA = ('La Zona de Ataque está pausada (botón rojo): los agentes no pueden escribir ni cambiar '
                            'nada hasta que Gerencia la reanude. Las consultas siguen funcionando.')
MENSAJE_DINERO = ('Un agente de la Zona no confirma ventas ni pagos, no da descuentos con clave ni manda cosas por '
                  'correo: eso lo hace una persona (solo Caja confirma los pagos).')

# Cerradas al agente de la Zona aunque alguien las abriera con ``dcasa_brian.herramientas_agentes``: confirmar ventas y
# pagos, descuentos con la clave de Gerencia, cambiar precios del catálogo y todo lo que se manda por correo directo.
CERRADAS_PARA_EL_AGENTE_DE_LA_ZONA = frozenset({
    'confirmar_venta', 'cancelar_cotizacion', 'registrar_pago', 'conciliar_movimiento', 'registrar_adelanto',
    'aplicar_descuento_con_clave', 'pedir_descuento_a_gerencia', 'decidir_descuento', 'poner_precio_en_combo',
    'enviar_cotizacion_por_correo', 'enviar_factura_por_correo', 'enviar_comprobantes_de_pago',
    'preparar_correo_libre', 'preparar_zip_de_comprobantes',
    # Precios de la campaña y de cotizaciones viejas (diagnóstico de Reyes, 2026-12-09): los hace una persona.
    'poner_combo_de_campana', 'poner_precios_de_hoy',
})
# Herramientas que arman o cambian una cotización: el precio tiene que salir del catálogo.
HERRAMIENTAS_DE_COTIZACION = frozenset({'crear_cotizacion', 'agregar_linea_cotizacion', 'armar_combo'})
# Herramientas que cotizan o mandan algo a un cliente: el cliente tiene que tener un caso abierto.
HERRAMIENTAS_CON_CLIENTE = frozenset({
    'crear_cotizacion', 'agregar_linea_cotizacion', 'quitar_linea_cotizacion', 'armar_combo', 'cambiar_combo',
    'enviar_cotizacion_whatsapp', 'cotizar_envio',
})
CLAVES_DE_CLIENTE = ('cliente',)
CLAVES_DE_DOCUMENTO = ('venta', 'cotizacion', 'factura')
# Lo mismo que rechaza el servidor al cotizar (``cotizacion_api.CLAVES_DE_PRECIO``): ningún precio a mano.
CLAVES_DE_PRECIO = frozenset({'precio', 'precio_unitario', 'price_unit', 'price', 'importe', 'monto'})


def es_agente_de_la_zona(usuario):
    """El perfil «agente de la Zona»: el usuario tiene el grupo «Agente de Zona de Ataque». Si además es de Gerencia o
    persona de la Zona, cuando actúa como agente se rige por este perfil (el más restrictivo)."""
    return es_agente(usuario)


def _como_datos(valor):
    """Un dato que a veces llega como texto JSON (los modelos chicos mandan las listas así): ``[…]`` o ``{…}`` pasa a
    lista o dict; cualquier otra cosa, tal cual."""
    if isinstance(valor, str) and valor.lstrip()[:1] in ('[', '{'):
        try:
            return json.loads(valor)
        except ValueError:
            return valor
    return valor


def _numero(valor):
    """«10», 10, «10 %» → 10.0; ``None`` si no es un número (vacío no cuenta como descuento: 0.0)."""
    if valor in (None, '', False):
        return 0.0
    if isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float)):
        return float(valor)
    if isinstance(valor, str):
        limpio = re.sub(r'[%$\s]', '', valor).replace(',', '')
        try:
            return float(limpio)
        except ValueError:
            return None
    return None


class BrianAgentesZona(models.AbstractModel):
    """Los bloqueos de la Zona dentro de ``brian.agentes``. Todo es privado: nada se llama por RPC."""
    _inherit = 'brian.agentes'

    @api.private
    @api.model
    def motivo_bloqueo(self, spec, argumentos=None):
        """Lo de siempre (``dcasa_brian``) y, además, lo que la dueña cerró para la Zona. Con ``argumentos=None``
        solo se miran los nombres (qué herramientas se ven); con ellos, también lo que piden."""
        return super().motivo_bloqueo(spec, argumentos) or self._za_motivo_bloqueo(spec, argumentos)

    @api.private
    @api.model
    def _za_motivo_bloqueo(self, spec, argumentos=None):
        usuario = self.env.user
        if not usuario._brian_es_agente():
            return ''
        for nombre in self._za_bloqueos():
            motivo = getattr(self, nombre)(spec, argumentos, usuario)
            if motivo:
                return motivo
        return ''

    @api.private
    @api.model
    def _za_bloqueos(self):
        """PUNTO DE EXTENSIÓN. Los nombres de las comprobaciones, en el orden en que se hacen."""
        return ('_za_bloqueo_cerradas', '_za_bloqueo_pausa', '_za_bloqueo_descuento', '_za_bloqueo_precio_a_mano',
                '_za_bloqueo_sin_caso')

    @api.private
    @api.model
    def _za_herramientas_de_cotizacion(self):
        """PUNTO DE EXTENSIÓN. Las herramientas que arman o cambian una cotización (el precio sale del catálogo)."""
        return HERRAMIENTAS_DE_COTIZACION

    @api.private
    @api.model
    def _za_herramientas_con_cliente(self):
        """PUNTO DE EXTENSIÓN. Las que cotizan o mandan algo a un cliente (el cliente tiene que tener un caso
        abierto)."""
        return HERRAMIENTAS_CON_CLIENTE

    # ------------------------------------------------------------------
    # Las comprobaciones
    # ------------------------------------------------------------------

    @api.private
    @api.model
    def _za_bloqueo_cerradas(self, spec, argumentos, usuario):
        if es_agente_de_la_zona(usuario) and normalizar(spec.get('nombre', '')) in CERRADAS_PARA_EL_AGENTE_DE_LA_ZONA:
            return MENSAJE_DINERO
        return ''

    @api.private
    @api.model
    def _za_bloqueo_pausa(self, spec, argumentos, usuario):
        """El botón rojo corta lo que ESCRIBE un agente de la Zona (y lo que un agente de gerencia hace con las
        herramientas de la Zona). Las consultas siguen. Solo al correr una llamada: no esconde herramientas."""
        if argumentos is None or spec.get('nivel') == 'lectura':
            return ''
        zona = es_agente_de_la_zona(usuario) \
            or normalizar(spec.get('nombre', '')) in self.env['brian.herramientas']._za_herramientas_propias()
        if zona and self.env['dcasa.za.ajustes'].esta_pausada():
            return MENSAJE_PAUSA_DE_LA_ZONA
        return ''

    @api.private
    @api.model
    def _za_descuentos_pedidos(self, valor, profundidad=0):
        """Todo lo que pide la llamada como «descuento», a cualquier profundidad (un dato suelto o dentro de las líneas
        de una cotización): ``[valor, …]``."""
        if profundidad > 4:
            return []
        encontrados = []
        valor = _como_datos(valor)
        if isinstance(valor, dict):
            for clave, sub in valor.items():
                if 'descuento' in normalizar(str(clave)):
                    encontrados.append(sub)
                else:
                    encontrados += self._za_descuentos_pedidos(sub, profundidad + 1)
        elif isinstance(valor, (list, tuple)):
            for sub in valor:
                encontrados += self._za_descuentos_pedidos(sub, profundidad + 1)
        return encontrados

    @api.private
    @api.model
    def _za_bloqueo_descuento(self, spec, argumentos, usuario):
        """Ningún agente da un descuento sobre el tope de la Zona (vacío = ninguno). Vale para cualquier herramienta que
        traiga un dato de «descuento», suelto o dentro de las líneas de una cotización."""
        for valor in self._za_descuentos_pedidos(argumentos or {}):
            pedido = _numero(valor)
            if pedido is None:
                return 'No entendí el descuento. Un agente solo da un porcentaje dentro del tope de la Zona.'
            if pedido <= 0:
                continue
            tope = self.env['dcasa.za.ajustes'].obtener().descuento_maximo()
            if tope is None:
                return MENSAJE_DESCUENTO_SIN_TOPE
            if pedido > tope:
                return (f'Un agente no da un descuento mayor al tope de la Zona ({tope:g} %): pediste {pedido:g} %. '
                        'Un descuento mayor lo autoriza Gerencia, no un agente.')
        return ''

    @api.private
    @api.model
    def _za_precios_pedidos(self, argumentos):
        """``[(referencia_del_producto, precio)]`` que la llamada fija a mano: el «precio» de un producto, un «@ precio»
        de las líneas escritas («SOF-001 x 2 @ 99») o un precio dentro de las líneas armadas como lista. Una referencia
        vacía (``None``) con precio es un precio a mano que no se sabe de qué producto (se rechaza)."""
        pedidos = []
        if argumentos.get('precio') not in (None, '') and argumentos.get('producto'):
            pedidos.append((str(argumentos['producto']), argumentos['precio']))
        lineas = _como_datos(argumentos.get('lineas'))
        if isinstance(lineas, str) and lineas.strip():
            try:
                pedidos += [(ref, precio) for ref, _cantidad, precio in leer_lineas(lineas) if precio is not None]
            except BrianError:
                pass   # la herramienta dirá que no entendió las líneas; nada se hace
        elif isinstance(lineas, (list, tuple)):
            for linea in lineas:
                if isinstance(linea, dict):
                    for clave, valor in linea.items():
                        if normalizar(str(clave)) in CLAVES_DE_PRECIO and valor not in (None, ''):
                            pedidos.append((None, valor))
        return pedidos

    @api.private
    @api.model
    def _za_bloqueo_precio_a_mano(self, spec, argumentos, usuario):
        """En las herramientas de cotización, el «precio» de un producto (suelto o en «lineas» con «@») tiene que ser el
        del catálogo: cualquier otro es una rebaja o un invento hecho a mano. Las que arman las líneas como lista de
        datos no llevan precio: sale del catálogo."""
        if not argumentos or normalizar(spec.get('nombre', '')) not in self._za_herramientas_de_cotizacion():
            return ''
        herramientas = self.env['brian.herramientas'].sudo()
        for referencia, precio in self._za_precios_pedidos(argumentos):
            if referencia is None:
                return MENSAJE_PRECIO_A_MANO
            try:
                producto = herramientas._b_producto(referencia)
            except BrianError:
                continue   # no existe o es ambiguo: la herramienta falla sola y no cambia nada
            numero = _numero(precio)
            if numero is None or round(numero, 2) not in self._za_precios_de_catalogo(producto):
                return MENSAJE_PRECIO_A_MANO
        return ''

    @api.private
    @api.model
    def _za_precios_de_catalogo(self, producto):
        """Los precios con los que el catálogo vende este producto: el de lista y, si lo tiene, el de combo."""
        precios = {round(producto.lst_price, 2), round(producto.list_price, 2)}
        combo = producto._fields.get('dcasa_precio_combo') and producto.dcasa_precio_combo
        if combo:
            precios.add(round(combo, 2))
        return precios

    @api.private
    @api.model
    def _za_registro_pedido(self, modelo, valor):
        """El registro de ``modelo`` con ese «id» (vacío si no existe o si el dato no es un número entero de verdad)."""
        Modelo = self.env[modelo].sudo()
        if isinstance(valor, int) and not isinstance(valor, bool):
            return Modelo.browse(valor).exists()
        return Modelo

    @api.private
    @api.model
    def _za_bloqueo_sin_caso(self, spec, argumentos, usuario):
        """El agente de la Zona solo cotiza o manda algo a un cliente con un caso ABIERTO. El cliente (o la cotización)
        se busca con la misma función que usa la herramienta, pero SOLO entre los clientes de la cola: así ni el error
        de «hay varios clientes» le cuenta quiénes más existen."""
        if argumentos is None or not es_agente_de_la_zona(usuario):
            return ''
        if normalizar(spec.get('nombre', '')) not in self._za_herramientas_con_cliente():
            return ''
        return (self._za_sin_caso_por_numero(argumentos) or self._za_sin_caso_el_cliente(argumentos)
                or self._za_sin_caso_el_documento(argumentos))

    @api.private
    @api.model
    def _za_sin_caso_por_numero(self, argumentos):
        """El «caso_id» (o el «comprobante_id», que es de un caso) tiene que ser de un caso abierto."""
        if argumentos.get('caso_id') not in (None, ''):
            if not self._za_registro_pedido('dcasa.za.caso', argumentos['caso_id']).abierto:
                return MENSAJE_SIN_CASO
        if argumentos.get('comprobante_id') not in (None, ''):
            if not self._za_registro_pedido('dcasa.za.comprobante', argumentos['comprobante_id']).caso_id.abierto:
                return MENSAJE_SIN_CASO
        return ''

    @api.private
    @api.model
    def _za_sin_caso_el_cliente(self, argumentos):
        herramientas = self.env['brian.herramientas'].sudo()
        for clave in CLAVES_DE_CLIENTE:
            if argumentos.get(clave) not in (None, ''):
                try:
                    partner = herramientas._b_contacto(str(argumentos[clave]))
                except BrianError:
                    return MENSAJE_NO_ENCONTRADO
                if not self.env['dcasa.conversacion']._za_caso_del_cliente(partner):
                    return MENSAJE_SIN_CASO
        return ''

    @api.private
    @api.model
    def _za_sin_caso_el_documento(self, argumentos):
        herramientas = self.env['brian.herramientas'].sudo()
        for clave in CLAVES_DE_DOCUMENTO:
            if argumentos.get(clave) not in (None, ''):
                try:
                    documento = herramientas._b_venta(str(argumentos[clave])) if clave != 'factura' \
                        else herramientas._b_factura(str(argumentos[clave]))
                except BrianError:
                    return MENSAJE_NO_ENCONTRADO
                if not self.env['dcasa.conversacion']._za_caso_del_cliente(documento.partner_id):
                    return MENSAJE_SIN_CASO
        return ''
