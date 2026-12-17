// Tuteo panameño (2026-12-14): desde el 13 de diciembre se colaban «¿Querés?» y «¿te late?». La regla va en las instrucciones del
// sistema y una guardia liviana corrige esas formas en el texto final, sin tocar nada más.
import { describe, expect, it } from "vitest";
import { CONFIG_POR_DEFECTO, normalizarConfig } from "../../src/config";
import { revisarTextoEscrito, type PeticionRevisar } from "../../src/odoo-panel-revisar";
import { promptEstable, promptSeguimiento } from "../../src/dcasa/prompt";
import { promptEstableZona } from "../../src/dcasa/prompt-zona";
import { analizar, type ContextoRevision } from "../../src/dcasa/salvaguardas";
import { corregirVoseo, REGLA_TUTEO } from "../../src/dcasa/voseo";
import { promptTienda } from "../../src/tienda/prompt";

const ctx = (): ContextoRevision => ({ preciosProducto: new Set(), cifrasConocidas: new Set() });

describe("la guardia del voseo", () => {
  it("cambia querés, tenés, podés y sabés por la forma tuteada, con su mayúscula", () => {
    expect(corregirVoseo("¿Querés que te la cotice? Si tenés dudas, podés escribirme. ¿Sabés la medida?")).toBe(
      "¿Quieres que te la cotice? Si tienes dudas, puedes escribirme. ¿Sabes la medida?",
    );
    expect(corregirVoseo("QUERÉS")).toBe("QUIERES");
  });

  it("«¿te late?» → «¿te parece?» y «órale» → «dale»", () => {
    expect(corregirVoseo("Te la aparto para el sábado, ¿te late?")).toBe("Te la aparto para el sábado, ¿te parece?");
    expect(corregirVoseo("¿Te late la gris?")).toBe("¿Te parece la gris?");
    expect(corregirVoseo("Órale, te la busco.")).toBe("Dale, te la busco.");
  });

  it("no toca nada más: el tuteo, palabras que contienen esas letras y el resto del texto quedan igual", () => {
    for (const t of ["¿Quieres que te la cotice? Si tienes dudas, puedes escribirme.", "La cama queda en $300.00 + ITBMS.", "El chocolate late fuerte", "Ese corazón te lateó"]) {
      expect(corregirVoseo(t)).toBe(t);
    }
  });

  it("una tilde escrita aparte (NFD) también se corrige", () => {
    expect(corregirVoseo("¿Querés verla?")).toBe("¿Quieres verla?");
  });

  it("va en la guardia de salida de todo texto final (analizar)", () => {
    expect(analizar("Claro, ¿querés que te pase las medidas? ¿Te late?", ctx()).limpio).toBe("Claro, ¿quieres que te pase las medidas? ¿Te parece?");
  });
});

describe("la regla en las instrucciones del sistema", () => {
  it("dice tutear como en Panamá, sin voseo ni mexicanismos", () => {
    expect(REGLA_TUTEO).toBe(
      "Tutea como en Panamá: tú, puedes, quieres. Nunca voseo (vos, querés, tenés, podés) ni mexicanismos (te late, padre, órale, güey).",
    );
  });

  it("está en el prompt de Juan, en el modo Zona, en la tienda y en el seguimiento", () => {
    const cfg = normalizarConfig({});
    expect(promptEstable(cfg)).toContain(REGLA_TUTEO);
    expect(promptEstableZona(cfg)).toContain(REGLA_TUTEO);
    expect(promptTienda(cfg)).toContain(REGLA_TUTEO);
    expect(promptSeguimiento(cfg, { numero: 1, interes: "camas", nombreCliente: "Ana", ahora: Date.UTC(2026, 11, 14, 15) } as Parameters<typeof promptSeguimiento>[1])).toContain(REGLA_TUTEO);
  });
});

describe("la revisión del panel (lo que escribe una persona o un agente)", () => {
  it("corrige el voseo y lo dice en los avisos", () => {
    const base: PeticionRevisar = { texto: "", canal: null, preciosOk: [], preciosProducto: [], existenciasOk: [], datosOk: [], disponibilidadOk: [], apartadoOk: false, gratisOk: false, autor: "agente", zona: null };
    const r = revisarTextoEscrito({ ...base, texto: "Hola, ¿querés que te mande las medidas?" }, CONFIG_POR_DEFECTO);
    expect(r.texto).toBe("Hola, ¿quieres que te mande las medidas?");
    expect(r.avisos.some((a) => a.includes("voseo"))).toBe(true);
    expect(revisarTextoEscrito({ ...base, texto: "Hola, ¿quieres verla?" }, CONFIG_POR_DEFECTO).avisos.some((a) => a.includes("voseo"))).toBe(false);
  });
});
