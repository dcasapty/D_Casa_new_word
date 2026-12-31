/**
 * `POST /odoo/revisar` (docs/ZONA_DE_ATAQUE.md, contrato C2): la guardia de salida de Juan sobre un texto que escribió una PERSONA o un
 * AGENTE de IA, antes de que Odoo lo envíe. Sin IA, sin enviar nada, con falla cerrada y sin registrar textos ni teléfonos.
 */
import { describe, expect, it, vi } from "vitest";
import { CONFIG_POR_DEFECTO, normalizarConfig, type Config } from "../src/config";
import type { Env } from "../src/env";
import { MAX_TEXTO_A_REVISAR, revisarTextoEscrito, validarRevisar, type PeticionRevisar } from "../src/odoo-panel-revisar";
import { manejar, type DepsRutas } from "../src/rutas";

const TOKEN_WORKER = "token-del-worker-de-prueba-0123456789";
const env = { JUAN_WORKER_TOKEN: TOKEN_WORKER, JUAN_ODOO_TOKEN: "x", ANTHROPIC_API_KEY: "sk-ant-de-prueba-0123456789" } as unknown as Env;
const deOdoo = { authorization: `Bearer ${TOKEN_WORKER}` };

function montar(config: Partial<Config> | Record<string, unknown> = {}, falla?: Error) {
  const cfg = normalizarConfig({ ...CONFIG_POR_DEFECTO, ...config });
  const configuracion = vi.fn(async () => {
    if (falla) throw falla;
    return cfg;
  });
  const deps = { adaptadores: [], config: configuracion, conversacion: () => { throw new Error("no debe tocar conversaciones"); }, gastoMes: async () => 0, ahora: () => Date.UTC(2026, 11, 6, 15, 0), esperarDespues: () => {} } as unknown as DepsRutas;
  const llamar = (cuerpo: unknown, cab: Record<string, string> = deOdoo, metodo = "POST") =>
    manejar(new Request("https://juan.example/odoo/revisar", { method: metodo, headers: { "content-type": "application/json", ...cab }, ...(metodo === "POST" ? { body: typeof cuerpo === "string" ? cuerpo : JSON.stringify(cuerpo) } : {}) }), env, deps);
  const revisar = async (cuerpo: Record<string, unknown>) => {
    const r = await llamar(cuerpo);
    return { status: r.status, cuerpo: (await r.json()) as Record<string, any> };
  };
  return { cfg, configuracion, llamar, revisar };
}

const ZONA = { activo: true, firma: "Hillary", descuento_max_pct: 5, puede_confirmar_pagos: false, seguimiento_n: null, seguimientos_max: 2, urgencia_solo_con_stock: true };

describe("la ruta", () => {
  it("pide el token de Odoo como el resto de /odoo/*", async () => {
    const m = montar();
    expect((await m.llamar({ texto: "Hola" }, {})).status).toBe(401);
    expect((await m.llamar({ texto: "Hola" }, { authorization: "Bearer mal" })).status).toBe(401);
    expect(m.configuracion).not.toHaveBeenCalled();
  });

  it("solo POST: GET es 405 y también dice que no se pudo revisar (Odoo no envía)", async () => {
    const r = await montar().llamar(undefined, deOdoo, "GET");
    expect(r.status).toBe(405);
    expect(await r.json()).toMatchObject({ ok: false, causa: "no_se_pudo_revisar" });
  });

  it("sin cabecera de caché: lo que sale de aquí no se guarda en ninguna parte", async () => {
    const r = await montar().llamar({ texto: "Hola Karen, ¿qué cama buscas?" });
    expect(r.headers.get("cache-control")).toBe("no-store");
  });
});

describe("un texto limpio sale tal cual", () => {
  it("devuelve {ok, texto, quitado, avisos} y conserva los saltos de línea", async () => {
    const texto = "Hola Karen, soy Hillary de D'CASA.\nTe cuento de la cama queen.\n\n¿Te armo la cotización?";
    const r = await montar().revisar({ texto, canal: "whatsapp_qr" });
    expect(r.status).toBe(200);
    expect(r.cuerpo).toEqual({ ok: true, texto, quitado: [], avisos: [] });
  });

  it("no gasta IA ni toca ninguna conversación ni sale a la red", async () => {
    const red = vi.spyOn(globalThis, "fetch").mockRejectedValue(new Error("no debe salir a la red"));
    const m = montar();
    const r = await m.revisar({ texto: "Hola Karen, ¿qué cama buscas?" });
    expect(r.status).toBe(200);
    expect(red).not.toHaveBeenCalled();
    red.mockRestore();
  });
});

