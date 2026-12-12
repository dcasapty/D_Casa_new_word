/**
 * Piloto de la API oficial (2026-12-11): el Durable Object manda una plantilla de Meta (`enviarPlantilla`) y la ruta `/odoo/plantilla` la pide.
 * Odoo decide si toca mandarla; aquí se prueba que se mande UNA vez, que no calle a Juan, que la historia sepa qué se le dijo al cliente y que
 * lo que falla no deje rastro. Nunca se le habla a Meta: el canal es un doble.
 */
import { describe, expect, it } from "vitest";
import type { Env } from "../../src/env";
import { CONFIG_POR_DEFECTO, normalizarConfig } from "../../src/config";
import { EnvioRechazadoError, type AdaptadorCanal, type CanalId } from "../../src/canales/tipos";
import { Conversacion } from "../../src/motor/do";
import { manejar, type ConversacionApi, type DepsRutas } from "../../src/rutas";
import { CanalFalso } from "../helpers/canalFalso";
import { crearMundo } from "../helpers/mundo";

const SOLICITUD = { canal: "whatsapp_cloud" as const, id_externo: "50760261919", plantilla: { nombre: "seguimiento_interes", idioma: "es", variables: ["Karen", "Hillary", "Cama King Roma"] }, texto: "Hola Karen, soy Hillary de D'CASA. Vi que te interesó Cama King Roma." };

// El canal oficial viene apagado de fábrica en Odoo: para que Juan conteste en la prueba se enciende, como en las demás pruebas del canal.
const ENCENDIDO = { canales_activos: { whatsapp_cloud: true } };

function mundoOficial() {
  const m = crearMundo({ canal: "whatsapp_cloud", config: ENCENDIDO });
  m.canal.cap = { ...m.canal.cap, ventana24h: true, plantillas: true };
  return m;
}

