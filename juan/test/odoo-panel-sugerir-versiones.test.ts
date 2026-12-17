/**
 * `POST /odoo/sugerir` en la Zona de Ataque (docs/ZONA_DE_ATAQUE.md, contrato C2):
 *   · `versiones: true` → tres versiones del mismo mensaje (`suave`, `medio`, `directo`) en UNA llamada al modelo; `texto` es la «medio»;
 *   · `zona` (la llave del contrato C1, en el pedido o dentro de `estado`) → el borrador sigue el modo Zona.
 * Sin ninguna de las dos, el borrador es el de siempre (lo prueba `odoo-panel-sugerir.test.ts`).
 */
import { describe, expect, it, vi } from "vitest";
import { CONFIG_POR_DEFECTO, normalizarConfig, type Config } from "../src/config";
import type { Env } from "../src/env";
import { BLOQUE_ZONA_BORRADOR } from "../src/dcasa/prompt-zona";
import { BLOQUE_PRIMER_MENSAJE, TONOS, manejarSugerir, promptDelBorrador, separarVersiones, sugerir, transcripcion, validarPeticion, type DepsSugerir, type PeticionSugerir } from "../src/odoo-panel-sugerir";
import { modeloGuionado, type PasoDelGuion } from "./helpers/modeloGuionado";
import { OdooFalso } from "./helpers/odooFalso";

const AHORA = Date.UTC(2026, 11, 6, 15, 0); // domingo 6 de diciembre de 2026, 10:00 en Panamá
const TOKEN_WORKER = "token-del-worker-de-prueba-0123456789";

const peticion = (extra: Record<string, unknown> = {}) => ({
  conversacion_id: 12,
  canal: "whatsapp_qr",
  id_externo: "50761234567",
  mensajes: [
    { autor: "cliente", texto: "Hola, ¿tienen camas queen?" },
    { autor: "asistente", texto: "Sí, tenemos varias. ¿Para cuántas personas?" },
    { autor: "cliente", texto: "Para dos. Pero me parece cara, lo voy a pensar." },
  ],
  nombre: "Karen",
  interes: "Cama queen",
  etiquetas: [],
  ...extra,
});

const ZONA = { activo: true, firma: "Hillary", descuento_max_pct: 5, puede_confirmar_pagos: false, seguimiento_n: null, seguimientos_max: 2, urgencia_solo_con_stock: true };

const TRES = `[SUAVE]
Entiendo, Karen. Tómate tu tiempo. Si quieres, te dejo la cotización para que la veas con calma, ¿te parece?
[MEDIO]
Entiendo, Karen. Para ayudarte a decidir, ¿qué te frena más: el precio o la medida? Te puedo armar la cotización para que compares.
[DIRECTO]
Entiendo, Karen. Te armo la cotización de la queen ahora mismo y te digo cómo pagarla. ¿Te la preparo?`;

function montar(opciones: { pasos?: PasoDelGuion[]; config?: Record<string, unknown> } = {}) {
  const odoo = new OdooFalso();
  const gastos: unknown[] = [];
  const guion = modeloGuionado(opciones.pasos ?? [{ texto: TRES }]);
  const config: Config = normalizarConfig({ ...CONFIG_POR_DEFECTO, ...opciones.config });
  const deps: DepsSugerir = {
    config: async () => config,
    ahora: () => AHORA,
    proveedoresDisponibles: () => ["anthropic"],
    modelo: () => guion,
    odoo,
    herramientas: async () => odoo.defs,
    gasto: { gastoMes: async () => 0, registrarGasto: async (...a) => void gastos.push(a), guardarSalud: async () => {} },
    dormir: async () => {},
  };
  const pedir = async (p: Record<string, unknown> = peticion({ versiones: true })) => {
    const r = await sugerir(validarPeticion(p) as PeticionSugerir, deps);
    return { status: r.status, cuerpo: r.cuerpo as Record<string, any> };
  };
  return { odoo, guion, gastos, config, deps, pedir };
}

