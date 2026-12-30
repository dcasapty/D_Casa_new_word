{
    'name': "D'CASA Panamá — Envíos (calculadora)",
    'summary': 'Cuánto cuesta un envío desde la tienda: buscar el lugar como lo dice el cliente, el precio con su '
               'desglose y la tarifa que aprueba Gerencia',
    'description': """
Pedido de la dueña (2026-11-06): poner la calculadora de envíos (el HTML de la propuesta) en el menú «Envíos», con el
scroll que funcione, y dejar el código listo para que, el día que D'CASA tenga su propia flota, el cliente calcule su
envío en la página web.

* **Calculadora** (Envíos › Calculadora, todo el equipo): el buscador grande (sin tildes, abreviaturas, frases, errores
  de dedo, lugares conocidos), filtros por tipo y distrito, el precio con su desglose, «Copiar el precio», la ruta en
  Google Maps desde la tienda, «¿Quisiste decir…?», «Agregar este lugar» (queda el nombre de quien lo agregó) y
  «Calcular por kilómetros» con la tabla por tramos. Mientras la tarifa no esté aprobada: «Tarifa en revisión». Un
  lugar que agrega alguien que no es Gerencia queda «Por revisar»: Juan no da su precio hasta que Gerencia toca
  «Marcar revisado» en la ficha.
* **Lugares** (lista, se exporta a Excel con el precio) y **Tarifa** (Gerencia y administradores: la fórmula, los
  cargos aparte, subir o bajar todo en %, aprobarla con quién y cuándo, el historial y «Cargar lugares y tarifa desde
  el archivo»).
* **A dónde no vamos** (pedido de la persona dueña, 2026-12-30; Gerencia y administradores): los lugares,
  corregimientos, distritos o provincias a donde no se entrega. Se quedan sin precio en todas partes; Juan se disculpa
  y ofrece el retiro en la tienda, y la web no deja pagar a domicilio ahí.
* **Un solo motor** en Python, sin Odoo (``motor/``): la fórmula y el buscador portados con fidelidad del HTML. Lo usan
  la pantalla (por RPC), Brian (``cotizar_envio``) y, mañana, la web y Juan: ``dcasa.envio.lugar.buscar_para_cotizar``
  y ``dcasa.envio.tarifa.cotizar_lugar`` / ``cotizar_km``. La web todavía no cotiza (ver docs/ENVIOS.md).
* **Enlace para choferes** (pedido de la dueña, 2026-11-09; Envíos › Tarifa, Gerencia y administradores): un solo
  enlace secreto, sin usuario de Odoo (``/envios/choferes/<enlace>``), apagado de fábrica. El chofer busca el lugar o
  toca «Usar mi ubicación» (el lugar de la tabla más cercano, a no más de 3 km) y ve solo el nombre, la zona, el
  precio y la ruta en Google Maps; nunca los km, la tabla ni el desglose, y ningún precio mientras la tarifa esté en
  revisión. «Crear un enlace nuevo» deja sin efecto el anterior; queda quién y cuándo en el historial. Límite por IP,
  sin caché ni indexado; la ubicación no se guarda.
* **Promoción de envío** (pedido de la dueña, 2026-11-12; Envíos › Promoción de envío, Gerencia y administradores):
  fechas, mínimo de la compra (con o sin ITBMS), provincias o distritos con envío gratis, abono en el resto y si no
  aplica con colchón; una sola vigente a la vez y con historial. Los precios de envío no cambian: la cuenta la hace el
  motor (``motor/promocion.py``). Juan suma el envío (y la promoción) a la cotización por el mismo camino que «Agregar
  envío» (``sale.order._dcasa_envio_poner``). Viene cargada la de noviembre de 2026.
* **El envío no es venta** (pedido de la dueña, 2026-12-10; Envíos › Envíos por pagar y Ajustes de envíos por pagar,
  Gerencia y contabilidad): con la cuenta de los envíos por pagar puesta (vacía de fábrica; la escoge la contadora),
  el envío de la factura va a esa cuenta de pasivo y no a ventas; al despachar queda lo que se le debe al chofer, que
  se paga con su factura de proveedor y su pago (en la pantalla, escogiendo el chofer, o con «Permitir» en Telegram).
  Con la cuenta vacía, todo como antes. Brian: ``envios_por_pagar``, ``pagar_envio_al_chofer``,
  ``ver_ajustes_de_envios_por_pagar`` y ``cambiar_ajustes_de_envios_por_pagar``.
* Los datos (los lugares y los precios) **no** van en el repositorio: Gerencia sube el archivo.

Ver docs/ENVIOS.md.
""",
    'version': '19.0.1.5.0',
    'category': 'Inventory/Delivery',
    'author': "D'CASA Panamá",
    'website': 'https://dcasapty.com',
    'license': 'LGPL-3',
    # dcasa_catalogo (colchones y combos, y por él website_dcasa y dcasa_invoice) y delivery: el envío en la cotización.
    'depends': ['dcasa_base', 'dcasa_interfaz', 'dcasa_contabilidad', 'dcasa_brian', 'dcasa_catalogo', 'delivery',
                'mail'],
    'data': [
        'security/ir.model.access.csv',
        'security/por_pagar_security.xml',
        'views/lugar_views.xml',
        'views/no_vamos_views.xml',
        'views/tarifa_views.xml',
        'views/promocion_views.xml',
        'views/choferes_templates.xml',
        'views/por_pagar_views.xml',
        'wizard/importar_views.xml',
        'views/menus.xml',
        'data/promocion_data.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'dcasa_envios/static/src/scss/*.scss',
            'dcasa_envios/static/src/js/*.js',
            'dcasa_envios/static/src/xml/*.xml',
        ],
    },
    'uninstall_hook': '_dcasa_envios_uninstall',
    'installable': True,
}
