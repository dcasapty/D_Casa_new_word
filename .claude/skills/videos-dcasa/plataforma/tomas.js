// Las tomas de pantalla (celular 390x560, salida a 1080 de ancho). Uso: node tomas.js T01 T02 ...
const L = require('./lib.js'); const C = require('./chat_mock.js');
const fs = require('fs'); const S = __dirname; const OUT = S + '/tomas';
const ANA = S + '/estado_ana.json';
const { sleep } = L;

const chip = (pg, texto) => pg.locator('a:visible', { hasText: new RegExp('^\\s*' + texto + '\\s*$') }).first();
const ir = async (pg, ruta) => { await pg.goto(L.BASE + ruta, { waitUntil: 'networkidle' }); await sleep(600); };

async function agregarAlCarrito(pg, busqueda) {   // sin grabar: deja un producto en el carrito
  await ir(pg, '/shop?search=' + busqueda);
  await L.tocar(pg, 'a[href^="/shop/cama"]', { esperar: 2200 }); await sleep(800); await L.deslizarPor(pg, 160, 500); await sleep(300);
  await L.tocar(pg, '#add_to_cart', { esperar: 2000 });
}

const TOMAS = {
  // ---------- sin cuenta (base s0) ----------
  async T01(pg) { await ir(pg, '/'); return async () => {
    await sleep(700); await L.deslizarPor(pg, 380, 1500); await sleep(500); await L.deslizarPor(pg, -380, 1300); await sleep(400); }; },
  async T02(pg) { await ir(pg, '/'); return async () => {
    await sleep(300); await L.tocar(pg, 'a:has-text("Ver el catálogo")', { esperar: 1700 });
    await sleep(500); await L.deslizarPor(pg, 120, 600);
    await L.tocar(pg, chip(pg, 'Recámaras'), { esperar: 1500 });
    await L.deslizarPor(pg, 760, 1700); await sleep(500); await L.deslizarPor(pg, 520, 1300); await sleep(300); }; },
  async T03(pg) { await ir(pg, '/shop?search=6220'); return async () => {
    await sleep(400); await L.tocar(pg, 'a[href^="/shop/cama"]', { esperar: 1600 });
    await L.deslizarPor(pg, 160, 800); await sleep(300);
    await L.tocar(pg, '#add_to_cart', { esperar: 1900 }); await sleep(500); }; },
  async T04(pg, ctx) {
    const camas = C.prods([['Cama Queen Beige 1002', 'CAMA QUEEN BEIGE 1002'], ['Cama Queen Ivory 825', 'CAMA QUEEN IVORY YH-1002-Q'], ['Cama Queen Ligth Grey 2201', 'CAMA QUEEN LIGTH GREY 2201']]);
    await C.instalar(ctx, { respuestas: (c) => {
      if (c.texto) return { ok: true, pose: 'feliz', bloques: [{ tipo: 'texto', texto: 'Mira estas camas Queen, todas con su precio más ITBMS.' }, { tipo: 'productos', productos: camas, titulo: 'Camas Queen' }], chips: ['Calcular mi envío'] };
      return { ok: true, pose: 'feliz', bloques: [], chips: [] }; } });
    await ir(pg, '/shop?search=cama'); return async () => {
      await sleep(500); await L.tocar(pg, '.o_dcbt_burbuja', { esperar: 1800 }); await sleep(500);
      await L.escribir(pg, '#o_dcbt_texto', 'Busco una cama Queen para mi cuarto', 55);
      await sleep(250); await L.tocar(pg, '.o_dcbt_enviar', { esperar: 3300 });
      await L.tocar(pg, '.o_dcbt_btn_agregar >> nth=0', { esperar: 2400 }); await sleep(500); }; },
  async T05(pg, ctx) {
    await C.instalar(ctx, { respuestas: () => ({ ok: true, pose: 'feliz', bloques: [{ tipo: 'ubicacion', texto: '¿A dónde te lo llevamos?' }], chips: [] }) });
    await ir(pg, '/shop'); return async () => {
      await sleep(400); await L.tocar(pg, '.o_dcbt_burbuja', { esperar: 1700 }); await sleep(400);
      await L.tocar(pg, 'button.o_dcbt_chip:has-text("Cuánto cuesta el envío")', { esperar: 2600 }); await sleep(1200); }; },
  async T06(pg) { await ir(pg, '/socios/registro'); return async () => {
    await sleep(500);
    await L.escribir(pg, 'input[name=nombre]', 'Ana', 90);
    await L.escribir(pg, 'input[name=apellido]', 'Rodríguez', 70);
    await L.escribir(pg, 'input[name=celular]', '61112233', 80);
    await L.escribir(pg, 'input[name=pin]', '482915', 70);
    await L.escribir(pg, 'input[name=pin2]', '482915', 70);
    await pg.selectOption('select[name=cumple_dia]', '15'); await pg.selectOption('select[name=cumple_mes]', '7');
    await L.deslizarPor(pg, 300, 800);
    await L.tocar(pg, 'input[name=acepta]', { esperar: 500 });
    await Promise.all([pg.waitForNavigation({ waitUntil: 'networkidle' }).catch(() => {}), L.tocar(pg, 'main form button[type=submit]', { esperar: 300 })]);
    await sleep(1800); }; },

  // ---------- con la cuenta de Ana (base s2) ----------
  async T07(pg) { await agregarAlCarrito(pg, '6220'); await ir(pg, '/shop/checkout'); return async () => {
    await sleep(500); await L.deslizarPor(pg, 340, 1200); await sleep(400);
    await L.tocar(pg, '.o_dcasa_tarjeta_dir:has-text("Mamá")', { esperar: 900 }); await L.deslizarPor(pg, 240, 900); await sleep(500); }; },
  async T08(pg) { await agregarAlCarrito(pg, '6220'); await ir(pg, '/shop/checkout'); await ir(pg, '/shop/payment');
    await pg.evaluate(() => { document.querySelectorAll('*').forEach((e) => { if (/^\s*Modo de prueba\s*$/i.test(e.textContent) && ![...e.children].some((c) => /Modo de prueba/i.test(c.textContent))) { const b = e.closest('.badge') || e; b.style.display = 'none'; } }); });
    return async () => {
    await sleep(400); await L.deslizarPor(pg, 400, 1200); await sleep(300);
    await L.tocar(pg, pg.getByText('Tarjeta de crédito o débito').first(), { esperar: 1000 });
    await L.tocar(pg, pg.getByText('Yappy').first(), { esperar: 1000 });
    await L.tocar(pg, pg.getByText('Pago en la tienda').first(), { esperar: 1100 }); await sleep(300); }; },
  async T09(pg) { await ir(pg, '/mi-cuenta'); return async () => {
    await sleep(600); await L.deslizarPor(pg, 1000, 1500); await sleep(1200); }; },
  async T10(pg) { await ir(pg, '/mi-cuenta/puntos'); return async () => {
    await sleep(700); await L.deslizarPor(pg, 520, 1300); await sleep(1100); await L.deslizarPor(pg, 330, 1200); await sleep(800); }; },
  async T11(pg) { await ir(pg, '/socios/premios'); return async () => {
    await sleep(600); await L.deslizarPor(pg, 700, 1400); await sleep(1500); await L.deslizarPor(pg, 470, 1300); await sleep(700); }; },
  async T12(pg) { await ir(pg, '/socios/premios'); await L.deslizar(pg, 700, 10); return async () => {
    await sleep(500); await L.deslizarPor(pg, 280, 900); await sleep(300);
    await L.tocar(pg, 'summary:has-text("Pedir") >> nth=0', { esperar: 1100 });
    await pg.screenshot({ path: S + '/shots/t12_a.png' });
    await L.tocar(pg, 'details[open] form button[type=submit]', { esperar: 2600 }); await sleep(900); }; },
  async T13(pg) { await agregarAlCarrito(pg, '6220'); await ir(pg, '/shop/cart'); return async () => {
    await sleep(500); await L.deslizarPor(pg, 330, 1200); await sleep(500);
    await L.tocar(pg, 'button.o_dcasa_carrito_premio >> nth=0', { esperar: 2400 }); await sleep(600); await L.deslizarPor(pg, 220, 900); await sleep(900); }; },
  async T14(pg) { await ir(pg, '/mi-cuenta'); return async () => {
    await sleep(500); await L.tocar(pg, 'a[href="/mi-cuenta/compras"]:visible >> nth=-1', { esperar: 1500 }); await L.deslizarPor(pg, 260, 900); await sleep(300);
    await L.tocar(pg, 'a[href="/mi-cuenta/puntos"]:visible >> nth=-1', { esperar: 1500 });
    await L.tocar(pg, 'a[href="/mi-cuenta/datos"]:visible >> nth=-1', { esperar: 1500 }); await sleep(300); }; },
  async T16(pg, ctx) {
    await C.instalar(ctx, { respuestas: () => ({ ok: true, pose: 'feliz', bloques: [{ tipo: 'texto', texto: 'Claro. Si prefieres hablar con una persona del equipo, escríbenos por WhatsApp.' }, { tipo: 'whatsapp', texto: 'Escríbenos por WhatsApp', mensaje: 'Hola, quiero ayuda con mi compra.' }], chips: [] }) });
    await ir(pg, '/shop'); return async () => {
      await sleep(400); await L.tocar(pg, '.o_dcbt_burbuja', { esperar: 1700 }); await sleep(300);
      await L.escribir(pg, '#o_dcbt_texto', 'Quiero hablar con una persona', 55);
      await sleep(250); await L.tocar(pg, '.o_dcbt_enviar', { esperar: 3000 }); await sleep(1000); }; },
};

(async () => {
  const nombres = process.argv.slice(2);
  fs.mkdirSync(OUT, { recursive: true });
  for (const n of nombres) {
    const conAna = ['T07', 'T08', 'T09', 'T10', 'T11', 'T12', 'T13', 'T14'].includes(n);
    const { browser, ctx, pg } = await L.abrir(conAna ? { almacen: ANA } : {});
    try {
      const guion = await TOMAS[n](pg, ctx);
      await L.grabar(pg, n, guion, OUT);
      if (n === 'T06') await ctx.storageState({ path: S + '/estado_socio.json' });
    } catch (e) { console.log('FALLÓ', n, e.message.split('\n')[0]); }
    await browser.close();
  }
})();
