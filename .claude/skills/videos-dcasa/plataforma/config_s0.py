# ruff: noqa: F821
P = env['ir.config_parameter'].sudo()
P.set_param('dcasa_brian_tienda.dormir_de_noche', 'False')
P.set_param('dcasa_brian_tienda.activo', 'True')
t = env['payment.provider'].sudo().browse(27)
t.write({'state': 'test', 'is_published': True})
env.cr.commit()
print('config s0 ok', t.state)
