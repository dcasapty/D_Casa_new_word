#!/usr/bin/env node
// Revisa el contraste del panel del equipo en claro u oscuro, con Playwright (docs/TEMA_POR_HORARIO.md).
//
//   NODE_PATH=/opt/node-tools/node_modules node scripts/contraste_panel.mjs http://localhost:8069 admin admin
//   ... --tema claro            (de fábrica: oscuro)
//   ... --rutas /odoo/bodega,/odoo/zona-de-ataque     (de fábrica: un puñado de pantallas clave)
//   ... --menus                  (todas las pantallas de los menús: lee /web/webclient/load_menus; tarda varios minutos)
//
// Entra con ese usuario, guarda su tema (el ajuste «Tema del panel», como lo haría la persona desde su menú), recorre las
// pantallas y, por cada texto visible, mide el contraste de su color contra el fondo REAL (capas compuestas, con la
// opacidad). Avisa lo que queda por debajo de 3:1 y, en oscuro, los bloques claros grandes. Falsos positivos conocidos: un
// botón deshabilitado (la opacidad baja la letra pero no el fondo) y las barras celestes de dos gráficas.
// Sale con código 1 si encuentra algo. Usa un usuario de PRUEBA y una base de PRUEBA (cambia su ajuste de tema).
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const [base, usuario, clave, ...resto] = process.argv.slice(2);
if (!base || !usuario || !clave) {
    console.error("Uso: node scripts/contraste_panel.mjs <url> <usuario> <clave> [--tema claro|oscuro] [--rutas /a,/b] [--menus]");
    process.exit(2);
}
const opcion = (nombre) => { const i = resto.indexOf(nombre); return i >= 0 ? resto[i + 1] : undefined; };
const tema = opcion("--tema") === "claro" ? "claro" : "oscuro";
const RUTAS = (opcion("--rutas") || "/odoo/action-dcasa_interfaz.action_dcasa_inicio,/odoo/action-sale.action_quotations_with_onboarding,/odoo/bodega,/odoo/zona-de-ataque,/odoo/action-dcasa_conversaciones.accion_conversaciones").split(",");

/** Se evalúa DENTRO de la página. */
function analizar({ minimo, oscuro }) {
    const leer = (c) => {
        const m = (c || "").match(/rgba?\(([^)]+)\)/);
        if (!m) { return null; }
        const p = m[1].split(/[,\s/]+/).filter(Boolean).map(Number);
        return { r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1 };
    };
    const luz = ({ r, g, b }) => {
        const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
        return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
    };
    const mezcla = (a, b) => ({ r: a.r * a.a + b.r * (1 - a.a), g: a.g * a.a + b.g * (1 - a.a), b: a.b * a.a + b.b * (1 - a.a), a: 1 });
    const fondoDe = (el) => {
        const capas = [];
        let imagen = false;
        for (let p = el; p; p = p.parentElement) {
            const cs = getComputedStyle(p);
            imagen = imagen || (cs.backgroundImage && cs.backgroundImage !== "none");
            const bg = leer(cs.backgroundColor);
            if (bg && bg.a > 0) { capas.push(bg); if (bg.a >= 1) { break; } }
        }
        return { color: capas.reverse().reduce((abajo, capa) => mezcla(capa, abajo), { r: 255, g: 255, b: 255, a: 1 }), imagen };
    };
    const visible = (el) => {
        const r = el.getBoundingClientRect();
        if (r.width < 2 || r.height < 2) { return false; }
        for (let p = el; p && p !== document.documentElement; p = p.parentElement) {
            const cs = getComputedStyle(p);
            if (cs.display === "none" || cs.visibility === "hidden" || Number(cs.opacity) === 0) { return false; }
        }
        return true;
    };
    const opacidad = (el) => { let o = 1; for (let p = el; p; p = p.parentElement) { o *= Number(getComputedStyle(p).opacity); } return o; };
    const nombre = (el) => el.tagName.toLowerCase() + ([...el.classList].slice(0, 2).map((c) => "." + c).join(""));
    const letras = [];
    const claros = [];
    for (const el of document.querySelectorAll("body *")) {
        if (el.closest("svg, script, style, noscript, canvas, iframe") || !visible(el)) { continue; }
        const cs = getComputedStyle(el);
        const texto = [...el.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join("").trim();
        if (texto && leer(cs.color)) {
            const fondo = fondoDe(el);
            const tinta = mezcla({ ...leer(cs.color), a: opacidad(el) * leer(cs.color).a }, fondo.color);
            const a = luz(tinta), b = luz(fondo.color);
            const razon = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
            if (razon < minimo && !fondo.imagen) { letras.push(`${razon.toFixed(2)}  ${nombre(el)}  «${texto.slice(0, 40)}»`); }
        }
        const bg = leer(cs.backgroundColor);
        const r = el.getBoundingClientRect();
        if (oscuro && bg && bg.a > 0.6 && r.width * r.height > 5000 && luz(bg) > 0.45) { claros.push(`${nombre(el)}  ${cs.backgroundColor}`); }
    }
    return { letras: [...new Set(letras)], claros: [...new Set(claros)] };
}

const navegador = await chromium.launch({ args: ["--no-sandbox"] });
const pagina = await (await navegador.newContext({ viewport: { width: 1280, height: 800 }, locale: "es-PA" })).newPage();
await pagina.goto(`${base}/web/login`);
await pagina.fill("input[name=login]", usuario);
await pagina.fill("input[name=password]", clave);
await pagina.press("input[name=password]", "Enter");
await pagina.waitForURL((u) => !u.pathname.includes("/web/login"), { timeout: 60000 });
await pagina.waitForFunction(() => window.odoo?.loader?.modules.get("@web/core/user")?.user.settings.id, null, { timeout: 90000 });
await pagina.evaluate((valor) => odoo.loader.modules.get("@web/core/user").user.setUserSettings("dcasa_tema", valor), tema);

let rutas = RUTAS;
if (resto.includes("--menus")) {
    const menus = await pagina.evaluate(async () => (await fetch("/web/webclient/load_menus")).json());
    rutas = Object.values(menus).filter((m) => m.actionID).map((m) => `/odoo/action-${m.actionID}`);
}
let hallazgos = 0;
for (const ruta of [...new Set(rutas)]) {
    try {
        await pagina.goto(base + ruta, { waitUntil: "domcontentloaded" });
        await pagina.waitForSelector(".o_action_manager .o_action, .o_action_manager > div", { timeout: 30000 });
        await pagina.waitForTimeout(1500);
        const llego = await pagina.evaluate(() => [...document.querySelectorAll("link[rel=stylesheet]")].some((l) => l.href.includes("assets_web_dark")) ? "oscuro" : "claro");
        const r = await pagina.evaluate(analizar, { minimo: 3, oscuro: tema === "oscuro" });
        const falla = llego !== tema ? 1 : 0;
        hallazgos += r.letras.length + r.claros.length + falla;
        console.log(`${r.letras.length + r.claros.length + falla ? "!!" : "ok"} ${ruta} (${llego})`);
        if (falla) { console.log(`     pidió ${tema} y llegó ${llego}`); }
        r.letras.forEach((x) => console.log(`     letra  ${x}`));
        r.claros.forEach((x) => console.log(`     CLARO  ${x}`));
    } catch (e) {
        console.log(`-- ${ruta}: no cargó (${String(e.message).split("\n")[0]})`);
    }
}
await navegador.close();
process.exit(hallazgos ? 1 : 0);
