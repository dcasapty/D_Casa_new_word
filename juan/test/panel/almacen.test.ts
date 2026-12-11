/**
 * La pantalla «Conversaciones» de Odoo (addons/dcasa_conversaciones/static/src/js/almacen.js) es JavaScript de navegador sin
 * dependencias de Odoo, así que su lógica de tiempo real se prueba aquí, con un bus de mentira:
 *   · «En vivo» solo está encendido si la conexión lo está, y al reconectar la pantalla se pone al día;
 *   · «Ana está viendo / escribiendo» se mueve con los avisos del bus sin pedir nada al servidor;
 *   · las funciones que se le dejan al bus usan el objeto REACTIVO (si usaran el «crudo», la pantalla no se repintaría).
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const RUTA = new URL("../../../addons/dcasa_conversaciones/static/src/js/almacen.js", import.meta.url).href;

type Escucha = (e?: unknown) => void;

function mundo() {
  const escuchas = new Map<string, Escucha[]>();
  const suscritos = new Map<string, Escucha>();
  const llamadas: { metodo: string; args: unknown[] }[] = [];
  const respuestas: Record<string, (args: unknown[]) => unknown> = {
    lista: () => ({ conversaciones: [], total: 0, hay_mas: false, sin_leer_total: 0 }),
    hilo: () => ({ mensajes: [], programados: [], hay_mas: false, conversacion: { id: 7 } }),
    refrescar: (a) =>
      a[4]
        ? { filas: { conversaciones: [], fuera: [], total: 0, sin_leer_total: 0 }, hilo: a[2] ? { mensajes: [], programados: [], hay_mas: false, conversacion: { id: 7 } } : null }
        : { lista: { conversaciones: [], total: 0, hay_mas: false, sin_leer_total: 0 }, hilo: { mensajes: [], programados: [], hay_mas: false, conversacion: { id: 7 } } },
    presencia: () => ({ presencia: {} }),
    fijar_disponible: (a) => ({ disponible: a[0] }),
  };
  let fallar: Error | null = null;
  const llamar = async (_modelo: string, metodo: string, args: unknown[]) => {
    llamadas.push({ metodo, args });
    if (fallar && metodo === "fijar_disponible") throw fallar;
    return respuestas[metodo]?.(args);
  };
  const bus = {
    workerState: "IDLE" as string,
    subscribe: (tipo: string, f: Escucha) => suscritos.set(tipo, f),
    unsubscribe: (tipo: string) => suscritos.delete(tipo),
    addEventListener: (tipo: string, f: Escucha) => escuchas.set(tipo, [...(escuchas.get(tipo) ?? []), f]),
    removeEventListener: (tipo: string, f: Escucha) => escuchas.set(tipo, (escuchas.get(tipo) ?? []).filter((x) => x !== f)),
    start: async () => {},
  };
  const avisos: string[] = [];
  const notification = { add: (m: string) => avisos.push(m) };
  const orm = { call: llamar, silent: { call: llamar } };
  return {
    orm,
    bus,
    notification,
    llamadas,
    avisos,
    respuestas,
    suscritos,
    dispara: (tipo: string) => (escuchas.get(tipo) ?? []).forEach((f) => f()),
    escuchasDe: (tipo: string) => escuchas.get(tipo) ?? [],
    falla: (e: Error | null) => (fallar = e),
  };
}

async function crear(m = mundo()) {
  const { Almacen } = (await import(/* @vite-ignore */ RUTA)) as { Almacen: new (o: unknown) => any };
  const almacen = new Almacen({ orm: m.orm, bus: m.bus, notification: m.notification });
  // Lo que hace OWL con `useState`: un proxy. Anota cada lectura y escritura para comprobar que los avisos pasan por él
  // (lo que se lee o escribe por el objeto «crudo» no avisa a OWL y la pantalla no se repinta).
  const escrituras: string[] = [];
  const reactivo = new Proxy(almacen, {
    get(objetivo, clave) {
      escrituras.push(`leyó ${String(clave)}`);
      return objetivo[clave];
    },
    set(objetivo, clave, valor) {
      escrituras.push(String(clave));
      objetivo[clave] = valor;
      return true;
    },
  });
  reactivo.iniciado = true;
  reactivo.cargandoLista = false; // como una pantalla que ya cargó su primera página
  escrituras.length = 0;
  return { m, almacen: reactivo, escrituras };
}

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(new Date("2026-10-10T15:00:00Z"));
  (globalThis as any).window = new EventTarget();
});
afterEach(() => {
  vi.useRealTimers();
  delete (globalThis as any).window;
});

