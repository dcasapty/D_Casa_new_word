{
    'name': "D'CASA Panamá — Mis entregas (choferes)",
    'summary': 'Una pantalla móvil solo para choferes: toman un pedido listo, ven adónde llevarlo y marcan cómo '
               'salió, sin facturas, chats, ventas ni dinero',
    'description': """
Plataforma de choferes, fase 1 (pedido de la dueña, 2026-12-10). Ver docs/CHOFERES.md.

* **El chofer no es usuario de Odoo.** Entra a ``/choferes`` con su celular y un PIN (el mismo patrón de ``/socios``:
  PBKDF2 con la pimienta ``DCASA_PIN_PEPPER``, que no se rota nunca; PIN temporal que dicta Gerencia; candado por
  intentos; el mismo mensaje para «no existe» y «PIN malo»). Suspenderlo corta su sesión al instante.
* **Pedidos disponibles** (el reparto es mixto): aparece uno cuando la salida de bodega está lista, el pedido está
  pagado completo y va a domicilio. El chofer ve la zona, los kilómetros (si Gerencia lo deja) y qué lleva (productos y
  cantidades), **sin dinero**. Al tomarlo (un candado: dos choferes no toman el mismo) ve el nombre de pila, la
  dirección, el teléfono, el WhatsApp y las rutas de Waze y Google Maps; al soltarlo o cerrarlo deja de verlos.
* **Cómo salió**: entregado, no estuvo en casa o se devolvió, con nota y foto (sin EXIF). Cada cambio queda en un libro
  que no se edita ni se borra (quién, cuándo, la nota). «Se devolvió» solo avisa a Bodega y a Gerencia: no mueve
  inventario ni dinero.
* **Gerencia y la persona de la Zona de Ataque** asignan, sueltan o vuelven a ofrecer un pedido (Envíos › Entregas de
  los choferes); Gerencia da de alta a los choferes y les reinicia el PIN (Envíos › Choferes).
* Lo que el chofer NUNCA ve: facturas, precios, chats, ventas, clientes que no sean de sus entregas tomadas, su saldo.
* Fuera de esta fase (anotado en docs/CHOFERES.md): avisos push con app instalable y viajes por lote.
""",
    # 19.0.1.1.0 (2026-12-12): el orden de la lista del chofer de fábrica pasa a «por zona, el más antiguo primero»
    # (migrations/19.0.1.1.0) y el aviso por correo «tu pedido va en camino» (depende de dcasa_correo).
    # 19.0.1.2.0 (2026-12-15): el tablero de entregas, «Reprogramar» y «Recibido en bodega».
    # 19.0.1.3.0 (2026-12-19): «Listo en bodega» (validar la salida no es «Entregado»), la escalera del envío en la
    # venta, la Zona y Mi cuenta, «Entregado» a mano, la dirección completa en la nota y «Entregas pendientes» partido.
    # 19.0.1.4.0 (2026-12-20): Gerencia mueve tarjetas del tablero de entregas (arrastrar o «Mover a…»), el
    # «Historial» y la foto que se limpia sola al cambiar el día.
    # 19.0.1.5.0 (2026-12-20): Gerencia deshace un «Entregado» marcado por error (tipo «deshace» en el libro; «Deshacer
    # entregado» en la ficha, el «Historial» y desde «Entregado hoy» en el tablero).
    # 19.0.1.7.0 (2026-12-22): la línea del pedido arriba del chat (Pago → Bodega → Chofer) y los botones sin caso.
    # 19.0.1.6.0 (2026-12-22): «Mis pedidos», la página propia de la persona de la Zona (reemplaza a la
    # pestaña «Entregas»).
    # 19.0.1.8.0 (2026-12-23): la aplicación del chofer por pestañas (Disponibles · Mías · Ruta · Historial · Cuenta),
    # vista por zona y orden por chofer, el detalle con la ruta hasta la zona y el peaje, y los días de historial.
    'version': '19.0.1.8.0',
    'category': 'Inventory/Delivery',
    'author': "D'CASA Panamá",
    'website': 'https://dcasapty.com',
    'license': 'LGPL-3',
    # dcasa_ubicacion: la ficha de la entrega (dirección, referencia, quién recibe, Waze, Google Maps, foto de la
    # casa); dcasa_barras: «salida lista» y «pagada completa» (el mismo criterio del panel de Bodega); dcasa_socios: el
    # PIN y su candado; dcasa_zona_ataque: el rol de la persona de la Zona, que también asigna.
    # dcasa_correo: el aviso «tu pedido va en camino» al cliente sale por la misma capa de correo (marco con el logo,
    # cola, política de Resend) que la factura y la cotización; no hay otra.
    'depends': ['dcasa_base', 'dcasa_envios', 'dcasa_ubicacion', 'dcasa_barras', 'dcasa_socios', 'dcasa_zona_ataque',
                'dcasa_correo', 'mail', 'sale_stock'],
    'data': [
        'security/ir.model.access.csv',
        'security/choferes_security.xml',
        'data/choferes_data.xml',
        'views/chofer_views.xml',
        'views/entrega_views.xml',
        'views/ajustes_views.xml',
        'wizard/asignar_views.xml',
        'views/menus.xml',
        'views/choferes_templates.xml',
        # Avisos push y app instalable (docs/CHOFERES.md › «Avisos en el celular»): después de las plantillas que
        # heredan.
        'security/push_security.xml',
        'data/push_data.xml',
        'views/push_views.xml',
        'views/push_templates.xml',
        # Cómo va la entrega del último pedido, solo lectura, en la venta (y, para la Zona, en su caso).
        'views/entrega_visible_views.xml',
        # «Mandar al chofer»: el botón de la venta (el de la Zona de Ataque es una función de su pantalla: assets).
        'views/mandar_views.xml',
        # El aviso por correo «tu pedido va en camino»: la plantilla y el filtro en «Correos a clientes».
        'data/correo_data.xml',
        'views/correo_en_camino_views.xml',
        # El tablero de entregas (Envíos › Tablero de entregas), «Reprogramar» y «Recibido en bodega».
        'views/tablero_views.xml',
        # «Listo en bodega» y la escalera del envío: la venta, «Entregado» a mano, el ajuste de las vendedoras, la vista
        # partida de «Entregas pendientes» y la dirección completa en la nota de entrega.
        'views/logistica_views.xml',
        'views/nota_entrega_templates.xml',
        # «Mis pedidos»: la página, su menú y el interruptor de las vendedoras.
        'views/mis_pedidos_views.xml',
    ],
    'assets': {
        # La función «Mandar al chofer» del detalle del cliente en la Zona de Ataque (se enchufa en
        # ``dcasa_za_funciones``).
        'web.assets_backend': [
            'dcasa_choferes/static/src/zona/js/*.js',
            'dcasa_choferes/static/src/zona/xml/*.xml',
            # El tablero de entregas: las cuentas grandes de cada columna y las tarjetas.
            'dcasa_choferes/static/src/tablero/*.js',
            'dcasa_choferes/static/src/tablero/*.xml',
            'dcasa_choferes/static/src/tablero/*.scss',
            # Inicio › «Entregas pendientes» partido en dos (con el borde que se arrastra) y la escalera de la venta.
            'dcasa_choferes/static/src/logistica/*.js',
            'dcasa_choferes/static/src/logistica/*.xml',
            'dcasa_choferes/static/src/logistica/*.scss',
            # «Mis pedidos» (de noche, los colores de la Zona ya traen los grises de Odoo).
            'dcasa_choferes/static/src/mis_pedidos/*.js',
            'dcasa_choferes/static/src/mis_pedidos/*.xml',
            'dcasa_choferes/static/src/mis_pedidos/*.scss',
        ],
    },
    'installable': True,
}
