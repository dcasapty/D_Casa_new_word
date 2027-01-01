// `POST /odoo/revisar` (docs/ZONA_DE_ATAQUE.md, contrato C2): la guardia de salida de Juan sobre un texto que escribió una PERSONA o un
// AGENTE de IA (la Zona de Ataque: la pantalla y el MCP de Brian), antes de que Odoo lo envíe al cliente.
//
// La guardia de Juan (`dcasa/salvaguardas.ts`: `analizar` + `quitarGraves`) está solo en TypeScript, así que Odoo le pregunta al Worker. Aquí
// NO se llama a ninguna IA (no cuesta ni cuenta para el tope) y NO se envía nada: se devuelve el texto limpio y lo que se quitó.
//
//   Entrada: { texto, canal?, precios_ok?: ["$1,234.00"], precios_producto?: [...], autor?: "persona" | "agente", zona?, existencias_ok?: [2],
//              datos_ok?: ["+507 6026-1919"], disponibilidad_ok?: ["pocas"], apartado_ok?: true, gratis_ok?: true }
//     · `precios_ok`: los montos que SÍ pueden aparecer (los de la cotización de Odoo, el catálogo): cifras respaldadas, el texto no se toca.
//       Un elemento con 7 cifras o más y sin «$» (un teléfono, una cuenta) cuenta como `datos_ok`.
//     · `precios_producto` (extensión): precios de lista de un mueble. Igual que en Juan, si el texto los dice sin «+ ITBMS» se les agrega.
//     · `autor` (extensión): «persona» (una vendedora o la persona de la Zona puede decir «soy vendedora de D'CASA») o «agente» (una IA nunca
//       dice que es una persona). Sin dato, «agente»: lo más estricto.
//     · `zona` (extensión, la llave del contrato C1): con ella, un descuento dicho CON su porcentaje y dentro del tope no se quita. Sin ella el
//       tope es «ningún descuento»: lo escrito a mano SIEMPRE pasa por las reglas estrictas de la Zona (revisión adversarial, hallazgo A4).
//     · `datos_ok`: los teléfonos y cuentas de D'CASA que se pueden decir (cualquier otro número de teléfono o de cuenta se quita).
//     · `disponibilidad_ok`, `apartado_ok`, `gratis_ok`: lo que una herramienta respaldó («pocas»; existe un apartado; hay una promoción gratis).
//     · `emojis_ok` (2026-12-19): conserva los emojis aunque no venga la llave `zona` (lo que se escribe por las herramientas de Conversaciones;
//       el dueño: «son válidos también los emojis aquí»). Los signos dobles y el formato de documento se siguen arreglando.
//     · `modo: "avisar"` (2026-12-19, paridad con Conversaciones): solo con `autor: "persona"`. Lo que escribe una PERSONA no pierde oraciones:
//       sale como lo escribió (con la forma arreglada) y lo dudoso vuelve en `a_revisar` y en `avisos` para que lo confirme. Solo se quita lo
//       que pone en riesgo el dinero o los datos del cliente (`QUITAR_SIEMPRE`: una cuenta o un teléfono de pago que no es de D'CASA, pedir
//       la clave o la tarjeta, un enlace ajeno, repetir un dato que el cliente dio en confianza). Un agente de IA nunca usa este modo.
//       Los enlaces de Google Maps y Waze que pone la persona SÍ pasan (2026-12-22, `dcasa/enlaces-mapa.ts`): solo en este modo, por host
//       exacto y con ruta de mapa (`google.com/url?…` no), y si lo que se lee dentro del enlace no trae una cuenta ni otro enlace.
//     · `ofertas_ok: true` (Abrinay, 2026-12-31): solo con `autor: "agente"` (los asistentes conectados por el MCP de la Zona, que mandan lo que
//       les pide una persona; nunca Juan ni Sofía). Una frase que SOLO tiene de malo la oferta (envío gratis, regalo, descuento dicho o «solo
//       por hoy»: `esOferta`) sale como se escribió y vuelve en `a_revisar`. Todo lo demás se quita igual: precios y cifras sin respaldo,
//       plazos de entrega, crédito, apartados, pagos, datos y enlaces.
//   Los enlaces solo pueden ser del sitio (`URL_SITIO`), de sus subdominios o de los dominios que Odoo agregue en `dominios_permitidos`; los nombres
//   de `competidores` (Ajustes de Juan) y hablar mal de otros se quitan. Un texto con algo sin completar («[CONFIRMAR…]», «[PENDIENTE…]»,
//   «{{…}}», «<<…>>») se rechaza entero: sale `texto: ""` con lo que traía.
//   Salida:  { ok: true, texto, quitado: [oraciones que se quitaron], avisos: [en palabras de quien escribe], a_revisar?: [oraciones dudosas] }
//            { ok: false, causa: "no_se_pudo_revisar", error }   ← Odoo NO envía (falla cerrado), con 400 si el pedido no sirve y 500 si falló la revisión.
//   Si no queda nada (todo se quitó) contesta `ok: true` con `texto: ""`: Odoo no envía un mensaje vacío.
//
// Nunca se registra el texto, ni teléfonos, ni lo quitado: lo único que queda en el registro es que falló una revisión y de qué tipo de error.