describe("enviarPlantilla (el Durable Object)", () => {
  it("la manda por el canal con su nombre, idioma y variables, y devuelve el id y la parte para las palomitas", async () => {
    const m = mundoOficial();
    const r = await m.motor.enviarPlantilla({ id_envio: "odoo-p1", ...SOLICITUD });
    expect(m.canal.plantillas).toEqual([{ para: "50760261919", ...SOLICITUD.plantilla }]);
    expect(r).toEqual({ ok: true, id_mensaje: "m1", partes: [{ id_canal: "m1", tipo: "texto", texto: SOLICITUD.texto }] });
    // No salió ningún texto libre: una plantilla no es una burbuja.
    expect(m.canal.textos).toEqual([]);
  });

  it("queda en la historia con lo que el cliente vio: cuando conteste «sí», Juan sabe de qué le hablaron", async () => {
    const m = mundoOficial();
    await m.motor.enviarPlantilla({ id_envio: "odoo-p1", ...SOLICITUD });
    const filas = m.motor.mensajes.ultimos(5);
    expect(filas.map((f) => [f.rol, f.texto])).toEqual([["vendedora", SOLICITUD.texto]]);
  });

  it("sin el texto, la historia dice qué plantilla salió (nunca queda vacía)", async () => {
    const m = mundoOficial();
    await m.motor.enviarPlantilla({ id_envio: "odoo-p2", canal: SOLICITUD.canal, id_externo: SOLICITUD.id_externo, plantilla: SOLICITUD.plantilla });
    expect(m.motor.mensajes.ultimos(5).map((f) => f.texto)).toEqual(["[Plantilla enviada: seguimiento_interes]"]);
  });

  it("el mismo id_envio sale UNA sola vez (Odoo reintenta si no oyó la respuesta): no se cobra dos veces", async () => {
    const m = mundoOficial();
    const a = await m.motor.enviarPlantilla({ id_envio: "odoo-p1", ...SOLICITUD });
    const b = await m.motor.enviarPlantilla({ id_envio: "odoo-p1", ...SOLICITUD });
    expect(m.canal.plantillas).toHaveLength(1);
    expect(a.ok).toBe(true);
    expect(b).toMatchObject({ ok: true, id_mensaje: "m1", repetido: true });
    expect(m.motor.mensajes.ultimos(5)).toHaveLength(1);
  });

  it("otro id_envio sale otra vez", async () => {
    const m = mundoOficial();
    await m.motor.enviarPlantilla({ id_envio: "odoo-p1", ...SOLICITUD });
    await m.motor.enviarPlantilla({ id_envio: "odoo-p2", ...SOLICITUD });
    expect(m.canal.plantillas).toHaveLength(2);
  });

  it("si el mismo envío todavía está saliendo, el reintento espera (no sale por segunda vez)", async () => {
    const m = mundoOficial();
    let abrir!: () => void;
    m.canal.puerta = new Promise<void>((r) => (abrir = r));
    const primero = m.motor.enviarPlantilla({ id_envio: "odoo-lento", ...SOLICITUD });
    await Promise.resolve();
    await expect(m.motor.enviarPlantilla({ id_envio: "odoo-lento", ...SOLICITUD })).rejects.toThrow(/ya se está enviando/);
    abrir();
    await primero;
    expect(m.canal.plantillas).toHaveLength(1);
  });

  it("NO calla a Juan (la plantilla no es una vendedora que tomó la conversación): cuando el cliente contesta, Juan responde", async () => {
    const m = mundoOficial();
    m.guion([{ texto: "Claro, te cuento." }]);
    await m.motor.enviarPlantilla({ id_envio: "odoo-p1", ...SOLICITUD });
    await m.conversar("sí, dime");
    expect(m.canal.textos.join(" ")).toContain("Claro, te cuento.");
  });

  it("un fallo del momento no deja rastro (Odoo reintenta con la misma llave y sale); no queda nada en la historia", async () => {
    const m = mundoOficial();
    m.canal.fallaPlantilla = new Error("whatsapp cloud 500: caído (código ?)");
    await expect(m.motor.enviarPlantilla({ id_envio: "odoo-fallo", ...SOLICITUD })).rejects.toThrow(/caído/);
    expect(m.canal.plantillas).toEqual([]);
    expect(m.motor.mensajes.ultimos(5)).toEqual([]);
    expect(m.motor.kv.texto("ide:odoo-fallo")).toBeNull();
    m.canal.fallaPlantilla = null;
    await m.motor.enviarPlantilla({ id_envio: "odoo-fallo", ...SOLICITUD });
    expect(m.canal.plantillas).toHaveLength(1);
  });

  it("un rechazo definitivo de Meta vuelve como resultado (no se lanza: el RPC del Durable Object le quita la clase a un error) y no deja rastro", async () => {
    const m = mundoOficial();
    m.canal.fallaPlantilla = new EnvioRechazadoError("whatsapp cloud 400: template does not exist (código 132001)", 132001);
    const r = await m.motor.enviarPlantilla({ id_envio: "odoo-rechazo", ...SOLICITUD });
    expect(r).toEqual({ ok: false, rechazada: true, error: "whatsapp cloud 400: template does not exist (código 132001)", codigo: 132001 });
    expect(m.motor.mensajes.ultimos(5)).toEqual([]);
    expect(m.motor.kv.texto("ide:odoo-rechazo")).toBeNull();
  });

  it("el Durable Object de verdad expone enviarPlantilla por RPC (sin este método la ruta contestaría 501 en producción)", () => {
    expect(typeof Conversacion.prototype.enviarPlantilla).toBe("function");
    expect(typeof Conversacion.prototype.enviarVendedora).toBe("function");
  });

  it("un canal que no manda plantillas (Telegram, WhatsApp por QR) no manda nada", async () => {
    const m = crearMundo({ canal: "whatsapp_qr" });
    await expect(m.motor.enviarPlantilla({ id_envio: "odoo-qr", ...SOLICITUD, canal: "whatsapp_qr" })).rejects.toThrow(/no manda plantillas/);
    expect(m.canal.plantillas).toEqual([]);
    const sin = mundoOficial();
    sin.canal.sinPlantillas();
    await expect(sin.motor.enviarPlantilla({ id_envio: "odoo-x", ...SOLICITUD })).rejects.toThrow(/no manda plantillas/);
  });

  it("el objeto nace sin identidad (el cliente escribió hace días y el objeto se purgó): la ruta le da el canal y el cliente, como en /odoo/enviar", async () => {
    const m = mundoOficial();
    expect(m.motor.kv.texto("canal")).toBeNull();
    await m.motor.enviarPlantilla({ id_envio: "odoo-p1", ...SOLICITUD });
    expect(m.motor.kv.texto("canal")).toBe("whatsapp_cloud");
    expect(m.canal.plantillas[0].para).toBe("50760261919");
  });

  it("sin identidad y sin que la ruta la dé: error claro (no manda a ciegas)", async () => {
    const m = mundoOficial();
    await expect(m.motor.enviarPlantilla({ id_envio: "odoo-p1", plantilla: SOLICITUD.plantilla })).rejects.toThrow(/no hay adaptador/);
    expect(m.canal.plantillas).toEqual([]);
  });
});

