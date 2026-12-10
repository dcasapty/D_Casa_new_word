/**
 * Auditoría del 2026-12-03: el PIN de Socios escrito a secas («482913») viajaba a Odoo sin tapar, y las vendedoras leen ahí la
 * conversación. Ahora un código suelto se tapa cuando es la respuesta a «¿me das tu PIN?», sin tocar celulares, pedidos ni montos.
 */
import { describe, expect, it } from "vitest";
import { patronDePin, pideElPin, pinesEscritos, taparPines } from "../../src/dcasa/sensibles";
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

/**
 * Revisión 2026-12-04: «mi pin es 482 915», «482-915» y «mi pin de socio de dcasa es 482913» viajaban a Odoo en claro, y «4829 13»
 * se tapaba a medias (quedaba «13»). Las vendedoras leen ese historial.
 */
describe("el PIN escrito con espacios, guiones o puntos, o con la palabra «pin» lejos del número", () => {
  const ctx = { anterior: PREGUNTA, celular: "50761234567" };

  it("con su palabra: se tapa entero, con cualquier separador", () => {
    for (const [texto, esperado] of [
      ["mi pin es 482 915", "mi pin es [PIN retirado]"],
      ["mi pin es 482-915", "mi pin es [PIN retirado]"],
      ["mi pin es 482.915", "mi pin es [PIN retirado]"],
      ["mi pin es 48 29 15, gracias", "mi pin es [PIN retirado], gracias"],
      ["mi pin es 4 8 2 9 1 5", "mi pin es [PIN retirado]"],
      ["clave: 4829 13", "clave: [PIN retirado]"],
      ["mi pin de socio de dcasa es 482913", "mi pin de socio de dcasa es [PIN retirado]"],
      ["mi PIN de socio de DCASA es 482 913 por favor", "mi PIN de socio de DCASA es [PIN retirado] por favor"],
    ] as const) {
      expect(taparPines(texto), texto).toBe(esperado);
      expect(taparPines(texto, ctx), texto).toBe(esperado);
    }
    expect(pinesEscritos("mi pin es 482 915")).toEqual(["482 915"]);
    expect(pinesEscritos("mi pin de socio de dcasa es 482913")).toEqual(["482913"]);
  });

  it("como respuesta a «¿me das tu PIN?»: espacio o guion, y «4829 13» ya no se tapa a medias", () => {
    expect(taparPines("482 915", ctx)).toBe("[PIN retirado]");
    expect(taparPines("482-915", ctx)).toBe("[PIN retirado]");
    expect(taparPines("48 29 15", ctx)).toBe("[PIN retirado]");
    expect(taparPines("4829 13", ctx)).toBe("[PIN retirado]");
    expect(taparPines("es el 482 915, gracias", ctx)).toBe("es el [PIN retirado], gracias");
    expect(taparPines("482913 por favor", ctx)).toBe("[PIN retirado] por favor");
    expect(pinesEscritos("4829 13", ctx)).toEqual(["4829 13"]);
    // Sin la pregunta antes, nada.
    expect(taparPines("482 915")).toBe("482 915");
    expect(taparPines("482-915", { anterior: "¿Qué presupuesto tienes?" })).toBe("482-915");
  });

  it("sigue sin tapar celulares, pedidos, montos ni medidas (con la palabra lejos, o con espacios entre las cifras)", () => {
    for (const texto of [
      "mi celular es 6026 1919",
      "mi celular es 6026-1919",
      "llámame al +507 6026 1919",
      "llámame al 507 6026 1919",
      "mi número es 6123 4567",
      "el pedido S00123 y la factura INV/2026/00123",
      "pagué $1 500 y luego 1500.50",
      "tengo 1500 2000 dólares",
      "la cama de 1600 x 2000 y la de 1400 por 1900",
      "son 2000 puntos ¿no?",
    ]) {
      expect(taparPines(texto, ctx), texto).toBe(texto);
    }
    // La palabra «pin» lejos y otra frase de por medio: el celular o el monto de la otra frase no se tapa.
    for (const texto of [
      "no me acuerdo de mi pin. Mi celular es 6026 1919",
      "no sé mi pin, pero mi celular es 6026-1919",
      "no sé mi pin, pero mi presupuesto es de 1500 dólares",
      "olvidé mi clave del correo y mi cama mide 1600 x 2000",
    ]) {
      expect(taparPines(texto), texto).toBe(texto);
    }
    // Junto a un celular con espacios, el PIN sí se tapa y el celular queda.
    expect(taparPines("6026 1919 y 482 913", ctx)).toBe("6026 1919 y [PIN retirado]");
    expect(taparPines("mi celular es 6026-1919 y mi pin es 482-913", ctx)).toBe("mi celular es 6026-1919 y mi pin es [PIN retirado]");
  });

  it("patronDePin encuentra un PIN ya conocido escrito con separadores, pero no dentro de otro número", () => {
    const patron = patronDePin("482915")!;
    expect("mi pin 482 915 y 482-915 y 48.29.15".replace(patron, "X")).toBe("mi pin X y X y X");
    expect("el 6026-1919 y 4829151 y $482 915 y 482915.50 y S482915".replace(patron, "X")).toBe("el 6026-1919 y 4829151 y $482 915 y 482915.50 y S482915");
    expect(patronDePin("12")).toBeNull();
  });

  it("no llega a Odoo ni queda en el historial del modelo: «mi pin es 482 915» y «482-915»", async () => {
    const m = crearMundo();
    // La última respuesta pregunta algo: un «gracias» después de una despedida ya no se contesta (y aquí hace falta ver el historial).
    const g = m.guion([{ texto: PREGUNTA }, { texto: "No me llegó bien, ¿me lo escribes otra vez? Tu PIN de socio." }, { texto: "Con gusto. ¿Te ayudo con algo más?" }]);
    await m.conversar("¿cuántos puntos tengo?");
    await m.conversar("mi pin de socio de dcasa es 482 915");
    await m.conversar("482-915");
    await m.pasar(60_000);
    const enviados = m.odoo.mensajes.map((x) => x.texto).join("\n");
    expect(enviados).not.toMatch(/482[ -]?915/);
    expect(enviados).toContain("[PIN retirado]");
    await m.conversar("gracias");
    expect(g.prompts().at(-1)!).not.toMatch(/482[ -]?915/);
  });

  it("el PIN que el modelo usó se borra del historial local aunque el cliente lo escribiera con espacios y sin que se lo pidieran", async () => {
    const m = crearMundo();
    const g = m.guion([
      { llamadas: [{ nombre: "saldo_puntos", args: { celular: "50761234567", pin: "482915" } }] },
      { texto: "Listo." },
      { texto: "Con gusto." },
    ]);
    await m.conversar("hola, creo que son 482 915 los números");
    await m.conversar("gracias");
    expect(g.prompts().at(-1)!).not.toMatch(/482[ -]?915/);
  });
});