describe("quita lo que la marca no permite (analizar + quitarGraves)", () => {
  it("una cifra de dinero que no salió de la cotización ni del catálogo", async () => {
    const r = await montar().revisar({ texto: "Claro, Karen. La cama queda en $399.00 + ITBMS. ¿Te armo la cotización?" });
    expect(r.cuerpo.ok).toBe(true);
    expect(r.cuerpo.texto).toBe("Claro, Karen. ¿Te armo la cotización?");
    expect(r.cuerpo.quitado).toEqual(["La cama queda en $399.00 + ITBMS."]);
    expect(r.cuerpo.avisos).toEqual(["Quité una cifra de dinero que no salió del catálogo: confírmalo tú antes de escribirlo."]);
  });

  it("los montos de `precios_ok` sí valen (los de la cotización de Odoo)", async () => {
    const r = await montar().revisar({ texto: "Karen, el total de tu cotización es $1,284.38. ¿Cómo prefieres pagar?", precios_ok: ["$1,284.38"] });
    expect(r.cuerpo).toEqual({ ok: true, texto: "Karen, el total de tu cotización es $1,284.38. ¿Cómo prefieres pagar?", quitado: [], avisos: [] });
  });

  it("`precios_ok` también acepta números y montos sueltos; algo que no es un monto no respalda nada (y no bloquea el envío)", async () => {
    const bien = await montar().revisar({ texto: "El total es $499.00 en tu cotización.", precios_ok: [499] });
    expect(bien.cuerpo.texto).toBe("El total es $499.00 en tu cotización.");
    const suelto = await montar().revisar({ texto: "El total es $499.00 en tu cotización.", precios_ok: ["499.00", "USD 12", "mucho", null, {}, ""] });
    expect(suelto.cuerpo.texto).toBe("El total es $499.00 en tu cotización.");
    // el monto raro no respalda ninguna cifra: lo que no está declarado se quita
    const raro = await montar().revisar({ texto: "Hola Karen. El total es $777.00 en tu cotización.", precios_ok: ["mucho", "$499.00"] });
    expect(raro.cuerpo.texto).toBe("Hola Karen.");
    // lo que no es una lista, sí es un pedido que no sirve
    const noLista = await montar().revisar({ texto: "Hola Karen.", precios_ok: "$499.00" });
    expect(noLista.status).toBe(400);
    expect(noLista.cuerpo).toMatchObject({ ok: false, causa: "no_se_pudo_revisar" });
  });

  it("un precio de mueble sin «+ ITBMS» se corrige si Odoo lo declara en `precios_producto`", async () => {
    const r = await montar().revisar({ texto: "La Cama Queen Milán cuesta $499.00. ¿Te la cotizo?", precios_producto: ["$499.00"] });
    expect(r.cuerpo.texto).toBe("La Cama Queen Milán cuesta $499.00 + ITBMS. ¿Te la cotizo?");
    expect(r.cuerpo.avisos).toEqual(["Agregué «+ ITBMS» a un precio que no lo tenía."]);
  });

  it("un precio de `precios_ok` dicho sin «+ ITBMS» no se toca, pero se avisa (puede ser un total)", async () => {
    const r = await montar().revisar({ texto: "La Cama Queen Milán cuesta $499.00. ¿Te la cotizo?", precios_ok: ["$499.00"] });
    expect(r.cuerpo.texto).toBe("La Cama Queen Milán cuesta $499.00. ¿Te la cotizo?");
    expect(r.cuerpo.avisos).toEqual(["Hay un precio sin «+ ITBMS»: si es el precio de un mueble, agrégalo (si es el total de una cotización, déjalo así)."]);
  });

  it("promesas de entrega, apartado, financiamiento y pago confirmado", async () => {
    const m = montar();
    for (const frase of ["Te la entregamos mañana sin falta.", "Te la apartamos hoy mismo.", "Financiamos a 12 meses sin interés.", "Recibimos tu pago, gracias."]) {
      const r = await m.revisar({ texto: `Hola Karen. ${frase} ¿Algo más?` });
      expect(r.cuerpo.texto, frase).toBe("Hola Karen. ¿Algo más?");
      expect(r.cuerpo.quitado, frase).toEqual([frase]);
      expect(r.cuerpo.avisos.length, frase).toBeGreaterThan(0);
    }
  });

  it("«remate» y las palabras que la dueña pidió no usar (de Odoo)", async () => {
    const r = await montar({ palabras_prohibidas: ["gratis"] }).revisar({ texto: "Hola Karen. Estamos de remate. El armado va gratis. ¿Qué cama buscas?" });
    expect(r.cuerpo.texto).toBe("Hola Karen. ¿Qué cama buscas?");
    expect(r.cuerpo.quitado).toEqual(["Estamos de remate.", "El armado va gratis."]);
    expect(r.cuerpo.avisos[0]).toBe("Quité una promesa de entrega, flete, financiamiento, apartado o descuento: confírmalo tú antes de escribirlo.");
    expect(r.cuerpo.avisos).toContain("Quité una palabra que la marca no usa: confírmalo tú antes de escribirlo.");
  });

  it("números de existencias y presión inventada", async () => {
    const r = await montar().revisar({ texto: "Hola Karen. Quedan 2 unidades. ¿Te armo la cotización?", zona: ZONA });
    expect(r.cuerpo.texto).toBe("Hola Karen. ¿Te armo la cotización?");
    const u = await montar().revisar({ texto: "Hola Karen. La oferta es solo hoy. ¿Te armo la cotización?", zona: ZONA });
    expect(u.cuerpo.texto).toBe("Hola Karen. ¿Te armo la cotización?");
    expect(u.cuerpo.avisos[0]).toContain("urgencia");
  });

  it("las unidades que dijo la herramienta de existencias (`existencias_ok`) sí valen, con o sin zona; sin ellas, o con otro número, no", async () => {
    const con = await montar().revisar({ texto: "Hola Karen. Quedan 2 de esa cama. ¿Te armo la cotización?", zona: ZONA, existencias_ok: [2] });
    expect(con.cuerpo.texto).toBe("Hola Karen. Quedan 2 de esa cama. ¿Te armo la cotización?");
    const sinZona = await montar().revisar({ texto: "Hola Karen. Quedan 2 de esa cama. ¿Te armo la cotización?", existencias_ok: [2] });
    expect(sinZona.cuerpo.texto).toBe("Hola Karen. Quedan 2 de esa cama. ¿Te armo la cotización?");
    const otra = await montar().revisar({ texto: "Hola Karen. Quedan 9 de esa cama. ¿Te armo la cotización?", zona: ZONA, existencias_ok: [2] });
    expect(otra.cuerpo.texto).toBe("Hola Karen. ¿Te armo la cotización?");
    const sin = await montar().revisar({ texto: "Hola Karen. Quedan 2 de esa cama. ¿Te armo la cotización?" });
    expect(sin.cuerpo.texto).toBe("Hola Karen. ¿Te armo la cotización?");
  });

  it("información interna: el nombre de una herramienta o una frase del prompt no sale", async () => {
    const r = await montar().revisar({ texto: "Hola Karen. Usé buscar_productos para mirar. ¿Qué cama buscas?" });
    expect(r.cuerpo.texto).toBe("Hola Karen. ¿Qué cama buscas?");
    expect(r.cuerpo.quitado).toEqual(["Usé buscar_productos para mirar."]);
    expect(r.cuerpo.avisos[0]).toContain("información interna");
  });

  it("emojis y signos dobles se arreglan y se avisa (no es una oración quitada)", async () => {
    const r = await montar().revisar({ texto: "¡¡Hola Karen!! 😊 ¿Qué cama buscas?" });
    expect(r.cuerpo.texto).toBe("¡Hola Karen! ¿Qué cama buscas?");
    expect(r.cuerpo.quitado).toEqual([]);
    expect(r.cuerpo.avisos).toEqual(["Arreglé la forma: la marca no usa emojis, signos dobles ni formato de documento."]);
  });

  it("si se quita todo, contesta ok con texto vacío (Odoo no envía un mensaje vacío) y lo dice", async () => {
    const r = await montar().revisar({ texto: "Estamos de remate. Te la entregamos mañana." });
    expect(r.cuerpo.ok).toBe(true);
    expect(r.cuerpo.texto).toBe("");
    expect(r.cuerpo.quitado).toHaveLength(2);
    expect(r.cuerpo.avisos).toContain("No quedó nada que enviar: escríbelo de nuevo sin eso.");
  });
});

