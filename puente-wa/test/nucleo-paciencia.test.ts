import { afterEach, describe, expect, it, vi } from "vitest";
import { GRACIA_INTENTO_MS, VIGILANTE_MS } from "../contenedor/nucleo.mjs";
import { montar, type Montado } from "./ayuda/nucleo";

// El vigilante PACIENTE (caída de otra instalación de este puente, 24-nov-2026): un intento de conexión que sigue vivo
// tiene su margen, y un /reconectar no lo corta a la mitad. Con un doble de Baileys; nada toca WhatsApp.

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

describe("intentoEnCurso (lo que el Durable Object lee para no pedir otra reconexión)", () => {
  it("un intento de conexión vivo y reciente está en curso; conectada, no", async () => {
    vi.useFakeTimers();
    const m = nuevo();
    await m.nucleo.arrancar();
    expect((await m.get("/estado")).cuerpo.intentoEnCurso).toBe(true);
    m.sock.conexion({ connection: "open" });
    expect((await m.get("/estado")).cuerpo.intentoEnCurso).toBe(false);
    m.sock.cierre(500);
    await vi.advanceTimersByTimeAsync(4000); // nace el 2.º socket, que no llega a abrir
    expect((await m.get("/estado")).cuerpo.intentoEnCurso).toBe(true);
  });

  it("un intento cuya conexión ya murió sin avisar no merece paciencia", async () => {
    const m = nuevo();
    await m.nucleo.arrancar();
    m.sock.ws.isOpen = false;
    expect((await m.get("/estado")).cuerpo.intentoEnCurso).toBe(false);
  });
});

describe("/reconectar es paciente", () => {
  it("con un intento vivo y reciente NO lo corta: lo deja terminar (y dice por qué)", async () => {
    vi.useFakeTimers();
    const m = nuevo();
    await m.nucleo.arrancar();
    m.sock.cierre(500);
    await vi.advanceTimersByTimeAsync(4000);
    expect(m.baileys.makeWASocket).toHaveBeenCalledTimes(2);
    await vi.advanceTimersByTimeAsync(60_000); // 1 min: más que el margen viejo de 30 s
    const r = await m.post("/reconectar", {});
    expect(r.cuerpo).toMatchObject({ ok: true, ignorada: "conectando", programada: false });
    await vi.advanceTimersByTimeAsync(5000);
    expect(m.baileys.makeWASocket).toHaveBeenCalledTimes(2); // no abrió un tercero encima
  });

  it("pasada la gracia sin abrir, sí reconecta", async () => {
    vi.useFakeTimers();
    const m = nuevo();
    await m.nucleo.arrancar();
    m.sock.cierre(500);
    await vi.advanceTimersByTimeAsync(4000);
    m.nucleo.estado.conexion = "cerrada";
    await vi.advanceTimersByTimeAsync(GRACIA_INTENTO_MS + 1000);
    const r = await m.post("/reconectar", {});
    expect(r.cuerpo.ignorada).toBeUndefined();
    expect(r.cuerpo.programada).toBe(true);
  });

  it("con la conexión del intento muerta, reconecta enseguida (no hay nada que esperar)", async () => {
    vi.useFakeTimers();
    const m = nuevo();
    await m.nucleo.arrancar();
    m.sock.cierre(500);
    await vi.advanceTimersByTimeAsync(4000);
    m.sock.ws.isOpen = false;
    const r = await m.post("/reconectar", {});
    expect(r.cuerpo.ignorada).toBeUndefined();
    expect(r.cuerpo.programada).toBe(true);
  });
});

describe("el vigilante interno es paciente con un intento vivo", () => {
  it(`no recicla a los ${VIGILANTE_MS / 1000} s un intento que sigue abriendo: espera ${GRACIA_INTENTO_MS / 60_000} min`, async () => {
    vi.useFakeTimers();
    const m = nuevo();
    await m.nucleo.arrancar();
    m.sock.cierre(500);
    await vi.advanceTimersByTimeAsync(4000);
    await vi.advanceTimersByTimeAsync(100_000);
    expect(m.nucleo.estado.rescatesDelVigilante).toBe(0);
    await vi.advanceTimersByTimeAsync(60_000);
    expect(m.nucleo.estado.rescatesDelVigilante).toBe(1);
  });
});
