/**
 * El WhatsApp interno (docs/WHATSAPP_INTERNO.md): lo que escribe un trabajador por el QR va a Odoo y nunca a Juan; un aviso no queda en
 * la memoria del modelo; con «Solo interno» Juan no le escribe a nadie de afuera. Con los interruptores apagados, todo como siempre.
 */
import { describe, expect, it, vi } from "vitest";
import type { Env } from "../src/env";
import { CONFIG_POR_DEFECTO, esTrabajador, normalizarConfig, vedadoPorSoloInterno } from "../src/config";
import { crearWhatsappQr } from "../src/canales/whatsappQr";
import type { Entrante } from "../src/canales/tipos";
import type { CuerpoInterno } from "../src/odoo/cliente";
import { manejar, type ConversacionApi, type DepsRutas } from "../src/rutas";
import { crearMundo } from "./helpers/mundo";

const WA_TOKEN = "token-del-puente-de-prueba-0123456789";
const TOKEN_WORKER = "token-del-worker-de-prueba-0123456789";
const env = { WA_TOKEN, JUAN_WORKER_TOKEN: TOKEN_WORKER, PUENTE: {} } as unknown as Env;
const TRABAJADOR = "50760000001";
const CLIENTE = "50760000002";
const encendido = (solo_interno = false) => ({ qr_interno: { activo: true, solo_interno, numeros: [TRABAJADOR] } });

function montar(config: Record<string, unknown> = {}, odoo: { interno?: boolean; falla?: boolean } = {}) {
  const ingestados: Entrante[] = [];
  const enviados: Record<string, unknown>[] = [];
  const internos: CuerpoInterno[] = [];
  const deps: DepsRutas = {
    adaptadores: [crearWhatsappQr({ fetch: async () => new Response("{}") })],
    config: async () => normalizarConfig(config),
    conversacion: () =>
      ({
        ingest: async (e: Entrante) => (ingestados.push(e), { ok: true, accion: "en_espera" }),
        enviarVendedora: async (s: Record<string, unknown>) => (enviados.push(s), { ok: true, id_mensaje: "m1" }),
      }) as unknown as ConversacionApi,
    gastoMes: async () => 0,
    ahora: () => 0,
    esperarDespues: () => {},
    interno: async (c) => {
      if (odoo.falla) throw new Error("Odoo caído");
      internos.push(c);
      return odoo.interno ?? true;
    },
  };
  const hook = (extra: Record<string, unknown> = {}) =>
    manejar(
      new Request("https://juan.example/webhooks/whatsapp-qr", {
        method: "POST",
        headers: { "content-type": "application/json", "x-wa-token": WA_TOKEN },
        body: JSON.stringify({ id_mensaje: "3EB0A1", de: `${TRABAJADOR}@s.whatsapp.net`, tipo: "texto", texto: "1", ts: 1_790_000_000, propio: false, ...extra }),
      }),
      env,
      deps,
    );
  return { ingestados, enviados, internos, hook, deps };
}