describe("«En vivo»", () => {
  it("empieza apagado, se enciende al conectar y se apaga al caerse o al reconectar", async () => {
    const { m, almacen } = await crear();
    almacen.suscribir();
    expect(almacen.enVivo).toBe(false);
    m.dispara("BUS:CONNECT");
    expect(almacen.enVivo).toBe(true);
    m.dispara("BUS:DISCONNECT");
    expect(almacen.enVivo).toBe(false);
    m.dispara("BUS:CONNECT");
    m.dispara("BUS:RECONNECTING");
    expect(almacen.enVivo).toBe(false);
  });

  it("si la conexión ya estaba abierta (otra pestaña la comparte), arranca encendido", async () => {
    const m = mundo();
    m.bus.workerState = "CONNECTED";
    const { almacen } = await crear(m);
    almacen.suscribir();
    await vi.advanceTimersByTimeAsync(0);
    expect(almacen.enVivo).toBe(true);
  });

  it("si el bus no arranca, queda apagado (no se finge)", async () => {
    const m = mundo();
    m.bus.start = async () => {
      throw new Error("sin bus");
    };
    const { almacen } = await crear(m);
    almacen.suscribir();
    await vi.advanceTimersByTimeAsync(0);
    expect(almacen.enVivo).toBe(false);
  });

  it("al reconectar se enciende y se trae la lista y la conversación abierta (lo perdido no llegó por avisos)", async () => {
    const { m, almacen } = await crear();
    almacen.suscribir();
    almacen.seleccionadaId = 7;
    m.llamadas.length = 0;
    m.dispara("BUS:RECONNECT");
    await vi.advanceTimersByTimeAsync(0);
    expect(almacen.enVivo).toBe(true);
    expect(m.llamadas.map((l) => l.metodo).sort()).toEqual(["ficha", "refrescar"]); // la lista y el hilo, en UNA llamada
  });

  it("los avisos del bus repintan la pantalla: las funciones que se le dejan usan el objeto reactivo", async () => {
    const { m, almacen, escrituras } = await crear();
    almacen.suscribir();
    m.dispara("BUS:CONNECT");
    expect(escrituras).toContain("enVivo");
    escrituras.length = 0;
    m.suscritos.get("dcasa_conversaciones/evento")!({ evento: "escribiendo", conversacion_id: 7, activo: true });
    expect(escrituras).toContain("leyó escribiendoBot");
    escrituras.length = 0;
    m.suscritos.get("dcasa_conversaciones/evento")!({ evento: "presencia", usuario_id: 3, conversacion_id: 7, anterior: null, escribiendo: false });
    expect(escrituras).toContain("leyó presencia");
  });

  it("al desuscribir se quitan las escuchas del bus y de la red", async () => {
    const { m, almacen } = await crear();
    almacen.suscribir();
    almacen.desuscribir();
    expect(m.suscritos.size).toBe(0);
    for (const tipo of ["BUS:CONNECT", "BUS:RECONNECT", "BUS:DISCONNECT", "BUS:RECONNECTING"]) expect(m.escuchasDe(tipo)).toEqual([]);
  });

  it("resincronizar no insiste si se sincronizó hace poco, ni si ya hay una en curso, ni antes de iniciar", async () => {
    const { m, almacen } = await crear();
    m.llamadas.length = 0;
    await almacen.resincronizar(20_000);
    expect(m.llamadas).toEqual([]); // se acaba de crear: ya está al día
    vi.advanceTimersByTime(21_000);
    await Promise.all([almacen.resincronizar(20_000), almacen.resincronizar(20_000)]);
    expect(m.llamadas.filter((l) => l.metodo === "lista" || l.metodo === "refrescar")).toHaveLength(1);
    almacen.iniciado = false;
    m.llamadas.length = 0;
    await almacen.resincronizar();
    expect(m.llamadas).toEqual([]);
  });

  it("al volver la red la pantalla se pone al día", async () => {
    const { m, almacen } = await crear();
    almacen.suscribir();
    m.llamadas.length = 0;
    (globalThis as any).window.dispatchEvent(new Event("online"));
    await vi.advanceTimersByTimeAsync(0);
    expect(m.llamadas.some((l) => l.metodo === "lista")).toBe(true);
  });
});

