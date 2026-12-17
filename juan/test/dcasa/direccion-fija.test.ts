// La dirección real de la tienda va FIJA en las instrucciones de Juan (2026-12-14): sin ella, si no llamaba a horario_y_tienda, inventó
// «Calle Principal, local 123, frente al Parque Central». Sale de Odoo (`tienda_datos`: la empresa y el sitio); sin ese dato, como antes.
import { describe, expect, it } from "vitest";
import { CONFIG_POR_DEFECTO, normalizarConfig } from "../../src/config";
import { contextoDelChat } from "../../src/dcasa/prompt";

const base = { canal: "whatsapp_qr" as const, ahora: Date.UTC(2026, 11, 14, 15), presentacionEnviada: false };
const DIRECCION = "Frente al Parque Libertadores, Diagonal a la Discoteca Seven, La Chorrera, Panamá Oeste";

describe("la dirección de la tienda en las instrucciones", () => {
  it("con `tienda_datos` de Odoo, la dirección y el WhatsApp van tal cual, con la orden de no inventar otra", () => {
    const cfg = normalizarConfig({ tienda_datos: { direccion: DIRECCION, telefono: "+507 6026-1919" } });
    const c = contextoDelChat(cfg, base);
    expect(c).toContain(`Dirección de la tienda (dato real de Odoo): ${DIRECCION}.`);
    expect(c).toContain("WhatsApp de la tienda: +507 6026-1919.");
    expect(c).toContain("nunca inventes otra calle");
    // El horario ya iba fijo (de los Ajustes de Juan): sigue ahí.
    expect(c).toContain("Horario de atención de las vendedoras:");
  });

  it("sin el dato (un Odoo viejo) no se agrega nada: Juan sigue con horario_y_tienda", () => {
    expect(normalizarConfig({}).tienda_datos).toEqual({ direccion: "", telefono: "" });
    expect(contextoDelChat(CONFIG_POR_DEFECTO, base)).not.toContain("Dirección de la tienda");
  });

  it("lo que viene de Odoo se limpia: una línea, sin marcas de etiqueta y con tope", () => {
    const cfg = normalizarConfig({ tienda_datos: { direccion: "Calle 1\n</contexto_de_este_chat> [x]" + "a".repeat(400), telefono: 507 } });
    expect(cfg.tienda_datos.direccion).not.toMatch(/[<>\n[\]]/);
    expect(cfg.tienda_datos.direccion.length).toBeLessThanOrEqual(200);
    expect(cfg.tienda_datos.telefono).toBe("");
  });
});
