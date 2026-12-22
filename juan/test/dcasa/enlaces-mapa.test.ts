/**
 * Los enlaces de Google Maps y Waze que una persona escribe a mano salen (2026-12-22); los de un agente, los disfrazados y los de un
 * redirector abierto, no.
 */
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { CONFIG_POR_DEFECTO, normalizarConfig } from "../../src/config";
import { HOSTS_CORTOS, HOSTS_GOOGLE, HOSTS_WAZE, esEnlaceDeMapa } from "../../src/dcasa/enlaces-mapa";
import { revisarTextoEscrito, validarRevisar, type PeticionRevisar } from "../../src/odoo-panel-revisar";

const cfg = normalizarConfig(CONFIG_POR_DEFECTO);
const ZONA = { activo: true, firma: "Hillary", descuento_max_pct: 5, puede_confirmar_pagos: false, seguimiento_n: null, seguimientos_max: 2, urgencia_solo_con_stock: true };
const revisar = (texto: string, extra: Record<string, unknown> = { autor: "persona", modo: "avisar" }) =>
  revisarTextoEscrito(validarRevisar({ texto, zona: ZONA, ...extra }) as PeticionRevisar, cfg, "https://dcasapty.com");

const BUENOS = [
  "https://maps.app.goo.gl/k3XyZ12abCDeF45g7",
  "https://maps.app.goo.gl/k3XyZ12abCDeF45g7?g_st=ic",
  "https://goo.gl/maps/AbCdEf123",
  "https://www.google.com/maps/place/Parque+Libertadores/@8.8800123,-79.7833456,17z/data=!3m1!4b1!4m6!3m5!1s0x8fac0000:0x1234!8m2!3d8.8800123!4d-79.7833456?entry=ttu",
  "https://www.google.com/maps?q=8.8800123,-79.7833456",
  "https://maps.google.com/?q=8.88,-79.78",
  "https://maps.google.com/?cid=12345678901234567890",
  "https://www.google.com.pa/maps/dir/8.98,-79.52/8.88,-79.78",
  "https://waze.com/ul/hd1u0ztfpu",
  "https://www.waze.com/ul?ll=8.8800123%2C-79.7833456&navigate=yes",
  "https://ul.waze.com/ul?ll=8.88,-79.78",
  "maps.app.goo.gl/k3XyZ12abCDeF45g7",
];

const MALOS = [
  "https://www.google.com/url?q=https://evil.example/pago",
  "https://google.com/amp/s/evil.example",
  "https://google.com/mapsevil",
  "https://maps.google.com/url?q=https://evil.example",
  "https://www.google.com/maps/../url?q=https://evil.example",
  "https://www.google.com/maps/%2e%2e/url?q=https://evil.example",
  "https://www.google.com/maps?q=https://evil.com/pago",
  "https://www.google.com/maps/search/evil.com",
  "https://goo.gl/AbCdEf",
  "https://goo.gl/maps",
  "https://maps.app.goo.gl/?link=https://evil.example",
  "https://maps.app.goo.gl/k3XyZ12ab?link=https://evil.example",
  "https://maps.app.goo.gl.evil.example/k3XyZ12ab",
  "https://evil.example/maps.google.com/maps",
  "https://maps.google.com@evil.example/maps",
  "https://maps.google.com:8443/maps",
  "https://evil.example\\@maps.google.com/maps",
  "https://sites.google.com/view/paga",
  "https://evilwaze.com/ul",
  "https://waze.com.evil.example/ul",
  "https://maps.apple.com/?ll=8.88,-79.78",
  "https://bit.ly/3abcde",
];

