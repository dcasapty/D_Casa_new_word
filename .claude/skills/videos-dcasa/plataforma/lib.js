// Grabador de pantalla de celular: CDP screencast -> cuadros con tiempo -> mp4 a 30 fps (1080 de ancho)
const { chromium } = require('playwright');
const fs = require('fs'); const path = require('path'); const { execSync } = require('child_process');
const BASE = 'http://localhost:8069';
const W = 390, H = 560, DSF = 1080 / 390;
const sleep = (ms) => new Promise(r => setTimeout(r, ms));

async function abrir({ almacen, ctxOpts = {} } = {}) {
  const browser = await chromium.launch({ args: ['--font-render-hinting=none'] });
  const ctx = await browser.newContext({ viewport: { width: W, height: H }, deviceScaleFactor: DSF, isMobile: true, hasTouch: true, locale: 'es-PA', timezoneId: 'America/Panama', ...(almacen ? { storageState: almacen } : {}), ...ctxOpts });
  const pg = await ctx.newPage();
  // anillo de toque (como el de una grabación de celular): se pinta en cada toque, nada más
  await pg.addInitScript(() => {
    const css = '.__toque{position:fixed;z-index:2147483647;width:64px;height:64px;margin:-32px 0 0 -32px;border-radius:50%;background:rgba(20,20,40,.18);border:3px solid rgba(255,255,255,.9);box-shadow:0 0 0 1px rgba(20,20,40,.25);pointer-events:none;animation:__t .55s ease-out forwards}@keyframes __t{0%{transform:scale(.55);opacity:1}100%{transform:scale(1.25);opacity:0}}';
    const poner = () => { if (document.getElementById('__toque_css')) return; const s = document.createElement('style'); s.id = '__toque_css'; s.textContent = css; (document.head || document.documentElement).appendChild(s); };
    const onTouch = (e) => { poner(); const t = (e.touches && e.touches[0]) || e; const d = document.createElement('div'); d.className = '__toque'; d.style.left = t.clientX + 'px'; d.style.top = t.clientY + 'px'; document.documentElement.appendChild(d); setTimeout(() => d.remove(), 650); };
    addEventListener('touchstart', onTouch, { passive: true, capture: true });
  });
  return { browser, ctx, pg };
}

async function grabar(pg, nombre, fn, dirOut) {
  const carp = path.join(dirOut, nombre); fs.rmSync(carp, { recursive: true, force: true }); fs.mkdirSync(carp, { recursive: true });
  const cdp = await pg.context().newCDPSession(pg);
  const marcas = []; let n = 0; let t0 = null;
  cdp.on('Page.screencastFrame', async (f) => {
    const t = f.metadata.timestamp; if (t0 === null) t0 = t;
    const nombreF = String(n++).padStart(5, '0') + '.jpg';
    fs.writeFileSync(path.join(carp, nombreF), Buffer.from(f.data, 'base64'));
    marcas.push([nombreF, t - t0]);
    cdp.send('Page.screencastFrameAck', { sessionId: f.sessionId }).catch(() => {});
  });
  await cdp.send('Page.startScreencast', { format: 'jpeg', quality: 92, maxWidth: 1080, maxHeight: 1920, everyNthFrame: 1 });
  const inicio = Date.now();
  await sleep(250);
  let err = null;
  try { await fn(); } catch (e) { err = e; }
  await sleep(500);
  await cdp.send('Page.stopScreencast').catch(() => {});
  const fin = (Date.now() - inicio) / 1000;
  // lista concat con duraciones; el último cuadro dura hasta el final
  let lista = '';
  for (let i = 0; i < marcas.length; i++) {
    const dur = i < marcas.length - 1 ? marcas[i + 1][1] - marcas[i][1] : Math.max(0.2, fin - marcas[i][1]);
    lista += `file '${marcas[i][0]}'\nduration ${Math.max(dur, 0.001).toFixed(4)}\n`;
  }
  if (marcas.length) lista += `file '${marcas[marcas.length - 1][0]}'\n`;
  fs.writeFileSync(path.join(carp, 'lista.txt'), lista);
  const mp4 = path.join(dirOut, nombre + '.mp4');
  execSync(`ffmpeg -y -loglevel error -f concat -safe 0 -i ${carp}/lista.txt -vf "fps=30,scale=1080:1550:flags=lanczos,format=yuv420p" -c:v libx264 -preset medium -crf 17 -movflags +faststart ${mp4}`);
  const info = `${nombre}: ${marcas.length} cuadros, ${(marcas.length / Math.max(0.1, marcas[marcas.length - 1] ? marcas[marcas.length - 1][1] : 1)).toFixed(1)} cuadros/s, ${fin.toFixed(1)} s`;
  console.log(info);
  if (err) { console.log('ERROR en la toma:', err.message); throw err; }
  return mp4;
}

// desplazamiento suave con aceleración (como un dedo)
async function deslizar(pg, destino, ms = 1400) {
  await pg.evaluate(([d, ms]) => new Promise((res) => {
    const y0 = scrollY; const t0 = performance.now(); const ease = (t) => t < .5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
    const paso = (t) => { const k = Math.min(1, (t - t0) / ms); scrollTo(0, y0 + (d - y0) * ease(k)); k < 1 ? requestAnimationFrame(paso) : res(); };
    requestAnimationFrame(paso);
  }), [destino, ms]);
}
async function deslizarPor(pg, dy, ms = 1400) { const y = await pg.evaluate(() => scrollY); return deslizar(pg, y + dy, ms); }

// toque en un elemento (con anillo) y pausa
async function tocar(pg, sel, { esperar = 600, dentro = null } = {}) {
  const el = typeof sel === 'string' ? pg.locator(sel).first() : sel;
  await el.scrollIntoViewIfNeeded().catch(() => {});
  const bb = await el.boundingBox(); if (!bb) throw new Error('sin caja: ' + sel);
  await pg.touchscreen.tap(bb.x + bb.width / 2, bb.y + bb.height / 2);
  await sleep(esperar);
}
async function escribir(pg, sel, texto, delay = 85) { const el = pg.locator(sel).first(); await tocar(pg, el, { esperar: 350 }); await pg.keyboard.type(texto, { delay }); }

module.exports = { abrir, grabar, deslizar, deslizarPor, tocar, escribir, sleep, BASE, W, H };