describe("los avisos del servidor", () => {
  const aviso = (m: ReturnType<typeof mundo>, e: object) => m.suscritos.get("dcasa_conversaciones/evento")!({ evento: "mensaje", autor: "cliente", ...e });

  it("un cambio en la conversación abierta se trae con UNA sola llamada (su fila + su hilo, no la lista entera)", async () => {
    const { m, almacen } = await crear();
    almacen.suscribir();
    almacen.seleccionadaId = 7;
    m.llamadas.length = 0;
    aviso(m, { conversacion_id: 7 });
    aviso(m, { conversacion_id: 7 }); // varios avisos juntos se atienden una vez
    await vi.advanceTimersByTimeAsync(500);
    expect(m.llamadas.map((l) => l.metodo).filter((x) => x !== "ficha")).toEqual(["refrescar"]);
    expect(m.llamadas[0].args).toEqual([expect.any(Object), 30, 7, 50, [7]]);
  });

  it("un cambio en OTRA conversación trae solo esa fila (incidente 9: antes, la lista entera en cada aviso)", async () => {
    const { m, almacen } = await crear();
    almacen.suscribir();
    almacen.seleccionadaId = 7;
    m.llamadas.length = 0;
    aviso(m, { conversacion_id: 9 });
    aviso(m, { conversacion_id: 4 });
    await vi.advanceTimersByTimeAsync(500);
    expect(m.llamadas.map((l) => l.metodo)).toEqual(["refrescar"]);
    expect(m.llamadas[0].args).toEqual([expect.any(Object), 30, null, 50, [9, 4]]);
  });

  it("en hora pico (varios avisos por segundo) hay a lo más una llamada cada 1,5 s, y nunca dos a la vez", async () => {
    const { m, almacen } = await crear();
    almacen.suscribir();
    m.llamadas.length = 0;
    let enCurso = 0;
    let maximo = 0;
    m.respuestas.refrescar = async (a) => {
      enCurso++;
      maximo = Math.max(maximo, enCurso);
      await new Promise((r) => setTimeout(r, 2000)); // un servidor ocupado
      enCurso--;
      return { filas: { conversaciones: [], fuera: a[4], total: 0, sin_leer_total: 0 }, hilo: null };
    };
    for (let i = 0; i < 40; i++) {
      aviso(m, { conversacion_id: 100 + i }); // 4 por segundo durante 10 s
      await vi.advanceTimersByTimeAsync(250);
    }
    await vi.advanceTimersByTimeAsync(10_000);
    const pedidas = m.llamadas.filter((l) => l.metodo === "refrescar");
    expect(maximo).toBe(1);
    expect(pedidas.length).toBeLessThanOrEqual(6); // antes: 40 listas enteras
    // Y no se pierde ninguna: cada conversación avisada se pidió en alguna tanda.
    expect(new Set(pedidas.flatMap((l) => l.args[4] as number[])).size).toBe(40);
    expect(m.llamadas.some((l) => l.metodo === "lista")).toBe(false);
  });

  it("las filas que llegan se ponen en su lugar, las que ya no van se quitan y las demás no se tocan", async () => {
    const { m, almacen } = await crear();
    const fila = (id: number, hora: string, extra = {}) => ({ id, nombre: `C${id}`, ultima_actividad: hora, sin_leer: 0, ...extra });
    almacen.lista = [fila(1, "2026-10-10T14:00:00Z"), fila(2, "2026-10-10T13:00:00Z"), fila(3, "2026-10-10T12:00:00Z")];
    almacen.hayMas = false;
    almacen.seleccionadaId = 3;
    m.respuestas.refrescar = () => ({
      filas: { conversaciones: [fila(3, "2026-10-10T15:00:00Z", { sin_leer: 2 }), fila(8, "2026-10-10T13:30:00Z")], fuera: [2], total: 3, sin_leer_total: 5 },
      hilo: null,
    });
    await almacen.refrescarFilas([3, 8, 2]);
    expect(almacen.lista.map((c: any) => c.id)).toEqual([3, 1, 8]);
    expect(almacen.conversacion.sin_leer).toBe(2); // la abierta se pone al día con su fila
    expect(almacen.total).toBe(3);
    expect(almacen.sinLeerTotal).toBe(5);
    expect(m.llamadas.some((l) => l.metodo === "lista")).toBe(false);
  });

  it("una fila nueva más vieja que la última cargada no se cuela si hay más páginas (llega al bajar)", async () => {
    const { m, almacen } = await crear();
    const fila = (id: number, hora: string) => ({ id, nombre: `C${id}`, ultima_actividad: hora, sin_leer: 0 });
    almacen.lista = [fila(1, "2026-10-10T14:00:00Z"), fila(2, "2026-10-10T13:00:00Z")];
    almacen.hayMas = true;
    m.respuestas.refrescar = () => ({ filas: { conversaciones: [fila(5, "2026-10-01T10:00:00Z")], fuera: [], total: 40, sin_leer_total: 0 }, hilo: null });
    await almacen.refrescarFilas([5]);
    expect(almacen.lista.map((c: any) => c.id)).toEqual([1, 2]);
    expect(almacen.hayMas).toBe(true);
  });

  it("con búsqueda, o con una carga completa en curso, se pide la lista entera (como antes)", async () => {
    const { m, almacen } = await crear();
    almacen.suscribir();
    almacen.filtros.busqueda = "karen";
    m.llamadas.length = 0;
    aviso(m, { conversacion_id: 9 });
    await vi.advanceTimersByTimeAsync(2000);
    expect(m.llamadas.map((l) => l.metodo)).toEqual(["lista"]);
  });

  it("si mientras llegaban las filas empezó una carga completa, no se aplican (manda la completa)", async () => {
    const { m, almacen } = await crear();
    let soltar!: () => void;
    const espera = new Promise<void>((r) => (soltar = r));
    m.respuestas.refrescar = () => espera.then(() => ({ filas: { conversaciones: [{ id: 99, ultima_actividad: "2026-10-10T15:00:00Z" }], fuera: [], total: 1, sin_leer_total: 0 }, hilo: null })) as any;
    const p = almacen.refrescarFilas([99]);
    almacen._numeroDeListado++; // la persona cambió un filtro
    soltar();
    await p;
    expect(almacen.lista).toEqual([]);
  });

  it("sin conversación abierta, refrescarTodo es solo la lista", async () => {
    const { m, almacen } = await crear();
    m.llamadas.length = 0;
    await almacen.refrescarTodo();
    expect(m.llamadas.map((l) => l.metodo)).toEqual(["lista"]);
  });

  it("si el servidor falla, la pantalla sigue (es tiempo real, no una orden)", async () => {
    const { m, almacen } = await crear();
    almacen.seleccionadaId = 7;
    m.respuestas.refrescar = () => {
      throw new Error("sin red");
    };
    await expect(almacen.refrescarTodo()).resolves.toBeUndefined();
  });

  it("si la conversación abierta cambió mientras llegaba la respuesta, no se pisa con la vieja", async () => {
    const { m, almacen } = await crear();
    almacen.seleccionadaId = 7;
    let soltar!: () => void;
    const espera = new Promise<void>((r) => (soltar = r));
    m.respuestas.refrescar = () => espera.then(() => ({ lista: { conversaciones: [], total: 0, hay_mas: false, sin_leer_total: 0 }, hilo: { mensajes: [{ id: 1, tipo: "mensaje", autor: "cliente", ts: "2026-10-10T15:00:00Z" }], programados: [], hay_mas: false, conversacion: { id: 7 } } })) as any;
    const p = almacen.refrescarTodo();
    almacen.seleccionadaId = 9; // la persona abrió otra
    almacen._numeroDeHilo++;
    soltar();
    await p;
    expect(almacen.mensajes).toEqual([]);
  });
});

