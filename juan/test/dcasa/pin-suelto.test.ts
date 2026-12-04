/**
 * Auditoría del 2026-12-03: el PIN de Socios escrito a secas («482913») viajaba a Odoo sin tapar, y las vendedoras leen ahí la
 * conversación. Ahora un código suelto se tapa cuando es la respuesta a «¿me das tu PIN?», sin tocar celulares, pedidos ni montos.
 */
import { describe, expect, it } from "vitest";
import { pideElPin, pinesEscritos, taparPines } from "../../src/dcasa/sensibles";
import { crearMundo } from "../helpers/mundo";

const PREGUNTA = "Para decirte tus puntos necesito tu PIN de socio (6 números).";

describe("el PIN de Socios escrito a secas", () => {
  it("se reconoce cuando lo último que dijo el negocio fue pedirlo", () => {
    expect(pideElPin(PREGUNTA)).toBe(true);
    expect(pideElPin("Escríbeme tu clave de Socios.")).toBe(true);
    expect(pideElPin("¿Qué medida de cama buscas?")).toBe(false);
    expect(pideElPin(null)).toBe(false);
  });

  it("se tapa solo como respuesta a esa pregunta", () => {
    const ctx = { anterior: PREGUNTA, celular: "50761234567" };
    expect(taparPines("482913", ctx)).toBe("[PIN retirado]");
    expect(taparPines("es 482913, gracias", ctx)).toBe("es [PIN retirado], gracias");
    expect(taparPines("4829", ctx)).toBe("[PIN retirado]");
    expect(pinesEscritos("es 482913", ctx)).toEqual(["482913"]);
    // Sin la pregunta antes, un número suelto no se toca (puede ser cualquier cosa).
    expect(taparPines("482913")).toBe("482913");
    expect(taparPines("482913", { anterior: "¿Qué presupuesto tienes?" })).toBe("482913");
    expect(pinesEscritos("482913")).toEqual([]);
    // Y lo de siempre sigue igual, con contexto o sin él.
    expect(taparPines("mi pin es 482913", ctx)).toBe("mi pin es [PIN retirado]");
    expect(taparPines("mi pin es 482913")).toBe("mi pin es [PIN retirado]");
  });

  it("no tapa celulares, pedidos, montos ni medidas aunque le acaben de pedir el PIN", () => {
    const ctx = { anterior: PREGUNTA, celular: "50761234567" };
    for (const texto of [
      "mi celular es 60261919",
      "llámame al 6026-1919",
      "el pedido S00123 y la factura INV/2026/00123",
      "pagué $1500 y luego 1500.50",
      "tengo 1500 dólares",
      "B/. 1200",
      "la cama de 1600 x 2000",
      "son 2000 puntos ¿no?",
      "mi número es 61234567",
      "termina en 1234567",
      "el código DC-K7M4PX",
    ]) {
      expect(taparPines(texto, ctx), texto).toBe(texto);
    }
    // Junto a un celular, el PIN sí se tapa y el celular queda.
    expect(taparPines("6026-1919 y 482913", ctx)).toBe("6026-1919 y [PIN retirado]");
  });

  it("no llega a Odoo cuando el cliente contesta solo con el número", async () => {
    const m = crearMundo();
    m.guion([{ texto: PREGUNTA }, { texto: "Gracias, lo reviso." }]);
    await m.conversar("¿cuántos puntos tengo?");
    await m.conversar("482913");
    await m.pasar(60_000);
    const enviados = m.odoo.mensajes.map((x) => x.texto).join("\n");
    expect(enviados).not.toContain("482913");
    expect(enviados).toContain("[PIN retirado]");
  });

  it("y un número suelto que no responde a esa pregunta llega tal cual", async () => {
    const m = crearMundo();
    m.guion([{ texto: "¿Qué presupuesto tienes?" }, { texto: "Perfecto." }]);
    await m.conversar("busco una sala");
    await m.conversar("1500");
    await m.pasar(60_000);
    expect(m.odoo.mensajes.map((x) => x.texto).join("\n")).toContain("1500");
  });

  it("ni vuelve al modelo en los turnos siguientes", async () => {
    const m = crearMundo();
    const g = m.guion([{ texto: PREGUNTA }, { texto: "Anotado." }, { texto: "Con gusto." }]);
    await m.conversar("¿cuántos puntos tengo?");
    await m.conversar("482913");
    await m.conversar("gracias");
    expect(g.prompts().at(-1)!).not.toContain("482913");
  });
});
