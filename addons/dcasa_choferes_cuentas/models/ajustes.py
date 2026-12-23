"""Los ajustes del pago semanal a los choferes (decisión del dueño, 23 dic 2026).

Todo lo que cobra el cliente por el envío es del chofer, y se le paga por semana. Lo que el dueño todavía no ha dicho
queda aquí como ajuste, con el valor que el sistema ya tenía: nada se inventa.

* **El chofer ve lo que se le paga** (apagado de fábrica): con esto encendido, su aplicación muestra el envío de cada
  viaje y lo que tiene por cobrar en la semana. Apagado, su pantalla queda sin dinero, como antes.
* **Día en que empieza la semana** (lunes de fábrica: la semana va de lunes a domingo).
* **Día de pago** (vacío de fábrica: no hay día fijo). Solo se le dice al chofer; no paga nada solo.
* **Un viaje «No estuvo en casa» o «Se devolvió» se le paga** (apagado de fábrica: sigue «por decidir», lo ve Gerencia
  caso por caso, como hasta hoy).

Lo que recibe el chofer con envío gratis no es un ajuste: hoy es cero porque la promoción anula el envío en la factura
y no nace deuda; cambiarlo pide una cuenta de gasto que decide la contadora.
"""
from odoo import api, fields, models
from odoo.addons.dcasa_choferes.motor import reglas

DIAS = [(str(numero), nombre.capitalize()) for numero, nombre in enumerate(reglas.DIAS_DE_LA_SEMANA)]


class DcasaChoferAjustesPago(models.Model):
    _inherit = 'dcasa.chofer.ajustes'

    pago_chofer_ve = fields.Boolean(
        'El chofer ve lo que se le paga', default=False, tracking=True,
        help='Encendido: en su aplicación el chofer ve el envío de cada viaje («Te pagan B/. 15.00»), cómo va («Por '
             'pagarte» o «Pagado el…») y lo que tiene por cobrar en la semana. Nunca ve precios, totales ni la venta. '
             'Apagado: su pantalla no muestra dinero.')
    pago_semana_empieza = fields.Selection(
        DIAS, 'La semana de pago empieza el', required=True, default='0', tracking=True,
        help='De fábrica, lunes: la semana va de lunes a domingo. Cambia cómo se agrupa el cierre semanal y lo que el '
             'chofer ve como «esta semana»; no cambia ningún monto.')
    pago_dia = fields.Selection(
        DIAS, 'Día en que se les paga', tracking=True,
        help='Vacío: sin día fijo. Con un día puesto, el chofer lee «Se paga los viernes». Solo informa: no paga nada.')
    pago_fallido = fields.Boolean(
        'Pagar también los viajes «No estuvo en casa» y «Se devolvió»', default=False, tracking=True,
        help='Apagado (como hasta hoy): esos viajes quedan «En camino o por decidir» y Gerencia decide caso por caso. '
             'Encendido: cuentan como por pagar en el cierre semanal, igual que un viaje entregado.')

    @api.model
    def _pago_vigente(self):
        """``{'ve', 'empieza', 'dia', 'fallido'}`` con lo de la ficha o, si no está, lo de fábrica."""
        # La ficha es una sola y se busca una vez por transacción: la lista del chofer lo pregunta por cada pedido y no
        # debe costar una consulta cada vez (sus campos sí se leen frescos: salen de la caché del ORM).
        memoria = self.env.cr.cache
        if 'dcasa_pago_ficha' not in memoria:
            memoria['dcasa_pago_ficha'] = self.sudo().search([], order='id', limit=1).id
        ficha = self.sudo().browse(memoria['dcasa_pago_ficha'] or [])
        empieza = int(ficha.pago_semana_empieza) if ficha and ficha.pago_semana_empieza else 0
        dia = reglas.DIAS_DE_LA_SEMANA[int(ficha.pago_dia)] if ficha and ficha.pago_dia else ''
        return {'ve': bool(ficha and ficha.pago_chofer_ve), 'empieza': empieza, 'dia': dia,
                'fallido': bool(ficha and ficha.pago_fallido)}
