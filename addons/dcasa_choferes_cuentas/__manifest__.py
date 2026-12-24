{
    'name': "D'CASA Panamá — Cuentas por chofer",
    'summary': 'Liga la deuda del envío al chofer que lo llevó: propone el chofer en «Pagar al chofer» y un reporte '
               'de cuenta por chofer y el cierre semanal para Gerencia y contabilidad',
    'description': """
Puente entre ``dcasa_envios`` (lo que se le debe al chofer y «Pagar al chofer») y ``dcasa_choferes`` (quién llevó cada
pedido y cómo salió). Pedido de la dueña (2026-12-11). Ver docs/CHOFERES.md, «Ligar la deuda al chofer».

* **Proponer, nunca pagar solo**: al abrir «Pagar al chofer» de un envío cuya entrega salió «Entregado» por un
  chofer, el campo «Chofer» ya viene con esa persona (contabilidad puede cambiarlo). Si el viaje no existe, va en
  camino, o salió «No estuvo en casa» o «Se devolvió», no se propone nada: la ventana solo muestra el estado y la nota
  del chofer, y Gerencia decide caso por caso. No cambia el monto, ni cuándo nace la deuda, ni el pago.
* **El contacto de pago**: el chofer de la pantalla ``/choferes`` no es un contacto de Odoo y a quien se le paga sí.
  Gerencia liga cada chofer con su contacto en su ficha (Envíos › Choferes › «Contacto para pagarle»). Sin contacto
  ligado, no se propone (no se adivina por nombre ni por celular).
* **Cuenta por chofer** (Envíos › Cuenta por chofer; Gerencia y contabilidad, los mismos que pagan): por chofer y por
  fechas, cuántos envíos entregó, cuánto está por pagarle, cuánto ya se le pagó y cuánto está en camino o por decidir.
  Solo con las cifras que ya están en el sistema. Las vendedoras no lo ven.
* **Pago semanal** (el dueño, 2026-12-23): Envíos › Cierre semanal de choferes, por chofer y por semana, con «Marcar
  pagada la semana» (el mismo flujo de «Pagar al chofer», envío por envío). Con el ajuste «El chofer ve lo que se le
  paga» (apagado de fábrica), el chofer ve en su aplicación el envío de cada viaje y lo que tiene por cobrar.
""",
    'version': '19.0.1.1.0',
    'category': 'Inventory/Delivery',
    'author': "D'CASA Panamá",
    'website': 'https://dcasapty.com',
    'license': 'LGPL-3',
    'depends': ['dcasa_envios', 'dcasa_choferes'],
    'data': [
        'security/ir.model.access.csv',
        'security/cuentas_security.xml',
        'views/chofer_views.xml',
        'views/por_pagar_views.xml',
        'views/cuenta_views.xml',
        'views/semana_views.xml',
    ],
    'installable': True,
}