describe("«Ana está viendo» / «escribiendo»", () => {
  const equipo = [
    { id: 3, nombre: "Ana Vendedora" },
    { id: 4, nombre: "Beto Vendedor" },
  ];

  async function conEquipo() {
    const r = await crear();
    r.almacen.equipo = equipo;
    r.almacen.suscribir();
    return r;
  }
  const evento = (m: ReturnType<typeof mundo>, e: object) => m.suscritos.get("dcasa_conversaciones/evento")!({ evento: "presencia", escribiendo: false, anterior: null, ...e });

  it("un aviso del bus pone a la persona en la conversación sin pedir nada al servidor", async () => {
    const { m, almacen } = await conEquipo();
    m.llamadas.length = 0;
    evento(m, { usuario_id: 3, conversacion_id: 7 });
    expect(almacen.quienVe(7)).toEqual([{ nombre: "Ana", escribiendo: false }]);
    await vi.advanceTimersByTimeAsync(1000);
    expect(m.llamadas).toEqual([]);
  });

  it("al cambiar de conversación sale de la anterior; al escribir, se marca", async () => {
    const { m, almacen } = await conEquipo();
    evento(m, { usuario_id: 3, conversacion_id: 7 });
    evento(m, { usuario_id: 4, conversacion_id: 7 });
    expect(almacen.quienVe(7).map((g: any) => g.nombre)).toEqual(["Ana", "Beto"]);
    evento(m, { usuario_id: 3, conversacion_id: 8, anterior: 7, escribiendo: true });
    expect(almacen.quienVe(7).map((g: any) => g.nombre)).toEqual(["Beto"]);
    expect(almacen.quienVe(8)).toEqual([{ nombre: "Ana", escribiendo: true }]);
    evento(m, { usuario_id: 3, conversacion_id: null, anterior: 8 }); // cerró la pantalla
    expect(almacen.quienVe(8)).toEqual([]);
  });

  it("sin nuevos pulsos, a los ~55 s se borra solo (alguien que cerró la pestaña sin avisar)", async () => {
    const { m, almacen } = await conEquipo();
    evento(m, { usuario_id: 3, conversacion_id: 7 });
    vi.advanceTimersByTime(54_000);
    expect(almacen.quienVe(7)).toHaveLength(1);
    vi.advanceTimersByTime(2_000);
    expect(almacen.quienVe(7)).toEqual([]);
  });

  it("alguien que no está en el equipo se muestra como «Alguien» (nunca rompe)", async () => {
    const { m, almacen } = await conEquipo();
    evento(m, { usuario_id: 99, conversacion_id: 7 });
    expect(almacen.quienVe(7)[0].nombre).toBe("Alguien");
  });

  it("el pulso trae el mapa completo del servidor y reemplaza lo que había (se corrige solo)", async () => {
    const { m, almacen } = await conEquipo();
    evento(m, { usuario_id: 4, conversacion_id: 7 });
    m.respuestas.presencia = () => ({ presencia: { 9: [{ usuario_id: 3, escribiendo: true }] } });
    almacen.seleccionadaId = 9;
    await almacen.latido(true);
    expect(m.llamadas.at(-1)).toEqual({ metodo: "presencia", args: [9, true] });
    expect(almacen.quienVe(7)).toEqual([]);
    expect(almacen.quienVe(9)).toEqual([{ nombre: "Ana", escribiendo: true }]);
  });

  it("si el pulso falla, la pantalla sigue (es un extra)", async () => {
    const { m, almacen } = await conEquipo();
    m.respuestas.presencia = () => {
      throw new Error("sin red");
    };
    await expect(almacen.latido()).resolves.toBeUndefined();
  });

  it("al teclear avisa «escribiendo» a lo más cada 4 s", async () => {
    const { m, almacen } = await conEquipo();
    m.llamadas.length = 0;
    almacen.avisarQueEscribo();
    almacen.avisarQueEscribo();
    vi.advanceTimersByTime(3_000);
    almacen.avisarQueEscribo();
    expect(m.llamadas.filter((l) => l.metodo === "presencia")).toHaveLength(1);
    vi.advanceTimersByTime(1_500);
    almacen.avisarQueEscribo();
    expect(m.llamadas.filter((l) => l.metodo === "presencia")).toHaveLength(2);
    expect(m.llamadas.every((l) => l.args[1] === true)).toBe(true);
  });

  it("abrir una conversación da un pulso enseguida; salir de la pantalla avisa que no hay ninguna abierta", async () => {
    const { m, almacen } = await conEquipo();
    m.llamadas.length = 0;
    await almacen.abrir(7);
    expect(m.llamadas.find((l) => l.metodo === "presencia")?.args).toEqual([7, false]);
    m.llamadas.length = 0;
    almacen.salir();
    expect(m.llamadas).toEqual([{ metodo: "presencia", args: [null, false] }]);
  });
});

describe("mi disponibilidad", () => {
  it("se marca al instante y se guarda; si falla, vuelve a como estaba y avisa", async () => {
    const { m, almacen } = await crear();
    await almacen.fijarDisponible(false);
    expect(almacen.disponible).toBe(false);
    expect(m.llamadas.at(-1)).toEqual({ metodo: "fijar_disponible", args: [false] });
    m.falla(new Error("sin red"));
    await almacen.fijarDisponible(true);
    expect(almacen.disponible).toBe(false);
    expect(m.avisos.length).toBe(1);
  });
});