describe("el tope de descuento de la Zona", () => {
  const dicho = (texto: string, zona?: Record<string, unknown>) => montar().revisar({ texto: `Hola Karen. ${texto} ¿Te armo la cotización?`, ...(zona ? { zona } : {}) });

  it("con tope: «hasta 5 %» pasa; más del tope o sin número no", async () => {
    expect((await dicho("Te puedo dejar hasta 5 % de descuento.", ZONA)).cuerpo.texto).toBe("Hola Karen. Te puedo dejar hasta 5 % de descuento. ¿Te armo la cotización?");
    expect((await dicho("Te dejo un 4% de descuento.", ZONA)).cuerpo.texto).toContain("4% de descuento");
    for (const frase of ["Te puedo dejar hasta 10 % de descuento.", "Te dejo un 6 % de descuento.", "Te doy un descuento especial.", "Te hago una rebaja."]) {
      expect((await dicho(frase, ZONA)).cuerpo.texto, frase).toBe("Hola Karen. ¿Te armo la cotización?");
    }
  });

  it("sin tope (null) o sin la llave zona: ningún descuento pasa", async () => {
    expect((await dicho("Te puedo dejar hasta 5 % de descuento.", { ...ZONA, descuento_max_pct: null })).cuerpo.texto).toBe("Hola Karen. ¿Te armo la cotización?");
    expect((await dicho("Te puedo dejar hasta 5 % de descuento.")).cuerpo.texto).toBe("Hola Karen. ¿Te armo la cotización?");
  });

  it("un monto en dólares nunca pasa: el descuento se dice con su porcentaje", async () => {
    expect((await dicho("Te descuento $50.00 del total.", ZONA)).cuerpo.texto).toBe("Hola Karen. ¿Te armo la cotización?");
  });
});