describe("validar el pedido", () => {
  it("`versiones` solo vale con true; `zona` en el pedido o dentro de `estado`; lo torcido es el borrador de siempre", () => {
    const base = validarPeticion(peticion()) as PeticionSugerir;
    expect([base.versiones, base.zona]).toEqual([false, null]);
    expect((validarPeticion(peticion({ versiones: true })) as PeticionSugerir).versiones).toBe(true);
    for (const raro of ["true", 1, null, {}, []]) expect((validarPeticion(peticion({ versiones: raro })) as PeticionSugerir).versiones, String(raro)).toBe(false);
    expect((validarPeticion(peticion({ zona: ZONA })) as PeticionSugerir).zona).toMatchObject({ firma: "Hillary", descuentoMaxPct: 5 });
    expect((validarPeticion(peticion({ estado: { estado: "bot", zona: ZONA } })) as PeticionSugerir).zona).toMatchObject({ firma: "Hillary" });
    for (const raro of [null, "zona", { activo: false }, { activo: "true" }, [], 5]) expect((validarPeticion(peticion({ zona: raro })) as PeticionSugerir).zona, JSON.stringify(raro)).toBeNull();
    expect((validarPeticion(peticion({ estado: "bot" })) as PeticionSugerir).zona).toBeNull();
  });
});

describe("las tres versiones", () => {
  it("UNA sola llamada al modelo y la forma del contrato: texto = la «medio», versiones en su orden, avisos, modelo", async () => {
    const m = montar();
    const r = await m.pedir();
    expect(r.status).toBe(200);
    expect(m.guion.doGenerateCalls).toHaveLength(1);
    expect(r.cuerpo).toEqual({
      ok: true,
      texto: "Entiendo, Karen. Para ayudarte a decidir, ¿qué te frena más: el precio o la medida? Te puedo armar la cotización para que compares.",
      versiones: [
        { tono: "suave", texto: "Entiendo, Karen. Tómate tu tiempo. Si quieres, te dejo la cotización para que la veas con calma, ¿te parece?" },
        { tono: "medio", texto: "Entiendo, Karen. Para ayudarte a decidir, ¿qué te frena más: el precio o la medida? Te puedo armar la cotización para que compares." },
        { tono: "directo", texto: "Entiendo, Karen. Te armo la cotización de la queen ahora mismo y te digo cómo pagarla. ¿Te la preparo?" },
      ],
      avisos: [],
      modelo: "claude-sonnet-5-5",
    });
    expect(r.cuerpo.versiones.map((v: { tono: string }) => v.tono)).toEqual([...TONOS]);
  });

  it("el modelo ve cómo escribir las tres y la transcripción lo pide; sin `versiones`, ni una palabra de eso y la respuesta no trae `versiones`", async () => {
    const m = montar();
    await m.pedir();
    const [visto] = m.guion.prompts();
    expect(visto).toContain("<formato_de_versiones>");
    expect(visto).toContain("[SUAVE]");
    expect(visto).toContain("[DIRECTO]");
    expect(visto).toContain("Redacta ahora las tres versiones");

    const normal = montar({ pasos: [{ texto: "Claro, Karen. ¿Qué te frena más: el precio o la medida?" }] });
    const r = await normal.pedir(peticion());
    expect(normal.guion.prompts()[0]).not.toContain("formato_de_versiones");
    expect(r.cuerpo).toEqual({ ok: true, texto: "Claro, Karen. ¿Qué te frena más: el precio o la medida?", avisos: [], modelo: "claude-sonnet-5-5" });
    expect(r.cuerpo.versiones).toBeUndefined();
    expect(transcripcion(validarPeticion(peticion()) as PeticionSugerir)).toContain("Redacta ahora el borrador");
  });

  it("no envía nada ni escribe en Odoo (como el borrador de siempre)", async () => {
    const m = montar();
    await m.pedir();
    expect(m.odoo.mensajes).toEqual([]);
    expect(m.odoo.llamadas).toEqual([]);
    expect(m.odoo.hechos).toEqual([]);
  });

  it("anota UN gasto en el mes: cuenta para el tope igual que el borrador", async () => {
    const m = montar();
    await m.pedir();
    expect(m.gastos).toHaveLength(1);
  });

  it("entiende los rótulos como los escriben los modelos: [SUAVE], **[MEDIO]**, «DIRECTO:», con texto en la misma línea, con comillas", () => {
    expect(
      separarVersiones(`Aquí van las tres versiones:\n[SUAVE] Hola Karen.\n**[MEDIO]**\n«Hola Karen, ¿qué cama buscas?»\n\n DIRECTO:\nHola Karen, te armo la cotización.\nSegunda línea.`),
    ).toEqual({ suave: "Hola Karen.", medio: "«Hola Karen, ¿qué cama buscas?»", directo: "Hola Karen, te armo la cotización.\nSegunda línea." });
    expect(separarVersiones("Versión suave:\nHola.\nVersión medio:\nHola Karen.")).toEqual({ suave: "Hola.", medio: "Hola Karen." });
    expect(separarVersiones("Sin rótulos, solo un mensaje.")).toEqual({});
    // un rótulo repetido no pisa la versión que ya salió
    expect(separarVersiones("[MEDIO]\nUno.\n[MEDIO]\nDos.\n[SUAVE]\nTres.")).toEqual({ medio: "Uno.", suave: "Tres." });
  });

  it("las comillas de cada versión se quitan en la revisión, como en el borrador", async () => {
    const m = montar({ pasos: [{ texto: `[SUAVE]\n«Hola Karen, ¿qué cama buscas?»\n[MEDIO]\n"Hola Karen, cuéntame qué cama buscas."\n[DIRECTO]\nBorrador: Hola Karen, te armo la cotización ya.` }] });
    const r = await m.pedir();
    expect(r.cuerpo.versiones.map((v: { texto: string }) => v.texto)).toEqual(["Hola Karen, ¿qué cama buscas?", "Hola Karen, cuéntame qué cama buscas.", "Hola Karen, te armo la cotización ya."]);
  });
});

