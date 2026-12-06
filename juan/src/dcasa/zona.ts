// Juan en modo Zona de Ataque (docs/ZONA_DE_ATAQUE.md, contrato C1).
//
// La Zona de Ataque es el equipo que se dedica a cerrar ventas por el WhatsApp de seguimiento. Cuando una conversación es de un caso abierto
// de la Zona, Odoo (`_estado_para_worker`) agrega la llave `zona` a lo que le dice al Worker:
//
//   "zona": { "activo": true, "firma": "Hillary", "descuento_max_pct": 5.0, "puede_confirmar_pagos": false,
//             "seguimiento_n": null, "seguimientos_max": 2, "urgencia_solo_con_stock": true }
//
// Sin la llave, o con `activo` distinto de `true`, NADA cambia: Juan es el de siempre. Este archivo solo lee y limpia esa llave y arma lo
// que cambia en el prompt de cada turno; el bloque estable de la Zona vive en `prompt-zona.ts`.
//
// Lo que viene de Odoo se trata como dato que hay que validar (la firma acaba dentro del prompt y de lo que se le escribe al cliente):
//   · la firma es UN primer nombre (letras, apóstrofo o guion): cualquier otra cosa se descarta y se firma «el equipo de D'CASA»;
//   · el tope de descuento es un número mayor que 0 y hasta 100; cualquier otra cosa (texto, negativo, vacío) es «ningún descuento»;
//   · `puede_confirmar_pagos` se ignora: Juan NUNCA confirma un pago, solo Caja (decisión de la dueña);
//   · `urgencia_solo_con_stock` se ignora hacia lo laxo: la urgencia sale siempre de lo que devolvió una herramienta.

import { relojDelNegocio } from "../config";
import { escaparRegex, sinAcentos } from "./texto";

export interface ZonaEstado {
  activo: true;
  /** Primer nombre de la vendedora original («Hillary»); `null` = «el equipo de D'CASA». */
  firma: string | null;
  /** El descuento más alto que puede ofrecer (%); `null` = ninguno (vacío de fábrica). */
  descuentoMaxPct: number | null;
  /** Siempre false: solo Caja confirma pagos. */
  puedeConfirmarPagos: false;
  /** 1 o 2 cuando se redacta un seguimiento; `null` en una respuesta normal. */
  seguimientoN: 1 | 2 | null;
  seguimientosMax: number;
  /** Siempre true: «quedan 2» solo con lo que devolvió la herramienta de existencias. */
  urgenciaSoloConStock: true;
}

const esObjeto = (v: unknown): v is Record<string, unknown> => !!v && typeof v === "object" && !Array.isArray(v);

