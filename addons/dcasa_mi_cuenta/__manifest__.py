{
    'name': "D'CASA Panamá — Mi cuenta (panel del cliente)",
    'summary': "El panel del cliente en /mi-cuenta: compras, abonos (cuánto le falta), entregas, puntos y datos, "
               "con celular + PIN o con la cuenta de la tienda",
    'description': """
Mi cuenta D'CASA
================

Un solo lugar para el cliente, sencillo y pensado para el celular (se usa de pie en el mostrador):

* **Inicio**: lo pendiente primero (la compra con saldo: «Te falta $X», lo pagado y hasta cuándo; o la entrega
  lista; o los premios por recoger), la última compra con su línea de tiempo, los puntos y WhatsApp.
* **Compras**: pedidos, cotizaciones, apartados y facturas sueltas en grupos («Por pagar», «Por entregar o
  retirar», «Ya las tienes», «Canceladas»), con foto del mueble y el detalle de cada abono.
* **Puntos**: lo que antes era /socios/cuenta, ordenado para el mostrador, con el bloque «Misiones» (puntos.json,
  sección «misiones»: registrarse, completar los datos y dejar una reseña) y «Puntos que puedes usar ahora» mientras los
  de misiones esperan a la primera compra con puntos.
* **Mis datos**: lo que tenemos; «Completa tus datos» llena SOLO lo vacío (correo y cumpleaños) y manda el enlace para
  verificar el correo (/mi-cuenta/correo/<enlace>, de un solo uso y con vencimiento); cambiar el PIN o la contraseña y
  salir.
* **Tus opiniones** (/mi-cuenta/opiniones): opinar de lo que compró y pagó por completo, una vez por producto, y
  ver en qué quedó (Gerencia la lee antes de publicarla; website_dcasa/models/resena.py).

Las cifras de pago salen SOLO de ``account.move._dcasa_estado_abono()`` (dcasa_invoice): esta pantalla lee y no
escribe nada; los abonos se siguen registrando con «Pagar» en la factura, como siempre.

**Entrega a domicilio** (opcional: solo si está instalado ``dcasa_choferes``): la compra dice «Preparando tu pedido»,
«En camino», «Entregada» o «No pudimos entregarla» (con una frase amable y el botón para escribirnos), leyendo el estado
de la entrega del chofer (motor/envio.py). Nunca el nombre, el teléfono ni la foto del chofer ni las notas del libro, y
solo las entregas de las compras de quien entró. Sin ``dcasa_choferes``, Mi cuenta se ve como siempre.

**Plazo de entrega** (tanda 5): en la sección «Entrega» de una compra de la tienda web con entrega a domicilio, la frase
del ajuste «Plazo de entrega a domicilio» de website_dcasa (de fábrica, máximo 1 o 2 días según la demanda), mientras la
entrega no haya salido y no falte pagar. Vacío = no se muestra (docs/PLAZO_ENTREGA_WEB.md).

Se entra con la sesión de socio (celular + PIN, ``dcasa_socios``) o con la cuenta de la tienda (portal). Todo se
lee filtrando por la ficha comercial del cliente: un pedido o una factura de otra persona responde 404. A quien entra
con PIN no se le enseñan cédula, dirección, teléfonos ni PDF.
""",
    'version': '19.0.1.2.0',
    'category': 'Website/Website',
    'author': "D'CASA Panamá",
    'website': 'https://dcasapty.com',
    'license': 'LGPL-3',
    'depends': ['dcasa_base', 'website_dcasa', 'dcasa_socios', 'dcasa_invoice', 'sale_stock', 'website_sale',
                'auth_signup'],
    'data': [
        'views/mi_cuenta_templates.xml',
        'views/herencias_templates.xml',
    ],
    'assets': {
        'web.assets_frontend': [
            'dcasa_mi_cuenta/static/src/scss/mi_cuenta.scss',
            'dcasa_mi_cuenta/static/src/js/copiar.js',
        ],
    },
    'installable': True,
}
