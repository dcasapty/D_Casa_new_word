# ruff: noqa: F821
import base64, json, re, os
S = os.environ['S']
datos = json.load(open(S + '/prod_set.json'))
T = env['product.template'].with_context(lang='es_419')
vistos = []
orden = 1
for p in datos:
    nombre = p['name']
    t = T.search([('name', '=', nombre)], limit=1)
    cats = [int(re.search(r'-(\d+)$', c).group(1)) for c in p['cats'] if re.search(r'-(\d+)$', c)]
    vals = {'name': nombre, 'list_price': float(p['price'].replace(',', '')), 'is_published': True,
            'sale_ok': True, 'website_sequence': orden, 'allow_out_of_stock_order': True}
    if cats:
        vals['public_categ_ids'] = [(6, 0, cats)]
    if p['img'] and os.path.exists(p['img']):
        vals['image_1920'] = base64.b64encode(open(p['img'], 'rb').read())
    if t:
        t.write(vals)
    else:
        vals.update({'type': 'consu', 'is_storable': False})
        t = T.create(vals)
    vistos.append(t.id)
    orden += 1
otros = T.search([('id', 'not in', vistos), ('is_published', '=', True)])
otros.write({'is_published': False})
env.cr.commit()
print('espejo listo:', len(vistos), 'publicados;', len(otros), 'ocultados')