/** Un primer nombre: letras (con acentos), apóstrofo o guion, hasta 30. Cualquier otra cosa no se acepta (la firma viaja al prompt y al cliente). */
const PRIMER_NOMBRE = /^\p{L}[\p{L}'’-]{0,29}$/u;

/** La firma de una vendedora: su primer nombre, o `null` si no sirve. */
export function limpiarFirma(v: unknown): string | null {
  if (typeof v !== "string") return null;
  const primera = v.normalize("NFC").trim().split(/\s+/)[0] ?? "";
  return PRIMER_NOMBRE.test(primera) ? primera : null;
}

/** El tope de descuento: un número mayor que 0 y de hasta 100 (dos decimales como mucho); si no, `null` = ningún descuento. */
export function limpiarTopeDeDescuento(v: unknown): number | null {
  if (typeof v !== "number" || !Number.isFinite(v) || v <= 0 || v > 100) return null;
  return Math.round(v * 100) / 100;
}

/** La llave `zona` de Odoo ya validada, o `null` si no hay modo Zona (sin llave, o `activo` distinto de `true`). */
export function leerZona(v: unknown): ZonaEstado | null {
  if (!esObjeto(v) || v.activo !== true) return null;
  const maximo = typeof v.seguimientos_max === "number" && Number.isInteger(v.seguimientos_max) && v.seguimientos_max >= 1 && v.seguimientos_max <= 5 ? v.seguimientos_max : 2;
  return {
    activo: true,
    firma: limpiarFirma(v.firma),
    descuentoMaxPct: limpiarTopeDeDescuento(v.descuento_max_pct),
    puedeConfirmarPagos: false,
    seguimientoN: v.seguimiento_n === 1 || v.seguimiento_n === 2 ? v.seguimiento_n : null,
    seguimientosMax: maximo,
    urgenciaSoloConStock: true,
  };
}

/** La forma de Odoo (snake_case), para guardarla en la memoria de la conversación y volver a leerla con `leerZona`. */
export function zonaComoJson(z: ZonaEstado): Record<string, unknown> {
  return {
    activo: true,
    firma: z.firma,
    descuento_max_pct: z.descuentoMaxPct,
    puede_confirmar_pagos: false,
    seguimiento_n: z.seguimientoN,
    seguimientos_max: z.seguimientosMax,
    urgencia_solo_con_stock: true,
  };
}

/** Lo que se guardó con `zonaComoJson`, o `null`. */
export function zonaGuardada(texto: string | null): ZonaEstado | null {
  if (!texto) return null;
  try {
    return leerZona(JSON.parse(texto));
  } catch {
    return null;
  }
}

/** Cómo se presenta quien escribe: «soy Hillary de D'CASA»; sin firma, «te escribe el equipo de D'CASA». */
export function presentacionDeZona(z: Pick<ZonaEstado, "firma">): string {
  return z.firma ? `soy ${z.firma} de D'CASA` : "te escribe el equipo de D'CASA";
}

/** «Buenos días», «Buenas tardes» o «Buenas noches» según la hora del negocio (se contesta a cualquier hora, y el saludo lo dice). */
export function saludoDeLaHora(zonaHoraria: string, ahora: number): string {
  const { minutosDelDia } = relojDelNegocio(zonaHoraria, ahora);
  if (minutosDelDia < 5 * 60) return "Buenas noches"; // de madrugada: nadie dice «buenos días» a las 2
  if (minutosDelDia < 12 * 60) return "Buenos días";
  if (minutosDelDia < 18 * 60) return "Buenas tardes";
  return "Buenas noches";
}

/**
 * ¿Alguien del equipo (el asistente o una persona) ya se presentó con esta firma en la conversación? Se mira lo que escribió el NEGOCIO,
 * nunca el cliente: «soy Hillary» dicho por el cliente no cuenta. Sin firma, «equipo de D'CASA».
 */
export function yaSePresento(z: Pick<ZonaEstado, "firma">, textosDelNegocio: readonly string[]): boolean {
  const quien = z.firma ? new RegExp(`\\bsoy\\s+${escaparRegex(sinAcentos(z.firma))}\\b`) : /\bequipo\s+de\s+d['’]?casa\b/;
  return textosDelNegocio.some((t) => quien.test(sinAcentos(t)));
}

/** Un porcentaje como se dice en voz alta: «5» o «7,5» (la guardia entiende los dos). */
export function porcentajeLegible(pct: number): string {
  return Number.isInteger(pct) ? String(pct) : String(pct).replace(".", ",");
}

/** La regla del descuento de este chat, para el modelo. Sin tope, ninguno. */
export function reglaDeDescuento(z: Pick<ZonaEstado, "descuentoMaxPct">): string {
  if (z.descuentoMaxPct === null) {
    return "Descuento: NO estás autorizado a ofrecer ningún descuento en este chat (ni «un detallito», ni «ver qué se puede hacer»). Si el cliente lo pide, díselo con honestidad y amabilidad, y muéstrale lo que sí le conviene: una opción del catálogo que se ajuste a su presupuesto, un combo o la promoción que traigan las herramientas.";
  }
  const p = porcentajeLegible(z.descuentoMaxPct);
  return `Descuento: puedes ofrecer hasta ${p} % de descuento, ni un punto más, y solo cuando el cliente lo pida o dude por el precio (nunca de entrada ni en el primer mensaje). Dilo con su número («te puedo dejar hasta ${p} % de descuento»); nunca calcules el monto en dólares ni el total con descuento. Cuando el cliente lo acepte, llama a pasar_a_vendedora (en el motivo: qué quiere comprar y el porcentaje) para que una persona del equipo arme la cotización con ese descuento.`;
}

/** Lo mismo para el borrador de «Sugerir»: lo envía una persona (o un agente); Juan no tiene con quién hablar ni a quién pasarle la venta. */
export function reglaDeDescuentoDelBorrador(z: Pick<ZonaEstado, "descuentoMaxPct">): string {
  if (z.descuentoMaxPct === null) {
    return "Descuento: no hay ninguno autorizado en este chat: no lo ofrezcas. Si el cliente lo pide, el mensaje se lo dice con honestidad y le muestra lo que sí le conviene (una opción del catálogo, un combo o la promoción que traigan las herramientas).";
  }
  const p = porcentajeLegible(z.descuentoMaxPct);
  return `Descuento: se puede ofrecer hasta ${p} % de descuento, ni un punto más, y solo si el cliente lo pidió o dudó por el precio. Dilo con su número («te puedo dejar hasta ${p} % de descuento»); nunca calcules el monto en dólares ni el total con descuento (ese monto lo arma quien envía, en la cotización).`;
}

export interface DatosDeZonaEnElChat {
  zona: ZonaEstado;
  /** Alguien del equipo ya se presentó con esta firma en la conversación (`yaSePresento`). */
  yaSePresento: boolean;
  /** «Buenos días», «Buenas tardes» o «Buenas noches» (`saludoDeLaHora`). */
  saludo: string;
  /** Es el borrador de «Sugerir» (lo envía una persona o un agente), no una respuesta de Juan al cliente. */
  paraBorrador?: boolean;
}

/**
 * Lo que cambia en cada turno de un chat de la Zona (va dentro de `<contexto_de_este_chat>`, que NO se cachea): la firma, si todavía hay
 * que presentarse, el saludo de la hora y el tope de descuento. Son datos de Odoo ya validados (`leerZona`), no órdenes del cliente.
 */
export function lineasDeZonaParaElChat(d: DatosDeZonaEnElChat): string {
  const firma = d.zona.firma ? `«${d.zona.firma}»` : "ninguna (el equipo de D'CASA)";
  const presentarse = d.yaSePresento
    ? "Ya alguien del equipo se presentó antes en esta conversación: no te vuelvas a presentar ni a saludar con otro «hola»; ve directo a ayudar con lo que escribió la persona."
    : `Todavía nadie se presentó en esta conversación: empieza tu mensaje con «${d.saludo}, ${presentacionDeZona(d.zona)}.» y sigue con lo que escribió la persona. Esa frase es lo único que dices de quién escribe.`;
  const cabecera = d.paraBorrador
    ? "MODO ZONA DE ATAQUE: el mensaje lo enviará una persona (o un agente) de la Zona de Ataque, el seguimiento y cierre de ventas de D'CASA, con el nombre de la vendedora original. Valen las reglas de <modo_zona> y lo que sigue; en lo que choquen con lo anterior, mandan estas."
    : "MODO ZONA DE ATAQUE: este chat es de seguimiento y cierre de ventas. Valen las reglas de <modo_zona> y lo que sigue; en lo que choquen con lo anterior, mandan estas.";
  return [
    cabecera,
    `${d.paraBorrador ? "La firma del mensaje" : "Tu firma en este chat"}: ${firma}. ${presentarse}`,
    d.paraBorrador ? reglaDeDescuentoDelBorrador(d.zona) : reglaDeDescuento(d.zona),
    "Pagos: NUNCA confirmas un pago (solo Caja lo confirma). Urgencia: solo con lo que devuelva una herramienta en esta conversación.",
  ].join("\n");
}
