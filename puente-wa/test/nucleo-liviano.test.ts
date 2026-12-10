import { afterEach, describe, expect, it, vi } from "vitest";
import { LOTE_ENTRANTES } from "../contenedor/nucleo.mjs";
import { msgTexto } from "./ayuda/baileys";
import { asentar, montar, type Montado } from "./ayuda/nucleo";

// La reconexión LIVIANA (caída de otra instalación de este puente, 24-nov-2026): sin historial viejo, y lo atrasado se
// atiende en tandas cediendo el turno para que el proceso siga vivo. Con un doble de Baileys.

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

const mensajes = (n: number, prefijo = "M") => Array.from({ length: n }, (_, i) => msgTexto(`hola ${i}`, { id: `${prefijo}${i}` }));

describe("reconexión liviana: el historial", () => {
  it("Baileys recibe un filtro que solo deja pasar lo chico y necesario (nada de conversaciones viejas)", async () => {
    const m = nuevo();
    await m.nucleo.arrancar();
    const cfg = m.sock.config;
    expect(cfg.syncFullHistory).toBe(false);
    expect(typeof cfg.shouldSyncHistoryMessage).toBe("function");
    // con los números por defecto: 0 INITIAL_BOOTSTRAP, 3 RECENT, 2 FULL, 4 PUSH_NAME, 5 NON_BLOCKING_DATA, 6 ON_DEMAND
    expect(cfg.shouldSyncHistoryMessage({ syncType: 0 })).toBe(true);
    expect(cfg.shouldSyncHistoryMessage({ syncType: 4 })).toBe(true);
    expect(cfg.shouldSyncHistoryMessage({ syncType: 3 })).toBe(false);
    expect(cfg.shouldSyncHistoryMessage({ syncType: 2 })).toBe(false);
  });
});

describe("reconexión liviana: lo atrasado entra en tandas", () => {
  it(`un paquete grande se atiende de a ${LOTE_ENTRANTES}, cediendo el turno entre tandas, y TODO llega a Juan`, async () => {
    const ceder = vi.fn(async () => {});
    const m = nuevo({ deps: { ceder } });
    const sock = await conectado(m);
    sock.upsert(mensajes(120), "append"); // lo que WhatsApp guardó mientras estuvo desconectado
    // la primera tanda se atiende ya, sin esperar
    expect(m.nucleo.estado.mensajesRecibidos).toBe(LOTE_ENTRANTES);
    await vi.waitFor(() => expect(m.puente.entrantes).toHaveLength(120));
    expect(ceder).toHaveBeenCalledTimes(Math.ceil(120 / LOTE_ENTRANTES) - 1);
    expect(m.nucleo.estado.mensajesRecibidos).toBe(120);
    expect(m.nucleo.estado.atrasadosEntregados).toBe(120);
    // en el orden en que llegaron
    expect(m.puente.entrantes.map((e: any) => e.id_mensaje).slice(0, 3)).toEqual(["M0", "M1", "M2"]);
  });

  it("entre tandas el /estado contesta (el proceso no se queda ocupado de un tirón)", async () => {
    let soltar!: () => void;
    const puerta = new Promise<void>((r) => (soltar = r));
    const m = nuevo({ deps: { ceder: () => puerta } });
    const sock = await conectado(m);
    sock.upsert(mensajes(80), "append");
    const e = (await m.get("/estado")).cuerpo; // contesta aunque faltan tandas
    expect(e.conexion).toBe("conectada");
    expect(m.nucleo.estado.mensajesRecibidos).toBe(LOTE_ENTRANTES);
    soltar();
    await asentar();
    expect(m.nucleo.estado.mensajesRecibidos).toBe(80);
  });

  it("un paquete chico (lo normal) se atiende enseguida, sin ceder", async () => {
    const ceder = vi.fn(async () => {});
    const m = nuevo({ deps: { ceder } });
    const sock = await conectado(m);
    sock.upsert(mensajes(3));
    expect(m.nucleo.estado.mensajesRecibidos).toBe(3);
    await asentar();
    expect(ceder).not.toHaveBeenCalled();
    expect(m.puente.entrantes).toHaveLength(3);
  });

  it("si el socket dejó de ser el vigente a mitad de un paquete, las tandas que faltan se descartan (no hablan por uno muerto)", async () => {
    let soltar!: () => void;
    const puerta = new Promise<void>((r) => (soltar = r));
    const m = nuevo({ deps: { ceder: () => puerta } });
    const sock = await conectado(m);
    sock.upsert(mensajes(80), "append");
    expect(m.nucleo.estado.mensajesRecibidos).toBe(LOTE_ENTRANTES);
    sock.cierre(500); // cae y reconecta con otro socket (esta generación ya no es la vigente)
    await m.nucleo._interno.conectar();
    soltar();
    await asentar();
    expect(m.nucleo.estado.mensajesRecibidos).toBe(LOTE_ENTRANTES);
  });

  it("los duplicados de una re-entrega no se vuelven a mandar a Juan", async () => {
    const m = nuevo({ deps: { ceder: async () => {} } });
    const sock = await conectado(m);
    sock.upsert(mensajes(30), "append");
    sock.upsert(mensajes(30), "append");
    await vi.waitFor(() => expect(m.puente.entrantes).toHaveLength(30));
    expect(m.nucleo.estado.ignorados.duplicado).toBe(30);
  });
});
