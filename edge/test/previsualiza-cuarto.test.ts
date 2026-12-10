/**
 * «Previsualiza tu cuarto» en el borde (addons/dcasa_cuarto): la foto llega por POST (JSON), el borde frena las ráfagas
 * por IP (los topes de verdad los pone Odoo) y NUNCA guarda ni la página ni las imágenes (llevan una clave secreta).
 */
import { describe, expect, it, vi } from "vitest";

import { cubetaDe, filtrarAutomatizados, LIMITES, LimitadorMemoria, RUTAS_CUARTO } from "../src/bots";
import { esRepetible, rutaEstatica, route } from "../src/routing";

const SITIO = "https://dcasapty.com";

function pedir(ruta: string, ip: string): Request {
  return new Request(SITIO + ruta, {
    method: "POST",
    headers: { "CF-Connecting-IP": ip, "Content-Type": "multipart/form-data; boundary=x" },
    body: '--x\r\nContent-Disposition: form-data; name="producto"\r\n\r\n1\r\n--x--\r\n',
  });
}

describe("Previsualiza tu cuarto en el borde", () => {
  it("los dos POST tienen su cubeta; mirar la página y las imágenes no cuenta", () => {
    for (const ruta of RUTAS_CUARTO) {
      expect(cubetaDe("POST", ruta)).toBe("cuarto");
      expect(cubetaDe("POST", "/es" + ruta)).toBe("cuarto");
    }
    expect(cubetaDe("GET", "/previsualiza-tu-cuarto")).toBeNull();
    expect(cubetaDe("GET", "/previsualiza-tu-cuarto/imagen/abc/despues")).toBeNull();
    expect(cubetaDe("POST", "/previsualiza-tu-cuarto/generares")).toBeNull();
    expect(LIMITES.cuarto).toBeGreaterThan(0);
    expect(LIMITES.cuarto).toBeLessThanOrEqual(10);
  });

  it("al pasarse, responde 429 en JSON (la página lo lee) y sin guardarse", async () => {
    const limitador = new LimitadorMemoria(2);
    const respuestas: Response[] = [];
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    for (let i = 0; i < 3; i++) {
      const req = pedir(RUTAS_CUARTO[0], "200.7.7.7");
      respuestas.push((await filtrarAutomatizados(req, new URL(req.url), { cuarto: limitador })) ?? new Response("a Odoo"));
    }
    warn.mockRestore();
    expect(respuestas.slice(0, 2).map((r) => r.status)).toEqual([200, 200]);
    const corte = respuestas[2];
    expect(corte.status).toBe(429);
    expect(corte.headers.get("Content-Type")).toContain("application/json");
    expect(corte.headers.get("Cache-Control")).toBe("no-store");
    expect(corte.headers.get("Retry-After")).toBeTruthy();
    const cuerpo = (await corte.json()) as { estado: string; mensaje: string };
    expect(cuerpo.estado).toBe("limite");
    expect(cuerpo.mensaje.length).toBeGreaterThan(10);
    const otra = pedir(RUTAS_CUARTO[0], "200.7.7.8");
    expect(await filtrarAutomatizados(otra, new URL(otra.url), { cuarto: limitador })).toBeNull();
  });

  it("nada de esto se guarda en la caché y los POST nunca se repiten (cada uno gasta)", () => {
    for (const ruta of ["/previsualiza-tu-cuarto", "/previsualiza-tu-cuarto/imagen/clave/despues", "/previsualiza-tu-cuarto/resultado/clave"]) {
      expect(rutaEstatica(new URL(SITIO + ruta), "GET")).toBeNull();
      expect(route(new URL(SITIO + ruta), "GET")).toEqual({ kind: "origin", cacheable: false });
    }
    for (const ruta of RUTAS_CUARTO) expect(esRepetible("POST", ruta)).toBe(false);
  });
});
