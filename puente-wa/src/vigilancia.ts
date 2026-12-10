// La decisión de cada vigilancia, sin entrada/salida.
//
// El Durable Object vigila a su contenedor cada 30 s (y el cron de plataforma cada
// minuto lo respalda). Aquí está el JUICIO: dado lo que dijo el contenedor, qué anota
// el diario y qué hay que hacer (nada, pedir que reconecte, o el martillo de
// destruir el contenedor). Aparte y puro para poder probarlo a fondo.

import { latidosParaReiniciar, type Veredicto } from "./comun";
import { normalizarSordera, sorderaNueva, type EstadoSordera } from "./sordera";

/** Lo último que el contenedor dijo de su memoria y su procesador (sobrevive a su muerte: contenedor/lib/metricas.mjs). */
export interface UltimasMetricas {
  en: string;
  rssMB: number | null;
  rssMaximoMB: number | null;
  heapUsadoMB: number | null;
  cpuPorcentaje: number | null;
  retrasoBucleMs: number | null;
}

export interface Diario {
  arrancadoEn: string;
  latidos: number;
  arranquesContenedor: number;
  ultimoArranque: string | null;
  ultimaMuerteVista: string | null;
  /**
   * Cuándo se vigiló por última vez. Es la señal que faltó el 16-sep-2026: el canal
   * llevaba horas mudo y el panel lo mostraba como si nada.
   */
  ultimoLatidoEn: number | null;
  /** Vigilancias seguidas con el contenedor prendido pero WhatsApp caído. */
  desconectadoSeguidos: number;
  /** La última vez que se vio el socket de WhatsApp realmente abierto (ISO). */
  ultimaConexionVista: string | null;
  /**
   * Desde cuándo NO hay una conexión sana (ms desde epoch), o null si la hay. Es lo que
   * lee `/api/estado` («desconectado desde hace N min») y lo que dispara el aviso.
   */
  sinConexionDesde: number | null;
  /** Cuántas veces hubo que destruir el contenedor para recuperarlo. */
  reiniciosForzados: number;
  /**
   * Reinicios forzados seguidos SIN haber recuperado la conexión. De aquí sale cuánto espera el siguiente
   * (cada vez el doble): vuelve a 0 al conectar o cuando una persona pide «Reiniciar».
   */
  reiniciosSeguidos: number;
  /** Lo último que impidió vigilar, si algo lo impidió. */
  ultimoFalloDelLatido: string | null;
  /** Por qué murió el contenedor la última vez, según el propio runtime. */
  ultimaSalida: string | null;
  /** Lo último que el contenedor dijo de su memoria y procesador (para saber de qué murió: el código 137 no lo dice). */
  ultimasMetricas: UltimasMetricas | null;
  /** Aviso por Telegram: hay uno enviado y todavía no se avisó la recuperación. */
  avisoActivo: boolean;
  ultimoAvisoEn: number | null;
  /** De qué fue el último aviso («caida», «necesita_qr», «bloqueo»): un bloqueo se avisa aunque ya se hubiera avisado una caída. */
  ultimoAvisoTipo: string | null;
  /** Última copia diaria de la sesión (ms desde epoch) y su resultado. */
  ultimaCopiaEn: number | null;
  ultimaCopiaR2: string | null;
  ultimoFalloDeCopia: string | null;
  /**
   * Las veces que el contenedor se apagó A PROPÓSITO (contenedor/lib/salida.mjs: llaves sin guardar, memoria alta) y la
   * última. No son caídas: el propio puente decidió reiniciarse porque seguir era peor.
   */
  salidasPropias: number;
  ultimaSalidaPropia: { codigo: number; motivo: string; en: string } | null;
  /** El detector de «conectado pero sordo» (src/sordera.ts). */
  sordera: EstadoSordera;
}

export function diarioNuevo(ahora = new Date()): Diario {
  return {
    arrancadoEn: ahora.toISOString(),
    latidos: 0,
    arranquesContenedor: 0,
    ultimoArranque: null,
    ultimaMuerteVista: null,
    ultimoLatidoEn: null,
    desconectadoSeguidos: 0,
    ultimaConexionVista: null,
    sinConexionDesde: null,
    reiniciosForzados: 0,
    reiniciosSeguidos: 0,
    ultimoFalloDelLatido: null,
    ultimaSalida: null,
    ultimasMetricas: null,
    avisoActivo: false,
    ultimoAvisoEn: null,
    ultimoAvisoTipo: null,
    ultimaCopiaEn: null,
    ultimaCopiaR2: null,
    ultimoFalloDeCopia: null,
    salidasPropias: 0,
    ultimaSalidaPropia: null,
    sordera: sorderaNueva(),
  };
}

