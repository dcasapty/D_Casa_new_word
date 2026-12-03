import { describe, expect, it, vi } from "vitest";
import { ESPERAS_KV_MS, EscritorObsoleto, crearClienteKv, crearEstadoRemoto, crearGuardadorDeCreds, credsVinculadas } from "../contenedor/lib/auth-remoto.mjs";
import { CREDS_VINCULADAS, NEGOCIO, crearBaileysFalso, crearPuenteFalso } from "./ayuda/baileys";

// El almacén remoto de la sesión: reintentos, escritor obsoleto y credenciales guardadas en orden.

const BufferJSON = { replacer: undefined as any, reviver: undefined as any };
function montar() {
  const puente = crearPuenteFalso();
  const dormido: number[] = [];
  const alObsoleto = vi.fn();
  const kv = crearClienteKv(puente as any, BufferJSON, { dormir: async (ms) => void dormido.push(ms), alObsoleto });
  return { puente, kv, dormido, alObsoleto };
}

describe("cliente del almacén: fallos pasajeros", () => {
  it("una escritura que falla por red o 5xx se reintenta (300 ms, 1,2 s) y termina guardada UNA vez", async () => {
    const { puente, kv, dormido } = montar();
    puente.fallar(2, 503); // el Worker se está desplegando
    await kv.set("creds", { a: 1 });
    expect(dormido).toEqual(ESPERAS_KV_MS);
    expect(puente.kv.get("creds")).toBe('{"a":1}');

    puente.fallar(1); // error de red
    await kv.lote({ escribir: { "pre-key-1": "x" } });
    expect(puente.kv.get("pre-key-1")).toBe("x");
  });

  it("si sigue caído tras los reintentos, lanza con el motivo (y quien llama decide)", async () => {
    const { puente, kv } = montar();
    puente.fallar(3, 500);
    await expect(kv.set("creds", {})).rejects.toThrow(/kvSet\(creds\) → 500/);
    puente.fallar(3);
    await expect(kv.get("creds")).rejects.toThrow(/fetch failed/);
  });

  it("un 4xx no se repite: insistir no lo arregla", async () => {
    const { puente, kv, dormido } = montar();
    puente.fallar(1, 400);
    await expect(kv.lote({ leer: ["x"] })).rejects.toThrow(/kvLote → 400/);
    expect(dormido).toEqual([]);
    expect(puente.llamadas).toHaveLength(1);
  });

  it("leer una clave que no existe es null, no un error", async () => {
    const { kv } = montar();
    expect(await kv.get("creds")).toBe(null);
  });

  it("409 al ESCRIBIR = escritor obsoleto: no se reintenta y se avisa para retirarse", async () => {
    const { puente, kv, dormido, alObsoleto } = montar();
    puente.obsoleto = true;
    await expect(kv.set("creds", {})).rejects.toBeInstanceOf(EscritorObsoleto);
    await expect(kv.lote({ escribir: { a: "1" } })).rejects.toBeInstanceOf(EscritorObsoleto);
    await expect(kv.borrarSesion()).rejects.toBeInstanceOf(EscritorObsoleto);
    expect(alObsoleto).toHaveBeenCalledTimes(3);
    expect(dormido).toEqual([]);
    // Leer sigue siendo inofensivo.
    expect(await kv.lote({ leer: ["a"] })).toMatchObject({ valores: { a: null } });
  });

  it("borrarSesion pide al Worker borrar TODO (no solo creds)", async () => {
    const { puente, kv } = montar();
    puente.kv.set("creds", "{}");
    puente.kv.set("session-a", "1");
    expect(await kv.borrarSesion()).toMatchObject({ ok: true, borradas: 2 });
    expect(puente.kv.size).toBe(0);
    expect(puente.llamadas.at(-1)).toMatchObject({ ruta: "/puente/sesion", metodo: "DELETE" });
  });
});