import { corregirVoseo } from "./dcasa/voseo";
import { TODOS_LOS_CANALES, type CanalId } from "./canales/tipos";
import type { Config } from "./config";
import type { Env } from "./env";
import { HERRAMIENTAS_DEL_CONTRATO, NOMBRES_DE_HERRAMIENTAS_LOCALES, promptParaFugas } from "./dcasa/prompt";
import { promptParaFugasZona } from "./dcasa/prompt-zona";
import { apartarMapas } from "./dcasa/enlaces-mapa";
import { datosNormalizados, hostsPermitidos } from "./dcasa/estricto";
import { analizar, asegurarItbms, detectarFuga, extraerMontos, limpiarForma, parseMonto, quitarGraves, separarGraves, sinTrucosDeTexto, type ContextoRevision, type Problema, type TipoProblema } from "./dcasa/salvaguardas";
import { oraciones, sinAcentos } from "./dcasa/texto";
import { leerZona, type ZonaEstado } from "./dcasa/zona";
import { esObjeto, respuesta } from "./odoo-panel-comun";
import { QUE_SE_QUITO } from "./odoo-panel-sugerir";
import type { DepsRutas } from "./rutas";

/** Lo máximo que se revisa en un mensaje: el largo de un mensaje de WhatsApp. Más es un pedido torcido, no un mensaje. */
export const MAX_TEXTO_A_REVISAR = 4096;
/** El cuerpo entero del pedido (el texto más sus listas de montos): un pedido más grande ni se lee. */
const MAX_CUERPO = 32 * 1024;
/** Los montos que Odoo declara por pedido (su cliente manda hasta 200). */
const MAX_MONTOS = 200;
const MAX_QUITADO = 20;
const MAX_LETRAS_DE_LO_QUITADO = 300;

export const CAUSA_NO_SE_PUDO_REVISAR = "no_se_pudo_revisar";

/**
 * Lo que se quita SIEMPRE, también a una persona en `modo: "avisar"`: protege el dinero y los datos del cliente (una cuenta o un teléfono de
 * pago que no es de D'CASA, pedirle su clave o su tarjeta, un enlace que no es de D'CASA, repetir un dato que dio en confianza).
 */
export const QUITAR_SIEMPRE: ReadonlySet<TipoProblema> = new Set<TipoProblema>(["datos_de_pago", "pide_datos_sensibles", "enlace_ajeno", "secreto"]);

/** Las promesas que son una OFERTA (los nombres que les da `dcasa/salvaguardas.ts`); un plazo, un crédito o un pago no lo son. */
const PROMESA_DE_OFERTA = /^(?:descuento\b|entrega o flete gratis$|gratis\b|regalo$)/;

/** «El más vendido», «miles de clientes lo llevan»: no es una oferta, es un dato que nadie midió. */
const PRUEBA_SOCIAL = /\bmas\s+(?:vendid|pedid|popular|comprad)|\b(?:clientes|familias|personas)\b|\bse\s+vende\b/;

/** ¿Este problema es solo una oferta que Odoo no respalda (regalo, envío gratis, descuento, «solo por hoy»)? */
export function esOferta(p: Problema): boolean {
  return (p.tipo === "urgencia_inventada" && !PRUEBA_SOCIAL.test(p.detalle)) || (p.tipo === "promesa" && PROMESA_DE_OFERTA.test(p.detalle));
}

