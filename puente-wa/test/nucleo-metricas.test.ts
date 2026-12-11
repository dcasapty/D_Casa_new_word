import { afterEach, describe, expect, it, vi } from "vitest";
import { msgTexto } from "./ayuda/baileys";
import { asentar, montar, type Montado } from "./ayuda/nucleo";

// Lo que el contenedor dice de sí mismo en /estado (memoria, llaves, mensajes): la medida que faltó para saber de qué
// murió otra instalación de este puente. Todo con un doble de Baileys; nada toca WhatsApp.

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

describe("/estado trae las métricas del contenedor", () => {
  it("memoria y procesador salen de ahí, y la última foto la toma el vigilante", async () => {
    const lecturas = { muestras: 0 };
    const medidor = {
      muestrear: () => {
        lecturas.muestras += 1;
      },
      leer: () => ({ memoria: { rssMB: 123.4, rssMaximoMB: 150 }, cpu: { porcentaje: 4.2 }, bucle: { retrasoP99Ms: 20 }, sistema: null }),
    };
    const m = nuevo({ deps: { medidor } });
    await conectado(m);
    m.nucleo.vigilar();
    expect(lecturas.muestras).toBe(1);
    const e = (await m.get("/estado")).cuerpo;
    expect(e.metricas.memoria).toMatchObject({ rssMB: 123.4, rssMaximoMB: 150 });
    expect(e.metricas.cpu.porcentaje).toBe(4.2);
    expect(e.metricas.bucle.retrasoP99Ms).toBe(20);
  });

  it("cuenta las llaves que escribe la sesión por clase (solo claves, nunca valores) y reconoce el bucle de pre-keys", async () => {
    const m = nuevo();
    const sock = await conectado(m);
    const keys = sock.config.auth.keys;
    await keys.set({ "pre-key": { "101": { privateKey: "SECRETO-A" }, "102": { privateKey: "SECRETO-B" } } });
    await keys.set({ session: { "50760261919.0": { sesion: "SECRETO-C" } }, "pre-key": { "7": null } });
    const e = (await m.get("/estado")).cuerpo;
    expect(e.metricas.llaves).toEqual({ escritas: 4, preKeysNuevas: 2, preKeysUsadas: 1, trafico: 1, lotesSoloPreKeys: 1 });
    // ni el valor de una llave ni su clave de cliente salen en el estado
    expect(JSON.stringify(e)).not.toContain("SECRETO");
  });

  it("cuenta los mensajes de clientes, los que de verdad llegaron al Worker y los minutos desde el último", async () => {
    vi.useFakeTimers();
    const m = nuevo();
    const sock = await conectado(m);
    expect((await m.get("/estado")).cuerpo.metricas.mensajes.minutosDesdeElUltimo).toBe(null);
    sock.upsert([msgTexto("hola"), msgTexto("¿precio de la cama?")]);
    await vi.advanceTimersByTimeAsync(10);
    await asentar();
    vi.setSystemTime(Date.now() + 4 * 60_000);
    const e = (await m.get("/estado")).cuerpo;
    expect(e.metricas.mensajes).toMatchObject({ recibidos: 2, procesados: 2, enLaVentana: 2, minutosDesdeElUltimo: 4 });
    expect(e.mensajesProcesados).toBe(2);
    expect(e.ultimoMensajeEn).toMatch(/^\d{4}-/);
  });

  it("un mensaje que el Worker no recibió no cuenta como procesado", async () => {
    const m = nuevo();
    const sock = await conectado(m);
    m.puente.fallar(100, 400); // 4xx: definitivo
    sock.upsert([msgTexto("hola")]);
    await asentar();
    const e = (await m.get("/estado")).cuerpo;
    expect(e.metricas.mensajes).toMatchObject({ recibidos: 1, procesados: 0 });
  });

  it("las reconexiones de la última hora se cuentan (muchas seguidas son un bucle)", async () => {
    vi.useFakeTimers();
    const m = nuevo();
    const sock = await conectado(m);
    sock.cierre(500);
    await vi.advanceTimersByTimeAsync(10_000); // reconecta
    m.sock.conexion({ connection: "open" });
    expect((await m.get("/estado")).cuerpo.metricas.reconexionesUltimaHora).toBe(1);
    await vi.advanceTimersByTimeAsync(61 * 60_000);
    expect((await m.get("/estado")).cuerpo.metricas.reconexionesUltimaHora).toBe(0);
  });
});
