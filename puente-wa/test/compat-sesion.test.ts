import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { sqlDePrueba } from "./ayuda/sql";
import { crearCtx, jsonResp } from "./ayuda/contenedor-falso";

vi.mock("@cloudflare/containers", async () => {
  const m = await import("./ayuda/contenedor-falso");
  return { Container: m.ContenedorBase };
});

import { crearAlmacen, iniciarEsquema } from "../src/almacen";
import { crearCifrador } from "../src/cifrado";
import { PuenteWa } from "../src/puente-do";

// LO MÁS IMPORTANTE de desplegar esta versión sobre un puente que YA tiene una sesión de WhatsApp vinculada: que esa
// sesión guardada (en el SQLite del Durable Object) siga siendo legible y NO haya que escanear el QR otra vez.
//
// Se arma un Durable Object «de antes» —el esquema de tablas, la sesión cifrada, el diario y la época tal como los dejaba la
// versión anterior— y se le pone encima el código nuevo.

const TOKEN = "token-de-prueba-0123456789-abcdefghij";
const CLAVE = "clave-de-prueba-para-la-sesion-0123456789";
const T0 = Date.UTC(2026, 11, 10, 15, 0, 0);

/** Las sentencias de `iniciarEsquema` de la versión ANTERIOR (sin las tablas nuevas), tal cual estaban. */
const ESQUEMA_VIEJO = [
  `CREATE TABLE IF NOT EXISTS wa_auth (
       clave TEXT PRIMARY KEY, valor TEXT NOT NULL, actualizado_en INTEGER NOT NULL)`,
  `CREATE INDEX IF NOT EXISTS idx_wa_auth_actualizado ON wa_auth (actualizado_en)`,
  `CREATE TABLE IF NOT EXISTS wa_copias (
       copia TEXT NOT NULL, clave TEXT NOT NULL, valor TEXT NOT NULL, actualizado_en INTEGER NOT NULL,
       PRIMARY KEY (copia, clave))`,
  `CREATE TABLE IF NOT EXISTS wa_copias_meta (
       copia TEXT PRIMARY KEY, creada_en INTEGER NOT NULL, filas INTEGER NOT NULL)`,
  `CREATE TABLE IF NOT EXISTS wa_envios (
       id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER NOT NULL, para TEXT NOT NULL, frio INTEGER NOT NULL DEFAULT 0)`,
  `CREATE INDEX IF NOT EXISTS idx_wa_envios_ts ON wa_envios (ts)`,
  `CREATE TABLE IF NOT EXISTS wa_enviados (id TEXT PRIMARY KEY, ts INTEGER NOT NULL)`,
  `CREATE TABLE IF NOT EXISTS wa_contactos (celular TEXT PRIMARY KEY, ultimo_entrante INTEGER NOT NULL)`,
  `CREATE TABLE IF NOT EXISTS wa_pendientes (
       id INTEGER PRIMARY KEY AUTOINCREMENT, creado_en INTEGER NOT NULL,
       intentos INTEGER NOT NULL DEFAULT 0, cuerpo TEXT NOT NULL)`,
];

/** El diario como lo dejaba la versión anterior: sin ninguno de los campos nuevos. */
const DIARIO_VIEJO = {
  arrancadoEn: "2026-12-03T10:00:00.000Z",
  latidos: 5000,
  arranquesContenedor: 3,
  ultimoArranque: "2026-12-09T08:00:00.000Z",
  ultimaMuerteVista: "2026-12-09T07:59:00.000Z",
  ultimoLatidoEn: T0 - 30_000,
  desconectadoSeguidos: 0,
  ultimaConexionVista: "2026-12-10T14:59:30.000Z",
  sinConexionDesde: null,
  reiniciosForzados: 1,
  reiniciosSeguidos: 0,
  ultimoFalloDelLatido: null,
  ultimaSalida: "código 0 · exit",
  avisoActivo: false,
  ultimoAvisoEn: null,
  ultimoAvisoTipo: null,
  ultimaCopiaEn: T0 - 3 * 3600_000,
  ultimaCopiaR2: null,
  ultimoFalloDeCopia: null,
};

const CREDS = JSON.stringify({ registrationId: 4242, me: { id: "50760269999:3@s.whatsapp.net" }, nextPreKeyId: 813, firstUnuploadedPreKeyId: 813, noiseKey: "SECRETO-DE-PRUEBA" });

