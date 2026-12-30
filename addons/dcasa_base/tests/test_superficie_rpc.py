"""Superficie RPC de los módulos de D'CASA (anti-regresión de la Fase 0 de seguridad).

Odoo expone por ``/web/dataset/call_kw`` y ``/json/2`` TODO método público de un modelo:
sin ``_`` delante y sin ``@api.private`` (``odoo.service.model.get_public_method``). El ACL
NO se comprueba al despachar el método; solo frena las operaciones ORM sin ``sudo()``. Un
método público que escribe con ``sudo()`` sin comprobar grupo es, por tanto, una puerta
abierta para cualquier usuario autenticado (incluido un portal creado en /web/signup).

Este test recorre todos los modelos instalados, toma los métodos que DEFINEN los módulos de
``addons/`` (``dcasa_*`` y ``website_dcasa``, también los añadidos a modelos de Odoo) y falla
si alguno es invocable por RPC y no está en ``LISTA_BLANCA`` con su motivo. Si añades un
método público: hazlo privado (``_nombre`` o ``@api.private``) o, si de verdad lo llama la
interfaz, compruébale el grupo en el servidor ANTES de cualquier ``sudo()`` y anótalo aquí.
"""
import inspect

from lxml import etree

from odoo.exceptions import AccessError
from odoo.service.model import get_public_method
from odoo.tests import TransactionCase, tagged

PREFIJOS = ('odoo.addons.dcasa_', 'odoo.addons.website_dcasa.')

SIN_SUDO = 'Corre como el usuario, sin sudo: lo frenan el ACL y las reglas de registro.'
ACCION_VENTANA = 'Solo devuelve una acción de ventana; no lee ni escribe datos.'
ASISTENTE = ('Botón de un asistente (TransientModel): leer sus campos exige el ACL del CSV, '
             'que lo limita al grupo correspondiente.')
OVERRIDE = 'Sobrescribe un método público estándar de Odoo; la superficie no cambia.'
CONTADOR = 'API de la pantalla de conciliación: exige account.group_account_user en el servidor.'
VENTAS_BOTON = ('Botón: exige sales_team.group_sale_salesman en el servidor (_exigir_vendedora) y el ACL '
                'antes de escribir.')
PANEL_GERENCIA = ('API de la pantalla de Juan solo para Gerencia: exige sales_team.group_sale_manager en el servidor '
                  '(_exigir_gerencia) ANTES de hablar con el Worker; nunca devuelve claves ni imprime el QR en logs.')
PANEL_VENTAS = ('API de la pantalla de conversaciones: exige sales_team.group_sale_salesman en el servidor '
                '(_exigir_vendedora) ANTES de leer o escribir con sudo; valida cada argumento.')

SOFIA = ('API de la pantalla de Sofía: exige sales_team.group_sale_salesman en el servidor (_exigir_vendedora); la '
         'propuesta se lee como el usuario (regla de registro: la vendedora solo las suyas, repartir solo Gerencia) y '
         'se bloquea antes de resolverla; valida cada argumento.')

COSTO_CERRADO = (OVERRIDE + ' Costo cerrado (models/costos_cerrados.py): solo NIEGA o quita los campos de costo, '
                            'precio del proveedor y margen a quien no es Gerencia, contabilidad, compras o inventario; '
                            'sin sudo().')

NOMINA_BOTON = ('Botón de nómina: check_access("write") (grupo «Administra la nómina») ANTES de cualquier sudo(); el '
                'sudo solo cambia el estado, que nunca se escribe por RPC (write lo exige).')
NOMINA_BLOQUEO = ('Bloquea: lo validado o ya usado por una planilla no se cambia (solo con sudo desde sus botones); '
                  'sin sudo, con el ACL del grupo «Administra la nómina».')
NOMINA_REEMBOLSO = ('Botón del reembolso: el colaborador solo el suyo; aprobar y rechazar exigen el grupo '
                    '«Administra la nómina» en el servidor; el estado solo cambia con sudo, ya comprobado.')

FOTOS_EDITAR = ('Fotos del producto: exige poder editar ESE producto (has_access("write")) o el rol Marketing con '
                'lectura del producto (AccessError si no) ANTES del sudo con que se escriben sus fotos (product.image '
                'de ese producto; la clave se busca solo entre las suyas); valida cada foto (formato, peso, '
                'megapíxeles) y cada argumento.')
CAMILA = ('API de la pantalla Camila (Marketing): exige el rol Marketing, Gerencia o administrador en el servidor '
          '(dcasa.camila._exigir) ANTES de leer o escribir con sudo; la campaña se bloquea (FOR UPDATE NOWAIT) antes '
          'de cambiarla y se valida cada argumento.')
ENVIOS_NO_VAMOS = ('ACL: solo Gerencia y administradores escriben; el resto del equipo solo la ve y el portal, nada. '
                   'Copia la zona del lugar escogido, que todo el equipo puede leer, y sube la versión del índice; no '
                   'toca cotizaciones ni ventas.')
ENVIOS_LECTURA = ('Lectura de la calculadora de envíos: exige poder leer dcasa.envio.lugar (check_access, todo usuario '
                  'interno; un portal no) ANTES de leer; lee los lugares por SQL y la tarifa con sudo, igual para '
                  'cualquiera del equipo; valida y recorta cada argumento (texto, tipo, distrito, límite, km); no '
                  'escribe.')
ENVIOS_TARIFA = ('Tarifa de envíos: exige Gerencia o administrador en el servidor (además del ACL) para cambiar la '
                 'fórmula, los cargos o la aprobación; quién y cuándo aprobó lo pone siempre el servidor (lo que '
                 'llegue en los valores se ignora) y un cambio de precios la devuelve a revisión; sin sudo().')
ENVIOS_CARGO = ('Cargos aparte de la tarifa de envíos: exige Gerencia o administrador en el servidor (además del ACL) '
                'y devuelve la tarifa a revisión si cambia un precio; sin sudo().')
MARKETING_LECTURA = ('Lectura de Marketing: exige Gerencia (ventas administrador), administrador o el rol Marketing '
                     'ANTES de leer (_exigir, AccessError); facturas, entregas y adjuntos los suma con sudo ya '
                     'comprobado el grupo; valida periodo, categoría y filtro; no escribe.')

COMISION_WEB_BOTON = ('Botón de la liquidación de la comisión web: exige el grupo «Administra la nómina» en el '
                      'servidor (_exigir_nomina) ANTES de cualquier sudo(); aprobar rechaza al usuario del sistema y a '
                      'quien cobra en esa liquidación; el estado solo cambia con la llave interna ``_escribir``, ya '
                      'comprobado el permiso.')
COMISION_WEB_BLOQUEO = ('Solo BLOQUEA: lo guardado en la comisión web (versiones de reglas, libro, renglones) no se '
                        'edita ni se borra, con ningún usuario ni con sudo(); nunca escribe.')
COMISION_WEB_ACCION = ('Solo devuelve una acción de ventana con lo que rige hoy ya escrito; no lee ni escribe datos '
                       'delicados: abrirla sin el permiso del modelo no muestra nada (ACL de «Administra la nómina»).')

AGENTES_IA = ('Pantalla «Agentes de IA» (Brian): exige Gerencia o administración y nunca un agente (_exigir_jefe, '
              'AccessError) en el servidor ANTES de tocar nada; el sudo solo escribe el usuario técnico del agente, su '
              'llave de alcance «brian» y el libro de movimientos (que nadie edita ni borra); la llave se muestra una '
              'sola vez y no se guarda en ningún campo, mensaje ni registro.')

ENVIO_CHAT = ('«🚚 Envío» en Conversaciones (2026-12-22): la persona de la Zona, Gerencia y administradores; una '
              'vendedora solo con el interruptor envio_vendedoras (apagado de fábrica) y solo en los chats que tiene '
              'asignados; pasa por _para_panel; sudo() solo después de esas puertas.')
ZONA_API = ('API de la Zona de Ataque: exige la persona de la Zona, un agente o Gerencia en el servidor (_za_quien) '
            'ANTES de leer o escribir con sudo; valida cada argumento, trabaja solo con casos de la cola y deja todo '
            'en el libro.')

CHOFERES_GERENCIA = ('Ficha del chofer (no es un usuario de Odoo): exige Gerencia o administrador en el servidor '
                     '(exigir_gerencia) ANTES de cualquier sudo(); el PIN temporal se muestra una sola vez y nunca se '
                     'guarda en claro (ni en el rastro de la ficha); el sudo solo escribe el PIN, su candado y el '
                     'estado.')
MIS_PEDIDOS = (
    '«Mis pedidos»: exige ser la persona de la Zona o Gerencia (una vendedora, solo con su interruptor encendido; un '
    'agente de IA nunca) ANTES del sudo, y solo da los pedidos propios (Gerencia, los de todas).')
CHOFERES_ASIGNA = ('Entrega del chofer: exige Gerencia, administrador o la persona de la Zona de Ataque en el servidor '
                   '(exigir_asignador) ANTES del sudo; el estado solo cambia por _transicion (un UPDATE que compara el '
                   'estado de antes, con su fila en el libro que nadie edita); nunca toca inventario ni dinero.')

PERMISO_APARTADO_PEDIR = ('Botón «Pedir permiso a Gerencia»: exige una persona del equipo (ni agente de IA, ni Brian, '
                          'ni el sistema; _es_persona) y permiso de escritura sobre el pedido o la factura ANTES del '
                          'sudo que deja la venta esperando. No confirma nada ni toca existencias.')
PERMISO_APARTADO_DECIDIR = ('«Sí, véndela» / «No» de una venta por permitir: exige una persona de Gerencia o '
                            'administrador, nunca un agente de IA ni Brian (_exigir_gerencia), ANTES de todo; bloquea '
                            'la fila, comprueba que siga esperando y que el pedido no cambió, valida cada argumento, y '
                            'confirma la venta y ajusta existencias como ese usuario, sin sudo.')

