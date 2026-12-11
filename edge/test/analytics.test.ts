import { describe, expect, it, vi } from "vitest";

import { handleRequest } from "../src/handler";

/**
 * Google Analytics (docs/ANALITICA.md): el Worker NO necesita permitir ningún dominio de Google.
 *
 * La etiqueta (`gtag.js` de googletagmanager.com) la descarga el navegador y manda sus visitas a google-analytics.com,
 * analytics.google.com o regionN.google-analytics.com. Al navegador solo lo frenaría una Content-Security-Policy con
 * `script-src`, `connect-src`, `img-src` o `default-src`. El borde solo pone `frame-ancestors 'self'` (y no pisa la que
 * mande Odoo). Esta prueba cuida esa suposición: si algún día el borde estrena una CSP con listas de dominios, esta
 * prueba falla y hay que permitir ahí SOLO lo de Google Analytics (`https://www.googletagmanager.com` en
 * `script-src` y `https://*.google-analytics.com https://*.analytics.google.com https://*.googletagmanager.com` en
 * `connect-src`/`img-src`), con su prueba. El píxel de Meta tiene la misma nota (docs/META_EVENTOS.md, «Para después»).
 */
const SITIO = "https://dcasapty.com";
const PAGINA = `<html><body id="wrapwrap" data-dcasa-ga="G-ABC123XYZ4"><script src="/web/assets/1/web.assets_frontend.min.js"></script></body></html>`;

describe("Google Analytics y el borde", () => {
  it("las páginas públicas salen con una CSP que solo limita quién las puede enmarcar", async () => {
    const forward = vi.fn(async () => new Response(PAGINA, { headers: { "Content-Type": "text/html; charset=utf-8" } }));
    for (const ruta of ["/", "/shop", "/shop?search=cama", "/privacidad", "/?utm_source=facebook&gclid=abc"]) {
      const res = await handleRequest(new Request(SITIO + ruta), { forward });
      const csp = res.headers.get("Content-Security-Policy") ?? "";
      expect(csp, ruta).toBe("frame-ancestors 'self'");
      for (const directiva of ["default-src", "script-src", "connect-src", "img-src", "frame-src"]) {
        expect(csp, `${ruta}: ${directiva} dejaría fuera a Google Analytics`).not.toContain(directiva);
      }
    }
  });

  it("no toca el HTML de la página: el atributo con el ID llega tal cual al navegador", async () => {
    const forward = vi.fn(async () => new Response(PAGINA, { headers: { "Content-Type": "text/html; charset=utf-8" } }));
    const res = await handleRequest(new Request(SITIO + "/"), { forward });
    expect(await res.text()).toBe(PAGINA);
  });

  it("la política de referencia no le regala a Google la dirección completa", async () => {
    const forward = vi.fn(async () => new Response(PAGINA, { headers: { "Content-Type": "text/html" } }));
    const res = await handleRequest(new Request(SITIO + "/"), { forward });
    expect(res.headers.get("Referrer-Policy")).toBe("strict-origin-when-cross-origin");
  });

  it("no pisa la CSP que mande Odoo", async () => {
    const forward = vi.fn(async () => new Response("x", { headers: { "Content-Security-Policy": "default-src 'none'" } }));
    const res = await handleRequest(new Request(SITIO + "/web/content/1"), { forward });
    expect(res.headers.get("Content-Security-Policy")).toBe("default-src 'none'");
  });
});