// ── La ruta ──────────────────────────────────────────────────────────────────────────────────────────────────

const TOKEN_WORKER = "token-del-worker-de-prueba-0123456789";
const deOdoo = { authorization: `Bearer ${TOKEN_WORKER}` };
const post = (cuerpo: unknown, cab: Record<string, string> = deOdoo) =>
  new Request("https://juan.example/odoo/plantilla", { method: "POST", headers: { "content-type": "application/json", ...cab }, body: JSON.stringify(cuerpo) });

class ConversacionDoble {
  plantillas: unknown[] = [];
  /** Un fallo del momento: la conversación lanza. */
  falla: Error | null = null;
  /** Un rechazo definitivo de Meta: la conversación lo devuelve como resultado. */
  rechazo: { ok: false; rechazada: true; error: string; codigo?: number } | null = null;
  async enviarPlantilla(s: unknown) {
    if (this.falla) throw this.falla;
    if (this.rechazo) return this.rechazo;
    this.plantillas.push(s);
    return { ok: true as const, id_mensaje: "wamid.1" };
  }
}

function montar(adaptador: AdaptadorCanal = new CanalFalso("whatsapp_cloud")) {
  const conv = new ConversacionDoble();
  const deps: DepsRutas = {
    adaptadores: [adaptador],
    config: async () => normalizarConfig({ ...CONFIG_POR_DEFECTO }),
    conversacion: (_c: CanalId, _id: string) => conv as unknown as ConversacionApi,
    gastoMes: async () => 0,
    ahora: () => Date.UTC(2026, 11, 11, 15, 0),
    esperarDespues: () => {},
  };
  return { conv, pedir: (req: Request, env: Env = { JUAN_WORKER_TOKEN: TOKEN_WORKER, JUAN_ODOO_TOKEN: "x" } as unknown as Env) => manejar(req, env, deps) };
}

const cuerpo = { canal: "whatsapp_cloud", id_externo: "50760261919", id_envio: "odoo-abc", texto: SOLICITUD.texto, plantilla: SOLICITUD.plantilla };

function canalConPlantillas() {
  const c = new CanalFalso("whatsapp_cloud");
  c.cap = { ...c.cap, ventana24h: true, plantillas: true };
  return c;
}

