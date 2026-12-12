// @ts-check
// El núcleo del puente: sostiene el socket de WhatsApp (Baileys) y habla con el
// Worker. Todo llega INYECTADO (Baileys, la conexión con el Worker, el generador
// de QR, el reloj, el azar), así que se prueba entero con un doble de Baileys sin
// tocar WhatsApp. `servidor.mjs` es solo el cableado real (HTTP + Baileys de verdad).
//
// Cada `try` de este archivo tiene un incidente detrás (los del CRM de origen y los de
// otra instalación de este mismo puente). Ver docs/JUAN_PUENTE.md (apéndice F y
// «Arranque, memoria y conectado pero sordo») antes de «simplificar» alguno. Los más caros:
//
//   · programarReconexion() encadena SIEMPRE el siguiente intento. Sin eso, un
//     fallo al leer las credenciales dejaba el canal mudo para siempre (16-sep).
//   · cerrarAnterior() + generaciones: dos sockets sobre el mismo número se
//     expulsan en ciclo.
//   · un error no capturado mata Node 22; el contenedor entraba en ciclo de caídas.
//   · un QR vencido hace que el teléfono diga «revisa tu conexión»: cada código vale
//     lo que WhatsApp lo deja vivo (60 s el primero, 20 s los demás) y ni un segundo más.
//   · el QR no se sirve con la sesión activa: cualquiera con acceso vincularía OTRO teléfono.
//   · al escanear, WhatsApp pide reconectar (cierre 515): antes de reconectar se ESPERA a
//     que las credenciales nuevas estén guardadas (auditoría del 2026-12-02).
//   · reconectar sin freno es lo que hace que WhatsApp bloquee un número: toda espera
//     crece, lleva azar, y «desvinculada» o «bloqueada» esperan a una persona.
//   · memoria (2026-12-10): las descargas entrantes tienen tope de bytes y de tiempo (se miden MIENTRAS se bajan), y si
//     la memoria pasa el umbral el contenedor se reinicia SOLO (código 76), en un momento sin envíos ni entregas.
//   · «conectado pero sordo» (2026-12-10): una escritura de llaves que no se guardó deja la memoria y lo guardado
//     distintos, y a los minutos ningún mensaje se puede abrir. Si un lote de llaves no se guarda (tras reintentar), el
//     contenedor sale con su propio código (lib/salida.mjs) y el Durable Object lo levanta con la sesión guardada, sin QR.

import { EscritorObsoleto, crearClienteKv, crearEstadoRemoto, crearGuardadorDeCreds } from "./lib/auth-remoto.mjs";
import { ColaLlena, EsperaAgotada, crearCola } from "./lib/cola.mjs";
import { validarEnviar } from "./lib/contrato.mjs";
import { armarEntrante, descargarConTope } from "./lib/entrante.mjs";
import { enviarSecuencia } from "./lib/envio.mjs";
import { crearFiltroDeHistorial } from "./lib/historial.mjs";
import { vigilarDescifrado } from "./lib/ilegibles.mjs";
import { clasificarLlaves } from "./lib/llaves.mjs";
import { LIMITE_SALIENTE, MIMES_SALIENTES, nombreSeguro } from "./lib/medios.mjs";
import { VENTANA_MS, crearMedidor, crearSerie } from "./lib/metricas.mjs";
import { enmascarar, esChatDeUnaPersona, resolverDestino, sinDispositivo } from "./lib/numeros.mjs";
import { crearRegistroDeEnvios, decidirUpsert } from "./lib/propios.mjs";
import { RITMO_POR_DEFECTO } from "./lib/ritmo.mjs";
import { SALIDA_LLAVES, SALIDA_MEMORIA } from "./lib/salida.mjs";

/** Cada cuánto se revisa a sí mismo. Mismo valor que VIGILANTE_MS en src/comun.ts. */
export const VIGILANTE_MS = 30_000;

/**
 * De a cuántos mensajes se atiende un paquete grande. Baileys junta lo que llega al conectar y lo entrega de una sola vez
 * (cientos de mensajes en un evento); repartirlo en tandas y ceder el turno entre una y otra deja que el proceso conteste su
 * /estado y siga vivo para el vigilante del Durable Object.
 */
export const LOTE_ENTRANTES = 25;

/**
 * Cuánto se le deja a un intento de conexión cuya conexión sigue VIVA (abriendo o abierta) antes de que el vigilante lo dé
 * por perdido y abra otro.
 *
 * Antes eran 30 s (`VIGILANTE_MS`). En el `lite` (1/16 de procesador; hoy `basic`, 1/4, y se deja igual) el inicio de sesión, reponer pre-keys y empezar a
 * recibir lo atrasado puede tomar más que eso, y reciclar un intento sano a la mitad es exactamente lo que armó el bucle de
 * 14 horas de otra instalación de este puente (24-nov-2026). Un intento cuya conexión ya MURIÓ (se cerró sin avisar) sigue
 * teniendo solo `VIGILANTE_MS`: ahí no hay nada que esperar. Baileys corta por su cuenta un intento colgado (latido de 30 s),
 * así que esto es solo la red de seguridad.
 */
export const GRACIA_INTENTO_MS = 2 * 60_000;

/**
 * Cuánto vive cada QR, que es lo que WhatsApp (Baileys) lo deja vivo: 60 s el primero de una
 * tanda y 20 s los siguientes. Servir uno vencido no da error: el teléfono lo lee, intenta
 * emparejar contra un `ref` que ya no existe y muestra «Revisa tu conexión y vuelve a
 * intentarlo» —un mensaje que culpa a la red del dueño cuando el problema está de este lado—.
 */
export const QR_PRIMERO_MS = 60_000;
export const QR_SIGUIENTES_MS = 20_000;
/** Mientras alguien pidió el QR hace menos de esto, al acabarse una tanda de códigos sale otra. */
export const QR_PEDIDO_VIGENTE_MS = 5 * 60_000;
/** Una tanda de QR (o un intento de emparejar) que dura menos que esto es una falla: la siguiente espera más. */
export const TANDA_MINIMA_MS = 30_000;
/** Con un QR mostrado hace menos de esto, alguien puede estar escaneando: nadie reconecta ni reinicia. */
export const VINCULANDO_MS = 5 * 60_000;

/**
 * La autolimpieza de memoria (2026-12-10). La plataforma mata el contenedor (137) al pasarse de su memoria: a mitad de un
 * envío, sin guardar lo último de la sesión. El tope se lee del contenedor (cgroup), así que sirve para cualquier tamaño: en
 * `lite` (256 MiB, hasta el 2026-12-10) el 85 % eran ≈ 218 MB y quedaban ~38 MB, lo que ocupa un archivo de 12 MB pasando dos o
 * tres veces por memoria (cifrado, descifrado, base64); en `basic` (1 GiB, desde el 2026-12-11) son ≈ 870 MB. Se reinicia
 * ANTES, con orden. Dos
 * muestras seguidas de la vigilancia (cada 30 s): un solo pico de una descarga no basta.
 */
export const MEMORIA_UMBRAL_FRACCION = 0.85;
export const MEMORIA_MUESTRAS_ALTAS = 2;

/**
 * Cuánto se espera, como mucho, un momento sin envíos ni entregas en curso para reiniciarse por una causa que no urge
 * (la memoria). Pasado eso se sale igual: si no, lo que llega es el 137 de la plataforma, que es peor.
 */
export const SALIDA_ESPERA_MAX_MS = 2 * 60_000;
/** Lo que se espera a que terminen de guardarse las llaves antes de salir por una salida propia. */
export const CIERRE_ESPERA_ESCRITURAS_MS = 8_000;

/** Una conexión que duró abierta al menos esto fue buena: la próxima caída vuelve a esperar poco. */
export const ESTABLE_MS = 60_000;
/** Para olvidar los «otra sesión tomó el número» (440) hace falta bastante más. */
export const MUY_ESTABLE_MS = 30 * 60_000;
/** La reconexión que no es una falla (el 515 tras vincular, otra tanda de QR pedida). */
export const RECONEXION_RAPIDA_MS = 1000;
/** Variación al azar de cada espera (±): varios puentes, o uno que cae en ciclo, no laten al unísono. */
export const AZAR_DE_ESPERA = 0.2;
/** Cuánto se espera a que las credenciales pendientes queden guardadas antes de reconectar. */
export const ESPERA_CREDENCIALES_MS = 10_000;
/** Tope para consultar la versión de WhatsApp Web; pasado esto se usa la que trae Baileys. */
export const VERSION_PLAZO_MS = 3000;

/** «Escribiendo…» mientras la IA piensa: se repite cada tanto (WhatsApp lo apaga solo) hasta este tope. */
export const PRESENCIA_CADA_MS = 10_000;
export const PRESENCIA_MAX_MS = 90_000;
/** Solo se le muestra a quien escribió hace poco: nunca a alguien a quien se le escribe primero. */
export const PRESENCIA_SOLO_SI_ESCRIBIO_MS = 15 * 60_000;

/** Tope para preguntarle a WhatsApp si un número existe, y cuánto se recuerda la respuesta. */
export const VERIFICAR_PLAZO_MS = 10_000;
export const VERIFICADO_VALE_MS = 24 * 60 * 60_000;

/** Códigos de cierre de WhatsApp que importan (DisconnectReason de Baileys y los de «Connection Failure»). */
const CIERRE = {
  loggedOut: 401,
  temporalmenteBloqueado: 402,
  prohibido: 403,
  clienteViejo: 405,
  cuentaCerrada: 406,
  connectionReplaced: 440,
  restartRequired: 515,
};

/**
 * Cierres que NO se arreglan reconectando y que insistir empeora: WhatsApp restringió o cerró la cuenta
 * (402 temporal, 403 y 406). El puente se queda quieto en «bloqueada» hasta que una persona decida.
 */
const CIERRES_DE_BLOQUEO = new Set([CIERRE.temporalmenteBloqueado, CIERRE.prohibido, CIERRE.cuentaCerrada]);

/** Qué quiere decir cada cierre, en palabras (sale en `ultimoError`, que se ve en /api/estado y en el panel). */
const EXPLICACION_DEL_CIERRE = /** @type {Record<number, string>} */ ({
  401: "el teléfono desvinculó este dispositivo",
  402: "WhatsApp restringió la cuenta por un tiempo",
  403: "WhatsApp no deja entrar a esta cuenta",
  405: "WhatsApp pide una versión más nueva del cliente",
  406: "WhatsApp cerró la cuenta",
  408: "se perdió la conexión o se acabó el tiempo",
  428: "la conexión se cerró",
  440: "otra sesión tomó el número",
  500: "error de la sesión o del servidor",
  503: "WhatsApp no está disponible",
  515: "WhatsApp pidió reiniciar la conexión",
});

