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

// ── Memoria (código 76) ─────────────────────────────────────────────────────

describe("reinicio ordenado por memoria (código 76)", () => {
  /** Un medidor cuyo consumo se puede mover a mano; tope del contenedor de 256 MB (el `lite`). */
  function medidorConMemoria(inicial: number, limiteMB: number | null = 256, totalMB: number | null = 256) {
    const v = { rssMB: inicial };
    return {
      v,
      medidor: {
        muestrear: () => {},
        leer: () => ({
          memoria: { rssMB: v.rssMB, rssMaximoMB: v.rssMB, limiteMB },
          cpu: { porcentaje: null },
          bucle: {},
          sistema: totalMB === null ? null : { memoriaTotalMB: totalMB },
        }),
      },
    };
  }

  it("a una sola muestra alta no hace nada (un pico de una descarga no basta)", async () => {
    const mem = medidorConMemoria(230);
    const m = nuevo({ deps: { medidor: mem.medidor } });
    await conectado(m);
    m.nucleo.vigilar();
    expect(m.salir).not.toHaveBeenCalled();
    mem.v.rssMB = 100; // baja: la cuenta se reinicia
    m.nucleo.vigilar();
    mem.v.rssMB = 230;
    m.nucleo.vigilar();
    expect(m.salir).not.toHaveBeenCalled();
  });

  it("dos vigilancias seguidas por encima del 85 % del tope piden salir con el código 76", async () => {
    const mem = medidorConMemoria(230); // 230/256 = 90 %
    const m = nuevo({ deps: { medidor: mem.medidor } });
    await conectado(m);
    m.nucleo.vigilar();
    m.nucleo.vigilar();
    expect(m.salir).toHaveBeenCalledOnce();
    expect(m.salir.mock.calls[0][0]).toBe(76);
    expect(m.salir.mock.calls[0][1]).toContain("memoria 230 MB de 256 MB");
    expect(m.nucleo.estado.saliendo).toContain("memoria");
  });

  it("justo en el umbral (85 %) cuenta; un poco por debajo, no", async () => {
    const abajo = medidorConMemoria(217); // 217/256 = 84,8 %
    const a = nuevo({ deps: { medidor: abajo.medidor } });
    await conectado(a);
    a.nucleo.vigilar();
    a.nucleo.vigilar();
    expect(a.salir).not.toHaveBeenCalled();

    const justo = medidorConMemoria(217.6);
    const b = nuevo({ deps: { medidor: justo.medidor } });
    await conectado(b);
    b.nucleo.vigilar();
    b.nucleo.vigilar();
    expect(b.salir).toHaveBeenCalledOnce();
  });

  it("sin el tope del contenedor usa la memoria de la máquina; sin ninguno de los dos, no hace nada", async () => {
    const maquina = medidorConMemoria(230, null, 256);
    const a = nuevo({ deps: { medidor: maquina.medidor } });
    await conectado(a);
    a.nucleo.vigilar();
    a.nucleo.vigilar();
    expect(a.salir).toHaveBeenCalledOnce();

    const nada = medidorConMemoria(900, null, null);
    const b = nuevo({ deps: { medidor: nada.medidor } });
    await conectado(b);
    b.nucleo.vigilar();
    b.nucleo.vigilar();
    expect(b.salir).not.toHaveBeenCalled();
  });

  it("espera a que terminen los envíos y entregas en curso, y como mucho 2 minutos", async () => {
    vi.useFakeTimers();
    const mem = medidorConMemoria(230);
    const m = nuevo({ deps: { medidor: mem.medidor } });
    const sock = await conectado(m);
    // una entrega a Juan en curso (el Worker contesta lento): hay trabajo y no se sale todavía
    const soltar = m.puente.demorar("/puente/entrante");
    sock.upsert([msgTexto("hola", { id: "E1" })]);
    await vi.advanceTimersByTimeAsync(10);
    m.nucleo.vigilar();
    m.nucleo.vigilar();
    expect(m.nucleo.estado.saliendo).toContain("memoria");
    expect(m.salir).not.toHaveBeenCalled();

    soltar(); // la entrega termina → se sale
    await vi.advanceTimersByTimeAsync(10);
    expect(m.salir).toHaveBeenCalledOnce();
  });

  it("si el trabajo no termina nunca, a los 2 minutos sale igual (peor es el 137 de la plataforma)", async () => {
    vi.useFakeTimers();
    const mem = medidorConMemoria(230);
    const m = nuevo({ deps: { medidor: mem.medidor } });
    const sock = await conectado(m);
    m.puente.demorar("/puente/entrante"); // nunca se suelta
    sock.upsert([msgTexto("hola", { id: "E2" })]);
    await vi.advanceTimersByTimeAsync(10);
    m.nucleo.vigilar();
    m.nucleo.vigilar();
    expect(m.salir).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(2 * 60_000 + 1000);
    m.nucleo.vigilar(); // la siguiente vigilancia lo intenta otra vez
    expect(m.salir).toHaveBeenCalledOnce();
  });
});

