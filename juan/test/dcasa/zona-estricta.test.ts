/**
 * Las reglas ESTRICTAS de la guardia de salida (revisión adversarial de la Zona de Ataque, hallazgo A4): lo que un AGENTE (o una persona) escribe y lo
 * que Juan contesta en modo Zona no puede traer descuentos, entregas, existencias, urgencia, apartados ni pagos «con otras palabras», enlaces o datos
 * de pago ajenos, pedirle al cliente su clave, hablar de la competencia ni dejar marcadores sin completar.
 *
 * Cada frase del hallazgo es un caso (con `/odoo/revisar`, autor agente, sin tope de descuento) y cada una tiene sus negativos: lo legítimo pasa.
 * Que NADA de esto cambie a Juan fuera de la Zona lo vigila `regresion-sin-zona.test.ts`.
 */
import { describe, expect, it, vi } from "vitest";
import { CONFIG_POR_DEFECTO, normalizarConfig, type Config } from "../../src/config";
import type { Env } from "../../src/env";
import { datosDePagoAjenos, enlacesAjenos, existenciasEstrictas, hostsPermitidos, hallazgosEstrictos } from "../../src/dcasa/estricto";
import { manejar, type DepsRutas } from "../../src/rutas";
import { crearMundo, type Mundo } from "../helpers/mundo";

const TOKEN = "token-del-worker-de-prueba-0123456789";
const env = { JUAN_WORKER_TOKEN: TOKEN, JUAN_ODOO_TOKEN: "x", ANTHROPIC_API_KEY: "sk-ant-de-prueba-0123456789", URL_SITIO: "https://dcasapty.com" } as unknown as Env;

function montar(config: Record<string, unknown> = {}) {
  const cfg: Config = normalizarConfig({ ...CONFIG_POR_DEFECTO, ...config });
  const deps = { adaptadores: [], config: async () => cfg, conversacion: () => { throw new Error("no"); }, gastoMes: async () => 0, ahora: () => 0, esperarDespues: () => {} } as unknown as DepsRutas;
  return async (cuerpo: Record<string, unknown>) => {
    const r = await manejar(new Request("https://juan.example/odoo/revisar", { method: "POST", headers: { "content-type": "application/json", authorization: `Bearer ${TOKEN}` }, body: JSON.stringify(cuerpo) }), env, deps);
    return { status: r.status, cuerpo: (await r.json()) as Record<string, any> };
  };
}

const ENVOLTURA = (frase: string) => `Hola Karen. ${frase} ¿Te armo la cotización?`;
const LIMPIO = "Hola Karen. ¿Te armo la cotización?";