describe("lo que escribe un trabajador", () => {
  it("va a Odoo y no a Juan", async () => {
    const m = montar(encendido());
    expect((await m.hook()).status).toBe(200);
    expect(m.ingestados).toEqual([]);
    expect(m.internos).toEqual([{ id_externo: TRABAJADOR, id_mensaje: "3EB0A1", tipo: "texto", texto: "1", propio: false, reenviado: false, ts: new Date(1_790_000_000_000).toISOString() }]);
  });

  it("apagado, sigue el camino de siempre", async () => {
    for (const config of [{}, { qr_interno: null }, { qr_interno: { activo: false, numeros: [TRABAJADOR] } }]) {
      const m = montar(config);
      await m.hook();
      expect(m.ingestados).toHaveLength(1);
      expect(m.internos).toEqual([]);
    }
  });

  it("un cliente sigue con Juan, aunque su número termine igual", async () => {
    const m = montar(encendido());
    for (const de of [`${CLIENTE}@s.whatsapp.net`, "60000001@s.whatsapp.net", "150760000001@s.whatsapp.net", "50760000001@lid", "150760000001@lid"]) await m.hook({ de, id_mensaje: de });
    expect(m.internos).toEqual([]);
    expect(m.ingestados).toHaveLength(5);
  });

  it("un grupo no es de nadie", async () => {
    const m = montar(encendido());
    expect((await m.hook({ de: `${TRABAJADOR}-123456@g.us` })).status).toBe(200);
    expect([m.internos, m.ingestados]).toEqual([[], []]);
  });

  it("si Odoo no contesta: 500 para que el puente lo repita, y nunca le cae a Juan", async () => {
    const m = montar(encendido(), { falla: true });
    const err = vi.spyOn(console, "error").mockImplementation(() => {});
    expect((await m.hook()).status).toBe(500);
    err.mockRestore();
    expect(m.ingestados).toEqual([]);
  });

  it("si Odoo dice que ya no es de un trabajador, sigue con Juan", async () => {
    const m = montar(encendido(), { interno: false });
    await m.hook();
    expect(m.ingestados).toHaveLength(1);
  });

  it("una foto con «1» llega como archivo y sin la foto; lo propio y lo reenviado, marcados", async () => {
    const m = montar(encendido());
    await m.hook({ tipo: "imagen", medio: { base64: "/9j/AAAA", mime: "image/jpeg", nombre: "a.jpg" } });
    await m.hook({ propio: true });
    await m.hook({ reenviado: true });
    expect(m.internos.map((c) => [c.tipo, c.propio, c.reenviado])).toEqual([["archivo", false, false], ["texto", true, false], ["texto", false, true]]);
    expect(JSON.stringify(m.internos)).not.toContain("9j");
  });
});

describe("la configuración", () => {
  it("solo acepta números completos y compara entero", () => {
    const cfg = normalizarConfig({ qr_interno: { activo: true, solo_interno: true, numeros: [TRABAJADOR, "60000001", "x@lid", 5, "+50760000009"] } });
    expect(cfg.qr_interno).toEqual({ numeros: [TRABAJADOR], solo_interno: true });
    expect(esTrabajador(cfg, "whatsapp_cloud", TRABAJADOR)).toBe(false);
    expect([vedadoPorSoloInterno(cfg, "whatsapp_qr", CLIENTE), vedadoPorSoloInterno(cfg, "whatsapp_qr", TRABAJADOR), vedadoPorSoloInterno(cfg, "whatsapp_cloud", CLIENTE)]).toEqual([true, false, false]);
    expect(normalizarConfig({}).qr_interno).toBeNull();
  });
});

describe("un aviso a un trabajador", () => {
  const enviar = (deps: DepsRutas, extra: Record<string, unknown>) =>
    manejar(
      new Request("https://juan.example/odoo/enviar", {
        method: "POST",
        headers: { "content-type": "application/json", authorization: `Bearer ${TOKEN_WORKER}` },
        body: JSON.stringify({ canal: "whatsapp_qr", id_externo: TRABAJADOR, texto: "Hola", id_envio: "interno-1", ...extra }),
      }),
      env,
      deps,
    );

  it("la ruta lo marca solo si Odoo lo dice", async () => {
    const m = montar();
    await enviar(m.deps, { interno: true, autor: "bot" });
    await enviar(m.deps, {});
    expect(m.enviados.map((s) => s.interno)).toEqual([true, undefined]);
  });

  it("sale por el canal y no queda en la memoria que lee el modelo", async () => {
    const mundo = crearMundo({ idExterno: TRABAJADOR, config: encendido(true) });
    const aviso = { canal: "whatsapp_qr" as const, id_externo: TRABAJADOR, autor: "bot" as const, interno: true as const, id_envio: "interno-1", texto: "Marta pagó $394.50", adjuntos: [{ tipo: "imagen", url: "https://odoo.example/dcasa/adjunto/1/2/firma/c.jpg" }] };
    await mundo.motor.enviarVendedora(aviso);
    expect((await mundo.motor.enviarVendedora(aviso)).repetido).toBe(true);
    expect(mundo.canal.salidas).toHaveLength(1);
    expect(mundo.deps.sql.todos("SELECT * FROM mensajes")).toEqual([]);
    expect(JSON.stringify(mundo.deps.sql.todos("SELECT * FROM kv"))).not.toMatch(/394|firma/);
  });
});