/**
 * Un diario escrito por una versión anterior no trae los campos nuevos. Sin estos
 * respaldos, el primer `+= 1` daría NaN y ese NaN viajaría al estado.
 */
export function normalizarDiario(guardado: Partial<Diario> | undefined | null, ahora = new Date()): Diario {
  const base = diarioNuevo(ahora);
  if (!guardado) return base;
  const d = { ...base, ...guardado };
  d.sordera = normalizarSordera(guardado.sordera);
  if (typeof d.salidasPropias !== "number" || !Number.isFinite(d.salidasPropias)) d.salidasPropias = 0;
  return d;
}

export type Accion = "nada" | "pedir_reconexion" | "reiniciar";

/**
 * Aplica lo que dijo el contenedor al diario y decide qué hacer.
 *
 *   sano                    → todo al día; nada que hacer.
 *   esperando-a-una-persona → sin vincular o esperando el QR. NO es un fallo y NO se
 *                             reinicia: reiniciar genera un código nuevo y le tumba al
 *                             dueño el que está mirando. Sí cuenta como «sin conexión»
 *                             para el estado y el aviso.
 *   caido                   → prendido pero mudo: primero se le pide que reconecte
 *                             (barato); tras `LATIDOS_ANTES_DE_REINICIAR` seguidas, el
 *                             martillo. Si el martillo no lo arregla, el siguiente espera
 *                             el doble (`latidosParaReiniciar`): nunca un ciclo de reinicios.
 */
export function aplicarVigilancia(
  diario: Diario,
  veredicto: Veredicto,
  ahora: number,
): { diario: Diario; accion: Accion } {
  const d = { ...diario };

  if (veredicto === "sano") {
    d.desconectadoSeguidos = 0;
    d.reiniciosSeguidos = 0;
    d.sinConexionDesde = null;
    d.ultimaConexionVista = new Date(ahora).toISOString();
    return { diario: d, accion: "nada" };
  }

  if (d.sinConexionDesde === null) d.sinConexionDesde = ahora;

  if (veredicto === "esperando-a-una-persona") {
    d.desconectadoSeguidos = 0;
    return { diario: d, accion: "nada" };
  }

  d.desconectadoSeguidos += 1;
  if (d.desconectadoSeguidos >= latidosParaReiniciar(d.reiniciosSeguidos)) {
    d.reiniciosForzados += 1;
    d.reiniciosSeguidos += 1;
    d.desconectadoSeguidos = 0;
    return { diario: d, accion: "reiniciar" };
  }
  return { diario: d, accion: "pedir_reconexion" };
}

export type EstadoCanal = "apagado" | "iniciando" | "necesita_qr" | "conectado" | "desconectado" | "bloqueado";

/**
 * El estado que se le muestra al mundo en `/api/estado`:
 *
 *   apagado       PUENTE_ACTIVO no está en «on»: no se enciende el contenedor.
 *   conectado     WhatsApp conectado.
 *   necesita_qr   hay que escanear un código (nunca vinculado, o desvinculado desde el teléfono).
 *   desconectado  estuvo vinculado y ahora no hay conexión (se está reintentando).
 *   iniciando     recién encendido, todavía sin respuesta del contenedor.
 *   bloqueado     WhatsApp restringió o cerró la cuenta: el puente NO reintenta; lo decide una persona.
 */
export function resumirEstado(i: {
  activo: boolean;
  conexion: string | null | undefined;
  /** El contenedor dice que no hay sesión vinculada (o que hay un QR recién mostrado). */
  vinculando?: boolean;
  vinculadoAlgunaVez: boolean;
  sinConexionDesde: number | null;
  ahora: number;
}): { estado: EstadoCanal; conectado: boolean; desconectadoMin: number | null } {
  if (!i.activo) return { estado: "apagado", conectado: false, desconectadoMin: null };
  const min = i.sinConexionDesde === null ? null : Math.max(0, Math.floor((i.ahora - i.sinConexionDesde) / 60_000));
  if (i.conexion === "conectada") return { estado: "conectado", conectado: true, desconectadoMin: null };
  if (i.conexion === "bloqueada") return { estado: "bloqueado", conectado: false, desconectadoMin: min };
  if (i.conexion === "esperando-qr" || i.conexion === "desvinculada" || (i.vinculando === true && typeof i.conexion === "string")) {
    return { estado: "necesita_qr", conectado: false, desconectadoMin: min };
  }
  if (i.vinculadoAlgunaVez && min !== null) return { estado: "desconectado", conectado: false, desconectadoMin: min };
  return { estado: "iniciando", conectado: false, desconectadoMin: min };
}