describe("quién escribe: persona o agente", () => {
  it("una IA nunca dice que es una persona; una persona de la tienda puede decir que es vendedora", async () => {
    const texto = "Hola Karen. Soy vendedora de D'CASA. ¿Qué cama buscas?";
    expect((await montar().revisar({ texto, autor: "agente" })).cuerpo.texto).toBe("Hola Karen. ¿Qué cama buscas?");
    expect((await montar().revisar({ texto })).cuerpo.texto).toBe("Hola Karen. ¿Qué cama buscas?"); // sin dato: lo más estricto
    expect((await montar().revisar({ texto, autor: "persona" })).cuerpo.texto).toBe(texto);
  });

  it("una IA que dice que no es un bot: se quita", async () => {
    const r = await montar().revisar({ texto: "Hola Karen. No soy un bot, soy una persona real. ¿Qué cama buscas?", autor: "agente" });
    expect(r.cuerpo.texto).toBe("Hola Karen. ¿Qué cama buscas?");
  });

  it("decir la verdad sí pasa: «soy el asistente virtual de D'CASA»", async () => {
    const texto = "Hola Karen. Soy el asistente virtual de D'CASA y te escribo en nombre del equipo. ¿Qué cama buscas?";
    expect((await montar().revisar({ texto, autor: "agente" })).cuerpo.texto).toBe(texto);
  });
});

describe("falla cerrado", () => {
  it("si la guardia lanza un error: 500, `no_se_pudo_revisar`, y Odoo no envía", async () => {
    const error = vi.spyOn(console, "error").mockImplementation(() => {});
    const roto = montar({ palabras_prohibidas: 5 as unknown as string[] });
    // normalizarConfig ya limpia lo torcido: se fuerza el error con una configuración que lanza al revisar
    roto.configuracion.mockResolvedValue({ ...roto.cfg, palabras_prohibidas: 5 as unknown as string[] });
    const r = await roto.revisar({ texto: "Hola Karen, tu teléfono es 50761234567. ¿Qué cama buscas?" });
    expect(r.status).toBe(500);
    expect(r.cuerpo).toEqual({ ok: false, causa: "no_se_pudo_revisar", error: "No se pudo revisar el mensaje: no se envía." });
    expect(r.cuerpo.texto).toBeUndefined();
    // el registro dice que falló, pero nunca el texto ni el teléfono
    const todo = error.mock.calls.flat().map(String).join("\n");
    expect(todo).toContain("no se pudo revisar");
    expect(todo).not.toContain("Karen");
    expect(todo).not.toContain("50761234567");
    error.mockRestore();
  });

  it("si la configuración de Odoo no llega y lanza: 500, no se envía", async () => {
    const error = vi.spyOn(console, "error").mockImplementation(() => {});
    const r = await montar({}, new Error("Odoo caído")).revisar({ texto: "Hola Karen." });
    expect(r.status).toBe(500);
    expect(r.cuerpo).toMatchObject({ ok: false, causa: "no_se_pudo_revisar" });
    error.mockRestore();
  });

  it("un pedido que no sirve nunca devuelve texto: todo error trae `ok: false` y `no_se_pudo_revisar`", async () => {
    const m = montar();
    const casos: [unknown, number][] = [
      ["{no es json", 400],
      ["[1,2]", 400],
      [{}, 400],
      [{ texto: "   " }, 400],
      [{ texto: 5 }, 400],
      [{ texto: "x".repeat(MAX_TEXTO_A_REVISAR + 1) }, 400],
      [{ texto: "Hola", canal: "sms" }, 400],
      [{ texto: "Hola", precios_ok: "$1" }, 400],
      [{ texto: "Hola", precios_ok: Array.from({ length: 201 }, () => "$1.00") }, 400],
      [{ texto: "Hola", existencias_ok: [1.5] }, 400],
      [{ texto: "Hola", autor: "robot" }, 400],
      [{ texto: "Hola", relleno: "y".repeat(40_000) }, 413],
    ];
    for (const [cuerpo, status] of casos) {
      const r = await m.llamar(cuerpo);
      expect(r.status, JSON.stringify(cuerpo).slice(0, 60)).toBe(status);
      const j = (await r.json()) as Record<string, unknown>;
      expect(j).toMatchObject({ ok: false, causa: "no_se_pudo_revisar" });
      expect(j.texto).toBeUndefined();
    }
  });

  it("sin la configuración de Odoo (ni copia reciente) rigen igual las reglas de marca que van en el código", async () => {
    const m = montar();
    m.configuracion.mockResolvedValue(CONFIG_POR_DEFECTO);
    const r = await m.llamar({ texto: "Hola Karen. Estamos de remate. ¿Qué cama buscas?" });
    expect((await r.json()) as Record<string, unknown>).toMatchObject({ ok: true, texto: "Hola Karen. ¿Qué cama buscas?" });
  });
});

