import { describe, expect, it, vi } from "vitest";

import { handleRequest } from "../src/handler";
import { esEscaner, esSondeo } from "../src/bots";
import { isBlockedPath, route, rutaEstatica } from "../src/routing";

/**
 * SEO (docs/SEO.md): lo que Google tiene que poder leer pasa por el Worker sin estorbos.
 *
 * - `robots.txt`, `sitemap.xml` y el archivo de verificación de Search Console (`/google<16>.html`) los sirve Odoo cada
 *   vez: ni se guardan en el borde, ni se bloquean, ni los toma por un sondeo de escáner.
 * - Los rastreadores de Google (Googlebot, la inspección de Search Console, AdsBot) nunca son «escáneres».
 * - El staging dice `noindex, nofollow` en TODA respuesta (incluso en robots.txt: el sitio de pruebas no compite con el real).
 */
const SITIO = "https://dcasapty.com";
const ARCHIVO = "/google1234567890abcdef.html";
const RUTAS_DE_GOOGLE = ["/robots.txt", "/sitemap.xml", "/sitemap-1-abc.xml", ARCHIVO];

describe("robots.txt, sitemap.xml y el archivo de Search Console", () => {
  it("van a Odoo, sin guardarse y sin bloquearse", () => {
    for (const ruta of RUTAS_DE_GOOGLE) {
      const url = new URL(SITIO + ruta);
      expect(isBlockedPath(url.pathname), ruta).toBe(false);
      expect(route(url, "GET", "dcasapty.com"), ruta).toEqual({ kind: "origin", cacheable: false });
      expect(rutaEstatica(url, "GET"), ruta).toBeNull();
      expect(esSondeo(url.pathname), `${ruta} no es un sondeo de escáner`).toBe(false);
    }
  });

  it("el www se manda al dominio sin www con 301, también robots.txt y sitemap.xml", () => {
    for (const ruta of RUTAS_DE_GOOGLE) {
      const decision = route(new URL(`https://www.dcasapty.com${ruta}`), "GET", "dcasapty.com");
      expect(decision, ruta).toEqual({ kind: "redirect", location: `${SITIO}${ruta}`, status: 301 });
    }
  });

  it("Googlebot, la inspección de Search Console y AdsBot no son escáneres", () => {
    for (const ua of [
      "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
      "Mozilla/5.0 (Linux; Android 6.0.1; Nexus 5X Build/MMB29P) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
      "Mozilla/5.0 (compatible; Google-InspectionTool/1.0)",
      "AdsBot-Google (+http://www.google.com/adsbot.html)",
      "Googlebot-Image/1.0",
      "Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)",
    ]) {
      expect(esEscaner(ua), ua).toBe(false);
    }
  });

  it("llegan a Odoo como cualquier otra petición, con Googlebot como User-Agent", async () => {
    const forward = vi.fn(async () => new Response("User-agent: *\n", { headers: { "Content-Type": "text/plain" } }));
    for (const ruta of RUTAS_DE_GOOGLE) {
      const peticion = new Request(SITIO + ruta, { headers: { "User-Agent": "Googlebot/2.1 (+http://www.google.com/bot.html)" } });
      const res = await handleRequest(peticion, { forward });
      expect(res.status, ruta).toBe(200);
      expect(res.headers.get("X-Robots-Tag"), `${ruta}: producción no lleva noindex`).toBeNull();
    }
    expect(forward).toHaveBeenCalledTimes(RUTAS_DE_GOOGLE.length);
  });

  it("el sitio de pruebas (staging) dice noindex, nofollow en todo, también en robots.txt", async () => {
    const forward = vi.fn(async () => new Response("User-agent: *\n", { headers: { "Content-Type": "text/plain" } }));
    for (const ruta of ["/robots.txt", "/sitemap.xml", "/", "/shop"]) {
      const res = await handleRequest(new Request(SITIO + ruta), { forward, entorno: "staging" });
      expect(res.headers.get("X-Robots-Tag"), ruta).toBe("noindex, nofollow");
    }
  });
});
