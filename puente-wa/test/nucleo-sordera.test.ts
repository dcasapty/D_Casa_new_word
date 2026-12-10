import { afterEach, describe, expect, it, vi } from "vitest";
import { REGISTRO_DE_FALLO_AL_DESCIFRAR, STUB_CIPHERTEXT } from "../contenedor/lib/ilegibles.mjs";
import { CLIENTE, msgTexto } from "./ayuda/baileys";
import { asentar, montar, type Montado } from "./ayuda/nucleo";

// Mensajes que LLEGAN pero no se pueden abrir (2026-12-10, «conectado pero sordo»). Con un doble de Baileys.

let activos: Montado[] = [];
function nuevo(o: Parameters<typeof montar>[0] = {}) {
  const m = montar({ vinculada: true, ...o });
  activos.push(m);
  return m;
}
afterEach(() => {
  for (const m of activos) void m.nucleo.detener();
  activos = [];
  vi.useRealTimers();
});

async function conectado(m: Montado) {
  await m.nucleo.arrancar();
  m.sock.conexion({ connection: "open" });
  return m.sock;
}

const ilegible = (id: string, extra: Record<string, unknown> = {}) => ({
  key: { remoteJid: CLIENTE, fromMe: false, id },
  messageStubType: STUB_CIPHERTEXT,
  messageStubParameters: ["Bad MAC"],
  messageTimestamp: Math.floor(Date.now() / 1000),
  ...extra,
});

describe("mensajes ilegibles (lo que llega y no se puede abrir)", () => {
  it("el stub CIPHERTEXT se cuenta, no se entrega a Juan, y se le avisa al Worker (POST /puente/ilegibles)", async () => {
    const m = nuevo();
    const sock = await conectado(m);
    sock.upsert([ilegible("C1"), ilegible("C2")]);
    await asentar();
    expect(m.puente.entrantes).toHaveLength(0);
    expect(m.nucleo.estado.mensajesIlegibles).toBe(2);
    expect(m.nucleo.estado.ignorados.ilegible).toBe(2);
    const avisos = m.puente.llamadas.filter((l) => l.ruta === "/puente/ilegibles");
    expect(avisos.reduce((t, a) => t + a.cuerpo.n, 0)).toBe(2);
    const e = (await m.get("/estado")).cuerpo;
    expect(e.metricas.mensajes).toMatchObject({ ilegibles: 2, ilegiblesEnLaVentana: 2 });
    expect(e.metricas.mensajes.ultimoIlegibleEn).toEqual(expect.any(String));
  });

  it("también los que Baileys rechaza sin entregar (solo queda su «failed to decrypt message»); una vez por id", async () => {
    const m = nuevo();
    const sock = await conectado(m);
    const llave = { remoteJid: CLIENTE, fromMe: false, id: "C9" };
    sock.config.logger.error({ key: llave, err: new Error("Key used already or never filled") }, REGISTRO_DE_FALLO_AL_DESCIFRAR);
    sock.upsert([ilegible("C9")]); // el mismo mensaje, por las dos vías
    await asentar();
    expect(m.nucleo.estado.mensajesIlegibles).toBe(1);
    // ni lo de grupos ni lo propio
    sock.config.logger.error({ key: { remoteJid: "120363025246125486@g.us", id: "G1" } }, REGISTRO_DE_FALLO_AL_DESCIFRAR);
    sock.config.logger.error({ key: { remoteJid: CLIENTE, fromMe: true, id: "P1" } }, REGISTRO_DE_FALLO_AL_DESCIFRAR);
    expect(m.nucleo.estado.mensajesIlegibles).toBe(1);
  });

  it("la caché de llaves de Baileys recibe el mismo logger (también cuenta)", async () => {
    const m = nuevo({ baileysExtra: { makeCacheableSignalKeyStore: vi.fn((keys: any) => keys) } });
    await m.nucleo.arrancar();
    expect((m.baileys as any).makeCacheableSignalKeyStore).toHaveBeenCalledWith(expect.anything(), m.sock.config.logger);
  });

  it("una avalancha de ilegibles se avisa en pocos viajes (se juntan), nunca uno por mensaje", async () => {
    const m = nuevo({ deps: { ceder: async () => {} } }); // las tandas de 25 no esperan al bucle de eventos
    const sock = await conectado(m);
    sock.upsert(Array.from({ length: 40 }, (_, i) => ilegible(`AV${i}`)));
    await asentar();
    const avisos = m.puente.llamadas.filter((l) => l.ruta === "/puente/ilegibles");
    expect(avisos.reduce((t, a) => t + a.cuerpo.n, 0)).toBe(40);
    expect(avisos.length).toBeLessThanOrEqual(3);
  });

  it("si el Worker no recibe el aviso, el contenedor sigue vivo y la cuenta queda en /estado", async () => {
    const m = nuevo();
    const sock = await conectado(m);
    m.puente.fallar(5, 503);
    sock.upsert([ilegible("F1")]);
    await asentar();
    expect(m.nucleo.estado.mensajesIlegibles).toBe(1);
    expect(m.nucleo.estado.conexion).toBe("conectada");
  });

  it("los mensajes normales de un cliente siguen entregándose a Juan al lado de los ilegibles", async () => {
    const m = nuevo();
    const sock = await conectado(m);
    sock.upsert([ilegible("I1"), msgTexto("hola", { id: "OK1" })]);
    await asentar();
    expect(m.puente.entrantes).toHaveLength(1);
    expect(m.puente.entrantes[0].id_mensaje).toBe("OK1");
  });
});