describe("archivos entrantes: tope de bytes mientras se bajan", () => {
  it("el núcleo pide el archivo como flujo y con el tope de su clase", async () => {
    const m = nuevo();
    const sock = await conectado(m);
    sock.upsert([{ key: { remoteJid: CLIENTE, fromMe: false, id: "IMG1" }, message: { imageMessage: { mimetype: "image/jpeg", fileLength: 1000 } }, messageTimestamp: Math.floor(Date.now() / 1000) }]);
    await asentar();
    expect(m.baileys.downloadMediaMessage).toHaveBeenCalledWith(expect.anything(), "stream", {}, expect.anything());
    expect(m.puente.entrantes).toHaveLength(1);
    expect(m.puente.entrantes[0].medio).toBeTruthy();
  });

  it("un archivo que pasa el tope mientras se baja se omite («tamano») sin tumbar la entrega del mensaje", async () => {
    const grande = Buffer.alloc(13 * 1024 * 1024); // más que cualquier tope entrante
    const m = nuevo({ baileysExtra: {} });
    m.baileys.downloadMediaMessage.mockResolvedValue(grande as never);
    const sock = await conectado(m);
    sock.upsert([{ key: { remoteJid: CLIENTE, fromMe: false, id: "IMG2" }, message: { imageMessage: { mimetype: "image/jpeg", fileLength: 1000 } }, messageTimestamp: Math.floor(Date.now() / 1000) }]);
    await asentar();
    expect(m.puente.entrantes).toHaveLength(1);
    expect(m.puente.entrantes[0].medio).toBeUndefined();
    expect(m.puente.entrantes[0].medio_omitido).toMatchObject({ motivo: "tamano" });
  });
});

// ── Envío dudoso ────────────────────────────────────────────────────────────

describe("envío dudoso: salió, pero sus llaves no se guardaron", () => {
  it("el contenedor contesta 502 con dudoso:true y el id, sin sumarlo a lo que salió con seguridad", async () => {
    const m = nuevo();
    const sock = await conectado(m);
    // Baileys cifra, manda y recién DESPUÉS guarda las llaves: aquí el guardado falla (4 intentos) y sendMessage lanza.
    const original = sock.sendMessage.bind(sock);
    sock.sendMessage = async (jid: string, contenido: any, opciones: any) => {
      if (contenido.text === "dos") {
        m.puente.fallar(4, 503);
        await expect(sock.config.auth.keys.set(lote())).rejects.toThrow();
        throw new Error("kvLote → 503");
      }
      return original(jid, contenido, opciones);
    };
    const r = await m.post("/enviar", { para: CLIENTE, chunks: ["uno", "dos"] });
    expect(r.status).toBe(502);
    expect(r.cuerpo).toMatchObject({ ok: false, dudoso: true, parcial: true, enviados: { chunks: 1, medios: 0 } });
    expect(r.cuerpo.ids).toHaveLength(1);
    expect(r.cuerpo.id_dudoso).toEqual(expect.any(String));
    expect(r.cuerpo.ids).not.toContain(r.cuerpo.id_dudoso);
    expect(m.nucleo.estado.enviosDudosos).toBe(1);
    expect((await m.get("/estado")).cuerpo.enviosDudosos).toBe(1);
  });

  it("un fallo común del socket (sin llaves perdidas) sigue siendo un 502 normal, repetible", async () => {
    const m = nuevo();
    const sock = await conectado(m);
    sock.fallarEnElEnvio = 2;
    const r = await m.post("/enviar", { para: CLIENTE, chunks: ["uno", "dos"] });
    expect(r.status).toBe(502);
    expect(r.cuerpo).not.toHaveProperty("dudoso");
    expect(m.nucleo.estado.enviosDudosos).toBe(0);
  });

  it("el id_envio se valida (400) y se acepta sin él (los que llaman hoy no lo mandan)", async () => {
    const m = nuevo();
    await conectado(m);
    expect((await m.post("/enviar", { para: CLIENTE, chunks: ["hola"], id_envio: "con espacios" })).status).toBe(400);
    expect((await m.post("/enviar", { para: CLIENTE, chunks: ["hola"], id_envio: "turno-1-0-0" })).status).toBe(200);
    expect((await m.post("/enviar", { para: CLIENTE, chunks: ["hola"] })).status).toBe(200);
  });
});