/** Cuánto puede tardar en salir UN mensaje antes de dar la conexión por enferma. */
const PLAZOS_DE_ENVIO = Object.freeze({ textoMs: 45_000, medioMs: 120_000 });
/** Al apagarse (SIGTERM), cuánto se espera a que lo ya recibido termine de entregarse a Juan. */
export const DRENAJE_AL_APAGAR_MS = 20_000;

/** Esperas antes de cada intento de entregar un mensaje al Worker (el primero es inmediato). */
export const ESPERAS_DE_ENTREGA_MS = Object.freeze([0, 2000, 6000, 20_000, 60_000]);

/** Cuántos ids de mensajes entrantes se recuerdan para no entregar dos veces el mismo. */
const VISTOS_MAX = 1000;
/** Cuántos ids de mensajes ilegibles se recuerdan (para contar cada uno una vez aunque llegue por dos lados). */
const ILEGIBLES_RECORDADOS = 500;

const HORA_MS = 60 * 60_000;

/**
 * Una promesa con tope de tiempo: si no termina, rechaza. Lo que se colgaba sin tope (consultar la versión,
 * preguntar si un número existe, cerrar sesión) colgaba TODO lo que venía detrás.
 * @template T
 * @param {Promise<T> | T} promesa @param {number} ms @param {string} que
 * @returns {Promise<T>}
 */
export function conPlazo(promesa, ms, que) {
  /** @type {ReturnType<typeof setTimeout> | undefined} */
  let reloj;
  const tope = new Promise((_, rechazar) => {
    reloj = setTimeout(() => rechazar(new Error(`${que}: no contestó en ${Math.round(ms / 1000)} s`)), ms);
  });
  return /** @type {Promise<T>} */ (Promise.race([Promise.resolve(promesa), tope]).finally(() => clearTimeout(reloj)));
}

/**
 * @typedef {{
 *   baileys: any,
 *   puente: import("./lib/auth-remoto.mjs").Puente,
 *   qr: { toDataURL(texto: string, opciones?: any): Promise<string> },
 *   logger: any,
 *   descargar: (url: string, opciones: any) => Promise<any>,
 *   config?: {
 *     ritmo?: import("./lib/ritmo.mjs").Ritmo,
 *     hostsPermitidos?: string[],
 *     navegador?: [string, string, string],
 *     vigilanteMs?: number,
 *     graciaIntentoMs?: number,
 *     verificarFrios?: boolean,
 *   },
 *   dormir?: (ms: number) => Promise<void>,
 *   azar?: () => number,
 *   ceder?: () => Promise<void>,
 *   log?: { log: (...a: any[]) => void, error: (...a: any[]) => void },
 *   alObsoleto?: () => void,
 *   medidor?: ReturnType<typeof crearMedidor>,
 *   salir?: (codigo: number, motivo: string) => void,
 * }} Dependencias
 *
 * `salir`: apagar el proceso con ese código (servidor.mjs: guarda lo pendiente y llama a `process.exit`). El núcleo nunca
 * sale por su cuenta: lo pide, y en las pruebas es un doble.
 */