describe("«Solo interno»", () => {
  it("Juan registra al cliente pero no le contesta ni gasta IA", async () => {
    const mundo = crearMundo({ idExterno: CLIENTE, config: encendido(true) });
    mundo.guion([{ texto: "¡Hola!" }]);
    await mundo.conversar("Hola, ¿tienen camas?");
    await mundo.conversar("quiero hablar con una persona");
    expect(mundo.canal.salidas).toEqual([]);
    expect(mundo.idsDeModelo).toEqual([]);
    expect(mundo.odoo.mensajes.filter((x) => x.autor === "cliente")).toHaveLength(2);
  });

  it("tampoco cuando salta el tope del día", async () => {
    const mundo = crearMundo({ idExterno: CLIENTE, config: encendido(true), topeDiario: 1 });
    for (const t of ["uno", "dos", "tres"]) await mundo.conversar(t);
    expect(mundo.canal.salidas).toEqual([]);
  });

  it("lo que manda Odoo (el enlace al oficial) sí sale: Odoo ya lo revisó", async () => {
    const mundo = crearMundo({ idExterno: CLIENTE, config: encendido(true) });
    await mundo.motor.enviarVendedora({ canal: "whatsapp_qr", id_externo: CLIENTE, autor: "bot", texto: "Escríbenos al oficial" });
    expect(mundo.canal.salidas).toHaveLength(1);
  });

  it("con «WhatsApp interno» solo, un cliente recibe su respuesta de siempre", async () => {
    const mundo = crearMundo({ idExterno: CLIENTE, config: encendido(false) });
    mundo.guion([{ texto: "¡Hola! Sí tenemos." }]);
    await mundo.conversar("Hola");
    expect(mundo.canal.salidas.length).toBeGreaterThan(0);
  });
});

describe("sin haber leído la configuración de Odoo (un Worker recién arrancado y Odoo caído)", () => {
  it("Juan no contesta por el QR, no gasta IA y contesta cuando Odoo vuelve", async () => {
    const mundo = crearMundo({ idExterno: CLIENTE, config: encendido(false) });
    const deVerdad = mundo.odoo.config.bind(mundo.odoo);
    mundo.odoo.config = async () => {
      throw new Error("Odoo reiniciando");
    };
    mundo.guion([{ texto: "¡Hola! Sí tenemos." }]);
    await mundo.conversar("Hola, ¿tienen camas?");
    await mundo.pasar(10 * 60_000);
    expect(mundo.canal.salidas).toEqual([]);
    expect(mundo.idsDeModelo).toEqual([]);
    mundo.odoo.config = deVerdad;
    await mundo.pasar(3 * 60_000);
    expect(mundo.canal.salidas).toHaveLength(1);
    await mundo.pasar(10 * 60_000);
    expect(mundo.canal.salidas).toHaveLength(1);
  });

  it("si resulta que era «Solo interno», no le escribe nunca, y pedir una persona tampoco se escapa", async () => {
    const mundo = crearMundo({ idExterno: CLIENTE, config: encendido(true) });
    const deVerdad = mundo.odoo.config.bind(mundo.odoo);
    mundo.odoo.config = async () => {
      throw new Error("Odoo reiniciando");
    };
    await mundo.conversar("Hola, ¿tienen camas?");
    await mundo.conversar("quiero hablar con una persona");
    mundo.odoo.config = deVerdad;
    await mundo.pasar(10 * 60_000);
    expect(mundo.canal.salidas).toEqual([]);
    expect(mundo.odoo.mensajes.filter((x) => x.autor === "cliente")).toHaveLength(2);
  });

  it("por otro canal contesta como siempre", async () => {
    const mundo = crearMundo({ canal: "telegram", idExterno: "123" });
    mundo.odoo.config = async () => {
      throw new Error("Odoo reiniciando");
    };
    mundo.guion([{ texto: "¡Hola! Sí tenemos." }]);
    await mundo.conversar("Hola");
    expect(mundo.canal.salidas.length).toBeGreaterThan(0);
  });

  it("el puente recibe un 500 y lo entrega otra vez: el «1» de un trabajador no le cae a Juan", async () => {
    const m = montar();
    m.deps.config = async () => CONFIG_POR_DEFECTO;
    const err = vi.spyOn(console, "error").mockImplementation(() => {});
    expect((await m.hook()).status).toBe(500);
    err.mockRestore();
    expect([m.ingestados, m.internos]).toEqual([[], []]);
  });
});
