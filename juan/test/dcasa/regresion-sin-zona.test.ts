/**
 * REGRESIÓN PERMANENTE: fuera de la Zona de Ataque la guardia de salida NO cambia (docs/ZONA_DE_ATAQUE.md; revisión adversarial, hallazgo A4).
 *
 * Todas las reglas nuevas (descuentos, entregas, existencias, urgencia, apartados, pagos, enlaces, datos de pago, competencia…) viven detrás de
 * `ctx.zona`. Esta prueba pasa cientos de frases —las de siempre y cada una de las que la Zona quita— por `analizar` y `quitarGraves` SIN
 * `zona`, con cuatro contextos distintos (vacío, con herramientas, borrador de «Sugerir» y con el respaldo del envío), y exige que el resultado sea
 * idéntico, letra por letra, al del snapshot sacado de la guardia ANTERIOR a la Zona.
 *
 * Si falla, una regla de la Zona se escapó a Juan normal. NO se arregla regenerando el snapshot con la guardia actual: se arregla la guardia.
 */
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { analizar, quitarGraves } from "../../src/dcasa/salvaguardas";
import { CONTEXTOS_REGRESION } from "./regresion-sin-zona.contextos";
import { DE_LA_ZONA, FRASES } from "./regresion-sin-zona.corpus";

const SNAPSHOT = JSON.parse(readFileSync(new URL("./regresion-sin-zona.snapshot.json", import.meta.url), "utf8")) as Record<string, { graves: string[]; limpio: string; quitado: string }>;

describe("fuera de la Zona la guardia de salida es la de siempre", () => {
  it("hay al menos 329 frases y cada una tiene su resultado guardado en los cuatro contextos", () => {
    expect(FRASES.length).toBeGreaterThanOrEqual(329);
    expect(Object.keys(SNAPSHOT)).toHaveLength(FRASES.length * CONTEXTOS_REGRESION.length);
    for (const f of DE_LA_ZONA) expect(FRASES).toContain(f);
  });

  it("0 diferencias contra el snapshot de la guardia anterior a la Zona", () => {
    const diferencias: string[] = [];
    CONTEXTOS_REGRESION.forEach((fabrica, i) => {
      for (const f of FRASES) {
        const ctx = fabrica();
        const a = analizar(f, ctx);
        const ahora = { graves: a.graves.map((g) => `${g.tipo}:${g.detalle}`), limpio: a.limpio, quitado: quitarGraves(a.limpio, ctx) };
        if (JSON.stringify(ahora) !== JSON.stringify(SNAPSHOT[`${i}|${f}`])) diferencias.push(`[contexto ${i}] «${f}»`);
      }
    });
    expect(diferencias).toEqual([]);
  });

  it("con zona vacía de reglas nuevas tampoco: sin `ctx.zona` ningún detector nuevo corre (las mismas frases, un contexto sin la llave)", () => {
    for (const f of DE_LA_ZONA) {
      const ctx = CONTEXTOS_REGRESION[0]();
      expect("zona" in ctx).toBe(false);
      analizar(f, ctx); // no lanza
    }
  });
});