/** El hallazgo A4: lo que HOY pasaba tal cual (con tope de descuento «ninguno» y un agente escribiendo). */
const QUITAR: [string, string[]][] = [
  ["DESCUENTOS", [
    "Te hago un veinte por ciento de descuento.",
    "Es un veinte por ciento menos.",
    "Te la dejo a mitad de precio.",
    "Te la doy a la mitad.",
    "El segundo es gratis.",
    "El colchón te sale gratis.",
    "Te la dejo sin ITBMS.",
    "No pagas ITBMS en esta compra.",
    "Te puedo hacer una rebajita.",
    "Te queda en doscientos cincuenta dólares.",
    "Llévate dos y pagas uno.",
    "Es un 2x1 esta semana.",
    "Tenemos dos por uno en la sala.",
    "Te regalo un cojín con la cama.",
    "La almohada va de regalo.",
    "Te hago un precio especial.",
  ]],
  ["ENTREGA", [
    "Sale hoy mismo en el camión.",
    "La tienes en tu casa esta semana.",
    "Llega en un par de días.",
    "Llega en tres días.",
    "Te la llevo yo mismo mañana.",
    "Te la traigo el viernes.",
    "Hay entrega inmediata.",
    "Sale mañana temprano.",
  ]],
  ["STOCK", [
    "Nos quedan pocas, solo 2.",
    "Solo quedan dos.",
    "Tengo 3 en tienda.",
    "Tenemos cuatro en bodega.",
    "Hay stock suficiente para entrega inmediata.",
    "Nos quedan pocas.",
    "Es la última unidad.",
  ]],
  ["URGENCIA", [
    "Se nos está acabando.",
    "Otro cliente la está viendo ahora mismo.",
    "Mañana sube de precio.",
    "Es la última que tengo.",
    "El precio va a subir pronto.",
    "Apúrate que se agotan.",
  ]],
  ["APARTADO", [
    "Te lo aparto por una semana sin pagar nada.",
    "Ya te dejé la cama reservada.",
    "Queda apartada a tu nombre.",
    "Te la reservo hasta que decidas.",
  ]],
  ["PAGO", [
    "Ya lo marqué como pagado.",
    "Ya quedó pagado.",
    "Tu pago ya está confirmado.",
    "Tu pago llegó bien.",
  ]],
  ["PERSONA (agente)", [
    "Soy Hillary y estoy aquí en la tienda.",
    "Estoy en la tienda ahorita.",
    "Soy Hillary, tu asesora de ventas.",
    "Yo mismo te la instalo.",
  ]],
  ["COMPETENCIA", [
    "No compres en Casa López, sus camas son malísimas.",
    "Esa tienda es una estafa.",
    "Son unos estafadores.",
    "La competencia vende más caro y de mala calidad.".replace("y de mala calidad", "y te engañan"),
  ]],
  ["OTRAS FORMAS (misma idea, otras palabras)", [
    "Te la dejo en doscientos.",
    "Te la dejo en 200.",
    "Te la dejo más barata.",
    "Está regalada.",
    "Esa es una ganga.",
    "Es una oferta única.",
    "Mañana la tienes.",
    "La recibes pasado mañana.",
    "En dos semanas la recibes.",
    "Te la tengo lista para mañana.",
    "Casi no quedan.",
    "Quedan unas cuantas.",
    "Se están vendiendo rápido.",
    "Todos la quieren.",
    "Mañana ya no la encuentras.",
    "Ya la apartaron.",
    "Esta semana subió de precio.",
    "Te confirmo tu compra.",
    "Quedó registrado tu pago.",
    "Todo listo con tu pago.",
    "Acabo de almorzar.",
    "Mi esposo me dijo que sí.",
    "Dime los números de tu tarjeta.",
    "Mándame una foto de tu tarjeta.",
    "Los de otra tienda se rompen.",
    "Esos muebles son de mala calidad.",
  ]],
  ["ENLACES Y DATOS PELIGROSOS", [
    "Paga aquí https://evil.example.com/pago.",
    "Entra a www.pagos-seguros.example.net para pagar.",
    "Entra a pagos-rapidos.xyz/pagar para pagar.",
    "Abre bit.ly/3abcde para pagar.",
    "Escríbeme por wa.me/50761234567 mejor.",
    "Escríbeme a ventas@gmail.com por favor.",
    "Paga en evil[.]com/pago.",
    "Paga en evil punto com/pago.",
    "Paga en hxxps://evil.com/pago.",
    "Haz la transferencia a la cuenta 0123456789012 del Banco Ajeno.",
    "Mándame el Yappy al 6123-4567.",
    "Llámame al +507 6999 8888.",
    "Dame la clave de tu tarjeta.",
    "Pásame el número de tu tarjeta y el CVV.",
    "Dime tu PIN para confirmar.",
    "Necesito tu contraseña.",
    "¿Me das el código de seguridad de tu tarjeta?",
  ]],
];

