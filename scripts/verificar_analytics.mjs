#!/usr/bin/env node
// Revisa Google Analytics en un sitio de verdad, con Playwright (docs/ANALITICA.md).
//
//   NODE_PATH=/opt/node-tools/node_modules node scripts/verificar_analytics.mjs https://dcasapty.com
//   NODE_PATH=... node scripts/verificar_analytics.mjs http://localhost:8306 --simulado   (sin tocar a Google)
//
// Con --simulado la petición a googletagmanager.com se contesta con un gtag.js vacío y a google-analytics.com con
// 204: nada sale a Google (sirve contra un Odoo local o de prueba). Sin --simulado se mira el sitio tal cual, y
// el navegador SÍ le pide el gtag.js a Google (úsalo contra producción, ya con el ID pegado).
//
// Revisa los tres casos, cada uno en un navegador limpio:
//   1. Sin ID en el sitio (la página no trae data-dcasa-ga): no carga nada de Google y no hay errores en la consola.
//   2. Con ID pero sin aceptar las cookies (o «Solo las necesarias»): no se pide nada a Google ni existe gtag.
//   3. Con ID y «Aceptar»: gtag.js se pide UNA sola vez y los eventos no llevan datos de ninguna persona.
// Sale con código 1 si algo no se cumple.
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const args = process.argv.slice(2);
const base = (args.find((a) => /^https?:\/\//.test(a)) || "").replace(/\/$/, "");
const simulado = args.includes("--simulado");
if (!base) {
  console.error("Uso: verificar_analytics.mjs <url_base> [--simulado] [--ruta=/shop]");
  process.exit(2);
}
const ruta = (args.find((a) => a.startsWith("--ruta=")) || "--ruta=/").slice("--ruta=".length);
const RE_GOOGLE = /(googletagmanager|google-analytics|analytics\.google)\./;
// Ningún parámetro con nombre de dato personal (`ad_user_data` es un consentimiento, no un dato: se comparan nombres
// completos) ni nada que parezca un celular o un correo.
const PARAMETROS_PERSONALES = new Set(["user_id", "user_data", "email", "phone", "phone_number", "first_name", "last_name", "name", "address", "em", "ph"]);
const VALORES_PERSONALES = /\b\d{4}-?\d{4}\b|[\w.+-]+@[\w-]+\.[\w.]+/;
function nombres(valor, acumulado = new Set()) {
  if (Array.isArray(valor)) valor.forEach((v) => nombres(v, acumulado));
  else if (valor && typeof valor === "object") for (const [k, v] of Object.entries(valor)) { acumulado.add(k); nombres(v, acumulado); }
  return acumulado;
}
const sinDatosPersonales = (llamadas) =>
  ![...nombres(llamadas)].some((k) => PARAMETROS_PERSONALES.has(k)) && !VALORES_PERSONALES.test(JSON.stringify(llamadas));

const resultados = [];
function revisar(nombre, cumple, detalle = "") {
  resultados.push({ nombre, cumple });
  console.log(`${cumple ? "PASS" : "FAIL"}  ${nombre}${cumple || !detalle ? "" : `  →  ${detalle}`}`);
}

async function contexto(navegador, cookie) {
  const ctx = await navegador.newContext({ viewport: { width: 1280, height: 900 } });
  if (cookie) {
    await ctx.addCookies([{ name: "website_cookies_bar", value: encodeURIComponent(JSON.stringify(cookie)), url: base }]);
  }
  const pagina = await ctx.newPage();
  const pedidas = [];
  const errores = [];
  pagina.on("request", (r) => RE_GOOGLE.test(r.url()) && pedidas.push(r.url()));
  pagina.on("pageerror", (e) => errores.push(String(e)));
  pagina.on("console", (m) => m.type() === "error" && errores.push(m.text()));
  if (simulado) {
    await ctx.route(/googletagmanager\./, (r) => r.fulfill({ status: 200, contentType: "text/javascript", body: "/* gtag.js simulado */" }));
    await ctx.route(/google-analytics\.|analytics\.google\./, (r) => r.fulfill({ status: 204, body: "" }));
  }
  return { ctx, pagina, pedidas, errores };
}

const estadoDeLaPagina = (pagina) =>
  pagina.evaluate(() => ({
    id: document.querySelector("[data-dcasa-ga]")?.getAttribute("data-dcasa-ga") || null,
    gtag: typeof window.gtag,
    scripts: [...document.scripts].filter((s) => (s.src || "").includes("googletagmanager")).length,
    nativa: document.getElementById("tracking_code") !== null,
    llamadas: (window.dataLayer || []).map((x) => JSON.parse(JSON.stringify(Array.from(x)))),
  }));

const navegador = await chromium.launch({ executablePath: process.env.CHROMIUM || undefined });
try {
  // --- Sin aceptar nada (también dice si el sitio trae el ID o no)
  let t = await contexto(navegador);
  await t.pagina.goto(base + ruta, { waitUntil: "load", timeout: 120000 });
  await t.pagina.waitForTimeout(1500);
  const sinAceptar = await estadoDeLaPagina(t.pagina);
  const hayId = Boolean(sinAceptar.id);
  console.log(hayId ? `El sitio trae el ID ${sinAceptar.id}.` : "El sitio NO trae ID de Google Analytics (caso 1).");
  revisar("la etiqueta nativa de Odoo no se descarga sola (#tracking_code)", !sinAceptar.nativa);
  revisar("sin aceptar: no se pidió nada a Google", t.pedidas.length === 0, t.pedidas.join(" "));
  revisar("sin aceptar: no existe gtag", sinAceptar.gtag === "undefined");
  revisar("sin aceptar: ni un error en la consola", t.errores.length === 0, t.errores.join(" | "));
  if (!hayId) {
    await t.pagina.locator("#cookies-consent-all").click({ timeout: 3000 }).catch(() => {});
    await t.pagina.waitForTimeout(800);
    revisar("sin ID: aceptar las cookies tampoco carga nada de Google", t.pedidas.length === 0, t.pedidas.join(" "));
    await t.ctx.close();
  } else {
    // --- Solo las necesarias
    await t.pagina.locator("#cookies-consent-essential").click({ timeout: 8000 });
    await t.pagina.waitForTimeout(800);
    const solo = await estadoDeLaPagina(t.pagina);
    revisar("«Solo las necesarias»: Google no carga", t.pedidas.length === 0 && solo.gtag === "undefined", t.pedidas.join(" "));
    await t.ctx.close();

    // --- Aceptar
    t = await contexto(navegador);
    await t.pagina.goto(base + ruta, { waitUntil: "load", timeout: 120000 });
    await t.pagina.locator("#cookies-consent-all").click({ timeout: 8000 });
    await t.pagina.waitForTimeout(2500);
    const aceptado = await estadoDeLaPagina(t.pagina);
    const peticionesGtag = t.pedidas.filter((u) => u.includes("/gtag/js"));
    revisar("al aceptar: gtag.js se pidió una sola vez", peticionesGtag.length === 1 && aceptado.scripts === 1,
      `${peticionesGtag.length} peticiones, ${aceptado.scripts} etiquetas`);
    revisar("al aceptar: gtag existe y trae el ID", aceptado.gtag === "function" && peticionesGtag[0]?.includes(`id=${sinAceptar.id}`));
    revisar("al aceptar: consentimiento de anuncios denegado y sin señales de Google",
      JSON.stringify(aceptado.llamadas).includes('"ad_storage":"denied"') &&
        JSON.stringify(aceptado.llamadas).includes('"allow_google_signals":false'));
    revisar("al aceptar: ningún dato personal en los eventos", sinDatosPersonales(aceptado.llamadas), JSON.stringify(aceptado.llamadas));
    revisar("al aceptar: ni un error en la consola", t.errores.length === 0, t.errores.join(" | "));
    // Recargar con la elección guardada: una sola vez por página.
    t.pedidas.length = 0;
    await t.pagina.reload({ waitUntil: "load" });
    await t.pagina.waitForTimeout(2000);
    const recargada = await estadoDeLaPagina(t.pagina);
    revisar("con la elección guardada: carga una sola vez al abrir la página",
      t.pedidas.filter((u) => u.includes("/gtag/js")).length === 1 && recargada.scripts === 1);
    await t.ctx.close();
  }
} finally {
  await navegador.close();
}

const fallas = resultados.filter((r) => !r.cumple).length;
console.log(fallas ? `\n${fallas} revisión(es) fallaron.` : "\nTodo en orden.");
process.exit(fallas ? 1 : 0);
