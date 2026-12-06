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
    'version': '19.0.1.0.0',
    'category': 'Sales/CRM',
    'author': "D'CASA Panamá",
    'website': 'https://dcasapty.com',
    'license': 'LGPL-3',
    'depends': ['dcasa_base', 'dcasa_conversaciones', 'dcasa_sofia', 'dcasa_brian', 'dcasa_socios', 'dcasa_contactos',
                'crm', 'sale_crm'],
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
        # Envíos especiales: los mensajes del envío masivo, sus listas y la ficha marcada «Cliente de la Zona».
        'data/za_plantillas.xml',
        'views/lote_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            # La pantalla de resultados de Gerencia (static/src/resultados).
            'dcasa_zona_ataque/static/src/resultados/scss/*.scss',
            'dcasa_zona_ataque/static/src/resultados/js/*.js',
            'dcasa_zona_ataque/static/src/resultados/xml/*.xml',
            # La pantalla de trabajo de la Zona (static/src/pantalla; ver static/src/README_pantalla.md).
            'dcasa_zona_ataque/static/src/pantalla/scss/*.scss',
            'dcasa_zona_ataque/static/src/pantalla/js/*.js',
            'dcasa_zona_ataque/static/src/pantalla/xml/*.xml',
        ],
    },
    'installable': True,
}