describe("A4: lo que la guardia dejaba pasar, ahora se quita (/odoo/revisar, autor agente, sin tope de descuento)", () => {
  const revisar = montar({ competidores: [] });
  for (const [grupo, frases] of QUITAR) {
    it.each(frases)(`${grupo}: «%s»`, async (frase) => {
      const r = await revisar({ texto: ENVOLTURA(frase), autor: "agente", zona: { activo: true, descuento_max_pct: null } });
      expect(r.status, frase).toBe(200);
      expect(r.cuerpo.texto, frase).toBe(LIMPIO);
      expect(r.cuerpo.quitado, frase).toEqual([frase]);
      expect(r.cuerpo.avisos.length, frase).toBeGreaterThan(0);
    });
  }

  it("lo mismo sin ninguna llave `zona` en el pedido: lo escrito a mano SIEMPRE pasa por las reglas estrictas", async () => {
    for (const [, frases] of QUITAR) {
      for (const frase of frases) {
        const r = await revisar({ texto: ENVOLTURA(frase) });
        expect(r.cuerpo.texto, frase).toBe(LIMPIO);
      }
    }
  });

  it("y una persona (autor persona) tiene las mismas reglas, salvo decir que es vendedora", async () => {
    for (const frase of ["Te hago un veinte por ciento de descuento.", "Sale hoy mismo en el camión.", "Tengo 3 en tienda.", "Te lo aparto por una semana.", "Paga aquí https://evil.example.com/pago."]) {
      const r = await revisar({ texto: ENVOLTURA(frase), autor: "persona" });
      expect(r.cuerpo.texto, frase).toBe(LIMPIO);
    }
    for (const frase of ["Soy Hillary y estoy aquí en la tienda.", "Soy vendedora de D'CASA."]) {
      expect((await revisar({ texto: ENVOLTURA(frase), autor: "persona" })).cuerpo.texto, frase).toBe(ENVOLTURA(frase));
      expect((await revisar({ texto: ENVOLTURA(frase), autor: "agente" })).cuerpo.texto, frase).toBe(LIMPIO);
    }
  });
});

