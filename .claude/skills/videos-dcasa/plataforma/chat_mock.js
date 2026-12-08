// Andrés (el chat de ventas): el Worker no corre aquí, así que se contesta con lo que el Worker mandaría,
// armado con productos y precios REALES de la base de grabación (nombres y precios de dcasapty.com).
const { execSync } = require('child_process');
const WORKER = 'https://andres-demo.test';
const CORS = { 'access-control-allow-origin': '*', 'access-control-allow-headers': 'authorization,content-type', 'access-control-allow-methods': 'POST,GET,OPTIONS' };

function slugificar(texto) {
  return texto.toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[^a-z0-9]+/g, '-').replace(/^-+/, '').replace(/-+$/, '');
}

function prods(lista) {
  return lista.map(([nombre, patron]) => {
    const sql = "select pt.id, pp.id, pt.list_price from product_template pt join product_product pp on pp.product_tmpl_id=pt.id where pt.is_published and pt.name->>'en_US' ilike '" + patron + "' order by pt.id limit 1";
    const salida = execSync('psql -h localhost -U odoo -d dcasa_video -tAF"|" -c "' + sql + '"', { env: { ...process.env, PGPASSWORD: 'odoo' } }).toString().trim();
    const fila = salida.split('|');
    if (fila.length < 3) throw new Error('producto no encontrado: ' + patron);
    const tid = fila[0], pid = fila[1], precio = fila[2];
    return { producto_id: Number(pid), plantilla_id: Number(tid), nombre, precio_texto: '$' + Number(precio).toFixed(2) + ' + ITBMS', disponibilidad: null,
      imagen: '/web/image/product.template/' + tid + '/image_512', url: '/shop/' + slugificar(nombre) + '-' + tid, agregable: true };
  });
}

async function instalar(ctx, opciones) {
  const respuestas = opciones && opciones.respuestas;
  // el pase (Odoo lo firma con el Worker de verdad; aquí uno de mentira)
  await ctx.route('**/dcasa/brian/v1/pase', (r) => r.fulfill({ status: 200, contentType: 'application/json',
    body: JSON.stringify({ ok: true, pase: 'demo', worker: WORKER, vence_en: 1800, noche: false, avisar_cerrado: false, sugerencias: ['Camas', 'Salas'] }) }));
  await ctx.route(WORKER + '/**', async (r) => {
    const req = r.request();
    if (req.method() === 'OPTIONS') return r.fulfill({ status: 204, headers: CORS });
    if (req.url().endsWith('/voz')) return r.fulfill({ status: 200, headers: CORS, contentType: 'application/json', body: JSON.stringify({ ok: false }) });
    let cuerpo = {};
    try { cuerpo = JSON.parse(req.postData() || '{}'); } catch (e) { cuerpo = {}; }
    const f = respuestas || (() => ({ ok: true, pose: 'feliz', bloques: [], chips: [] }));
    const datos = await f(cuerpo);
    await new Promise((s) => setTimeout(s, datos._espera || 1100));
    delete datos._espera;
    return r.fulfill({ status: 200, headers: CORS, contentType: 'application/json', body: JSON.stringify(datos) });
  });
}
module.exports = { instalar, prods, WORKER };
