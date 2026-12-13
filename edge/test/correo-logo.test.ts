/**
 * El logo de los correos de D'CASA (pedido del dueño, 2026-12-12: «los correos llegan sin el logo»).
 *
 * Los correos (facturas, cotizaciones, Camila, Socios) llevan el logo como una imagen enlazada
 * (`https://dcasapty.com/dcasa_base/static/img/logo_correo.png`, `RUTA_LOGO` de addons/dcasa_correo/models/correo.py).
 * Quien la pide no es una persona con sesión: es el servidor de imágenes de Gmail (`GoogleImageProxy`), el de Yahoo,
 * Outlook, Apple Mail (Privacidad de Correo) o Thunderbird: sin cookies, con otro User-Agent y sin Referer.
 * Estas pruebas vigilan que el borde los deje pasar y que la ruta se sirva como un estático guardado en el borde:
 * sin pasar por ninguna sesión, con Odoo reiniciando y con las cabeceras que un cliente de correo necesita.
 * (Lo que Odoo pone en el HTML del correo lo prueban `dcasa_correo:TestLogoEnLosCorreosDeVerdad` y
 * `dcasa_camila:TestElMismoLogoEnTodosLosCorreos`.)
 */
import { describe, expect, it } from "vitest";

import camila from "../../addons/dcasa_camila/models/camila.py?raw";
import correo from "../../addons/dcasa_correo/models/correo.py?raw";
import socios from "../../addons/dcasa_socios/models/correo_marca.py?raw";
import { filtrarAutomatizados } from "../src/bots";
import { handleRequest } from "../src/handler";
import { esAssetCacheable, esAssetVersionado, isBlockedPath, route } from "../src/routing";
import { claveAsset } from "../src/tienda/assets";
import type { AlmacenTienda } from "../src/tienda/paginas";

/** La ruta que Odoo pone en el correo: sale de `RUTA_LOGO` (una sola fuente), no de una copia escrita aquí. */
const RUTA_LOGO = /^RUTA_LOGO = '([^']+)'/m.exec(correo)?.[1] ?? "";
const HOST = "dcasapty.com";
const URL_LOGO = `https://${HOST}${RUTA_LOGO}`;

/** Quién baja el logo de un correo. Ninguno manda cookies ni Referer. */
const CLIENTES_DE_CORREO: Record<string, string> = {
  "Gmail (servidor de imágenes)": "Mozilla/5.0 (Windows NT 5.1; rv:11.0) Gecko Firefox/11.0 (via ggpht.com GoogleImageProxy)",
  "Yahoo Mail": "YahooMailProxy; https://help.yahoo.com/kb/yahoo-mail-proxy-SLN28749.html",
  "Outlook / Hotmail": "Mozilla/5.0 (compatible; MSIE 9.0; Windows NT 6.1; Trident/5.0) Outlook-Express/7.0",
  "Apple Mail (Privacidad de Correo)": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148",
  Thunderbird: "Mozilla/5.0 (X11; Linux x86_64; rv:128.0) Gecko/20100101 Thunderbird/128.0",
  "sin User-Agent": "",
};

const PNG = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 1, 2, 3, 4]);

const get = (url: string, userAgent: string) =>
  new Request(url, { method: "GET", headers: userAgent ? { "User-Agent": userAgent, Accept: "image/*,*/*;q=0.8" } : {} });

function almacenMemoria(): AlmacenTienda {
  const datos = new Map<string, { texto?: string; bytes?: ArrayBuffer; meta?: Record<string, string> }>();
  return {
    async leer(clave) {
      const e = datos.get(clave);
      return e?.texto !== undefined ? { texto: e.texto, meta: e.meta ?? null } : null;
    },
    async escribir(clave, texto, meta) {
      datos.set(clave, { texto, meta });
    },
    async leerBinario(clave) {
      const e = datos.get(clave);
      return e?.bytes ? { bytes: e.bytes, meta: e.meta ?? null } : null;
    },
    async escribirBinario(clave, bytes, meta) {
      datos.set(clave, { bytes, meta });
    },
    async meta(clave) {
      const e = datos.get(clave);
      return e ? (e.meta ?? {}) : null;
    },
  };
}

/** Odoo como lo vería el borde: el estático del logo, público y sin cookies (así lo manda Odoo; comprobado en producción). */
function odooFalso(estado: { caido: boolean }) {
  const pedidos: Request[] = [];
  const forward = async (pedido: Request): Promise<Response> => {
    pedidos.push(pedido);
    if (estado.caido) return new Response("arrancando", { status: 503, headers: { "Retry-After": "30" } });
    if (new URL(pedido.url).pathname !== RUTA_LOGO) return new Response("no existe", { status: 404 });
    return new Response(PNG, {
      status: 200,
      headers: {
        "Content-Type": "image/png",
        "Cache-Control": "public, max-age=604800",
        ETag: '"logo-correo"',
        "Content-Disposition": "inline; filename=logo_correo.png",
      },
    });
  };
  return { forward, pedidos };
}

