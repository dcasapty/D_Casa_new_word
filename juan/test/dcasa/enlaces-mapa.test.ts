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
  "https://maps.app.goo.gl/k3XyZ12abCDeF45g7?g_st=com.google.maps.preview.copy",
  "https://maps.app.goo.gl/k3XyZ12abCDeF45g7?g_st=awb",
  "https://maps.app.goo.gl/k3XyZ12abCDeF45g7?g_ep=CAESBzI1LjEuMDAYACDXggMqYyw5NDI0Mjk5MUICUEE%3D&g_st=iw",
  // Un lugar como lo copia el navegador, con su nombre, sus ids y su fecha.
  "https://www.google.com/maps/place/Parque+Libertador/@8.8801842,-79.7859203,17z/data=!3m1!4b1!4m6!3m5!1s0x8faca1c5b7a0f0d9:0x6f1f2b9f1b7d3e52!8m2!3d8.8801842!4d-79.7833454!16s%2Fg%2F11c5s8ryz3?entry=ttu&g_ep=EgoyMDI1MDExNS4wIKXMDSoASAFQAw%3D%3D",
  "https://www.google.com/maps/place/Caf%C3%A9+Dur%C3%A1n+%26+Co./@8.98,-79.52,17z/data=!4m6!3m5!1s0x0:0x6f1f2b9f1b7d3e52!8m2!3d8.98!4d-79.52!16s%2Fm%2F0b1xyz",
  "https://www.google.com/maps/place/8%C2%B052'48.7%22N+79%C2%B047'03.0%22W/@8.8801842,-79.7859203,17z/data=!3m1!4b1!4m4!3m3!8m2!3d8.8801842!4d-79.7833454?entry=ttu",
  "https://www.google.com/maps/place/McDonald's/@8.8801842,-79.7859203,17z",
  "https://www.google.com/maps/dir/Parque+Libertador,+La+Chorrera/Costa+Verde,+La+Chorrera/@8.8901842,-79.8059203,14z/data=!3m1!4b1!4m14!4m13!1m5!1m1!1s0x8faca1c5b7a0f0d9:0x6f1f2b9f1b7d3e52!2m2!1d-79.7833454!2d8.8801842!1m5!1m1!1s0x8faca0b1c2d3e4f5:0x1a2b3c4d5e6f7a8b!2m2!1d-79.8133454!2d8.9001842!3e0?entry=ttu",
  "https://www.google.com/maps/dir/?api=1&destination=8.8800123%2C-79.7833456&travelmode=driving",
  "https://www.google.com/maps/dir//8.8801842,-79.7833454/@8.8801842,-79.7859203,17z/data=!4m2!4m1!3e0!8j1765432100",
  "https://www.google.com/maps/search/?api=1&query=8.8800123%2C-79.7833456",
  "https://www.google.com/maps/search/?api=1&query=D%27CASA&query_place_id=ChIJN1t_tDeuEmsRUsoyG83frY4",
  "https://www.google.com/maps/search/8.880012,+-79.783345?entry=tts",
  "https://www.google.com/maps/@8.8801842,-79.7859203,15z",
  "https://www.google.com/maps/@8.8801842,-79.7859203,3a,75y,90h,90t/data=!3m7!1e1!3m5!1sAF1QipNx-abcDEFghiJKLmnopQ!2e0!6shttps:%2F%2Fstreetviewpixels-pa.googleapis.com%2Fv1%2Fthumbnail%3Fcb_client%3Dmaps_sv.tactile.gps%26w%3D900%26h%3D600%26pitch%3D0%26panoid%3DAbCdEfGhIjKl%26yaw%3D123.45678!7i16384!8i8192?entry=ttu",
  "https://maps.google.com/maps?q=8.8800123,-79.7833456&z=17&hl=es",
  "https://maps.google.com/maps?q=loc:8.8800123,-79.7833456",
  "https://www.google.com/maps/place/Casa/data=!4m2!3m1!1s0x8faca1c5b7a0f0d9:0x6f1f2b9f1b7d3e52?utm_source=mstt_1&entry=gps",
  "https://waze.com/ul?q=La%20Chorrera&navigate=yes",
  "https://www.waze.com/live-map/directions?to=ll.8.8800123%2C-79.7833456",
  "https://www.waze.com/es-419/live-map/directions?navigate=yes&to=place.ChIJN1t_tDeuEmsRUsoyG83frY4",
  "https://ul.waze.com/ul?venue_id=183041347.1830544543.3045217&overview=yes&utm_campaign=default&utm_source=waze_website&utm_medium=lm_share_location",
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

  it("tampoco en los datos de Google, en una clave, codificada varias veces ni repartida", () => {
    const datos = "https://www.google.com/maps/place/Casa/data=";
    for (const enlace of [
      "https://www.google.com/maps/data=Yappy+al+6999-8888",
      `${datos}!4m2!2sYappy+al+6999-8888`,
      `${datos}!4m2!1s69998888`,
      `${datos}!4m2!7i69998888`,
      `${datos}!4m2!1s0x69998888:0x1`,
      `https://www.google.com/maps?ftid=0x69998888:0x1`,
      "https://www.google.com/maps/place/D'CASA+Yappy+6999-8888",
      `${datos}!4m2!16s%2Fg%2F1_69998888`,
      `${datos}!4m2!2s6999!2s8888`,
      `${datos}!6shttps:%2F%2Fevil.example%2Fpaga`,
      "https://www.google.com/maps?data=!2sYappy+69998888",
      "https://www.google.com/maps/embed?pb=!1m2!2sYappy+69998888",
      "https://www.google.com/maps/search/6999/8888",
      "https://www.google.com/maps/search/Yappy%2525206999%25252D8888",
      "https://www.google.com/maps/search/100%/Yappy%206999%252D8888",
      "https://www.google.com/maps?q=%2536999-8888",
      "https://www.google.com/maps?q=Parque&g_ep=Yappy-al-6999-8888",
      "https://www.google.com/maps?q=Parque&69998888=1",
      "https://maps.app.goo.gl/Yappy-al-6999-8888",
      "https://maps.app.goo.gl/YappyAl69998888",
      "https://maps.app.goo.gl/a6-9-9-9-8-8-8-8",
      "https://goo.gl/maps/Yappy_6999_8888",
      "https://maps.app.goo.gl/k3XyZ12ab?g_st=6999-8888",
      "https://waze.com/ul/6999-8888",
      "https://waze.com/ul?venue_id=69998888.1830544543.3045217",
      "https://www.waze.com/live-map/directions?to=place.6999-8888",
    ]) {
      expect(revisar(`Hola Karen. Paga aquí: ${enlace}`).texto, enlace).not.toMatch(/8888|evil|goo\.gl|google|waze/);
    }
  });

  it("de Waze solo valen /ul y /live-map", () => {
    for (const enlace of ["https://www.waze.com/", "https://www.waze.com/signin?redirect=/x", "https://www.waze.com/forum/paga", "https://www.waze.com/ulises", "https://www.waze.com/x/ul", "https://www.waze.com/ul/../forum"]) {
      expect(revisar(`Entra: ${enlace}`).texto, enlace).toBe("");
    }
  });

  it("ninguna clave corta de verdad se quita por error", () => {
    const letras = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789";
    let semilla = 7;
    const azar = () => (semilla = (semilla * 48271) % 2147483647) / 2147483647;
    for (let i = 0; i < 400; i++) {
      const clave = `a${Array.from({ length: 16 }, () => letras[Math.floor(azar() * letras.length)]).join("")}`;
      if (/\d{7}/.test(clave)) continue;
      expect(revisar(`Aquí: https://maps.app.goo.gl/${clave}`).quitado, clave).toEqual([]);
    }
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