# (módulo, modelo, método): motivo por el que puede llamarse por RPC.
LISTA_BLANCA = {
    # --- dcasa_base -------------------------------------------------------------------------
    ('dcasa_base', 'sale.order.line', 'create'):
        OVERRIDE + ' Agrega el tope de descuento de la vendedora; sin sudo().',
    ('dcasa_base', 'sale.order.line', 'write'):
        OVERRIDE + ' Agrega el tope de descuento de la vendedora; sin sudo().',
    ('dcasa_base', 'sale.order.line', 'unlink'):
        OVERRIDE + ' Vuelve a medir el tope de descuento del pedido entero al quitar una línea; sin sudo().',
    ('dcasa_base', 'stock.quant', 'create'):
        OVERRIDE + ' Solo Gerencia crea o edita un conteo de existencias (ajuste a mano); sin sudo().',
    ('dcasa_base', 'stock.quant', 'write'):
        OVERRIDE + ' Solo Gerencia crea o edita un conteo de existencias (ajuste a mano); sin sudo().',
    ('dcasa_base', 'product.template', 'write'):
        OVERRIDE + ' Agrega que el precio y el costo solo los cambia Gerencia; sin sudo().',
    ('dcasa_base', 'product.product', 'write'):
        OVERRIDE + ' Agrega que el precio y el costo solo los cambia Gerencia; sin sudo().',
    ('dcasa_base', 'res.config.settings', 'get_values'):
        OVERRIDE + ' Solo agrega si «Cada vendedora ve solo sus documentos» está encendido; res.config.settings es '
                   'solo de administradores.',
    ('dcasa_base', 'res.config.settings', 'set_values'):
        OVERRIDE + ' Mueve el interruptor con res.users._dcasa_poner_restriccion, que exige Gerencia o administrador '
                   'antes del sudo; res.config.settings es solo de administradores.',
    ('dcasa_base', 'dcasa.permisos.vendedoras', 'action_guardar'):
        ASISTENTE + ' Además, res.users._dcasa_poner_restriccion exige Gerencia o administrador en el servidor antes '
                    'del sudo.',
    ('dcasa_base', 'sale.order', 'create'):
        OVERRIDE + ' Fija como dueña (vendedora) a quien crea si solo ve lo suyo; y NIEGA, después de crear, que el '
                   'pedido traiga cobros (transaction_ids, también por default_ del contexto) si quien lo crea no '
                   'cobra (RV8 R8-1, RV8b R9-1); sin sudo().',
    ('dcasa_base', 'account.move', 'create'):
        OVERRIDE + ' Fija como dueña (vendedora) de la factura de cliente a quien la crea si solo ve lo suyo; '
                   'una nota de crédito de cliente exige Gerencia (models/cobros.py, A7); y quien no cobra no hace '
                   'una factura de cliente suelta (cotiza); y NIEGA, después de crear, que el documento traiga cobros '
                   '(transaction_ids) si quien lo crea no cobra (RV8b R9-2); sin sudo() para escribir.',
    # Reglas contables de la gerencia (2026-10-17, models/cobros.py): solo AGREGAN una comprobación de grupo antes de
    # llamar a Odoo; ninguna usa sudo() para escribir (solo para leer el tipo y dar el mensaje claro).
    ('dcasa_base', 'account.move', 'write'):
        OVERRIDE + ' Pasar una factura de cliente publicada a borrador o anulada exige Gerencia (A6); NIEGA ligar '
                   'cobros (transaction_ids) a quien no cobra (RV8 R8-1) y cambiar el tipo de un documento de cliente '
                   'a quien no es Caja o Gerencia (una nota de crédito, solo Gerencia; RV8b R9-2); sin sudo().',
    ('dcasa_base', 'account.move', 'get_view'):
        OVERRIDE + ' Solo quita «Nuevo» de las vistas de facturas de cliente a quien no cobra (la Vendedora); no lee '
                   'ni escribe datos, sin sudo().',
    ('dcasa_base', 'account.move', 'button_draft'):
        OVERRIDE + ' Exige Gerencia para una factura de cliente publicada (A6); sin sudo().',
    ('dcasa_base', 'account.move', 'button_cancel'):
        OVERRIDE + ' Exige Gerencia para una factura de cliente publicada (A6); sin sudo().',
    ('dcasa_base', 'account.move', 'action_reverse'):
        OVERRIDE + ' La nota de crédito de un cliente exige Gerencia (A7); sin sudo().',
    ('dcasa_base', 'account.move', 'js_assign_outstanding_line'):
        OVERRIDE + ' Aplicar un cobro a la factura de un cliente exige Caja, Gerencia o contabilidad (A5); sin sudo().',
    ('dcasa_base', 'account.move', 'js_remove_outstanding_partial'):
        OVERRIDE + ' Quitar un cobro de la factura de un cliente exige Caja, Gerencia o contabilidad (A5); sin sudo().',
    ('dcasa_base', 'account.move.line', 'create'):
        OVERRIDE + ' Solo niega escribir el enlace con un pedido (sale_line_ids) fuera de los caminos de ventas '
                   '(models/enlace_factura.py); sin sudo().',
    ('dcasa_base', 'account.move.line', 'write'):
        OVERRIDE + ' Solo niega escribir el enlace con un pedido (sale_line_ids) fuera de los caminos de ventas '
                   '(models/enlace_factura.py); sin sudo().',
    ('dcasa_base', 'account.move.line', 'default_get'):
        OVERRIDE + ' Solo QUITA del resultado el enlace con un pedido (sale_line_ids): un ``default_*`` del contexto '
                   'llega por RPC y no puede fabricarlo (models/enlace_factura.py); sin sudo().',
    ('dcasa_base', 'sale.order.line', 'default_get'):
        OVERRIDE + ' Solo QUITA del resultado el enlace con una factura (invoice_lines): un ``default_*`` del contexto '
                   'llega por RPC y no puede fabricarlo (models/enlace_factura.py); sin sudo().',
    ('dcasa_base', 'account.move.reversal', 'reverse_moves'):
        OVERRIDE + ' Solo pone la llave interna con que la nota de crédito copia el enlace con el pedido '
                   '(models/enlace_factura.py); el asistente exige su ACL como siempre; sin sudo().',
    ('dcasa_base', 'account.move.line', 'action_register_payment'):
        OVERRIDE + ' El botón «Pagar» de un cliente exige Caja, Gerencia o contabilidad (A5); solo devuelve la acción.',
    ('dcasa_base', 'account.move.line', 'reconcile'):
        OVERRIDE + ' Cruzar lo que debe un cliente exige Caja, Gerencia o contabilidad (A5); sin sudo().',
    ('dcasa_base', 'account.partial.reconcile', 'create'):
        OVERRIDE + ' Una conciliación con lo que debe un cliente exige Caja, Gerencia o contabilidad (A5); sin sudo().',
    ('dcasa_base', 'account.partial.reconcile', 'unlink'):
        OVERRIDE + ' Deshacer una conciliación de un cliente exige Caja, Gerencia o contabilidad (A5); sin sudo().',
    ('dcasa_base', 'payment.transaction', 'write'):
        OVERRIDE + ' Solo NIEGA (AccessError) cualquier escritura a quien no es Caja, Gerencia, contabilidad o '
                   'administrador (A5, RV7 R7-1, RV8 R8-2); lo del sistema (sudo) pasa; no escribe nada propio.',
    ('dcasa_base', 'payment.transaction', 'action_refund'):
        OVERRIDE + ' Solo NIEGA (AccessError) devolver un cobro a quien no es Caja, Gerencia, contabilidad o '
                   'administrador (RV8b R9-3: el core la corre con sudo tras mirar solo el ACL); no escribe nada '
                   'propio.',
    ('dcasa_base', 'payment.transaction', 'action_capture'):
        OVERRIDE + ' Solo NIEGA (AccessError) capturar un cobro a quien no es Caja, Gerencia, contabilidad o '
                   'administrador (RV8b R9-3); no escribe nada propio.',
    ('dcasa_base', 'payment.transaction', 'action_void'):
        OVERRIDE + ' Solo NIEGA (AccessError) anular un cobro a quien no es Caja, Gerencia, contabilidad o '
                   'administrador (RV8b R9-3); no escribe nada propio.',
    ('dcasa_base', 'payment.transaction', 'create'):
        OVERRIDE + ' Solo NIEGA (AccessError) crear una transacción de pago a quien no es Caja, Gerencia, contabilidad '
                   'o administrador (RV8 R8-6); lo del sistema (sudo) pasa; no escribe nada propio.',
    ('dcasa_base', 'account.payment', 'create'):
        OVERRIDE + ' Un cobro de cliente exige Caja, Gerencia o contabilidad (A5); devolverle dinero, Gerencia (A7).',
    ('dcasa_base', 'account.payment', 'write'):
        OVERRIDE + ' Cambiar el monto, el cliente, el diario o el estado de un cobro de cliente: la misma regla.',
    ('dcasa_base', 'account.payment', 'unlink'):
        OVERRIDE + ' Borrar un cobro de cliente: la misma regla (A5, A7); sin sudo().',
    ('dcasa_base', 'account.payment', 'action_post'):
        OVERRIDE + ' Publicar un cobro de cliente: la misma regla (A5, A7); sin sudo().',
    ('dcasa_base', 'account.payment', 'action_draft'):
        OVERRIDE + ' Pasar a borrador un cobro de cliente: la misma regla (A5, A7); sin sudo().',
    ('dcasa_base', 'account.payment', 'action_cancel'):
        OVERRIDE + ' Cancelar un cobro de cliente: la misma regla (A5, A7); sin sudo().',
    ('dcasa_base', 'account.payment', 'get_view'):
        OVERRIDE + ' Solo quita «Nuevo» de las vistas de pagos a quien no registra cobros (la Vendedora); no lee ni '
                   'escribe datos, sin sudo().',
    ('dcasa_base', 'sale.order', 'action_confirm'):
        OVERRIDE + ' Solo vuelve a tomar el costo de cada línea al confirmar (la ganancia de esa venta); corre como el '
                   'usuario, sin sudo().',
    ('dcasa_base', 'product.template', 'create'):
        OVERRIDE + ' Solo le pone al producto nuevo su código público (sorteado, único); sin sudo().',
    ('dcasa_base', 'product.product', 'name_search'):
        OVERRIDE + ' Solo suma al buscador de «Producto» el código público; busca con los permisos de la persona '
                   '(sin sudo) y no devuelve más que el nombre.',
    ('dcasa_base', 'product.template', 'action_dcasa_regenerar_codigo_publico'):
        'Botón: exige base.group_system (administrador) y escritura sobre el producto ANTES de cambiar el código; '
        'deja nota en el historial del producto; sin sudo().',
    **{('dcasa_base', modelo, metodo): COSTO_CERRADO
       for modelo in ('dcasa.costo.cerrado', 'product.template', 'product.product', 'product.supplierinfo',
                      'account.invoice.report')
       for metodo in ('read', 'search_read', 'fields_get')},
    # D1: descuento mayor al tope con la clave de Gerencia (models/descuento_autorizacion.py).
    ('dcasa_base', 'dcasa.descuento.autorizacion', 'action_aprobar'):
        'Botón «Aprobar y aplicar»: exige sales_team.group_sale_manager o administrador en el servidor '
        '(_dcasa_exigir_gerencia) ANTES de aplicar el descuento con sudo.',
    ('dcasa_base', 'dcasa.descuento.autorizacion', 'action_rechazar'):
        'Botón «Rechazar»: exige sales_team.group_sale_manager o administrador en el servidor ANTES del sudo.',
    ('dcasa_base', 'dcasa.descuento.autorizacion', 'action_ver_cotizacion'): ACCION_VENTANA,
    ('dcasa_base', 'dcasa.descuento.pedir', 'action_pedir'):
        ASISTENTE + ' _dcasa_pedir exige que quien pide tenga tope y check_access("write") de la cotización ANTES de '
                    'crear la solicitud con sudo.',
    ('dcasa_base', 'dcasa.descuento.pedir', 'action_aplicar'):
        ASISTENTE + ' _dcasa_usar_clave exige que sea quien pidió, check_access("write") de la cotización, que siga '
                    'vigente y la huella de la clave de Gerencia ANTES de aplicar con sudo; los intentos se cuentan.',
    ('dcasa_base', 'sale.order', 'action_dcasa_pedir_descuento'): ACCION_VENTANA,
    ('website_dcasa', 'sale.order', 'action_dcasa_apartar'): SIN_SUDO,
    ('website_dcasa', 'res.config.settings', 'set_values'):
        OVERRIDE + ' res.config.settings es solo de administradores.',
    ('website_dcasa', 'dcasa.resena', 'create'):
        'Bloquea: sin sudo lanza AccessError (las opiniones las crea solo Mi cuenta, ya comprobada la compra pagada).',
    ('website_dcasa', 'dcasa.resena', 'write'):
        'Bloquea: sin sudo lanza UserError (lo que dijo el cliente no se cambia; el estado, solo con sus botones).',
    ('website_dcasa', 'dcasa.resena', 'unlink'):
        OVERRIDE + ' Solo avisa al borde si estaba publicada; borrar lo frena el ACL (solo administrador); sin sudo().',
    ('website_dcasa', 'dcasa.resena', 'action_aprobar'):
        'Botón «Publicar»: exige Gerencia o administrador en el servidor y check_access ANTES del sudo que cambia el '
        'estado (quién y cuándo lo pone el servidor).',
    ('website_dcasa', 'dcasa.resena', 'action_rechazar'):
        'Botón «No publicar»: exige Gerencia o administrador en el servidor y check_access ANTES del sudo que cambia '
        'el estado (quién y cuándo lo pone el servidor).',
    ('website_dcasa', 'ir.qweb.field.image', 'record_to_html'):
        OVERRIDE + ' Solo agrega srcset/sizes/width/height/loading a la <img>; sin sudo().',
    ('website_dcasa', 'ir.qweb.field.image_url', 'record_to_html'):
        OVERRIDE + ' Hereda la anterior (image_url extiende image); sin sudo().',
    # --- dcasa_catalogo -----------------------------------------------------------------
    ('dcasa_catalogo', 'sale.order', 'action_dcasa_whatsapp'): SIN_SUDO,
    ('dcasa_catalogo', 'sale.order', 'action_confirm'):
        OVERRIDE + ' Solo agrega que un combo sin sus piezas no se confirma y que lo apartado para otros pedidos no se '
                   'vende (2026-12-18); corre como el usuario. Con sudo() solo LEE el estado de los pagos del pedido '
                   'y las existencias; no escribe nada.',
    ('dcasa_catalogo', 'account.move', 'action_post'):
        OVERRIDE + ' Solo agrega que una factura suelta (sin pedido) no se publica si se lleva lo apartado para otros '
                   'pedidos (2026-12-18); corre como el usuario. Con sudo() solo LEE las existencias; no escribe nada.',
    # Combos cama + colchón que se arman en la venta (2026-10-22): el panel «Armar combo» corre como el usuario, sin
    # sudo: check_access('read'/'write') de la cotización ANTES de leer o escribir (la vendedora, solo lo suyo), y las
    # líneas se crean con el ORM (tope de descuento incluido). Solo lee productos a la venta.
    ('dcasa_catalogo', 'sale.order', 'action_dcasa_armar_combo'):
        'Botón: check_access("write") y que sea una cotización; solo devuelve la acción del panel. ' + SIN_SUDO,
    ('dcasa_catalogo', 'sale.order.line', 'action_dcasa_armar_combo'):
        'Botón de la lista de líneas: abre el panel de la cotización del contexto, con las mismas comprobaciones. '
        + SIN_SUDO,
    ('dcasa_catalogo', 'sale.order', 'dcasa_combo_panel'): 'API del panel: check_access("read"). ' + SIN_SUDO,
    ('dcasa_catalogo', 'sale.order', 'dcasa_combo_camas'): 'API del panel: check_access("read"). ' + SIN_SUDO,
    ('dcasa_catalogo', 'sale.order', 'dcasa_combo_colchones'): 'API del panel: check_access("read"). ' + SIN_SUDO,
    ('dcasa_catalogo', 'sale.order', 'dcasa_combo_agregar'):
        'API del panel: check_access("write"), solo cotizaciones; líneas por el ORM con el tope. ' + SIN_SUDO,
    ('dcasa_catalogo', 'sale.order', 'dcasa_combo_cambiar'):
        'API del panel: check_access("write"), solo cotizaciones y líneas de esa cotización. ' + SIN_SUDO,
    ('dcasa_catalogo', 'sale.order', 'dcasa_combo_quitar'):
        'API del panel: check_access("write"), solo cotizaciones y líneas de esa cotización. ' + SIN_SUDO,
    ('dcasa_catalogo', 'sale.order.line', 'create'):
        OVERRIDE + ' Solo quita de lo que llega los campos que pone el emparejamiento (CAMPOS_DEL_SISTEMA); '
        'sin sudo().',
    ('dcasa_catalogo', 'sale.order.line', 'write'):
        OVERRIDE + ' Solo vuelve a emparejar camas y colchones (y su precio) de la misma venta; los campos que pone el '
        'emparejamiento no se guardan desde afuera; sin sudo() (salvo la copia de una línea de camas que se parte, ya '
        'con el permiso de escribir la cotización y con valores del sistema).',
    ('dcasa_catalogo', 'sale.order.line', 'unlink'):
        OVERRIDE + ' Antes de quitar una cama, su colchón vuelve a su precio normal; sin sudo().',
    ('dcasa_catalogo', 'product.template', 'create'):
        OVERRIDE + ' Agrega que los colchones por cama solo los pone Gerencia y pone el nombre en MAYÚSCULAS (F5); '
                   'sin sudo().',
    ('dcasa_catalogo', 'product.template', 'write'):
        OVERRIDE + ' Agrega que cama/colchón y colchones por cama solo los cambia Gerencia y pone el nombre en '
                   'MAYÚSCULAS (F5); sin sudo().',
    ('dcasa_catalogo', 'product.product', 'create'):
        OVERRIDE + ' Agrega que el precio en combo solo lo pone Gerencia; sin sudo().',
    ('dcasa_catalogo', 'product.product', 'write'):
        OVERRIDE + ' Agrega que el precio en combo y la medida solo los cambia Gerencia; sin sudo().',
    ('dcasa_catalogo', 'product.template', 'action_dcasa_precios_combo'): ACCION_VENTANA,
    # Combo de la campaña por cama y «Poner precios de hoy» (2026-12-09, dcasa_catalogo/models/precios_de_hoy.py).
    ('dcasa_catalogo', 'dcasa.campana', 'action_empezar_de_cero'):
        'Extiende el botón de website_dcasa (misma superficie): también borra el combo de la campaña de cada cama; '
        'exige quien cambia precios (_exigir_precios) ANTES de escribir los productos, sin sudo().',
    ('dcasa_catalogo', 'sale.order', 'action_dcasa_precios_de_hoy'):
        'Botón: check_access("write") de la cotización ANTES de nada; solo baja (si el total no baja, se deshace). El '
        'único sudo() escribe la fecha del precio (= ahora) en líneas de ESA cotización; el precio lo pone el ORM '
        'con el tope del pedido.',
    # F5: nombres en MAYÚSCULAS y productos repetidos (dcasa_catalogo/models/nombres_productos.py y siguientes).
    ('dcasa_catalogo', 'dcasa.producto.mayusculas', 'default_get'):
        OVERRIDE + ' Arma la vista previa; exige Gerencia (product.group_product_manager) o administrador.',
    ('dcasa_catalogo', 'dcasa.producto.mayusculas', 'action_aplicar'):
        ASISTENTE + ' (product.group_product_manager). Exige Gerencia o administrador y escribe con los permisos de '
                    'la persona, sin sudo().',
    ('dcasa_catalogo', 'dcasa.producto.repetido', 'action_ver'):
        'Vista SQL de solo lectura (ACL de Gerencia); exige Gerencia o administrador y solo devuelve una acción.',
    ('dcasa_catalogo', 'dcasa.producto.repetido', 'action_unir'):
        'Exige Gerencia o administrador; solo abre el asistente de unir (no une nada).',
    ('dcasa_catalogo', 'dcasa.producto.unir', 'action_cambiar'):
        ASISTENTE + ' (product.group_product_manager). Solo intercambia los dos productos del asistente.',
    ('dcasa_catalogo', 'dcasa.producto.unir', 'action_unir'):
        ASISTENTE + ' (product.group_product_manager). Exige Gerencia o administrador y que no haya nada a medias '
                    'ANTES de mover existencias (ajustes de inventario de Gerencia) y archivar; el sudo solo busca '
                    'lo que hay que pasar (precios de proveedor, combos, reglas de tarifa, premios).',
    # --- dcasa_contabilidad --------------------------------------------------------------
    ('dcasa_contabilidad', 'dcasa.importar.extracto', 'action_importar'): ASISTENTE + ' (account.group_account_user)',
    ('dcasa_abonos', 'account.move', 'action_dcasa_abono_whatsapp'):
        'Botón «WhatsApp» de Abonos por vencer: check_access("read") de la factura y solo devuelve un enlace de '
        'WhatsApp con el texto; no escribe nada ni usa sudo().',
    ('dcasa_contabilidad', 'dcasa.saldos.centavos', 'action_cerrar'):
        ASISTENTE + ' (account.group_account_user). Además exige Gerencia o contabilidad en el servidor; sin sudo(): '
                    'crea y cruza el asiento de redondeo con los permisos de la persona.',
    ('dcasa_contabilidad', 'dcasa.saldos.centavos', 'default_get'):
        OVERRIDE + ' Arma la vista previa de saldos de centavos; exige Gerencia o contabilidad; sin sudo().',
    ('dcasa_contabilidad', 'dcasa.presupuesto', 'action_aprobar'): SIN_SUDO,
    ('dcasa_contabilidad', 'dcasa.presupuesto', 'action_cerrar'): SIN_SUDO,
    ('dcasa_contabilidad', 'dcasa.presupuesto', 'action_borrador'): SIN_SUDO,
    ('dcasa_contabilidad', 'dcasa.presupuesto', 'action_ver_apuntes'): ACCION_VENTANA,
    ('dcasa_contabilidad', 'dcasa.presupuesto.linea', 'action_ver_apuntes'): ACCION_VENTANA,
    ('dcasa_contabilidad', 'dcasa.reporte.contable', 'obtener'):
        'Único punto de entrada de los reportes: exige account.group_account_readonly (C-07).',
    ('dcasa_contabilidad', 'dcasa.reporte.contable', 'periodos'): 'Solo atajos de fechas; no lee apuntes.',
    ('dcasa_contabilidad', 'account.journal', 'open_action'): OVERRIDE + ' Solo devuelve la acción.',
    ('dcasa_contabilidad', 'dcasa.conciliacion', 'diarios'): CONTADOR,
    ('dcasa_contabilidad', 'dcasa.conciliacion', 'pendientes'): CONTADOR,
    ('dcasa_contabilidad', 'dcasa.conciliacion', 'candidatos'): CONTADOR,
    ('dcasa_contabilidad', 'dcasa.conciliacion', 'cuentas_rapidas'): CONTADOR,
    ('dcasa_contabilidad', 'dcasa.conciliacion', 'conciliar'): CONTADOR,
    ('dcasa_contabilidad', 'dcasa.conciliacion', 'automatico'): CONTADOR,
    ('dcasa_contabilidad', 'dcasa.conciliacion', 'deshacer'): CONTADOR,
    ('dcasa_contabilidad', 'dcasa.conciliacion', 'reglas'): CONTADOR,
    ('dcasa_contabilidad', 'dcasa.conciliacion', 'aplicar_regla'): CONTADOR,
    ('dcasa_contabilidad', 'dcasa.conciliacion', 'pagos_por_cruzar'): CONTADOR,
    ('dcasa_contabilidad', 'dcasa.conciliacion', 'cruzar_pago'): CONTADOR,
    ('dcasa_contabilidad', 'dcasa.cierre.mes', 'create'): OVERRIDE + ' Normaliza el mes y arma la lista; sin sudo.',
    ('dcasa_contabilidad', 'dcasa.cierre.mes', 'write'): OVERRIDE + ' Impide mover un mes cerrado; sin sudo.',
    ('dcasa_contabilidad', 'dcasa.cierre.mes', 'action_revisar'): SIN_SUDO,
    ('dcasa_contabilidad', 'dcasa.cierre.mes', 'action_cerrar'):
        'Botón: exige account.group_account_manager ANTES de escribir la fecha de bloqueo de la empresa con sudo.',
    ('dcasa_contabilidad', 'dcasa.cierre.mes', 'action_reabrir'):
        'Botón: exige account.group_account_manager y motivo ANTES de bajar la fecha de bloqueo con sudo.',
    ('dcasa_contabilidad', 'dcasa.cierre.mes.paso', 'action_ver'): ACCION_VENTANA,
    # --- dcasa_meta_catalogo (catálogo para Meta, apagado de fábrica) ----------------------------------------
    ('dcasa_meta_catalogo', 'product.feed', 'write'):
        OVERRIDE + ' Solo impide convertir un catálogo de Meta en otro tipo y un token débil; sin sudo(). El ACL deja '
                   'escribir solo a Gerencia y administradores.',
    ('dcasa_meta_catalogo', 'product.feed', 'action_dcasa_meta_nueva_direccion'):
        'Botón «Cambiar la dirección secreta»: exige sales_team.group_sale_manager o base.group_system en el servidor '
        '(_dcasa_meta_exigir_gerencia); escribe el token nuevo con los permisos de la persona, sin sudo(), y no lo '
        'anota en el historial.',
    ('dcasa_meta_catalogo', 'dcasa.meta.campana', 'create'):
        OVERRIDE + ' Solo calcula el código para Meta a partir del nombre; sin sudo(). El ACL deja crear solo a '
                   'Gerencia y administradores.',
    ('dcasa_meta_catalogo', 'product.feed', 'action_dcasa_meta_ver_fuera'):
        'Botón «Ver los que quedan fuera»: exige Gerencia o administrador en el servidor ANTES del sudo() con que '
        'reparte los productos; solo devuelve una acción de ventana con los ids.',
    # --- dcasa_meta_eventos ---------------------------------------------------------------
    ('dcasa_meta_eventos', 'res.config.settings', 'set_values'):
        OVERRIDE + ' Valida las compuertas de Meta (ID, sección de privacidad publicada, token) ANTES de guardar y '
                   'después solo enciende el aviso de cookies y marca las páginas del borde; res.config.settings es '
                   'solo de administradores.',
    ('dcasa_meta_eventos', 'res.config.settings', 'action_dcasa_meta_enviar_prueba'):
        'Exige base.group_system en el servidor (también con ids=[]); manda UN evento de prueba con el código de '
        'prueba y sin datos de personas; el token nunca sale en la respuesta.',
    ('dcasa_meta_eventos', 'dcasa.meta.evento', 'action_dcasa_meta_reintentar'):
        'Botón «Reintentar ahora»: exige Gerencia o administrador en el servidor ANTES del sudo; solo vuelve a poner '
        'en la cola lo que tiene error (no revive lo omitido, descartado ni cancelado).',
    ('dcasa_meta_eventos', 'res.partner', 'action_dcasa_meta_retirar_consentimiento'):
        'Botón «Retirar consentimiento»: exige Gerencia o administrador en el servidor ANTES del sudo que borra el '
        'consentimiento y cancela lo pendiente de esa persona.',
    ('dcasa_meta_eventos', 'res.partner', 'write'):
        OVERRIDE + ' Solo IMPIDE escribir a mano (sin sudo) los campos del consentimiento de Meta.',
    ('dcasa_meta_eventos', 'res.partner', 'create'):
        OVERRIDE + ' Solo IMPIDE crear una ficha con el consentimiento de Meta escrito a mano.',
    ('dcasa_meta_eventos', 'account.move', 'button_draft'):
        OVERRIDE + ' Comprueba check_access("write") antes de cancelar con sudo lo pendiente de Meta de la factura.',
    ('dcasa_meta_eventos', 'account.move', 'button_cancel'):
        OVERRIDE + ' Comprueba check_access("write") antes de cancelar con sudo lo pendiente de Meta de la factura.',
    ('dcasa_meta_eventos', 'website', 'write'):
        OVERRIDE + ' Si cambia el aviso de cookies marca «regenerar todo» del borde; sin sudo.',
    # --- dcasa_migracion ----------------------------------------------------------------
    ('dcasa_migracion', 'dcasa.migracion.carga', 'action_revisar'):
        ASISTENTE + ' (base.group_system); además exige administrador en el servidor (_exigir_administrador) y '
        'el ensayo se deshace por completo.',
    ('dcasa_migracion', 'dcasa.migracion.carga', 'action_cargar'):
        ASISTENTE + ' (base.group_system); además exige administrador en el servidor (_exigir_administrador) y '
        'haber revisado antes los mismos archivos.',
    # --- dcasa_nomina -------------------------------------------------------------------
    ('dcasa_nomina', 'dcasa.nomina.config', 'action_abrir'):
        ACCION_VENTANA + ' Exige leer la configuración (grupo Nómina).',
    ('dcasa_nomina', 'dcasa.nomina.parametros', 'action_validar'): NOMINA_BOTON,
    ('dcasa_nomina', 'dcasa.nomina.parametros', 'action_reabrir'): NOMINA_BOTON,
    ('dcasa_nomina', 'dcasa.nomina.parametros', 'create'): OVERRIDE + ' Una copia nunca nace validada.',
    ('dcasa_nomina', 'dcasa.nomina.parametros', 'write'): NOMINA_BLOQUEO,
    ('dcasa_nomina', 'dcasa.nomina.isr.tramo', 'create'): NOMINA_BLOQUEO,
    ('dcasa_nomina', 'dcasa.nomina.isr.tramo', 'write'): NOMINA_BLOQUEO,
    ('dcasa_nomina', 'dcasa.nomina.isr.tramo', 'unlink'): NOMINA_BLOQUEO,
    ('dcasa_nomina', 'dcasa.nomina.planilla', 'action_calcular'): NOMINA_BOTON,
    ('dcasa_nomina', 'dcasa.nomina.planilla', 'action_confirmar'): NOMINA_BOTON,
    ('dcasa_nomina', 'dcasa.nomina.planilla', 'action_pagar'): NOMINA_BOTON,
    ('dcasa_nomina', 'dcasa.nomina.planilla', 'action_borrador'): NOMINA_BOTON,
    ('dcasa_nomina', 'dcasa.nomina.planilla', 'action_cancelar'): NOMINA_BOTON,
    ('dcasa_nomina', 'dcasa.nomina.planilla', 'write'):
        'Bloquea: el estado solo cambia con los botones y una planilla confirmada no cambia de periodo; sin sudo.',
    ('dcasa_nomina', 'dcasa.nomina.linea', 'create'):
        'Bloquea: no se agregan colaboradores a una planilla confirmada; sin sudo.',
    ('dcasa_nomina', 'dcasa.nomina.linea', 'write'):
        'Bloquea: una línea confirmada no cambia y el pago solo se anota con «Pagar»; sin sudo.',
    ('dcasa_nomina', 'dcasa.nomina.vacacion', 'action_confirmar'): SIN_SUDO,
    ('dcasa_nomina', 'dcasa.nomina.vacacion', 'action_cancelar'): SIN_SUDO,
    ('dcasa_nomina', 'dcasa.nomina.vacacion', 'action_borrador'): SIN_SUDO,
    ('dcasa_nomina', 'dcasa.nomina.liquidacion', 'action_calcular'): NOMINA_BOTON,
    ('dcasa_nomina', 'dcasa.nomina.liquidacion', 'action_revisar'): NOMINA_BOTON,
    ('dcasa_nomina', 'dcasa.nomina.liquidacion', 'action_borrador'): NOMINA_BOTON,
    ('dcasa_nomina', 'dcasa.nomina.reembolso', 'action_enviar'): NOMINA_REEMBOLSO,
    ('dcasa_nomina', 'dcasa.nomina.reembolso', 'action_aprobar'): NOMINA_REEMBOLSO,
    ('dcasa_nomina', 'dcasa.nomina.reembolso', 'action_rechazar'): NOMINA_REEMBOLSO,
    ('dcasa_nomina', 'dcasa.nomina.reembolso', 'action_borrador'): NOMINA_REEMBOLSO,
    ('dcasa_nomina', 'dcasa.nomina.reembolso', 'create'):
        'Bloquea: el colaborador solo registra a su nombre y no pone estado ni aprobación; la foto sin dueño se '
        'le asigna con sudo solo si la subió él.',
    ('dcasa_nomina', 'dcasa.nomina.reembolso', 'write'):
        'Bloquea: el colaborador solo edita su borrador; estado y aprobación solo por los botones (sudo).',
    # --- dcasa_consolidacion (estados financieros de varias empresas) -----------------------------
    # El motor (dcasa.consolidacion.motor) es todo privado: solo lo llaman los botones de abajo.
    ('dcasa_consolidacion', 'dcasa.consolidacion', 'create'):
        OVERRIDE + ' Bloquea estado, advertencias y líneas puestos a mano (solo «Calcular» los pone); sin sudo.',
    ('dcasa_consolidacion', 'dcasa.consolidacion', 'write'):
        OVERRIDE + ' Bloquea estado, advertencias y líneas puestos a mano, y cambiar empresas, reporte o fechas de '
                   'una consolidación ya calculada; sin sudo.',
    ('dcasa_consolidacion', 'dcasa.consolidacion', 'action_calcular'):
        'Botón: exige account.group_account_user ANTES de calcular; lee los apuntes con los permisos de la persona '
        '(sin sudo) y solo escribe con sudo las líneas ya calculadas.',
    ('dcasa_consolidacion', 'dcasa.consolidacion', 'action_borrador'):
        'Botón: exige account.group_account_user y escritura sobre el registro ANTES de soltar las líneas con sudo.',
    ('dcasa_consolidacion', 'dcasa.consolidacion', 'action_ver_pivote'):
        ACCION_VENTANA + ' Comprueba check_access("read") antes.',
    ('dcasa_consolidacion', 'dcasa.consolidacion.mapa', 'create'):
        OVERRIDE + ' Solo quita espacios del código consolidado; sin sudo (ACL: contador).',
    ('dcasa_consolidacion', 'dcasa.consolidacion.mapa', 'write'):
        OVERRIDE + ' Solo quita espacios del código consolidado; sin sudo (ACL: contador).',
    # --- dcasa_contactos -------------------------------------------------------------------
    ('dcasa_contactos', 'dcasa.contacto.duplicado', 'action_ver'):
        ACCION_VENTANA + ' Solo lee las fichas de la fila (ACL: Gerencia).',
    ('dcasa_contactos', 'dcasa.contacto.duplicado', 'action_fusionar'):
        ACCION_VENTANA + ' Solo abre «Revisar y unir» (exige Gerencia en el servidor); no une ni escribe nada aquí.',
    # Repetidos (2026-12-12): cada botón de «Revisar y unir» exige Gerencia o administrador en el servidor ANTES de
    # tocar
    # nada y es de una persona a la vez; unir usa el fusionador de Odoo con todas sus reglas; el historial es un libro.
    ('dcasa_contactos', 'dcasa.contacto.revision', 'action_unir'):
        ASISTENTE + ' Exige Gerencia en el servidor (exigir_gerencia, AccessError) ANTES de cualquier cosa; une con el '
                    'fusionador de Odoo como el usuario (sus reglas y permisos); el único sudo() escribe el historial.',
    ('dcasa_contactos', 'dcasa.contacto.revision', 'action_archivar'):
        ASISTENTE + ' Exige Gerencia y un motivo en el servidor ANTES de tocar nada; solo archiva fichas vacías (sin '
                    'historia ni programa) y nunca borra; el sudo() solo archiva, anota y escribe el historial.',
    ('dcasa_contactos', 'dcasa.contacto.revision', 'action_no_son_iguales'):
        ASISTENTE + ' Exige Gerencia y un motivo en el servidor; solo escribe una fila del historial (sudo()).',
    ('dcasa_contactos', 'dcasa.contacto.limpieza', 'write'): 'Bloquea: el historial de limpieza no se edita.',
    ('dcasa_contactos', 'dcasa.contacto.limpieza', 'unlink'): 'Bloquea: el historial de limpieza no se borra.',
    ('dcasa_contactos', 'res.partner', 'create'):
        OVERRIDE + ' Solo agrega el candado de duplicados (sudo para buscar, nunca para escribir).',
    ('dcasa_contactos', 'res.partner', 'write'):
        OVERRIDE + ' Solo agrega el candado de duplicados (sudo para buscar, nunca para escribir).',
    ('dcasa_contactos', 'base.partner.merge.automatic.wizard', 'action_start_automatic_process'):
        OVERRIDE + ' Exige base.group_system en el servidor antes de fusionar en masa; sin sudo().',
    ('dcasa_contactos', 'base.partner.merge.automatic.wizard', 'action_update_all_process'):
        OVERRIDE + ' Exige base.group_system en el servidor antes de fusionar en masa; sin sudo().',
    ('dcasa_contactos', 'base.partner.merge.automatic.wizard', 'parent_migration_process_cb'):
        OVERRIDE + ' Exige base.group_system en el servidor antes de tocar los padres de los contactos; sin sudo().',
    ('dcasa_contactos', 'res.partner', 'action_dcasa_es_la_misma_persona'):
        'Botón «Es la misma persona» (compra web sin cuenta): exige sales_team.group_sale_salesman en el servidor '
        'antes del sudo(); solo quita la marca de un contacto que la tiene y deja nota en las dos fichas.',
    ('dcasa_contactos', 'res.partner', 'address_get'):
        OVERRIDE + ' El mismo recorrido de base sin sudo(); solo no sube ni baja entre una ficha y el contacto de una '
                   'compra web sin cuenta (devuelve ids que quien llama ya podía leer).',
    ('dcasa_contactos', 'res.users', 'create'): OVERRIDE + ' Solo crea el usuario sin el candado de su contacto.',
    ('dcasa_contactos', 'res.company', 'create'): OVERRIDE + ' Solo crea la empresa sin el candado de su contacto.',
    ('dcasa_contactos', 'res.partner', 'default_get'):
        OVERRIDE + ' Sin sudo; solo para el equipo: pasa el nombre por defecto que parece un celular, una cédula o un '
                   'correo a su campo (lo buscado antes de «Crear y editar»).',
    # --- dcasa_barras -------------------------------------------------------------------------
    ('dcasa_barras', 'dcasa.barras', 'buscar'):
        'API del Escáner: exige stock.group_stock_user en el servidor ANTES de leer; no devuelve costos; sin sudo.',
    ('dcasa_barras', 'dcasa.barras', 'buscar_por_nombre'):
        'API del Escáner: exige stock.group_stock_user en el servidor ANTES de buscar; sin sudo.',
    ('dcasa_barras', 'dcasa.barras', 'ficha'):
        'API del Escáner: exige stock.group_stock_user en el servidor y lectura del producto; sin sudo.',
    ('dcasa_barras', 'dcasa.barras', 'contar'):
        'API del Escáner: exige stock.group_stock_manager (Gerencia) en el servidor ANTES de escribir; valida cada '
        'argumento y usa el Inventario físico de Odoo con los permisos de la persona (sin sudo).',
    ('dcasa_barras', 'dcasa.barras', 'cambiar_precio'):
        'API del Escáner: exige la regla de precios de dcasa_base (Gerencia: product.group_product_manager) en el '
        'servidor ANTES de escribir; valida el precio, rechaza variantes y escribe con los permisos de la persona.',
    ('dcasa_barras', 'dcasa.barras', 'etiqueta'):
        'API del Escáner › Asignar: exige stock.group_stock_manager y product.group_product_manager en el servidor '
        'ANTES de leer; solo lee con los permisos de la persona (sin sudo).',
    ('dcasa_barras', 'dcasa.barras', 'asignar_etiqueta'):
        'API del Escáner › Asignar: exige stock.group_stock_manager y product.group_product_manager en el servidor '
        'ANTES de escribir; el producto se escribe con los permisos de la persona (sin sudo); el único sudo es leer '
        'si un empaque ya usa el código y escribir el historial, después de comprobar el permiso; tomar una etiqueta '
        'ajena o retirada exige que la persona haya visto su estado actual.',
    ('dcasa_barras', 'dcasa.barras', 'quitar_etiqueta'):
        'API del Escáner › Asignar: exige stock.group_stock_manager y product.group_product_manager en el servidor '
        'ANTES de escribir; el producto se escribe con los permisos de la persona; solo el historial usa sudo.',
    ('dcasa_barras', 'product.product', 'write'):
        OVERRIDE + ' Solo anota en el historial de etiquetas (con sudo, sin cambiar permisos ni valores) cuando cambia '
                   'el código de barras.',
    ('dcasa_barras', 'product.product', 'unlink'):
        OVERRIDE + ' Solo anota en el historial de etiquetas el código del producto que se elimina; no cambia '
                   'permisos.',
    ('dcasa_barras', 'dcasa.barras.etiqueta', 'write'): 'Bloquea: el historial de etiquetas no se edita.',
    ('dcasa_barras', 'dcasa.barras.etiqueta', 'unlink'): 'Bloquea: el historial de etiquetas no se borra.',
    ('dcasa_barras', 'dcasa.barras.asignacion', 'action_revisar'):
        'Botón: exige stock.group_stock_manager y escritura sobre el registro; no cambia productos (la lista de '
        'líneas la arma con sudo, solo con lo que ya leyó).',
    ('dcasa_barras', 'dcasa.barras.asignacion', 'action_aplicar'):
        'Botón: exige stock.group_stock_manager y product.group_product_manager y escritura sobre el registro; vuelve '
        'a comprobar cada producto y nunca pisa un código existente; el producto se escribe con los permisos de la '
        'persona (sin sudo; solo las líneas de la lista se escriben con sudo).',
    ('dcasa_barras', 'dcasa.barras.asignacion', 'action_deshacer'):
        'Botón: exige stock.group_stock_manager y escritura sobre el registro; quita solo lo que sigue igual a lo '
        'asignado.',
    ('dcasa_barras', 'dcasa.bodega', 'pendientes'):
        'API del panel de Bodega: exige stock.group_stock_user en el servidor ANTES de leer; las entregas se buscan '
        'con los permisos de la persona; el único sudo lee del pedido su número, método de entrega, si lleva flete y '
        'si está pagado (sí o no, sin montos).',
    ('dcasa_barras', 'dcasa.bodega', 'abrir'):
        'API del panel de Bodega: exige stock.group_stock_user y lectura de la entrega (check_access) en el servidor; '
        'solo salidas; el único sudo es el del pedido (número, método de entrega, flete, pagado sí o no).',
    ('dcasa_barras', 'dcasa.bodega', 'leer'):
        'API del panel de Bodega: exige stock.group_stock_user ANTES de leer; el QR de un documento se abre con los '
        'permisos de quien escanea (dcasa.documento, el mismo control del Escáner); las entregas y productos se buscan '
        'con los permisos de la persona (sin sudo; el pedido de una factura solo da los ids de sus entregas).',
    ('dcasa_barras', 'dcasa.bodega', 'validar'):
        'API del panel de Bodega: exige stock.group_stock_user y escritura de la entrega (check_access) en el '
        'servidor; revisa cada renglón y cantidad (nunca más de lo pedido) y valida con button_validate de Odoo con '
        'los permisos de la persona (sin sudo): Odoo registra quién validó.',
    # --- dcasa_marketing (fotos del producto y Marketing, 2026-10-22) ---------------------------
    ('dcasa_marketing', 'product.template', 'dcasa_fotos'):
        'Lectura: exige usuario interno y check_access("read") del producto ANTES del sudo, que solo lee sus fotos '
        'extra (sin videos) y la versión (checksum) de sus adjuntos; no escribe.',
    ('dcasa_marketing', 'product.template', 'dcasa_fotos_subir'): FOTOS_EDITAR,
    ('dcasa_marketing', 'product.template', 'dcasa_fotos_reemplazar'): FOTOS_EDITAR,
    ('dcasa_marketing', 'product.template', 'dcasa_fotos_ordenar'): FOTOS_EDITAR,
    ('dcasa_marketing', 'product.template', 'dcasa_fotos_principal'): FOTOS_EDITAR,
    ('dcasa_marketing', 'product.template', 'dcasa_fotos_quitar'): FOTOS_EDITAR,
    ('dcasa_marketing', 'product.template', 'dcasa_fotos_girar'): FOTOS_EDITAR,
    ('dcasa_marketing', 'product.template', 'dcasa_fotos_recortar'): FOTOS_EDITAR,
    ('dcasa_marketing', 'dcasa.marketing', 'datos'): MARKETING_LECTURA,
    ('dcasa_marketing', 'dcasa.marketing', 'buscar_fotos'): MARKETING_LECTURA,
    ('dcasa_marketing', 'dcasa.rotacion', 'datos'):
        'Lectura: exige Gerencia (ventas administrador), administrador o el rol Marketing en el servidor (_exigir, '
        'AccessError) ANTES de leer; las ventas, llegadas y pedidos se leen con sudo solo después de eso; el dinero '
        '(costos, capital, márgenes y la simulación de rebaja) solo sale para Gerencia y administradores; no escribe.',
    ('dcasa_marketing', 'dcasa.movimiento_productos', 'datos'):
        'Lectura: exige Gerencia (ventas administrador), administrador o el rol Marketing en el servidor (_exigir, '
        'AccessError) ANTES de leer; las ventas se leen con sudo solo después de eso; el dinero (lo vendido en $ y el '
        'capital parado) solo sale para Gerencia y administradores; las fechas se validan (sin futuro, sin cruzarse, '
        'máximo 366 días); no escribe.',
    ('dcasa_marketing', 'dcasa.marketing', 'accion_productos'):
        'Exige Gerencia (ventas administrador), administrador o el rol Marketing en el servidor (_exigir, '
        'AccessError); valida los ids y solo devuelve la acción de ventana de Productos con ese filtro; no lee ni '
        'escribe datos, sin sudo().',
    # --- dcasa_fe_pa (factura electrónica DGI) ------------------------------------------------
    ('dcasa_fe_pa', 'dcasa.fe.documento', 'action_procesar'):
        'Botón: exige account.group_account_invoice antes del sudo (envía al PAC).',
    ('dcasa_fe_pa', 'dcasa.fe.documento', 'action_reintentar'):
        'Botón: exige account.group_account_invoice antes del sudo (regenera un rechazado).',
    ('dcasa_fe_pa', 'dcasa.fe.documento', 'action_anular'): ACCION_VENTANA + ' El asistente exige Facturación.',
    ('dcasa_fe_pa', 'dcasa.fe.documento', 'write'):
        'Bloquea: número, punto, tipo y factura no cambian; un autorizado solo pasa a anulado (ACL solo lectura).',
    ('dcasa_fe_pa', 'dcasa.fe.documento', 'unlink'): 'Bloquea: los documentos electrónicos no se borran.',
    ('dcasa_fe_pa', 'dcasa.fe.intento', 'write'): 'Bloquea: el histórico de intentos no se edita.',
    ('dcasa_fe_pa', 'dcasa.fe.intento', 'unlink'): 'Bloquea: el histórico de intentos no se borra.',
    ('dcasa_fe_pa', 'dcasa.fe.anular.wizard', 'action_confirmar'):
        ASISTENTE + ' (Facturación); además exige account.group_account_invoice antes del sudo.',
    ('dcasa_fe_pa', 'account.move', 'button_draft'):
        OVERRIDE + ' Solo agrega el bloqueo si la factura ya existe ante la DGI; lee con sudo, no escribe.',
    ('dcasa_fe_pa', 'account.move', 'button_cancel'):
        OVERRIDE + ' Solo agrega el bloqueo si la factura ya existe ante la DGI; lee con sudo, no escribe.',
    ('dcasa_fe_pa', 'account.move', 'action_l10n_pa_fe_procesar'):
        'Delega en dcasa.fe.documento.action_procesar, que exige account.group_account_invoice.',
    # --- dcasa_interfaz -----------------------------------------------------------------
    ('dcasa_interfaz', 'dcasa.tablero', 'obtener_datos'):
        SIN_SUDO + ' Cada bloque del tablero pregunta has_access antes de leer.',
    ('dcasa_interfaz', 'dcasa.tablero', 'ventas_del_periodo'):
        'Lectura. Pregunta has_access de pedidos; quien vende sin controlar ve solo lo suyo (sus pedidos), y la '
        'ganancia solo sale con el grupo de Gerencia o de administrador (la lee con sudo ya comprobado ese grupo). '
        'Valida la base («facturado»/«con_abonos»/«completadas») y rechaza con AccessError un «vendedor» ajeno a quien '
        'no es Gerencia ni administrador, ANTES de leer. Las facturas las suma con sudo filtrado a out_invoice/'
        'out_refund; la lista que abre la ve cada quien con sus permisos.',
    ('dcasa_interfaz', 'dcasa.tablero', 'grafica_de_ventas'):
        'Lectura de las barras de la semana y lo más vendido del panel completo: AccessError a quien vende sin '
        'controlar la tienda (o no ve pedidos) ANTES de leer; valida la base y la vendedora como ventas_del_periodo. '
        'Suma facturas con sudo filtrado a out_invoice/out_refund; devuelve solo totales por día y productos.',
    # Compras › Reponer (2026-10-22): cada uno exige Gerencia o administrador en el servidor (_exigir_gerencia,
    # AccessError) ANTES de leer con sudo, siempre filtrado a las empresas de quien mira.
    ('dcasa_interfaz', 'dcasa.reponer', 'obtener'):
        'Lectura de la pantalla Reponer: exige Gerencia o administrador ANTES de leer; valida meses (1 a 12), reserva '
        '(0 a 12) y el proveedor; devuelve solo cifras por producto y por proveedor.',
    ('dcasa_interfaz', 'dcasa.reponer', 'buscar_proveedores'):
        'Buscador de proveedores de Reponer: exige Gerencia o administrador ANTES de leer; el texto se corta a 80 '
        'caracteres y solo se compara (ilike/Python); devuelve a lo sumo 40 fichas (nombre, teléfono, RUC, productos, '
        'última compra, tiempo de llegada).',
    ('dcasa_interfaz', 'dcasa.reponer', 'poner_llegada'):
        'Guarda el tiempo de llegada de un proveedor: exige Gerencia o administrador ANTES del sudo; valida de 1 día '
        'a 24 meses; solo escribe delay y dcasa_llegada_puesta en los precios de ese proveedor de las empresas de '
        'quien mira, y lo anota en su ficha.',
    ('dcasa_interfaz', 'dcasa.tablero', 'comparar_ventas'):
        'Lectura del bloque «Comparar»: exige Gerencia o administrador en el servidor (_exigir_gerencia, AccessError) '
        'ANTES de leer; valida comparación, base, vendedora, mes (uno de los últimos 24), fechas no futuras, '
        '«desde» ≤ «hasta» y hasta un año por rango. Las facturas y conciliaciones las lee con sudo ya comprobado '
        'el grupo; no escribe nada.',
    # «Por día», «Estadísticas» y «Movimientos» (2026-10-22): solo lectura, el grupo exigido ANTES de leer.
    ('dcasa_interfaz', 'dcasa.tablero', 'por_dia'):
        'Lectura del mes día por día: exige Gerencia o administrador en el servidor (_exigir_gerencia, AccessError) '
        'ANTES de leer; valida la base (una de las cuatro), el mes (este o uno de los últimos 24) y la vendedora. Las '
        'facturas las suma con sudo filtrado a out_invoice/out_refund (las mismas de _medir); los pedidos, sin sudo.',
    ('dcasa_interfaz', 'dcasa.tablero', 'ventas_del_dia'):
        'Lectura de lo que se hizo un día: exige Gerencia o administrador (_exigir_gerencia) ANTES de leer; valida la '
        'base, la vendedora y el día (no futuro, de los últimos 24 meses). No escribe nada.',
    ('dcasa_interfaz', 'dcasa.tablero', 'cobros_del_periodo'):
        'Lectura de lo cobrado por forma de pago (con ITBMS) en el día, la semana, la quincena o el mes de un día: '
        'exige Gerencia o administrador (_exigir_gerencia, AccessError) ANTES de leer; valida el periodo (uno de los '
        'cuatro) y la fecha (bien escrita, no futura y de los últimos 24 meses), y recorta el periodo en curso a hoy. '
        'Solo cuenta cobros (los de _dominio_de_cobros) sin sudo y no escribe nada.',
    ('dcasa_interfaz', 'dcasa.tablero', 'estadisticas'):
        'Lectura de las gráficas: exige Gerencia o administrador (_exigir_gerencia) ANTES de leer; valida el periodo '
        '(uno de los botones o un rango de hasta un año, no futuro) y la base. Devuelve solo totales.',
    ('dcasa_interfaz', 'dcasa.tablero', 'opciones_por_dia'):
        'Lectura de las opciones de «Por día» y «Estadísticas» (bases, meses, vendedoras): exige Gerencia o '
        'administrador (_exigir_gerencia) ANTES de leer; no escribe nada.',
    ('dcasa_interfaz', 'dcasa.tablero', 'valor_del_inventario'):
        'Lectura del valor del inventario (al costo y a precio de venta sin ITBMS): exige Gerencia o administrador '
        '(_ve_utilidad, AccessError) ANTES de leer; recién después lee con sudo la valuación de Odoo, las existencias '
        'y los precios. Sin argumentos; no escribe nada.',
    ('dcasa_interfaz', 'dcasa.movimientos', 'movimientos'):
        'Lectura de la línea de tiempo de inventario: exige Gerencia (administra Inventario) o administrador '
        '(_exigir_permiso, AccessError) ANTES de leer con sudo, siempre filtrado a las empresas de quien mira; valida '
        'producto, fechas, tipo y página. No escribe nada.',
    ('dcasa_interfaz', 'dcasa.movimientos', 'buscar_productos'):
        'Lectura: exige Gerencia o administrador (_exigir_permiso) ANTES de buscar con sudo productos de mercancía de '
        'las empresas de quien mira; devuelve nombre, código, código de barras y existencia.',
    ('dcasa_interfaz', 'dcasa.movimientos', 'opciones'):
        'Lectura de los tipos de movimiento para los filtros: exige Gerencia o administrador (_exigir_permiso).',
    ('dcasa_interfaz', 'product.product', 'dcasa_accion_sin_movimiento'):
        'Lectura: exige Gerencia o administrador en el servidor (AccessError si no) y solo devuelve una acción de '
        'ventana con un filtro; no escribe ni usa sudo().',
    ('dcasa_guia', 'dcasa.guia', 'obtener'):
        SIN_SUDO + ' Solo devuelve las tareas de la Guía cuyo menú (y los de arriba) ve quien pregunta; el catálogo '
        'es un archivo del repositorio, sin datos del negocio.',
    ('dcasa_guia', 'dcasa.guia', 'buscar'):
        SIN_SUDO + ' Busca solo entre las tareas que quien pregunta puede abrir; el texto buscado no toca la base.',
    ('dcasa_guia', 'dcasa.guia', 'registrar_uso'):
        SIN_SUDO + ' Anota «+1» solo para quien llama y solo de una tarea que existe y que esa persona puede abrir; '
        'cualquier otra cosa devuelve False sin error. La regla de registro de dcasa.guia.uso deja a cada quien la '
        'suya.',
    ('dcasa_interfaz', 'dcasa.sitio', 'vista_previa'):
        'Solo devuelve la URL pública del sitio (web.base.url, ya visible en cualquier enlace) y su nombre.',
    # El sitio se edita por código (models/sitio.py): solo AGREGAN un bloqueo, nunca un permiso.
    ('dcasa_interfaz', 'ir.ui.view', 'create'): 'Bloquea: ninguna copia por sitio de una plantilla de D\'CASA.',
    ('dcasa_interfaz', 'ir.ui.view', 'write'): 'Bloquea: las plantillas de D\'CASA no se editan desde el panel.',
    ('dcasa_interfaz', 'ir.ui.view', 'unlink'): 'Bloquea: las plantillas de D\'CASA no se borran desde el panel.',
    ('dcasa_interfaz', 'website.page', 'open_website_url'):
        OVERRIDE + ' Devuelve la acción de la vista previa propia con la URL de la página; sin sudo().',
    ('dcasa_interfaz', 'website.page', 'write'):
        'Bloquea: de una página de D\'CASA solo se cambia publicar y SEO; el contenido viene del código.',
    ('dcasa_interfaz', 'res.users', 'create'):
        OVERRIDE + ' Solo deja «Notificación: En Odoo» al usuario interno recién creado, con los mismos permisos de '
        'quien lo crea; sin sudo().',
    # --- dcasa_invoice -------------------------------------------------------------------
    ('dcasa_invoice', 'ir.qweb.field.monetary', 'value_to_html'): OVERRIDE + ' Solo formatea un valor.',
    # Regla «el envío no cuenta para comisión ni meta» (desde 2027-01-01): cada decisión queda en el historial.
    ('dcasa_invoice', 'dcasa.envio.regla', 'create'):
        OVERRIDE + ' Solo Gerencia y administradores guardan una decisión nueva (la fecha de vigencia la pone el '
        'servidor, hacia adelante); sin sudo().',
    ('dcasa_invoice', 'dcasa.envio.regla', 'write'):
        OVERRIDE + ' Una decisión guardada no se edita: solo el sistema corrige su propio rastro; sin sudo().',
    ('dcasa_invoice', 'account.move.line', 'get_section_subtotal'):
        OVERRIDE + ' Solo suma los importes de las piezas del título de un combo; lectura, sin sudo().',
    ('dcasa_invoice', 'account.move.line', 'get_section_total'):
        OVERRIDE + ' Solo suma los importes de las piezas del título de un combo; lectura, sin sudo().',
    # «Imprimir documentos»: el PDF solo sale por /dcasa/paquete.pdf con los permisos de quien lo pide (sin sudo).
    ('dcasa_invoice', 'account.move', 'action_dcasa_imprimir_documentos'):
        ACCION_VENTANA + ' Solo facturas de clientes publicadas; el cuadro corre sin sudo.',
    ('dcasa_invoice', 'sale.order', 'action_dcasa_imprimir_documentos'):
        ACCION_VENTANA + ' Solo facturas de clientes publicadas; el cuadro corre sin sudo.',
    ('dcasa_invoice', 'dcasa.impresion.paquete', 'action_imprimir'):
        ASISTENTE + ' (Facturación o lector contable). Solo devuelve la acción que pide el PDF al servidor.',
    ('dcasa_invoice', 'dcasa.impresion.paquete', 'action_descargar'):
        ASISTENTE + ' (Facturación o lector contable). Solo devuelve la acción que pide el PDF al servidor.',
    ('dcasa_invoice', 'dcasa.impresion.paquete', 'action_cerrar'):
        ASISTENTE + ' (Facturación o lector contable). Solo devuelve la acción de cerrar o la del pago.',
    ('dcasa_invoice', 'account.payment.register', 'action_create_payments'):
        OVERRIDE + ' Solo ofrece el cuadro «Imprimir documentos» si la factura quedó pagada; un fallo no deshace '
        'el pago.',
    ('dcasa_invoice', 'dcasa.facturas.panel', 'obtener_datos'):
        SIN_SUDO + ' Las tarjetas de proveedores solo salen para contabilidad, Gerencia y administradores.',
    ('dcasa_invoice', 'dcasa.facturas.panel', 'abrir'):
        SIN_SUDO + ' Exige contabilidad para proveedores; solo devuelve la acción de la lista con su dominio.',
    ('dcasa_invoice', 'product.product', 'get_product_multiline_description_sale'):
        OVERRIDE + ' Solo quita la referencia del proveedor del nombre de la línea si la empresa lo pide; sin sudo().',
    # --- dcasa_socios -------------------------------------------------------------------
    ('dcasa_socios', 'res.partner', 'create'): OVERRIDE,
    ('dcasa_socios', 'res.partner', 'write'): OVERRIDE,
    ('dcasa_socios', 'res.partner', 'action_dcasa_crear_ficha'): 'Botón: exige sales_team.group_sale_salesman (S-01).',
    ('dcasa_socios', 'res.partner', 'action_dcasa_ver_movimientos'): ACCION_VENTANA,
    ('dcasa_socios', 'res.partner', 'action_dcasa_ajustar'): 'Botón: exige sales_team.group_sale_manager (S-01).',
    ('dcasa_google', 'res.partner', 'action_dcasa_google_codigo'):
        'Botón «Vincular Google» de la ficha: exige Ventas (o Gerencia con «Solo Gerencia da acceso») en el servidor, '
        'antes de cualquier sudo(); el código sale una sola vez y queda la nota con quién lo generó.',
    ('dcasa_google', 'res.partner', 'action_dcasa_google_quitar'):
        'Botón «Quitar Google» de la ficha: exige sales_team.group_sale_manager y deja registro y nota.',
    ('dcasa_google', 'dcasa.google.vinculo', 'write'):
        'Solo BLOQUEA: el registro de Google de una ficha no se edita, con ningún usuario ni con sudo().',
    ('dcasa_google', 'dcasa.google.vinculo', 'unlink'):
        'Solo BLOQUEA: el registro de Google de una ficha no se borra, con ningún usuario ni con sudo().',
    ('dcasa_google', 'res.config.settings', 'get_values'):
        OVERRIDE + ' Solo agrega si ya hay un secreto de Google guardado (nunca el secreto) y la dirección de regreso; '
                   'res.config.settings es solo de administradores.',
    ('dcasa_google', 'res.config.settings', 'set_values'):
        OVERRIDE + ' Guarda el secreto del cliente de Google en el proveedor (campo solo de administradores); '
                   'res.config.settings es solo de administradores.',
    ('dcasa_socios', 'res.partner', 'action_dcasa_reiniciar_pin'):
        'Botón: exige sales_team.group_sale_manager y deja nota en el chatter (S-01).',
    ('dcasa_socios', 'res.partner', 'action_dcasa_desbloquear'):
        'Botón: exige sales_team.group_sale_manager y deja nota en el chatter (S-01). '
        'El login de /socios usa el privado _dcasa_desbloquear.',
    ('dcasa_socios', 'res.partner', 'action_dcasa_suspender'): 'Botón: exige sales_team.group_sale_manager (S-01).',
    ('dcasa_socios', 'res.partner', 'action_dcasa_activar'): 'Botón: exige sales_team.group_sale_manager (S-01).',
    ('dcasa_socios', 'dcasa.canje', 'action_entregar'):
        'Botón: exige sales_team.group_sale_salesman (S-02) y solo entrega premios de producto que no son de la tienda '
        'web (un descuento lo sella la venta que lo cobra).',
    ('dcasa_socios', 'dcasa.canje', 'action_cancelar'):
        'Botón: exige Gerencia (sales_team.group_sale_manager) en el servidor (_exigir_gerencia), como lo muestra la '
        'pantalla.',
    ('dcasa_socios', 'dcasa.compra', 'action_anular'): ACCION_VENTANA + ' El asistente es solo de gerencia.',
    ('dcasa_socios', 'dcasa.movimiento', 'write'): 'Bloquea: el libro de puntos no se edita.',
    ('dcasa_socios', 'dcasa.movimiento', 'unlink'): 'Bloquea: el libro de puntos no se borra.',
    ('dcasa_socios', 'sale.order.line', 'create'):
        OVERRIDE + ' Rechaza (AccessError) que quien no sea Gerencia ni el sistema escriba la marca de premio '
                   'canjeado; sin sudo().',
    ('dcasa_socios', 'sale.order.line', 'write'):
        OVERRIDE + ' Rechaza (AccessError) que quien no sea Gerencia ni el sistema escriba la marca de premio '
                   'canjeado, y (UserError) que alguien cambie lo que descuenta la línea de un premio (importe, '
                   'cantidad, descuento, impuesto, producto o canje); sin sudo().',
    ('dcasa_socios', 'sale.order.line', 'unlink'):
        OVERRIDE + ' Al quitar la línea del premio de un carrito web devuelve los puntos (sudo solo sobre el '
                   'canje de esa línea, ya autorizada por el ACL de la línea).',
    ('dcasa_socios', 'account.move.line', 'write'):
        OVERRIDE + ' Rechaza (UserError) que alguien cambie lo que descuenta la línea de un premio en la factura '
                   '(importe, cantidad, descuento, impuesto o producto); las demás líneas pasan; sin sudo().',
    ('dcasa_socios', 'dcasa.ajuste.wizard', 'action_confirmar'): ASISTENTE + ' (gerencia)',
    ('dcasa_socios', 'dcasa.anular.compra.wizard', 'action_confirmar'): ASISTENTE + ' (gerencia)',
    ('dcasa_socios', 'dcasa.compra.manual.wizard', 'action_confirmar'): ASISTENTE + ' (gerencia)',
    ('dcasa_socios', 'dcasa.cobrar.premio.wizard', 'action_confirmar'): ASISTENTE + ' (vendedora)',
    # Premios fáciles de poner (2026-12-03): el asistente «Nuevo premio», duplicar y «Ofrecer como premio».
    ('dcasa_socios', 'dcasa.premio.wizard', 'action_elegir_producto'): ASISTENTE + ' (gerencia)',
    ('dcasa_socios', 'dcasa.premio.wizard', 'action_elegir_descuento'): ASISTENTE + ' (gerencia)',
    ('dcasa_socios', 'dcasa.premio.wizard', 'action_siguiente'): ASISTENTE + ' (gerencia)',
    ('dcasa_socios', 'dcasa.premio.wizard', 'action_detalles'): ASISTENTE + ' (gerencia)',
    ('dcasa_socios', 'dcasa.premio.wizard', 'action_atras'): ASISTENTE + ' (gerencia)',
    ('dcasa_socios', 'dcasa.premio.wizard', 'action_crear'):
        ASISTENTE + ' (gerencia) Crea el premio como el usuario, sin sudo: lo frena el ACL de dcasa.premio.',
    ('dcasa_socios', 'dcasa.premio', 'action_duplicar'): SIN_SUDO + ' Copia el premio (pausado) con copy().',
    ('dcasa_socios', 'product.template', 'action_dcasa_ofrecer_como_premio'):
        ACCION_VENTANA + ' Exige poder crear premios (Gerencia) antes de abrir el asistente.',
    ('dcasa_socios', 'product.product', 'action_dcasa_ofrecer_como_premio'):
        ACCION_VENTANA + ' Exige poder crear premios (Gerencia) antes de abrir el asistente.',
    ('dcasa_socios', 'account.move', 'button_draft'):
        OVERRIDE + ' Comprueba check_access("write") antes de anular puntos con sudo.',
    ('dcasa_socios', 'account.move', 'button_cancel'):
        OVERRIDE + ' Comprueba check_access("write") antes de anular puntos con sudo.',
    ('dcasa_socios', 'account.move', 'unlink'):
        OVERRIDE + ' Comprueba check_access("unlink") antes de anular con sudo los puntos y la comisión de un borrador '
                   'que se borra, y solo después de que Odoo aceptó borrarlo.',
    # Auditoría de puntos (2026-12-03): la factura que deja de estar pagada devuelve sus puntos.
    ('dcasa_socios', 'account.partial.reconcile', 'unlink'):
        OVERRIDE + ' Sin sudo() para quitar la conciliación (lo frenan el ACL y las reglas de Odoo); solo DESPUÉS de '
                   'que Odoo la quitó anula con asientos contrarios los puntos de la factura que dejó de estar pagada.',
    ('dcasa_socios', 'account.payment', 'write'):
        OVERRIDE + ' Sin sudo() para escribir el cobro; solo DESPUÉS de que Odoo aceptó el cambio de estado anula los '
                   'puntos de la factura que dejó de estar pagada (cobros sin asiento contable).',
    ('dcasa_socios', 'account.payment', 'unlink'):
        OVERRIDE + ' Sin sudo() para borrar el cobro; solo DESPUÉS de que Odoo lo borró anula los puntos de la factura '
                   'que dejó de estar pagada.',
    ('website_dcasa', 'sale.order', 'action_quotation_sent'): OVERRIDE + ' Solo agrega la fecha del apartado.',
    # Carrusel de la portada (models/portada.py): los segundos de cada foto viven en dcasa.portada.ajustes (uno por
    # sitio, ACL de Gerencia y administradores); Gerencia no escribe nada en `website`.
    ('website_dcasa', 'dcasa.portada.ajustes', 'action_abrir'):
        'Abre los ajustes del carrusel del sitio actual; si faltan, los crea como el usuario (ACL: Gerencia y '
        'administradores). ' + SIN_SUDO,
    ('website_dcasa', 'dcasa.portada.ajustes', 'create'):
        OVERRIDE + ' Revisa que los segundos sean un número finito de 2 a 15 antes de guardar; sin sudo: el ACL manda.',
    ('website_dcasa', 'dcasa.portada.ajustes', 'write'):
        OVERRIDE + ' Revisa que los segundos sean un número finito de 2 a 15 antes de guardar; sin sudo: el ACL manda.',
    ('website_dcasa', 'dcasa.portada.diapositiva', 'create'):
        OVERRIDE + ' Si llega el padre (``ajustes_id``) y no el sitio, el sitio es el de esos ajustes; sin sudo salvo '
        'para leer ese padre.',
    # Campaña del sitio (models/campana.py): el ACL de dcasa.campana es solo de Gerencia y administradores.
    ('website_dcasa', 'dcasa.campana', 'action_abrir'):
        'Abre la campaña del sitio actual; si falta, la crea como el usuario (ACL: Gerencia y administradores). '
        + SIN_SUDO,
    ('website_dcasa', 'dcasa.campana', 'action_productos'): ACCION_VENTANA,
    ('website_dcasa', 'dcasa.campana', 'action_productos_web'):
        'Devuelve la lista de productos con el descuento de la web; exige poder leer la campaña (check_access; ACL: '
        'Gerencia y administradores) antes de armarla en sudo. No escribe nada.',
    ('website_dcasa', 'dcasa.campana', 'action_empezar_de_cero'):
        'Botón: exige quien cambia precios (_exigir_precios) y el ACL antes de escribir los productos. ' + SIN_SUDO,
    ('website_dcasa', 'dcasa.campana', 'create'):
        OVERRIDE + ' El interruptor de los combos exige Gerencia o administrador (_exigir_gerencia); después pone al '
        'día las reglas de campaña en sudo con los datos de la campaña, nunca con lo que llega.',
    ('website_dcasa', 'dcasa.campana', 'write'):
        OVERRIDE + ' El interruptor de los combos exige Gerencia o administrador (_exigir_gerencia); con fechas nuevas '
        'pone al día las reglas en sudo con los datos de la campaña, nunca con lo que llega.',
    ('website_dcasa', 'dcasa.campana', 'unlink'):
        OVERRIDE + ' Después de borrar (ACL: solo administradores) quita en sudo las reglas que ya no tienen campaña.',
    ('website_dcasa', 'dcasa.campana.descuento', 'action_aplicar'):
        ASISTENTE + ' Además exige quien cambia precios (_exigir_precios) antes de escribir.',
    ('website_dcasa', 'product.pricelist', 'create'):
        OVERRIDE + ' Después, en sudo, deja de ofrecer al sitio la tarifa de respaldo si el sitio ya tiene una propia '
        '(solo lee tarifas y sitios; nunca usa lo que llega).',
    ('website_dcasa', 'product.pricelist', 'write'):
        OVERRIDE + ' Después, en sudo, deja de ofrecer al sitio la tarifa de respaldo si el sitio ya tiene una propia '
        '(solo lee tarifas y sitios; nunca usa lo que llega).',
    ('website_dcasa', 'product.pricelist.item', 'write'):
        OVERRIDE + ' Solo niega cambiar a mano una regla de la campaña (fuera de sudo).',
    ('website_dcasa', 'product.pricelist.item', 'unlink'):
        OVERRIDE + ' Solo niega borrar a mano una regla de la campaña (fuera de sudo).',
    ('website_dcasa', 'product.template', 'create'):
        OVERRIDE + ' Los campos de la campaña exigen quien cambia precios (_exigir_precios); después pone al día las '
        'reglas en sudo con los datos de los productos y la campaña, nunca con lo que llega.',
    ('website_dcasa', 'product.template', 'write'):
        OVERRIDE + ' Los campos de la campaña exigen quien cambia precios (_exigir_precios); después pone al día las '
        'reglas en sudo con los datos de los productos y la campaña, nunca con lo que llega.',
    ('website_dcasa', 'sale.order', 'create'):
        OVERRIDE + ' Solo deja con la hora actual la fecha de una cotización de quien no cambia precios.',
    ('website_dcasa', 'sale.order', 'write'):
        OVERRIDE + ' Solo niega cambiar la fecha de una cotización a quien no cambia precios.',
    ('website_dcasa', 'sale.order.line', 'create'):
        OVERRIDE + ' Pone la fecha del precio de la línea (I-B); la de quien no cambia precios es siempre la actual.',
    ('website_dcasa', 'sale.order.line', 'write'):
        OVERRIDE + ' Solo niega cambiar la fecha del precio de una línea a quien no cambia precios.',
    ('dcasa_socios', 'sale.order', 'action_confirm'):
        OVERRIDE + ' Comprueba check_access("write") antes de sellar premios con sudo.',
    ('dcasa_socios', 'sale.order', 'action_dcasa_cobrar_premio'): ACCION_VENTANA,
    # --- dcasa_socios: programa de vendedores ---------------------------------------------
    ('dcasa_socios', 'res.partner', 'action_dcasa_afiliar_vendedor'):
        'Botón: exige sales_team.group_sale_salesman en el servidor; solo abre el asistente.',
    ('dcasa_socios', 'res.partner', 'action_dcasa_suspender_vendedor'):
        'Botón: exige sales_team.group_sale_manager en el servidor.',
    ('dcasa_socios', 'res.partner', 'action_dcasa_reactivar_vendedor'):
        'Botón: exige sales_team.group_sale_manager en el servidor.',
    ('dcasa_socios', 'res.partner', 'action_dcasa_ajustar_vendedor'):
        'Botón: exige sales_team.group_sale_manager en el servidor; solo abre el asistente.',
    ('dcasa_socios', 'res.partner', 'action_dcasa_ver_movimientos_vendedor'): ACCION_VENTANA,
    ('dcasa_socios', 'dcasa.vend.canje', 'action_entregar'):
        'Botón: exige sales_team.group_sale_salesman en el servidor (igual que el canje de socios).',
    ('dcasa_socios', 'dcasa.vend.canje', 'action_cancelar'):
        'Botón: exige sales_team.group_sale_salesman en el servidor (igual que el canje de socios).',
    ('dcasa_socios', 'dcasa.vend.movimiento', 'write'): 'Bloquea: el libro de vendedores no se edita.',
    ('dcasa_socios', 'dcasa.vend.movimiento', 'unlink'): 'Bloquea: el libro de vendedores no se borra.',
    ('dcasa_socios', 'dcasa.afiliar.vendedor.wizard', 'action_confirmar'):
        ASISTENTE + ' (vendedora; la afiliación exige sales_team.group_sale_salesman en el servidor).',
    ('dcasa_socios', 'dcasa.vend.ajuste.wizard', 'action_confirmar'): ASISTENTE + ' (gerencia)',
    ('dcasa_socios', 'sale.order', 'create'):
        OVERRIDE + ' Solo anota quién escribió el código de vendedor.',
    ('dcasa_socios', 'sale.order', 'write'):
        OVERRIDE + ' Confirmada la venta, solo Gerencia cambia el vendedor, y nunca con una comisión ya pagada.',
    ('dcasa_socios', 'account.move', 'write'):
        OVERRIDE + ' Publicada la factura, solo Gerencia cambia el vendedor, y nunca con una comisión ya pagada.',
    # --- dcasa_socios: Ajustes › Programa de vendedores (Gerencia cambia las cifras; solo hacia adelante) ---------
    ('dcasa_socios', 'dcasa.vend.reglas', 'create'):
        OVERRIDE + ' Solo numera la versión y exige que rija hacia adelante; el ACL no deja crear a nadie (la crea '
                   'el servidor con sudo, después de exigir Gerencia o administrador).',
    ('dcasa_socios', 'dcasa.vend.reglas', 'write'): 'Bloquea: el historial de reglas no se edita.',
    ('dcasa_socios', 'dcasa.vend.reglas', 'unlink'): 'Bloquea: el historial de reglas no se borra.',
    ('dcasa_socios', 'dcasa.vend.ajustes', 'default_get'):
        OVERRIDE + ' Exige Gerencia o administrador (_exigir_gerencia) ANTES de leer las reglas; solo devuelve las '
                   'cifras de la pantalla.',
    ('dcasa_socios', 'dcasa.vend.ajustes', 'execute'):
        'Botón «Guardar»: exige Gerencia o administrador en el servidor ANTES de escribir; vuelve a convertir y a '
        'validar las cifras y solo entonces crea la versión (con sudo).',
    ('dcasa_socios', 'dcasa.vend.ajustes', 'cancel'): ACCION_VENTANA,
    ('dcasa_socios', 'dcasa.vend.ajustes', 'action_dcasa_vend_fabrica'):
        'Botón: exige Gerencia o administrador en el servidor ANTES de crear la versión de fábrica (con sudo).',
    ('dcasa_socios', 'dcasa.vend.ajustes', 'action_dcasa_vend_historial'):
        ACCION_VENTANA + ' Exige Gerencia o administrador.',
    ('dcasa_cuarto', 'dcasa.cuarto.ajustes', 'execute'):
        'Botón «Guardar» de «Previsualiza tu cuarto»: exige Gerencia o administrador en el servidor (_dcasa_exigir) '
        'ANTES de escribir; valida el estado y los topes y solo entonces guarda los parámetros (con sudo).',
    ('dcasa_cuarto', 'dcasa.cuarto.ajustes', 'cancel'): ACCION_VENTANA,
    ('dcasa_cuarto', 'dcasa.cuarto.ajustes', 'action_marcar_camas'):
        'Botón: exige Gerencia o administrador en el servidor (_dcasa_exigir) ANTES de marcar las camas aptas (con '
        'sudo); no toca precios ni existencias.',
    ('dcasa_socios', 'dcasa.vend.ajustes.mixin', 'action_dcasa_vend_fabrica'):
        'Botón del molde de la pantalla de ajustes: exige Gerencia o administrador en el servidor ANTES de escribir.',
    ('dcasa_socios', 'dcasa.vend.ajustes.mixin', 'action_dcasa_vend_historial'):
        ACCION_VENTANA + ' Exige Gerencia o administrador.',
    ('dcasa_socios', 'res.config.settings', 'action_dcasa_vend_fabrica'):
        'Botón del bloque en Ajustes (solo administradores por ACL): exige Gerencia o administrador en el servidor '
        'ANTES de crear la versión de fábrica (con sudo).',
    ('dcasa_socios', 'res.config.settings', 'action_dcasa_vend_historial'):
        ACCION_VENTANA + ' Exige Gerencia o administrador.',
    ('dcasa_socios', 'res.config.settings', 'get_values'):
        OVERRIDE + ' Agrega las cifras del programa de vendedores solo si quien abre es Gerencia o administrador; '
                   'res.config.settings es solo de administradores.',
    ('dcasa_socios', 'res.config.settings', 'set_values'):
        OVERRIDE + ' Después de los ajustes estándar entrega las cifras a dcasa.vend.reglas, que exige Gerencia o '
                   'administrador y valida todo; res.config.settings es solo de administradores.',
    # --- dcasa_tienda_borde ----------------------------------------------------------------
    # Solo anotan «página pendiente» (dcasa.tienda.pendiente, tabla interna sin ACL de escritura)
    # en el precommit; el registro del usuario se escribe sin sudo, con su propio ACL.
    ('dcasa_tienda_borde', 'product.template', 'create'): OVERRIDE + ' Anota la marca de la tienda del borde.',
    ('dcasa_tienda_borde', 'product.template', 'write'): OVERRIDE + ' Anota la marca de la tienda del borde.',
    ('dcasa_tienda_borde', 'product.template', 'unlink'): OVERRIDE + ' Anota la marca de la tienda del borde.',
    ('dcasa_tienda_borde', 'product.product', 'write'): OVERRIDE + ' Anota la marca de la tienda del borde.',
    ('dcasa_tienda_borde', 'product.template.attribute.value', 'write'):
        OVERRIDE + ' Anota la marca de la tienda del borde.',
    ('dcasa_tienda_borde', 'product.public.category', 'create'): OVERRIDE + ' Marca «regenerar todo».',
    ('dcasa_tienda_borde', 'product.public.category', 'write'): OVERRIDE + ' Marca «regenerar todo».',
    ('dcasa_tienda_borde', 'product.public.category', 'unlink'): OVERRIDE + ' Marca «regenerar todo».',
    ('dcasa_tienda_borde', 'website', 'write'): OVERRIDE + ' Marca «regenerar todo».',
    ('dcasa_tienda_borde', 'ir.config_parameter', 'create'):
        OVERRIDE + ' Marca «regenerar todo» si es un parámetro de Black Weekend (ACL: solo group_system).',
    ('dcasa_tienda_borde', 'ir.config_parameter', 'write'):
        OVERRIDE + ' Marca «regenerar todo» si es un parámetro de Black Weekend (ACL: solo group_system).',
    ('dcasa_tienda_borde', 'ir.config_parameter', 'unlink'):
        OVERRIDE + ' Marca «regenerar todo» si es un parámetro de Black Weekend (ACL: solo group_system).',
    ('dcasa_tienda_borde', 'ir.ui.view', 'create'): OVERRIDE + ' Marca «regenerar todo» si es QWeb.',
    ('dcasa_tienda_borde', 'ir.ui.view', 'write'): OVERRIDE + ' Marca «regenerar todo» si es QWeb.',
    ('dcasa_tienda_borde', 'ir.ui.view', 'unlink'): OVERRIDE + ' Marca «regenerar todo» si es QWeb.',
    ('dcasa_tienda_borde', 'website.menu', 'create'): OVERRIDE + ' Marca «regenerar todo».',
    ('dcasa_tienda_borde', 'website.menu', 'write'): OVERRIDE + ' Marca «regenerar todo».',
    ('dcasa_tienda_borde', 'website.menu', 'unlink'): OVERRIDE + ' Marca «regenerar todo».',
    ('dcasa_tienda_borde', 'website.page', 'create'): OVERRIDE + ' Marca «regenerar todo».',
    ('dcasa_tienda_borde', 'website.page', 'write'): OVERRIDE + ' Marca «regenerar todo».',
    ('dcasa_tienda_borde', 'website.page', 'unlink'): OVERRIDE + ' Marca «regenerar todo».',
    ('dcasa_tienda_borde', 'product.pricelist.item', 'create'): OVERRIDE + ' Marca «regenerar todo».',
    ('dcasa_tienda_borde', 'product.pricelist.item', 'write'): OVERRIDE + ' Marca «regenerar todo».',
    ('dcasa_tienda_borde', 'product.pricelist.item', 'unlink'): OVERRIDE + ' Marca «regenerar todo».',
    ('dcasa_tienda_borde', 'dcasa.campana', 'create'):
        OVERRIDE + ' Marca «regenerar todo» y programa la vigilancia de la campaña.',
    ('dcasa_tienda_borde', 'dcasa.campana', 'write'):
        OVERRIDE + ' Marca «regenerar todo» si cambia lo que sale en el sitio y programa la vigilancia.',
    ('dcasa_tienda_borde', 'dcasa.campana', 'unlink'): OVERRIDE + ' Marca «regenerar todo».',
    ('dcasa_tienda_borde', 'dcasa.portada.ajustes', 'create'):
        OVERRIDE + ' Marca el carrusel de la portada para regenerar su HTML; sin sudo().',
    ('dcasa_tienda_borde', 'dcasa.portada.ajustes', 'write'):
        OVERRIDE + ' Marca el carrusel de la portada para regenerar su HTML; sin sudo().',
    ('dcasa_tienda_borde', 'dcasa.portada.ajustes', 'unlink'):
        OVERRIDE + ' Marca el carrusel de la portada para regenerar su HTML; sin sudo().',
    ('dcasa_tienda_borde', 'dcasa.portada.diapositiva', 'create'):
        OVERRIDE + ' Marca el carrusel de la portada para regenerar su HTML; sin sudo().',
    ('dcasa_tienda_borde', 'dcasa.portada.diapositiva', 'write'):
        OVERRIDE + ' Marca el carrusel de la portada para regenerar su HTML; sin sudo().',
    ('dcasa_tienda_borde', 'dcasa.portada.diapositiva', 'unlink'):
        OVERRIDE + ' Marca el carrusel de la portada para regenerar su HTML; sin sudo().',
    # --- dcasa_brian ----------------------------------------------------------------------
    # El chat del panel: ACL de group_user + regla «cada quien sus conversaciones»; los
    # métodos validan dueño de la conversación y de la acción (B-04).
    ('dcasa_brian', 'brian.conversacion', 'estado_proveedor'): 'Exige base.group_user; nunca devuelve la clave.',
    ('dcasa_brian', 'brian.conversacion', 'estado_panel'):
        'Exige base.group_user; cada pastilla pregunta has_access y lee sin sudo (reglas de registro); '
        'el único sudo cuenta las claves de API del PROPIO usuario.',
    ('dcasa_brian', 'brian.conversacion', 'mis_conversaciones'): SIN_SUDO,
    ('dcasa_brian', 'brian.conversacion', 'nueva'): SIN_SUDO,
    ('dcasa_brian', 'brian.conversacion', 'historial'): 'Solo conversaciones propias (_propia lanza AccessError).',
    ('dcasa_brian', 'brian.conversacion', 'enviar'): 'Valida dueño de la conversación (_verificar_duenio).',
    ('dcasa_brian', 'brian.conversacion', 'confirmar_accion'):
        'Único camino público para confirmar: valida dueño de la conversación y de la acción (B-04).',
    ('dcasa_brian', 'brian.conversacion', 'rechazar_accion'): 'Valida dueño de la conversación y de la acción.',
    ('dcasa_brian', 'brian.conversacion', 'archivar'): 'Valida dueño de la conversación.',
    ('dcasa_brian', 'brian.conversacion', 'renombrar'):
        'Valida dueño de la conversación (_verificar_duenio); recorta a 60 caracteres; sin sudo.',
    ('dcasa_brian', 'brian.conversacion', 'write'):
        OVERRIDE + ' Impide cambiar dueño (usuario_id) y canal salvo superusuario; sin sudo.',
    ('dcasa_brian', 'brian.conversacion', 'unlink'):
        OVERRIDE + ' Valida dueño ANTES de cerrar con sudo SUS acciones por confirmar; el borrado '
        'corre sin sudo (ACL + regla «cada quien sus conversaciones»).',
    ('dcasa_brian', 'brian.mensaje', 'write'):
        OVERRIDE + ' Impide mover un mensaje a otra conversación (historial falso); sin sudo.',
    ('dcasa_brian', 'brian.accion', 'create'): 'Bloquea: solo el sistema escribe la auditoría (ACL solo lectura).',
    ('dcasa_brian', 'brian.accion', 'write'): 'Bloquea: la auditoría no se edita.',
    ('dcasa_brian', 'brian.accion', 'unlink'): 'Bloquea: la auditoría no se borra.',
    ('dcasa_brian', 'brian.accion', 'argumentos_dict'): SIN_SUDO,
    ('dcasa_brian', 'brian.accion', 'action_permitir_de_agente'):
        'Botón del registro (2026-12-06): check_access("read") (regla: Gerencia ve las acciones de los agentes) y '
        'luego confirmar_de_agente, que exige a una persona de la Zona, de Gerencia o un administrador, nunca al '
        'propio agente ni a otro agente, ANTES de correr la acción con los permisos del agente.',
    ('dcasa_brian', 'brian.accion', 'action_rechazar_de_agente'):
        'Botón del registro (2026-12-06): check_access("read") y luego rechazar_de_agente, con las mismas '
        'comprobaciones que permitir; solo cierra la acción, no hace nada más.',
    ('dcasa_brian', 'res.config.settings', 'set_values'): OVERRIDE + ' res.config.settings es solo de administradores.',
    ('dcasa_brian', 'res.config.settings', 'action_dcasa_brian_probar'): 'Exige base.group_system (gasta la clave).',
    ('dcasa_brian', 'brian.telegram.enlace', 'action_vincular'): 'Genera el código del propio usuario interno.',
    ('dcasa_brian', 'brian.telegram.enlace', 'action_desvincular'):
        'Solo el dueño del chat o un administrador (se comprueba antes del sudo).',
    ('dcasa_brian', 'brian.telegram.enlace', 'action_registrar_webhook'): 'Exige base.group_system.',
    ('dcasa_brian', 'res.users', 'action_dcasa_brian_vincular_telegram'): 'Solo sobre el propio usuario.',
    ('dcasa_brian', 'res.users', 'write'):
        OVERRIDE + ' Después del write estándar (que ya exige permisos), si se archiva al usuario apaga sus chats de '
                   'Telegram; no devuelve datos.',
    # Pantalla «Agentes de IA» (2026-12-06): crear, ver y quitar agentes y sus llaves.
    ('dcasa_brian', 'brian.agente.ia', 'action_ver'): AGENTES_IA + ' Solo abre la ficha para mirarla.',
    ('dcasa_brian', 'brian.agente.ia', 'action_renovar_llave'):
        AGENTES_IA + ' Solo abre el asistente de la fecha: no cambia nada.',
    ('dcasa_brian', 'brian.agente.ia', 'action_quitar_llaves'): AGENTES_IA + ' Quita todas las llaves del agente.',
    ('dcasa_brian', 'brian.agente.ia', 'action_desactivar'):
        AGENTES_IA + ' Archiva al usuario y quita sus llaves; no borra nada.',
    ('dcasa_brian', 'brian.agente.ia.evento', 'create'):
        'Bloquea: el libro de los agentes solo lo escribe el sistema (ACL solo lectura).',
    ('dcasa_brian', 'brian.agente.ia.evento', 'write'): 'Bloquea: el libro de los agentes no se edita.',
    ('dcasa_brian', 'brian.agente.ia.evento', 'unlink'): 'Bloquea: el libro de los agentes no se borra.',
    ('dcasa_brian', 'brian.agente.ia.panel', 'action_abrir'):
        AGENTES_IA + ' Crea la ficha de los usuarios agente que falten y abre la pantalla.',
    ('dcasa_brian', 'brian.agente.ia.panel', 'action_crear_agente'):
        AGENTES_IA + ' Solo abre el asistente de crear agente.',
    ('dcasa_brian', 'brian.agente.ia.panel', 'action_pausar'): AGENTES_IA + ' Pausar es de Gerencia y administración.',
    ('dcasa_brian', 'brian.agente.ia.panel', 'action_reanudar'): AGENTES_IA + ' Reanudar es solo de Gerencia.',
    ('dcasa_brian', 'brian.agente.ia.crear', 'action_crear'):
        ASISTENTE + ' ' + AGENTES_IA + ' Crea el usuario y UNA llave de alcance «brian».',
    ('dcasa_brian', 'brian.agente.ia.renovar', 'action_renovar'):
        ASISTENTE + ' ' + AGENTES_IA + ' Crea la llave nueva y quita las anteriores.',
    # --- dcasa_conversaciones (Juan, el asistente de clientes) ---------------------------------
    # Grupos de contactos, tablero y olas de invitación (2026-12-12, docs/CONTACTOS_LIMPIEZA.md): todo exige Gerencia o
    # administrador en el servidor (exigir_gerencia, AccessError) ANTES de leer o escribir con sudo(), y NADA envía
    # mensajes.
    ('dcasa_conversaciones', 'dcasa.contacto.tablero', 'action_recalcular'):
        'Botón del tablero: exige Gerencia en el servidor ANTES de recalcular los grupos (SQL de conjunto); no envía '
        'nada.',
    ('dcasa_conversaciones', 'dcasa.contacto.tablero', 'action_ver_fichas'):
        ACCION_VENTANA + ' Exige Gerencia en el servidor; solo devuelve el dominio de las fichas del grupo.',
    ('dcasa_conversaciones', 'dcasa.invitacion.ola.asistente', 'action_preparar'):
        ASISTENTE + ' Exige Gerencia en el servidor ANTES de recalcular y marcar; solo marca fichas (nunca envía '
                    'nada); el sudo() solo crea la ola y marca la ficha con candado de filas.',
    ('dcasa_conversaciones', 'dcasa.invitacion.ola', 'action_deshacer'):
        'Botón de la ola: exige Gerencia en el servidor y un motivo; solo libera las fichas de esa ola y deja la ola '
        'como deshecha (no se borra).',
    ('dcasa_conversaciones', 'dcasa.invitacion.ola', 'write'):
        OVERRIDE + ' Solo deja editar la nota y el motivo de deshacer; todo lo demás solo con sudo() de la propia ola.',
    ('dcasa_conversaciones', 'dcasa.invitacion.ola', 'unlink'): 'Bloquea: una ola no se borra, se deshace.',
    # Todo lo que escribe con sudo() (registrar mensajes, estado, seguimiento, tokens) es privado (_ o @api.private)
    # y solo lo llama la API /dcasa/juan/v1 (con token) o el propio módulo. Lo público de abajo:
    # Cotizaciones del chatbot y de la web que vencen (sale_origen.py, 2026-11-03): después de que Odoo creó o reabrió
    # la cotización con los permisos de la persona, solo escribe su «válida hasta» (hoy + los días de Ajustes de Juan)
    # en las de origen chatbot o web abiertas; el sudo() es solo para ese campo (el carrito web lo crea el usuario
    # público).
    ('dcasa_conversaciones', 'sale.order', 'create'):
        OVERRIDE + ' Solo pone el «válida hasta» de las cotizaciones del chatbot y de la web recién creadas.',
    ('dcasa_conversaciones', 'sale.order', 'action_draft'):
        OVERRIDE + ' Reabrir («Establecer como cotización») corre como el usuario; luego solo renueva el «válida '
                   'hasta» de las del chatbot y de la web.',
    ('dcasa_conversaciones', 'dcasa.conversacion', 'write'):
        OVERRIDE + ' Bloquea cambiar canal e id externo (salvo superusuario); sin sudo.',
    ('dcasa_conversaciones', 'dcasa.conversacion', 'unlink'):
        OVERRIDE + ' Comprueba check_access("unlink") ANTES de borrar los mensajes con sudo (derecho de borrado).',
    ('dcasa_conversaciones', 'dcasa.conversacion', 'action_atender'): VENTAS_BOTON,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'action_devolver_al_bot'): VENTAS_BOTON,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'action_cerrar'): VENTAS_BOTON,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'action_traspaso_atendido'): VENTAS_BOTON,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'action_enviar'): VENTAS_BOTON,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'action_reintentar_envios'): VENTAS_BOTON,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'action_crear_oportunidad'): VENTAS_BOTON,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'action_ver_oportunidad'): ACCION_VENTANA,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'lista'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'hilo'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'refrescar'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'ficha'): PANEL_VENTAS,
    # --- Celular y correo bien escritos y obligatorios (dcasa_contactos, 2026-10-17) ---------------------------
    ('dcasa_contactos', 'sale.order', 'action_confirm'):
        OVERRIDE + ' Botón Confirmar de Odoo; solo revisa celular y correo del cliente antes de super(); sin sudo.',
    ('dcasa_contactos', 'res.partner', 'name_create'):
        OVERRIDE + ' Creación rápida de Odoo; solo marca el contexto para no exigir celular y correo al crear.',
    ('dcasa_conversaciones', 'dcasa.conversacion', 'marcar_leida'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'enviar_respuesta'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'tomar'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'devolver'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'cerrar'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'eliminar'): PANEL_GERENCIA,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'documentos_del_cliente'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'cancelar_programado'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'adjuntar_a_documento'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'asignar'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'cancelar_seguimiento'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'poner_etiquetas'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'marcar_desenlace'):
        PANEL_VENTAS + ' En qué quedó (desenlace.py): «Compró» a mano solo una persona con nota (nunca un agente de '
                       'IA); el motivo y la fecha se validan; queda como aviso en el hilo.',
    ('dcasa_conversaciones', 'dcasa.conversacion', 'poner_etapa_venta'):
        PANEL_VENTAS + ' Etiqueta de venta (etapa_venta.py): un agente de IA solo pone las suaves; «Perdió interés» es '
                       'marcar_desenlace con su motivo; «Compró»/«Completado» sin compra vista, solo una persona con '
                       'nota; queda como aviso en el hilo.',
    ('dcasa_conversaciones', 'dcasa.conversacion', 'agregar_nota'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'buscar_catalogo'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'cotizaciones_abiertas'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'crear_cotizacion'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'descartar_adjunto'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'enviar_cotizacion'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'enviar_foto_catalogo'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'equipo'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'fotos_catalogo'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'iniciar_panel'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'fijar_disponible'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'presencia'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'resumir_conversacion'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'nueva_oportunidad'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'preparar_foto_catalogo'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'reintentar_envios_panel'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'subir_adjunto'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.conversacion', 'sugerir_respuesta'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.juan.panel', 'resumen'): PANEL_VENTAS,
    # El «Día por día» del Resumen (2026-12-11): mismo permiso que ``resumen`` (_exigir_vendedora en el servidor); solo
    # agrega números (nunca textos de clientes) y la Zona de Ataque solo para Gerencia.
    ('dcasa_conversaciones', 'dcasa.juan.panel', 'serie_por_dia'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.juan.panel', 'tasas_de_cierre'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.juan.panel', 'costos'): PANEL_GERENCIA,
    ('dcasa_conversaciones', 'dcasa.juan.panel', 'por_persona'): PANEL_GERENCIA,
    ('dcasa_conversaciones', 'dcasa.juan.panel', 'reparto'):
        PANEL_VENTAS + ' Cada vendedora recibe solo lo suyo; el equipo completo solo viaja si es de Gerencia.',
    ('dcasa_conversaciones', 'dcasa.juan.panel', 'fijar_fuera_del_reparto'):
        'Solo Gerencia (sales_team.group_sale_manager, comprobado en el servidor antes de escribir con sudo): saca a '
        'una persona del reparto o la vuelve a meter; no toca permisos y deja nota en el historial de los ajustes.',
    ('dcasa_conversaciones', 'dcasa.juan.panel', 'fijar_modo_reparto'):
        'Solo Gerencia (sales_team.group_sale_manager, comprobado en el servidor antes de escribir con sudo): '
        'enciende o apaga el reparto de Ajustes de Juan; el campo lleva seguimiento (queda quién y cuándo).',
    ('dcasa_conversaciones', 'dcasa.juan.panel', 'conexiones'): PANEL_GERENCIA,
    ('dcasa_conversaciones', 'dcasa.juan.panel', 'qr'): PANEL_GERENCIA,
    ('dcasa_conversaciones', 'dcasa.juan.panel', 'reiniciar_puente'): PANEL_GERENCIA,
    ('dcasa_conversaciones', 'dcasa.juan.panel', 'desvincular_puente'): PANEL_GERENCIA,
    ('dcasa_conversaciones', 'dcasa.juan.panel', 'pagar_ia'):
        'Costos de IA › Pagar: exige Gerencia o administrador en el servidor (_exigir_pagos) ANTES de preguntarle al '
        'Worker y de crear con sudo; el corte lo da el Worker en ese momento (nunca el cliente; sin Worker no se '
        'registra) y el saldo que llega se valida (número, mayor que 0, no más que el saldo de ahora).',
    ('dcasa_conversaciones', 'dcasa.juan.panel', 'deshacer_pago_ia'):
        'Costos de IA › Deshacer: exige Gerencia o administrador en el servidor (_exigir_pagos) ANTES del sudo; solo '
        'el último pago vigente, que se anula con motivo (no se borra).',
    ('dcasa_conversaciones', 'dcasa.juan.pago.ia', 'write'):
        'Bloquea: un pago de la IA no se edita (solo su anulación, por el panel con sudo); el ACL no da escritura.',
    ('dcasa_conversaciones', 'dcasa.juan.pago.ia', 'unlink'):
        'Bloquea: un pago de la IA no se borra, se anula con motivo.',
    ('dcasa_conversaciones', 'dcasa.mensaje', 'write'): 'Bloquea: el historial de la conversación no se edita.',
    ('dcasa_conversaciones', 'dcasa.mensaje', 'unlink'):
        OVERRIDE + ' Tras el unlink estándar (ACL y reglas de registro) borra con sudo la copia del mensaje en la '
                   'ficha del cliente (Ley 81); no devuelve datos.',
    ('dcasa_conversaciones', 'crm.lead', 'write'):
        OVERRIDE + ' Marca «una persona tomó el control» cuando alguien cambia etapa o temperatura a mano; escribe '
                   'con los permisos del usuario (ACL y reglas de registro de crm.lead).',
    ('dcasa_conversaciones', 'crm.lead', 'action_dcasa_devolver_control'):
        'Botón: devuelve la oportunidad al CRM automático escribiendo con los permisos del usuario (ACL y reglas de '
        'crm.lead).',
    ('dcasa_conversaciones', 'dcasa.mensaje', 'action_reintentar'): VENTAS_BOTON,
    ('dcasa_conversaciones', 'dcasa.mensaje', 'marcar_sensible'):
        'Exige sales_team.group_sale_salesman; busca los mensajes SIN sudo, así que solo marca adjuntos de mensajes '
        'que esa persona puede ver; solo escribe la marca de sensible.',
    # WhatsApp de seguimiento (2026-12-02, docs/SEGUIMIENTO_QR.md).
    ('dcasa_conversaciones', 'dcasa.primer.contacto', 'write'):
        'Bloquea: el libro de primeros mensajes (registro de Ley 81) no se edita.',
    ('dcasa_conversaciones', 'dcasa.primer.contacto', 'unlink'):
        'Bloquea: el libro de primeros mensajes (registro de Ley 81) no se borra.',
    ('dcasa_conversaciones', 'dcasa.whatsapp.envio', 'default_get'):
        OVERRIDE + ' Exige vendedora (_exigir_vendedora) y solo calcula por dónde puede salir; no escribe nada.',
    ('dcasa_conversaciones', 'dcasa.whatsapp.envio', 'action_enviar'):
        'Botón «Enviar»: exige vendedora, vuelve a revisar las rutas y los frenos en el servidor y lee la factura '
        'con los permisos de quien envía (check_access); el envío pasa por enviar_respuesta.',
    ('dcasa_conversaciones', 'dcasa.juan.ajustes', 'create'): 'Bloquea: los ajustes son un solo registro; sin sudo.',
    ('dcasa_conversaciones', 'dcasa.juan.ajustes', 'unlink'): 'Bloquea: los ajustes no se borran.',
    ('dcasa_conversaciones', 'dcasa.juan.ajustes', 'write'):
        OVERRIDE + ' Si cambia el horario, solo anota «renovar la tienda» para el borde (models/horario_sitio.py); '
                   'sin sudo().',
    # El WhatsApp interno (2026-12-22, docs/WHATSAPP_INTERNO.md): con el directorio se decide quién valida pagos.
    ('dcasa_conversaciones', 'dcasa.wa.interno', 'create'):
        OVERRIDE + ' Solo NIEGA: exige Gerencia o administrador y nunca un agente de IA; sin sudo().',
    ('dcasa_conversaciones', 'dcasa.wa.interno', 'write'):
        OVERRIDE + ' Solo NIEGA: exige Gerencia o administrador y nunca un agente de IA; sin sudo().',
    ('dcasa_conversaciones', 'dcasa.wa.interno', 'unlink'):
        OVERRIDE + ' Solo NIEGA: exige Gerencia o administrador y nunca un agente de IA; sin sudo().',
    ('dcasa_conversaciones', 'dcasa.juan.ajustes', 'action_abrir'):
        ACCION_VENTANA + ' Comprueba check_access("read") antes.',
    ('dcasa_conversaciones', 'dcasa.juan.ajustes', 'action_cargar_ejemplos'):
        ('Botón solo de staging: exige Gerencia y existencias de prueba en el servidor; crea filas ficticias '
         'y no escribe en ningún canal.'),
    ('dcasa_conversaciones', 'dcasa.juan.ajustes', 'action_probar_conexion'):
        'Botón: exige sales_team.group_sale_manager; solo pregunta la salud del Worker (sin enviar datos del cliente).',
    ('dcasa_conversaciones', 'dcasa.conocimiento', 'create'):
        OVERRIDE + ' Solo Gerencia crea (ACL); si nace de una pregunta, la marca atendida con sudo.',
    ('dcasa_conversaciones', 'dcasa.conocimiento', 'write'):
        OVERRIDE + ' Pone la fecha de revisión; sin sudo (ACL: Gerencia).',
    ('dcasa_conversaciones', 'dcasa.conocimiento', 'action_activar'): 'Botón: exige sales_team.group_sale_manager.',
    ('dcasa_conversaciones', 'dcasa.conocimiento', 'action_desactivar'): 'Botón: exige sales_team.group_sale_manager.',
    ('dcasa_conversaciones', 'dcasa.pregunta_pendiente', 'write'):
        'Bloquea: solo Gerencia atiende las preguntas sin respuesta (se comprueba antes de escribir).',
    ('dcasa_conversaciones', 'dcasa.pregunta_pendiente', 'action_convertir_en_conocimiento'):
        'Botón: exige sales_team.group_sale_manager; solo devuelve la acción de ventana.',
    ('dcasa_conversaciones', 'dcasa.pregunta_pendiente', 'action_contestar'):
        'Botón: exige sales_team.group_sale_salesman y la pregunta «nueva»; solo devuelve la acción de la ventanita.',
    ('dcasa_conversaciones', 'dcasa.pregunta.responder', 'action_guardar'):
        ('Botón: exige sales_team.group_sale_salesman y la pregunta «nueva»; con sudo crea la entrada (activa) o, si '
         'la vendedora puso cifras, solo la deja como propuesta para Gerencia. No da otros permisos.'),
    ('dcasa_conversaciones', 'dcasa.pregunta_pendiente', 'action_descartar'):
        'Botón: exige sales_team.group_sale_manager.',
    ('dcasa_conversaciones', 'dcasa.pregunta_pendiente', 'action_reabrir'):
        'Botón: exige sales_team.group_sale_manager.',
    ('dcasa_conversaciones', 'dcasa.conversacion.etiqueta', 'create'):
        OVERRIDE + ' Solo limpia el nombre; sin sudo (ACL: solo Gerencia crea).',
    ('dcasa_conversaciones', 'dcasa.conversacion.etiqueta', 'write'):
        OVERRIDE + ' Solo limpia el nombre; sin sudo (ACL: solo Gerencia escribe).',
    ('dcasa_conversaciones', 'dcasa.conversacion.etiqueta', 'lista'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.respuesta.rapida', 'create'):
        OVERRIDE + ' Solo limpia el atajo; sin sudo (ACL: solo Gerencia crea).',
    ('dcasa_conversaciones', 'dcasa.respuesta.rapida', 'write'):
        OVERRIDE + ' Solo limpia el atajo; sin sudo (ACL: solo Gerencia escribe).',
    ('dcasa_conversaciones', 'dcasa.respuesta.rapida', 'lista'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'dcasa.respuesta.rapida', 'texto_para'): PANEL_VENTAS,
    ('dcasa_conversaciones', 'res.partner', 'action_dcasa_ver_conversaciones'):
        'Devuelve la acción que abre el chat del contacto; busca su conversación con los permisos de quien llama y '
        'no escribe nada.',
    ('dcasa_conversaciones', 'crm.lead', 'action_dcasa_abrir_chat'):
        'Devuelve la acción que abre el chat de la oportunidad; la conversación se busca con los permisos de quien '
        'llama y no escribe nada.',
    ('dcasa_conversaciones', 'crm.team', 'action_your_pipeline'):
        OVERRIDE + ' Solo quita el filtro «Mi flujo» del contexto de la acción.',
    # --- dcasa_correo (correo a clientes por Resend) ----------------------------------------------------
    ('dcasa_correo', 'dcasa.conversacion', 'correo_de_cotizacion'):
        PANEL_VENTAS + ' Solo lee si «Enviar por correo» se puede usar (sin la clave ni datos de otro cliente).',
    ('dcasa_correo', 'dcasa.conversacion', 'enviar_cotizacion_correo'):
        PANEL_VENTAS + ' Solo cotizaciones abiertas del cliente de esa conversación; antidoble clic de 2 minutos.',
    ('dcasa_correo', 'sale.order', 'action_quotation_send'):
        OVERRIDE + ' Botón nativo «Enviar»: solo revisa el interruptor y el correo del cliente antes de super(); '
                   'sin sudo().',
    ('dcasa_correo', 'mail.mail', 'send'):
        OVERRIDE + ' Con la clave de Resend solo marca «no enviado» lo que la política no deja salir antes de super(); '
                   'mail.mail es solo de administradores (ACL).',
    ('dcasa_correo', 'res.config.settings', 'action_dcasa_correo_prueba'):
        'Exige base.group_system en el servidor; manda la prueba solo al correo de quien la pide.',
    # --- dcasa_sofia (Sofía, la asistente del CRM, 2026-11-05) ----------------------------------------------------
    ('dcasa_sofia', 'dcasa.sofia', 'panel'): SOFIA,
    ('dcasa_sofia', 'dcasa.sofia', 'analizar'):
        SOFIA + ' Revisar solo crea o pone al día propuestas (nada se cambia sin aprobación); una a la vez (candado) y '
                'no más de una por minuto.',
    ('dcasa_sofia', 'dcasa.sofia', 'aplicar'):
        SOFIA + ' Cada acción corre con los permisos de quien aprueba (sin sudo): asignar exige Gerencia; escribir va '
                'por enviar_respuesta (las mismas reglas que la pantalla de Conversaciones); guardar sus datos valida '
                'cada campo (solo los que Sofía propuso), no pisa lo que la ficha ya tiene y pasa por las reglas de '
                'Contactos.',
    ('dcasa_sofia', 'dcasa.sofia', 'descartar'): SOFIA,
    ('dcasa_sofia', 'dcasa.sofia.propuesta', 'write'):
        OVERRIDE + ' Si Sofía la pone al día con otra plantilla, descarta el texto que había redactado la IA; el '
                   'ACL es de solo lectura (nadie la escribe por RPC).',
    ('dcasa_sofia', 'dcasa.sofia', 'redactar_propuesta'):
        SOFIA + ' «Redactar de nuevo»: la propuesta pasa por la regla de registro (cada vendedora solo las suyas) y '
                'su candado; le pide el texto a Juan sin enviar nada y, si la IA no sirve, no cambia el mensaje.',
    ('dcasa_sofia', 'crm.lead', 'action_dcasa_sofia'): ACCION_VENTANA,
    # --- dcasa_zona_ataque (la Zona de Ataque, núcleo, 2026-12-06) -------------------------------------------------
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_cola'): ZONA_API + ' Solo lee.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_tarjeta'): ZONA_API + ' Solo lee.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_mensajes'):
        ZONA_API + ' Solo lee; a un agente no le da adjuntos sensibles ni su texto.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_enviar'):
        ZONA_API + ' Escribe SOLO por el QR y con todos los frenos: botón rojo, candado de turno, «No contactar», '
                   'un solo intento, guardia de salida (falla cerrado) y un envío repetido no sale dos veces.',
    ('dcasa_zona_ataque', 'dcasa.whatsapp.envio', 'action_enviar'):
        'Solo marca que el texto lo escribió la persona; el de siempre (dcasa_conversaciones) exige ventas.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_marcar_leido'):
        ZONA_API + ' Solo anota, para quien llama, hasta qué mensaje leyó de los chats de ese caso.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_tomar'): ZONA_API + ' Candado de turno (FOR UPDATE NOWAIT).',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_plantillas'):
        ZONA_API + ' Solo lee: las plantillas aprobadas del WhatsApp oficial, la firma y los productos del caso.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_enviar_plantilla'):
        ZONA_API + ' Escribe (un agente de IA solo por el MCP) con los mismos frenos que enviar_plantilla_oficial '
                   '(_za_enviar_plantilla): botón rojo, candado de turno, «No contactar», «ya compró», piloto, topes '
                   'del día y del mes, stock si la plantilla lo exige; queda en el libro de la Zona.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_devolver_al_asistente'):
        ZONA_API + ' Solo quien lo tiene o Gerencia; un agente no le quita el caso a una persona.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_descartar'):
        ZONA_API + ' Motivo de una lista fija; solo quien lo tiene o Gerencia; todo queda en el libro.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_marcar_desenlace'):
        ZONA_API + ' En qué quedó (desenlace.py): «Compró» a mano solo una persona (nunca un agente) y con nota; '
                   '«Perdido» es za_descartar con sus reglas; «Volver a escribir» con una fecha validada; candado de '
                   'turno; queda en el libro.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_poner_etapa_venta'):
        ZONA_API + ' Etiqueta de venta (etapa_venta.py): un agente solo las suaves; «Perdió interés» es za_descartar '
                   'con sus reglas; «Compró»/«Completado» en un caso abierto, solo una persona con nota; candado de '
                   'turno; queda en el libro.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_estado'): ZONA_API + ' Solo lee.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_pausar'):
        ZONA_API + ' Botón rojo: lo pausan Gerencia y la persona de la Zona (un agente no); queda en el libro y se '
                   'avisa a Gerencia.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_reanudar'): ZONA_API + ' Solo Gerencia reanuda el botón rojo.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_latido'): ZONA_API + ' Solo la persona de la Zona (y Gerencia).',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_esfuerzo'):
        ZONA_API + ' La persona ve el suyo; Gerencia, el de todas.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_puesta_en_marcha'):
        'Solo Gerencia y administración (_za_quien con solo_gerencia; un agente no, aunque tenga esos grupos): solo '
        'lee y arma la lista de qué falta encender; no cambia nada, no sugiere cifras de negocio y no devuelve '
        'secretos (de la cuenta bancaria solo los últimos números); cada chequeo va en su propio try y lo único que '
        'sale a la red es una pregunta corta al Worker de Juan.',
    ('dcasa_zona_ataque', 'dcasa.za.evento', 'write'): 'Bloquea: el libro de la Zona no se edita.',
    ('dcasa_zona_ataque', 'dcasa.za.evento', 'unlink'): 'Bloquea: el libro de la Zona no se borra.',
    ('dcasa_zona_ataque', 'dcasa.za.ruta', 'write'): 'Bloquea: la ruta del cliente no se edita.',
    ('dcasa_zona_ataque', 'dcasa.za.ruta', 'unlink'): 'Bloquea: la ruta del cliente no se borra.',
    ('dcasa_zona_ataque', 'dcasa.za.ajustes', 'create'): 'Bloquea: los ajustes son un solo registro; sin sudo.',
    ('dcasa_zona_ataque', 'dcasa.za.ajustes', 'unlink'): 'Bloquea: los ajustes no se borran.',
    ('dcasa_zona_ataque', 'dcasa.za.ajustes', 'write'):
        OVERRIDE + ' El botón rojo (pausada, quién y cuándo) solo cambia con sus botones: sin sudo, se niega; lo '
                   'demás lo cambia Gerencia por el ACL. «Cuentas de cada persona» exige Gerencia o un '
                   'administrador en el servidor y solo cambia «Es una cuenta de…» (con sudo).',
    ('dcasa_zona_ataque', 'dcasa.za.ajustes', 'action_abrir'): ACCION_VENTANA,
    ('dcasa_zona_ataque', 'dcasa.za.ajustes', 'action_pausar'):
        'Botón rojo del formulario: exige Gerencia o la persona de la Zona en el servidor.',
    ('dcasa_zona_ataque', 'dcasa.za.ajustes', 'action_reanudar'): 'Reanudar la Zona: exige Gerencia en el servidor.',
    # --- dcasa_zona_ataque: el bot de Telegram de la Zona (models/telegram_bot_zona.py) ---------------------------
    ('dcasa_zona_ataque', 'dcasa.za.ajustes', 'action_conectar_bot_zona'):
        'Registra el webhook del bot de la Zona: exige Gerencia en el servidor ANTES de tocar nada; nunca lo llama '
        'nada solo; el token solo se lee del entorno y no se escribe en ningún registro.',
    ('dcasa_zona_ataque', 'res.users', 'write'):
        OVERRIDE + ' «Es una cuenta de…» (dcasa_za_cuenta_de_id, persona_unica.py) solo lo cambian Gerencia o un '
                   'administrador: el servidor lo exige antes de escribir; lo demás sigue igual.',
    ('dcasa_zona_ataque', 'res.users', 'action_dcasa_za_vincular_telegram'):
        'Solo sobre el propio usuario, y solo si es persona de la Zona o Gerencia (no un agente de IA): el código se '
        'guarda con hash, vence en 10 minutos y sirve una vez.',
    # --- dcasa_zona_ataque: cliente propio, tres versiones, ráfaga y envío masivo (todos exigen el rol) ---------------
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_registrar_cliente'):
        ZONA_API + ' Solo la persona de la Zona y Gerencia (un agente no): normaliza el celular, no duplica la ficha, '
                   'rechaza a empleados, a quien pidió que no le escribamos y a quien habla ahora con Juan; la marca '
                   '«Cliente de la Zona» solo la leen la Zona y Gerencia.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_sugerencias'):
        ZONA_API + ' Solo lee: pide las tres versiones al Worker (el texto del cliente viaja como dato) y no '
                   'envía nada; sin Worker devuelve la causa, nunca un texto inventado.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_rafaga_siguiente'):
        ZONA_API + ' Solo lee: el siguiente de la cola con su mensaje sugerido; apagada si Ajustes no trae el '
                   'tope por hora.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_rafaga_enviar'):
        ZONA_API + ' Un toque por _za_enviar (todos los frenos y la guardia de salida) con el límite por hora de '
                   'Panamá apartado con un UPDATE condicional; un doble clic no sale dos veces.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_rafaga_saltar'):
        ZONA_API + ' Solo anota en la tanda de quien llama que deja a ese cliente para después.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_rafaga_terminar'): ZONA_API + ' Solo cierra la tanda de quien llama.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_lote_actual'):
        ZONA_API + ' Solo lee: cada persona ve sus listas; Gerencia y los agentes, todas.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_lote_armar'):
        ZONA_API + ' Solo la persona de la Zona y Gerencia: arma o completa la lista en BORRADOR con las reglas '
                   'de Sofía; no envía nada.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_lote_vista_previa'):
        ZONA_API + ' Solo lee: el mensaje exacto de cada cliente; cada persona ve sus listas.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_lote_quitar'):
        ZONA_API + ' Solo la persona de la Zona y Gerencia, solo antes de que salga el mensaje; queda en el libro.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_lote_descartar'):
        ZONA_API + ' Solo la persona de la Zona y Gerencia: deja sin enviar lo que falta; queda en el libro.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_lote_redactar'):
        ZONA_API + ' Solo la persona de la Zona y Gerencia, solo en una lista en borrador: le pide el mensaje a Juan '
                   'sin enviar nada; sin IA que sirva el texto no cambia.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_lote_editar'):
        ZONA_API + ' Solo la persona de la Zona y Gerencia, solo en una lista en borrador: el texto pasa por la '
                   'guardia de salida antes de guardarse; queda en el libro.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_lote_aprobar'):
        ZONA_API + ' SOLO la persona de la Zona (ni Gerencia ni un agente) y solo su lista: cada mensaje sale por '
                   '_za_enviar con todos los frenos, el botón rojo y el límite por hora; sin tope en Ajustes no se '
                   'aprueba; el candado de la lista (FOR UPDATE NOWAIT) evita aprobar dos veces a la vez.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_lote_resultados'):
        ZONA_API + ' Solo lee: respuestas, compras (hito «Compró» de la ruta) y bajas de una lista.',
    # --- dcasa_zona_ataque: el cierre de ventas (cotizar, mandar por el QR, comprobantes para Caja) ---------------
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_buscar_productos'):
        ZONA_API + ' Solo lee: productos con su precio + ITBMS y sus existencias reales.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_cotizar'):
        ZONA_API + ' Arma la cotización de borrador del caso: el precio sale del catálogo (uno a mano se rechaza), el '
                   'descuento no pasa del tope de la Zona (vacío = ninguno) y el envío sale de la calculadora.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_quitar_linea'):
        ZONA_API + ' Solo quita líneas de las cotizaciones que armó la Zona para ese caso.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_enviar_cotizacion'):
        ZONA_API + ' Escribe SOLO por el QR y con todos los frenos (botón rojo, candado de turno, «No contactar», '
                   'guardia de salida que falla cerrado, un envío repetido no sale dos veces).',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_enviar_foto_catalogo'):
        ZONA_API + ' Escribe SOLO por el QR y con todos los frenos; solo fotos de productos publicados.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_enviar_pago'):
        ZONA_API + ' Escribe SOLO por el QR y con todos los frenos; solo con lo que ya existe (enlace del pedido, '
                   'Tilopay, Yappy, cuenta de la empresa): no inventa datos bancarios ni montos.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_enlace_de_pago'):
        ZONA_API + ' No manda nada: revisa que la ficha del cliente esté completa (nombre y apellidos, cédula, correo, '
                   'dirección exacta y celular) y, solo así, deja ESA venta sin pagar lista para pagarse completa en '
                   'línea y devuelve su enlace con el access_token. Solo ventas del cliente del caso, cobrables y sin '
                   'pago; no inventa datos ni montos.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_datos_para_confirmar'):
        ZONA_API + ' Solo la persona o Gerencia (un agente no): el texto con los datos del cliente del caso y de su '
                   'cotización, para que él los confirme. Solo lee; no manda ni guarda nada.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_enviar_factura'):
        ZONA_API + ' Escribe SOLO por el QR y con todos los frenos; solo facturas publicadas del cliente del caso.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_enviar_comprobante_a_caja'):
        ZONA_API + ' Solo la persona o Gerencia (un agente no): manda el comprobante a Caja, lo marca sensible y '
                   'marca el pedido como pago de la Zona; NO confirma ningún pago.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_es_comprobante'):
        ZONA_API + ' Solo la persona o Gerencia (un agente no), en un mensaje del cliente de los chats del caso: dice '
                   'si la foto es un comprobante; de las dos formas queda sensible y lo que Caja ya tiene no se '
                   'cambia.',
    ('dcasa_zona_ataque', 'dcasa.conversacion', 'mandar_a_caja'):
        '«Mandar a Caja» en Conversaciones: solo la persona de la Zona, Gerencia y los administradores, con el '
        'interruptor caja_conversaciones (apagado de fábrica); un mensaje del cliente de ese chat y una venta suya que '
        'quien llama puede ver. Las reglas son las de la Zona (dcasa.comprobante.reglas); no confirma ningún pago.',
    ('dcasa_zona_ataque', 'dcasa.conversacion', 'es_comprobante'):
        'El mismo permiso y el mismo interruptor que mandar_a_caja: solo dice si la foto es un comprobante y la deja '
        'sensible.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_proponer_comprobante'):
        ZONA_API + ' Solo deja la propuesta («cuadra» o «no cuadra»); no valida ni registra ningún pago.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_comprobantes'):
        ZONA_API + ' Solo lee: la lista SIN imagen ni texto del cliente (con caso_id, solo la de ese caso).',
    # --- La franja del pedido (rediseño de Hillary, 2026-12-19) -------------------------------------------------------
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_franja_pedido'):
        ZONA_API + ' Solo lee: el paso del pago (lo dice Caja o la pasarela; la Zona nunca lo declara) y el de Bodega.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_avisar_a_bodega'):
        ZONA_API + ' Solo la persona o Gerencia (un agente no), con el pago ya confirmado y la venta del cliente del '
                   'caso: deja una nota en la salida de bodega y un asiento en el libro; no toca inventario ni pagos.',
    # --- La caja de escribir de la Zona con las herramientas de Conversaciones y «🚚 Envío» (2026-12-18) -------------
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_caja'):
        ZONA_API + ' Solo lee: las respuestas rápidas (las mismas de Conversaciones), a quién mencionar y los límites.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_texto_rapida'):
        ZONA_API + ' Solo arma el texto de una respuesta rápida para la caja (con los frenos del caso); no envía nada: '
                   'sale con za_enviar y todos sus frenos.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_guardar_rapida'):
        ZONA_API + ' Crea (solo agrega, no cambia ni borra) una respuesta rápida: Gerencia de ventas con sus permisos '
                   'y la persona de la Zona con sudo tras revisar su rol (2026-12-19); un agente de IA no.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_reintentar'):
        ZONA_API + ' «Reintentar» un mensaje de la Zona que no salió (ya pasó por la guardia), con los frenos '
                   'del caso (botón rojo, «No contactar» y candado de turno). Solo mensajes del caso.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_resumen'):
        ZONA_API + ' Solo la persona o Gerencia (un agente no): el resumen con IA de Conversaciones del chat del caso, '
                   'con su interruptor y su regla de lo escondido. No escribe al cliente.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_cotizaciones'):
        ZONA_API + ' Solo lee: las cotizaciones abiertas del cliente del caso (nunca las de otro caso de la Zona).',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_subir_adjunto'):
        ZONA_API + ' Sube un archivo propio para el próximo mensaje del caso (mismos tipos y tope que Conversaciones, '
                   'mira el contenido; con los frenos del caso). No envía nada: sale con za_enviar.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_descartar_adjunto'):
        ZONA_API + ' Solo borra un archivo SIN enviar que subió el mismo usuario.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_nota'):
        ZONA_API + ' Nota interna (nunca sale al cliente) en el chat del QR y en el libro; menciona solo al equipo de '
                   'ventas, como agregar_nota de Conversaciones.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_envio_buscar'):
        ZONA_API + ' Solo lee: los lugares de la calculadora de envíos con el precio del motor del servidor.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_envio_precio'):
        ZONA_API + ' Solo lee: el precio del motor de envíos, su ITBMS y el texto que se le mandaría al cliente.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_enviar_envio'):
        ZONA_API + ' Escribe por el camino de la Zona (_za_mandar) con todos los frenos; el texto y el monto los arma '
                   'el servidor con el motor de envíos (la pantalla no manda montos).',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_envio_a_la_cotizacion'):
        ZONA_API + ' Suma el envío del motor a la cotización de la Zona del caso (lo mismo que za_cotizar con envío); '
                   'no le escribe al cliente.',
    # --- dcasa_zona_ataque: «🚚 Envío» con la ubicación exacta (models/envio_ubicacion.py, 2026-12-19) ------------
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_envio_ubicacion'):
        ZONA_API + ' Solo lee: la zona y el origen del punto de entrega del cliente del caso y si se le pidió el '
                   'enlace del mapa (las coordenadas van solo dentro de los botones de Waze y Google Maps).',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_envio_con_ubicacion'):
        ZONA_API + ' Solo lee: el precio del motor de envíos para el lugar de la tabla del punto del cliente (el mismo '
                   'que usa Juan); no manda nada.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_envio_agregar_con_ubicacion'):
        ZONA_API + ' Suma a la cotización de la Zona del caso el envío del motor para el punto del cliente y pone esa '
                   'dirección como la de entrega; candado de turno; no le escribe al cliente.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_pedir_ubicacion'):
        ZONA_API + ' Crea el enlace del mapa de un solo uso (el de Juan) amarrado al caso y lo manda por el camino de '
                   'la Zona (_za_mandar) con todos los frenos; el texto lo arma el servidor.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_poner_ubicacion'):
        ZONA_API + ' Guarda como punto de entrega del cliente del caso un enlace de mapa o unas coordenadas que valida '
                   'el servidor (dcasa_ubicacion: solo Panamá y hosts de mapas); candado de turno.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_como_se_entrega'):
        ZONA_API + ' Solo lee: las cotizaciones abiertas del cliente del caso, cómo se entrega cada una y la zona de '
                   'la casa de su compra anterior; sin coordenadas.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_poner_entrega'):
        ZONA_API + ' Cambia cómo se entrega UNA cotización abierta del cliente del caso (dcasa.envio.reglas): precios '
                   'solo de la tabla de envíos (Uno Express, el que ponga la persona, con nota); nunca una venta '
                   'confirmada, pagada o con un pago en curso; candado de turno; no le escribe al cliente.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_sumar_ubicacion'):
        ZONA_API + ' Suma a una cotización abierta del cliente del caso el envío de la ubicación que mandó en SU chat; '
                   'los mismos frenos que za_poner_entrega; no le escribe al cliente.',
    ('dcasa_zona_ataque', 'sale.order', 'action_confirm'):
        OVERRIDE + ' Envío o retiro obligatorio (2026-12-19): con el interruptor de Ventas o de Juan encendido '
                   '(apagados de fábrica), una venta de ese origen no se confirma sin decir cómo se entrega; corre '
                   'como el usuario; con sudo() solo LEE el pedido, su destino y el estado de los pagos; no escribe '
                   'nada.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_cerrar_venta'):
        ZONA_API + ' Solo devuelve al panel de ventas una venta que YA tiene un pago confirmado (lo dice el dinero, no '
                   'la Zona); no confirma ni calcula nada de dinero.',
    ('dcasa_zona_ataque', 'dcasa.za.comprobante', 'write'):
        'Bloquea: el comprobante solo cambia con sus botones (el servidor, con sudo ya comprobado que es Caja).',
    ('dcasa_zona_ataque', 'dcasa.za.comprobante', 'unlink'): 'Bloquea: los comprobantes no se borran.',
    ('dcasa_zona_ataque', 'dcasa.za.comprobante', 'create'):
        OVERRIDE + ' Después de crear (con los permisos de siempre) solo manda el aviso al instante por Telegram a la '
        'gente de la Zona (avisos_al_instante.py); no cambia qué se crea ni quién puede.',
    ('dcasa_zona_ataque', 'dcasa.za.comprobante', 'action_validar'):
        'Exige Caja (no un agente) en el servidor y solo devuelve la acción que abre el asistente; no escribe.',
    ('dcasa_zona_ataque', 'dcasa.za.comprobante', 'action_rechazar'):
        'Exige Caja (no un agente) en el servidor y solo devuelve la acción que abre el asistente; no escribe.',
    ('dcasa_zona_ataque', 'dcasa.za.comprobante', 'action_ver_pedido'): ACCION_VENTANA,
    ('dcasa_zona_ataque', 'dcasa.za.comprobante', 'inicio_pagos'):
        'Tarjeta «Pagos por validar» del Inicio: con su interruptor apagado, o si quien mira no es Caja (o es un '
        'agente), devuelve None; nunca la imagen ni el texto del cliente. Solo lee: también lo validado y lo '
        'rechazado de hoy para la vista de columnas (arrastrar usa inicio_si_entro e inicio_no_entro, sin nada nuevo).',
    ('dcasa_zona_ataque', 'dcasa.za.comprobante', 'inicio_si_entro'):
        'Exige el interruptor, Caja (no un agente) y no haberlo mandado uno mismo; bloquea la fila y registra el pago '
        'con «Pagar» COMO EL USUARIO, sin sudo.',
    ('dcasa_zona_ataque', 'dcasa.za.comprobante', 'inicio_otro_monto'):
        'Exige el interruptor, Caja (no un agente), no haberlo mandado uno mismo y que no sea su propia compra; no '
        'registra ni rechaza: el sudo solo lo deja «a mano» y avisa a quien lo mandó.',
    ('dcasa_zona_ataque', 'dcasa.za.comprobante', 'action_ya_registrado'):
        'Exige Caja (no un agente), no haberlo mandado uno mismo y que no sea su propia compra; bloquea la fila y solo '
        'cierra uno marcado «a mano», sin registrar ningún pago.',
    ('dcasa_zona_ataque', 'dcasa.za.comprobante', 'inicio_no_entro'):
        'Exige el interruptor, Caja (no un agente) y no haberlo mandado uno mismo; el sudo solo escribe el estado y el '
        'motivo.',
    ('dcasa_zona_ataque', 'dcasa.juan.ajustes', 'write'):
        OVERRIDE + ' Al apagar «WhatsApp interno» cierra las preguntas de pago abiertas; no cambia quién puede '
                   'escribir los ajustes.',
    ('dcasa_zona_ataque', 'payment.link.wizard', 'default_get'):
        OVERRIDE + ' «Generar un enlace de pago»: arranca el reloj solo si quien llama puede usar esa ventana y '
                   'ver esa venta (check_access en los dos).',
    ('dcasa_zona_ataque', 'dcasa.za.comprobante.validar', 'default_get'):
        OVERRIDE + ' Exige Caja y un comprobante por validar antes de ofrecer nada.',
    ('dcasa_zona_ataque', 'dcasa.za.comprobante.validar', 'action_confirmar'):
        ASISTENTE + ' Exige Caja (no un agente) en el servidor y registra el pago con «Pagar» COMO EL USUARIO, sin '
                    'sudo: lo que Caja no cobra, aquí tampoco.',
    ('dcasa_zona_ataque', 'dcasa.za.comprobante.rechazar', 'default_get'):
        OVERRIDE + ' Exige Caja y un comprobante por validar antes de ofrecer nada.',
    ('dcasa_zona_ataque', 'dcasa.za.comprobante.rechazar', 'action_confirmar'):
        ASISTENTE + ' Exige Caja (no un agente) en el servidor; el sudo solo escribe el estado y el motivo.',
    # --- dcasa_zona_ataque: la medición (atribución de ventas, comisión y resultados), 2026-12-06 -----------------
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_enlace'):
        ZONA_API + ' Solo crea (una vez) y devuelve el código del enlace a la tienda web de un caso de la cola.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_resultados'):
        'API de la pantalla de resultados: exige Gerencia o administración en el servidor (_za_quien, solo_gerencia) '
        'ANTES de leer con sudo; valida periodo y filtro; solo lee.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_entradas_por_mes'):
        '«Entradas por mes» de Resultados (2026-12-20): exige Gerencia o administración en el servidor (_za_quien, '
        'solo_gerencia) ANTES de leer con sudo; valida los meses (AAAA-MM, máx. 24); solo cuentas y montos, lee.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_mis_resultados'):
        'Pestaña «Resultados» de la persona: exige persona de la Zona o Gerencia (un agente, no) y solo devuelve SUS '
        'cifras (nada de las vendedoras ni de otras personas); valida los días; solo lee.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_registrar_pago'):
        'Exige Gerencia o administración en el servidor ANTES del asiento; solo anota un pago en el libro de la '
        'comisión (que nadie edita ni borra), sin pasar de lo pendiente y con nota; candado de base por persona.',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'za_ajustar_comision'):
        'Exige Gerencia o administración en el servidor ANTES del asiento; solo anota un ajuste con motivo en el libro '
        'de la comisión (otro asiento: lo anterior no se toca).',
    ('dcasa_zona_ataque', 'dcasa.za.caso', 'create'):
        OVERRIDE + ' Solo fija, una vez, cuándo empezó la Zona (ajustes) al abrirse el primer caso; sin sudo().',
    ('dcasa_zona_ataque', 'dcasa.za.atribucion', 'unlink'):
        'Bloquea: una venta atribuida no se borra (si se deshizo la venta, queda anulada); ni los permisos de nadie '
        'la escriben (ACL de solo lectura).',
    ('dcasa_zona_ataque', 'dcasa.za.comision.movimiento', 'write'): 'Bloquea: el libro de la comisión no se edita.',
    ('dcasa_zona_ataque', 'dcasa.za.comision.movimiento', 'unlink'): 'Bloquea: el libro de la comisión no se borra.',
    ('dcasa_zona_ataque', 'dcasa.za.comision.reglas', 'create'):
        'Exige Gerencia o administración en el servidor (AccessError); numera la versión con candado, solo deja '
        'cifras hacia adelante y escribe quién la guardó; sin sudo().',
    ('dcasa_zona_ataque', 'dcasa.za.comision.reglas', 'write'): 'Bloquea: las versiones de las cifras no se editan.',
    ('dcasa_zona_ataque', 'dcasa.za.comision.reglas', 'unlink'): 'Bloquea: las versiones de las cifras no se borran.',
    ('dcasa_zona_ataque', 'sale.order', 'create'):
        OVERRIDE + ' Descarta, al crear, el código del enlace de la Zona y el canal de compra (los pone solo el '
                   'sistema, con una llave interna que por RPC nunca llega); sin sudo().',
    ('dcasa_zona_ataque', 'sale.order', 'write'):
        OVERRIDE + ' Niega escribir a mano el código del enlace de la Zona, el canal de compra y el dato de la venta '
                   'atribuida (solo el sistema, con una llave interna); lo demás sigue igual; sin sudo().',
    ('dcasa_zona_ataque', 'sale.order', 'default_get'):
        OVERRIDE + ' Quita los valores por omisión de los datos de la medición (un default_* del contexto no los '
                   'fabrica); solo lee.',
    ('dcasa_zona_ataque', 'account.move', 'button_draft'):
        OVERRIDE + ' Antes de volver a borrador, anula la venta atribuida a la Zona (con asientos contrarios); nunca '
                   'frena la factura si la medición falla; sin sudo() sobre la factura.',
    ('dcasa_zona_ataque', 'account.move', 'button_cancel'):
        OVERRIDE + ' Antes de cancelar, anula la venta atribuida a la Zona (con asientos contrarios); nunca frena la '
                   'factura si la medición falla; sin sudo() sobre la factura.',
    # --- dcasa_zona_ataque: campos que solo escribe el sistema y el pago de la factura (2026-12-07) --
    ('dcasa_zona_ataque', 'dcasa.za.protegido', 'default_get'):
        OVERRIDE + ' Quita los valores por omisión de los campos de la Zona (un default_* del contexto no los '
                   'fabrica); solo lee.',
    ('dcasa_zona_ataque', 'dcasa.za.protegido', 'create'):
        OVERRIDE + ' Descarta al crear los campos de la Zona (los pone solo el sistema, con una llave interna que '
                   'por RPC nunca llega); sin sudo().',
    ('dcasa_zona_ataque', 'dcasa.za.protegido', 'write'):
        OVERRIDE + ' Niega (AccessError) escribir a mano los campos de la Zona; lo demás sigue igual; sin sudo().',
    ('dcasa_zona_ataque', 'res.partner', 'default_get'):
        OVERRIDE + ' Quita los valores por omisión de los campos de la Zona (un default_* del contexto no los '
                   'fabrica); solo lee.',
    ('dcasa_zona_ataque', 'res.partner', 'create'):
        OVERRIDE + ' Descarta al crear los campos de la Zona (los pone solo el sistema, con una llave interna que '
                   'por RPC nunca llega); sin sudo().',
    ('dcasa_zona_ataque', 'res.partner', 'write'):
        OVERRIDE + ' Niega (AccessError) escribir a mano los campos de la Zona; lo demás sigue igual; sin sudo().',
    ('dcasa_zona_ataque', 'crm.lead', 'default_get'):
        OVERRIDE + ' Quita los valores por omisión de los campos de la Zona (un default_* del contexto no los '
                   'fabrica); solo lee.',
    ('dcasa_zona_ataque', 'crm.lead', 'create'):
        OVERRIDE + ' Descarta al crear los campos de la Zona (los pone solo el sistema, con una llave interna que '
                   'por RPC nunca llega); sin sudo().',
    ('dcasa_zona_ataque', 'crm.lead', 'write'):
        OVERRIDE + ' Niega (AccessError) escribir a mano los campos de la Zona; lo demás sigue igual; sin sudo().',
    ('dcasa_zona_ataque', 'dcasa.conversacion', 'default_get'):
        OVERRIDE + ' Quita los valores por omisión de los campos de la Zona (un default_* del contexto no los '
                   'fabrica); solo lee.',
    ('dcasa_zona_ataque', 'dcasa.conversacion', 'create'):
        OVERRIDE + ' Descarta al crear los campos de la Zona (los pone solo el sistema, con una llave interna que '
                   'por RPC nunca llega); sin sudo().',
    ('dcasa_zona_ataque', 'dcasa.conversacion', 'write'):
        OVERRIDE + ' Niega (AccessError) escribir a mano los campos de la Zona; lo demás sigue igual; sin sudo().',
    ('dcasa_zona_ataque', 'dcasa.conversacion', 'iniciar_panel'):
        PANEL_VENTAS + ' Agrega solo si el enlace de pago de las vendedoras está encendido (un booleano).',
    ('dcasa_zona_ataque', 'dcasa.conversacion', 'ficha'):
        PANEL_VENTAS + ' Con el enlace de pago de las vendedoras encendido agrega las ventas del cliente del chat que '
                       'se pueden cobrar, buscadas como el usuario (las reglas de registro: la vendedora, las suyas).',
    ('dcasa_zona_ataque', 'dcasa.conversacion', 'hilo'):
        PANEL_VENTAS + ' Solo a quien tiene «🚚 Envío» y en sus chats, agrega la tarjeta de la ubicación (sin '
                       'coordenadas) al mensaje que la tenga.',
    ('dcasa_zona_ataque', 'dcasa.conversacion', 'enviar_cotizacion'):
        PANEL_VENTAS + ' Después de mandarla borra «Total que tiene el cliente» de esa cotización.',
    ('dcasa_zona_ataque', 'sale.order', 'action_quotation_sent'):
        OVERRIDE + ' Después de super() borra «Total que tiene el cliente» (el cliente ya tiene el de ahora).',
    ('dcasa_zona_ataque', 'dcasa.conversacion', 'envio_ubicacion'):
        ENVIO_CHAT + ' Solo lee: la zona del punto del cliente (coordenadas solo dentro de los botones de mapas), sus '
                     'cotizaciones y si se le pidió la ubicación.',
    ('dcasa_zona_ataque', 'dcasa.conversacion', 'envio_buscar'):
        ENVIO_CHAT + ' Solo lee la tabla de envíos.',
    ('dcasa_zona_ataque', 'dcasa.conversacion', 'envio_precio'):
        ENVIO_CHAT + ' Solo lee: el precio del motor de envíos; no manda nada.',
    ('dcasa_zona_ataque', 'dcasa.conversacion', 'envio_poner_entrega'):
        ENVIO_CHAT + ' Cambia cómo se entrega UNA cotización abierta del cliente del chat que quien llama puede '
                     'escribir; precios solo de la tabla (Uno Express, el que ponga la persona, con nota); nunca '
                     'una venta confirmada, pagada o con un pago en curso.',
    ('dcasa_zona_ataque', 'dcasa.conversacion', 'envio_sumar_ubicacion'):
        ENVIO_CHAT + ' Suma el envío de la ubicación que el cliente mandó en ESE chat; los mismos frenos.',
    ('dcasa_zona_ataque', 'dcasa.conversacion', 'envio_pedir_ubicacion'):
        ENVIO_CHAT + ' Manda el enlace del mapa de un solo uso por enviar_respuesta; el texto lo arma el servidor.',
    ('dcasa_zona_ataque', 'dcasa.conversacion', 'envio_poner_ubicacion'):
        ENVIO_CHAT + ' Guarda como punto del cliente del chat un enlace de mapa o coordenadas que valida el servidor.',
    ('dcasa_zona_ataque', 'dcasa.conversacion', 'enlace_de_pago'):
        PANEL_VENTAS + ' «🔗 Enlace de pago» de las vendedoras: rechaza (AccessError) con su interruptor '
                       'apagado (Ajustes de la Zona, solo Gerencia lo cambia); la conversación pasa por '
                       '_para_panel y la venta tiene que ser del cliente del chat y legible por el usuario ANTES '
                       'de cualquier sudo; las reglas son las de la Zona (dcasa.enlace.pago) y «Enviar» sale por '
                       'enviar_respuesta.',
    ('dcasa_zona_ataque', 'payment.transaction', 'create'):
        OVERRIDE + ' Solo frena: con el enlace para completar datos, un pago que no es por el total no se abre.',
    ('dcasa_zona_ataque', 'dcasa.conversacion', 'datos_para_confirmar'):
        PANEL_VENTAS + ' «Copiar datos»: rechaza (AccessError) con el interruptor del enlace de pago de las vendedoras '
                       'apagado; la conversación pasa por _para_panel y la venta tiene que ser del cliente del chat y '
                       'legible por el usuario ANTES del sudo. Solo lee.',
    ('dcasa_zona_ataque', 'dcasa.conversacion', 'devolver'):
        PANEL_VENTAS + ' En el WhatsApp oficial de un caso abierto de la Zona, la persona o el agente de la Zona lo '
                       'devuelven por za_devolver_al_asistente (exige el rol de la Zona y el turno en el servidor); lo '
                       'demás sigue igual.',
    ('dcasa_zona_ataque', 'dcasa.mensaje', 'default_get'):
        OVERRIDE + ' Quita los valores por omisión de los campos de la Zona (un default_* del contexto no los '
                   'fabrica); solo lee.',
    ('dcasa_zona_ataque', 'dcasa.mensaje', 'create'):
        OVERRIDE + ' Descarta al crear los campos de la Zona (los pone solo el sistema, con una llave interna que '
                   'por RPC nunca llega); sin sudo().',
    ('dcasa_zona_ataque', 'dcasa.mensaje', 'write'):
        OVERRIDE + ' Niega (AccessError) escribir a mano los campos de la Zona; lo demás sigue igual; sin sudo().',
    ('dcasa_zona_ataque', 'account.move', 'create'):
        OVERRIDE + ' Descarta al crear el estado de pago y el saldo que vengan de afuera (el formulario los manda): '
                   'los calcula el sistema; sin sudo().',
    ('dcasa_zona_ataque', 'account.move', 'write'):
        OVERRIDE + ' Niega (AccessError) escribir a mano el estado de pago, el saldo o el pago de origen de una '
                   'factura (C1); deja «Bloquear pago» de Odoo; sin sudo().',
    # --- dcasa_nomina: adelantos y préstamos (G7) y comprobante de pago por correo (G4), 2026-10-22 ----------------
    ('dcasa_nomina', 'dcasa.nomina.prestamo', 'create'):
        'Exige «Administra la nómina» en el servidor y solo deja escribir los datos del borrador (el estado, la '
        'autorización y el pago, nunca); sin sudo().',
    ('dcasa_nomina', 'dcasa.nomina.prestamo', 'write'):
        'Exige «Administra la nómina»; el estado, la autorización y el pago solo cambian con los botones (sudo ya '
        'comprobado); un adelanto autorizado no cambia de monto ni de cuotas.',
    ('dcasa_nomina', 'dcasa.nomina.prestamo', 'action_aprobar'):
        'Autorizar exige Gerencia o administrador en el servidor (G7) ANTES del sudo que cambia el estado.',
    ('dcasa_nomina', 'dcasa.nomina.prestamo', 'action_entregar'):
        NOMINA_BOTON + ' El pago se crea como el usuario (sin sudo), contra la cuenta de adelantos configurada.',
    ('dcasa_nomina', 'dcasa.nomina.prestamo', 'action_cancelar'): NOMINA_BOTON,
    ('dcasa_nomina', 'dcasa.nomina.prestamo', 'action_borrador'): NOMINA_BOTON,
    ('dcasa_nomina', 'dcasa.nomina.linea', 'action_enviar_comprobante'):
        'Exige «Administra la nómina» y check_access(write) en el servidor ANTES del sudo que arma el PDF y el correo; '
        'solo de planillas confirmadas y con el interruptor de correos de D\'CASA encendido.',
    ('dcasa_nomina', 'dcasa.nomina.planilla', 'action_enviar_comprobantes'):
        'Exige «Administra la nómina» y check_access(write) en el servidor ANTES del sudo que arma los PDF y los '
        'correos; solo de planillas confirmadas y con el interruptor de correos de D\'CASA encendido.',
    # --- dcasa_contabilidad: ZIP de comprobantes (I6) ------------------------------------------------------------
    ('dcasa_contabilidad', 'dcasa.comprobantes.paquete', 'create'):
        'Exige contabilidad, Gerencia o administrador en el servidor; solo el periodo (la lista de documentos y los '
        'archivos los pone el sistema); sin sudo().',
    ('dcasa_contabilidad', 'dcasa.comprobantes.paquete', 'write'):
        'Exige contabilidad, Gerencia o administrador y solo deja cambiar el periodo: la lista de documentos que el '
        'cron mete al ZIP (con sudo) nunca se escribe por RPC.',
    ('dcasa_contabilidad', 'dcasa.comprobantes.paquete', 'action_preparar'):
        'Exige contabilidad, Gerencia o administrador; la lista de documentos se busca COMO el usuario (sin sudo): '
        'solo entra lo que esa persona puede ver.',
    # --- dcasa_existencias: mermas (F6), bitácora de bodega y alertas (etapa 4), 2026-10-22 ------------------------
    ('dcasa_existencias', 'dcasa.existencias.config', 'write'):
        'Exige Gerencia o administrador en el servidor (además del ACL); sin sudo().',
    ('dcasa_existencias', 'dcasa.existencias.config', 'action_abrir'):
        'Exige Gerencia o administrador en el servidor; solo crea (vacío) y abre el ajuste de la empresa activa.',
    ('dcasa_existencias', 'dcasa.existencias.config', 'action_contabilizar_pendientes'):
        'Exige Gerencia o administrador en el servidor ANTES del sudo que busca y contabiliza las mermas pendientes.',
    ('dcasa_existencias', 'dcasa.bitacora.bodega', 'create'):
        'Solo el sistema (sudo) escribe la bitácora: cualquier otro create falla.',
    ('dcasa_existencias', 'dcasa.bitacora.bodega', 'write'):
        'Siempre falla: la bitácora no se edita.',
    ('dcasa_existencias', 'stock.quant', 'action_apply_inventory'):
        OVERRIDE + ' Sin motivo exige Gerencia y devuelve la ventana del motivo; con motivo, Odoo; sin sudo().',
    ('dcasa_existencias', 'stock.quant', 'create'):
        OVERRIDE + ' Agrega: «A la mano» directo sin motivo no se escribe (hay que contar y aplicar); sin sudo().',
    ('dcasa_existencias', 'stock.quant', 'write'):
        OVERRIDE + ' Agrega: «A la mano» directo sin motivo no se escribe (hay que contar y aplicar); sin sudo().',
    ('dcasa_existencias', 'stock.inventory.adjustment.name', 'action_apply'):
        ASISTENTE + ' Además exige el motivo escrito; el ajuste pasa por el candado de Gerencia de stock.quant.',
    ('dcasa_existencias', 'stock.move.line', 'action_revert_inventory'):
        OVERRIDE + ' Deshacer un ajuste exige el gerente de Inventario (Gerencia); queda en la bitácora.',
    ('dcasa_existencias', 'stock.move.line', 'create'):
        OVERRIDE + ' Mover hacia o desde «Ajuste de inventario» o «Desecho» exige Gerencia; sin sudo().',
    ('dcasa_existencias', 'stock.move.line', 'write'):
        OVERRIDE + ' Mover hacia o desde «Ajuste de inventario» o «Desecho» exige Gerencia; sin sudo().',
    ('dcasa_existencias', 'stock.move', 'create'):
        OVERRIDE + ' Mover hacia o desde «Ajuste de inventario» o «Desecho» exige Gerencia; sin sudo().',
    ('dcasa_existencias', 'stock.move', 'write'):
        OVERRIDE + ' Mover hacia o desde «Ajuste de inventario» o «Desecho» exige Gerencia; sin sudo().',
    ('dcasa_existencias', 'stock.scrap', 'action_validate'):
        OVERRIDE + ' Dar de baja una merma exige el gerente de Inventario (Gerencia), el código y el costo; el asiento '
                   'y la bitácora se escriben con sudo después de comprobarlo.',
    ('dcasa_existencias', 'stock.scrap', 'do_scrap'):
        OVERRIDE + ' La misma regla que «Dar de baja» (Gerencia, código y costo) antes de super().',
    ('dcasa_existencias', 'dcasa.merma.resumen', 'action_ver_mermas'):
        ASISTENTE + ' Exige el gerente de Inventario; solo devuelve la acción de la lista.',
    ('dcasa_existencias', 'dcasa.merma.resumen', 'action_reclamo'):
        ASISTENTE + ' Exige el gerente de Inventario; solo abre el asistente del reclamo.',
    ('dcasa_existencias', 'dcasa.merma.resumen', 'action_contabilizar'):
        ASISTENTE + ' Llama a action_contabilizar_pendientes, que exige Gerencia o administrador.',
    ('dcasa_existencias', 'dcasa.merma.resumen', 'action_abrir'):
        'Exige el gerente de Inventario; crea el resumen del mes (sin datos que guardar) y lo abre.',
    ('dcasa_existencias', 'dcasa.merma.reclamo', 'action_imprimir'):
        ASISTENTE + ' Exige el gerente de Inventario; solo devuelve el PDF del reclamo.',
    ('dcasa_existencias', 'dcasa.merma.reclamo', 'action_marcar_reclamadas'):
        ASISTENTE + ' Exige el gerente de Inventario en el servidor ANTES del sudo que marca las mermas.',
    # --- dcasa_existencias: «Ventas por permitir» (permiso de Gerencia para vender lo apartado, 2026-12-26) -------
    ('dcasa_existencias', 'sale.order', 'action_dcasa_permiso_apartado'):
        PERMISO_APARTADO_PEDIR,
    ('dcasa_existencias', 'account.move', 'action_dcasa_permiso_apartado'):
        PERMISO_APARTADO_PEDIR,
    ('dcasa_existencias', 'sale.order', 'unlink'):
        OVERRIDE + ' Antes de borrar cierra el permiso que esperaba a Gerencia (solo cambia su estado).',
    ('dcasa_existencias', 'account.move', 'unlink'):
        OVERRIDE + ' Antes de borrar cierra el permiso que esperaba a Gerencia (solo cambia su estado).',
    ('dcasa_existencias', 'account.move', 'button_cancel'):
        OVERRIDE + ' Al anular cierra el permiso que esperaba a Gerencia (solo cambia su estado).',
    ('dcasa_existencias', 'stock.picking', 'button_validate'):
        OVERRIDE + ' Lo vendido con permiso de Gerencia sale con su cantidad pedida (sin pasar de lo permitido) y se '
                   'anota cómo quedaron las existencias; la entrega se valida como el usuario, con sus permisos.',
    ('dcasa_existencias', 'dcasa.permiso.venta', 'create'):
        OVERRIDE + ' Lo NIEGA a quien no es el sistema: un permiso se pide desde el pedido o la factura.',
    ('dcasa_existencias', 'dcasa.permiso.venta', 'write'):
        OVERRIDE + ' Solo Gerencia (nunca un agente ni Brian), solo la nota y la casilla del día, y solo mientras '
                   'espera; lo demás lo escribe el sistema.',
    ('dcasa_existencias', 'dcasa.permiso.venta.linea', 'create'):
        OVERRIDE + ' Lo NIEGA a quien no es el sistema.',
    ('dcasa_existencias', 'dcasa.permiso.venta.linea', 'write'):
        OVERRIDE + ' Solo Gerencia (nunca un agente ni Brian), solo «¿cuántas hay de verdad?» y solo mientras '
                   'espera.',
    ('dcasa_existencias', 'dcasa.permiso.venta.hoy', 'create'):
        OVERRIDE + ' Lo NIEGA a quien no es el sistema: el permiso del día sale de «Sí, véndela».',
    ('dcasa_existencias', 'dcasa.permiso.venta.hoy', 'write'):
        OVERRIDE + ' Lo NIEGA siempre: el permiso del día no se edita.',
    ('dcasa_existencias', 'dcasa.permiso.venta', 'inicio_ventas'):
        'El panel «Ventas por permitir» del Inicio: devuelve None a quien no es una persona de Gerencia '
        '(_puede_decidir) ANTES de leer con sudo.',
    ('dcasa_existencias', 'dcasa.permiso.venta', 'inicio_permitir'):
        PERMISO_APARTADO_DECIDIR,
    ('dcasa_existencias', 'dcasa.permiso.venta', 'inicio_negar'):
        PERMISO_APARTADO_DECIDIR,
    ('dcasa_existencias', 'dcasa.permiso.venta', 'action_permitir'):
        PERMISO_APARTADO_DECIDIR,
    ('dcasa_existencias', 'dcasa.permiso.venta', 'action_negar'):
        PERMISO_APARTADO_DECIDIR,
    ('dcasa_existencias', 'dcasa.permiso.venta', 'action_ver_venta'):
        ACCION_VENTANA + ' Abre el pedido o la factura como el usuario, con sus reglas.',
    ('dcasa_existencias', 'dcasa.permiso.venta.linea', 'action_ya_se_conto'):
        'Exige una persona de Gerencia (_exigir_gerencia) ANTES del sudo; solo quita el producto de «Productos por '
        'contar» y deja quién y cuándo. No toca existencias.',
    # --- dcasa_choferes_cuentas (pago semanal a los choferes, 2026-12-23) -------------------------------------------
    ('dcasa_choferes_cuentas', 'dcasa.chofer.semana', 'action_pagar_semana'):
        'Exige contabilidad o Gerencia (puede_pagar) y que no sea un agente de IA ANTES de leer nada; compara lo que '
        'la persona vio (chofer, semana y monto) y solo abre la ventana que confirma: no paga.',
    ('dcasa_choferes_cuentas', 'dcasa.chofer.semana.pago', 'action_pagar'):
        'Exige contabilidad o Gerencia y que no sea un agente de IA ANTES de leer nada; vuelve a comparar el monto y '
        'paga con la acción sensible de siempre (pagar_envio_al_chofer), como la persona y sin sudo contable.',
    ('dcasa_choferes_cuentas', 'dcasa.chofer.semana', 'action_ver_envios'):
        ACCION_VENTANA + ' Solo abre la lista de la cuenta por chofer (ACL de contabilidad); check_access de lectura.',
    # --- dcasa_envios (calculadora de envíos, 2026-11-06) ----------------------------------------------------------
    ('dcasa_envios', 'dcasa.envio.lugar', 'buscar_para_cotizar'): ENVIOS_LECTURA,
    ('dcasa_envios', 'dcasa.envio.lugar', 'datos_de_la_calculadora'): ENVIOS_LECTURA,
    ('dcasa_envios', 'dcasa.envio.tarifa', 'cotizar_km'): ENVIOS_LECTURA,
    ('dcasa_envios', 'dcasa.envio.tarifa', 'cotizar_lugar'):
        ENVIOS_LECTURA + ' Con un id lee ese lugar con sudo ya comprobado el permiso de lectura.',
    ('dcasa_envios', 'dcasa.envio.lugar', 'get_view'):
        OVERRIDE + ' Solo quita «Nuevo», editar y borrar a quien no es Gerencia; no lee ni escribe datos.',
    ('dcasa_envios', 'dcasa.envio.lugar', 'create'):
        'El ACL deja crear a todo el equipo (agregar un lugar que falta); quien no es Gerencia solo escribe nombre, '
        'otros nombres, tipo (barrio, edificio o lugar conocido), distrito, corregimiento, km y peaje; el origen, '
        'quién lo agregó y cuándo los pone el servidor; sin sudo().',
    ('dcasa_envios', 'dcasa.envio.lugar', 'write'):
        'ACL: solo Gerencia y administradores escriben; los campos del sistema (origen, llave, quién lo agregó) no se '
        'escriben a mano y un lugar del archivo queda marcado «cambiado en Odoo»; sin sudo().',
    ('dcasa_envios', 'dcasa.envio.lugar', 'unlink'): 'ACL: solo administradores borran; sube la versión del índice.',
    ('dcasa_envios', 'dcasa.envio.lugar', 'action_volver_al_archivo'):
        'Exige Gerencia o administrador y check_access("write") en el servidor; solo borra la marca «cambiado en '
        'Odoo».',
    ('dcasa_envios', 'sale.order', 'action_confirm'):
        OVERRIDE + ' Comprueba check_access("write") y, antes de super(), revisa la promoción de envío (la quita con '
                   'sudo y una nota si ya no vale; revisión adversarial B1).',
    ('dcasa_envios', 'sale.order', 'write'):
        OVERRIDE + ' Guardar la venta; con líneas, la promoción de envío se revisa una vez al final del guardado (con '
                   'sudo solo para quitarla o ponerla al día; revisión adversarial M-1).',
    ('dcasa_envios', 'sale.order', 'copy'):
        OVERRIDE + ' Duplicar de Odoo; la copia (creada como el usuario) no trae la línea de la promoción de envío: se '
                   'vuelve a calcular con sudo con la fecha y la compra de la copia, o queda una nota (M4).',
    ('dcasa_envios', 'account.move.line', 'copy_data'):
        OVERRIDE + ' Solo devuelve valores (las reglas de acceso de Odoo, sin sudo): «Duplicar» no copia la cuenta de '
                   'los envíos por pagar de una línea marcada (vuelve a su cuenta normal); «Revertir» lleva la marca '
                   '(revisión C2).',
    # «A dónde no vamos» (2026-12-30)
    ('dcasa_envios', 'dcasa.envio.no.vamos', 'create'): ENVIOS_NO_VAMOS,
    ('dcasa_envios', 'dcasa.envio.no.vamos', 'write'): ENVIOS_NO_VAMOS,
    ('dcasa_envios', 'dcasa.envio.no.vamos', 'unlink'): ENVIOS_NO_VAMOS,
    ('dcasa_envios', 'dcasa.envio.lugar', 'action_marcar_revisado'):
        'Exige Gerencia o administrador y check_access("write") en el servidor; solo enciende «Revisado por '
        'Gerencia» con quién y cuándo (I7: hasta entonces Juan no da el precio de un lugar que agregó el equipo).',
    ('dcasa_envios', 'dcasa.envio.tarifa', 'create'):
        'Exige Gerencia o administrador en el servidor (y el ACL); una sola tarifa; la aprobación nunca viene en los '
        'valores; sin sudo().',
    ('dcasa_envios', 'dcasa.envio.tarifa', 'write'): ENVIOS_TARIFA,
    ('dcasa_envios', 'dcasa.envio.tarifa', 'unlink'): 'Siempre falla: la tarifa no se borra (queda el historial).',
    ('dcasa_envios', 'dcasa.envio.tarifa', 'action_aprobar'): ENVIOS_TARIFA,
    ('dcasa_envios', 'dcasa.envio.tarifa', 'action_quitar_aprobacion'): ENVIOS_TARIFA,
    ('dcasa_envios', 'dcasa.envio.tarifa', 'action_subir_5'): ENVIOS_TARIFA,
    ('dcasa_envios', 'dcasa.envio.tarifa', 'action_bajar_5'): ENVIOS_TARIFA,
    ('dcasa_envios', 'dcasa.envio.tarifa', 'action_cargar_archivo'):
        'Exige Gerencia o administrador; solo devuelve la acción de ventana del asistente (que además exige el ACL).',
    ('dcasa_envios', 'dcasa.envio.tarifa', 'action_abrir'):
        'Exige Gerencia o administrador; crea la única tarifa vacía (sin cifras) si falta, como el usuario, y la abre.',
    ('dcasa_envios', 'dcasa.envio.tarifa', 'action_abrir_calculadora'): ACCION_VENTANA,
    ('dcasa_envios', 'dcasa.envio.tarifa', 'action_choferes_enlace_nuevo'):
        'Enlace para choferes (2026-11-09): exige Gerencia o administrador y check_access("write") en el servidor '
        'ANTES de escribir; solo cambia el secreto del enlace (secrets.token_urlsafe), quién y cuándo, y anota en el '
        'historial sin el secreto. Los campos del enlace solo los leen Gerencia y administradores (groups) y write '
        'ignora el secreto que llegue en los valores.',
    ('dcasa_envios', 'dcasa.envio.cargo', 'create'): ENVIOS_CARGO,
    ('dcasa_envios', 'dcasa.envio.cargo', 'write'): ENVIOS_CARGO,
    ('dcasa_envios', 'dcasa.envio.cargo', 'unlink'): ENVIOS_CARGO,
    # La promoción de envío en la cotización (2026-11-12): la línea de la promoción no cuenta contra el tope de la
    # vendedora, así que su marca solo la pone el servidor (o Gerencia).
    ('dcasa_envios', 'sale.order.line', 'create'):
        OVERRIDE + ' Rechaza (AccessError) que quien no sea Gerencia ni el sistema escriba la marca de la promoción de '
                   'envío (la que exime del tope de descuento); sin sudo().',
    ('dcasa_envios', 'sale.order.line', 'write'):
        OVERRIDE + ' La misma regla de la marca de la promoción de envío; y si una persona cambia el precio, la '
                   'cantidad o el producto de una línea de envío puesta por el sistema, le quita las marcas (con '
                   'super().write sobre esas líneas, ya autorizado por el ACL) y la rebaja vuelve a contar contra su '
                   'tope; sin sudo().',
    ('dcasa_envios', 'dcasa.envio.importar', 'action_cargar'):
        ASISTENTE + ' Además exige Gerencia o administrador en el servidor; escribe los lugares y la tarifa como el '
                    'usuario (sin sudo), valida cada dato del archivo y no toca lo agregado en Odoo.',
    # El envío no es venta: lo que se le debe al chofer (la dueña, 2026-12-10).
    ('dcasa_envios', 'dcasa.envio.por.pagar', 'action_abrir_pago'):
        'Botón «Pagar al chofer»: exige account.group_account_user (Gerencia o contabilidad) y check_access("read") '
        'en el servidor; solo devuelve la acción de ventana de dcasa.envio.por.pagar.pago (no paga nada).',
    ('dcasa_envios', 'dcasa.envio.por.pagar.pago', 'action_pagar'):
        ASISTENTE + ' Exige account.group_account_user en el servidor y check_access("read") del envío y del chofer; '
                    'paga por la herramienta sensible de Brian pagar_envio_al_chofer (confirmada por quien toca, en la '
                    'bitácora): factura del proveedor y pago como la persona, sin sudo en la contabilidad, una sola '
                    'vez por venta (fila bloqueada) y nada si la factura de la venta cambió después del despacho.',
    ('dcasa_envios', 'dcasa.envio.por.pagar.ajustes', 'action_guardar'):
        ASISTENTE + ' Exige account.group_account_user (Gerencia o contabilidad) ANTES del sudo con que escribe solo '
                    'los tres ajustes de envíos por pagar en la empresa en que está la persona (la cuenta solo de '
                    'pasivo y el diario solo de banco o efectivo, por constraint); deja la nota de quién los cambió.',
    # --- dcasa_camila (Camila, la asistente del mail marketing, 2026-11-06) ------------------------------------------
    ('dcasa_camila', 'dcasa.camila', 'panel'): CAMILA,
    ('dcasa_camila', 'dcasa.camila', 'armar'): CAMILA + ' Nunca envía.',
    ('dcasa_camila', 'dcasa.camila', 'guardar'):
        CAMILA + ' Solo un borrador; el texto pasa por la revisión de marca y los productos y precios los pone Odoo.',
    ('dcasa_camila', 'dcasa.camila', 'buscar_productos'):
        CAMILA + ' Solo lee productos de la tienda; marca cuáles se pueden poner (en tienda, publicados y con precio).',
    ('dcasa_camila', 'dcasa.camila', 'nueva'):
        CAMILA + ' Crea un borrador (nunca envía) con productos elegibles de Odoo; la idea es texto que va a la IA sin '
                 'datos de clientes y el texto pasa por la revisión de marca.',
    ('dcasa_camila', 'dcasa.camila', 'escribir'):
        CAMILA + ' Solo un borrador editable; a la IA van solo datos del producto y la idea, el texto pasa por la '
                 'revisión de marca y respeta los topes de gasto de IA del mes de Brian (de todos y por persona).',
    ('dcasa_camila', 'dcasa.camila', 'sugerir_productos'):
        CAMILA + ' Solo lee productos elegibles (en tienda y publicados); la IA recibe la idea y nombres de productos.',
    ('dcasa_camila', 'dcasa.camila', 'enviar_prueba'):
        CAMILA + ' La prueba sale solo al correo de quien la pide, por la política de siempre (clase «prueba»).',
    ('dcasa_camila', 'dcasa.camila', 'enviar'):
        CAMILA + ' Revisa producción, la clave, los 15 días, los precios de ahora y el permiso de cada cliente; '
                 'confirma la base antes de hablar con Resend (sin doble envío).',
    ('dcasa_camila', 'dcasa.camila', 'descartar'):
        CAMILA + ' Una campaña aprobada (trabada) solo la descartan Gerencia o un administrador, y solo si en Resend '
                 'no salió ni va a salir.',
    ('dcasa_camila', 'dcasa.camila', 'actualizar_resultados'): CAMILA + ' Solo lee los resultados de Resend.',
    ('dcasa_camila', 'dcasa.camila', 'ajustar_enlace_pie'):
        CAMILA + ' Además exige Gerencia o administrador (AccessError) para prender o apagar la línea «Sí, quiero» '
                 'del pie; el valor tiene que ser verdadero o falso.',
    ('dcasa_camila', 'dcasa.camila', 'ajustar_remitente'):
        CAMILA + ' Además exige Gerencia o administrador (AccessError) para cambiar el remitente de las campañas; '
                 'acepta solo un correo bien escrito (sin nombre) o vacío. No toca el remitente de las facturas.',
    ('dcasa_camila', 'dcasa.camila', 'revisar_remitente'):
        CAMILA + ' Solo en producción con la clave de campañas: lee los dominios de Resend (sin la clave en la '
                 'respuesta) y guarda si el remitente está verificado; no más de una vez cada pocos segundos.',
    ('dcasa_camila', 'res.partner', 'action_dcasa_promos_baja'):
        'Botón «Darle de baja» de la ficha: una ficha a la vez y check_access("write") en el servidor ANTES del sudo '
        'que anota la baja (final) del permiso de novedades.',
    ('dcasa_camila', 'res.partner', 'action_dcasa_promos_confirmar'):
        'Botón «El cliente dijo que sí» de la ficha (solo si las novedades se activaron solas): una ficha a la vez y '
        'check_access("write") ANTES del sudo; anota «tienda» con quien lo confirma.',
    ('dcasa_camila', 'res.partner', 'write'):
        OVERRIDE + ' IMPIDE escribir a mano (sin sudo) los campos del permiso de novedades por correo. Si una persona '
                   'del equipo le agrega el correo a UNA ficha, activa las novedades con el origen «Se activó sola» '
                   '(nunca importando, en bloque, instalando, por el sistema ni con baja o un «no»; en un savepoint).',
    ('dcasa_camila', 'res.partner', 'create'):
        OVERRIDE + ' IMPIDE crear una ficha con el permiso de novedades escrito a mano; una ficha nueva con correo, '
                   'creada por una persona del equipo, queda con las novedades activadas solas (mismas reglas).',
    ('dcasa_camila', 'res.users', 'create'):
        OVERRIDE + ' Solo agrega al contexto que la ficha del usuario nuevo no active sola las novedades.',
    ('dcasa_camila', 'res.partner', 'web_save'):
        OVERRIDE + ' Solo agrega al contexto la marca de «una persona guardó la ficha en la pantalla» (con ella, un '
                   'correo nuevo activa las novedades; sigue exigiendo un usuario del equipo y una sola ficha).',
    ('dcasa_camila', 'sale.order', 'web_save'):
        OVERRIDE + ' Igual que la ficha: la marca de la pantalla para el correo de «Sus datos».',
    ('dcasa_camila', 'account.move', 'web_save'):
        OVERRIDE + ' Igual que la ficha: la marca de la pantalla para el correo de «Sus datos».',
    ('dcasa_camila', 'dcasa.camila.pregunta', 'create'):
        OVERRIDE + ' IMPIDE crearlo fuera del sistema: el cuadro lo arma solo el servidor al confirmar o pagar.',
    ('dcasa_camila', 'dcasa.camila.pregunta', 'write'):
        OVERRIDE + ' IMPIDE escribir otra cosa que la casilla y el correo (lo demás lo arma el servidor).',
    ('dcasa_camila', 'sale.order', 'create'):
        OVERRIDE + ' Quita «Vino del correo» de lo que manda quien crea y, después de crear, lo anota Camila (en un '
                   'savepoint, sin poder frenar la cotización).',
    ('dcasa_camila', 'sale.order', 'write'):
        OVERRIDE + ' Solo QUITA «Vino del correo» de lo que se escribe (solo lo escribe Camila, con una marca que no '
                   'viaja por RPC).',
    # Etapa 1b (2026-11-06): el cuadro de las novedades al confirmar una venta o registrar un pago.
    ('dcasa_camila', 'sale.order', 'action_confirm'):
        OVERRIDE + ' Después de confirmar (sin tocar la venta), con la marca del botón de la pantalla y un usuario del '
                   'equipo, devuelve el cuadro de la pregunta; armarlo va en un savepoint y si falla no cambia nada.',
    ('dcasa_camila', 'account.payment.register', 'action_create_payments'):
        OVERRIDE + ' Después de pagar (sin tocar el pago), igual que al confirmar: devuelve el cuadro de la pregunta y '
                   'lo que seguía sale al contestar.',
    ('dcasa_camila', 'dcasa.camila.pregunta', 'action_listo'):
        'Solo el equipo; revisa en el servidor que la venta esté confirmada o la factura publicada, que quien contesta '
        'pueda leerla y que la ficha sea la de ese cliente. Desactivada anota el «no»; activada nunca da de alta a '
        'quien tiene baja.',
    ('dcasa_camila', 'dcasa.camila.pregunta', 'action_si'):
        'Las mismas revisiones que «Listo». El correo pasa por las reglas de contactos y nunca da de alta a quien '
        'tiene baja.',
    ('dcasa_camila', 'dcasa.camila.pregunta', 'action_no'):
        'Las mismas revisiones que «Listo»; anota el «no» (quita el permiso; no es la baja).',
    ('dcasa_camila', 'dcasa.camila.pregunta', 'action_sin_correo'):
        'Las mismas revisiones que «Listo»; no anota nada (sin correo no hay sí).',
    # --- dcasa_buscar_foto («Busca con una foto» en la tienda, 2026-11-13) -------------------------------------------
    ('dcasa_buscar_foto', 'dcasa.buscar.foto.ajustes', 'execute'):
        'Botón «Guardar»: exige Gerencia o administrador en el servidor (_dcasa_exigir) ANTES del sudo con que guarda '
        'el interruptor y los topes (ir.config_parameter), y valida cada tope (0 a 10 000).',
    ('dcasa_buscar_foto', 'dcasa.buscar.foto.ajustes', 'cancel'): ACCION_VENTANA,
    # --- dcasa_brian_tienda («Brian de la tienda», el chat de la web, 2026-11-13) -------------------------------------
    ('dcasa_brian_tienda', 'dcasa.brian.tienda.ajustes', 'execute'):
        'Botón «Guardar»: exige Gerencia o administrador en el servidor (_dcasa_exigir) ANTES del sudo con que guarda '
        'el interruptor, el presupuesto y los topes (ir.config_parameter), y valida cada número (0 al máximo).',
    ('dcasa_brian_tienda', 'dcasa.brian.tienda.ajustes', 'cancel'): ACCION_VENTANA,
    # --- dcasa_pago_tilopay (pagos con tarjeta y Yappy, 2026-11-19) --------------------------------------------------
    ('dcasa_pago_tilopay', 'payment.provider', 'action_dcasa_tilopay_probar'):
        'Botón «Probar conexión»: exige Gerencia o administrador en el servidor (_dcasa_tilopay_exigir_gerencia) ANTES '
        'de nada; solo abre sesión en Tilopay con las claves del entorno y dice sí o no (nunca las muestra, las '
        'guarda ni las registra); lo único que escribe, con sudo ya comprobado el grupo, es la fecha y el resultado '
        'de la prueba.',
    # --- dcasa_pago_yappy (pago directo con Yappy, 2026-11-20) -------------------------------------------------------
    ('dcasa_pago_yappy', 'payment.provider', 'action_dcasa_yappy_probar'):
        'Botón «Probar conexión»: exige Gerencia o administrador en el servidor (_dcasa_yappy_exigir_gerencia) ANTES '
        'de nada; solo le pide a Yappy que valide el ID de comercio y el dominio de las variables del entorno (el '
        'token se tira; nunca muestra, guarda ni registra una clave); lo único que escribe, con sudo ya comprobado el '
        'grupo, es la fecha y el resultado de la prueba.',
    ('dcasa_pago_yappy', 'payment.transaction', 'action_dcasa_yappy_confirmar_cobro'):
        'Botón «Confirmar que el dinero entró» (la persona de Caja ya miró la orden en Yappy Comercial): exige Caja, '
        'Gerencia, contabilidad o administrador en el servidor (_dcasa_yappy_exigir_caja) ANTES de nada; solo sirve '
        'con el cobro de Yappy directo abierto (borrador o pendiente) y pasa por el MISMO camino que el aviso firmado '
        '(_process → _apply_updates, con sus comprobaciones de entorno, pedido vivo, pedido sin pagar por otra vía y '
        'total): un solo cobro, queda quién y cuándo, y el aviso tardío no hace nada. Una transacción cerrada o en '
        'revisión se rechaza; el sudo es después de comprobar el grupo.',
    ('dcasa_brian_tienda', 'sale.order.line', 'write'):
        OVERRIDE + ' Solo NIEGA: con el centinela interno de la tienda (CONSERVAR_ENVIO, que no se puede mandar por '
                   'RPC) deja fuera las líneas de envío del sistema para que la tienda no las vuelva $0. Sin el '
                   'centinela no cambia nada y sigue el super(); sin sudo().',
    # --- dcasa_base: el origen de la venta online ------------------------------------------------------
    ('dcasa_base', 'sale.order', 'write'):
        OVERRIDE + ' Solo NIEGA escribir las marcas de origen de la venta online (nació en la web, Andrés, la llevó '
                   'una vendedora): solo se escriben por código, con una llave interna que por RPC nunca llega; y '
                   'ligar o soltar cobros (transaction_ids) a quien no cobra (RV8 R8-1); sin sudo().',
    ('dcasa_base', 'sale.order', 'default_get'):
        OVERRIDE + ' Solo QUITA del resultado las marcas de origen de la venta online (un ``default_*`` del contexto '
                   'llega por RPC y no puede fabricarlas); sin sudo().',
    # --- dcasa_comision_web ----------------------------------------------------------------------------
    ('dcasa_comision_web', 'dcasa.web.liquidacion', 'default_get'):
        OVERRIDE + ' Solo deja el estado en «borrador» y vacía quién aprobó, pagó o canceló, aunque el contexto '
                   'diga otra cosa; sin sudo().',
    ('dcasa_comision_web', 'dcasa.web.reglas', 'default_get'):
        OVERRIDE + ' Solo deja la versión sin anular, aunque el contexto diga otra cosa; sin sudo().',
    ('dcasa_comision_web', 'dcasa.web.liquidacion', 'action_armar'): COMISION_WEB_BOTON,
    ('dcasa_comision_web', 'dcasa.web.liquidacion', 'action_aprobar'): COMISION_WEB_BOTON,
    ('dcasa_comision_web', 'dcasa.web.liquidacion', 'action_pagar'): COMISION_WEB_BOTON,
    ('dcasa_comision_web', 'dcasa.web.liquidacion', 'action_cancelar'): COMISION_WEB_BOTON,
    ('dcasa_comision_web', 'dcasa.web.liquidacion', 'create'):
        OVERRIDE + ' Solo numera la liquidación y descarta el estado que llegue; el ACL del grupo «Administra la '
                   'nómina» manda; sin sudo().',
    ('dcasa_comision_web', 'dcasa.web.liquidacion', 'write'):
        OVERRIDE + ' Solo NIEGA editar lo que ya no es borrador (salvo la fecha y la referencia del pago de una '
                   'aprobada); sin sudo().',
    ('dcasa_comision_web', 'dcasa.web.liquidacion.linea', 'write'): COMISION_WEB_BLOQUEO,
    ('dcasa_comision_web', 'dcasa.web.liquidacion.linea', 'unlink'): COMISION_WEB_BLOQUEO,
    ('dcasa_comision_web', 'dcasa.web.movimiento', 'write'): COMISION_WEB_BLOQUEO,
    ('dcasa_comision_web', 'dcasa.web.movimiento', 'unlink'): COMISION_WEB_BLOQUEO,
    ('dcasa_comision_web', 'dcasa.web.reglas', 'write'): COMISION_WEB_BLOQUEO,
    ('dcasa_comision_web', 'dcasa.web.reglas', 'create'):
        OVERRIDE + ' Numera la versión, comprueba que solo rige hacia adelante y pone el autor; el ACL del grupo '
                   '«Administra la nómina» manda; sin sudo().',
    ('dcasa_comision_web', 'dcasa.web.reglas', 'action_nueva_version'): COMISION_WEB_ACCION,
    ('dcasa_comision_web', 'dcasa.web.reglas', 'action_anular'): COMISION_WEB_BOTON,
    ('dcasa_comision_web', 'dcasa.web.ajuste', 'action_anotar'): COMISION_WEB_BOTON,
    ('dcasa_comision_web', 'dcasa.web.ajuste', 'create'):
        OVERRIDE + ' Solo rechaza un monto que no es un número (inf, nan) con un mensaje claro; el ACL del grupo '
                   '«Administra la nómina» manda; sin sudo().',
    ('dcasa_comision_web', 'dcasa.web.ajuste', 'write'):
        OVERRIDE + ' Solo rechaza un monto que no es un número (inf, nan) con un mensaje claro; el ACL del grupo '
                   '«Administra la nómina» manda; sin sudo().',
    ('dcasa_comision_web', 'account.move', 'button_draft'):
        OVERRIDE + ' Solo DESPUÉS de pasar la factura a borrador compara con la verdad lo anotado en la comisión web '
                   '(reversa lo que ya no está cobrado), dentro de un savepoint que nunca falla; sin sudo() para '
                   'escribir en la factura.',
    ('dcasa_comision_web', 'account.move', 'button_cancel'):
        OVERRIDE + ' Solo DESPUÉS de anular la factura compara con la verdad lo anotado en la comisión web, dentro de '
                   'un savepoint que nunca falla; sin sudo() para escribir en la factura.',
    ('dcasa_comision_web', 'account.move', 'unlink'):
        OVERRIDE + ' Solo DESPUÉS de borrar la factura reversa lo anotado en la comisión web, dentro de un savepoint '
                   'que nunca falla.',
    ('dcasa_comision_web', 'dcasa.web.reparto', 'write'): COMISION_WEB_BLOQUEO,
    ('dcasa_comision_web', 'dcasa.web.reparto', 'create'):
        OVERRIDE + ' Solo deja crear renglones junto con su versión (llave interna que por RPC nunca llega); sin '
                   'sudo().',
    ('dcasa_comision_web', 'dcasa.web.reparto', 'action_cambiar_quienes_reciben'): COMISION_WEB_ACCION,
    ('dcasa_comision_web', 'dcasa.web.venta', 'write'):
        OVERRIDE + ' Solo NIEGA escribir a quien no es el sistema (las ventas del sitio las anota el sistema); sin '
                   'sudo().',
    # Ubicación exacta de entrega (docs/UBICACION.md).
    ('dcasa_ubicacion', 'res.partner', 'action_dcasa_enlace_ubicacion'):
        'Botón: exige poder escribir en la ficha (check_access) y solo crea, en sudo, el enlace de un solo uso de ESA '
        'ficha; devuelve la URL para copiarla.',
    ('dcasa_ubicacion', 'sale.order', 'action_dcasa_abrir_entrega'):
        'Botón: exige poder leer la venta (check_access); arma (en sudo) la entrega de ESA venta confirmada y devuelve '
        'la URL de la página del chofer.',
    ('dcasa_ubicacion', 'sale.order', 'action_confirm'):
        OVERRIDE + ' Después de confirmar (con el permiso de Odoo ya revisado) arma, en sudo, la entrega del '
                   'chofer de esa venta si va a domicilio y, si su dirección no tiene un punto confiable, le pide '
                   'una vez la ubicación (mensaje «por enviar» del asistente o un pendiente para la vendedora) en un '
                   'savepoint que nunca hace fallar la confirmación (models/avisos.py).',
    ('dcasa_ubicacion', 'sale.order', 'action_dcasa_pedir_ubicacion_whatsapp'):
        'Botón «📲 Pedir ubicación por WhatsApp»: exige sales_team.group_sale_salesman en el servidor y poder escribir '
        'en ESA venta (check_access) ANTES del sudo con que crea el enlace de un solo uso de su dirección de entrega; '
        'devuelve el enlace de WhatsApp con el texto, sin coordenadas.',
    ('dcasa_ubicacion', 'sale.order', 'action_dcasa_avisar_sale_hoy'):
        'Botón y acción de la lista «🚚 Sale hoy: avisarle»: exige sales_team.group_sale_salesman en el servidor y '
        'poder escribir en esas ventas (check_access) ANTES de cualquier sudo; una vez por venta y por día; deja el '
        'mensaje «por enviar» del asistente (sin coordenadas) o devuelve el enlace de WhatsApp para una persona.',
    ('dcasa_ubicacion', 'stock.picking', 'action_dcasa_avisar_sale_hoy'):
        'Botón «🚚 Sale hoy: avisarle» de la entrega: exige poder leer la entrega (check_access) y llama al de su '
        'venta como el mismo usuario (que exige el grupo de ventas y poder escribir en la venta).',
    ('dcasa_ubicacion', 'payment.transaction', 'create'):
        OVERRIDE + ' Solo NIEGA (ValidationError) abrir un pago nuevo de una compra web cuya entrega no se puede '
                   'pagar (2026-12-15): a domicilio sin la casa confirmada en el mapa o sin precio de la tabla; '
                   'Ferguson sin el flete, sin la casilla o con colchón; Darién; sin celular o correo. No escribe '
                   'nada propio.',
    ('dcasa_ubicacion', 'sale.order.line', 'create'):
        OVERRIDE + ' Solo QUITA la marca «flete de la tienda» (dcasa_flete_web) si no la pone el servidor: nadie la '
                   'fabrica por RPC (2026-12-14).',
    ('dcasa_ubicacion', 'sale.order.line', 'write'):
        OVERRIDE + ' Igual que create: la marca dcasa_flete_web solo la pone o quita el servidor.',
    ('dcasa_ubicacion', 'delivery.carrier', 'fixed_rate_shipment'):
        OVERRIDE + ' Solo para la entrega a domicilio (el precio sale del punto confirmado de la dirección de entrega '
                   'del pedido, con la tabla de envíos aprobada) y para «Lo retiras en una sucursal de Ferguson» (el '
                   'flete del ajuste del sitio); no escribe nada.',
    ('dcasa_ubicacion', 'sale.order', 'set_delivery_line'):
        OVERRIDE + ' Después de poner el envío (con el permiso de Odoo ya revisado), si es la entrega a domicilio y el '
                   'precio salió del punto, marca esa línea como la del sistema (su lugar y la promoción de hoy), '
                   'igual que el checkout; solo en borrador o enviada.',
    ('dcasa_ubicacion', 'res.partner', 'action_dcasa_abrir_waze'):
        'Botón: exige sales_team.group_sale_salesman y poder leer la ficha (check_access) antes de leer el punto en '
        'sudo; devuelve la ruta de Waze de ESA ficha (no escribe nada).',
    ('dcasa_ubicacion', 'res.partner', 'action_dcasa_abrir_google_maps'):
        'Botón: exige sales_team.group_sale_salesman y poder leer la ficha (check_access) antes de leer el punto en '
        'sudo; devuelve la ruta de Google Maps de ESA ficha (no escribe nada).',
    ('dcasa_ubicacion', 'res.partner', 'action_dcasa_quitar_fachada'):
        'Botón: exige poder escribir en la ficha (check_access) y solo quita, en sudo, la foto de la casa de ESA ficha '
        '(el objeto de R2 lo recoge su limpieza; nunca se borra al momento).',
    # --- dcasa_choferes («Mis entregas», la pantalla de los choferes, 2026-12-11) -------------------------------
    ('dcasa_choferes', 'dcasa.chofer', 'create'):
        OVERRIDE + ' Normaliza el celular y el nombre y NIEGA escribir a mano el PIN, el candado y el estado (solo el '
                   'sistema, con sudo); el ACL solo deja crear a Gerencia y administradores; sin sudo().',
    ('dcasa_choferes', 'dcasa.chofer', 'write'):
        OVERRIDE + ' Normaliza el celular y el nombre y NIEGA escribir a mano el PIN, el candado y el estado (solo el '
                   'sistema, con sudo); el ACL solo deja escribir a Gerencia y administradores; sin sudo().',
    ('dcasa_choferes', 'dcasa.chofer', 'choferes_hoy'):
        'La línea «Choferes hoy» del tablero: exige ver los envíos (ve_envios: Gerencia, la Zona, administradores y '
        'jefatura de Inventario; a los demás les devuelve vacío) y solo LEE, en sudo, el nombre de cada chofer, si '
        'está disponible, cuántos pedidos lleva y hace cuánto abrió la aplicación; sin celular, PIN ni clientes.',
    ('dcasa_choferes', 'dcasa.chofer', 'action_reiniciar_pin'): CHOFERES_GERENCIA,
    ('dcasa_choferes', 'dcasa.chofer', 'action_desbloquear'): CHOFERES_GERENCIA,
    ('dcasa_choferes', 'dcasa.chofer', 'action_suspender'):
        CHOFERES_GERENCIA + ' Los pedidos que llevaba vuelven a estar disponibles (con su fila en el libro).',
    ('dcasa_choferes', 'dcasa.chofer', 'action_activar'): CHOFERES_GERENCIA,
    ('dcasa_choferes', 'dcasa.chofer', 'action_ver_entregas'):
        'Botón: solo devuelve la acción de ventana de las entregas de ESE chofer; la ficha ya exige su ACL (Gerencia, '
        'administradores y la persona de la Zona leen) y las entregas, sus reglas de registro; no lee ni escribe.',
    ('dcasa_choferes', 'dcasa.chofer.entrega', 'action_asignar'):
        CHOFERES_ASIGNA + ' Solo abre la ventana de escoger chofer: no cambia nada.',
    ('dcasa_choferes', 'dcasa.chofer.entrega', 'action_liberar'): CHOFERES_ASIGNA + ' Suelta la entrega.',
    ('dcasa_choferes', 'dcasa.chofer.entrega', 'action_reofrecer'):
        CHOFERES_ASIGNA + ' Vuelve a ofrecer una entrega que quedó en «no estuvo en casa» (otro intento).',
    ('dcasa_choferes', 'dcasa.chofer.entrega', 'action_actualizar'):
        'Botón «Actualizar» de la lista: exige poder leer las entregas (check_access) y solo pone al día qué salidas '
        'están listas y pagadas completas (el mismo cálculo para cualquiera; nunca falla); no devuelve datos.',
    ('dcasa_choferes', 'dcasa.chofer.evento', 'write'):
        'Bloquea: el libro de la entrega del chofer no se edita (ni con sudo); el ACL ni siquiera da escritura.',
    ('dcasa_choferes', 'dcasa.chofer.evento', 'unlink'):
        'Bloquea: el libro de la entrega del chofer no se borra (ni con sudo); el ACL ni siquiera da borrado.',
    ('dcasa_choferes', 'dcasa.chofer.asignar', 'action_asignar'):
        ASISTENTE + ' ' + CHOFERES_ASIGNA + ' Asigna la entrega al chofer escogido (activo).',
    # --- «Mandar al chofer» (la Zona o Gerencia manda el pedido listo y pagado; 2026-12-11) ---------------------------
    ('dcasa_choferes', 'dcasa.chofer.entrega', 'action_avisar_whatsapp'):
        CHOFERES_ASIGNA + ' Solo devuelve el enlace de WhatsApp con un texto fijo (número de la entrega y zona): no '
                          'envía ni escribe nada.',
    ('dcasa_choferes', 'sale.order', 'action_dcasa_mandar_al_chofer'):
        CHOFERES_ASIGNA + ' Manda al chofer lo que está listo y pagado completo de ESA venta (idempotente, en un '
                          'savepoint); nunca toca pagos, facturas ni inventario.',
    ('dcasa_choferes', 'dcasa.za.caso', 'za_chofer_estado'):
        ZONA_API + ' Solo la persona de la Zona y Gerencia (no un agente: _za_quien(permitir_agente=False)); solo '
                   'lee: qué ventas del cliente se pueden mandar al chofer, qué falta y los enlaces de WhatsApp.',
    ('dcasa_choferes', 'dcasa.za.caso', 'za_mandar_al_chofer'):
        ZONA_API + ' Solo la persona de la Zona y Gerencia (no un agente); la venta tiene que ser del cliente del '
                   'caso; exige asignar (exigir_asignador) ANTES del sudo y manda al chofer lo listo y pagado completo '
                   '(idempotente); nunca toca pagos, facturas ni inventario.',
    ('dcasa_choferes', 'dcasa.za.caso', 'za_pedido_accion'):
        ZONA_API + ' Solo la persona o Gerencia (un agente no), en una venta del cliente del caso: hace el botón '
                   'que la línea del pedido ofrece en ese momento, con los permisos de siempre; no toca pagos ni '
                   'facturas.',
    ('dcasa_choferes', 'dcasa.conversacion', 'pedido_accion'):
        'El botón de la línea del pedido en Conversaciones: solo la persona de la Zona, Gerencia y los '
        'administradores, en un chat y una venta de ese cliente que pueden ver; lo del chofer, con el interruptor '
        'caja_conversaciones (apagado de fábrica).',
    ('dcasa_choferes', 'dcasa.za.caso', 'za_franja_accion'):
        ZONA_API + ' Los botones del paso «Chofer» de la franja del pedido (2026-12-19): solo la persona de la Zona y '
                   'Gerencia (no un agente); la venta tiene que ser del cliente del caso; solo llama a lo que ya '
                   'existe en el tablero (mandar, soltar, volver a ofrecer, mandar de nuevo: exigir_asignador; '
                   'recibido en bodega: exigir_recibidor), con el usuario real; nunca toca pagos, facturas ni '
                   'inventario.',
    ('dcasa_choferes', 'dcasa.za.caso', 'za_marcar_retiro'):
        ZONA_API + ' «Retira en la tienda» desde «Mis pedidos» (2026-12-18): solo la persona del caso y Gerencia (no '
                   'un agente); solo pone el método de retiro a una venta de la Zona que no dice cómo se entrega; '
                   'nunca toca pagos, facturas ni inventario.',
    # --- «Mis pedidos» (2026-12-22): la página de la persona de la Zona ----------------------------------------------
    ('dcasa_choferes', 'dcasa.mis.pedidos', 'panel'):
        MIS_PEDIDOS + ' Solo lee: lo activo y lo entregado hoy; ``persona_id`` solo lo acepta de Gerencia.',
    ('dcasa_choferes', 'dcasa.mis.pedidos', 'dias_anteriores'):
        MIS_PEDIDOS + ' Solo lee, por partes, lo entregado antes de hoy.',
    ('dcasa_choferes', 'dcasa.mis.pedidos', 'buscar'):
        MIS_PEDIDOS + ' Solo lee, por partes, los pedidos de ese cliente o ese número.',
    ('dcasa_choferes', 'dcasa.mis.pedidos', 'chat'):
        MIS_PEDIDOS + ' Solo dice qué caso, conversación (sin sudo: una que pueda ver) o venta abrir.',
    ('dcasa_choferes', 'dcasa.mis.pedidos', 'fotos'):
        MIS_PEDIDOS + ' Solo la persona de la Zona y Gerencia, en un pedido suyo: las fotos que mandó ese cliente '
                      'en los chats de su caso o en los que quien llama puede abrir, sin las cédulas.',
    ('dcasa_choferes', 'dcasa.mis.pedidos', 'no_es_comprobante'):
        MIS_PEDIDOS + ' Lo mismo que fotos; solo marca una de esas fotos como «no es un comprobante» (queda sensible).',
    ('dcasa_choferes', 'dcasa.mis.pedidos', 'accion'):
        MIS_PEDIDOS + ' El pedido tiene que ser suyo; vuelve a mirar el paso y solo hace la acción que ese paso le '
                      'ofrece a quien llama, con el método que ya existe y sus permisos (za_enviar_comprobante_a_caja, '
                      'za_enviar, za_marcar_retiro, _mandar_orden, _reofrecer, _recibir_en_bodega, entregado a mano). '
                      'Nunca valida pagos ni mueve inventario.',
    ('dcasa_choferes', 'dcasa.chofer.ajustes', 'write'):
        'El write de siempre: el ACL solo se lo da a Gerencia y a los administradores. Solo agrega vaciar el menú '
        'guardado en memoria cuando cambia el interruptor de «Mis pedidos» para las vendedoras.',
    # --- Tablero de entregas, «Reprogramar» y «Recibido en bodega» (2026-12-15) -------------------------------------
    ('dcasa_choferes', 'dcasa.chofer.entrega', 'action_reprogramar'):
        CHOFERES_ASIGNA + ' Solo abre la ventana del día acordado con el cliente: no cambia nada.',
    ('dcasa_choferes', 'dcasa.chofer.entrega', 'action_mandar_de_nuevo'):
        CHOFERES_ASIGNA + ' Manda al chofer UNA entrega que espera (la reprogramada): exige lo mismo que «Mandar al '
                          'chofer» si la salida no ha salido; devuelve el mensaje y los enlaces de WhatsApp (no envía '
                          'nada).',
    ('dcasa_choferes', 'dcasa.chofer.entrega', 'action_recibido_en_bodega'):
        'Botón: exige Gerencia, administrador o la jefatura de Inventario en el servidor (exigir_recibidor) y leer ESA '
        'entrega ANTES del sudo; solo marca quién y cuándo recibió lo devuelto con un UPDATE que compara (estado '
        '«devuelta», sin marcar) y su fila en el libro; no mueve inventario ni dinero.',
    ('dcasa_choferes', 'dcasa.chofer.reprogramar', 'action_reprogramar'):
        ASISTENTE + ' ' + CHOFERES_ASIGNA + ' Anota el día acordado y vuelve la entrega a «esperando» (tipo '
                                            '«reprograma», el único que abre ese paso); si un chofer la llevaba, '
                                            'la suelta sin ofrecerla.',
    ('dcasa_choferes', 'dcasa.chofer.reprogramar', 'default_get'):
        OVERRIDE + ' Solo propone el día ya acordado (si lo hay) leyendo la entrega como el usuario; no escribe nada.',
    ('dcasa_choferes', 'dcasa.chofer.tablero', 'action_actualizar'):
        'Botón «Actualizar» del tablero: exige poder leer el tablero (check_access: Gerencia, administradores, la Zona '
        'y la jefatura de Inventario) y solo pone al día qué está listo y la foto del tablero; no devuelve datos.',
    ('dcasa_choferes', 'dcasa.chofer.tablero', 'action_abrir'):
        'Tocar la tarjeta: exige leer ESA fila (check_access) y solo devuelve la acción de ventana de su entrega, su '
        'venta (si quien mira puede leerla) o su salida; no lee ni escribe más.',
    ('dcasa_choferes', 'dcasa.chofer.tablero', 'action_mandar'):
        CHOFERES_ASIGNA + ' Desde la tarjeta: lo mismo que «Mandar al chofer» de la venta (o, si la entrega espera, '
                          'el de la entrega); exige leer ESA fila.',
    ('dcasa_choferes', 'dcasa.chofer.tablero', 'action_reprogramar'):
        CHOFERES_ASIGNA + ' Desde la tarjeta: solo abre la ventana del día acordado; exige leer ESA fila.',
    ('dcasa_choferes', 'dcasa.chofer.tablero', 'action_recibido_en_bodega'):
        'Desde la tarjeta: exige Gerencia, administrador o la jefatura de Inventario (exigir_recibidor) y leer ESA '
        'fila; llama al botón de la entrega (marca quién y cuándo, con su fila en el libro); no mueve inventario ni '
        'dinero.',
    # «Listo en bodega» y la escalera del envío (19 dic 2026).
    ('dcasa_choferes', 'res.config.settings', 'get_values'):
        OVERRIDE + ' Solo lee «Las vendedoras de tienda ven y organizan envíos» de la ficha de los choferes.',
    ('dcasa_choferes', 'res.config.settings', 'set_values'):
        OVERRIDE + ' res.config.settings es solo de administradores; además exige Gerencia o administrador antes de '
                   'escribir «Las vendedoras de tienda ven y organizan envíos» (con sudo en la ficha de ajustes).',
    ('dcasa_choferes', 'dcasa.chofer.tablero', 'panel_logistica'):
        'El mini tablero de «Entregas pendientes»: exige ve_envios (la Zona, Gerencia, administradores, la jefatura de '
        'Inventario o una vendedora con su ajuste encendido) en el servidor y solo LEE la foto del tablero (pedido, '
        'nombre de pila, zona, chofer de pila, tiempo); sin dinero, dirección ni teléfono.',
    ('dcasa_choferes', 'dcasa.chofer.tablero', 'panel_abrir'):
        'Tocar una fila del mini tablero: exige ve_envios y valida el id; devuelve la acción de ventana de la entrega, '
        'la venta o la salida SOLO si quien mira puede leerla (has_access); no escribe nada.',
    # Gerencia mueve tarjetas del tablero de entregas (arrastrar o «Mover a…», 20 dic 2026).
    ('dcasa_choferes', 'dcasa.chofer.tablero', 'mover_opciones'):
        'Exige leer el tablero (check_access) y solo devuelve la tabla fija de qué columna lleva a cuál '
        '(motor/tablero.MOVIDAS) si quien llama es Gerencia o administrador (puede_mover); a los demás, nada. No '
        'lee ni escribe datos.',
    ('dcasa_choferes', 'dcasa.chofer.tablero', 'mover'):
        'Exige Gerencia o administrador en el servidor (exigir_mover) ANTES de nada, valida la columna y leer ESA '
        'fila; lee el estado REAL de la entrega y solo hace una de las acciones que ya existían (mandar, _asignar, '
        '_soltar, _reofrecer, «Entregado» a mano, quitar de la lista de los choferes o deshacer «Entregado» con '
        'nota) por _transicion, con su fila en el libro (origen Gerencia y quién); lo que pide algo solo devuelve la '
        'ventana. Nunca toca inventario, facturas ni pagos.',
    ('dcasa_choferes', 'dcasa.chofer.tablero', 'action_historial'):
        'Exige leer el tablero (check_access) y solo devuelve la acción de ventana de Envíos › Entregas de los '
        'choferes con el filtro «Historial: cerradas»; no lee ni escribe más.',
    ('dcasa_choferes', 'dcasa.chofer.mover', 'action_mover'):
        ASISTENTE + ' Exige Gerencia o administrador (exigir_mover; el ACL de la ventana es solo de ellos) y leer '
                    'la fila (o la entrega, para «Deshacer entregado»); hace la movida con el chofer escogido o la '
                    'nota, igual que «mover».',
    # Deshacer un «Entregado» marcado por error (decisión de la dueña, 20 dic 2026).
    ('dcasa_choferes', 'dcasa.chofer.entrega', 'action_deshacer_entregado'):
        'Exige Gerencia o administrador en el servidor (exigir_mover) y leer ESA entrega; si está «Entregada» y nada '
        'lo impide (envío ya pagado al chofer, más de 7 días para Gerencia) solo devuelve la ventana '
        'dcasa.chofer.mover (adónde vuelve y la nota obligatoria). No escribe nada.',
    ('dcasa_choferes', 'sale.order', 'action_dcasa_entregado_a_mano'):
        CHOFERES_ASIGNA + ' Solo abre la ventana «Marcar entregado a mano» (nota opcional) tras leer ESA venta.',
    ('dcasa_choferes', 'dcasa.chofer.entregado.mano', 'action_marcar'):
        ASISTENTE + ' ' + CHOFERES_ASIGNA + ' Marca «Entregado» a mano (tipo «entrega_mano», el único que abre ese '
                                            'paso) solo con la salida ya validada (nota opcional); queda en el '
                                            'libro con quién; no mueve inventario ni dinero.',
}