/** @param {Dependencias} deps */
export function crearNucleo(deps) {
  const { baileys, puente, qr: generadorQr, logger, descargar } = deps;
  const ritmo = deps.config?.ritmo ?? RITMO_POR_DEFECTO;
  const hostsPermitidos = deps.config?.hostsPermitidos ?? [];
  const navegador = deps.config?.navegador ?? ["DCASA Panama", "Chrome", "1.0.0"];
  const vigilanteMs = deps.config?.vigilanteMs ?? VIGILANTE_MS;
  const graciaIntentoMs = deps.config?.graciaIntentoMs ?? GRACIA_INTENTO_MS;
  const dormir = deps.dormir ?? ((/** @type {number} */ ms) => new Promise((r) => setTimeout(r, ms)));
  const azar = deps.azar ?? Math.random;
  /** Ceder el turno al bucle de eventos entre tandas (deja contestar /estado en medio de una avalancha). */
  const ceder = deps.ceder ?? (() => new Promise((r) => setImmediate(r)));
  const log = deps.log ?? console;
  /** Antes de escribirle primero a alguien, comprobar que su número tenga WhatsApp (se apaga con VERIFICAR_NUMERO_FRIO=off). */
  const verificarFrios = deps.config?.verificarFrios !== false;
  const medidor = deps.medidor ?? crearMedidor();
  /** Qué historial de WhatsApp se baja al conectar: solo lo chico y necesario (ver lib/historial.mjs). */
  const historialQueSirve = crearFiltroDeHistorial(baileys.proto);

  // ── Contadores por ventana (últimos 15 min) para /estado ─────────────────
  // Solo números: nunca un texto, un número de teléfono ni una llave.
  const series = {
    llaves: crearSerie(),
    preKeysNuevas: crearSerie(),
    preKeysUsadas: crearSerie(),
    trafico: crearSerie(),
    lotesSoloPreKeys: crearSerie(),
    mensajes: crearSerie(),
    ilegibles: crearSerie(),
  };

  /**
   * Cada lote de llaves que la sesión guarda: solo se cuentan CLAVES por clase (nunca valores).
   * @param {string[]} escritas @param {string[]} borradas
   */
  function alEscribirLlaves(escritas, borradas) {
    const c = clasificarLlaves(escritas, borradas);
    series.llaves.sumar(escritas.length + borradas.length);
    series.preKeysNuevas.sumar(c.preKeysNuevas);
    series.preKeysUsadas.sumar(c.preKeysUsadas);
    series.trafico.sumar(c.trafico);
    if (c.soloPreKeys) series.lotesSoloPreKeys.sumar(1);
  }

  /** Cuándo se programó cada reconexión de la última hora (ms): muchas seguidas es un bucle. @type {number[]} */
  const reconexionesRecientes = [];

  /** El logger que ve Baileys: igual al de siempre, pero cuenta los «failed to decrypt message» (lib/ilegibles.mjs). */
  const loggerBaileys = vigilarDescifrado(logger, (llave) => alIlegible(llave));

  // ── Estado observable ────────────────────────────────────────────────────

  const estado = {
    /** arrancando | esperando-qr | conectada | cerrada | desvinculada | bloqueada */
    conexion: "arrancando",
    // Desde cuándo lleva en ese estado. El vigilante lo necesita para no pisarle el
    // trabajo a una reconexión que ya está en marcha.
    conexionDesde: Date.now(),
    arrancadoEn: new Date().toISOString(),
    /** El número vinculado, ENMASCARADO: el estado sale por /api/estado. */
    vinculadoComo: /** @type {string | null} */ (null),
    reconexiones: 0,
    // Lo que el vigilante tuvo que rescatar. Si crece, algo de fondo está mal.
    rescatesDelVigilante: 0,
    ultimaVigilancia: /** @type {string | null} */ (null),
    proximoIntentoEn: /** @type {string | null} */ (null),
    mensajesRecibidos: 0,
    mensajesEnviados: 0,
    /** Mensajes que salieron del número SIN que los mandara el bot: una persona desde el teléfono. */
    respuestasDelTelefono: 0,
    /** Notas de voz, imágenes, documentos y videos descargados y reenviados. */
    archivosRecibidos: 0,
    /** Mensajes que no se entregaron a Juan tras reintentar. */
    entregasFallidas: 0,
    /** Qué se ignoró y por qué (estados, grupos, ecos…). */
    ignorados: /** @type {Record<string, number>} */ ({}),
    ultimoError: /** @type {string | null} */ (null),
    /** El código del último cierre de WhatsApp (0 = no lo dijo). */
    ultimoCierre: /** @type {number | null} */ (null),
    credencialesVenianDeAlmacen: false,
    qrGenerados: 0,
    avisoVersion: /** @type {string | null} */ (null),
    /**
     * Sin sesión vinculada (se sabe, no se supone) o con un QR mostrado hace poco: se está esperando a una
     * persona. El Worker lo lee para no pedir reconexiones ni destruir el contenedor a mitad de un escaneo.
     */
    vinculando: false,
    /** Sin vincular y sin nadie pidiendo el QR: no hay socket abierto. Pedir el QR lo despierta. */
    qrEnReposo: false,
    /** Si WhatsApp restringió o cerró la cuenta: el código y desde cuándo. */
    bloqueo: /** @type {{ codigo: number, desde: string } | null} */ (null),
    /** Hay credenciales en memoria que todavía no se pudieron guardar. */
    credencialesSinGuardar: false,
    /** Mensajes de clientes que llegaron mientras el puente estaba desconectado y se entregaron al volver. */
    atrasadosEntregados: 0,
    /** Primeros mensajes que NO salieron porque el número no tiene WhatsApp. */
    sinWhatsApp: 0,
    /** Envíos que fallaron DESPUÉS de salir (al guardar sus llaves): no se reintentan (lib/envio.mjs). */
    enviosDudosos: 0,
    /** Por qué se va a reiniciar solo, si ya lo decidió (lib/salida.mjs); null = no. */
    saliendo: /** @type {string | null} */ (null),
    /** Mensajes de clientes que el Worker recibió (entregados de verdad, no solo llegados). */
    mensajesProcesados: 0,
    /**
     * Mensajes de clientes que LLEGARON pero no se pudieron abrir (descifrar). Pocos y sueltos es normal (alguien que
     * reinstaló WhatsApp); muchos seguidos es un puente sordo: el Worker lo vigila (src/sordera.ts).
     */
    mensajesIlegibles: 0,
    ultimoIlegibleEn: /** @type {string | null} */ (null),
    /** Cuándo llegó el último mensaje de un cliente (ISO). */
    ultimoMensajeEn: /** @type {string | null} */ (null),
  };

  /** @param {string} valor */
  function ponerConexion(valor) {
    if (estado.conexion === valor) return;
    estado.conexion = valor;
    estado.conexionDesde = Date.now();
  }

  /** @param {string} prefijo @param {unknown} e */
  function anotarError(prefijo, e) {
    const msg = e instanceof Error ? e.message : String(e);
    estado.ultimoError = enmascarar(`${prefijo}: ${msg}`).slice(0, 300);
    log.error(`${prefijo}:`, enmascarar(msg));
  }

  /** @param {string} motivo */
  function ignorar(motivo) {
    estado.ignorados[motivo] = (estado.ignorados[motivo] ?? 0) + 1;
  }

  // ── Mensajes que llegaron y no se pudieron abrir (2026-12-10) ──────────────

  /** Los ids ya contados: el mismo mensaje puede llegar por el logger y por `messages.upsert`. */
  const ilegiblesVistos = new Set();
  /** Cuántos faltan por avisarle al Worker, y si hay un aviso viajando (se juntan: nunca uno por mensaje en una avalancha). */
  let ilegiblesPorAvisar = 0;
  let avisandoIlegibles = false;

  /**
   * Un mensaje de un cliente que no se pudo descifrar. Solo chats de una persona y solo lo que escribe otra persona (un
   * grupo o un estado que no se abre no dice nada de las llaves del negocio).
   * @param {{ id?: string, remoteJid?: string, fromMe?: boolean } | null | undefined} llave
   */
  function alIlegible(llave) {
    const id = llave?.id;
    if (!id || llave?.fromMe || !esChatDeUnaPersona(llave?.remoteJid)) return;
    if (ilegiblesVistos.has(id)) return;
    ilegiblesVistos.add(id);
    if (ilegiblesVistos.size > ILEGIBLES_RECORDADOS) ilegiblesVistos.delete(ilegiblesVistos.values().next().value);
    estado.mensajesIlegibles += 1;
    estado.ultimoIlegibleEn = new Date().toISOString();
    series.ilegibles.sumar(1);
    ilegiblesPorAvisar += 1;
    if (!avisandoIlegibles) avisarIlegibles().catch(() => {});
  }

  /**
   * Le cuenta al Worker cuántos llegaron ilegibles (`POST /puente/ilegibles`). Es el Worker quien guarda la cuenta (la del
   * contenedor muere con él) y decide si reiniciar o avisar. Un aviso que no llega se pierde: es una cuenta.
   */
  async function avisarIlegibles() {
    avisandoIlegibles = true;
    try {
      while (ilegiblesPorAvisar > 0) {
        const n = ilegiblesPorAvisar;
        ilegiblesPorAvisar = 0;
        try {
          await puente("/puente/ilegibles", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ n }) });
        } catch {
          /* la cuenta del contenedor sigue en /estado */
        }
      }
    } finally {
      avisandoIlegibles = false;
    }
  }

  // ── Un escritor que ya no es el vigente se retira ────────────────────────

  let obsoleto = false;
  /** `detener()` ya corrió (SIGTERM): nada vuelve a conectar. */
  let detenido = false;
  /**
   * El Worker dijo «escritor obsoleto»: otro contenedor arrancó después. Este suelta el socket y no vuelve a
   * conectar (los dos sobre el mismo número se expulsarían en ciclo), y `servidor.mjs` termina el proceso
   * para que el Worker levante uno bueno con la época vigente.
   */
  function retirarse() {
    if (obsoleto) return;
    obsoleto = true;
    estado.ultimoError = "escritor obsoleto: otro contenedor es el vigente; este se retira";
    log.error("Este contenedor ya no es el vigente (escritor obsoleto). Se retira.");
    cerrarAnterior();
    ponerConexion("cerrada");
    try {
      deps.alObsoleto?.();
    } catch {
      /* avisar es lo de menos: ya no escribe ni conecta */
    }
  }

  const kv = crearClienteKv(puente, baileys.BufferJSON, {
    dormir,
    alObsoleto: retirarse,
    // 2026-12-10: una escritura de la sesión que no se guardó tras reintentar (ver lib/auth-remoto.mjs).
    alFallarEscritura: (e, { obsoleto, tipo }) => {
      // Un 409 ya lo atiende `retirarse` (este contenedor se retira y el Worker levanta el vigente).
      if (obsoleto) return;
      // Las credenciales se guardan ENTERAS cada vez (la próxima escritura lo arregla) y borrar la sesión al desvincular
      // descarta lo de memoria igual: solo un lote de LLAVES perdido deja memoria y guardado distintos para siempre.
      if (tipo === "llaves") {
        anotarError("sesión (llaves sin guardar)", e);
        pedirSalida(SALIDA_LLAVES, "un lote de llaves no se pudo guardar tras reintentar");
      }
    },
  });
  /** Espera las escrituras de llaves en vuelo del socket actual (se renueva en cada `conectar()`). @type {((maxMs: number) => Promise<boolean>) | null} */
  let esperarLlaves = null;

  // ── Salir a propósito (lib/salida.mjs) ───────────────────────────────────

  /** @type {null | { codigo: number, motivo: string, desde: number, esperarTrabajo: boolean }} */
  let salida = null;
  let salidaPedida = false;

  /** Envíos o entregas a Juan en curso (o esperando turno): cortarlos a la mitad es peor que esperar un poco. */
  function hayTrabajoEnCurso() {
    return colaEnvios.pendientes > 0 || colaEntrantes.pendientes > 0;
  }

  /**
   * Decide salir. Por llaves sin guardar se sale ya (cada minuto así es un minuto sordo); si `esperarTrabajo`, se espera un
   * momento sin envíos ni entregas, como mucho `SALIDA_ESPERA_MAX_MS`. Desde ahí no se aceptan envíos nuevos (503: Juan lo
   * reintenta después, cuando ya volvió).
   * @param {number} codigo @param {string} motivo @param {{ esperarTrabajo?: boolean }} [o]
   */
  function pedirSalida(codigo, motivo, { esperarTrabajo = false } = {}) {
    if (salida || detenido) return;
    salida = { codigo, motivo, desde: Date.now(), esperarTrabajo };
    estado.saliendo = motivo;
    log.error(`El contenedor se va a reiniciar solo (código ${codigo}): ${motivo}.`);
    intentarSalir();
  }

  /** Dos muestras seguidas sobre el umbral de memoria (ver `MEMORIA_UMBRAL_FRACCION`). */
  let muestrasDeMemoriaAlta = 0;

  /**
   * El tope de memoria es el del contenedor (cgroup) o, si no se puede leer, la memoria de la máquina: en Cloudflare cada
   * contenedor es su propia máquina. Sin ninguno de los dos no se sabe el tope y no se hace nada.
   */
  function revisarMemoria() {
    const foto = medidor.leer();
    const m = foto?.memoria;
    const tope = m?.limiteMB ?? foto?.sistema?.memoriaTotalMB ?? null;
    if (!m || typeof m.rssMB !== "number" || typeof tope !== "number" || !(tope > 0)) return;
    muestrasDeMemoriaAlta = m.rssMB >= tope * MEMORIA_UMBRAL_FRACCION ? muestrasDeMemoriaAlta + 1 : 0;
    if (muestrasDeMemoriaAlta >= MEMORIA_MUESTRAS_ALTAS) {
      pedirSalida(SALIDA_MEMORIA, `memoria ${m.rssMB} MB de ${tope} MB (umbral ${Math.round(MEMORIA_UMBRAL_FRACCION * 100)} %)`, { esperarTrabajo: true });
    }
  }

  function intentarSalir() {
    if (!salida || salidaPedida) return;
    if (salida.esperarTrabajo && hayTrabajoEnCurso() && Date.now() - salida.desde < SALIDA_ESPERA_MAX_MS) return;
    salidaPedida = true;
    try {
      deps.salir?.(salida.codigo, salida.motivo);
    } catch (e) {
      anotarError("salir", e);
    }
  }
  const credenciales = crearGuardadorDeCreds(kv, { alFallar: (e) => anotarError("saveCreds", e) });

  // ── QR ───────────────────────────────────────────────────────────────────

  /** @type {string | null} */
  let qrActual = null;
  let qrEn = 0;
  let qrVenceEn = 0;
  /** Cuántos QR dio el socket vigente: el primero vive más que los siguientes. */
  let qrDeEsteSocket = 0;
  /** La última vez que alguien pidió el QR: mientras lo pidan, se siguen generando tandas. */
  let ultimoPedidoQr = 0;
  /** null = todavía no se pudo leer la sesión; si no, si lo leído estaba vinculado. */
  let sesionVinculada = /** @type {boolean | null} */ (null);
  /** El borrado de la sesión falló (el Worker no contestó): se repite antes de volver a conectar. */
  let sesionPorBorrar = false;

  /** El QR solo si todavía sirve, y nunca con la sesión conectada. Uno vencido es peor que ninguno. */
  function qrVigente() {
    if (!qrActual) return null;
    if (estado.conexion !== "esperando-qr" || Date.now() >= qrVenceEn) {
      qrActual = null;
      return null;
    }
    return qrActual;
  }

  /** ¿Se está esperando a una persona con el teléfono en la mano? */
  function vinculando() {
    return sesionVinculada === false || (qrEn > 0 && Date.now() - qrEn < VINCULANDO_MS && estado.conexion !== "conectada");
  }

  // ── El socket ────────────────────────────────────────────────────────────

  /** @type {any} */
  let socket = null;
  let generacion = 0;
  let reconexionProgramada = false;
  /** @type {ReturnType<typeof setTimeout> | null} */
  let relojDeReconexion = null;
  /** Fallas seguidas: de aquí sale cuánto espera la siguiente. Solo vuelve a 0 con una conexión que DURÓ. */
  let intentosReconexion = 0;
  let seguidos440 = 0;
  let seguidos515 = 0;
  /** Verdadero mientras el arranque inicial siga reintentando por su cuenta. */
  let arrancando = true;
  /** Hay un `conectar()` en marcha que todavía no abrió ni cerró. */
  let conectando = false;
  /** Cuándo se abrió el último socket: cada intento nuevo tiene `vigilanteMs` para conectar antes de que el vigilante lo recicle. */
  let intentoDesde = 0;
  /** El socket vigente ya emitió su `close`: ese intento terminó (aunque el objeto siga ahí). */
  let intentoCerrado = false;
  /** Desde cuándo está abierta la conexión actual (0 = no lo está). */
  let abiertaDesde = 0;
  /** La versión de WhatsApp Web, consultada UNA vez por proceso (`undefined` = sin consultar; `null` = la de Baileys). */
  let versionEnCache = /** @type {any} */ (undefined);

  // Lo que mandó el bot contra lo que mandó una persona.
  const enviadosPorElBot = crearRegistroDeEnvios();
  /** Textos enviados, para `getMessage` (Baileys los pide si el cliente reclama un reenvío). */
  const textosEnviados = new Map();
  /** Último mensaje de cada cliente: para marcarlo leído justo antes de contestar. */
  const ultimosEntrantes = new Map();
  /** Ids de entrantes ya vistos (WhatsApp a veces entrega dos veces tras reconectar). */
  const vistos = new Set();

  /**
   * Recuerda el último mensaje de un chat. Se borra antes de poner: así el Map queda ordenado por el más
   * reciente y lo que se descarta al llenarse es el chat más callado, no el que lleva más tiempo conocido.
   * @param {string | null | undefined} jid @param {any} key
   */
  function recordarEntrante(jid, key) {
    if (!jid) return;
    ultimosEntrantes.delete(jid);
    ultimosEntrantes.set(jid, { key, ts: Date.now() });
    if (ultimosEntrantes.size > 200) ultimosEntrantes.delete(ultimosEntrantes.keys().next().value);
  }

  /**
   * Cierra el socket anterior ANTES de abrir otro.
   *
   * Sin esto se arma una tormenta que se alimenta sola: WhatsApp admite una sola
   * conexión por dispositivo vinculado, así que el socket nuevo expulsa al viejo,
   * el viejo dispara su `close`, ese `close` programa otra reconexión, y la
   * siguiente expulsa a la nueva. Quitarle los listeners es igual de importante:
   * un socket muerto sigue emitiendo eventos que pisan el estado compartido.
   */
  function cerrarAnterior() {
    pararPresencias();
    abiertaDesde = 0;
    if (!socket) return;
    try {
      socket.ev.removeAllListeners();
    } catch {
      /* ya estaba cerrado */
    }
    try {
      socket.end(undefined);
    } catch {
      /* ya estaba cerrado */
    }
    socket = null;
  }

  /** Los ids que el Worker recuerda haber enviado: sobreviven a un reinicio del contenedor. */
  async function precargarEnviados() {
    try {
      const r = await puente("/puente/enviados");
      if (!r.ok) return;
      const cuerpo = await r.json();
      if (Array.isArray(cuerpo?.ids)) enviadosPorElBot.cargar(cuerpo.ids);
    } catch {
      // Una ayuda, no un requisito: sin esto solo se pierde la memoria de ecos viejos.
    }
  }

  /**
   * La versión del protocolo: una comodidad, NO un requisito (Baileys trae una). Se consulta UNA vez por
   * proceso y con tope: antes se pedía a GitHub en cada conexión y sin límite de tiempo, así que un GitHub
   * lento colgaba la conexión entera justo después de escanear. Un cierre 405 («cliente viejo») la olvida
   * para volver a consultarla.
   */
  async function versionDeWhatsApp() {
    if (versionEnCache !== undefined) return versionEnCache ?? undefined;
    try {
      const r = await conPlazo(baileys.fetchLatestBaileysVersion(), VERSION_PLAZO_MS, "la versión de WhatsApp");
      versionEnCache = r?.version ?? null;
      estado.avisoVersion = null;
    } catch (e) {
      versionEnCache = null;
      estado.avisoVersion = `sin consultar (${e instanceof Error ? e.message : String(e)})`;
    }
    return versionEnCache ?? undefined;
  }

  async function conectar() {
    if (obsoleto || detenido) return;
    cerrarAnterior();
    const mia = ++generacion;
    conectando = true;
    intentoDesde = Date.now();
    qrDeEsteSocket = 0;
    estado.qrEnReposo = false;

    try {
      // LA carrera del 515: al escanear, WhatsApp pide reconectar al instante. Si se relee la sesión antes
      // de que las credenciales nuevas terminen de guardarse, el socket nuevo arranca «sin vincular».
      await credenciales.esperar(ESPERA_CREDENCIALES_MS);
      if (sesionPorBorrar) {
        await kv.borrarSesion();
        sesionPorBorrar = false;
      }

      const previo = { enMemoria: credenciales.enMemoria, sucias: credenciales.sucias };
      const { state, veniaGuardada, deMemoria, vinculada, esperarEscrituras } = await crearEstadoRemoto(kv, baileys, { ...previo, alEscribir: alEscribirLlaves });
      esperarLlaves = esperarEscrituras;
      estado.credencialesVenianDeAlmacen = veniaGuardada;
      await precargarEnviados();
      const version = await versionDeWhatsApp();

      // Otro conectar() más nuevo nos adelantó mientras esperábamos: gana el último.
      if (mia !== generacion || obsoleto || detenido) return;
      cerrarAnterior();

      sesionVinculada = vinculada;
      credenciales.adoptar(state.creds);
      // Lo de memoria iba por delante de lo guardado: se vuelve a guardar ya.
      if (deMemoria) void credenciales.guardar();

      const s = baileys.makeWASocket({
        version,
        // Las llaves de Signal pasan por la caché en memoria de Baileys (si la librería la trae): sin ella
        // cada mensaje cuesta varios viajes al Worker. Hay un solo escritor, así que no puede quedar atrás.
        auth: baileys.makeCacheableSignalKeyStore
          ? { creds: state.creds, keys: baileys.makeCacheableSignalKeyStore(state.keys, loggerBaileys) }
          : state,
        // El de siempre, pero cuenta los mensajes que no se pudieron descifrar (lib/ilegibles.mjs).
        logger: loggerBaileys,
        browser: navegador,
        // Reconexión LIVIANA: nada de historial viejo (ver lib/historial.mjs).
        syncFullHistory: false,
        shouldSyncHistoryMessage: historialQueSirve,
        // No marcarse «en línea» al conectar: si el puente se anuncia en línea, el
        // teléfono de la dueña deja de sonar con los mensajes nuevos.
        markOnlineOnConnect: false,
        getMessage: async (/** @type {any} */ key) => textosEnviados.get(key?.id),
      });
      socket = s;
      intentoDesde = Date.now();
      intentoCerrado = false;
      escuchar(s, mia);
    } catch (e) {
      if (mia === generacion) conectando = false;
      throw e;
    }
  }

  /**
   * @param {any} s
   * @param {number} mia
   */
  function escuchar(s, mia) {
    /** Un socket viejo que todavía emite eventos no tiene voz. */
    const vigente = () => mia === generacion;

    s.ev.on("creds.update", () => {
      if (!vigente()) return;
      // En fila y sin perder ninguna: ver crearGuardadorDeCreds.
      void credenciales.guardar();
    });

    s.ev.on("connection.update", async (/** @type {any} */ u) => {
      if (!vigente()) return;
      const { connection, lastDisconnect, qr } = u;

      if (qr) {
        // El reloj del código corre desde que WhatsApp lo dio, no desde que se terminó de dibujar.
        const nacio = Date.now();
        qrDeEsteSocket += 1;
        const vida = qrDeEsteSocket === 1 ? QR_PRIMERO_MS : QR_SIGUIENTES_MS;
        ponerConexion("esperando-qr");
        try {
          const imagen = await generadorQr.toDataURL(qr, { width: 512, margin: 2 });
          // Mientras se dibujaba pudo cerrarse este socket o conectarse: ese código ya no sirve.
          if (vigente() && estado.conexion === "esperando-qr") {
            qrActual = imagen;
            qrEn = nacio;
            qrVenceEn = nacio + vida;
            estado.qrGenerados += 1;
            // Solo el número de orden: el contenido del QR NUNCA va a los logs.
            log.log(`QR nuevo disponible (#${estado.qrGenerados}).`);
          }
        } catch (e) {
          anotarError("qr", e);
        }
      }

      if (connection === "open") {
        conectando = false;
        abiertaDesde = Date.now();
        sesionVinculada = true;
        ponerConexion("conectada");
        estado.vinculadoComo = enmascarar(s.user?.id ?? "") || null;
        estado.ultimoError = null;
        estado.bloqueo = null;
        qrActual = null; // ya no sirve, y servirlo sería un riesgo
        qrEn = 0;
        // OJO: `intentosReconexion` NO vuelve a 0 aquí. Una conexión que abre y se cae a los segundos, en
        // ciclo, reconectaría cada 3 s para siempre: justo el patrón por el que WhatsApp bloquea un número.
        // Vuelve a 0 al cerrarse, y solo si duró abierta (ESTABLE_MS).
        log.log("Conectada.");
      }

      if (connection === "close") {
        // Sin `instanceof Boom`: Baileys y esta app pueden traer versiones distintas
        // de la librería y el instanceof fallaría en silencio. Se lee el código a pelo.
        const causa = Number(lastDisconnect?.error?.output?.statusCode ?? 0);
        await alCerrarse(causa);
      }
    });

    // Los mensajes entrantes se reenvían al Worker, que los pasa a Juan. El
    // contenedor no conoce a Juan: así el token de Juan no viaja hasta aquí.
    s.ev.on("messages.upsert", (/** @type {any} */ u) => {
      if (!vigente()) return;
      alLlegarMensajes(s, u.messages ?? [], u.type, vigente);
    });
  }

  /**
   * Qué hacer con cada cierre. La regla general: reconectar con espera creciente y azar; las excepciones
   * son los cierres que esperan a una PERSONA (desvinculada, bloqueada) y las tandas de QR.
   * @param {number} causa
   */
  async function alCerrarse(causa) {
    const llegoAAbrir = abiertaDesde > 0;
    const duroAbierta = llegoAAbrir ? Date.now() - abiertaDesde : 0;
    const duroElIntento = Date.now() - intentoDesde;
    intentoCerrado = true;
    const estabaVinculada = sesionVinculada === true || Boolean(credenciales.enMemoria?.me?.id);
    conectando = false;
    abiertaDesde = 0;
    qrActual = null; // un código de una conexión cerrada ya no empareja con nada
    pararPresencias();

    // Solo una conexión que DURÓ borra la cuenta de fallas (ver el comentario en «open»).
    if (duroAbierta >= ESTABLE_MS) {
      intentosReconexion = 0;
      seguidos515 = 0;
    }
    if (duroAbierta >= MUY_ESTABLE_MS) seguidos440 = 0;

    ponerConexion("cerrada");
    estado.ultimoCierre = causa;
    estado.ultimoError = `cierre ${causa}${EXPLICACION_DEL_CIERRE[causa] ? ` (${EXPLICACION_DEL_CIERRE[causa]})` : ""}`;

    if (causa === CIERRE.loggedOut) {
      // El teléfono desvinculó el dispositivo. La sesión ya no vale, y NO se reconecta: se espera a que una
      // persona pida un código nuevo. Si fue un intento de emparejar que murió enseguida, cuenta como falla.
      log.log("Sesión cerrada desde el teléfono. Se borra la sesión.");
      if (!llegoAAbrir && duroElIntento < TANDA_MINIMA_MS) intentosReconexion += 1;
      await desvincular();
      return;
    }

    if (CIERRES_DE_BLOQUEO.has(causa)) {
      // WhatsApp restringió o cerró la cuenta. Insistir es lo peor que se puede hacer: ni un intento más
      // hasta que una persona lo decida («Reiniciar» o «Desvincular»). La sesión NO se borra.
      log.error(`WhatsApp no deja entrar (cierre ${causa}). El puente se queda quieto hasta que una persona lo decida.`);
      cerrarAnterior();
      estado.bloqueo = { codigo: causa, desde: new Date().toISOString() };
      ponerConexion("bloqueada");
      return;
    }

    if (causa === CIERRE.clienteViejo) versionEnCache = undefined; // que la próxima conexión la consulte otra vez

    if (!estabaVinculada) {
      // Sin sesión vinculada, lo que se cerró fue una tanda de códigos QR (o un intento de emparejar).
      if (duroElIntento >= TANDA_MINIMA_MS) intentosReconexion = 0;
      else intentosReconexion += 1; // una tanda que muere enseguida es una falla: la siguiente espera más
      if (Date.now() - ultimoPedidoQr < QR_PEDIDO_VIGENTE_MS) {
        // Alguien está mirando la pantalla: sale otra tanda (enseguida si la anterior fue normal).
        ponerConexion("arrancando");
        programarReconexion(causa, { rapida: true });
      } else {
        // Nadie pidió el código: el puente queda quieto. Pedir el QR lo despierta.
        reposar();
      }
      return;
    }

    if (causa === CIERRE.restartRequired) {
      // El reinicio que WhatsApp pide tras vincular: es esperado y se atiende enseguida… la primera vez.
      // Si se repite sin que la conexión llegue a durar, es una falla como cualquier otra.
      seguidos515 += 1;
      if (seguidos515 === 1) {
        intentosReconexion = 0;
        programarReconexion(causa, { rapida: true });
        return;
      }
    }
    if (causa === CIERRE.connectionReplaced) seguidos440 += 1;
    programarReconexion(causa);
  }

  /** Sin vincular y sin nadie pidiendo el código: se suelta el socket y se espera a que lo pidan. */
  function reposar() {
    cerrarAnterior();
    estado.qrEnReposo = true;
    estado.proximoIntentoEn = null;
    ponerConexion("esperando-qr");
    log.log("Sin vincular y nadie pide el código: el puente queda en reposo hasta que lo pidan.");
  }

  /** @type {Promise<void> | null} */
  let desvinculando = null;

  /**
   * Deja el puente sin sesión: suelta el socket, borra la sesión ENTERA en el Worker (que guarda antes una
   * copia restaurable) y olvida lo de memoria. Idempotente: el «Desvincular» del panel y el cierre 401 que
   * ese mismo botón provoca llegan casi a la vez.
   */
  function desvincular() {
    if (!desvinculando) {
      desvinculando = (async () => {
        generacion += 1; // un conectar() en marcha ya no tiene voz
        cerrarAnterior();
        conectando = false;
        estado.vinculadoComo = null;
        qrActual = null;
        qrEn = 0;
        // Que ninguna escritura pendiente «resucite» las credenciales después de borrarlas.
        await credenciales.esperar(5000);
        credenciales.olvidar();
        sesionVinculada = false;
        try {
          await kv.borrarSesion();
          sesionPorBorrar = false;
        } catch (e) {
          if (e instanceof EscritorObsoleto) return;
          sesionPorBorrar = true; // se repite antes de la próxima conexión
          anotarError("borrar la sesión", e);
        }
        estado.qrEnReposo = false;
        estado.proximoIntentoEn = null;
        ponerConexion("desvinculada");
      })().finally(() => {
        desvinculando = null;
      });
    }
    return desvinculando;
  }

  /**
   * Alguien pidió el código QR. Si el puente estaba quieto (en reposo, o desvinculado), abre una sesión
   * nueva para que salga un código. Es la ÚNICA puerta por la que «desvinculada» vuelve a conectar: la abre
   * una persona, nunca un reintento automático. «Bloqueada» ni así.
   */
  function despertarParaQr() {
    if (obsoleto || detenido || reconexionProgramada || conectando || arrancando || desvinculando) return false;
    const quieto =
      estado.conexion === "desvinculada" ||
      (estado.conexion === "esperando-qr" && (estado.qrEnReposo || (!qrVigente() && !socketAbierto())));
    if (!quieto) return false;
    estado.qrEnReposo = false;
    ponerConexion("arrancando");
    programarReconexion(0, { rapida: true });
    return true;
  }

  /**
   * Cuánto esperar con `n` fallas seguidas: 3 s, 6 s, 12 s… hasta 60 s; si pasan de diez, hasta 5 min.
   * @param {number} n
   */
  function esperaCreciente(n) {
    const tope = n > 10 ? 5 * 60_000 : 60_000;
    return Math.min(3000 * 2 ** (n - 1), tope);
  }

  /**
   * Programa UNA reconexión, y garantiza que la cadena NO se corte.
   *
   * El 16-sep-2026 el canal del CRM de origen se quedó mudo una noche entera porque
   * si `conectar()` rechazaba —y puede: lo primero que hace es leer las credenciales
   * por HTTPS— el error se anotaba y nadie volvía a intentarlo. El `catch` que
   * vuelve a llamar a `programarReconexion` es lo que cierra ese agujero.
   *
   * `rapida`: no es una falla (el 515 tras vincular, otra tanda de QR que alguien pidió): no suma a la
   * cuenta, y si la cuenta está en cero espera solo un segundo.
   *
   * @param {number} causa
   * @param {{ rapida?: boolean }} [opciones]
   */
  function programarReconexion(causa, { rapida = false } = {}) {
    if (reconexionProgramada || obsoleto || detenido) return;
    // Estos dos estados necesitan a una persona: ningún reintento automático los toca.
    if (estado.conexion === "desvinculada" || estado.conexion === "bloqueada") return;
    reconexionProgramada = true;
    estado.reconexiones += 1;
    const ahoraMs = Date.now();
    reconexionesRecientes.push(ahoraMs);
    while (reconexionesRecientes.length && ahoraMs - reconexionesRecientes[0] > HORA_MS) reconexionesRecientes.shift();

    if (!rapida) intentosReconexion += 1;
    let espera = RECONEXION_RAPIDA_MS;
    if (intentosReconexion > 0) {
      espera = esperaCreciente(intentosReconexion);
      // 440: OTRA sesión tomó el número (otro contenedor, o el mismo número vinculado en dos sitios).
      // Reconectar enseguida arma el pleito de «dos escritores»; cada vez que se repite se espera el doble
      // (1, 2, 4, 8 min; tope 15): dos puentes peleando no pueden turnarse el número cada minuto para siempre.
      if (causa === CIERRE.connectionReplaced) espera = Math.max(espera, Math.min(60_000 * 2 ** Math.max(0, seguidos440 - 1), 15 * 60_000));
      if (causa === CIERRE.clienteViejo) espera = Math.max(espera, 60_000);
      // Con azar: una espera exacta y repetida es una firma de máquina.
      espera = Math.round(espera * (1 + (azar() * 2 - 1) * AZAR_DE_ESPERA));
    }
    estado.proximoIntentoEn = new Date(Date.now() + espera).toISOString();
    log.log(`Reconectando en ${espera} ms (cierre ${causa}).`);

    relojDeReconexion = setTimeout(() => {
      relojDeReconexion = null;
      reconexionProgramada = false;
      if (obsoleto || detenido || estado.conexion === "desvinculada" || estado.conexion === "bloqueada") return;
      // Si mientras esperaba el socket ya se conectó (un intento lento que por fin abrió),
      // reconectar ahora tumbaría una conexión sana.
      if (estado.conexion === "conectada" && socketAbierto()) return;
      conectar().catch((e) => {
        if (e instanceof EscritorObsoleto || obsoleto) return;
        anotarError("reconectar", e);
        // LA línea del arreglo. Sin ella la cadena termina aquí y el canal se queda
        // mudo para siempre sin que nada lo note.
        programarReconexion(causa);
      });
    }, espera);
  }

  /**
   * ¿El WebSocket sigue de verdad abierto?
   *
   * Conservador a propósito: si no se puede medir, se devuelve `true`. Declarar
   * muerto un socket sano cuesta una reconexión innecesaria; equivocarse al revés
   * solo retrasa el rescate hasta que el latido del Worker lo note.
   */
  function socketAbierto() {
    try {
      const ws = socket?.ws;
      if (!ws) return false;
      if (typeof ws.isOpen === "boolean") return ws.isOpen;
      const cual = ws.readyState ?? ws.socket?.readyState;
      if (typeof cual === "number") return cual === 1; // 1 = OPEN
      return true;
    } catch {
      return true;
    }
  }

  /**
   * ¿La conexión del intento vigente sigue VIVA (abriendo o abierta)? Una que ya se cerró (o que nunca existió) no tiene
   * nada que esperar.
   */
  function intentoVivo() {
    if (!socket || intentoCerrado) return false;
    try {
      const ws = socket.ws;
      if (!ws) return false;
      if (ws.isConnecting === true || ws.isOpen === true) return true;
      if (typeof ws.isOpen === "boolean") return false;
      const cual = ws.readyState ?? ws.socket?.readyState;
      if (typeof cual === "number") return cual === 0 || cual === 1; // 0 = CONNECTING, 1 = OPEN
      return true;
    } catch {
      return true;
    }
  }

  /**
   * ¿Hay un intento de conexión en curso que todavía merece paciencia? Mientras lo haya, ni el vigilante ni un `/reconectar`
   * lo interrumpen: cortarlo a la mitad es empezar de cero. Un `conectar()` todavía leyendo la sesión (antes de tener socket)
   * también está en curso: si `/reconectar` abriera otro encima, el segundo cerraría el socket del primero… con el QR que
   * alguien está escaneando.
   */
  function intentoEnCurso() {
    if (estado.conexion === "conectada") return false;
    const dentro = Date.now() - intentoDesde < graciaIntentoMs;
    if (conectando && !socket) return dentro; // leyendo la sesión, todavía sin socket
    return intentoVivo() && dentro;
  }

  /**
   * El vigilante: la red de seguridad de última instancia. Cubre los casos en los
   * que el camino normal (`connection.update`) no llega a ejecutarse: una promesa
   * que rechazó, un socket que murió sin emitir `close`, un `setTimeout` perdido.
   *
   * `esperando-qr`, `desvinculada` y `bloqueada` se dejan en paz a propósito: no son fallos, son
   * estados que esperan a una persona. Reconectar ahí solo genera un código nuevo y
   * le tumba al dueño el que está mirando en la pantalla.
   */
  function vigilar() {
    estado.ultimaVigilancia = new Date().toISOString();
    medidor.muestrear();
    revisarMemoria();
    intentarSalir();
    estado.vinculando = vinculando();
    estado.credencialesSinGuardar = credenciales.sucias;
    if (obsoleto) return;
    // Lo que no se pudo guardar la última vez se vuelve a intentar aquí, esté como esté la conexión.
    void credenciales.reintentar();

    if (estado.conexion === "desvinculada" || estado.conexion === "esperando-qr" || estado.conexion === "bloqueada") return;

    if (estado.conexion === "conectada") {
      if (socketAbierto()) return;
      // Dice estar conectada y el socket no está abierto: es un zombi.
      log.error("El socket dice conectada pero no está abierto. Rescatando.");
      estado.ultimoError = "socket zombi: conectada sin socket abierto";
      estado.rescatesDelVigilante += 1;
      abiertaDesde = 0;
      ponerConexion("cerrada");
      programarReconexion(0);
      return;
    }

    // `cerrada` o `arrancando`. Si ya hay algo en camino, no se pisa.
    if (reconexionProgramada || arrancando) return;
    // Y se le da al camino normal el tiempo de hacer su trabajo antes de meterse: desde que se cayó, y desde que se abrió
    // el último intento de conexión. Si ese intento sigue vivo, el margen es el largo (ver GRACIA_INTENTO_MS).
    const margen = intentoVivo() ? graciaIntentoMs : vigilanteMs;
    if (Date.now() - Math.max(estado.conexionDesde, intentoDesde) < margen) return;

    conectando = false;
    // Sin sesión vinculada y sin nadie pidiendo el código no hay nada que rescatar: se queda quieto (QR a
    // pedido). Reciclar aquí sería abrir conexiones contra WhatsApp para siempre sin que nadie las espere.
    if (sesionVinculada === false && Date.now() - ultimoPedidoQr >= QR_PEDIDO_VIGENTE_MS) {
      reposar();
      return;
    }
    log.error(`Nadie está reconectando y lleva caída. Rescatando (${estado.conexion}).`);
    estado.rescatesDelVigilante += 1;
    programarReconexion(0);
  }

  // ── «Escribiendo…» mientras la IA piensa ─────────────────────────────────

  /** jid → { desde, reloj }: a quién se le está mostrando «escribiendo…». @type {Map<string, { desde: number, reloj: ReturnType<typeof setTimeout> | null }>} */
  const escribiendoA = new Map();

  /** @param {string} jid */
  function pararPresencia(jid) {
    const p = escribiendoA.get(jid);
    if (!p) return;
    if (p.reloj) clearTimeout(p.reloj);
    escribiendoA.delete(jid);
  }

  function pararPresencias() {
    for (const jid of [...escribiendoA.keys()]) pararPresencia(jid);
  }

  /**
   * `POST /presencia`: { para } → «escribiendo…» para ese chat mientras la IA arma la respuesta.
   *
   * WhatsApp apaga el aviso solo a los pocos segundos, así que se repite cada 10 s, hasta 90 s o hasta que
   * empiece a salir la respuesta. SOLO a quien escribió hace poco: mostrarle «escribiendo…» a alguien que
   * nunca escribió a este número es una señal rara que no le conviene al número. Es un adorno: nunca falla
   * hacia quien llama ni pasa por la cola de envíos.
   *
   * @param {string} cuerpoTexto
   * @returns {Promise<{ status: number, cuerpo: any }>}
   */
  async function presencia(cuerpoTexto) {
    /** @type {any} */
    let crudo;
    try {
      crudo = JSON.parse(cuerpoTexto);
    } catch {
      return { status: 400, cuerpo: { error: "El cuerpo no es JSON." } };
    }
    const destino = resolverDestino(crudo?.para);
    if (!destino.ok) return { status: 400, cuerpo: { error: destino.motivo } };
    if (estado.conexion !== "conectada" || !socket) {
      return { status: 409, cuerpo: { error: "No hay conexión con WhatsApp.", estado: estado.conexion } };
    }
    const ultimo = ultimosEntrantes.get(destino.jid);
    if (!ultimo || Date.now() - ultimo.ts > PRESENCIA_SOLO_SI_ESCRIBIO_MS) {
      return { status: 200, cuerpo: { ok: true, mostrado: false, motivo: "no escribió hace poco" } };
    }
    if (escribiendoA.has(destino.jid)) return { status: 200, cuerpo: { ok: true, mostrado: true, repetido: true } };
    if (escribiendoA.size >= 50) return { status: 200, cuerpo: { ok: true, mostrado: false, motivo: "demasiados a la vez" } };

    // Al mismo chat por el que llegó su mensaje (puede ser un `@lid` aunque Juan lo conozca por su número).
    const chat = sinDispositivo(ultimo.key?.remoteJid) || destino.jid;
    const desde = Date.now();
    const turno = { desde, reloj: /** @type {ReturnType<typeof setTimeout> | null} */ (null) };
    escribiendoA.set(destino.jid, turno);
    const mostrar = () => {
      if (escribiendoA.get(destino.jid) !== turno) return;
      if (estado.conexion !== "conectada" || !socket) {
        pararPresencia(destino.jid);
        return;
      }
      if (Date.now() - desde >= PRESENCIA_MAX_MS) {
        // Se acabó el tope y no salió respuesta: se apaga el aviso en vez de dejarlo colgado.
        pararPresencia(destino.jid);
        Promise.resolve()
          .then(() => socket?.sendPresenceUpdate("paused", chat))
          .catch(() => {});
        return;
      }
      Promise.resolve()
        .then(() => socket.sendPresenceUpdate("composing", chat))
        .catch(() => {
          /* la presencia nunca rompe nada */
        });
      turno.reloj = setTimeout(mostrar, PRESENCIA_CADA_MS);
      turno.reloj.unref?.();
    };
    mostrar();
    return { status: 200, cuerpo: { ok: true, mostrado: true } };
  }

  // ── Lo que llega ─────────────────────────────────────────────────────────

  /** Una a la vez: un archivo de 12 MB pasa varias veces por memoria (se pensó para `lite`, 256 MiB; con `basic` sobra, y se deja así). */
  const colaEntrantes = crearCola({ maxPendientes: 500, esperaMaxMs: 10 * 60_000 });

  /**
   * Los nombres del chat que conocemos. WhatsApp está pasando a identificadores LID,
   * y el mismo chat puede venir como `507…@s.whatsapp.net` o como `…@lid`.
   * @param {any} s @param {any} msg
   */
  async function nombresDelChat(s, msg) {
    /** @type {string[]} */
    const nombres = [msg.key?.remoteJid, msg.key?.remoteJidAlt].filter(Boolean);
    const mapa = s.signalRepository?.lidMapping;
    for (const jid of [...nombres]) {
      try {
        if (jid.endsWith("@lid") && mapa?.getPNForLID) nombres.push(await mapa.getPNForLID(jid));
        else if (jid.endsWith("@s.whatsapp.net") && mapa?.getLIDForPN) nombres.push(await mapa.getLIDForPN(jid));
      } catch {
        // El mapa es una ayuda, no un requisito: con el jid original alcanza casi siempre.
      }
    }
    return [...new Set(nombres.filter(Boolean).map((j) => /** @type {string} */ (sinDispositivo(j))))];
  }

  /**
   * Un paquete de mensajes de Baileys. Los paquetes chicos (lo normal: uno o dos mensajes) se atienden enseguida; uno grande
   * —lo que se acumuló mientras el puente estaba desconectado— se atiende de a `LOTE_ENTRANTES`, cediendo el turno entre
   * tandas para que el proceso siga contestando su /estado y nadie lo crea muerto.
   *
   * @param {any} s
   * @param {any[]} mensajes
   * @param {string} type
   * @param {() => boolean} [vigente]  Si el socket dejó de ser el vigente, las tandas que faltan se descartan.
   */
  function alLlegarMensajes(s, mensajes, type, vigente = () => true) {
    atenderTanda(s, mensajes.slice(0, LOTE_ENTRANTES), type);
    if (mensajes.length <= LOTE_ENTRANTES) return;
    (async () => {
      for (let i = LOTE_ENTRANTES; i < mensajes.length; i += LOTE_ENTRANTES) {
        await ceder();
        if (!vigente()) return;
        atenderTanda(s, mensajes.slice(i, i + LOTE_ENTRANTES), type);
      }
    })().catch((e) => anotarError("entrantes en tandas", e));
  }

  /**
   * @param {any} s
   * @param {any[]} mensajes
   * @param {string} type
   */
  function atenderTanda(s, mensajes, type) {
    for (const msg of mensajes) {
      const decision = decidirUpsert(msg, type, {
        enviados: enviadosPorElBot,
        yo: [s.user?.id, s.user?.lid],
      });
      if (decision.accion === "ignorar") {
        ignorar(decision.motivo);
        // «Conectado pero sordo»: el mensaje llegó y no se pudo abrir (lib/ilegibles.mjs).
        if (decision.motivo === "ilegible") alIlegible(msg.key);
        continue;
      }
      const id = msg.key.id;
      if (vistos.has(id)) {
        ignorar("duplicado");
        continue;
      }
      vistos.add(id);
      if (vistos.size > VISTOS_MAX) vistos.delete(vistos.values().next().value);

      const propio = decision.accion === "propio";
      if (propio) estado.respuestasDelTelefono += 1;
      else {
        estado.mensajesRecibidos += 1;
        estado.ultimoMensajeEn = new Date().toISOString();
        series.mensajes.sumar(1);
        // Llegó mientras el puente estaba desconectado y WhatsApp lo entrega ahora (`append`): se cuenta aparte.
        if (type !== "notify") estado.atrasadosEntregados += 1;
        recordarEntrante(sinDispositivo(msg.key.remoteJid), msg.key);
      }

      colaEntrantes
        .ejecutar(() => entregar(s, msg, propio))
        .catch((e) => {
          // Si no llegó a Juan, que una re-entrega de WhatsApp pueda volver a intentarlo.
          vistos.delete(id);
          anotarError("entregar", e);
        })
        // Una salida que espera trabajo en curso se reintenta al terminar cada entrega.
        .finally(intentarSalir);
    }
  }

  /**
   * Arma el JSON del contrato y lo entrega al Worker, con reintentos. Juan es
   * idempotente por `id_mensaje`, así que repetir es seguro.
   * @param {any} s @param {any} msg @param {boolean} propio
   */
  async function entregar(s, msg, propio) {
    const armado = await armarEntrante(msg, {
      propio,
      candidatos: await nombresDelChat(s, msg),
      // En tramos y con tope (lib/entrante.mjs): un video de 200 MB ya no se baja entero antes de descartarlo.
      descargarMedio: (m, { maxBytes }) =>
        descargarConTope(() => baileys.downloadMediaMessage(m, "stream", {}, { logger: loggerBaileys, reuploadRequest: s.updateMediaMessage }), { maxBytes }),
    });
    if (!armado) {
      ignorar("sin_contenido");
      return;
    }
    // Para marcar como leído al contestar: también bajo el número real si el chat llegó como @lid.
    if (!propio && typeof armado.payload.jid === "string") recordarEntrante(armado.payload.jid, msg.key);
    if (armado.payload.medio) estado.archivosRecibidos += 1;
    else if (armado.sinMedio) estado.ultimoError = `archivo no adjuntado (${JSON.stringify(armado.payload.medio_omitido)})`;

    const cuerpo = JSON.stringify(armado.payload);
    // Hasta ~1,5 min de reintentos. WhatsApp ya dio el mensaje por entregado y NO lo vuelve a mandar, y el
    // contenedor no tiene disco: si el Worker tarda en volver (un despliegue, un corte corto) y aquí se
    // desiste a los 8 s, ese mensaje del cliente se pierde para siempre.
    const esperas = ESPERAS_DE_ENTREGA_MS;
    /** @type {unknown} */
    let ultimo = null;
    for (const espera of esperas) {
      if (espera) await dormir(espera);
      try {
        const r = await puente("/puente/entrante", {
          method: "POST",
          headers: { "content-type": "application/json" },
          body: cuerpo,
        });
        if (r.ok) {
          if (!propio) estado.mensajesProcesados += 1;
          return;
        }
        const detalle = (await r.text().catch(() => "")).replace(/\s+/g, " ").slice(0, 200);
        ultimo = new Error(`entrante → ${r.status} · ${detalle}`);
        // Un 4xx es definitivo (cuerpo mal formado, token): repetir no lo arregla.
        if (r.status >= 400 && r.status < 500) break;
      } catch (e) {
        ultimo = e;
      }
    }
    estado.entregasFallidas += 1;
    throw ultimo instanceof Error ? ultimo : new Error("no se pudo entregar el mensaje");
  }

  // ── Lo que sale ──────────────────────────────────────────────────────────

  const colaEnvios = crearCola({ maxPendientes: ritmo.colaMax, esperaMaxMs: ritmo.colaEsperaMaxMs });

  /** Lo que WhatsApp contestó sobre cada número (¿existe?), para no preguntarlo dos veces. @type {Map<string, { existe: boolean, hasta: number }>} */
  const verificados = new Map();

  /**
   * ¿Ese número tiene WhatsApp? `null` = no se pudo saber. Solo se pregunta antes de escribirle PRIMERO a
   * alguien: mandar mensajes a números que no existen es de lo que más delata a un número que hace envíos
   * en frío, y además el mensaje quedaba como «enviado» sin que nadie lo recibiera.
   * @param {string} e164
   * @returns {Promise<boolean | null>}
   */
  async function tieneWhatsApp(e164) {
    const ahora = Date.now();
    const visto = verificados.get(e164);
    if (visto && visto.hasta > ahora) return visto.existe;
    /** @type {unknown} */
    let lista;
    try {
      lista = await conPlazo(socket.onWhatsApp(e164), VERIFICAR_PLAZO_MS, "comprobar el número");
    } catch (e) {
      anotarError("comprobar el número", e);
      return null;
    }
    if (!Array.isArray(lista)) return null;
    const existe = lista.some((x) => x && x.exists === true);
    verificados.delete(e164);
    verificados.set(e164, { existe, hasta: ahora + VERIFICADO_VALE_MS });
    if (verificados.size > 500) verificados.delete(/** @type {string} */ (verificados.keys().next().value));
    return existe;
  }

  /**
   * Un envío que no termina es un socket enfermo: se suelta YA (lo que quedó a medias muere con él, no
   * sale después por sorpresa) y se reconecta por el camino de siempre.
   * @param {string} motivo
   */
  function reciclarSocket(motivo) {
    if (estado.conexion !== "conectada") return;
    log.error(`${motivo}. Se recicla la conexión.`);
    estado.rescatesDelVigilante += 1;
    cerrarAnterior();
    ponerConexion("cerrada");
    estado.ultimoError = motivo;
    programarReconexion(0);
  }

  /**
   * `POST /enviar`: { para, chunks, medios? } → texto, imágenes con pie y documentos.
   * `frio`: lo dice el Worker (cabecera `x-wa-frio`) cuando esa persona no nos ha escrito: antes de mandar
   * se comprueba que el número tenga WhatsApp.
   * @param {string} cuerpoTexto
   * @param {{ frio?: boolean }} [opciones]
   * @returns {Promise<{ status: number, cuerpo: any }>}
   */
  async function enviar(cuerpoTexto, { frio = false } = {}) {
    /** @type {unknown} */
    let crudo;
    try {
      crudo = JSON.parse(cuerpoTexto);
    } catch {
      return { status: 400, cuerpo: { error: "El cuerpo no es JSON." } };
    }
    const v = validarEnviar(crudo, { hostsPermitidos });
    if (!v.ok) return { status: v.status, cuerpo: { error: v.error } };
    const plan = v.plan;

    if (estado.conexion !== "conectada" || !socket) {
      return { status: 409, cuerpo: { error: "No hay conexión con WhatsApp.", estado: estado.conexion } };
    }
    // El contenedor se va a reiniciar: lo que entre ahora quedaría cortado a la mitad. Juan reintenta después.
    if (salida) {
      return { status: 503, cuerpo: { error: "El puente se está reiniciando; reintentar en un momento.", reintentar_en_s: 30 } };
    }

    try {
      const res = await colaEnvios.ejecutar(async () => {
        if (estado.conexion !== "conectada" || !socket) {
          return { fallo: { status: 409, cuerpo: { error: "No hay conexión con WhatsApp.", estado: estado.conexion } } };
        }
        // Ya va a salir la respuesta: el «escribiendo…» de mientras la IA pensaba se apaga (la secuencia pone el suyo).
        pararPresencia(plan.para.jid);
        if (frio && verificarFrios && plan.para.e164 && typeof socket.onWhatsApp === "function") {
          const existe = await tieneWhatsApp(plan.para.e164);
          if (existe === false) {
            estado.sinWhatsApp += 1;
            // 422 y con estas palabras: quien llama no debe reintentarlo (el número no va a aparecer).
            return { fallo: { status: 422, cuerpo: { ok: false, error: "Ese número no tiene WhatsApp: no se le escribió.", motivo: "sin_whatsapp" } } };
          }
          if (existe === null) {
            // No se pudo saber: mejor no escribirle a ciegas a alguien que nunca nos escribió. Se reintenta.
            return {
              fallo: { status: 503, cuerpo: { ok: false, error: "No se pudo comprobar si ese número tiene WhatsApp; se reintenta en un momento.", motivo: "sin_comprobar", reintentar_en_s: 60 } },
            };
          }
        }
        // Los archivos se bajan DENTRO del turno (uno a la vez, la memoria es poca) y
        // ANTES del primer mensaje: si uno no sirve, no sale una respuesta a medias.
        /** @type {import("./lib/envio.mjs").MedioListo[]} */
        const medios = [];
        for (const [i, m] of plan.medios.entries()) {
          const r = await descargar(m.url, {
            tipo: m.tipo,
            mimesPermitidos: MIMES_SALIENTES[m.tipo],
            maxBytes: LIMITE_SALIENTE[m.tipo],
            hostsPermitidos,
            mimeDeclarado: m.mime,
          });
          if (!r.ok) {
            return { fallo: { status: r.estado === 422 ? 422 : 502, cuerpo: { error: `medios[${i}]: ${r.motivo}.` } } };
          }
          medios.push({
            tipo: m.tipo,
            bytes: r.bytes,
            mime: r.mime,
            nombre: nombreSeguro(m.nombre, r.mime, m.tipo === "imagen" ? "imagen" : "documento"),
            pie: m.pie,
            restoPie: m.restoPie,
          });
        }
        const envio = await enviarSecuencia({
          sock: socket,
          jid: plan.para.jid,
          burbujas: plan.burbujas,
          medios,
          generarId: baileys.generateMessageIDV2,
          registro: enviadosPorElBot,
          ritmo,
          dormir,
          azar,
          ultimoEntrante: ultimosEntrantes.get(plan.para.jid) ?? null,
          plazos: PLAZOS_DE_ENVIO,
          fallosDeLlaves: () => kv.fallosDeLlaves,
          alEnviar: (id, contenido) => {
            if (contenido?.text) {
              textosEnviados.set(id, { conversation: contenido.text });
              if (textosEnviados.size > 300) textosEnviados.delete(textosEnviados.keys().next().value);
            }
          },
        });
        estado.mensajesEnviados += envio.ids.length;
        return { envio };
      }).finally(() => {
        // Una salida que espera trabajo en curso se reintenta al terminar cada envío.
        queueMicrotask(intentarSalir);
      });

      if ("fallo" in res && res.fallo) return res.fallo;
      const envio = /** @type {NonNullable<typeof res.envio>} */ (res.envio);
      if (envio.ok) {
        return {
          status: 200,
          cuerpo: { ok: true, id_mensaje: envio.ids[envio.ids.length - 1], ids: envio.ids, enviados: envio.enviados },
        };
      }
      anotarError("enviar", envio.error);
      if (envio.colgado) reciclarSocket("un envío no terminó a tiempo");
      if (envio.dudoso) {
        // El mensaje salió y lo que falló fue guardar sus llaves (lib/envio.mjs): reintentarlo lo duplicaría en el teléfono
        // del cliente. `dudoso` le dice a quien llama que NO repita ese mensaje; `ids` y `enviados` siguen siendo solo lo
        // que salió con seguridad.
        estado.enviosDudosos += 1;
        return {
          status: 502,
          cuerpo: {
            ok: false,
            dudoso: true,
            id_dudoso: envio.dudoso,
            error: envio.error,
            ids: envio.ids,
            enviados: envio.enviados,
            parcial: envio.ids.length > 0,
          },
        };
      }
      return {
        status: 502,
        cuerpo: { ok: false, error: envio.error, ids: envio.ids, enviados: envio.enviados, parcial: envio.ids.length > 0 },
      };
    } catch (e) {
      if (e instanceof ColaLlena || e instanceof EsperaAgotada) {
        return { status: 503, cuerpo: { error: e.message, reintentar_en_s: 30 } };
      }
      anotarError("enviar", e);
      return { status: 500, cuerpo: { error: e instanceof Error ? e.message : String(e) } };
    }
  }

  // ── Foto de perfil ───────────────────────────────────────────────────────

  /** De dónde sirve WhatsApp las fotos de perfil: solo ahí se baja (la descarga segura rechaza cualquier otro nombre). */
  const HOSTS_FOTO_DE_PERFIL = ["pps.whatsapp.net", "mmg.whatsapp.net"];
  const MAX_FOTO_DE_PERFIL = 300 * 1024;

  /**
   * `POST /foto-perfil`: { para } → { ok, mime, base64 } con la foto pequeña de quien escribe.
   * 404 si no tiene foto o no deja verla (es lo normal, no un error). No pasa por la cola de envíos: no escribe nada.
   * @param {string} cuerpoTexto
   * @returns {Promise<{ status: number, cuerpo: any }>}
   */
  async function fotoDePerfil(cuerpoTexto) {
    /** @type {any} */
    let crudo;
    try {
      crudo = JSON.parse(cuerpoTexto);
    } catch {
      return { status: 400, cuerpo: { error: "El cuerpo no es JSON." } };
    }
    const destino = resolverDestino(crudo?.para);
    if (!destino.ok) return { status: 400, cuerpo: { error: destino.motivo } };
    if (estado.conexion !== "conectada" || !socket) {
      return { status: 409, cuerpo: { error: "No hay conexión con WhatsApp.", estado: estado.conexion } };
    }
    /** @type {unknown} */
    let url;
    try {
      url = await socket.profilePictureUrl(destino.jid, "preview");
    } catch {
      return { status: 404, cuerpo: { ok: false, error: "sin foto de perfil" } };
    }
    if (typeof url !== "string" || !url) return { status: 404, cuerpo: { ok: false, error: "sin foto de perfil" } };
    const r = await descargar(url, {
      tipo: "imagen",
      mimesPermitidos: ["image/jpeg", "image/png", "image/webp"],
      maxBytes: MAX_FOTO_DE_PERFIL,
      hostsPermitidos: HOSTS_FOTO_DE_PERFIL,
      mimeDeclarado: "image/jpeg",
    });
    if (!r.ok) return { status: 502, cuerpo: { ok: false, error: `no se pudo bajar la foto: ${r.motivo}` } };
    return { status: 200, cuerpo: { ok: true, mime: r.mime, base64: Buffer.from(r.bytes).toString("base64") } };
  }

  // ── Métricas para /estado ────────────────────────────────────────────────

  /**
   * Lo que hizo falta y no se tenía cuando otra instalación de este puente murió con el código 137: memoria y procesador
   * por dentro, cuántas llaves escribe y de qué clase, cuántos mensajes procesa, qué hay en cola y desde cuándo no entra
   * nada. Solo números: nunca un texto, un número de teléfono ni una llave.
   */
  function metricas() {
    const ahora = Date.now();
    while (reconexionesRecientes.length && ahora - reconexionesRecientes[0] > HORA_MS) reconexionesRecientes.shift();
    const ultimo = estado.ultimoMensajeEn ? Date.parse(estado.ultimoMensajeEn) : null;
    return {
      ...medidor.leer(),
      ventanaMin: Math.round(VENTANA_MS / 60_000),
      llaves: {
        escritas: series.llaves.total(),
        preKeysNuevas: series.preKeysNuevas.total(),
        preKeysUsadas: series.preKeysUsadas.total(),
        trafico: series.trafico.total(),
        lotesSoloPreKeys: series.lotesSoloPreKeys.total(),
      },
      mensajes: {
        recibidos: estado.mensajesRecibidos,
        procesados: estado.mensajesProcesados,
        enLaVentana: series.mensajes.total(),
        // Los que llegaron y no se pudieron abrir (lib/ilegibles.mjs): si suben y los de arriba no, está sordo.
        ilegibles: estado.mensajesIlegibles,
        ilegiblesEnLaVentana: series.ilegibles.total(),
        ultimoIlegibleEn: estado.ultimoIlegibleEn,
        minutosDesdeElUltimo: ultimo === null ? null : Math.floor((ahora - ultimo) / 60_000),
      },
      colas: { entrantes: colaEntrantes.pendientes, envios: colaEnvios.pendientes },
      reconexionesUltimaHora: reconexionesRecientes.length,
    };
  }

  // ── HTTP interno: lo que el Worker consulta ──────────────────────────────

  /**
   * @param {{ metodo: string, ruta: string, cuerpo?: string, frio?: boolean }} peticion
   * @returns {Promise<{ status: number, cuerpo: any }>}
   */
  async function manejar({ metodo, ruta, cuerpo = "", frio = false }) {
    if (ruta === "/estado") {
      return {
        status: 200,
        cuerpo: {
          ...estado,
          vinculando: vinculando(),
          credencialesSinGuardar: credenciales.sucias,
          // Un intento de conexión en curso que todavía merece paciencia (el Durable Object no le pide reconectar ni lo
          // reinicia por eso).
          intentoEnCurso: intentoEnCurso(),
          enviosEnCola: colaEnvios.pendientes,
          entrantesEnCola: colaEntrantes.pendientes,
          metricas: metricas(),
        },
      };
    }

    // El error va incluido a propósito: cuando no hay QR ni conexión, el error ES la
    // información, y obligar a abrir otra ruta para verlo es esconderlo justo cuando importa.
    if (ruta === "/qr") {
      // QR a pedido: mientras alguien lo pida se generan códigos; si nadie lo pide, el puente queda quieto.
      ultimoPedidoQr = Date.now();
      const despertado = despertarParaQr();
      const vigente = qrVigente();
      return {
        status: 200,
        cuerpo: {
          qr: vigente,
          // La edad es el diagnóstico: un QR viejo explica por qué el teléfono dice
          // «Revisa tu conexión» sin que nada más falle.
          edadMs: vigente ? Date.now() - qrEn : null,
          // Cuánto le queda: la pantalla lo muestra como cuenta atrás y pide otro al llegar a cero.
          venceEnMs: vigente ? Math.max(0, qrVenceEn - Date.now()) : null,
          generados: estado.qrGenerados,
          estado: estado.conexion,
          // Sin código todavía, pero viene uno en camino (recién pedido, o entre un código y el siguiente).
          preparando: !vigente && (despertado || reconexionProgramada || conectando) && estado.conexion !== "conectada",
          vinculando: vinculando(),
          ultimoError: estado.ultimoError,
        },
      };
    }

    if (ruta === "/enviar" && metodo === "POST") return enviar(cuerpo, { frio });
    if (ruta === "/foto-perfil" && metodo === "POST") return fotoDePerfil(cuerpo);
    if (ruta === "/presencia" && metodo === "POST") return presencia(cuerpo);

    // La empuja el latido del Durable Object cuando ve el contenedor prendido pero
    // WhatsApp desconectado. Es idempotente: si ya hay una reconexión en camino, no
    // hace nada. Lo barato antes que el martillo de destruir el contenedor entero.
    if (ruta === "/reconectar" && metodo === "POST") {
      if (estado.conexion === "desvinculada" || estado.conexion === "bloqueada") {
        return {
          status: 409,
          cuerpo: {
            error:
              estado.conexion === "bloqueada"
                ? "WhatsApp restringió o cerró la cuenta. No se reconecta solo: lo decide una persona."
                : "El número está desvinculado. Hay que escanear un código nuevo.",
            estado: estado.conexion,
          },
        };
      }
      // Lo que NO se pisa: un código QR que alguien puede estar escaneando, un emparejamiento a medias y
      // una conexión que todavía está abriendo. Reconectar ahí abría un segundo socket mientras el primero
      // seguía leyendo la sesión: el teléfono quedaba «a medio vincular».
      const enCurso = intentoEnCurso();
      const ignorada = estado.conexion === "esperando-qr" || vinculando() ? "vinculando" : enCurso ? "conectando" : estado.conexion === "conectada" && socketAbierto() ? "conectada" : null;
      if (!ignorada) programarReconexion(0);
      return {
        status: 200,
        cuerpo: {
          ok: true,
          estado: estado.conexion,
          programada: reconexionProgramada,
          ...(ignorada ? { ignorada } : {}),
          proximoIntentoEn: estado.proximoIntentoEn,
        },
      };
    }

    // «Desvincular»: cierra la sesión en WhatsApp, borra la sesión ENTERA (queda una copia restaurable en el
    // Worker) y abre una nueva: el código QR sale en la misma pantalla, sin tener que reiniciar nada.
    if (ruta === "/logout" && metodo === "POST") {
      const s = socket;
      try {
        if (s) await conPlazo(s.logout(), 5000, "cerrar la sesión en WhatsApp");
      } catch {
        /* ya estaba cerrado, o WhatsApp no contestó: la sesión se borra igual */
      }
      // `logout()` provoca un cierre 401 que también desvincula: es la misma operación, no dos.
      await desvincular();
      estado.bloqueo = null;
      // Lo pidió una persona que está mirando la pantalla: sale un código nuevo.
      ultimoPedidoQr = Date.now();
      despertarParaQr();
      return { status: 200, cuerpo: { ok: true, estado: estado.conexion, sesionBorrada: !sesionPorBorrar } };
    }

    return { status: 404, cuerpo: { error: "no existe" } };
  }

  // ── Arranque ─────────────────────────────────────────────────────────────

  /** @type {ReturnType<typeof setInterval> | null} */
  let reloj = null;

  /**
   * Arranque con reintentos y espera creciente. Si el Worker está caído no sirve
   * reintentar cada segundo: se castiga al Worker y no se arregla nada. El proceso
   * SIGUE EN PIE, que es lo que permite leer el error desde fuera.
   */
  async function arrancar() {
    if (!reloj) {
      reloj = setInterval(() => {
        // Dentro de un try: una excepción aquí mataría el intervalo, y un vigilante
        // que se muere en silencio es peor que no tener vigilante.
        try {
          vigilar();
        } catch (e) {
          anotarError("vigilante", e);
        }
      }, vigilanteMs);
    }
    let intentos = 0;
    for (;;) {
      if (obsoleto || detenido) {
        arrancando = false;
        return;
      }
      try {
        await conectar();
        // A partir de aquí el vigilante manda: el bucle de arranque ya no reintenta.
        arrancando = false;
        return;
      } catch (e) {
        if (e instanceof EscritorObsoleto) {
          arrancando = false;
          return;
        }
        intentos += 1;
        anotarError(`arranque (intento ${intentos})`, e);
        await dormir(Math.min(2000 * 2 ** (intentos - 1), 60_000));
      }
    }
  }

  /**
   * Apaga con orden: suelta el socket (WhatsApp ve un cierre limpio, no una caída), y espera —con tope— a que
   * las credenciales pendientes queden guardadas y a que lo ya recibido termine de llegarle a Juan. Antes el
   * proceso salía a los 500 ms: un mensaje que WhatsApp ya había dado por entregado y seguía en la fila se
   * perdía para siempre en cada despliegue.
   * Devuelve `true` si todo lo que iba camino del Worker (credenciales y llaves) quedó guardado.
   * @param {{ drenarMs?: number }} [opciones]
   * @returns {Promise<boolean>}
   */
  async function detener({ drenarMs = 0 } = {}) {
    detenido = true;
    if (reloj) clearInterval(reloj);
    reloj = null;
    if (relojDeReconexion) clearTimeout(relojDeReconexion);
    relojDeReconexion = null;
    reconexionProgramada = false;
    generacion += 1; // un conectar() en marcha ya no abre nada
    cerrarAnterior();
    if (drenarMs <= 0) return true;
    const hasta = Date.now() + drenarMs;
    await credenciales.reintentar();
    const credsGuardadas = await credenciales.esperar(Math.min(5000, drenarMs));
    // Las llaves en vuelo también: salir con un lote todavía viajando deja lo guardado detrás de lo que Baileys tiene en memoria.
    const llavesGuardadas = esperarLlaves ? await esperarLlaves(Math.min(CIERRE_ESPERA_ESCRITURAS_MS, drenarMs)) : true;
    while (colaEntrantes.pendientes > 0 && Date.now() < hasta) {
      await new Promise((r) => setTimeout(r, 100));
    }
    return credsGuardadas && llavesGuardadas;
  }

  return {
    estado,
    manejar,
    arrancar,
    detener,
    vigilar,
    anotarError,
    /** Solo para pruebas. */
    _interno: { programarReconexion, conectar, get socket() { return socket; }, enviadosPorElBot, colaEnvios },
  };
}