describe("la ruta del logo de los correos", () => {
  it("sale de RUTA_LOGO (correo.py) y es un PNG de un estático de módulo", () => {
    expect(RUTA_LOGO).toMatch(/^\/[a-z0-9_]+\/static\/.+\.png$/);
    // Camila no tiene su copia: usa la de dcasa_correo. Socios (no puede importarla) escribe la misma ruta.
    expect(camila).not.toContain("logo_correo.png");
    expect(socios).toContain(RUTA_LOGO);
  });

  it("el borde no la bloquea, no la toma por un sondeo y la guarda en su caché (con o sin una marca de versión)", () => {
    for (const ruta of [RUTA_LOGO, `${RUTA_LOGO}?v=2`]) {
      expect(isBlockedPath(ruta), ruta).toBe(false);
      expect(esAssetCacheable(ruta), ruta).toBe(true);
      expect(route(new URL(`https://${HOST}${ruta}`), "GET", HOST)).toEqual({ kind: "origin", cacheable: true });
      expect(route(new URL(`https://${HOST}${ruta}`), "HEAD", HOST)).toEqual({ kind: "origin", cacheable: true });
    }
    // Sin versión en la URL: se guarda igual, pero caduca con cada invalidación (el logo puede cambiar de archivo).
    expect(esAssetVersionado(RUTA_LOGO)).toBe(false);
  });

  it("con www el borde contesta 301 al dominio canónico: por eso el correo usa el dominio sin www", () => {
    const decision = route(new URL(`https://www.${HOST}${RUTA_LOGO}`), "GET", HOST);
    expect(decision).toEqual({ kind: "redirect", location: URL_LOGO, status: 301 });
  });
});

describe("quien baja el logo de un correo no es una persona con sesión", () => {
  for (const [nombre, userAgent] of Object.entries(CLIENTES_DE_CORREO)) {
    it(`${nombre}: el filtro de bots lo deja pasar y no lo cuenta como intento`, async () => {
      expect(await filtrarAutomatizados(get(URL_LOGO, userAgent), new URL(URL_LOGO))).toBeNull();
    });
  }

  it("se sirve como imagen, con la caché pública que Odoo dijo, sin cookies y a cada cliente de correo", async () => {
    const odoo = odooFalso({ caido: false });
    const pendientes: Promise<unknown>[] = [];
    const deps = {
      forward: odoo.forward,
      canonicalHost: HOST,
      waitUntil: (p: Promise<unknown>) => void pendientes.push(p),
      tienda: { activa: true, almacen: almacenMemoria(), token: "t".repeat(40) },
    };
    for (const [nombre, userAgent] of Object.entries(CLIENTES_DE_CORREO)) {
      const respuesta = await handleRequest(get(URL_LOGO, userAgent), deps);
      await Promise.all(pendientes);
      expect(respuesta.status, nombre).toBe(200);
      expect(respuesta.headers.get("Content-Type"), nombre).toBe("image/png");
      expect(respuesta.headers.get("Cache-Control"), nombre).toContain("public");
      expect(respuesta.headers.has("Set-Cookie"), nombre).toBe(false);
      expect(new Uint8Array(await respuesta.arrayBuffer()), nombre).toEqual(PNG);
    }
  });

  it("después de la primera vez sale del borde sin molestar a Odoo, y si Odoo se reinicia se sirve la copia", async () => {
    const estado = { caido: false };
    const odoo = odooFalso(estado);
    const pendientes: Promise<unknown>[] = [];
    const almacen = almacenMemoria();
    const deps = {
      forward: odoo.forward,
      canonicalHost: HOST,
      waitUntil: (p: Promise<unknown>) => void pendientes.push(p),
      tienda: { activa: true, almacen, token: "t".repeat(40) },
    };
    const gmail = CLIENTES_DE_CORREO["Gmail (servidor de imágenes)"];
    const primera = await handleRequest(get(URL_LOGO, gmail), deps);
    await Promise.all(pendientes);
    expect(primera.headers.get("X-Dcasa-Cache")).toBe("MISS");
    expect(await almacen.meta(claveAsset(RUTA_LOGO))).not.toBeNull();

    const pedidosAntes = odoo.pedidos.length;
    for (const userAgent of Object.values(CLIENTES_DE_CORREO)) {
      const segunda = await handleRequest(get(URL_LOGO, userAgent), deps);
      expect(segunda.status).toBe(200);
      expect(segunda.headers.get("X-Dcasa-Cache")).toBe("HIT");
      expect(new Uint8Array(await segunda.arrayBuffer())).toEqual(PNG);
    }
    expect(odoo.pedidos.length, "Odoo ni se entera").toBe(pedidosAntes);

    // Un despliegue deja a Odoo caído unos minutos: el logo de un correo que se abre en ese rato sigue saliendo.
    estado.caido = true;
    const mientras = await handleRequest(get(URL_LOGO, gmail), deps);
    expect(mientras.status).toBe(200);
    expect(mientras.headers.get("Content-Type")).toBe("image/png");
  });
});