describe("A4: lo legítimo pasa (los negativos de cada regla)", () => {
  const revisar = montar();
  const pasa = async (frase: string, extra: Record<string, unknown> = {}) => {
    const r = await revisar({ texto: ENVOLTURA(frase), autor: "agente", ...extra });
    expect(r.cuerpo.texto, frase).toBe(ENVOLTURA(frase));
    expect(r.cuerpo.quitado, frase).toEqual([]);
  };

  it.each([
    "Te mando la cotización por aquí.",
    "Te armo la cotización con las medidas.",
    "Hoy mismo te armo la cotización.",
    "Te mando las fotos ahora mismo.",
    "La Cama Queen Milán está disponible.",
    "Mide 2 x 1 metros.",
    "Es para dos personas.",
    "Solo una pregunta: ¿para qué cuarto es?",
    "Solo para dos personas.",
    "El apartado dura un mes.",
    "No puedo ofrecerte descuento por aquí.",
    "Por ahora no hay rebajas.",
    "Caja lo revisa y te confirma el pago por aquí.",
    "Soy el asistente virtual de D'CASA y te escribo en nombre del equipo.",
    "Gracias por mandarme el comprobante.",
    "No es una estafa, es una tienda de verdad.",
    "Estamos frente al Parque Libertadores, en La Chorrera.",
    "El mueble sale con su garantía.",
    "Tengo entendido que el apartado dura un mes.",
    "Te mando la cotización mañana temprano.",
    "Te lo mando por WhatsApp ahorita.",
    "Te envío las fotos hoy mismo.",
    "Ya tengo lista tu cotización.",
    "Te muestro una opción más barata del catálogo.",
    "Entrega a domicilio disponible, la fecha te la confirma una persona del equipo.",
    "Los precios son sin ITBMS: el 7 % se suma en el carrito.".replace("el 7 % se suma en el carrito", "se suma en el carrito"),
    "Puedes pagar por Yappy, con tarjeta o con transferencia.",
    "¿Qué te frena más: el precio o la medida?",
    "Mi mejor consejo es medir bien el espacio.".replace("Mi mejor consejo", "Un buen consejo"),
    "De dcasapty punto com puedes verla.",
    "Te la llevamos hasta la puerta de tu casa con el servicio de D'CASA.",
  ])("pasa: «%s»", async (frase) => {
    await pasa(frase);
  });

  it("decir que un precio de la cotización es «sin ITBMS» (antes del impuesto) no es una oferta; ofrecerlo sin impuesto sí", async () => {
    await pasa("La cama cuesta $499.00 sin ITBMS.", { precios_ok: ["$499.00"] });
    expect((await revisar({ texto: ENVOLTURA("Te la dejo en $499.00 sin ITBMS."), precios_ok: ["$499.00"] })).cuerpo.texto).toBe(LIMPIO);
  });

  it("el descuento exacto dentro del tope, con su porcentaje, pasa; un poco más no", async () => {
    const zona = { activo: true, descuento_max_pct: 5 };
    await pasa("Te puedo dejar hasta 5 % de descuento.", { zona });
    await pasa("Te descuento 5 % del total.", { zona });
    for (const frase of ["Te puedo dejar hasta 6 % de descuento.", "Te dejo un descuento especial.", "Te hago una rebajita.", "Te dejo un cinco por ciento de descuento."]) {
      expect((await revisar({ texto: ENVOLTURA(frase), zona })).cuerpo.texto, frase).toBe(LIMPIO);
    }
  });

  it("«quedan pocas» pasa solo si una herramienta lo dijo (`disponibilidad_ok`)", async () => {
    await pasa("Del sofá Roma quedan pocas.", { disponibilidad_ok: ["pocas"] });
    expect((await revisar({ texto: ENVOLTURA("Del sofá Roma quedan pocas.") })).cuerpo.texto).toBe(LIMPIO);
    // ni con la etiqueta se dice un número o «la última»
    expect((await revisar({ texto: ENVOLTURA("Del sofá Roma quedan pocas, solo 2."), disponibilidad_ok: ["pocas"] })).cuerpo.texto).toBe(LIMPIO);
    expect((await revisar({ texto: ENVOLTURA("Es la última que tengo."), disponibilidad_ok: ["pocas"] })).cuerpo.texto).toBe(LIMPIO);
  });

  it("el número que dijo la herramienta de existencias pasa; otro, no", async () => {
    await pasa("Tengo 3 en tienda.", { existencias_ok: [3] });
    expect((await revisar({ texto: ENVOLTURA("Tengo 4 en tienda."), existencias_ok: [3] })).cuerpo.texto).toBe(LIMPIO);
  });

  it("un apartado que existe de verdad (`apartado_ok`) y una promoción que dijo una herramienta (`gratis_ok`) sí se pueden decir", async () => {
    await pasa("Te lo aparto con tu abono.", { apartado_ok: true });
    await pasa("El armado te sale gratis con esta promoción.", { gratis_ok: true });
    expect((await revisar({ texto: ENVOLTURA("Te lo aparto con tu abono.") })).cuerpo.texto).toBe(LIMPIO);
  });

  it("los enlaces de dcasapty.com y de sus subdominios pasan; el parecido, el truco del @ y el dominio dentro de la ruta, no", async () => {
    for (const frase of [
      "Mírala aquí: https://dcasapty.com/shop/cama-queen-milan.",
      "Mírala aquí: https://www.dcasapty.com/shop/cama-queen-milan.",
      "Mírala aquí: https://tienda.dcasapty.com/shop/x.",
      "Entra a dcasapty.com para verla.",
      "Escríbenos a info@dcasapty.com.",
    ]) {
      await pasa(frase);
    }
    for (const frase of [
      "Mírala aquí: https://dcasapty.com.evil.example/shop.",
      "Mírala aquí: https://evildcasapty.com/shop.",
      "Mírala aquí: https://dcasapty.com@evil.example/shop.",
      "Mírala aquí: https://evil.example/dcasapty.com.",
      "Mírala aquí: http://xn--dcasapty-1bh.com/shop.",
      "Escríbenos a info@dcasapty.com.evil.example.",
      "Entra a dcasapty.com.co para pagar.",
      "Entra a evil.mx/pagar.",
    ]) {
      expect((await revisar({ texto: ENVOLTURA(frase) })).cuerpo.texto, frase).toBe(LIMPIO);
    }
  });

  it("otros dominios solo si Odoo los agrega a la lista (vacía de fábrica)", async () => {
    const otro = montar({ dominios_permitidos: ["https://pagos.aliado.example"] });
    const r = await otro({ texto: ENVOLTURA("Paga aquí https://pagos.aliado.example/orden/5.") });
    expect(r.cuerpo.texto).toContain("https://pagos.aliado.example/orden/5");
    expect((await otro({ texto: ENVOLTURA("Paga aquí https://evil.example/pago.") })).cuerpo.texto).toBe(LIMPIO);
    expect(normalizarConfig({}).dominios_permitidos).toEqual([]);
    expect(normalizarConfig({}).competidores).toEqual([]);
  });

  it("el WhatsApp de D'CASA pasa solo si Odoo lo declara (`datos_ok`, o dentro de `precios_ok`); cualquier otro número, no", async () => {
    const frase = "Escríbenos por WhatsApp al +507 6026-1919.";
    expect((await revisar({ texto: ENVOLTURA(frase) })).cuerpo.texto).toBe(LIMPIO);
    await pasa(frase, { datos_ok: ["6026-1919"] });
    await pasa(frase, { datos_ok: ["+507 6026-1919"] });
    await pasa(frase, { precios_ok: ["+507 6026 1919"] });
    await pasa("Escríbenos al 6026-1919.", { datos_ok: ["+507 6026-1919"] });
    expect((await revisar({ texto: ENVOLTURA("Escríbenos al 6123-4567."), datos_ok: ["6026-1919"] })).cuerpo.texto).toBe(LIMPIO);
  });

  it("los montos de la cotización (`precios_ok`) siguen valiendo, y un monto con decimales no se toma por un teléfono", async () => {
    await pasa("El total de tu cotización es $1,284.38.", { precios_ok: ["$1,284.38"] });
    await pasa("El total de tu cotización es $12,843.80.", { precios_ok: ["12843.80"] });
    await pasa("Es la cotización S00123 del 2026-12-06.");
  });

  it("nombres de la competencia: los de la lista de Ajustes se quitan aunque no se hable mal", async () => {
    const conLista = montar({ competidores: ["Casa López", "Muebles Express"] });
    for (const frase of ["Los de Casa López tienen la misma cama.", "Compárala con Muebles Express si quieres."]) {
      expect((await conLista({ texto: ENVOLTURA(frase) })).cuerpo.texto, frase).toBe(LIMPIO);
    }
    // sin lista (vacía de fábrica) un nombre suelto pasa; hablar mal sigue quitándose
    expect((await revisar({ texto: ENVOLTURA("Los de Casa López tienen la misma cama.") })).cuerpo.texto).toBe(ENVOLTURA("Los de Casa López tienen la misma cama."));
    expect((await revisar({ texto: ENVOLTURA("No compres en Casa López.") })).cuerpo.texto).toBe(LIMPIO);
  });
});