/** El plazo de la propia oferta: «vence en 8 horas», «es válida por 2 días». No es un plazo de entrega ni de pago. */
const VENCE_EN = /\b(?:vencen?|expiran?|se\s+vencen?|validos?|validas?|valen?|termina[n]?)\s+(?:en|por|durante|hasta)\s+(?:solo\s+)?(\d+(?:[.,]\d+)?\s*(?:horas?|dias?))\b/g;

/** De qué puede ser ese vencimiento: «los cambios son válidos por 30 días» o «el pago vence en 24 horas» no son la oferta. */
const ES_DE_LA_OFERTA = /\b(?:ofertas?|promo(?:cion(?:es)?)?|descuentos?|cotizacion(?:es)?|enlaces?|links?|precios?|gratis|regalos?)\b/;

/** Los problemas de UNA oración que no son la oferta. El porcentaje de un descuento dicho y el vencimiento de la oferta son parte de ella. */
function fueraDeLaOferta(oracion: string, graves: readonly Problema[]): Problema[] {
  const conDescuento = graves.some((g) => g.tipo === "promesa" && g.detalle.startsWith("descuento"));
  const t = sinAcentos(oracion);
  const vencimientos = new Set(ES_DE_LA_OFERTA.test(t) ? [...t.matchAll(VENCE_EN)].map((m) => m[1]) : []);
  return graves.filter((g) => !esOferta(g) && !(g.tipo === "cifra_inventada" && ((conDescuento && /%$|por ciento$/.test(g.detalle)) || vencimientos.has(g.detalle))));
}

export interface PeticionRevisar {
  texto: string;
  canal: CanalId | null;
  preciosOk: number[];
  preciosProducto: number[];
  existenciasOk: number[];
  /** Los teléfonos y cuentas de D'CASA que se pueden decir, ya normalizados (`datosNormalizados`). */
  datosOk: string[];
  /** Las etiquetas de existencias que una herramienta dijo («pocas»). */
  disponibilidadOk: string[];
  apartadoOk: boolean;
  gratisOk: boolean;
  autor: "persona" | "agente";
  zona: ZonaEstado | null;
  /** Conservar los emojis sin la llave `zona` (las herramientas de Conversaciones). */
  emojisOk?: boolean;
  /** «avisar»: a una persona no se le quitan oraciones (salvo `QUITAR_SIEMPRE`); se le dice qué revisar. Solo con `autor: "persona"`. */
  modo?: "quitar" | "avisar";
  /** Las ofertas de un asistente por el MCP salen (con aviso). Solo con `autor: "agente"`. */
  ofertasOk?: boolean;
}

export interface ResultadoRevisar {
  texto: string;
  quitado: string[];
  avisos: string[];
  /** En `modo: "avisar"` y con `ofertas_ok`: las oraciones que salen pero conviene confirmar. */
  aRevisar?: string[];
}

/** ¿Es un teléfono o una cuenta (7 cifras o más, sin «$» ni punto o coma decimal) y no un monto? */
function esDato(v: unknown): boolean {
  return typeof v === "string" && v.length <= 60 && !/[$.,]/.test(v) && v.replace(/\D/g, "").length >= 7;
}

/** Un monto como lo manda Odoo («$1,234.00», «1234.5», 1234.5), o null si no es un monto. */
function aMonto(v: unknown): number | null {
  if (typeof v === "number") return Number.isFinite(v) && v >= 0 ? v : null;
  if (typeof v !== "string" || v.length > 40 || esDato(v)) return null;
  const limpio = v.replace(/\+\s*ITBMS|US\$|U\$S|B\/\.?|USD|d[oó]lares|balboas|\$|\s/gi, "");
  if (!/^\d[\d.,]*$/.test(limpio)) return null;
  const n = parseMonto(limpio);
  return Number.isFinite(n) ? n : null;
}

/**
 * Una lista de montos opcional: `undefined` = ninguno; algo que no es una lista es un error. Un elemento que no es un monto («N/A») se
 * ignora: un monto que no se entiende no respalda ninguna cifra, así que la revisión queda igual de estricta (o más) y un dato raro no
 * bloquea todos los envíos.
 */
function montos(v: unknown, nombre: string): number[] | string {
  if (v === undefined || v === null) return [];
  if (!Array.isArray(v)) return `${nombre} debe ser una lista de montos, como «$1,234.00»`;
  if (v.length > MAX_MONTOS) return `${nombre}: como máximo ${MAX_MONTOS} montos`;
  return v.map(aMonto).filter((n): n is number => n !== null);
}