describe("cada versión pasa por la misma revisión de la marca", () => {
  it("lo dudoso se quita de CADA versión y el aviso dice cuál; el de la «medio» va sin etiqueta (es el de `texto`)", async () => {
    const m = montar({
      pasos: [
        {
          texto: `[SUAVE]\nKaren, sin prisa. Estamos de remate. Si quieres, te dejo la cotización.\n[MEDIO]\nKaren, la queen cuesta $399.00 + ITBMS. ¿Te armo la cotización?\n[DIRECTO]\nKaren, te la entregamos mañana sin falta. Te armo la cotización ya, ¿te la preparo?`,
        },
      ],
    });
    const r = await m.pedir();
    expect(r.status).toBe(200);
    expect(m.guion.doGenerateCalls).toHaveLength(1); // salieron limpias con sentido: no hace falta corregir
    expect(r.cuerpo.versiones).toEqual([
      { tono: "suave", texto: "Karen, sin prisa. Si quieres, te dejo la cotización." },
      { tono: "medio", texto: "¿Te armo la cotización?" },
      { tono: "directo", texto: "Te armo la cotización ya, ¿te la preparo?" },
    ]);
    expect(r.cuerpo.texto).toBe("¿Te armo la cotización?");
    expect(r.cuerpo.avisos).toEqual([
      "Quité una cifra de dinero que no salió del catálogo: confírmalo tú antes de escribirlo.",
      "Versión «suave»: Quité una palabra que la marca no usa: confírmalo tú antes de escribirlo.",
      "Versión «directo»: Quité una promesa de entrega, flete, financiamiento, apartado o descuento: confírmalo tú antes de escribirlo.",
    ]);
  });

  it("una versión que no queda con sentido: se corrige UNA vez (todas, con el motivo) y salen las que sirven", async () => {
    const m = montar({
      pasos: [
        { texto: `[SUAVE]\nKaren, sin prisa. Si quieres, te dejo la cotización para que la veas.\n[MEDIO]\nKaren, ¿qué te frena más: el precio o la medida? Te armo la cotización.\n[DIRECTO]\nTe la entregamos mañana.` },
        { texto: `[SUAVE]\nKaren, sin prisa. Si quieres, te dejo la cotización para que la veas.\n[MEDIO]\nKaren, ¿qué te frena más: el precio o la medida? Te armo la cotización.\n[DIRECTO]\nKaren, la entrega te la confirmo: [CONFIRMAR: entrega]. ¿Te armo la cotización ya?` },
      ],
    });
    const r = await m.pedir();
    expect(r.status).toBe(200);
    expect(m.guion.doGenerateCalls).toHaveLength(2);
    const correccion = m.guion.prompts()[1];
    expect(correccion).toContain("<correccion>");
    expect(correccion).toContain("la versión «directo» tenía una promesa de entrega");
    expect(r.cuerpo.versiones.map((v: { tono: string }) => v.tono)).toEqual(["suave", "medio", "directo"]);
    expect(r.cuerpo.versiones[2].texto).toContain("[CONFIRMAR: entrega]");
    expect(r.cuerpo.avisos).toContain("Versión «directo»: Completa lo que dice [CONFIRMAR: …] antes de enviar.");
  });

  it("si la corrección tampoco sirve para una versión, se omite y se avisa; las buenas no se pierden", async () => {
    const mala = `[SUAVE]\nKaren, sin prisa. Si quieres, te dejo la cotización para que la veas.\n[MEDIO]\nKaren, ¿qué te frena más: el precio o la medida? Te armo la cotización.\n[DIRECTO]\nTe la entregamos mañana.`;
    const m = montar({ pasos: [{ texto: mala }, { texto: mala }] });
    const r = await m.pedir();
    expect(r.status).toBe(200);
    expect(r.cuerpo.versiones.map((v: { tono: string }) => v.tono)).toEqual(["suave", "medio"]);
    expect(r.cuerpo.avisos).toContain("La versión «directo» no pasó la revisión de la marca y no se incluyó: escríbela tú si la necesitas.");
  });

  it("sin la «medio» no hay nada que entregar como `texto`: 502 con causa «revision» (nunca algo sin revisar)", async () => {
    const aviso = vi.spyOn(console, "warn").mockImplementation(() => {});
    const mala = `[SUAVE]\nKaren, sin prisa. Si quieres, te dejo la cotización para que la veas.\n[MEDIO]\nEstamos de remate.\n[DIRECTO]\nKaren, te armo la cotización ya, ¿te la preparo?`;
    const m = montar({ pasos: [{ texto: mala }, { texto: mala }] });
    const r = await m.pedir();
    expect(r.status).toBe(502);
    expect(r.cuerpo).toMatchObject({ ok: false, causa: "revision" });
    expect(r.cuerpo.texto).toBeUndefined();
    expect(r.cuerpo.versiones).toBeUndefined();
    expect(m.guion.doGenerateCalls).toHaveLength(2); // el borrador y UNA corrección
    aviso.mockRestore();
  });

  it("si el modelo no usa los rótulos, se le pide otra vez; si sí los usa la segunda, salen las tres", async () => {
    const m = montar({ pasos: [{ texto: "Karen, ¿qué te frena más: el precio o la medida?" }, { texto: TRES }] });
    const r = await m.pedir();
    expect(r.status).toBe(200);
    expect(m.guion.doGenerateCalls).toHaveLength(2);
    expect(m.guion.prompts()[1]).toContain("la versión «suave» no vino");
    expect(r.cuerpo.versiones).toHaveLength(3);
  });

  it("si el modelo nunca usa los rótulos, lo que escribió vale como la «medio» (algo útil antes que un error) y se avisa qué falta", async () => {
    const m = montar({ pasos: [{ texto: "Karen, ¿qué te frena más: el precio o la medida?" }] });
    const r = await m.pedir();
    expect(r.status).toBe(200);
    expect(r.cuerpo.texto).toBe("Karen, ¿qué te frena más: el precio o la medida?");
    expect(r.cuerpo.versiones).toEqual([{ tono: "medio", texto: "Karen, ¿qué te frena más: el precio o la medida?" }]);
    expect(r.cuerpo.avisos).toEqual(expect.arrayContaining([expect.stringContaining("«suave»"), expect.stringContaining("«directo»")]));
  });

  it("si el modelo gasta sus pasos consultando, se le pide que escriba LAS TRES con lo que consultó (sin más herramientas)", async () => {
    const consulta = { llamadas: [{ nombre: "buscar_productos", args: { consulta: "cama queen" } }] };
    const m = montar({ pasos: [...Array.from({ length: 6 }, () => consulta), { texto: TRES }] });
    const r = await m.pedir();
    expect(r.status).toBe(200);
    expect(r.cuerpo.versiones).toHaveLength(3);
    const ultimo = m.guion.prompts().at(-1)!;
    expect(ultimo).toContain("escribe AHORA las tres versiones");
    expect(((m.guion.doGenerateCalls.at(-1) as any).tools ?? []).length).toBe(0);
  });

  it("puede consultar el catálogo y usar el precio con «+ ITBMS» que devolvió la herramienta, en las tres", async () => {
    const m = montar({
      pasos: [
        { llamadas: [{ nombre: "buscar_productos", args: { consulta: "cama queen" } }] },
        { texto: `[SUAVE]\nLa Cama Queen Milán está en $499.00 + ITBMS, Karen. ¿Qué te parece?\n[MEDIO]\nLa Cama Queen Milán está en $499.00 + ITBMS, Karen. ¿Te armo la cotización?\n[DIRECTO]\nLa Cama Queen Milán está en $499.00 + ITBMS, Karen. Te armo la cotización ya.` },
      ],
    });
    const r = await m.pedir();
    expect(r.status).toBe(200);
    expect(r.cuerpo.versiones).toHaveLength(3);
    expect(r.cuerpo.avisos).toEqual([]);
    expect(m.odoo.de("buscar_productos")).toHaveLength(1);
  });
});