describe("POST /odoo/plantilla", () => {
  it("con el token, pasa la plantilla ya limpia a la conversación de ese cliente", async () => {
    const m = montar(canalConPlantillas());
    const res = await m.pedir(post({ ...cuerpo, plantilla: { ...cuerpo.plantilla, variables: ["Karen\n", " Hillary ", "Cama  King"] } }));
    expect([res.status, await res.json()]).toEqual([200, { ok: true, id_mensaje: "wamid.1" }]);
    expect(m.conv.plantillas).toEqual([{ id_envio: "odoo-abc", canal: "whatsapp_cloud", id_externo: "50760261919", plantilla: { nombre: "seguimiento_interes", idioma: "es", variables: ["Karen", "Hillary", "Cama King"] }, texto: SOLICITUD.texto }]);
  });

  it("sin token o con uno equivocado: 401 y no se toca nada", async () => {
    const m = montar(canalConPlantillas());
    expect((await m.pedir(post(cuerpo, {}))).status).toBe(401);
    expect((await m.pedir(post(cuerpo, { authorization: "Bearer otro" }))).status).toBe(401);
    expect(m.conv.plantillas).toEqual([]);
  });

  it("valida el pedido con 400 y mensajes claros (nada llega a la conversación)", async () => {
    const m = montar(canalConPlantillas());
    const casos: [unknown, RegExp][] = [
      [{ ...cuerpo, plantilla: undefined }, /plantilla/],
      [{ ...cuerpo, plantilla: "seguimiento" }, /plantilla/],
      [{ ...cuerpo, plantilla: { ...cuerpo.plantilla, nombre: "Con Espacios" } }, /nombre/],
      [{ ...cuerpo, plantilla: { ...cuerpo.plantilla, idioma: "español" } }, /idioma/],
      [{ ...cuerpo, plantilla: { ...cuerpo.plantilla, variables: ["Karen", "", "Cama"] } }, /variable 2/],
      [{ ...cuerpo, plantilla: { ...cuerpo.plantilla, variables: "Karen" } }, /variables/],
      [{ ...cuerpo, id_envio: "con espacios" }, /id_envio/],
      [{ ...cuerpo, canal: "tiktok" }, /canal/],
      [{ ...cuerpo, id_externo: "  " }, /id_externo/],
    ];
    for (const [c, patron] of casos) {
      const res = await m.pedir(post(c));
      expect(res.status, JSON.stringify(c)).toBe(400);
      expect((await res.json<any>()).error).toMatch(patron);
    }
    expect(m.conv.plantillas).toEqual([]);
  });

  it("un canal que no manda plantillas: 400 (no se intenta)", async () => {
    const sin = new CanalFalso("whatsapp_cloud").sinPlantillas();
    const m = montar(sin);
    const res = await m.pedir(post(cuerpo));
    expect(res.status).toBe(400);
    expect((await res.json<any>()).error).toMatch(/no manda plantillas/);
    expect(m.conv.plantillas).toEqual([]);
    // Y una capacidad apagada también.
    const apagado = new CanalFalso("whatsapp_cloud");
    expect((await montar(apagado).pedir(post(cuerpo))).status).toBe(400);
  });

  it("un rechazo definitivo de Meta sale 422 con el motivo: Odoo lo marca «No se pudo enviar» y no lo reintenta", async () => {
    const m = montar(canalConPlantillas());
    m.conv.rechazo = { ok: false, rechazada: true, error: "whatsapp cloud 400: Template name does not exist (código 132001)", codigo: 132001 };
    const res = await m.pedir(post(cuerpo));
    expect(res.status).toBe(422);
    expect((await res.json<any>()).error).toMatch(/132001/);
  });

  it("cualquier otro fallo (Meta caído, sin red) sale 502: Odoo lo reintenta con la misma llave", async () => {
    const m = montar(canalConPlantillas());
    m.conv.falla = new Error("whatsapp cloud 500: caído (código ?)");
    const res = await m.pedir(post(cuerpo));
    expect(res.status).toBe(502);
  });

  it("solo POST", async () => {
    const m = montar(canalConPlantillas());
    const res = await m.pedir(new Request("https://juan.example/odoo/plantilla", { headers: deOdoo }));
    expect(res.status).toBe(405);
  });
});