describe("guardar las credenciales en orden", () => {
  it("varios cambios seguidos se guardan en fila, nunca dos a la vez, y queda el ÚLTIMO estado", async () => {
    let enVuelo = 0;
    let maxEnVuelo = 0;
    const guardados: string[] = [];
    const kv = {
      set: async (_c: string, v: unknown) => {
        enVuelo += 1;
        maxEnVuelo = Math.max(maxEnVuelo, enVuelo);
        await new Promise((r) => setTimeout(r, 5));
        guardados.push(JSON.stringify(v));
        enVuelo -= 1;
      },
    };
    const g = crearGuardadorDeCreds(kv);
    const creds: Record<string, unknown> = { n: 0 };
    g.adoptar(creds);
    for (let i = 1; i <= 5; i++) {
      creds.n = i; // Baileys modifica el mismo objeto
      void g.guardar();
    }
    expect(await g.esperar(1000)).toBe(true);
    expect(maxEnVuelo).toBe(1);
    expect(guardados.at(-1)).toBe('{"n":5}');
    expect(guardados.length).toBeLessThanOrEqual(2); // las que esperaban turno se juntan en una
  });

  it("esperar() tiene tope: un Worker que no contesta no cuelga la reconexión", async () => {
    vi.useFakeTimers();
    try {
      const g = crearGuardadorDeCreds({ set: () => new Promise<void>(() => {}) });
      g.adoptar({ a: 1 });
      void g.guardar();
      const p = g.esperar(10_000);
      await vi.advanceTimersByTimeAsync(10_001);
      expect(await p).toBe(false);
    } finally {
      vi.useRealTimers();
    }
  });

  it("un guardado que falla queda marcado y se reintenta; olvidar() lo deja en nada", async () => {
    let fallar = true;
    const set = vi.fn(async () => {
      if (fallar) throw new Error("kvSet(creds) → 503");
    });
    const alFallar = vi.fn();
    const g = crearGuardadorDeCreds({ set }, { alFallar });
    g.adoptar({ me: { id: NEGOCIO } });
    await g.guardar();
    expect(g.sucias).toBe(true);
    expect(alFallar).toHaveBeenCalledOnce();
    fallar = false;
    await g.reintentar();
    expect(g.sucias).toBe(false);
    expect(set).toHaveBeenCalledTimes(2);
    await g.reintentar(); // nada pendiente: no vuelve a escribir
    expect(set).toHaveBeenCalledTimes(2);

    g.olvidar();
    await g.guardar();
    expect(set).toHaveBeenCalledTimes(2);
    expect(g.enMemoria).toBe(null);
  });
});

describe("crearEstadoRemoto: qué credenciales usar al reconectar", () => {
  const baileys = crearBaileysFalso();
  const vinculadas = () => ({ registrationId: 9, me: { id: NEGOCIO } });

  it("lo guardado manda cuando está al día", async () => {
    const { puente, kv } = montar();
    puente.kv.set("creds", CREDS_VINCULADAS);
    const r = await crearEstadoRemoto(kv, baileys, { enMemoria: vinculadas(), sucias: false });
    expect(r).toMatchObject({ veniaGuardada: true, deMemoria: false, vinculada: true });
    expect(r.state.creds.registrationId).toBe(777);
  });

  it("si lo guardado NO está vinculado pero lo de memoria sí (la carrera del 515), gana memoria", async () => {
    const { puente, kv } = montar();
    const memoria = vinculadas();
    const sinNada = await crearEstadoRemoto(kv, baileys, { enMemoria: memoria });
    expect(sinNada).toMatchObject({ veniaGuardada: false, deMemoria: true, vinculada: true });
    expect(sinNada.state.creds).toBe(memoria);

    puente.kv.set("creds", JSON.stringify({ registrationId: 1 })); // guardado, pero de ANTES de escanear
    expect((await crearEstadoRemoto(kv, baileys, { enMemoria: memoria })).deMemoria).toBe(true);
  });

  it("si el último guardado falló, también gana memoria (lo guardado va atrás)", async () => {
    const { puente, kv } = montar();
    puente.kv.set("creds", CREDS_VINCULADAS);
    const r = await crearEstadoRemoto(kv, baileys, { enMemoria: vinculadas(), sucias: true });
    expect(r.deMemoria).toBe(true);
    expect(r.state.creds.registrationId).toBe(9);
  });

  it("sin nada en ningún lado: credenciales nuevas, sin vincular", async () => {
    const { kv } = montar();
    const r = await crearEstadoRemoto(kv, baileys, { enMemoria: null });
    expect(r).toMatchObject({ veniaGuardada: false, deMemoria: false, vinculada: false });
    expect(credsVinculadas(r.state.creds)).toBe(false);
    // Unas de memoria SIN vincular no se reutilizan a ciegas.
    expect((await crearEstadoRemoto(kv, baileys, { enMemoria: { registrationId: 5 } })).deMemoria).toBe(false);
  });
});