describe("el borrador en modo Zona", () => {
  it("el modelo recibe las reglas de la Zona, la firma, el saludo de la hora y el tope; sin zona, nada de eso", async () => {
    const conZona = montar({ pasos: [{ texto: "Buenos días, soy Hillary de D'CASA. Te entiendo, Karen. ¿Qué te frena más: el precio o la medida?" }] });
    await conZona.pedir(peticion({ zona: ZONA }));
    const [visto] = conZona.guion.prompts();
    expect(visto).toContain("<modo_zona>");
    expect(visto).toContain("MODO ZONA DE ATAQUE");
    expect(visto).toContain("«Buenos días, soy Hillary de D'CASA.»");
    expect(visto).toContain("hasta 5 % de descuento");
    expect(visto).toContain("solo Caja confirma pagos");
    expect(visto).toContain("el mensaje lo enviará una persona");

    const sinZona = montar({ pasos: [{ texto: "Te entiendo, Karen. ¿Qué te frena más: el precio o la medida?" }] });
    await sinZona.pedir(peticion());
    expect(sinZona.guion.prompts()[0]).not.toContain("modo_zona");
    expect(sinZona.guion.prompts()[0]).not.toContain("Hillary");
  });

  it("si ya alguien del equipo se presentó, no se presenta otra vez; sin firma, «el equipo de D'CASA»; sin tope, ningún descuento", async () => {
    const ya = montar({ pasos: [{ texto: "Te entiendo, Karen. ¿Qué te frena más?" }] });
    await ya.pedir(peticion({ zona: ZONA, mensajes: [{ autor: "vendedora", texto: "Buenos días, soy Hillary de D'CASA. ¿Sigues buscando la cama?" }, { autor: "cliente", texto: "Sí, pero está cara." }] }));
    expect(ya.guion.prompts()[0]).toContain("no te vuelvas a presentar");
    expect(ya.guion.prompts()[0]).not.toContain("empieza tu mensaje con");

    const sinFirma = montar({ pasos: [{ texto: "Te entiendo, Karen. ¿Qué te frena más?" }] });
    await sinFirma.pedir(peticion({ zona: { ...ZONA, firma: null, descuento_max_pct: null } }));
    expect(sinFirma.guion.prompts()[0]).toContain("te escribe el equipo de D'CASA");
    expect(sinFirma.guion.prompts()[0]).toContain("no hay ninguno autorizado");
    expect(sinFirma.guion.prompts()[0]).not.toMatch(/hasta [\d,.]+ %/);
  });

  it("el descuento solo hasta el tope de la Zona, en el borrador y en cada versión; sin tope, ninguno", async () => {
    const dentro = montar({ pasos: [{ texto: "Te entiendo, Karen. Te puedo dejar hasta 5 % de descuento. ¿Te armo la cotización?" }] });
    const r = await dentro.pedir(peticion({ zona: ZONA }));
    expect(r.cuerpo.texto).toBe("Te entiendo, Karen. Te puedo dejar hasta 5 % de descuento. ¿Te armo la cotización?");
    expect(r.cuerpo.avisos).toEqual([]);

    const demas = montar({ pasos: [{ texto: "Te entiendo, Karen. Te puedo dejar hasta 10 % de descuento. ¿Te armo la cotización?" }] });
    const r2 = await demas.pedir(peticion({ zona: ZONA }));
    expect(r2.cuerpo.texto).toBe("Te entiendo, Karen. ¿Te armo la cotización?");

    const sinTope = montar({ pasos: [{ texto: "Te entiendo, Karen. Te puedo dejar hasta 5 % de descuento. ¿Te armo la cotización?" }] });
    const r3 = await sinTope.pedir(peticion({ zona: { ...ZONA, descuento_max_pct: null } }));
    expect(r3.cuerpo.texto).toBe("Te entiendo, Karen. ¿Te armo la cotización?");

    const sinZona = montar({ pasos: [{ texto: "Te entiendo, Karen. Te puedo dejar hasta 5 % de descuento. ¿Te armo la cotización?" }] });
    const r4 = await sinZona.pedir(peticion());
    expect(r4.cuerpo.texto).toBe("Te entiendo, Karen. ¿Te armo la cotización?");
  });

  it("nunca da un pago por confirmado ni inventa urgencia; la herramienta de existencias sí respalda «quedan 2»", async () => {
    const m = montar({ pasos: [{ texto: "Gracias, Karen. Tu pago ya está confirmado. La oferta es solo hoy. ¿Te armo la cotización?" }] });
    const r = await m.pedir(peticion({ zona: ZONA }));
    expect(r.cuerpo.texto).toBe("Gracias, Karen. ¿Te armo la cotización?");
    expect(r.cuerpo.avisos).toHaveLength(2);

    const stock = montar({ pasos: [{ llamadas: [{ nombre: "ver_producto", args: { codigo: "SOFA-3P-002" } }] }, { texto: "Del sofá Roma quedan 2, Karen. ¿Te armo la cotización?" }] });
    stock.odoo.manejadores.ver_producto = () => ({ producto: { codigo: "SOFA-3P-002", nombre: "Sofá de 3 puestos Roma", precio: 799.5, mas_itbms: true, disponibilidad: "pocas", existencias: 2 } });
    const r2 = await stock.pedir(peticion({ zona: ZONA }));
    expect(r2.cuerpo.texto).toBe("Del sofá Roma quedan 2, Karen. ¿Te armo la cotización?");
    const sinZona = montar({ pasos: [{ llamadas: [{ nombre: "ver_producto", args: { codigo: "SOFA-3P-002" } }] }, { texto: "Del sofá Roma quedan 2, Karen. ¿Te armo la cotización?" }] });
    sinZona.odoo.manejadores.ver_producto = stock.odoo.manejadores.ver_producto;
    const r3 = await sinZona.pedir(peticion());
    expect(r3.cuerpo.texto).toBe("¿Te armo la cotización?");
  });

  it("las tres versiones siguen las reglas de la Zona (una sola llamada)", async () => {
    const m = montar({
      pasos: [
        {
          texto: `[SUAVE]\nBuenos días, soy Hillary de D'CASA. Te entiendo, Karen. Si quieres, te dejo la cotización para que la veas con calma.\n[MEDIO]\nBuenos días, soy Hillary de D'CASA. Te entiendo, Karen. ¿Qué te frena más: el precio o la medida?\n[DIRECTO]\nBuenos días, soy Hillary de D'CASA. Te puedo dejar hasta 5 % de descuento, Karen. Te armo la cotización ya, ¿te la preparo?`,
        },
      ],
    });
    const r = await m.pedir(peticion({ versiones: true, estado: { zona: ZONA } }));
    expect(r.status).toBe(200);
    expect(m.guion.doGenerateCalls).toHaveLength(1);
    expect(r.cuerpo.versiones).toHaveLength(3);
    expect(r.cuerpo.versiones[2].texto).toContain("hasta 5 % de descuento");
    const [visto] = m.guion.prompts();
    expect(visto).toContain("<modo_zona>");
    expect(visto).toContain("<formato_de_versiones>");
    expect(visto).toContain("Redacta ahora las tres versiones");
  });

  it("el prompt de la Zona para el borrador no trae ninguna cifra de negocio", () => {
    expect(BLOQUE_ZONA_BORRADOR).not.toMatch(/\$\s?\d|\d\s?%/);
    const cfg = normalizarConfig(CONFIG_POR_DEFECTO);
    const p = validarPeticion(peticion({ zona: ZONA, versiones: true })) as PeticionSugerir;
    expect(promptDelBorrador(cfg, p)).not.toMatch(/\$\s?\d|\d+\s?%|\d+ puntos/);
  });

  it("copiar una frase que el prompt manda decir (la verdad sobre ser un asistente) no cuenta como filtrar el prompt", async () => {
    const m = montar({ pasos: [{ texto: "Soy el asistente virtual de D'CASA y te escribo en nombre del equipo. ¿Te armo la cotización?" }] });
    const r = await m.pedir(peticion({ zona: ZONA }));
    expect(r.cuerpo.texto).toBe("Soy el asistente virtual de D'CASA y te escribo en nombre del equipo. ¿Te armo la cotización?");
    expect(r.cuerpo.avisos).toEqual([]);
  });
});