describe("palomitas y reacciones en vivo (2026-11-07)", () => {
  const recibos = (m: ReturnType<typeof mundo>, cambios: object[]) => m.suscritos.get("dcasa_conversaciones/evento")!({ evento: "recibos", cambios });
  const abierta = async () => {
    const r = await crear();
    r.almacen.suscribir();
    r.almacen.seleccionadaId = 7;
    r.almacen.mensajes = [
      { id: 40, tipo: "mensaje", autor: "bot", estado_canal: "enviado", ts: "2026-10-10T14:59:00Z", adjuntos: [] },
      { id: 41, tipo: "mensaje", autor: "vendedora", estado_canal: null, ts: "2026-10-10T14:59:30Z", adjuntos: [] },
    ];
    r.m.llamadas.length = 0;
    return r;
  };

  it("en la conversación abierta, la palomita se pone al día ahí mismo, sin pedir NADA al servidor (son tres por mensaje)", async () => {
    const { m, almacen } = await abierta();
    recibos(m, [{ conversacion_id: 7, mensaje_id: 40, estado_canal: "entregado" }, { conversacion_id: 7, mensaje_id: 41, estado_canal: "leido" }]);
    await vi.advanceTimersByTimeAsync(1000);
    expect(almacen.mensajes.map((x: any) => x.estado_canal)).toEqual(["entregado", "leido"]);
    expect(m.llamadas).toEqual([]);
  });

  it("la palomita en vivo trae sus horas: «Entregado 10:00» y «Leído 10:01» al pasar el mouse, sin recargar (revisión 2026-11-07)", async () => {
    const { m, almacen } = await abierta();
    recibos(m, [{ conversacion_id: 7, mensaje_id: 40, estado_canal: "leido", canal_entregado_en: "2026-10-10T15:00:00Z", canal_leido_en: "2026-10-10T15:01:00Z" }]);
    await vi.advanceTimersByTimeAsync(1000);
    const m40 = almacen.mensajes.find((x: any) => x.id === 40);
    expect([m40.estado_canal, m40.canal_entregado_en, m40.canal_leido_en]).toEqual(["leido", "2026-10-10T15:00:00Z", "2026-10-10T15:01:00Z"]);
    // Un aviso sin horas (un Odoo de antes) no borra las que ya había.
    recibos(m, [{ conversacion_id: 7, mensaje_id: 40, estado_canal: "leido" }]);
    expect(almacen.mensajes.find((x: any) => x.id === 40).canal_leido_en).toBe("2026-10-10T15:01:00Z");
    expect(m.llamadas).toEqual([]);
  });

  it("de otra conversación: nada (ni la lista: no es un mensaje nuevo, no suena ni sube «sin leer»)", async () => {
    const { m, almacen } = await abierta();
    const sinVer = almacen.nuevosSinVer;
    recibos(m, [{ conversacion_id: 9, mensaje_id: 90, estado_canal: "leido", reaccion: true }]);
    await vi.advanceTimersByTimeAsync(1000);
    expect(m.llamadas).toEqual([]);
    expect(m.avisos).toEqual([]);
    expect(almacen.nuevosSinVer).toBe(sinVer);
  });

  it("una reacción o un «no llegó» en la abierta traen el hilo UNA vez por tanda (el emoji y el motivo no viajan por el bus)", async () => {
    const { m } = await abierta();
    recibos(m, [{ conversacion_id: 7, mensaje_id: 40, estado_canal: "enviado", reaccion: true }]);
    recibos(m, [{ conversacion_id: 7, mensaje_id: 41, estado_canal: "fallido" }]);
    await vi.advanceTimersByTimeAsync(1000);
    expect(m.llamadas.map((l) => l.metodo).filter((x) => x !== "ficha")).toEqual(["hilo"]);
  });

  it("«Responder»: la cita queda en el borrador de ESA conversación, viaja al enviar y se va al vaciar", async () => {
    const { m, almacen } = await abierta();
    almacen.borrador.modo = "nota";
    almacen.citar({ id: 39, quien: "Cliente", texto: "este" });
    expect(almacen.borrador.cita).toEqual({ id: 39, quien: "Cliente", texto: "este" });
    expect(almacen.borrador.modo).toBe("respuesta"); // una nota no sale al cliente: no lleva cita
    m.respuestas.enviar_respuesta = () => ({ mensaje: { id: 50 }, enviado: true, conversacion: { id: 7 } });
    await almacen.enviar("Sí, esa misma", [], null, 39);
    expect(m.llamadas.find((l) => l.metodo === "enviar_respuesta")?.args).toEqual([7, "Sí, esa misma", [], null, 39]);
    almacen.vaciarBorrador();
    expect(almacen.borrador.cita).toBeNull();
    almacen.citar({ id: 39, quien: "Cliente", texto: "este" });
    almacen.quitarCita();
    expect(almacen.borrador.cita).toBeNull();
  });
});

// ---------------------------------------------------------------------------------------------------------------------
// El sondeo (2026-12-11): UN temporizador por pantalla, quieto con la pestaña escondida, con retroceso si el servidor
// tarda o falla. Medido en Cloudflare: `refrescar` y `presencia` eran el 59 % de las solicitudes de un día.
// ---------------------------------------------------------------------------------------------------------------------
const RUTA_UTILIDADES = new URL("../../../addons/dcasa_conversaciones/static/src/js/utilidades.js", import.meta.url).href;

/** Una pestaña de mentira: `ver("hidden")` la esconde y `ver("visible")` la muestra, avisando como lo hace el navegador. */
function conPestana() {
  const doc: any = new EventTarget();
  doc.visibilityState = "visible";
  (globalThis as any).document = doc;
  return {
    doc,
    ver: (estado: "visible" | "hidden") => {
      doc.visibilityState = estado;
      doc.dispatchEvent(new Event("visibilitychange"));
    },
  };
}
const veces = (m: ReturnType<typeof mundo>, metodo: string) => m.llamadas.filter((l) => l.metodo === metodo).length;
const avisoDelBus = (m: ReturnType<typeof mundo>, e: object = {}) =>
  m.suscritos.get("dcasa_conversaciones/evento")!({ evento: "mensaje", autor: "cliente", conversacion_id: 9, ...e });

