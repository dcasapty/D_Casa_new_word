{
    'name': "D'CASA Panamá — Zona de Ataque (núcleo)",
    'summary': 'La cola de seguimiento y cierre de ventas por el WhatsApp de seguimiento: casos, rol, libros y API',
    'description': """
La Zona de Ataque (docs/ZONA_DE_ATAQUE.md) es una mesa de trabajo de una o varias personas, con todas las herramientas,
que se
dedican a CERRAR las ventas que se quedaron sin seguimiento. Este módulo es el núcleo del lado de Odoo:

* el rol «Zona de Ataque» (persona) y «Agente de Zona de Ataque» (un usuario para un agente de IA); la persona implica
  Vendedora y NO lleva Caja: solo Caja confirma pagos;
* los casos de la cola (``dcasa.za.caso``), el libro que no se edita (``dcasa.za.evento``), la ruta del cliente
  (``dcasa.za.ruta``), el esfuerzo de cada persona y los ajustes de la dueña (todos vacíos de fábrica);
* Sofía pasa SOLA a la cola al cliente del WhatsApp oficial que ya pasó 24 horas, sin mandar ningún mensaje;
* la vendedora que tenía al cliente ve su chat congelado y nada de lo posterior; no se entera de que existe una Zona;
* la Zona solo escribe por el QR, con todos los frenos (botón rojo, candado de turno, «No contactar», guardia de
salida);
* la API de servidor para la pantalla y las herramientas del MCP (``za_*``).
""",
    'version': '19.0.1.0.9',
    'category': 'Sales/CRM',
    'author': "D'CASA Panamá",
    'website': 'https://dcasapty.com',
    'license': 'LGPL-3',
    # dcasa_ubicacion (2026-12-19): el punto exacto del cliente, su enlace del mapa y la sucursal de Ferguson para el
    # envío o retiro obligatorio y «🚚 Envío» con su ubicación.
    'depends': ['dcasa_base', 'dcasa_invoice', 'dcasa_conversaciones', 'dcasa_sofia', 'dcasa_brian', 'dcasa_socios',
                'dcasa_contactos', 'dcasa_ubicacion', 'crm', 'sale_crm'],
    'data': [
        'security/za_security.xml',
        'security/ir.model.access.csv',
        'security/za_reglas.xml',
        'data/za_data.xml',
        'data/ir_cron.xml',
        'views/za_views.xml',
        'views/ajustes_views.xml',
        'views/comprobante_views.xml',
        'views/pantalla_views.xml',
        'views/menus.xml',
        'data/ir_cron_medicion.xml',
        'views/resultados_views.xml',
        # CRM › Zona de Ataque › Puesta en marcha (cuelga del menú de la Zona, que ya existe aquí).
        'views/pantalla_puesta_en_marcha_views.xml',
        # Envíos especiales: los mensajes del envío masivo, sus listas y la ficha marcada «Cliente de la Zona».
        'data/za_plantillas.xml',
        'data/ir_cron_redaccion.xml',
        'views/lote_views.xml',
        # El origen «Zona de Ataque» de las cotizaciones que arma su agente: arregla las de antes.
        'data/origen_data.xml',
        # La alerta de «caso sin atender»: su ajuste (en el formulario de ajustes) y su cron.
        'views/ajustes_alerta_views.xml',
        'data/ir_cron_alerta.xml',
        # El escalón «la cotización vence hoy o mañana» del orden de la cola.
        'views/ajustes_cola_views.xml',
        # Los interruptores de los avisos al instante por Telegram (venta web, pago, contestó un cliente).
        'views/ajustes_avisos_views.xml',
        'data/ir_cron_entrega_atrasada.xml',
        # El bot de Telegram de la Zona: «Conectar el bot de la Zona» (Gerencia) y «Vincular Telegram de la Zona».
        'views/telegram_bot_zona_views.xml',
        # Envío o retiro obligatorio (2026-12-19): sus interruptores en Ajustes de la Zona.
        'views/ajustes_entrega_views.xml',
        # La Zona le escribe a alguien fuera de la cola (2026-12-20): «Abrir el caso…», encendido de fábrica.
        'views/ajustes_fuera_de_cola_views.xml',
        # Varias cuentas, UNA persona (2026-12-20): «Cuentas de cada persona» y «Es una cuenta de…».
        'views/ajustes_cuentas_views.xml',
        # Validar pagos por el WhatsApp interno y en el Inicio (2026-12-22): apagados de fábrica.
        'data/ir_cron_pagos.xml',
        'views/pagos_views.xml',
        # El cliente completa sus datos y paga con un solo enlace (2026-12-22): apagado de fábrica.
        'views/compra_views.xml',
        'views/compra_pagina.xml',
        # El enlace de pago vence (horas en Ajustes, 8 de fábrica) y no cobra lo agotado (2026-12-22).
        'views/enlace_vigencia_views.xml',
    ],
    'assets': {
        # La cuenta regresiva del enlace de pago en la página del pedido (views/enlace_vigencia_views.xml).
        'web.assets_frontend': [
            'dcasa_zona_ataque/static/src/portal/enlace_reloj.js',
        ],
        'web.assets_backend': [
            # La marca de la Zona en variables --za-* (antes que las pantallas: la de trabajo y la de Gerencia la leen).
            'dcasa_zona_ataque/static/src/comun/za_marca.scss',
            'dcasa_zona_ataque/static/src/comun/copiar_datos.scss',
            # La bandeja de comprobantes de Caja (static/src/comprobantes): su noche sale de las variables --za-*.
            'dcasa_zona_ataque/static/src/comprobantes/scss/*.scss',
            # La pantalla de resultados de Gerencia (static/src/resultados).
            'dcasa_zona_ataque/static/src/resultados/scss/*.scss',
            'dcasa_zona_ataque/static/src/resultados/js/*.js',
            'dcasa_zona_ataque/static/src/resultados/xml/*.xml',
            # La pantalla de trabajo de la Zona (static/src/pantalla; ver static/src/README_pantalla.md).
            'dcasa_zona_ataque/static/src/pantalla/scss/*.scss',
            'dcasa_zona_ataque/static/src/pantalla/js/*.js',
            'dcasa_zona_ataque/static/src/pantalla/xml/*.xml',
            # «¿Cómo se entrega?» y la tarjeta de la ubicación (2026-12-22): lo mismo en la Zona y en Conversaciones.
            'dcasa_zona_ataque/static/src/envio/*.scss',
            'dcasa_zona_ataque/static/src/envio/*.js',
            'dcasa_zona_ataque/static/src/envio/*.xml',
            # «🔗 Enlace de pago» de las vendedoras en Conversaciones (2026-12-21): la misma ventana de la Zona.
            'dcasa_zona_ataque/static/src/conversaciones/*.scss',
            'dcasa_zona_ataque/static/src/conversaciones/*.js',
            'dcasa_zona_ataque/static/src/conversaciones/*.xml',
        ],
        # La noche de la pantalla de resultados (los grises de Odoo): solo en el paquete oscuro y DESPUÉS de la hoja
        # clara, para pisar sus variables. Va en su propia carpeta para que el comodín de la hoja clara no la alcance.
        'web.assets_web_dark': [
            # La noche de la marca (--za-*): también DESPUÉS de la clara; nombrada una por una porque vive en `comun/`.
            'dcasa_zona_ataque/static/src/comun/za_marca.dark.scss',
            'dcasa_zona_ataque/static/src/resultados/oscuro/*.dark.scss',
            'dcasa_zona_ataque/static/src/pantalla/oscuro/tema_conversaciones.dark.scss',
            'dcasa_zona_ataque/static/src/envio/oscuro/entrega.dark.scss',
        ],
    },
    'installable': True,
}
