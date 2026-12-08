# ruff: noqa: F821
# Etapa 2: después de que Ana se registró (en la toma). Correo verificado, usuario del portal, direcciones, dos compras pagadas.
import datetime
from odoo import fields
P = env['res.partner'].sudo()
ana = P.search([('name', '=', 'Ana Rodríguez'), ('parent_id', '=', False)], limit=1)
assert ana, 'Ana no existe: registrarla primero'
CORREO = 'ana.rodriguez@example.com'
ana.write({'email': CORREO, 'street': 'Calle 8 Sur, Barrio Balboa', 'city': 'La Chorrera',
           'country_id': env.ref('base.pa').id, 'vat': '8-765-4321'})
ana.write({'dcasa_correo_verificado': CORREO, 'dcasa_correo_verificado_en': fields.Datetime.now()})
# direcciones guardadas (entrega)
for nombre, calle in (('Casa', 'Calle 8 Sur, casa 14, Barrio Balboa'), ('Mamá', 'Avenida Libertador, edificio Las Palmas, apto 3B')):
    if not P.search([('parent_id', '=', ana.id), ('name', '=', nombre)]):
        P.create({'parent_id': ana.id, 'type': 'delivery', 'name': nombre, 'street': calle, 'city': 'La Chorrera',
                  'country_id': env.ref('base.pa').id, 'phone': ana.phone, 'email': CORREO, 'zip': '0000'})
# usuario del portal con el mismo celular y correo
U = env['res.users'].sudo().with_context(no_reset_password=True)
if not U.search([('login', '=', CORREO)]):
    U.create({'name': ana.name, 'login': CORREO, 'email': CORREO, 'password': 'ana-demo-2026', 'partner_id': ana.id,
              'group_ids': [(6, 0, [env.ref('base.group_portal').id])]})
# dos compras pagadas (definen un saldo creíble: 1 punto por dólar pagado, ITBMS incluido)
T = env['product.template'].sudo()
def variante(txt):
    t = T.search([('name', 'ilike', txt)], limit=1)
    assert t, txt
    return t.product_variant_id
compras = [
    (datetime.date(2026, 11, 14), [variante('Sofá de 3 Puestos Color Blanco 77090-3'), variante('Sofá de 2 Puestos Color Blanco 77090-2')]),
    (datetime.date(2026, 11, 28), [variante('Colchon DR Dream Ortopedico Queen')]),
]
for dia, prods in compras:
    orden = env['sale.order'].sudo().create({'partner_id': ana.id, 'date_order': datetime.datetime.combine(dia, datetime.time(15, 0)),
                                             'order_line': [(0, 0, {'product_id': p.id, 'product_uom_qty': 1}) for p in prods]})
    orden.action_confirm()
    orden.date_order = datetime.datetime.combine(dia, datetime.time(15, 0))
    factura = orden._create_invoices()
    factura.write({'invoice_date': dia})
    factura.action_post()
    env['account.payment.register'].with_context(active_model='account.move', active_ids=factura.ids).create({})._create_payments()
    print('compra', dia, factura.name, factura.amount_total, factura.payment_state)
ana.invalidate_recordset()
ana._dcasa_revisar_misiones('sistema')
print('saldo', ana.dcasa_saldo, 'canjeable', ana.dcasa_saldo_canjeable)
env.cr.commit()