describe("por HTTP", () => {
  const envConGlobal = {
    GLOBAL: { idFromName: (n: string) => n, get: () => ({ gastoMes: async () => ({ usd: 0 }), registrarGasto: async () => {}, guardarSalud: async () => {} }) },
    JUAN_WORKER_TOKEN: TOKEN_WORKER,
  } as unknown as Env;
  const req = (cuerpo: unknown) => new Request("https://juan.example/odoo/sugerir", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(cuerpo) });

  it("`versiones: true` y `zona` llegan hasta el modelo por la ruta de siempre", async () => {
    const m = montar();
    const res = await manejarSugerir(req(peticion({ versiones: true, zona: ZONA })), envConGlobal, { ahora: () => AHORA }, m.deps);
    expect(res.status).toBe(200);
    const j = (await res.json()) as Record<string, any>;
    expect(j.ok).toBe(true);
    expect(j.versiones).toHaveLength(3);
    expect(res.headers.get("cache-control")).toBe("no-store");
    expect(m.guion.prompts()[0]).toContain("<modo_zona>");
  });
});

describe("el primer mensaje de seguimiento (envío masivo de la Zona, 2026-12-14): cálido, concreto y con una sola pregunta", () => {
  it("`primer_mensaje` solo vale con true", () => {
    expect((validarPeticion(peticion()) as PeticionSugerir).primerMensaje).toBeUndefined();
    expect((validarPeticion(peticion({ primer_mensaje: true })) as PeticionSugerir).primerMensaje).toBe(true);
    for (const raro of ["true", 1, null, {}]) expect((validarPeticion(peticion({ primer_mensaje: raro })) as PeticionSugerir).primerMensaje, String(raro)).toBeUndefined();
  });

  it("con él, el prompt pide saludo con su nombre de verdad, lo que preguntó en concreto y UNA pregunta, sin presión ni cifras", () => {
    const cfg = normalizarConfig(CONFIG_POR_DEFECTO);
    const con = promptDelBorrador(cfg, validarPeticion(peticion({ zona: ZONA, versiones: true, primer_mensaje: true })) as PeticionSugerir);
    const sin = promptDelBorrador(cfg, validarPeticion(peticion({ zona: ZONA, versiones: true })) as PeticionSugerir);
    expect(con).toContain("<primer_mensaje>");
    expect(sin).not.toContain("<primer_mensaje>");
    expect(BLOQUE_PRIMER_MENSAJE).toContain("con su nombre de pila si el contexto lo trae y parece un nombre de verdad");
    expect(BLOQUE_PRIMER_MENSAJE).toContain("nombra en concreto lo que preguntó o le interesó");
    expect(BLOQUE_PRIMER_MENSAJE).toContain("UNA sola pregunta");
    expect(BLOQUE_PRIMER_MENSAJE).toContain("sin «remate»");
    expect(BLOQUE_PRIMER_MENSAJE).toContain("sin precios ni ofertas que no traiga una herramienta");
    expect(BLOQUE_PRIMER_MENSAJE).toContain("Nunca voseo");
    // Va antes del formato de las versiones (que siempre cierra el prompt) y no trae ninguna cifra de negocio.
    expect(con.indexOf("<primer_mensaje>")).toBeLessThan(con.indexOf("<formato_de_versiones>"));
    expect(BLOQUE_PRIMER_MENSAJE).not.toMatch(/\$\s?\d|\d\s?%/);
  });

  it("le llega al modelo cuando Odoo lo pide", async () => {
    const m = montar();
    await m.pedir(peticion({ zona: ZONA, primer_mensaje: true }));
    expect(m.guion.prompts()[0]).toContain("<primer_mensaje>");
  });
});
