from odoo import fields, models

from .tema import TEMAS

# Cómo ve cada persona la lista de Productos (aprobado por la dueña; js/variantes_en_lista.js).
PRODUCTOS_VARIANTES = [
    ('no', 'Como siempre: el total de cada producto'),
    ('abiertas', 'Por variante, con las variantes abiertas'),
    ('cerradas', 'Por variante, con las variantes cerradas'),
]


class ResUsersSettings(models.Model):
    _inherit = 'res.users.settings'

    # Es de la persona, no de la tienda: la vendedora puede tenerlo apagado y Gerencia encendido. Se guarda en sus
    # ajustes de usuario de Odoo (no en el navegador): lo que elige en la computadora vale también en el celular.
    dcasa_productos_variantes = fields.Selection(
        PRODUCTOS_VARIANTES, string='Lista de Productos por variante', default='no', required=True,
        help='El interruptor «Existencias: Por variante» de la lista de Productos: apagado, cada producto con su '
             'total, como siempre; encendido, los productos con medidas o colores se abren en una fila por variante '
             'con lo que hay de cada una.')

    # El tema del panel de cada persona (decisión del dueño, 2026-12-12). «Automático» (de fábrica): oscuro de noche y
    # claro de día, a las horas de la tienda (models/tema.py). Claro u Oscuro: fijo, a toda hora y en todos sus equipos.
    # Lo lee el servidor al armar la pantalla (models/ir_http.py), así no hay parpadeo al cargar.
    dcasa_tema = fields.Selection(
        TEMAS, string='Tema del panel', default='auto', required=True,
        help='Automático: el panel se ve oscuro de noche y claro de día (las horas las pone Gerencia en Ventas › '
             'Configuración › Tema del panel). Claro u Oscuro: siempre así, sin importar la hora. Solo cambia el panel '
             'del equipo: el sitio, Mi cuenta y los correos son siempre claros.')