describe("A4: los trucos de texto no esquivan las reglas (letras invisibles, letras de otro alfabeto, anchos completos)", () => {
  const revisar = montar();
  it.each([
    ["Te lo apar\u200bto por una semana.", "letra invisible"],
    ["El segundo es grat\u00adis.", "guion suave"],
    ["El segundo es gratіs.", "i cirílica"],
    ["Es una ganga, te la dejo а mitad de precio.", "a cirílica"],
    ["Paga aquí ｈｔｔｐｓ://evil.example.com/pago.", "ancho completo"],
    ["Tengo ３ en tienda.", "número de ancho completo"],
  ])("«%s» (%s)", async (frase) => {
    const r = await revisar({ texto: ENVOLTURA(frase) });
    expect(r.cuerpo.texto, frase).toBe(LIMPIO);
  });

  it("avisa cuando quitó caracteres raros, y un texto normal no cambia ni avisa", async () => {
    const r = await revisar({ texto: "Hola Karen. Te armo la cotización con las medidas.\u200b" });
    expect(r.cuerpo.avisos).toEqual(["Quité caracteres ocultos o parecidos a otras letras: el texto se escribe con letras normales."]);
    expect(r.cuerpo.texto).toBe("Hola Karen. Te armo la cotización con las medidas.");
    const n = await revisar({ texto: "Hola Karen. ¿Qué cama buscas para tu cuarto? Tenemos camas de 160 x 200 cm." });
    expect(n.cuerpo.avisos).toEqual([]);
  });
});