describe("el sondeo de la pantalla", () => {
  afterEach(() => {
    delete (globalThis as any).document;
  });

  it("a la vista: un pulso cada 20 s con UN solo temporizador; al cerrar la pantalla se cancela y no queda nada", async () => {
    conPestana();
    const { m, almacen } = await crear();
    almacen.iniciarSondeo();
    almacen.iniciarSondeo(); // dos veces: sigue habiendo uno solo
    expect(vi.getTimerCount()).toBe(1);
    await vi.advanceTimersByTimeAsync(60_000);
    expect(veces(m, "presencia")).toBe(3); // a los 20, 40 y 60 s: lo mismo de siempre
    expect(vi.getTimerCount()).toBe(1);
    almacen.detenerSondeo();
    expect(vi.getTimerCount()).toBe(0);
    m.llamadas.length = 0;
    await vi.advanceTimersByTimeAsync(120_000);
    expect(m.llamadas).toEqual([]);
  });

  it("el reloj de las horas relativas sigue cada 30 s a la vista", async () => {
    conPestana();
    const { almacen } = await crear();
    almacen.iniciarSondeo();
    const antes = almacen.ahora;
    await vi.advanceTimersByTimeAsync(31_000);
    expect(almacen.ahora).toBeGreaterThan(antes);
    almacen.detenerSondeo();
  });

  it("escondida: sin temporizador, sin pulsos y sin llamadas; al volver a verla, UNA actualización inmediata", async () => {
    const { ver } = conPestana();
    const { m, almacen } = await crear();
    almacen.iniciarSondeo();
    ver("hidden");
    expect(vi.getTimerCount()).toBe(0);
    await vi.advanceTimersByTimeAsync(180_000);
    expect(m.llamadas).toEqual([]);
    ver("visible");
    await vi.advanceTimersByTimeAsync(0);
    expect(veces(m, "presencia")).toBe(1); // vuelve a aparecer como «viendo»
    expect(veces(m, "lista")).toBe(1); // se pone al día
    expect(m.llamadas).toHaveLength(2);
    expect(vi.getTimerCount()).toBe(1); // y el temporizador sigue, uno solo
    almacen.detenerSondeo();
  });

  it("cambiar de pestaña a cada rato no multiplica las llamadas (el pulso y la puesta al día no se repiten)", async () => {
    const { ver } = conPestana();
    const { m, almacen } = await crear();
    almacen.iniciarSondeo();
    await vi.advanceTimersByTimeAsync(25_000);
    m.llamadas.length = 0;
    for (let i = 0; i < 10; i++) {
      ver("hidden");
      ver("visible");
      await vi.advanceTimersByTimeAsync(500);
    }
    expect(veces(m, "presencia")).toBeLessThanOrEqual(1);
    expect(veces(m, "lista")).toBeLessThanOrEqual(1);
    almacen.detenerSondeo();
  });

  it("escondida con avisos del bus: no pregunta nada; al volver, UNA llamada trae la lista y la conversación abierta", async () => {
    const { ver } = conPestana();
    const { m, almacen } = await crear();
    almacen.suscribir();
    almacen.iniciarSondeo();
    almacen.seleccionadaId = 7;
    ver("hidden");
    m.llamadas.length = 0;
    for (let i = 0; i < 30; i++) {
      avisoDelBus(m, { conversacion_id: 7 + (i % 3) }); // hora pico mientras nadie mira
      await vi.advanceTimersByTimeAsync(400);
    }
    await vi.advanceTimersByTimeAsync(20_000);
    expect(m.llamadas).toEqual([]);
    ver("visible");
    await vi.advanceTimersByTimeAsync(2_000);
    expect(veces(m, "refrescar")).toBe(1);
    expect(m.llamadas.find((l) => l.metodo === "refrescar")!.args).toEqual([expect.any(Object), 30, 7, 50]); // lista + hilo, sin ids
    expect(veces(m, "lista")).toBe(0);
    m.llamadas.length = 0;
    await vi.advanceTimersByTimeAsync(10_000);
    expect(veces(m, "refrescar")).toBe(0); // los avisos juntados no se repiten
    almacen.detenerSondeo();
    almacen.desuscribir();
  });

  it("a la vista el aviso de un mensaje nuevo sigue igual: una llamada con solo esa fila a los 0,35 s y el aviso «escribió»", async () => {
    conPestana();
    const { m, almacen } = await crear();
    almacen.suscribir();
    almacen.iniciarSondeo();
    m.respuestas.refrescar = () => ({
      filas: { conversaciones: [{ id: 9, nombre: "Karen", ultima_actividad: "2026-10-10T15:00:00Z", sin_leer: 1 }], fuera: [], total: 1, sin_leer_total: 1 },
      hilo: null,
    });
    m.llamadas.length = 0;
    avisoDelBus(m, { conversacion_id: 9 });
    await vi.advanceTimersByTimeAsync(400);
    expect(m.llamadas.map((l) => l.metodo)).toEqual(["refrescar"]);
    expect(m.avisos).toEqual(["Karen escribió."]);
    expect(almacen.sinLeerTotal).toBe(1);
    almacen.detenerSondeo();
    almacen.desuscribir();
  });

  it("una ventana visible pero sin el foco (otro monitor) sigue en vivo: solo la escondida se pausa", async () => {
    const { doc } = conPestana();
    doc.hasFocus = () => false;
    const { m, almacen } = await crear();
    almacen.suscribir();
    almacen.iniciarSondeo();
    m.llamadas.length = 0;
    avisoDelBus(m, { conversacion_id: 9 });
    await vi.advanceTimersByTimeAsync(400);
    expect(veces(m, "refrescar")).toBe(1);
    await vi.advanceTimersByTimeAsync(20_000);
    expect(veces(m, "presencia")).toBe(1);
    almacen.detenerSondeo();
    almacen.desuscribir();
  });

  it("palomitas con reacción en una pestaña escondida: no se pide el hilo; al volver se trae", async () => {
    const { ver } = conPestana();
    const { m, almacen } = await crear();
    almacen.suscribir();
    almacen.iniciarSondeo();
    almacen.seleccionadaId = 7;
    almacen.mensajes = [{ id: 40, tipo: "mensaje", autor: "bot", estado_canal: "enviado", ts: "2026-10-10T14:59:00Z", adjuntos: [] }];
    ver("hidden");
    m.llamadas.length = 0;
    m.suscritos.get("dcasa_conversaciones/evento")!({ evento: "recibos", cambios: [{ conversacion_id: 7, mensaje_id: 40, estado_canal: "entregado", reaccion: true }] });
    await vi.advanceTimersByTimeAsync(2_000);
    expect(almacen.mensajes[0].estado_canal).toBe("entregado"); // la palomita sí se pone (no cuesta nada)
    expect(m.llamadas).toEqual([]);
    ver("visible");
    await vi.advanceTimersByTimeAsync(1_000);
    expect(veces(m, "refrescar")).toBe(1);
    almacen.detenerSondeo();
    almacen.desuscribir();
  });

  it("sin conexión en vivo se revisa sola cada 30 s, y con la pestaña escondida no", async () => {
    const { ver } = conPestana();
    const { m, almacen } = await crear();
    almacen.iniciarSondeo(); // enVivo = false: nunca conectó
    await vi.advanceTimersByTimeAsync(61_000);
    expect(veces(m, "lista")).toBe(2); // a los 30 y 60 s, como antes
    ver("hidden");
    m.llamadas.length = 0;
    await vi.advanceTimersByTimeAsync(300_000);
    expect(m.llamadas).toEqual([]);
    almacen.detenerSondeo();
  });

  it("sin conexión en vivo y con el servidor caído, la revisión se espacia en vez de insistir cada 30 s", async () => {
    conPestana();
    const { m, almacen } = await crear();
    m.respuestas.lista = () => {
      throw new Error("sin servidor");
    };
    almacen.iniciarSondeo();
    await vi.advanceTimersByTimeAsync(600_000); // 10 minutos
    expect(veces(m, "lista")).toBeLessThanOrEqual(7); // antes: 20
    expect(veces(m, "lista")).toBeGreaterThanOrEqual(3);
    almacen.detenerSondeo();
  });

  it("si la conexión parpadea (10 reconexiones en 2 s) se pide una vez al instante y UNA más al cumplirse la pausa", async () => {
    conPestana();
    const { m, almacen } = await crear();
    almacen.suscribir();
    m.llamadas.length = 0;
    for (let i = 0; i < 10; i++) {
      m.dispara("BUS:DISCONNECT");
      m.dispara("BUS:RECONNECT");
      await vi.advanceTimersByTimeAsync(200);
    }
    expect(veces(m, "lista")).toBe(1);
    await vi.advanceTimersByTimeAsync(5_000);
    expect(veces(m, "lista")).toBe(2); // lo perdido durante el parpadeo se trae igual
    await vi.advanceTimersByTimeAsync(30_000);
    expect(veces(m, "lista")).toBe(2);
    almacen.desuscribir();
  });

  it("la red que vuelve con la pestaña escondida no pregunta: espera a que se vea", async () => {
    const { ver } = conPestana();
    const { m, almacen } = await crear();
    almacen.suscribir();
    almacen.iniciarSondeo();
    ver("hidden");
    m.llamadas.length = 0;
    (globalThis as any).window.dispatchEvent(new Event("online"));
    await vi.advanceTimersByTimeAsync(10_000);
    expect(m.llamadas).toEqual([]);
    ver("visible");
    await vi.advanceTimersByTimeAsync(0);
    expect(veces(m, "lista")).toBe(1);
    almacen.detenerSondeo();
    almacen.desuscribir();
  });
});

