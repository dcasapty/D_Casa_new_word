// Incidente 2026-12-15: un `.slice()` partía un emoji y Meta rechazaba la petición entera («unexpected end of hex escape»).
import { describe, expect, it } from "vitest";
import { consultasComoTexto, cortarSinPartir, mensajesSinMediosEmojis, sinMediosEmojis } from "../../src/motor/modelo";

const sinSueltos = (t: string) => !/[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/.test(t);

describe("emojis partidos", () => {
  it("cortar no deja media emoji", () => {
    const t = "ab😀cd";
    expect(t.slice(0, 3)).not.toSatisfy(sinSueltos);
    expect(cortarSinPartir(t, 3)).toBe("ab");
    expect(cortarSinPartir(t, 4)).toBe("ab😀");
    expect(cortarSinPartir(t, 99)).toBe(t);
  });

  it("quita mitades sueltas y deja los emojis enteros", () => {
    expect(sinMediosEmojis("hola \uD83D y \uDE00 😀")).toBe("hola  y  😀");
  });

  it("lo consultado que pasa como texto nunca lleva medio emoji", () => {
    const largo = "🛏️".repeat(2000);
    const texto = consultasComoTexto([{ herramienta: "buscar_productos", resultado: { nombre: largo } }]);
    expect(texto).toSatisfy(sinSueltos);
    expect(JSON.stringify(texto)).not.toMatch(/\\ud8[0-9a-f]{2}"/i);
  });

  it("limpia los textos de los mensajes y no toca lo demás", () => {
    const m = mensajesSinMediosEmojis([
      { role: "user", content: "x\uD83D" },
      { role: "assistant", content: [{ type: "text", text: "y\uD83D" }, { type: "tool-call", toolCallId: "1", toolName: "t", input: { a: "\uD83D" } }] },
    ]);
    expect(m[0].content).toBe("x");
    const partes = m[1].content as Array<{ type: string; text?: string }>;
    expect(partes[0].text).toBe("y");
    expect(partes[1].type).toBe("tool-call");
  });
});