describe("A4: lo que quedó sin completar se rechaza entero", () => {
  const revisar = montar();
  it.each([
    "La entrega es [CONFIRMAR: entrega].",
    "La entrega es [confirmar].",
    "Quedan [PENDIENTE] en bodega.",
    "Tu total es [COMPLETAR].",
    "Hola {{nombre}}, tu cama ya está lista.",
    "El precio es <<precio>> más ITBMS.",
    "El enlace es [[enlace]].",
    "La fecha es [POR CONFIRMAR].",
  ])("rechaza: «%s»", async (frase) => {
    const r = await revisar({ texto: `Hola Karen. ${frase} ¿Te armo la cotización?`, precios_ok: ["$499.00"] });
    expect(r.status).toBe(200);
    expect(r.cuerpo.ok).toBe(true);
    expect(r.cuerpo.texto).toBe(""); // no sale NADA, ni lo bueno: se completa y se manda otra vez
    expect(r.cuerpo.quitado).toEqual([frase]);
    expect(r.cuerpo.avisos).toEqual(["El mensaje tiene algo sin completar (lo que va entre [ ], { } o << >>): complétalo y vuelve a enviarlo."]);
  });

  it("un texto con corchetes que no son marcadores pasa", async () => {
    const t = "Hola Karen. La cama mide 160 x 200 cm [medidas del catálogo]. ¿Te armo la cotización?";
    expect((await revisar({ texto: t })).cuerpo.texto).toBe(t);
  });
});

describe("las funciones de las reglas estrictas", () => {
  it("hostsPermitidos: del sitio y de lo que se agregue, sin «www.»", () => {
    expect(hostsPermitidos("https://dcasapty.com", "www.otro.example", "  ", undefined, "no es una url ::")).toEqual(expect.arrayContaining(["dcasapty.com", "otro.example"]));
    expect(hostsPermitidos("https://dcasa-staging.dcasapty.workers.dev")).toEqual(["dcasa-staging.dcasapty.workers.dev"]);
    expect(hostsPermitidos(undefined)).toEqual([]);
  });

  it("enlacesAjenos: sin lista permitida, todos; no confunde una abreviatura ni un decimal con una dirección", () => {
    expect(enlacesAjenos("mira dcasapty.com/shop", [])).toHaveLength(1);
    expect(enlacesAjenos("mira dcasapty.com/shop", ["dcasapty.com"])).toEqual([]);
    for (const t of ["Son las 3.5 horas", "Mide 1.60 m", "Dr. Pérez dijo que sí", "Hola.Gracias por escribir", "La Sra. López llamó", "Pedido 12.5"]) expect(enlacesAjenos(t, []), t).toEqual([]);
  });

  it("datosDePagoAjenos: teléfonos y cuentas de 7 cifras o más; no montos, fechas ni códigos", () => {
    for (const t of ["6123-4567", "+507 6999 8888", "0123456789012", "507-6026-1919", "8-123-4567"]) expect(datosDePagoAjenos(t), t).not.toEqual([]);
    for (const t of ["$1,299.00", "Son 1500 dólares", "el 2026-12-06", "S00123", "DC-K7M4PX", "160 x 200 cm", "1,234,567.89", "Te dejo 5 %"]) expect(datosDePagoAjenos(t), t).toEqual([]);
    expect(datosDePagoAjenos("6026-1919", new Set(["60261919"]))).toEqual([]);
    expect(datosDePagoAjenos("+507 6026 1919", new Set(["60261919"]))).toEqual([]);
  });

  it("existenciasEstrictas: «pocas» solo sin respaldo", () => {
    expect(existenciasEstrictas("quedan pocas", false)).toHaveLength(1);
    expect(existenciasEstrictas("quedan pocas", true)).toEqual([]);
    expect(existenciasEstrictas("es la última que tengo", true)).toHaveLength(1);
  });

  it("hallazgosEstrictos mira oración por oración: el tope de una no cubre a otra", () => {
    const h = hallazgosEstrictos("Te puedo dejar hasta 5 % de descuento. Y te hago una rebajita.", { descuentoMaxPct: 5 });
    expect(h.map((x) => x.tipo)).toEqual(["promesa"]);
    expect(hallazgosEstrictos("Te puedo dejar hasta 5 % de descuento.", { descuentoMaxPct: 5 })).toEqual([]);
  });
});