/** Un Durable Object que ya tenía una sesión vinculada, guardada por la versión anterior. */
async function duroDeAntes() {
  const bd = sqlDePrueba();
  for (const s of ESQUEMA_VIEJO) bd.sql.exec(s);
  const reloj = { t: T0 - 30 * 60_000 };
  const viejo = crearAlmacen({ sql: bd.sql, transaccion: bd.transaccion, cifrador: await crearCifrador(CLAVE), ahora: () => reloj.t });
  await viejo.set("creds", CREDS);
  await viejo.lote({
    escribir: {
      "session-50760261919.0": "SESION-1",
      "identity-key-50760261919": "IDENTIDAD-1",
      "lid-mapping-987654321098765": "LID-1",
      "app-state-sync-key-AAAA": "APPSTATE-1",
      ...Object.fromEntries(Array.from({ length: 812 }, (_, i) => [`pre-key-${i + 1}`, `PK-${i + 1}`])),
    },
  });
  viejo.copiar(); // la copia diaria de la versión anterior
  viejo.marcarEntrante("50760261919");
  viejo.reservarEnvios("50760261919", 2, false);
  viejo.anotarEnviados(["3EB0AAAA"]);
  await viejo.encolarPendiente('{"id_mensaje":"PENDIENTE-DE-ANTES"}');
  const ctx = crearCtx(bd);
  await ctx.storage.put("epoca", 7);
  await ctx.storage.put("huellaToken", "huella-de-antes");
  await ctx.storage.put("diario", DIARIO_VIEJO);
  return { bd, ctx };
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date", "setTimeout", "clearTimeout"] });
  vi.setSystemTime(T0);
  vi.stubGlobal("fetch", vi.fn(async () => new Response("{}", { status: 200 })));
  vi.spyOn(console, "log").mockImplementation(() => {});
  vi.spyOn(console, "error").mockImplementation(() => {});
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

async function conCodigoNuevo(ctx: ReturnType<typeof crearCtx>) {
  const env: any = {
    PUENTE_ACTIVO: "on",
    PUENTE_BASE_URL: "https://dcasa-puente-wa-staging.dcasapty.workers.dev",
    WA_TOKEN: TOKEN,
    WA_SESION_CLAVE: CLAVE,
    JUAN: { fetch: vi.fn(async () => new Response("{}", { status: 200 })) },
  };
  const d = new PuenteWa(ctx as any, env) as PuenteWa & Record<string, any>;
  await Promise.all(ctx.listo);
  d.manejador = (u: URL) => (u.pathname === "/estado" ? jsonResp({ conexion: "conectada", metricas: undefined }) : jsonResp({ ok: true }));
  return d;
}

describe("la sesión guardada por la versión anterior sigue siendo legible con el código nuevo (no hay que escanear el QR)", () => {
  it("las tablas nuevas se agregan sin tocar las de siempre, y todo lo guardado se lee igual", async () => {
    const { bd } = await duroDeAntes();
    iniciarEsquema(bd.sql); // lo que corre el constructor del Durable Object nuevo
    iniciarEsquema(bd.sql); // y volver a correr no rompe nada
    const tablas = (bd.db.prepare("SELECT name FROM sqlite_master WHERE type = 'table'").all() as { name: string }[]).map((t) => t.name);
    expect(tablas).toEqual(
      expect.arrayContaining(["wa_auth", "wa_copias", "wa_copias_meta", "wa_envios", "wa_enviados", "wa_contactos", "wa_pendientes", "wa_actividad", "wa_prekeys_podadas", "wa_lectura", "wa_apartados", "wa_envios_hechos"]),
    );
    // las columnas de las tablas viejas no cambiaron (solo se agregaron tablas)
    const columnas = (t: string) => (bd.db.prepare(`PRAGMA table_info(${t})`).all() as { name: string }[]).map((c) => c.name);
    expect(columnas("wa_auth")).toEqual(["clave", "valor", "actualizado_en"]);
    expect(columnas("wa_pendientes")).toEqual(["id", "creado_en", "intentos", "cuerpo"]);

    const nuevo = crearAlmacen({ sql: bd.sql, transaccion: bd.transaccion, cifrador: await crearCifrador(CLAVE), ahora: () => T0 });
    expect(await nuevo.get("creds")).toBe(CREDS);
    expect(await nuevo.get("session-50760261919.0")).toBe("SESION-1");
    expect((await nuevo.lote({ leer: ["pre-key-1", "pre-key-812", "lid-mapping-987654321098765", "identity-key-50760261919"] })).valores).toEqual({
      "pre-key-1": "PK-1",
      "pre-key-812": "PK-812",
      "lid-mapping-987654321098765": "LID-1",
      "identity-key-50760261919": "IDENTIDAD-1",
    });
    expect(await nuevo.estadoSesion()).toMatchObject({ vinculado: true, preKeys: 812, instalacionCompleta: true });
    expect(nuevo.listarCopias()).toHaveLength(1);
    expect(nuevo.esFrio("50760261919")).toBe(false);
    expect(nuevo.enviosRecientes()).toHaveLength(2);
    expect((await nuevo.enviadosRecientes()).map((e) => e.id)).toEqual(["3EB0AAAA"]);
    expect((await nuevo.pendientes(10)).map((p) => p.cuerpo)).toEqual(['{"id_mensaje":"PENDIENTE-DE-ANTES"}']);
  });

  it("el Durable Object nuevo, con el diario y la época de antes: la sesión se sirve al contenedor, la época sigue y no se pide QR", async () => {
    const { ctx } = await duroDeAntes();
    const d = await conCodigoNuevo(ctx);
    // lo que el contenedor lee al arrancar
    expect(await d.kvGet("creds")).toBe(CREDS);
    expect(await d.kvGet("session-50760261919.0")).toBe("SESION-1");
    // el diario viejo se lee sin NaN y con los campos nuevos por defecto
    const diario = await d.diario();
    expect(diario).toMatchObject({ latidos: 5000, arranquesContenedor: 3, reiniciosForzados: 1, salidasPropias: 0, ocupadoDesde: null, ultimasMetricas: null });
    expect(diario.sordera).toMatchObject({ reinicioEn: null, reinicios: 0 });
    expect(diario.alarmas.bucle.activo).toBe(false);
    expect(diario.arranquesRecientes).toEqual([]);
    // el estado público: vinculado, sin pedir QR, con la época de antes
    const e: any = await d.estadoPublico();
    expect(e.sesion).toMatchObject({ vinculado: true, preKeys: 812, instalacionCompleta: true });
    expect(e.latido).toMatchObject({ epoca: 7, salidasPropias: 0 });
    expect(e.estado).not.toBe("necesita_qr");
    expect(e.pendientes).toBe(1);
    expect(e.pendientes_apartados).toBe(0);
  });

  it("el primer arranque tras desplegar sube la época (N+1) y el contenedor nuevo escribe sobre la MISMA sesión: sigue conectado", async () => {
    const { ctx } = await duroDeAntes();
    const d = await conCodigoNuevo(ctx);
    await d.vigilar(); // el contenedor de antes ya no existe tras el despliegue: arranca uno nuevo
    expect(d.arranques).toHaveLength(1);
    expect(d.arranques[0].envVars.PUENTE_EPOCA).toBe("8");
    // el contenedor guarda llaves y credenciales con su época: aceptadas
    expect(await d.kvLote({ escribir: { "session-50760262020.0": "SESION-2" } }, "8")).toMatchObject({ ok: true });
    expect(await d.kvSet("creds", CREDS, "8")).toEqual({ ok: true });
    // …y un contenedor «zombi» con la época de antes ya no
    expect(await d.kvSet("creds", "{}", "7")).toMatchObject({ ok: false, status: 409 });
    expect(await d.kvGet("creds")).toBe(CREDS);
    // la vigilancia sigue (con el diario de antes), sin pedir reconexión ni reiniciar
    expect((await d.diario()).reiniciosForzados).toBe(1);
    expect(d.paradas).toHaveLength(0);
  });

  it("la copia de la sesión de antes se puede restaurar con el código nuevo", async () => {
    const { ctx } = await duroDeAntes();
    const d = await conCodigoNuevo(ctx);
    const [copia] = await d.listarCopias();
    await d.kvSet("creds", "{}", "7").catch(() => {});
    const r = await d.restaurar({ copia: copia.copia });
    expect(r.status).toBe(200);
    expect(await d.kvGet("creds")).toBe(CREDS);
  });

  it("cambia, en cambio, la poda: antes por fecha, ahora por número y con respaldo; solo cuando hay más de 2.000 (la sesión de 812 no se toca)", async () => {
    const { ctx } = await duroDeAntes();
    const d = await conCodigoNuevo(ctx);
    await d.vigilar();
    vi.setSystemTime(T0 + 2 * 3600_000);
    await d.vigilar();
    expect(((await d.estadoPublico()) as any).sesion.preKeys).toBe(812); // no hay nada que podar
    expect(((await d.estadoPublico()) as any).poda.ultima).toBe(null);
  });
});
