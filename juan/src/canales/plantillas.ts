// Plantillas de la API oficial de WhatsApp (piloto del 2026-12-11, docs/JUAN_CANALES.md → «Plantillas»).
//
// Fuera de la ventana de 24 horas Meta solo deja escribir con una PLANTILLA que ellos aprobaron, y la cobra. Aquí viven las cuentas
// puras (sin red, sin reloj): validar lo que Odoo manda, armar el cuerpo que pide la Graph API y decidir si un rechazo de Meta es de los
// que reintentar no arregla. Quien manda de verdad es `whatsappCloud.ts` (`enviarPlantilla`, con el `fetch` inyectable: las pruebas
// nunca le hablan a Meta).
//
// El TEXTO de la plantilla no viaja: lo tiene Meta. Viajan su nombre, su idioma y lo que llena {{1}}, {{2}}… en orden. El precio de una
// oferta va en la respuesta de Juan cuando el cliente contesta, nunca en la plantilla (decisión de la dueña, 2026-12-11).

import { cortarSinPartirEmoji, EnvioRechazadoError, type PlantillaSaliente } from "./tipos";

/** El nombre de una plantilla en Meta: minúsculas, números y guion bajo. */
export const RE_NOMBRE_PLANTILLA = /^[a-z0-9_]{1,512}$/;
/** El idioma de Meta: `es`, `es_PA`, `en_US`… */
export const RE_IDIOMA_PLANTILLA = /^[a-z]{2,3}(_[A-Z]{2})?$/;
/** Más variables que esto no se manda (las de D'CASA son 2 o 3): un tope técnico para que un pedido raro no llegue a Meta. */
export const MAX_VARIABLES_PLANTILLA = 10;
/** Cada variable, a lo más esto: lo que llena un hueco es un nombre o un producto, no un párrafo (Meta limita el cuerpo entero a 1024). */
export const MAX_LARGO_VARIABLE = 200;

/**
 * Lo que Meta rechaza al ver un parámetro: saltos de línea, tabuladores y más de cuatro espacios seguidos. Se arreglan en lugar de
 * rechazar: el nombre de un producto con un salto no debe impedir el mensaje.
 */
export function limpiarVariable(v: unknown): string {
  if (typeof v !== "string") return "";
  return cortarSinPartirEmoji(v.replace(/[\r\n\t\v\f]+/g, " ").replace(/ {2,}/g, " ").trim(), MAX_LARGO_VARIABLE).trim();
}

/** Valida y deja limpia una plantilla pedida por Odoo. Lanza `EnvioRechazadoError` (nada salió, reintentar no lo arregla). */
export function validarPlantilla(p: PlantillaSaliente): PlantillaSaliente {
  if (typeof p.para !== "string" || !p.para.trim()) throw new EnvioRechazadoError("plantilla: falta el destinatario");
  if (typeof p.nombre !== "string" || !RE_NOMBRE_PLANTILLA.test(p.nombre)) {
    throw new EnvioRechazadoError("plantilla: el nombre en Meta solo lleva minúsculas, números y guion bajo");
  }
  if (typeof p.idioma !== "string" || !RE_IDIOMA_PLANTILLA.test(p.idioma)) {
    throw new EnvioRechazadoError("plantilla: el idioma no es un código de Meta (por ejemplo «es»)");
  }
  if (!Array.isArray(p.variables) || p.variables.length > MAX_VARIABLES_PLANTILLA) {
    throw new EnvioRechazadoError(`plantilla: las variables son una lista de hasta ${MAX_VARIABLES_PLANTILLA}`);
  }
  const variables = p.variables.map(limpiarVariable);
  // Meta rechaza un parámetro vacío: mejor decirlo aquí, con las palabras de la tienda, que gastar una llamada.
  const vacia = variables.findIndex((v) => !v);
  if (vacia >= 0) throw new EnvioRechazadoError(`plantilla: la variable ${vacia + 1} viene vacía`);
  return { para: p.para.trim(), nombre: p.nombre, idioma: p.idioma, variables };
}

/** El cuerpo que pide la Graph API (`POST /<número>/messages`): un mensaje `template` con los parámetros del cuerpo, en orden. */
export function cuerpoDePlantilla(p: PlantillaSaliente): Record<string, unknown> {
  return {
    to: p.para,
    type: "template",
    template: {
      name: p.nombre,
      language: { code: p.idioma },
      ...(p.variables.length ? { components: [{ type: "body", parameters: p.variables.map((text) => ({ type: "text", text })) }] } : {}),
    },
  };
}

/**
 * Los códigos con los que Meta dice «esto no sale y reintentar no lo cambia»: los de plantillas (132xxx: no existe, no está aprobada,
 * está pausada o desactivada, las variables no cuadran) y los de pedido mal hecho o destinatario que no puede recibirlo. Los de CUENTA
 * (pago, bloqueo, spam) y el 131070 (otra app controla el chat) NO están: pasan (o se arreglan) con el tiempo y Odoo los reintenta.
 * Lista tomada de las tablas de códigos de error de la Cloud API; si Meta agrega uno, cae en «reintentable» (el caso seguro).
 */
const CODIGOS_PERMANENTES = new Set([100, 131008, 131009, 131026, 131049]);

export function rechazoPermanente(estado: number, codigo: number | undefined): boolean {
  if (estado < 400 || estado >= 500 || codigo === undefined) return false;
  return (codigo >= 132000 && codigo < 133000) || CODIGOS_PERMANENTES.has(codigo);
}

/**
 * Cómo se muestra lo que se mandó en la conversación de Juan (su historia) y en Odoo: el texto de referencia con las variables
 * puestas. El texto lo arma Odoo (que es quien lo guarda); aquí solo se limpia y se acota por si llega algo raro.
 */
export function textoVisible(texto: unknown): string {
  return typeof texto === "string" ? cortarSinPartirEmoji(texto.replace(/\s+/g, " ").trim(), 1024) : "";
}
