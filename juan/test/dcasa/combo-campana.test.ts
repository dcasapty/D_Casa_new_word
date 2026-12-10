/**
 * Combo de campaña (cama + colchón a un precio de combo). Odoo agrega a la ficha de la cama (ver_producto / buscar_productos) la llave
 * `combo_de_campana`, con su nombre, los colchones que entran, `precio_texto` («+ ITBMS») y `precio_con_itbms_texto` (el total ya con el
 * impuesto); `cotizar` con la cama y uno de esos colchones arma el par al precio del combo. Juan lo ofrece solo con esa llave, nunca
 * calcula el precio y nunca dice hasta cuándo dura la campaña.
 */
import { describe, expect, it } from "vitest";
import { promptEstable } from "../../src/dcasa/prompt";
import { analizar, asegurarItbms } from "../../src/dcasa/salvaguardas";
import { normalizarConfig } from "../../src/config";
import { procesarResultado, RegistroDelTurno } from "../../src/motor/herramientas";
import { crearMundo } from "../helpers/mundo";

const COMBO = {
  nombre: "Combo de Oferta de Reyes Magos",
  colchones: [
    { nombre: "Colchón Ortopédico Queen", codigo: "COL-Q-010", producto_id: 310, disponibilidad: "disponible" },
    { nombre: "Colchón Pillow Top Queen", codigo: "COL-Q-011", producto_id: 311, disponibilidad: "pocas" },
  ],
  precio_texto: "$159.99 + ITBMS",
  precio_con_itbms_texto: "$171.19",
  nota: "Precio de la cama con uno de estos colchones.",
};
const FICHA = { producto: { codigo: "CAMA-Q-001", nombre: "Cama Queen Milán", precio: 499, mas_itbms: true, disponibilidad: "disponible", combo_de_campana: COMBO } };

describe("la regla del combo de campaña está en el prompt", () => {
  const como = promptEstable(normalizarConfig({})).split("<como_trabajas>")[1]!.split("</como_trabajas>")[0]!;
  const regla = como.split("\n").find((l) => l.startsWith("- Combo de campaña:")) ?? "";

  it("existe, en cómo trabajas", () => {
    expect(regla).not.toBe("");
  });

  it("se ofrece cuando piden cama con colchón y la ficha trae combo_de_campana, con nombre y los dos precios tal cual", () => {
    expect(regla).toMatch(/cama con colchón \(o por el precio con colchón\)/);
    expect(regla).toMatch(/trae combo_de_campana, ofrécele ese combo por su nombre/);
    expect(regla).toMatch(/precio_texto \(que es \+ ITBMS\) y precio_con_itbms_texto \(el total ya con ITBMS\)/);
  });

  it("si lo acepta, la cama con UNO de los colchones de la lista; otro colchón, cada pieza a su precio", () => {
    expect(regla).toMatch(/cotiza la cama con UNO de los colchones de su lista \(colchones\), nunca con otro/);
    expect(regla).toMatch(/si el cliente pide un colchón distinto, cada pieza va a su propio precio, sin combo/);
  });

  it("todos agotados: se dice con honestidad y pasa a una vendedora", () => {
    expect(regla).toMatch(/Si todos los colchones de la lista están «agotado», díselo con honestidad y pasa la conversación a una vendedora/);
  });

  it("nunca inventa ni calcula el precio del combo, y sin la llave no hay combo", () => {
    expect(regla).toMatch(/El precio del combo sale SOLO de combo_de_campana: sin esa llave no hay precio de combo, y nunca lo calculas ni lo inventas/);
  });

  it("nunca dice hasta qué fecha dura la campaña", () => {
    expect(regla).toMatch(/Nunca digas hasta qué fecha dura la campaña \(esa fecha es interna\)/);
  });

  it("el prompt no trae ninguna cifra del combo (las cifras solo salen de la herramienta)", () => {
    expect(regla).not.toMatch(/\$|\d/);
  });
});

describe("las cifras del combo pasan la guardia sin un «+ ITBMS» de más", () => {
  it("precio_con_itbms_texto respalda la cifra pero no es un precio «+ ITBMS»", () => {
    const reg = new RegistroDelTurno();
    procesarResultado(FICHA, reg, undefined);
    expect([...reg.preciosProducto]).toEqual(expect.arrayContaining([499, 159.99]));
    expect(reg.preciosProducto.has(171.19)).toBe(false);
    expect(reg.cifras.has(171.19)).toBe(true);
  });

  it("«$171.19 con ITBMS» no recibe otro «+ ITBMS», aunque la cifra fuera un precio de producto", () => {
    expect(asegurarItbms("Te queda en $171.19 con ITBMS.", new Set([171.19]))).toBe("Te queda en $171.19 con ITBMS.");
    expect(asegurarItbms("Te queda en $171.19 (ITBMS incluido).", new Set([171.19]))).toBe("Te queda en $171.19 (ITBMS incluido).");
    expect(asegurarItbms("Te queda en $171.19.", new Set([171.19]))).toBe("Te queda en $171.19 + ITBMS.");
  });

  it("la oferta del combo sale tal cual", () => {
    const reg = new RegistroDelTurno();
    procesarResultado(FICHA, reg, undefined);
    const texto = "Con colchón tenemos el Combo de Oferta de Reyes Magos: la cama con el Colchón Ortopédico Queen o el Pillow Top Queen a $159.99 + ITBMS ($171.19 con ITBMS).";
    const a = analizar(texto, { preciosProducto: reg.preciosProducto, cifrasConocidas: reg.cifras });
    expect(a.graves).toEqual([]);
    expect(a.limpio).toBe(texto);
  });

  it("de punta a punta: la ficha trae el combo y la respuesta sale con sus dos precios", async () => {
    const m = crearMundo();
    m.odoo.manejadores.ver_producto = () => FICHA;
    m.guion([
      { llamadas: [{ nombre: "ver_producto", args: { codigo: "CAMA-Q-001" } }] },
      { texto: "La Cama Queen Milán con colchón la tienes en el Combo de Oferta de Reyes Magos: $159.99 + ITBMS ($171.19 con ITBMS). ¿Cuál colchón te gusta?" },
    ]);
    await m.conversar("cuánto la cama queen milán con colchón?");
    expect(m.canal.textos.at(-1)).toBe("La Cama Queen Milán con colchón la tienes en el Combo de Oferta de Reyes Magos: $159.99 + ITBMS ($171.19 con ITBMS). ¿Cuál colchón te gusta?");
  });
});