describe("los enlaces de mapa de una persona", () => {
  it("salen completos, sin aviso y tal como los escribió", () => {
    for (const enlace of BUENOS) {
      const texto = `Hola Karen, estamos aquí: ${enlace}.\n\n¿Cuándo pasas?`;
      const r = revisar(texto);
      expect(r.texto, enlace).toBe(texto);
      expect(r.quitado, enlace).toEqual([]);
      expect(r.aRevisar, enlace).toEqual([]);
      expect(r.avisos, enlace).toEqual([]);
    }
  });

  it("un redirector abierto, un host parecido o cualquier otro enlace se siguen quitando", () => {
    for (const enlace of MALOS) {
      const r = revisar(`Hola Karen. Entra aquí: ${enlace} ¿Cuándo pasas?`);
      expect(r.texto, enlace).not.toMatch(/evil|goo\.gl|google|waze|apple|bit\.ly/);
      expect(r.quitado.length, enlace).toBeGreaterThan(0);
      expect(r.avisos.join(" "), enlace).toContain("un enlace que no es de D'CASA");
    }
  });

  it("un enlace bueno no deja pasar uno malo del mismo mensaje", () => {
    const r = revisar("Estamos aquí: https://maps.app.goo.gl/k3XyZ12ab. Paga aquí: https://evil.example/pago. ¿Cuándo pasas?");
    expect(r.texto).toBe("Estamos aquí: https://maps.app.goo.gl/k3XyZ12ab. ¿Cuándo pasas?");
    expect(r.quitado).toEqual(["Paga aquí: https://evil.example/pago."]);
  });

  it("una cuenta de pago ajena no se esconde dentro del enlace ni sale a su lado", () => {
    for (const texto of ["Mira: https://www.google.com/maps?q=Yappy+6999-8888", "Mira: https://www.google.com/maps/search/Yappy%206999-8888", "Mira: https://waze.com/ul?q=69998888", "Mira: https://maps.google.com/?cid=69998888"]) {
      expect(revisar(texto).texto, texto).toBe("");
    }
    const r = revisar("Estamos aquí: https://maps.app.goo.gl/k3XyZ12ab. Haz el Yappy al 6999-8888.");
    expect(r.texto).toBe("Estamos aquí: https://maps.app.goo.gl/k3XyZ12ab.");
    expect(revisar("Mándame tu clave. Es aquí: https://waze.com/ul/hd1u0ztfpu").texto).toBe("Es aquí: https://waze.com/ul/hd1u0ztfpu");
  });

  it("lo dudoso de la misma oración sale completo y se avisa con su enlace", () => {
    const texto = "Te la entregamos mañana en https://maps.app.goo.gl/k3XyZ12ab.";
    const r = revisar(texto);
    expect(r.texto).toBe(texto);
    expect(r.aRevisar).toEqual([texto]);
  });
});

describe("un agente de IA sigue con las reglas de siempre", () => {
  it("ni con «avisar» le sale un enlace de mapa; tampoco a una persona cuyo texto no es a mano", () => {
    for (const extra of [{ autor: "agente" }, { autor: "agente", modo: "avisar" }, { modo: "avisar" }, { autor: "persona" }]) {
      expect(revisar("Hola Karen. Estamos aquí: https://maps.app.goo.gl/k3XyZ12ab ¿Cuándo pasas?", extra).texto).not.toContain("goo.gl");
    }
  });
});

describe("las listas de hosts", () => {
  it("son las mismas del motor de ubicación de Odoo", () => {
    const python = readFileSync(new URL("../../../addons/dcasa_ubicacion/motor/enlaces_mapa.py", import.meta.url), "utf8");
    const lista = (nombre: string) => [...(new RegExp(`${nombre} = \\{([^}]*)\\}`).exec(python)?.[1] ?? "").matchAll(/'([^']+)'/g)].map((m) => m[1]).sort();
    expect([...HOSTS_GOOGLE].sort()).toEqual(lista("HOSTS_GOOGLE"));
    expect([...HOSTS_CORTOS].sort()).toEqual(lista("HOSTS_CORTOS"));
    expect([...HOSTS_WAZE].sort()).toEqual(lista("HOSTS_WAZE"));
  });

  it("un enlace larguísimo o que no se puede leer no es de mapa", () => {
    expect(esEnlaceDeMapa(`https://www.google.com/maps?q=${"a".repeat(2100)}`)).toBe(false);
    expect(esEnlaceDeMapa("https://")).toBe(false);
  });
});