/** La petición validada, o el motivo (en español) por el que no sirve. */
export function validarRevisar(c: Record<string, unknown>): PeticionRevisar | string {
  if (typeof c.texto !== "string" || !c.texto.trim()) return "falta el texto que revisar";
  if (c.texto.length > MAX_TEXTO_A_REVISAR) return `el texto tiene como máximo ${MAX_TEXTO_A_REVISAR} letras`;
  if (c.canal !== undefined && c.canal !== null && (typeof c.canal !== "string" || !(TODOS_LOS_CANALES as readonly string[]).includes(c.canal))) return "canal inválido";
  const preciosOk = montos(c.precios_ok, "precios_ok");
  if (typeof preciosOk === "string") return preciosOk;
  const preciosProducto = montos(c.precios_producto, "precios_producto");
  if (typeof preciosProducto === "string") return preciosProducto;
  // Unidades que dijo la herramienta de existencias: enteros (solo valen con `zona`).
  let existenciasOk: number[] = [];
  if (c.existencias_ok !== undefined && c.existencias_ok !== null) {
    if (!Array.isArray(c.existencias_ok) || c.existencias_ok.length > MAX_MONTOS || c.existencias_ok.some((n) => typeof n !== "number" || !Number.isInteger(n) || n < 0 || n > 100_000)) {
      return "existencias_ok debe ser una lista de números enteros";
    }
    existenciasOk = c.existencias_ok as number[];
  }
  if (c.autor !== undefined && c.autor !== null && c.autor !== "persona" && c.autor !== "agente") return "autor debe ser «persona» o «agente»";
  if (c.emojis_ok !== undefined && c.emojis_ok !== null && typeof c.emojis_ok !== "boolean") return "emojis_ok debe ser true o false";
  if (c.ofertas_ok !== undefined && c.ofertas_ok !== null && typeof c.ofertas_ok !== "boolean") return "ofertas_ok debe ser true o false";
  if (c.modo !== undefined && c.modo !== null && c.modo !== "quitar" && c.modo !== "avisar") return "modo debe ser «quitar» o «avisar»";
  // Los teléfonos y cuentas de D'CASA: `datos_ok`, y lo que venga en `precios_ok` con forma de teléfono o cuenta. Lo que no se entiende no respalda nada.
  const crudosDeDatos = [...(Array.isArray(c.datos_ok) ? c.datos_ok.slice(0, MAX_MONTOS) : []), ...(Array.isArray(c.precios_ok) ? c.precios_ok : [])];
  if (c.datos_ok !== undefined && c.datos_ok !== null && !Array.isArray(c.datos_ok)) return "datos_ok debe ser una lista de teléfonos o cuentas";
  const datosOk = [...new Set(crudosDeDatos.filter((x): x is string => typeof x === "string" && x.length <= 60).flatMap((x) => datosNormalizados(x)))];
  const disponibilidadOk = Array.isArray(c.disponibilidad_ok) ? c.disponibilidad_ok.filter((x): x is string => typeof x === "string").map((x) => x.trim().toLowerCase().slice(0, 20)).slice(0, 10) : [];
  return {
    texto: c.texto,
    canal: typeof c.canal === "string" ? (c.canal as CanalId) : null,
    preciosOk,
    preciosProducto,
    existenciasOk,
    datosOk,
    disponibilidadOk,
    apartadoOk: c.apartado_ok === true,
    gratisOk: c.gratis_ok === true,
    autor: c.autor === "persona" ? "persona" : "agente",
    zona: leerZona(c.zona),
    emojisOk: c.emojis_ok === true,
    // Avisar en vez de quitar es SOLO para una persona: un agente de IA (o sin dato) siempre en el modo estricto.
    modo: c.modo === "avisar" && c.autor === "persona" ? "avisar" : "quitar",
    ofertasOk: c.ofertas_ok === true && c.autor === "agente",
  };
}