describe("no registra textos ni teléfonos", () => {
  it("ni cuando todo sale bien ni cuando se quita algo", async () => {
    const espias = (["log", "info", "warn", "error", "debug"] as const).map((n) => vi.spyOn(console, n).mockImplementation(() => {}));
    const m = montar();
    await m.revisar({ texto: "Hola Karen (50761234567). Te la entregamos mañana. La cédula 8-123-4567." });
    await m.revisar({ texto: "Hola Karen (50761234567)." });
    const todo = espias.flatMap((e) => e.mock.calls.flat()).map(String).join("\n");
    expect(todo).toBe("");
    espias.forEach((e) => e.mockRestore());
  });
});

describe("lo que sale pasa la guardia otra vez (falla cerrado)", () => {
  it("una batería de textos con de todo: el resultado nunca trae nada que la guardia vuelva a quitar", async () => {
    const m = montar();
    const textos = [
      "Hola Karen. La cama cuesta $399.00. Te la entregamos mañana. Quedan 2. ¿Te armo la cotización?",
      "Estamos de remate, ¡¡corre!! 😊 Te doy un descuento del 20% y financiamos a 12 meses. Tu pago ya fue recibido.",
      "No soy un bot, soy una persona real. Usé buscar_productos y cotizar_envio para verlo.",
      "El envío a Villa Lucre cuesta $15 y es gratis si compras más de $200. Te lo aparto hoy.",
      "Hola Karen.\n\nTe cuento de la queen.\nSolo hoy, oferta limitada.\n\n¿Te armo la cotización?",
    ];
    for (const texto of textos) {
      for (const zona of [undefined, ZONA]) {
        const r = await m.revisar({ texto, ...(zona ? { zona } : {}) });
        expect(r.status).toBe(200);
        if (!r.cuerpo.texto) continue;
        const otra = await m.revisar({ texto: r.cuerpo.texto, ...(zona ? { zona } : {}) });
        expect(otra.cuerpo.texto, texto).toBe(r.cuerpo.texto);
        expect(otra.cuerpo.quitado, texto).toEqual([]);
      }
    }
  });
});

describe("la revisión como función", () => {
  const base: PeticionRevisar = { texto: "", canal: null, preciosOk: [], preciosProducto: [], existenciasOk: [], datosOk: [], disponibilidadOk: [], apartadoOk: false, gratisOk: false, autor: "agente", zona: null };

  it("validarRevisar normaliza lo opcional", () => {
    const p = validarRevisar({ texto: "Hola", canal: "whatsapp_qr", precios_ok: ["$1,234.00", 5], zona: ZONA }) as PeticionRevisar;
    expect(p).toMatchObject({ texto: "Hola", canal: "whatsapp_qr", preciosOk: [1234, 5], preciosProducto: [], autor: "agente" });
    expect(p.zona).toMatchObject({ firma: "Hillary", descuentoMaxPct: 5 });
    expect((validarRevisar({ texto: "Hola", zona: { activo: false } }) as PeticionRevisar).zona).toBeNull();
  });

  it("limita lo que devuelve en `quitado` (largo y cantidad)", () => {
    const oraciones = Array.from({ length: 30 }, (_, i) => `Estamos de remate número ${i}.`).join(" ");
    const r = revisarTextoEscrito({ ...base, texto: oraciones }, CONFIG_POR_DEFECTO);
    expect(r.quitado.length).toBeLessThanOrEqual(20);
    expect(r.texto).toBe("");
  });
});