# Modelos abstractos sin ACL: por RPC no se puede llamar NINGÚN método suyo (S-09).
SIN_SUPERFICIE = ('brian.herramientas', 'brian.proveedores', 'brian.politica', 'brian.agentes', 'dcasa.mantenimiento',
                  'dcasa.fe.pac', 'dcasa.fe.pac.simulado', 'dcasa.correo', 'dcasa.existencias.alertas')


def es_publico(modelo, nombre):
    try:
        get_public_method(modelo, nombre)
    except (AccessError, AttributeError):
        return False
    return True


def metodos_de_dcasa(env):
    """{(módulo, modelo, método)} definidos en addons/ e invocables por RPC."""
    encontrados = set()
    for nombre_modelo in env.registry:
        modelo = env[nombre_modelo]
        for clase in type(modelo).mro():
            if not clase.__module__.startswith(PREFIJOS):
                continue
            modulo = clase.__module__.split('.')[2]
            for nombre, valor in vars(clase).items():
                if nombre.startswith('_') or not inspect.isfunction(valor):
                    continue
                if es_publico(modelo, nombre):
                    encontrados.add((modulo, nombre_modelo, nombre))
    return encontrados


@tagged('post_install', '-at_install')
class TestSuperficieRpc(TransactionCase):

    def test_metodos_publicos_en_lista_blanca(self):
        encontrados = metodos_de_dcasa(self.env)
        nuevos = sorted(encontrados - set(LISTA_BLANCA))
        self.assertFalse(nuevos, (
            'Métodos públicos (invocables por RPC) que no están en la lista blanca. Hazlos privados '
            '(_nombre o @api.private) o exige el grupo en el servidor y anótalos con su motivo en '
            f'LISTA_BLANCA: {nuevos}'))

    def test_lista_blanca_al_dia(self):
        """Una entrada que ya no es pública (o ya no existe) se borra: la lista no se pudre."""
        instalados = set(self.env['ir.module.module'].search([('state', '=', 'installed')]).mapped('name'))
        encontrados = metodos_de_dcasa(self.env)
        viejas = sorted(clave for clave in LISTA_BLANCA if clave[0] in instalados and clave not in encontrados)
        self.assertFalse(viejas, f'Entradas de LISTA_BLANCA que ya no son públicas: {viejas}')

    def test_motivo_en_cada_entrada(self):
        for clave, motivo in LISTA_BLANCA.items():
            self.assertTrue(motivo and len(motivo) > 10, f'{clave} necesita un motivo')

    def test_ningun_boton_de_las_vistas_llama_a_un_metodo_api_model(self):
        """Un botón ``type="object"`` llama con ``[ids]`` (vacía en la cabecera de una lista sin filas marcadas); un
        método ``@api.model`` no acepta ese argumento y falla con «takes 1 positional argument but 2 were given».
        Así falló «Vincular mi Telegram» en producción. Los métodos de botón van SIN ``@api.model`` (``self`` puede
        venir vacío)."""
        datos = self.env['ir.model.data'].search([
            ('model', '=', 'ir.ui.view'), '|', ('module', '=like', 'dcasa_%'), ('module', '=', 'website_dcasa')])
        vistas = self.env['ir.ui.view'].browse(datos.mapped('res_id')).exists()
        revisados, culpables = 0, []
        for vista in vistas:
            if not vista.model or vista.model not in self.env:
                continue
            raiz = etree.fromstring(vista.arch_db.encode())
            for boton in raiz.xpath('//button[@type="object"][@name]'):
                modelo = vista.model
                # Un botón dentro de <field name="x"><list>…</list></field> es del modelo relacionado.
                for campo in reversed([a for a in boton.iterancestors() if a.tag == 'field']):
                    definicion = self.env[modelo]._fields.get(campo.get('name'))
                    modelo = definicion.comodel_name if definicion and definicion.comodel_name else modelo
                metodo = getattr(type(self.env[modelo]), boton.get('name'), None)
                if metodo is None:
                    continue
                revisados += 1
                if getattr(metodo, '_api_model', False):
                    culpables.append(f'{modelo}.{boton.get("name")} (vista {vista.get_external_id().get(vista.id)})')
        self.assertTrue(revisados, 'La prueba no encontró ningún botón: ya no revisa nada')
        self.assertFalse(culpables, f'Botones ligados a métodos @api.model (quita el decorador): {sorted(culpables)}')

    def test_abstractos_sin_acl_no_exponen_nada(self):
        """S-09: brian.herramientas, brian.proveedores y brian.politica: nada propio por RPC."""
        for nombre_modelo in SIN_SUPERFICIE:
            if nombre_modelo not in self.env:
                continue
            modelo = self.env[nombre_modelo]
            for clase in type(modelo).mro():
                if not clase.__module__.startswith(PREFIJOS):
                    continue
                for nombre, valor in vars(clase).items():
                    if inspect.isfunction(valor):
                        self.assertFalse(es_publico(modelo, nombre), f'{nombre_modelo}.{nombre} es público')