describe("retroceso cuando el servidor tarda o falla", () => {
  afterEach(() => {
    delete (globalThis as any).document;
  });

  it("si los avisos fallan, se reintenta cada vez más espaciado y pocas veces, y al volver el servidor todo vuelve a la normalidad", async () => {
    const { m, almacen } = await crear();
    almacen.suscribir();
    const salidas: number[] = [];
    let fallar = true;
    m.respuestas.refrescar = (a) => {
      salidas.push(Date.now());
      if (fallar) throw new Error("502");
      return { filas: { conversaciones: [], fuera: a[4], total: 0, sin_leer_total: 0 }, hilo: null };
    };
    const t0 = Date.now();
    avisoDelBus(m);
    await vi.advanceTimersByTimeAsync(300_000);
    expect(salidas).toHaveLength(5); // 1 intento + 4 reintentos, no uno cada 1,5 s para siempre
    const huecos = salidas.slice(1).map((t, i) => t - salidas[i]);
    expect(huecos[0]).toBeGreaterThanOrEqual(3_000);
    for (let i = 1; i < huecos.length; i++) expect(huecos[i]).toBeGreaterThan(huecos[i - 1]); // crece
    expect(Math.max(...huecos)).toBeLessThanOrEqual(30_000);
    expect(salidas[0] - t0).toBeLessThan(1_000); // el primero, sin demora
    // El servidor se recupera: un aviso nuevo se atiende (tras la pausa que quedó) y la pausa vuelve a ser la de siempre.
    fallar = false;
    avisoDelBus(m, { conversacion_id: 11 });
    await vi.advanceTimersByTimeAsync(40_000);
    expect(salidas).toHaveLength(6);
    salidas.length = 0;
    avisoDelBus(m, { conversacion_id: 12 });
    await vi.advanceTimersByTimeAsync(400);
    expect(salidas).toHaveLength(1);
    almacen.desuscribir();
  });

  it("si el servidor tarda 3 s en contestar, la pausa pasa a ser el doble (6 s); con respuestas rápidas sigue siendo 1,5 s", async () => {
    const { m, almacen } = await crear();
    almacen.suscribir();
    const salidas: number[] = [];
    let tarda = 3_000;
    m.respuestas.refrescar = async (a) => {
      salidas.push(Date.now());
      await new Promise((r) => setTimeout(r, tarda));
      return { filas: { conversaciones: [], fuera: a[4], total: 0, sin_leer_total: 0 }, hilo: null };
    };
    avisoDelBus(m, { conversacion_id: 1 });
    await vi.advanceTimersByTimeAsync(500);
    avisoDelBus(m, { conversacion_id: 2 }); // llega mientras la primera tanda espera al servidor
    await vi.advanceTimersByTimeAsync(20_000);
    expect(salidas).toHaveLength(2);
    expect(salidas[1] - salidas[0]).toBeGreaterThanOrEqual(6_000);
    // El servidor se pone rápido (50 ms): otra vez 1,5 s entre tandas.
    tarda = 50;
    salidas.length = 0;
    avisoDelBus(m, { conversacion_id: 3 });
    await vi.advanceTimersByTimeAsync(10_000);
    avisoDelBus(m, { conversacion_id: 4 });
    await vi.advanceTimersByTimeAsync(10_000);
    avisoDelBus(m, { conversacion_id: 5 });
    await vi.advanceTimersByTimeAsync(400);
    avisoDelBus(m, { conversacion_id: 6 });
    await vi.advanceTimersByTimeAsync(2_000);
    expect(salidas.length).toBe(4);
    expect(salidas[3] - salidas[2]).toBeLessThanOrEqual(1_600);
    almacen.desuscribir();
  });

  it("un pulso que no contesta no se apila: mientras el anterior sigue en camino no sale otro", async () => {
    conPestana();
    const { m, almacen } = await crear();
    m.respuestas.presencia = () => new Promise(() => {}); // nunca contesta
    almacen.iniciarSondeo();
    await vi.advanceTimersByTimeAsync(60_000);
    expect(veces(m, "presencia")).toBe(1);
    await vi.advanceTimersByTimeAsync(60_000); // pasado el plazo (45 s) se da por perdido y se manda otro
    expect(veces(m, "presencia")).toBeGreaterThanOrEqual(2);
    almacen.detenerSondeo();
  });

  it("si el pulso falla, el siguiente tarda el doble cada vez (con tope), y al volver el servidor se normaliza", async () => {
    conPestana();
    const { m, almacen } = await crear();
    let falla = true;
    m.respuestas.presencia = () => {
      if (falla) throw new Error("502");
      return { presencia: {} };
    };
    almacen.iniciarSondeo();
    await vi.advanceTimersByTimeAsync(300_000); // 5 minutos con el servidor caído
    expect(veces(m, "presencia")).toBeLessThanOrEqual(5); // antes: 15
    falla = false;
    await vi.advanceTimersByTimeAsync(130_000);
    m.llamadas.length = 0;
    await vi.advanceTimersByTimeAsync(60_000);
    expect(veces(m, "presencia")).toBe(3); // otra vez cada 20 s
    almacen.detenerSondeo();
  });

  it("dos pulsos iguales casi a la vez (un doble disparo) son uno; uno distinto (escribiendo) sí sale", async () => {
    const { m, almacen } = await crear();
    m.llamadas.length = 0;
    almacen.latido();
    almacen.latido();
    expect(m.llamadas).toHaveLength(1);
    almacen.latido(true);
    expect(m.llamadas).toHaveLength(2);
    await vi.advanceTimersByTimeAsync(0);
    // Con un pulso reciente que salió bien, el de «volver a la pestaña» no se repite.
    m.llamadas.length = 0;
    await almacen.latido(false, { sinPasarDe: 10_000 });
    expect(m.llamadas).toHaveLength(0);
    vi.advanceTimersByTime(11_000);
    await almacen.latido(false, { sinPasarDe: 10_000 });
    expect(m.llamadas).toHaveLength(1);
  });
});