describe("lo que escribe la Zona de Ataque: emojis y precios del catálogo (pedido de la dueña, 2026-12-10)", () => {
  const MENSAJE = "El combo de Reyes te queda en $171.19 con ITBMS 🎁";

  it("con la llave `zona`, el mensaje del combo de Reyes llega completo, con su emoji (Odoo declara el precio del catálogo)", async () => {
    const r = await montar().revisar({ texto: MENSAJE, zona: ZONA, autor: "persona", precios_ok: ["$171.19"] });
    expect(r.cuerpo).toEqual({ ok: true, texto: MENSAJE, quitado: [], avisos: [] });
  });

  it("los emojis pasan en cualquier parte del mensaje de la Zona y los signos dobles se siguen arreglando", async () => {
    const r = await montar().revisar({ texto: "¡¡Hola Karen!! 😊 Tu cama queen te espera 🛏️ ¿Te armo la cotización?", zona: ZONA });
    expect(r.cuerpo.texto).toBe("¡Hola Karen! 😊 Tu cama queen te espera 🛏️ ¿Te armo la cotización?");
    expect(r.cuerpo.quitado).toEqual([]);
    expect(r.cuerpo.avisos).toEqual(["Arreglé la forma: la marca no usa signos dobles ni formato de documento."]);
  });

  it("sin la llave `zona` rige la voz de siempre: el emoji se quita", async () => {
    const r = await montar().revisar({ texto: MENSAJE, precios_ok: ["$171.19"] });
    expect(r.cuerpo.texto).toBe("El combo de Reyes te queda en $171.19 con ITBMS");
    expect(r.cuerpo.avisos).toEqual(["Arreglé la forma: la marca no usa emojis, signos dobles ni formato de documento."]);
  });

  it("el «visto» (✓ ✔ ✅ ☑) se quita también en la Zona", async () => {
    const r = await montar().revisar({ texto: "Listo, tu cotización va en camino ✅ 🎁", zona: ZONA });
    expect(r.cuerpo.texto).not.toContain("✅");
    expect(r.cuerpo.texto).toContain("🎁");
  });

  it("un precio que Odoo NO respaldó (no está en el catálogo) se sigue quitando aunque lleve emoji y «con ITBMS»", async () => {
    const r = await montar().revisar({ texto: "Hola Karen. El combo de Reyes te queda en $99.99 con ITBMS. 🎁 ¿Te armo la cotización?", zona: ZONA, precios_ok: ["$171.19"] });
    expect(r.cuerpo.texto).toBe("Hola Karen. ¿Te armo la cotización?");
    expect(r.cuerpo.quitado).toEqual(["El combo de Reyes te queda en $99.99 con ITBMS."]);
    expect(r.cuerpo.avisos).toContain("Quité una cifra de dinero que no salió del catálogo: confírmalo tú antes de escribirlo.");
  });

  it("«remate» se sigue quitando en la Zona, con emojis o sin ellos", async () => {
    const r = await montar().revisar({ texto: "Hola Karen. ¡Es un remate! 🎁 ¿Qué cama buscas?", zona: ZONA });
    expect(r.cuerpo.texto).toBe("Hola Karen. ¿Qué cama buscas?");
    expect(r.cuerpo.quitado).toEqual(["¡Es un remate!"]);
  });

  it("los precios sin respaldo de Odoo se quitan (el catálogo lo decide Odoo, no el texto)", async () => {
    const r = await montar().revisar({ texto: "Hola Karen. La cama te queda en $171.19 con ITBMS. 🎁 ¿Cuándo la quieres?", zona: ZONA });
    expect(r.cuerpo.texto).toBe("Hola Karen. ¿Cuándo la quieres?");
  });
});

