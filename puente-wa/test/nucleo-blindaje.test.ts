import { afterEach, describe, expect, it, vi } from "vitest";
import { PRESENCIA_CADA_MS, PRESENCIA_MAX_MS, QR_PEDIDO_VIGENTE_MS, VERSION_PLAZO_MS, crearNucleo } from "../contenedor/nucleo.mjs";
import { CLIENTE, CREDS_VINCULADAS, NEGOCIO, crearBaileysFalso, crearPuenteFalso, msgTexto } from "./ayuda/baileys";
import { QR_CRUDO, asentar, montar, type Montado } from "./ayuda/nucleo";

// El blindaje del puente por QR (auditoría del 2026-12-03): que no muera, que no se pelee con WhatsApp y que
// no pierda mensajes. Todo con un doble de Baileys; nada de esto toca WhatsApp de verdad.

let activos: Montado[] = [];
function nuevo(o: Parameters<typeof montar>[0] = {}) {
  const m = montar(o);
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

/** Lo que hace Baileys al escanear: pone `me` en las credenciales, avisa y WhatsApp cierra con 515. */
function escanear(m: Montado) {
  Object.assign(m.sock.config.auth.creds, { me: { id: NEGOCIO } });
  m.sock.ev.emit("creds.update", {});
  m.sock.conexion({ isNewLogin: true });
  m.sock.cierre(515);
}

describe("vincular: la carrera del cierre 515 tras escanear", () => {
  it("espera a que las credenciales nuevas estén guardadas ANTES de reconectar", async () => {
    vi.useFakeTimers();
    const m = nuevo();
    m.puente.demoraCredsMs = 4000; // el Worker tarda 4 s en guardar (contenedor de 1/16 de CPU, despliegue en curso…)
    await m.nucleo.arrancar();
    m.sock.conexion({ qr: QR_CRUDO });
    await vi.advanceTimersByTimeAsync(10);
    escanear(m);

    // Al segundo (cuando antes se releía la sesión) todavía NO hay socket nuevo: se está esperando la escritura.
    await vi.advanceTimersByTimeAsync(1500);
    expect(m.baileys.makeWASocket).toHaveBeenCalledOnce();
    expect(m.puente.kv.has("creds")).toBe(false);

    await vi.advanceTimersByTimeAsync(3000);
    expect(m.baileys.makeWASocket).toHaveBeenCalledTimes(2);
    // El socket nuevo entra como el dispositivo YA vinculado (con `me`), no pide otro QR.
    expect(m.sock.config.auth.creds.me).toEqual({ id: NEGOCIO });
    expect(JSON.parse(m.puente.kv.get("creds")!).me).toEqual({ id: NEGOCIO });
    m.sock.conexion({ connection: "open" });
    expect(m.nucleo.estado.conexion).toBe("conectada");
  });

  it("si lo guardado no llegó a tiempo, usa lo de memoria (vinculado) y lo vuelve a guardar: nunca sale otro QR", async () => {
    vi.useFakeTimers();
    const m = nuevo();
    m.puente.demoraCredsMs = 60_000; // peor caso: la escritura no termina dentro de los 10 s de espera
    await m.nucleo.arrancar();
    m.sock.conexion({ qr: QR_CRUDO });
    await vi.advanceTimersByTimeAsync(10);
    escanear(m);
    await vi.advanceTimersByTimeAsync(11_500);
    expect(m.baileys.makeWASocket).toHaveBeenCalledTimes(2);
    expect(m.puente.kv.has("creds")).toBe(false); // lo guardado sigue sin la vinculación…
    expect(m.sock.config.auth.creds.me).toEqual({ id: NEGOCIO }); // …pero el socket nuevo ya la lleva
    await vi.advanceTimersByTimeAsync(120_000);
    expect(JSON.parse(m.puente.kv.get("creds")!).me).toEqual({ id: NEGOCIO }); // y termina guardada
  });

  it("los cambios de credenciales se guardan en fila, y uno que falló se reintenta en la siguiente vigilancia", async () => {
    const m = nuevo({ vinculada: true });
    await conectado(m);
    m.puente.llamadas.length = 0;
    m.puente.fallar(4, 503); // el Worker contesta 503 a la escritura y a sus tres reintentos (0, 1, 3 y 6 s)
    m.sock.ev.emit("creds.update", {});
    await asentar();
    expect(m.puente.llamadas.filter((l) => l.metodo === "PUT")).toHaveLength(4);
    expect((await m.get("/estado")).cuerpo.credencialesSinGuardar).toBe(true);
    expect(m.nucleo.estado.ultimoError).toContain("saveCreds");

    m.nucleo.vigilar(); // el vigilante lo vuelve a intentar: ya no se pierde
    await asentar();
    expect((await m.get("/estado")).cuerpo.credencialesSinGuardar).toBe(false);
    expect(m.puente.llamadas.filter((l) => l.metodo === "PUT")).toHaveLength(5);
  });
});

describe("QR a pedido", () => {
  it("al acabarse una tanda sin que nadie pida el código, el puente queda quieto (no genera códigos 24/7)", async () => {
    vi.useFakeTimers();
    const m = nuevo();
    await m.nucleo.arrancar();
    m.sock.conexion({ qr: QR_CRUDO });
    await vi.advanceTimersByTimeAsync(160_000); // la tanda entera
    m.sock.cierre(408); // «QR refs attempts ended»
    await vi.advanceTimersByTimeAsync(60 * 60_000);
    expect(m.baileys.makeWASocket).toHaveBeenCalledOnce();
    expect(m.nucleo.estado).toMatchObject({ conexion: "esperando-qr", qrEnReposo: true });
    expect(m.sock.ended).toBe(true);
  });

  it("pedir el código lo despierta: sale uno en un segundo, y mientras lo pidan siguen saliendo tandas", async () => {
    vi.useFakeTimers();
    const m = nuevo();
    await m.nucleo.arrancar();
    m.sock.conexion({ qr: QR_CRUDO });
    await vi.advanceTimersByTimeAsync(160_000);
    m.sock.cierre(408);
    await vi.advanceTimersByTimeAsync(30 * 60_000); // media hora en reposo

    const r = (await m.get("/qr")).cuerpo; // alguien abre la pantalla
    expect(r).toMatchObject({ qr: null, preparando: true, estado: "arrancando" });
    await vi.advanceTimersByTimeAsync(1100);
    expect(m.baileys.makeWASocket).toHaveBeenCalledTimes(2);
    m.sock.conexion({ qr: `${QR_CRUDO}-2` });
    await vi.advanceTimersByTimeAsync(10);
    expect((await m.get("/qr")).cuerpo.qr).not.toBe(null);

    // Se acaba esa tanda con la pantalla todavía abierta: otra en un segundo.
    await vi.advanceTimersByTimeAsync(100_000);
    await m.get("/qr");
    m.sock.cierre(408);
    expect((await m.get("/qr")).cuerpo).toMatchObject({ qr: null, preparando: true });
    await vi.advanceTimersByTimeAsync(1100);
    expect(m.baileys.makeWASocket).toHaveBeenCalledTimes(3);
    m.sock.conexion({ qr: `${QR_CRUDO}-3` });

    // Cierran la pantalla: pasados 5 min sin pedidos, la siguiente tanda ya no se abre.
    await vi.advanceTimersByTimeAsync(QR_PEDIDO_VIGENTE_MS + 1000);
    m.sock.cierre(408);
    await vi.advanceTimersByTimeAsync(10 * 60_000);
    expect(m.baileys.makeWASocket).toHaveBeenCalledTimes(3);
    expect(m.nucleo.estado.qrEnReposo).toBe(true);
  });

  it("sin vincular, un intento que se queda colgado sin dar código tampoco se recicla si nadie lo pide", async () => {
    vi.useFakeTimers();
    const m = nuevo();
    await m.nucleo.arrancar(); // el socket nunca da un QR ni se cierra
    await vi.advanceTimersByTimeAsync(60 * 60_000);
    expect(m.baileys.makeWASocket).toHaveBeenCalledOnce();
    expect(m.nucleo.estado).toMatchObject({ conexion: "esperando-qr", qrEnReposo: true, rescatesDelVigilante: 0 });
  });

  it("una tanda que muere enseguida es una falla: la siguiente espera cada vez más (nunca un bucle)", async () => {
    vi.useFakeTimers();
    const m = nuevo();
    await m.nucleo.arrancar();
    const esperas: number[] = [];
    for (let i = 0; i < 4; i++) {
      await m.get("/qr"); // la pantalla sigue pidiendo
      await vi.advanceTimersByTimeAsync(2000);
      m.sock.cierre(408); // WhatsApp cierra a los 2 s, sin dar códigos
      esperas.push(m.espera());
      await vi.advanceTimersByTimeAsync(m.espera() + 1);
    }
    expect(esperas).toEqual([3000, 6000, 12_000, 24_000]);
  });

  it("desvinculada: no reconecta sola, pero el siguiente pedido de QR empieza de cero", async () => {
    vi.useFakeTimers();
    const m = nuevo({ vinculada: true });
    await conectado(m);
    await vi.advanceTimersByTimeAsync(10 * 60_000);
    m.sock.cierre(401); // la quitaron desde el teléfono
    await vi.advanceTimersByTimeAsync(24 * 60 * 60_000);
    expect(m.baileys.makeWASocket).toHaveBeenCalledOnce(); // un día entero sin tocar WhatsApp
    expect(m.nucleo.estado.conexion).toBe("desvinculada");

    await m.get("/qr"); // una persona pide el código
    await vi.advanceTimersByTimeAsync(1100);
    expect(m.baileys.makeWASocket).toHaveBeenCalledTimes(2);
    expect(m.sock.config.auth.creds.me).toBeUndefined(); // credenciales nuevas, no las muertas
  });

  it("si WhatsApp rechaza una y otra vez el intento (401 enseguida), pedir el código no arma un bucle", async () => {
    vi.useFakeTimers();
    const m = nuevo();
    await m.nucleo.arrancar();
    const esperas: number[] = [];
    for (let i = 0; i < 3; i++) {
      m.sock.cierre(401);
      await vi.advanceTimersByTimeAsync(5);
      await m.get("/qr"); // la pantalla sigue preguntando cada 2 s
      esperas.push(m.espera());
      await vi.advanceTimersByTimeAsync(m.espera() + 1);
    }
    expect(esperas).toEqual([3000, 6000, 12_000]);
  });

  it("«vinculando»: sin sesión, o con un QR mostrado hace poco, se le dice al Worker que espere a la persona", async () => {
    vi.useFakeTimers();
    const sin = nuevo();
    await sin.nucleo.arrancar();
    expect((await sin.get("/estado")).cuerpo.vinculando).toBe(true);

    const con = nuevo({ vinculada: true });
    await con.nucleo.arrancar();
    expect((await con.get("/estado")).cuerpo.vinculando).toBe(false);
    con.sock.conexion({ connection: "open" });
    expect((await con.get("/estado")).cuerpo.vinculando).toBe(false);

    // Recién escaneado: «cerrada» unos segundos (515), pero sigue contando como vinculando.
    sin.sock.conexion({ qr: QR_CRUDO });
    await vi.advanceTimersByTimeAsync(10);
    escanear(sin);
    expect((await sin.get("/estado")).cuerpo).toMatchObject({ conexion: "cerrada", vinculando: true });
  });
});

describe("cierres que esperan a una persona", () => {
  it.each([
    [402, "restringió"],
    [403, "no deja entrar"],
    [406, "cerró la cuenta"],
  ])("cierre %i (WhatsApp restringió o cerró la cuenta): queda «bloqueada» y NO reintenta nunca", async (codigo, texto) => {
    vi.useFakeTimers();
    const m = nuevo({ vinculada: true });
    await conectado(m);
    m.sock.cierre(codigo);
    await vi.advanceTimersByTimeAsync(10);
    expect(m.nucleo.estado).toMatchObject({ conexion: "bloqueada", bloqueo: { codigo } });
    expect(m.nucleo.estado.ultimoError).toContain(texto);
    await vi.advanceTimersByTimeAsync(24 * 60 * 60_000);
    expect(m.baileys.makeWASocket).toHaveBeenCalledOnce(); // ni un intento más contra un bloqueo
    expect(m.puente.kv.has("creds")).toBe(true); // la sesión NO se borra
    expect((await m.post("/reconectar", "")).status).toBe(409);
    await m.get("/qr"); // pedir el QR tampoco lo despierta
    await vi.advanceTimersByTimeAsync(60_000);
    expect(m.baileys.makeWASocket).toHaveBeenCalledOnce();
    m.nucleo.vigilar();
    expect(m.nucleo.estado.rescatesDelVigilante).toBe(0);
  });

  it("cierre 405 (cliente viejo): espera al menos 60 s y vuelve a consultar la versión", async () => {
    vi.useFakeTimers();
    const m = nuevo({ vinculada: true });
    await m.nucleo.arrancar();
    expect(m.baileys.fetchLatestBaileysVersion).toHaveBeenCalledOnce();
    m.sock.cierre(405);
    expect(m.espera()).toBe(60_000);
    await vi.advanceTimersByTimeAsync(60_001);
    expect(m.baileys.fetchLatestBaileysVersion).toHaveBeenCalledTimes(2);
    expect(m.baileys.makeWASocket).toHaveBeenCalledTimes(2);
  });
});

describe("la versión de WhatsApp Web", () => {
  it("se consulta UNA vez por proceso, no en cada reconexión", async () => {
    vi.useFakeTimers();
    const m = nuevo({ vinculada: true });
    await m.nucleo.arrancar();
    for (let i = 0; i < 3; i++) {
      m.sock.cierre(428);
      await vi.advanceTimersByTimeAsync(m.espera() + 1);
    }
    expect(m.baileys.makeWASocket).toHaveBeenCalledTimes(4);
    expect(m.baileys.fetchLatestBaileysVersion).toHaveBeenCalledOnce();
  });

  it("si la consulta se cuelga, a los 3 s conecta igual con la versión de la librería", async () => {
    vi.useFakeTimers();
    const m = nuevo({ vinculada: true });
    m.baileys.fetchLatestBaileysVersion.mockImplementation(() => new Promise<never>(() => {})); // GitHub no contesta
    const arranque = m.nucleo.arrancar();
    await vi.advanceTimersByTimeAsync(VERSION_PLAZO_MS - 100);
    expect(m.baileys.makeWASocket).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(200);
    await arranque;
    expect(m.baileys.makeWASocket).toHaveBeenCalledOnce();
    expect(m.sock.config.version).toBeUndefined();
    expect(m.nucleo.estado.avisoVersion).toContain("no contestó en 3 s");
    // Y no vuelve a esperar 3 s en cada reconexión.
    m.sock.cierre(428);
    await vi.advanceTimersByTimeAsync(3100);
    expect(m.baileys.makeWASocket).toHaveBeenCalledTimes(2);
    expect(m.baileys.fetchLatestBaileysVersion).toHaveBeenCalledOnce();
  });
});

describe("un solo escritor: el contenedor obsoleto se retira", () => {
  it("si el Worker contesta «escritor obsoleto» a una escritura, suelta el socket, avisa para terminar y NO reconecta", async () => {
    vi.useFakeTimers();
    const m = nuevo({ vinculada: true });
    const sock = await conectado(m);
    m.puente.obsoleto = true; // otro contenedor arrancó después: este ya no es el vigente
    m.sock.ev.emit("creds.update", {});
    await vi.advanceTimersByTimeAsync(10);
    expect(m.alObsoleto).toHaveBeenCalledOnce();
    expect(sock.ended).toBe(true);
    expect(m.nucleo.estado.ultimoError).toContain("escritor obsoleto");
    // Ni el vigilante ni el Worker lo hacen volver: dos sockets sobre el mismo número se expulsan en ciclo.
    m.nucleo.vigilar();
    await m.post("/reconectar", "");
    await vi.advanceTimersByTimeAsync(10 * 60_000);
    expect(m.baileys.makeWASocket).toHaveBeenCalledOnce();
  });
});

describe("«escribiendo…» mientras la IA piensa (POST /presencia)", () => {
  it("solo a quien escribió hace poco; se repite cada 10 s y se apaga solo a los 90 s", async () => {
    vi.useFakeTimers();
    const m = nuevo({ vinculada: true });
    const sock = await conectado(m);
    sock.upsert([msgTexto("¿tienen camas queen?", { id: "P1" })]);
    await vi.advanceTimersByTimeAsync(10);

    const r = await m.post("/presencia", { para: "50760261919" });
    expect(r).toMatchObject({ status: 200, cuerpo: { ok: true, mostrado: true } });
    const escribiendo = () => sock.llamadas.filter((l) => l.tipo === "sendPresenceUpdate" && l.args[0] === "composing");
    await vi.advanceTimersByTimeAsync(5);
    expect(escribiendo()).toHaveLength(1);
    expect(escribiendo()[0].args[1]).toBe(CLIENTE);
    // Pedirlo otra vez mientras sigue activo no lo duplica ni lo alarga.
    expect((await m.post("/presencia", { para: "50760261919" })).cuerpo).toMatchObject({ mostrado: true, repetido: true });
    await vi.advanceTimersByTimeAsync(PRESENCIA_CADA_MS * 3);
    expect(escribiendo()).toHaveLength(4);
    await vi.advanceTimersByTimeAsync(PRESENCIA_MAX_MS);
    expect(escribiendo()).toHaveLength(9); // a los 0, 10, …, 80 s: no pasa de 90 s
    expect(sock.llamadas.filter((l) => l.tipo === "sendPresenceUpdate" && l.args[0] === "paused")).toHaveLength(1);
    expect(sock.enviados).toHaveLength(0); // no escribe nada
  });

  it("NUNCA a alguien que no nos escribió (un primer contacto no ve «escribiendo…»)", async () => {
    const m = nuevo({ vinculada: true });
    const sock = await conectado(m);
    const r = await m.post("/presencia", { para: "50761112222" });
    expect(r.cuerpo).toMatchObject({ ok: true, mostrado: false });
    await asentar();
    expect(sock.llamadas.filter((l) => l.tipo === "sendPresenceUpdate")).toHaveLength(0);
  });

  it("al empezar a salir la respuesta deja de repetirse; sin conexión es 409 y a un grupo es 400", async () => {
    vi.useFakeTimers();
    const m = nuevo({ vinculada: true });
    const sock = await conectado(m);
    sock.upsert([msgTexto("hola", { id: "P2" })]);
    await vi.advanceTimersByTimeAsync(10);
    await m.post("/presencia", { para: "50760261919" });
    const envio = m.post("/enviar", { para: "50760261919", chunks: ["¡Hola! Sí tenemos."] });
    await vi.advanceTimersByTimeAsync(5);
    await envio;
    const antes = sock.llamadas.filter((l) => l.tipo === "sendPresenceUpdate" && l.args[0] === "composing").length;
    await vi.advanceTimersByTimeAsync(PRESENCIA_MAX_MS);
    expect(sock.llamadas.filter((l) => l.tipo === "sendPresenceUpdate" && l.args[0] === "composing")).toHaveLength(antes);

    expect((await m.post("/presencia", { para: "120363025246125486@g.us" })).status).toBe(400);
    expect((await m.post("/presencia", "{roto")).status).toBe(400);
    sock.cierre(428);
    await vi.advanceTimersByTimeAsync(5);
    expect((await m.post("/presencia", { para: "50760261919" })).status).toBe(409);
  });
});

describe("primer contacto: comprobar que el número tenga WhatsApp", () => {
  it("si el número no tiene WhatsApp NO sale nada: 422 «sin_whatsapp»", async () => {
    const m = nuevo({ vinculada: true });
    const sock = await conectado(m);
    sock.sinWhatsApp.add("50761112222");
    const r = await m.post("/enviar", { para: "50761112222", chunks: ["Hola, te escribe D'CASA…"] }, { frio: true });
    expect(r.status).toBe(422);
    expect(r.cuerpo).toMatchObject({ ok: false, motivo: "sin_whatsapp" });
    expect(r.cuerpo.error).toContain("no tiene WhatsApp");
    expect(sock.enviados).toHaveLength(0);
    expect(sock.llamadas.some((l) => l.tipo === "sendPresenceUpdate" || l.tipo === "presenceSubscribe")).toBe(false);
    expect(m.nucleo.estado.sinWhatsApp).toBe(1);

    // Odoo reintenta cada 5 min: la respuesta se recuerda, no se le vuelve a preguntar a WhatsApp.
    await m.post("/enviar", { para: "50761112222", chunks: ["Hola…"] }, { frio: true });
    expect(sock.llamadas.filter((l) => l.tipo === "onWhatsApp")).toHaveLength(1);
  });

  it("si el número existe, se envía; y a quien ya nos escribió ni se le pregunta a WhatsApp", async () => {
    const m = nuevo({ vinculada: true });
    const sock = await conectado(m);
    const frio = await m.post("/enviar", { para: "50761112222", chunks: ["Hola, te escribe D'CASA…"] }, { frio: true });
    expect(frio.status).toBe(200);
    expect(sock.llamadas.filter((l) => l.tipo === "onWhatsApp").map((l) => l.args)).toEqual([["50761112222"]]);
    const tibio = await m.post("/enviar", { para: "50760261919", chunks: ["¡Claro!"] });
    expect(tibio.status).toBe(200);
    expect(sock.llamadas.filter((l) => l.tipo === "onWhatsApp")).toHaveLength(1);
    expect(sock.enviados).toHaveLength(2);
  });

  it.each(["indefinido", "falla", "cuelga"] as const)("si no se puede saber (%s), no se escribe a ciegas: 503 para reintentar", async (modo) => {
    vi.useFakeTimers();
    const m = nuevo({ vinculada: true });
    const sock = await conectado(m);
    sock.modoOnWhatsApp = modo;
    const envio = m.post("/enviar", { para: "50761112222", chunks: ["Hola…"] }, { frio: true });
    await vi.advanceTimersByTimeAsync(11_000);
    const r = await envio;
    expect(r.status).toBe(503);
    expect(r.cuerpo).toMatchObject({ motivo: "sin_comprobar", reintentar_en_s: 60 });
    expect(sock.enviados).toHaveLength(0);
  });

  it("con la comprobación apagada (salida de emergencia) envía sin preguntar", async () => {
    const m = nuevo({ vinculada: true, config: { verificarFrios: false } });
    const sock = await conectado(m);
    sock.sinWhatsApp.add("50761112222");
    expect((await m.post("/enviar", { para: "50761112222", chunks: ["Hola…"] }, { frio: true })).status).toBe(200);
    expect(sock.llamadas.filter((l) => l.tipo === "onWhatsApp")).toHaveLength(0);
  });
});

describe("un envío que no termina", () => {
  it("no cuelga la fila: 502 con lo que SÍ salió, y la conexión enferma se recicla", async () => {
    vi.useFakeTimers();
    const m = nuevo({ vinculada: true });
    const sock = await conectado(m);
    sock.colgarEnElEnvio = 2; // la segunda burbuja nunca termina
    const envio = m.post("/enviar", { para: "50760261919", chunks: ["uno", "dos", "tres"] });
    await vi.advanceTimersByTimeAsync(46_000);
    const r = await envio;
    expect(r.status).toBe(502);
    expect(r.cuerpo).toMatchObject({ ok: false, parcial: true, enviados: { chunks: 1, medios: 0 } });
    expect(r.cuerpo.ids).toHaveLength(1);
    expect(sock.ended).toBe(true); // se soltó ya: lo que quedó a medias no sale después por sorpresa
    expect(m.nucleo.estado.conexion).toBe("cerrada");
    await vi.advanceTimersByTimeAsync(3100);
    expect(m.baileys.makeWASocket).toHaveBeenCalledTimes(2);
  });
});

describe("apagado con orden (SIGTERM)", () => {
  it("espera a que lo ya recibido termine de entregarse a Juan antes de salir, y después nada vuelve a conectar", async () => {
    vi.useFakeTimers();
    const baileys = crearBaileysFalso();
    const rapido = crearPuenteFalso();
    rapido.kv.set("creds", CREDS_VINCULADAS);
    // La entrega tarda: el Worker contesta a los 3 s.
    const lento = (async (ruta: string, init?: any) => {
      if (ruta === "/puente/entrante") await new Promise((r) => setTimeout(r, 3000));
      return rapido(ruta, init);
    }) as typeof rapido;
    const nucleo = crearNucleo({ baileys, puente: lento as any, qr: { toDataURL: async () => "data:image/png;base64,x" }, logger: {}, descargar: async () => ({ ok: false }), log: { log: vi.fn(), error: vi.fn() }, azar: () => 0.5 });
    await nucleo.arrancar();
    baileys.ultimo.conexion({ connection: "open" });
    baileys.ultimo.upsert([msgTexto("quiero pagar el apartado", { id: "ULTIMO" })]);
    await vi.advanceTimersByTimeAsync(10);

    let salio = false;
    const apagado = nucleo.detener({ drenarMs: 20_000 }).then(() => (salio = true));
    await vi.advanceTimersByTimeAsync(1000);
    expect(salio).toBe(false); // todavía hay un mensaje de un cliente en camino
    expect(baileys.ultimo.ended).toBe(true); // pero el socket ya se cerró con orden
    await vi.advanceTimersByTimeAsync(3000);
    await apagado;
    expect(rapido.entrantes.map((e) => e.id_mensaje)).toEqual(["ULTIMO"]);
    // Y después de apagar, nada vuelve a conectar.
    await vi.advanceTimersByTimeAsync(10 * 60_000);
    expect(baileys.makeWASocket).toHaveBeenCalledOnce();
  });

  it("no espera para siempre: si Juan no contesta, sale al cumplirse el tope", async () => {
    vi.useFakeTimers();
    const baileys = crearBaileysFalso();
    const base = crearPuenteFalso();
    base.kv.set("creds", CREDS_VINCULADAS);
    const mudo = (async (ruta: string, init?: any) => (ruta === "/puente/entrante" ? new Promise<never>(() => {}) : base(ruta, init))) as typeof base;
    const nucleo = crearNucleo({ baileys, puente: mudo as any, qr: { toDataURL: async () => "data:image/png;base64,x" }, logger: {}, descargar: async () => ({ ok: false }), log: { log: vi.fn(), error: vi.fn() } });
    await nucleo.arrancar();
    baileys.ultimo.conexion({ connection: "open" });
    baileys.ultimo.upsert([msgTexto("hola", { id: "X1" })]);
    await vi.advanceTimersByTimeAsync(10);
    let salio = false;
    void nucleo.detener({ drenarMs: 5000 }).then(() => (salio = true));
    await vi.advanceTimersByTimeAsync(4000);
    expect(salio).toBe(false);
    await vi.advanceTimersByTimeAsync(1500);
    expect(salio).toBe(true);
  });
});

describe("las llaves de Signal", () => {
  it("pasan por la caché en memoria de Baileys cuando la librería la trae", async () => {
    const envuelto = { get: vi.fn(), set: vi.fn() };
    const makeCacheableSignalKeyStore = vi.fn(() => envuelto);
    const m = nuevo({ vinculada: true, baileysExtra: { makeCacheableSignalKeyStore } });
    await m.nucleo.arrancar();
    expect(makeCacheableSignalKeyStore).toHaveBeenCalledOnce();
    expect(m.sock.config.auth.keys).toBe(envuelto);
    expect(m.sock.config.auth.creds.me).toEqual({ id: NEGOCIO });
  });
});