/** El contexto de la guardia para un texto escrito a mano: sin herramientas del turno, solo lo que Odoo declaró. */
function contextoDeRevision(p: PeticionRevisar, cfg: Config, urlSitio?: string): ContextoRevision {
  return {
    preciosProducto: new Set(p.preciosProducto),
    // Un monto declarado respalda esa cifra; nada más (lo que escribe el cliente, lo que «suena razonable» o un plazo no la respaldan).
    cifrasConocidas: new Set([...p.preciosOk, ...p.preciosProducto]),
    palabrasProhibidas: cfg.palabras_prohibidas,
    nombresHerramientas: [...HERRAMIENTAS_DEL_CONTRATO, ...NOMBRES_DE_HERRAMIENTAS_LOCALES],
    textoDelPrompt: p.zona ? promptParaFugasZona(cfg) : promptParaFugas(cfg),
    // Una persona puede decir «soy vendedora de D'CASA»; una IA nunca dice que es una persona.
    escribePersona: p.autor === "persona",
    // Una persona puede decir «reviso la ficha y te cuento»; un modelo que narra lo que hace no contesta (2026-12-15).
    escritoAMano: p.autor === "persona",
    // Lo que se escribe en la Zona de Ataque (la llave `zona`) conserva sus emojis, y también lo que Odoo pide con `emojis_ok` (las
    // herramientas de Conversaciones, 2026-12-19); sin nada de eso rige la voz de siempre, sin ellos.
    emojisOk: p.zona !== null || p.emojisOk === true,
    // Lo escrito a mano SIEMPRE pasa por las reglas estrictas de la Zona (A4); sin `zona` el tope de descuento es «ninguno».
    zona: {
      descuentoMaxPct: p.zona?.descuentoMaxPct ?? null,
      existenciasReales: new Set(p.existenciasOk),
      dominiosPermitidos: hostsPermitidos(urlSitio, ...cfg.dominios_permitidos),
      datosPermitidos: new Set(p.datosOk),
      competidores: cfg.competidores,
      pocasRespaldado: p.disponibilidadOk.includes("pocas"),
      apartadoRespaldado: p.apartadoOk,
      gratisRespaldado: p.gratisOk,
    },
  };
}

/** Lo que se deja sin completar en un mensaje: «[CONFIRMAR: …]», «[PENDIENTE]», «[COMPLETAR]», «{{nombre}}», «<<precio>>». Un texto así nunca sale. */
const SIN_COMPLETAR = /\[\s*(?:confirmar|pendiente|completar|por\s+completar|por\s+confirmar|llenar|rellenar|todo|xxx)\b|\[\s*(?:\.{3}|…)\s*\]|\[\[[^\]]*\]\]|\{\{[^}]*\}\}|<<[^>]*>>/i;

const soloEspacios = (t: string) => t.replace(/\s+/g, " ").trim();

/**
 * Quita lo que la marca no permite y devuelve qué se quitó. Lo que `analizar` arregla sin ambigüedad (emojis, signos dobles, «+ ITBMS» en un
 * precio de producto) se arregla; lo que cambiaría el sentido (una cifra inventada, una promesa, una fuga, «remate»…) se quita por oración.
 * Una fuga (una frase copiada del prompt, el nombre de una herramienta) corta el análisis: se quitan las oraciones que la llevan y lo que queda
 * se revisa entero, igual que el borrador de «Sugerir».
 */
function revisarEscrito(crudo: string, ctx: ContextoRevision): { texto: string; quitado: string[]; graves: TipoProblema[] } {
  const a = analizar(crudo, ctx);
  if (a.graves.some((g) => g.tipo === "fuga")) {
    const frases = oraciones(a.limpio);
    const limpias = frases.filter((o) => !detectarFuga(o, ctx));
    const quitadas = frases.filter((o) => detectarFuga(o, ctx));
    const resto = limpias.join(" ").trim();
    // Si lo que queda todavía la lleva (una fuga que cruza oraciones), no sale nada.
    if (!resto || detectarFuga(resto, ctx)) return { texto: "", quitado: frases, graves: ["fuga"] };
    const r = revisarEscrito(resto, ctx);
    return { texto: r.texto, quitado: [...quitadas, ...r.quitado], graves: ["fuga", ...r.graves] };
  }
  const graves = [...new Set(a.graves.map((g) => g.tipo))];
  if (graves.length === 0) return { texto: a.limpio.trim(), quitado: [], graves };
  const { texto, quitado } = separarGraves(a.limpio, ctx);
  // Falla cerrado: lo que sale tiene que pasar la guardia otra vez (algo que se ve en el texto entero y no en una sola oración no se puede
  // separar quitando oraciones). Si no pasa, no sale nada.
  if (texto && analizar(texto, ctx).graves.length > 0) return { texto: "", quitado: [...quitado, texto], graves };
  return { texto, quitado, graves };
}