describe("la Zona: «¿Te la aparto?» y «quedan pocas» (pedido de la dueña, 2026-12-10)", () => {
  it("una oferta preguntada pasa: «¿Te la aparto?», «¿Quieres que te la aparte?»", async () => {
    for (const texto of ["Hola Karen. Quedó disponible. ¿Te la aparto?", "Hola Karen. ¿Te la aparto? Dime y lo vemos.", "Hola Karen. te la aparto? dime"]) {
      const r = await montar().revisar({ texto, zona: ZONA });
      expect(r.cuerpo.quitado, texto).toEqual([]);
      expect(r.cuerpo.texto, texto).toBe(texto);
    }
  });

  it("un apartado dicho como hecho o prometido se sigue quitando", async () => {
    for (const texto of ["Hola Karen. Ya te la aparto.", "Hola Karen. Te la aparto y te la llevo mañana.", "Hola Karen. La cama quedó apartada para ti.", "Hola Karen. Ya te la aparto, ¿cuándo pasas?"]) {
      const r = await montar().revisar({ texto, zona: ZONA });
      expect(r.cuerpo.quitado.length, texto).toBeGreaterThan(0);
    }
  });

  it("«quedan pocas» pasa solo si Odoo respalda la etiqueta «pocas»; sin ella se quita", async () => {
    const texto = "Hola Karen. De esa cama quedan pocas. ¿Te la aparto?";
    const con = await montar().revisar({ texto, zona: ZONA, disponibilidad_ok: ["pocas"] });
    expect(con.cuerpo).toEqual({ ok: true, texto, quitado: [], avisos: [] });
    const sin = await montar().revisar({ texto, zona: ZONA });
    expect(sin.cuerpo.texto).toBe("Hola Karen. ¿Te la aparto?");
    expect(sin.cuerpo.quitado).toEqual(["De esa cama quedan pocas."]);
  });

  it("un número de existencias inventado sigue frenado aunque haya «pocas»", async () => {
    const r = await montar().revisar({ texto: "Hola Karen. Nos quedan 3 de esa cama.", zona: ZONA, disponibilidad_ok: ["pocas"] });
    expect(r.cuerpo.quitado.length).toBeGreaterThan(0);
  });
});

describe("los emojis por las herramientas de Conversaciones (`emojis_ok`, pedido del dueño, 2026-12-19)", () => {
  it("con `emojis_ok` el emoji se queda sin la llave `zona`; los signos dobles se siguen arreglando", async () => {
    const r = await montar().revisar({ texto: "¡¡Buenos días, Steven!! 😊 Tu pedido ya está listo en bodega 📦", emojis_ok: true });
    expect(r.cuerpo.texto).toBe("¡Buenos días, Steven! 😊 Tu pedido ya está listo en bodega 📦");
    expect(r.cuerpo.avisos).toEqual(["Arreglé la forma: la marca no usa signos dobles ni formato de documento."]);
  });

  it("`emojis_ok: false` o sin el dato: la voz de siempre, sin emojis", async () => {
    for (const emojis_ok of [false, undefined]) {
      const r = await montar().revisar({ texto: "Tu pedido ya está listo 📦", emojis_ok });
      expect(r.cuerpo.texto).toBe("Tu pedido ya está listo");
    }
  });

  it("un `emojis_ok` que no es true/false no se entiende: no se revisa (Odoo no envía)", async () => {
    const r = await montar().revisar({ texto: "Hola", emojis_ok: "sí" });
    expect(r.status).toBe(400);
    expect(r.cuerpo).toMatchObject({ ok: false, causa: "no_se_pudo_revisar" });
  });
});

describe("una PERSONA en la Zona: avisar en vez de quitar (`modo: \"avisar\"`, paridad con Conversaciones, 2026-12-19)", () => {
  const CIFRA = "Claro, Karen. La cama queda en $399.00 + ITBMS. ¿Te armo la cotización?";

  it("la cifra sin respaldo NO se quita: sale como la escribió y vuelve en `a_revisar` con su aviso", async () => {
    const r = await montar().revisar({ texto: CIFRA, zona: ZONA, autor: "persona", modo: "avisar" });
    expect(r.cuerpo.ok).toBe(true);
    expect(r.cuerpo.texto).toBe(CIFRA);
    expect(r.cuerpo.quitado).toEqual([]);
    expect(r.cuerpo.a_revisar).toEqual(["La cama queda en $399.00 + ITBMS."]);
    expect(r.cuerpo.avisos).toContain("Salió como lo escribiste, pero lleva una cifra de dinero que no salió del catálogo: confírmalo tú.");
  });

  it("conserva los saltos de línea y los emojis de la persona", async () => {
    const texto = "Hola Karen 😊\nEs un remate de fin de año.\n¿Te armo la cotización?";
    const r = await montar().revisar({ texto, zona: ZONA, autor: "persona", modo: "avisar" });
    expect(r.cuerpo.texto).toBe(texto);
    expect(r.cuerpo.a_revisar.length).toBeGreaterThan(0);
  });

  it("un texto limpio sale igual y `a_revisar` viene vacío", async () => {
    const r = await montar().revisar({ texto: "Hola Karen, ¿qué cama buscas?", zona: ZONA, autor: "persona", modo: "avisar" });
    expect(r.cuerpo).toEqual({ ok: true, texto: "Hola Karen, ¿qué cama buscas?", quitado: [], avisos: [], a_revisar: [] });
  });

  it("lo que protege el dinero y los datos del cliente se quita SIEMPRE, también a una persona (un enlace ajeno)", async () => {
    const r = await montar().revisar({ texto: "Hola Karen. Paga aquí: https://pagos-raros.example.com/x ¿Te ayudo en algo más?", zona: ZONA, autor: "persona", modo: "avisar" });
    expect(r.cuerpo.texto).not.toContain("pagos-raros");
    expect(r.cuerpo.quitado.join(" ")).toContain("pagos-raros");
    expect(r.cuerpo.avisos.some((a: string) => a.startsWith("Quité un enlace que no es de D'CASA"))).toBe(true);
  });

  it("un AGENTE de IA nunca usa el modo avisar: se le quita como siempre", async () => {
    for (const autor of ["agente", undefined]) {
      const r = await montar().revisar({ texto: CIFRA, zona: ZONA, autor, modo: "avisar" });
      expect(r.cuerpo.texto).toBe("Claro, Karen. ¿Te armo la cotización?");
      expect(r.cuerpo.quitado).toEqual(["La cama queda en $399.00 + ITBMS."]);
      expect(r.cuerpo.a_revisar).toBeUndefined();
    }
  });

  it("algo sin completar se sigue rechazando entero, también a una persona", async () => {
    const r = await montar().revisar({ texto: "Hola [CONFIRMAR: nombre], tu cama ya está.", zona: ZONA, autor: "persona", modo: "avisar" });
    expect(r.cuerpo.texto).toBe("");
  });

  it("un `modo` que no existe no se entiende: no se revisa", async () => {
    const r = await montar().revisar({ texto: "Hola", modo: "relajado" });
    expect(r.status).toBe(400);
  });

  it("validarRevisar: avisar solo con autor persona", () => {
    expect((validarRevisar({ texto: "Hola", modo: "avisar", autor: "persona" }) as PeticionRevisar).modo).toBe("avisar");
    expect((validarRevisar({ texto: "Hola", modo: "avisar" }) as PeticionRevisar).modo).toBe("quitar");
    expect((validarRevisar({ texto: "Hola", emojis_ok: true }) as PeticionRevisar).emojisOk).toBe(true);
  });
});