describe("ayudas del sondeo (utilidades.js)", () => {
  afterEach(() => {
    delete (globalThis as any).document;
  });

  it("esperaConRetroceso: la base si todo va bien; el doble de lo que tardó; el doble por cada fallo; nunca más que el tope", async () => {
    const { esperaConRetroceso } = (await import(/* @vite-ignore */ RUTA_UTILIDADES)) as any;
    expect(esperaConRetroceso(1500)).toBe(1500);
    expect(esperaConRetroceso(1500, { duracion: 500 })).toBe(1500); // un servidor sano: sin cambios
    expect(esperaConRetroceso(1500, { duracion: 3000 })).toBe(6000);
    expect(esperaConRetroceso(1500, { fallos: 1 })).toBe(3000);
    expect(esperaConRetroceso(1500, { fallos: 3, tope: 30000 })).toBe(12000);
    expect(esperaConRetroceso(1500, { fallos: 3 })).toBe(9000); // tope por omisión: 6 veces la base
    expect(esperaConRetroceso(1500, { fallos: 50, tope: 30000 })).toBe(30000);
    expect(esperaConRetroceso(20000, { fallos: 2 })).toBe(80000);
    expect(esperaConRetroceso(20000, { fallos: 9 })).toBe(120000); // tope por omisión: 6 veces la base
  });

  it("RefrescoPeriodico (Resumen, Reparto y Conexiones): cada tanto con la pestaña a la vista, nada escondida, UNA al volver si ya tocaba", async () => {
    const { RefrescoPeriodico } = (await import(/* @vite-ignore */ RUTA_UTILIDADES)) as any;
    const { ver } = conPestana();
    let llamadas = 0;
    const refresco = new RefrescoPeriodico(() => llamadas++, 60_000);
    refresco.iniciar();
    refresco.iniciar(); // dos veces: un solo temporizador
    expect(vi.getTimerCount()).toBe(1);
    await vi.advanceTimersByTimeAsync(180_000);
    expect(llamadas).toBe(3); // a los 60, 120 y 180 s: como el setInterval de antes
    ver("hidden");
    expect(vi.getTimerCount()).toBe(0);
    await vi.advanceTimersByTimeAsync(600_000);
    expect(llamadas).toBe(3); // escondida: ninguna
    ver("visible");
    expect(llamadas).toBe(4); // al volver, UNA enseguida (ya tocaba)
    ver("hidden");
    ver("visible");
    expect(llamadas).toBe(4); // cambiar de pestaña a cada rato no multiplica
    expect(vi.getTimerCount()).toBe(1);
    refresco.detener();
    expect(vi.getTimerCount()).toBe(0);
    await vi.advanceTimersByTimeAsync(300_000);
    expect(llamadas).toBe(4);
  });

  it("pestanaVisible: sin document (pruebas) se da por vista; escondida, no", async () => {
    const { pestanaVisible } = (await import(/* @vite-ignore */ RUTA_UTILIDADES)) as any;
    expect(pestanaVisible()).toBe(true);
    (globalThis as any).document = { visibilityState: "hidden" };
    expect(pestanaVisible()).toBe(false);
    (globalThis as any).document = { visibilityState: "visible" };
    expect(pestanaVisible()).toBe(true);
  });
});