/** El aviso de un precio de la cotización que se dijo sin «+ ITBMS» (puede ser un total, que no lo lleva): solo se avisa, el texto no se toca. */
function avisoDePrecioSinItbms(texto: string, preciosOk: readonly number[]): string | null {
  if (preciosOk.length === 0) return null;
  for (const o of oraciones(texto)) {
    if (/\b(?:total|subtotal|itbms|impuesto|abono|saldo|cuota|resta)\b/i.test(o)) continue;
    for (const m of extraerMontos(o)) {
      if (preciosOk.some((n) => Math.abs(n - m.valor) < 0.005) && !/^\s*(?:\(\s*)?(?:\+|más|mas|y)\s*(?:el\s+)?ITBMS/i.test(o.slice(m.fin, m.fin + 24))) {
        return "Hay un precio sin «+ ITBMS»: si es el precio de un mueble, agrégalo (si es el total de una cotización, déjalo así).";
      }
    }
  }
  return null;
}

/**
 * `modo: "avisar"` (una persona): el texto sale como lo escribió, con la forma arreglada (signos dobles, voseo, «+ ITBMS» en un precio de
 * catálogo, caracteres ocultos). Solo se quitan las oraciones con algo de `QUITAR_SIEMPRE`; las demás dudosas se devuelven en `aRevisar`.
 */
function revisarAvisando(crudo: string, ctx: ContextoRevision): { texto: string; quitado: string[]; duros: TipoProblema[]; blandos: TipoProblema[]; aRevisar: string[] } {
  const a = analizar(crudo, ctx);
  const tipos = [...new Set(a.graves.map((g) => g.tipo))];
  if (tipos.length === 0) return { texto: a.limpio.trim(), quitado: [], duros: [], blandos: [], aRevisar: [] };
  const duros = new Set<TipoProblema>();
  const blandos = new Set<TipoProblema>();
  const quitado: string[] = [];
  const aRevisar: string[] = [];
  const quedan: string[] = [];
  for (const o of oraciones(a.limpio)) {
    const deLaOracion = [...new Set(analizar(o, ctx).graves.map((g) => g.tipo))];
    if (deLaOracion.some((t) => QUITAR_SIEMPRE.has(t))) {
      quitado.push(o);
      deLaOracion.filter((t) => QUITAR_SIEMPRE.has(t)).forEach((t) => duros.add(t));
      continue;
    }
    if (deLaOracion.length > 0) {
      aRevisar.push(o);
      deLaOracion.forEach((t) => blandos.add(t));
    }
    quedan.push(o);
  }
  // Lo que solo se ve en el texto entero (no en una oración suelta) también se avisa; si es de lo que se quita siempre y no se pudo separar
  // por oración, falla cerrado como el modo estricto.
  for (const t of tipos) {
    if (!duros.has(t) && !blandos.has(t)) (QUITAR_SIEMPRE.has(t) ? duros : blandos).add(t);
  }
  if (quitado.length === 0 && [...duros].length > 0) {
    const texto = quitarGraves(a.limpio, ctx);
    return { texto: analizar(texto, ctx).graves.some((g) => QUITAR_SIEMPRE.has(g.tipo)) ? "" : texto.trim(), quitado: [a.limpio], duros: [...duros], blandos: [...blandos], aRevisar };
  }
  // Sin nada quitado se devuelve el texto tal cual quedó (con sus saltos de línea); si se quitó algo, se arma con lo que queda.
  const texto = quitado.length === 0 ? a.limpio.trim() : quedan.join(" ").trim();
  return { texto, quitado, duros: [...duros], blandos: [...blandos], aRevisar };
}

/**
 * `ofertas_ok` (un asistente por el MCP): lo mismo que `revisarEscrito`, pero una oración cuyo ÚNICO problema es la oferta se queda y se
 * devuelve en `aRevisar`. Falla cerrado: si en lo que sale queda algo que no es una oferta, no sale nada.
 */
function revisarDejandoOfertas(crudo: string, ctx: ContextoRevision): { texto: string; quitado: string[]; graves: TipoProblema[]; aRevisar: string[] } {
  const a = analizar(crudo, ctx);
  if (a.graves.length === 0 || a.graves.some((g) => g.tipo === "fuga")) return { ...revisarEscrito(crudo, ctx), aRevisar: [] };
  const frases = oraciones(a.limpio).map((o) => {
    const graves = analizar(o, ctx).graves;
    return { o, graves, otros: fueraDeLaOferta(o, graves) };
  });
  const buenas = frases.filter((f) => f.otros.length === 0);
  const quitado = frases.filter((f) => f.otros.length > 0).map((f) => f.o);
  const texto = quitado.length === 0 ? a.limpio.trim() : buenas.map((f) => f.o).join(" ").trim();
  // Lo que solo se ve en el texto entero (cruza oraciones) no se puede separar: no sale nada.
  const dichos = new Set(buenas.flatMap((f) => f.graves.map((g) => `${g.tipo}:${g.detalle}`)));
  const cruzados = texto ? analizar(texto, ctx).graves.filter((g) => !esOferta(g) && !dichos.has(`${g.tipo}:${g.detalle}`)) : [];
  const graves = [...new Set([...frases.flatMap((f) => f.otros), ...cruzados].map((g) => g.tipo))];
  if (cruzados.length > 0) return { texto: "", quitado: [...quitado, texto], graves, aRevisar: [] };
  return { texto, quitado, graves, aRevisar: buenas.filter((f) => f.graves.length > 0).map((f) => f.o) };
}

/** La revisión completa de un texto escrito por una persona o un agente. Pura: sin IA, sin red, sin registro. */
export function revisarTextoEscrito(p: PeticionRevisar, cfg: Config, urlSitio?: string): ResultadoRevisar {
  if (p.modo !== "avisar" || p.autor !== "persona") return revisarSinMapas(p, cfg, urlSitio);
  // Lo que escribió a mano una persona: sus enlaces de Google Maps y Waze se apartan, lo demás se revisa como siempre y se vuelven a poner.
  const ctx = contextoDeRevision(p, cfg, urlSitio);
  const limpio = (legible: string) => !analizar(legible, ctx).graves.some((g) => QUITAR_SIEMPRE.has(g.tipo));
  const mapas = apartarMapas(p.texto, limpio);
  const r = revisarSinMapas({ ...p, texto: mapas.texto }, cfg, urlSitio);
  return { ...r, texto: mapas.restaurar(r.texto), quitado: r.quitado.map(mapas.restaurar), ...(r.aRevisar ? { aRevisar: r.aRevisar.map(mapas.restaurar) } : {}) };
}

function revisarSinMapas(p: PeticionRevisar, cfg: Config, urlSitio?: string): ResultadoRevisar {
  // Algo sin completar: se rechaza todo el texto (no se «limpia»: quien escribe lo completa y lo manda otra vez).
  if (SIN_COMPLETAR.test(p.texto)) {
    const con = oraciones(p.texto).filter((o) => SIN_COMPLETAR.test(o));
    return {
      texto: "",
      quitado: (con.length ? con : [p.texto]).slice(0, MAX_QUITADO).map((o) => o.slice(0, MAX_LETRAS_DE_LO_QUITADO)),
      avisos: ["El mensaje tiene algo sin completar (lo que va entre [ ], { } o << >>): complétalo y vuelve a enviarlo."],
    };
  }
  const ctx = contextoDeRevision(p, cfg, urlSitio);
  const sinTrucos = sinTrucosDeTexto(p.texto);
  const forma = limpiarForma(sinTrucos, undefined, ctx.emojisOk);
  const avisos: string[] = [];
  let r: { texto: string; quitado: string[]; graves: TipoProblema[] };
  let aRevisar: string[] | undefined;
  if (p.modo === "avisar") {
    const v = revisarAvisando(p.texto, ctx);
    r = { texto: v.texto, quitado: v.quitado, graves: v.duros };
    aRevisar = v.aRevisar.slice(0, MAX_QUITADO).map((o) => o.slice(0, MAX_LETRAS_DE_LO_QUITADO));
    for (const tipo of v.duros) avisos.push(`Quité ${QUE_SE_QUITO[tipo]}: eso no sale nunca (protege el dinero y los datos del cliente).`);
    for (const tipo of v.blandos) avisos.push(`Salió como lo escribiste, pero lleva ${QUE_SE_QUITO[tipo]}: confírmalo tú.`);
  } else {
    if (p.ofertasOk && p.autor === "agente") {
      const v = revisarDejandoOfertas(p.texto, ctx);
      r = v;
      aRevisar = v.aRevisar.slice(0, MAX_QUITADO).map((o) => o.slice(0, MAX_LETRAS_DE_LO_QUITADO));
      if (aRevisar.length > 0) avisos.push("Salió como lo escribiste, pero lleva una oferta que Odoo no respalda: confirma que está autorizada.");
    } else r = revisarEscrito(p.texto, ctx);
    for (const tipo of r.graves) avisos.push(`Quité ${QUE_SE_QUITO[tipo]}: confírmalo tú antes de escribirlo.`);
  }
  // Lo que se arregló sin quitar nada: se le dice a quien escribió (si no, el texto que sale no es el que escribió y no sabe por qué).
  if (sinTrucos !== p.texto) avisos.push("Quité caracteres ocultos o parecidos a otras letras: el texto se escribe con letras normales.");
  if (soloEspacios(forma) !== soloEspacios(sinTrucos)) avisos.push(ctx.emojisOk ? "Arreglé la forma: la marca no usa signos dobles ni formato de documento." : "Arreglé la forma: la marca no usa emojis, signos dobles ni formato de documento.");
  if (r.texto && r.graves.length === 0 && soloEspacios(asegurarItbms(forma, ctx.preciosProducto)) !== soloEspacios(forma)) avisos.push("Agregué «+ ITBMS» a un precio que no lo tenía.");
  if (r.texto && corregirVoseo(forma) !== forma) avisos.push("Cambié el voseo por tuteo (quieres, tienes, puedes): la marca tutea como en Panamá.");
  const sinItbms = r.texto ? avisoDePrecioSinItbms(r.texto, p.preciosOk) : null;
  if (sinItbms) avisos.push(sinItbms);
  if (!r.texto) avisos.push("No quedó nada que enviar: escríbelo de nuevo sin eso.");
  const resultado: ResultadoRevisar = { texto: r.texto, quitado: r.quitado.slice(0, MAX_QUITADO).map((o) => o.slice(0, MAX_LETRAS_DE_LO_QUITADO)), avisos: [...new Set(avisos)] };
  if (aRevisar !== undefined) resultado.aRevisar = aRevisar;
  return resultado;
}

const noSePudo = (status: number, error: string) => respuesta({ ok: false, causa: CAUSA_NO_SE_PUDO_REVISAR, error }, status);

/**
 * `POST /odoo/revisar`. Falla cerrado: cualquier cosa que impida revisar (un pedido que no sirve, la configuración de Odoo que no llega, un
 * error de la guardia) contesta `ok: false` y Odoo no envía. La configuración (las palabras que la dueña pidió no usar) es la de siempre: si
 * Odoo no la dio y no hay una copia reciente, rigen las reglas de marca que ya van en el código.
 */
export async function manejarRevisar(req: Request, env: Pick<Env, "URL_SITIO">, d: Pick<DepsRutas, "config">): Promise<Response> {
  if (req.method !== "POST") return noSePudo(405, "método no permitido");
  let cuerpo: unknown;
  try {
    const crudo = await req.text();
    if (crudo.length > MAX_CUERPO) return noSePudo(413, "el pedido es demasiado grande");
    cuerpo = JSON.parse(crudo);
  } catch {
    return noSePudo(400, "el cuerpo debe ser JSON");
  }
  if (!esObjeto(cuerpo)) return noSePudo(400, "el cuerpo debe ser un objeto JSON");
  const peticion = validarRevisar(cuerpo);
  if (typeof peticion === "string") return noSePudo(400, peticion);
  try {
    const r = revisarTextoEscrito(peticion, await d.config(), env.URL_SITIO);
    return respuesta({ ok: true, texto: r.texto, quitado: r.quitado, avisos: r.avisos, ...(r.aRevisar !== undefined ? { a_revisar: r.aRevisar } : {}) });
  } catch (e) {
    // Solo el tipo de error: nunca el texto, ni lo quitado, ni teléfonos.
    console.error("[juan] /odoo/revisar: no se pudo revisar:", e instanceof Error ? e.name : "error");
    return noSePudo(500, "No se pudo revisar el mensaje: no se envía.");
  }
}