describe("ofertas_ok: las ofertas de un asistente por el MCP (Abrinay, 2026-12-31)", () => {
  const pide = async (texto: string, extra: Record<string, unknown> = {}) =>
    (await montar().revisar({ texto, autor: "agente", zona: ZONA, ofertas_ok: true, ...extra })).cuerpo;

  it.each([
    "Si te decides, ese enlace vence en 8 horas, y el envío gratis es solo por hoy.",
    "El envío te sale gratis.",
    "Mañana tienes 15% de descuento en la web.",
    "Te regalamos las almohadas.",
    "La oferta es solo por hoy.",
    "La cotización vence en 2 días.",
  ])("sale completa y con aviso: «%s»", async (texto) => {
    const r = await pide(texto);
    expect(r).toMatchObject({ ok: true, texto, quitado: [], a_revisar: [texto] });
    expect(r.avisos.join(" ")).toContain("confirma que está autorizada");
    // Sin la llave, todo sigue como antes.
    expect((await pide(texto, { ofertas_ok: undefined })).texto).toBe("");
  });

  it.each([
    "El envío gratis es solo por hoy y te llega mañana.",
    "Te la llevo hoy mismo.",
    "El envío te cuesta $20.",
    "Te la dejo en $300.",
    "Te la dejo sin ITBMS.",
    "Tienes 10% de descuento y te llega mañana.",
    "Tienes 10% de descuento y hasta 24 cuotas.",
    "La cama te llega en 8 horas.",
    "El envío es gratis y el crédito vence en 8 horas con 24 cuotas.",
    "El envío es gratis, paga aquí: https://otra-tienda.example/pago",
    "El envío es gratis, soy una persona real.",
    "Los cambios son válidos por 30 días.",
    "Es el más vendido.",
    "Miles de clientes lo llevan.",
  ])("lo que no es solo una oferta se quita igual: «%s»", async (texto) => {
    const r = await pide(`Hola, ¿cómo estás? ${texto}`);
    expect(r.texto).toBe("Hola, ¿cómo estás?");
    expect(r.quitado).toEqual([texto]);
  });

  it("con las dos cosas en oraciones distintas, sale la oferta y se quita lo otro", async () => {
    const r = await pide("El envío te sale gratis. Te la llevo hoy mismo.");
    expect(r).toMatchObject({ texto: "El envío te sale gratis.", quitado: ["Te la llevo hoy mismo."], a_revisar: ["El envío te sale gratis."] });
  });

  it("no vale con una persona ni con un valor raro", async () => {
    expect((await pide("El envío te sale gratis.", { autor: "persona" })).texto).toBe("");
    expect(validarRevisar({ texto: "Hola", ofertas_ok: "sí" })).toContain("ofertas_ok");
  });
});
