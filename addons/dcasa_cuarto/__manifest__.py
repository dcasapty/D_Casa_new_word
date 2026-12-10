{
    'name': "D'CASA Panamá — Previsualiza tu cuarto",
    'summary': 'En la tienda web: el cliente sube la foto de su cuarto, elige una cama publicada y ve cómo quedaría',
    'description': """
«Previsualiza tu cuarto» en la tienda web (docs/PREVISUALIZAR_CUARTO.md). Nace APAGADO: la dueña pidió no abrirlo al
público hasta probarlo bien.

* Una página, ``/previsualiza-tu-cuarto``: el cliente elige una cama (publicada, de una categoría habilitada y marcada
  como apta), toma o sube la foto de su cuarto, acepta el aviso (18 años, uso de la foto, borrado a las 24 horas) y ve
  antes y el después con el aviso «Imagen ilustrativa generada con IA», más los botones de comprar y WhatsApp,
  probar otra cama, descargar y compartir.
* La IA corre en el Worker de Juan (instrucciones fijas allá; el texto del cliente nunca llega a la IA).
  El proveedor
  se cambia en Sitio web › Previsualiza tu cuarto (hoy: Muse Image de Meta).
* La IA no puede garantizar la cama al píxel (Muse Image no tiene máscara): el servidor hace una revisión liviana
  del resultado y, si no pasa, no se muestra (un segundo intento y luego un mensaje).
* Topes por persona (sin cuenta y con cuenta), por conexión, total del día y gasto del mes (al llegar, se apaga solo y
  avisa por Telegram). Las fotos viven en R2, fuera de las copias de la base, y se borran cada hora al vencer su plazo.
* Sitio web › Previsualiza tu cuarto (Gerencia y administradores): estado (apagado, solo administradores, público),
  categorías, topes, gasto y cómo va.
""",
    'version': '19.0.1.0.0',
    'category': 'Website/Website',
    'author': "D'CASA Panamá",
    'website': 'https://dcasapty.com',
    'license': 'LGPL-3',
    'depends': ['website_dcasa', 'dcasa_buscar_foto', 'dcasa_conversaciones', 'dcasa_adjuntos_r2', 'website_sale',
                'website_cf_turnstile'],
    'data': [
        'security/ir.model.access.csv',
        'data/parametros.xml',
        'data/ir_cron.xml',
        'data/menu.xml',
        'views/templates.xml',
        'views/ajustes_views.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'dcasa_cuarto/static/src/scss/cuarto.scss',
            'dcasa_cuarto/static/src/js/cuarto.js',
        ],
    },
    'installable': True,
}
