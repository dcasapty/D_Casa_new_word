import { describe, expect, it } from "vitest";
import { limpiarVariable, MAX_LARGO_VARIABLE, textoVisible } from "../../src/canales/plantillas";
import { cortarSinPartirEmoji } from "../../src/canales/tipos";

const sinMitades = (s: string) => !/[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/.test(s);

describe("ningún corte hacia WhatsApp parte un emoji (2026-12-17)", () => {
  it("cortarSinPartirEmoji no deja medio emoji", () => {
    const texto = "a".repeat(9) + "😀" + "b";
    expect(cortarSinPartirEmoji(texto, 10)).toBe("a".repeat(9));
    expect(cortarSinPartirEmoji(texto, 11)).toBe("a".repeat(9) + "😀");
    expect(cortarSinPartirEmoji("corto", 10)).toBe("corto");
  });
  it("la variable de una plantilla tampoco", () => {
    const v = "x".repeat(MAX_LARGO_VARIABLE - 1) + "😀😀";
    const limpia = limpiarVariable(v);
    expect(sinMitades(limpia)).toBe(true);
    expect(limpia.length).toBeLessThanOrEqual(MAX_LARGO_VARIABLE);
  });
  it("el texto visible tampoco", () => {
    const t = textoVisible("y".repeat(1023) + "😀");
    expect(sinMitades(t)).toBe(true);
  });
});