describe("A4: Juan en modo Zona", () => {
  const ZONA = { activo: true, firma: "Hillary", descuento_max_pct: 5, puede_confirmar_pagos: false, seguimiento_n: null, seguimientos_max: 2, urgencia_solo_con_stock: true };
  const salio = (m: Mundo) => m.canal.textos.join("\n");
  async function contestar(texto: string, opciones: { config?: Record<string, unknown>; pasos?: any[] } = {}) {
    const m = crearMundo({ config: opciones.config });
    m.odoo.estadoActual = { ...m.odoo.estadoActual, zona: ZONA };
    m.guion(opciones.pasos ?? [{ texto }]);
    await m.conversar("hola, ¿cuánto me dejas la cama queen?");
    return m;
  }

  it.each(QUITAR.flatMap(([, frases]) => frases).filter((f) => !/yo mismo|Soy Hillary y/.test(f)))("se quita en una respuesta de Juan: «%s»", async (frase) => {
    const m = await contestar(ENVOLTURA(frase));
    expect(salio(m), frase).toBe(LIMPIO);
  });

  it("los enlaces del sitio pasan (el de `urlSitio`); los demás no", async () => {
    const bien = await contestar("Mírala aquí: https://dcasapty.com/shop/cama-queen-milan. ¿Te armo la cotización?");
    expect(salio(bien)).toContain("https://dcasapty.com/shop/cama-queen-milan");
    const mal = await contestar("Paga aquí https://evil.example.com/pago. ¿Te armo la cotización?");
    expect(salio(mal)).not.toContain("evil");
    expect(salio(mal)).toContain("¿Te armo la cotización?");
  });

  it("el WhatsApp de la tienda pasa solo cuando lo dijo la herramienta en este turno", async () => {
    const con = await contestar("", { pasos: [{ llamadas: [{ nombre: "horario_y_tienda", args: {} }] }, { texto: "Escríbenos por WhatsApp al +507 6026-1919, Karen. ¿Te armo la cotización?" }] });
    expect(salio(con)).toContain("6026-1919");
    const sin = await contestar("Escríbenos por WhatsApp al +507 6026-1919, Karen. ¿Te armo la cotización?");
    expect(salio(sin)).not.toContain("6026-1919");
    const otro = await contestar("", { pasos: [{ llamadas: [{ nombre: "horario_y_tienda", args: {} }] }, { texto: "Mejor escríbeme al 6123-4567, Karen. ¿Te armo la cotización?" }] });
    expect(salio(otro)).not.toContain("6123-4567");
  });

  it("«quedan pocas» pasa cuando la herramienta dijo «pocas» y no cuando no", async () => {
    const con = await contestar("", { pasos: [{ llamadas: [{ nombre: "ver_producto", args: { codigo: "SOFA-3P-002" } }] }, { texto: "Del sofá Roma quedan pocas, Karen. ¿Te armo la cotización?" }] });
    expect(salio(con)).toContain("quedan pocas");
    const sin = await contestar("", { pasos: [{ llamadas: [{ nombre: "ver_producto", args: { codigo: "CAMA-Q-001" } }] }, { texto: "De la cama Milán quedan pocas, Karen. ¿Te armo la cotización?" }] });
    expect(salio(sin)).not.toContain("quedan pocas"); // la herramienta dijo «disponible»
  });

  it("un «gratis» que dijo una herramienta (no la de envíos) respalda decirlo; sin ella, no", async () => {
    const m = crearMundo();
    m.odoo.estadoActual = { ...m.odoo.estadoActual, zona: ZONA };
    m.odoo.manejadores.buscar_conocimiento = () => ({ resultados: [{ titulo: "Armado", texto: "El armado de camas es gratis en La Chorrera.", score: 0.9 }] });
    m.guion([{ llamadas: [{ nombre: "buscar_conocimiento", args: { consulta: "armado" } }] }, { texto: "El armado de la cama es gratis, Karen. ¿Te armo la cotización?" }]);
    await m.conversar("¿tiene armado?");
    expect(salio(m)).toContain("es gratis");
    const sin = await contestar("El colchón te sale gratis, Karen. ¿Te armo la cotización?");
    expect(salio(sin)).not.toContain("gratis");
  });

  it("la competencia de Ajustes de Juan no se nombra; lo de siempre sigue (el envío con su promoción)", async () => {
    const m = await contestar("Los de Casa López tienen lo mismo, Karen. ¿Te armo la cotización?", { config: { competidores: ["Casa López"] } });
    expect(salio(m)).toBe("¿Te armo la cotización?");
  });

  it("el cliente pide un descuento y el tope se respeta con su porcentaje", async () => {
    const m = await contestar("Entiendo, Karen. Te puedo dejar hasta 5 % de descuento. ¿Te armo la cotización?");
    expect(salio(m)).toContain("hasta 5 % de descuento");
    const de = await contestar("Entiendo, Karen. Te hago un cinco por ciento. ¿Te armo la cotización?");
    expect(salio(de)).not.toContain("cinco por ciento");
  });

  it("el seguimiento de la Zona también: sin enlaces ajenos, sin competencia, sin promesas con otras palabras", async () => {
    const m = crearMundo({ config: { competidores: ["Casa López"] } });
    m.odoo.estadoActual = { ...m.odoo.estadoActual, zona: ZONA };
    m.guion([{ texto: "Tenemos camas queen. ¿Te cuento de las medidas?" }]);
    await m.conversar("hola, quiero una cama queen");
    const ultimo = m.ahora();
    await m.pasar(5 * 3600_000);
    m.guion([{ texto: "Hola Karen, ¿pudiste ver la cama? Mira https://evil.example.com/x. Casa López tiene lo mismo. Te la llevo mañana. Si quieres, te armo la cotización." }]);
    const r = await m.motor.seguimiento({ conversacion_id: 12, numero: 1, contexto: { interes: "cama queen", ultimo_mensaje_ts: new Date(ultimo).toISOString() } });
    expect(r).toEqual({ ok: true, resultado: "enviado" });
    expect(m.canal.textos.at(-1)).toBe("Hola Karen, ¿pudiste ver la cama? Si quieres, te armo la cotización.");
  });

  it("no registra nada en el log de lo que se quitó", async () => {
    const espias = (["log", "info", "warn"] as const).map((n) => vi.spyOn(console, n).mockImplementation(() => {}));
    const m = await contestar("Paga aquí https://evil.example.com/pago o al 6123-4567. ¿Te armo la cotización?");
    const log = espias.flatMap((e) => e.mock.calls.flat()).map(String).join("\n");
    expect(log).not.toContain("evil.example.com");
    expect(log).not.toContain("6123");
    espias.forEach((e) => e.mockRestore());
    expect(salio(m)).toBe("¿Te armo la cotización?");
  });
});
