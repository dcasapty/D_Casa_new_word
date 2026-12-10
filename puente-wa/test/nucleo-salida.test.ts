import { afterEach, describe, expect, it, vi } from "vitest";
import { SALIDA_LLAVES, motivoDeSalida } from "../contenedor/lib/salida.mjs";
import { CLIENTE, msgTexto } from "./ayuda/baileys";
import { asentar, montar, type Montado } from "./ayuda/nucleo";

// «Conectado pero sordo» (2026-12-10): si lo que Baileys tiene en memoria y lo que está guardado en el Worker dejan de
// coincidir, el puente se reinicia solo con su propio código y relee lo guardado (sin QR). Todo con un doble de Baileys.

let activos: Montado[] = [];
function nuevo(o: Parameters<typeof montar>[0] = {}) {
  const salir = vi.fn();
  const m = montar({ vinculada: true, ...o, deps: { salir, ...(o.deps ?? {}) } });
  activos.push(m);
  return Object.assign(m, { salir });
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

const lote = (n = 1) => ({ session: Object.fromEntries(Array.from({ length: n }, (_, i) => [`5076000000${i}.0`, { k: i }])) });

describe("salida propia por llaves sin guardar (código 75)", () => {
  it("un lote de llaves que no se guarda tras reintentar pide salir con el código 75", async () => {
    const m = nuevo();
    const sock = await conectado(m);
    m.puente.fallar(4, 503); // las cuatro veces
    await expect(sock.config.auth.keys.set(lote())).rejects.toThrow(/503/);
    expect(m.salir).toHaveBeenCalledOnce();
    expect(m.salir).toHaveBeenCalledWith(SALIDA_LLAVES, expect.stringContaining("llaves"));
    expect(m.nucleo.estado.saliendo).toContain("llaves");
    expect(motivoDeSalida(75)).toContain("salida propia");
  });

  it("pide salir UNA sola vez aunque fallen varios lotes", async () => {
    const m = nuevo();
    const sock = await conectado(m);
    m.puente.fallar(8, 500);
    await expect(sock.config.auth.keys.set(lote(1))).rejects.toThrow();
    await expect(sock.config.auth.keys.set(lote(2))).rejects.toThrow();
    expect(m.salir).toHaveBeenCalledOnce();
  });

  it("un tropiezo que se arregla en un reintento NO reinicia nada", async () => {
    const m = nuevo();
    const sock = await conectado(m);
    m.puente.fallar(2, 503);
    await sock.config.auth.keys.set(lote());
    expect(m.salir).not.toHaveBeenCalled();
    expect(m.nucleo.estado.saliendo).toBe(null);
  });

  it("las credenciales que no se guardan NO provocan la salida (se guardan enteras: la próxima escritura lo arregla)", async () => {
    const m = nuevo();
    await conectado(m);
    m.puente.fallar(4, 503);
    m.sock.ev.emit("creds.update", {});
    await asentar();
    expect(m.nucleo.estado.ultimoError).toContain("saveCreds");
    expect(m.salir).not.toHaveBeenCalled();
  });

  it("un 409 (otro contenedor es el vigente) NO es una salida propia: el contenedor se retira por su camino de siempre", async () => {
    const m = nuevo();
    const sock = await conectado(m);
    m.puente.obsoleto = true;
    await expect(sock.config.auth.keys.set(lote())).rejects.toThrow(/obsoleto/);
    expect(m.alObsoleto).toHaveBeenCalledOnce();
    expect(m.salir).not.toHaveBeenCalled();
    expect(m.nucleo.estado.conexion).toBe("cerrada");
  });

  it("saliendo, un envío nuevo recibe 503 (Juan lo reintenta cuando el puente ya volvió) y nada sale a medias", async () => {
    const m = nuevo();
    const sock = await conectado(m);
    m.puente.fallar(4, 503);
    await expect(sock.config.auth.keys.set(lote())).rejects.toThrow();
    const r = await m.post("/enviar", { para: CLIENTE, chunks: ["Hola"] });
    expect(r.status).toBe(503);
    expect(r.cuerpo.error).toContain("reiniciando");
    expect(sock.enviados).toHaveLength(0);
  });

  it("/estado dice por qué se va a reiniciar", async () => {
    const m = nuevo();
    const sock = await conectado(m);
    m.puente.fallar(4, 503);
    await expect(sock.config.auth.keys.set(lote())).rejects.toThrow();
    expect((await m.get("/estado")).cuerpo.saliendo).toContain("llaves");
  });
});

describe("apagar con orden: lo que ya iba camino del Worker se espera", () => {
  it("detener({drenarMs}) espera a que terminen las llaves en vuelo, y dice si quedó todo guardado", async () => {
    const m = nuevo();
    const sock = await conectado(m);
    const soltar = m.puente.demorar("/puente/kv-lote");
    const guardando = sock.config.auth.keys.set(lote());
    let termino = false;
    const apagando = m.nucleo.detener({ drenarMs: 5000 }).then((ok: boolean) => {
      termino = true;
      return ok;
    });
    await asentar();
    expect(termino).toBe(false); // sigue esperando el lote
    soltar();
    await guardando;
    expect(await apagando).toBe(true);
  });

  it("con el Worker mudo, el apagado no se cuelga: a los pocos segundos devuelve «no quedó todo guardado»", async () => {
    vi.useFakeTimers();
    const m = nuevo();
    const sock = await conectado(m);
    m.puente.demorar("/puente/kv-lote"); // nunca se suelta
    void sock.config.auth.keys.set(lote()).catch(() => {});
    const apagando = m.nucleo.detener({ drenarMs: 20_000 });
    await vi.advanceTimersByTimeAsync(9000);
    expect(await apagando).toBe(false);
  });

  it("lo recibido que todavía no llegó a Juan también se espera (WhatsApp no lo vuelve a mandar)", async () => {
    vi.useFakeTimers();
    const m = nuevo();
    const sock = await conectado(m);
    m.puente.fallar(1, 503);
    sock.upsert([msgTexto("hola", { id: "A1" })]);
    await vi.advanceTimersByTimeAsync(10);
    const apagando = m.nucleo.detener({ drenarMs: 20_000 });
    await vi.advanceTimersByTimeAsync(5000);
    await apagando;
    expect(m.puente.entrantes).toHaveLength(1);
  });
});
