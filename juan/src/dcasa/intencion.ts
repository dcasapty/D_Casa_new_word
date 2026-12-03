// Intenciones del cliente que se resuelven SIN esperar al modelo: son reglas del contrato
// (docs/JUAN.md, reglas 1 y 10) y no pueden depender de que la IA obedezca.

import { normalizar, sinAcentos } from "./texto";

const QUIEN = "(?:persona|vendedora|vendedor|humano|humana|asesor|asesora|agente|ejecutiva|ejecutivo|representante|alguien)";
const ARTICULO = "(?:una |un |la |el )?";
const COLA = "(?: real| de verdad| humana| humano| de carne y hueso)?(?: por favor| porfa| porfavor| ya| ahora| gracias)?";

/** El mensaje ENTERO es la petición: «persona», «quiero una vendedora», «hablar con un humano por favor». */
const SOLO_PETICION = new RegExp(
  `^(?:hola |buenas |buenos dias |buenas tardes |buenas noches )?(?:quiero |quisiera |necesito |puedo |podria |me pueden |me puedes |me podrian |me pasas |me pasan |me pasarias |me comunicas |me comunican |me conectas |me conectan |conectame |conectenme |pasame |pasenme |comunicame |comuniquenme |hablar |atencion |atiendame |de |mejor |prefiero )*(?:con |a )?${ARTICULO}${QUIEN}${COLA}$`,
);

/** La petición va dentro de una frase más larga, pero con un verbo que la hace inequívoca. */
const DENTRO_DE_FRASE = [
  new RegExp(`\\b(?:hablar|conversar|comunicarme|comunicar|pasarme|pasame|pasen|contactarme|contactar|escribir|escribirme)(?: directamente)? (?:con|a) ${ARTICULO}${QUIEN}(?: real| de verdad| humana?)?\\b`),
  new RegExp(`\\bque me (?:atienda|atiendan|responda|respondan|llame|llamen|escriba|escriban) ${ARTICULO}${QUIEN}\\b`),
  new RegExp(`\\b(?:quiero|necesito|prefiero|quisiera|requiero) (?:que me atienda )?${ARTICULO}(?:persona|vendedora|vendedor|humano|humana|asesor|asesora)\\b`),
  new RegExp(`\\b(?:no quiero|no me gusta|no quiero hablar con) (?:un |el )?(?:bot|robot|asistente automatico|asistente virtual|maquina)\\b`),
  new RegExp(`\\bpersona (?:de verdad|real)\\b`),
  new RegExp(`\\bcon alguien (?:real|de verdad)\\b`),
  new RegExp(`\\bun humano\\b`),
];

/** Lo mismo en inglés: Juan atiende en inglés a quien le escribe en inglés (decisión de la dueña, 2026-10-16). */
const QUIEN_EN = "(?:human|person|real person|agent|representative|salesperson|someone|somebody|a real human)";
const EN_INGLES = [
  new RegExp(`^(?:hi |hello |hey )?(?:i want |i need |can i talk to |can i speak to |let me talk to )?(?:a |an )?(?:human|person|real person|agent|representative|salesperson)(?: please| pls)?$`),
  new RegExp(`\\b(?:talk|speak|chat) (?:to|with) (?:a |an )?${QUIEN_EN}\\b`),
  new RegExp(`\\b(?:i want|i need|i d like|i would like|can i get|get me) (?:a |an )?(?:human|real person|agent|representative|salesperson)\\b`),
];

/** «persona», «vendedora» o «humano» pasan SIEMPRE a una vendedora (regla 1). */
export function pideUnaPersona(texto: string): boolean {
  const t = normalizar(texto);
  if (!t || t.length > 140) return false;
  if (SOLO_PETICION.test(t)) return true;
  return DENTRO_DE_FRASE.some((r) => r.test(t)) || EN_INGLES.some((r) => r.test(t));
}

// «BAJA» o «STOP» como PRIMERA palabra de un mensaje corto: lo que el WhatsApp de seguimiento le dice que responda para
// no recibir más (docs/SEGUIMIENTO_QR.md). La gente no la escribe sola: «BAJA por favor», «Baja, gracias», «BAJA 🙏»,
// «"BAJA"». Después de la palabra solo valen cortesías o «no me interesa»: «baja el precio» o «baja mañana mi esposo» no
// son pedir la baja. La MISMA regla que Odoo (addons/dcasa_conversaciones/models/horario.py, `solo_dice_baja`), que es
// quien marca «No contactar» (auditoría de Sofía, 2026-12-03).
const PALABRAS_DE_BAJA = new Set(["baja", "stop"]);
const CORTESIAS_DE_BAJA = new Set([
  "por", "favor", "porfa", "porfavor", "porfis", "plis", "pls", "please", "gracias", "muchas", "mil", "ya", "ok", "okay", "okey",
  "no", "me", "interesa", "quiero", "mas", "mensajes", "saludos", "bendiciones",
]);
const MAX_PALABRAS_DE_BAJA = 6;
// «Dame de baja», «quiero darme de baja», «que me den de baja», «den de baja mi número». Se exige «me» o «mi número»:
// «dar de baja el pedido» es anular un pedido, y «quiero la baja» puede ser la cama baja y no la alta.
const DARSE_DE_BAJA =
  /\b(?:da|de|den|dar|pon|ponga|pongan|poner)(?:me|nos)\s+de\s+baja\b|\bme\s+(?:das?|dan|den|de|doy|pones?|ponen|pongan?|(?:pueden?|puedes|podrian?|quiero|quisiera|voy\s+a)\s+(?:dar|poner))\s+de\s+baja\b|\bde\s+baja\s+(?:a\s+)?(?:mi|este|el)\s+(?:numero|celular|telefono|whatsapp|contacto)\b/;

/** ¿El mensaje es «BAJA» (o «STOP») y, como mucho, unas cortesías? Los signos, las comillas y los emojis no cuentan. */
export function soloDiceBaja(texto: string): boolean {
  const dichas = sinAcentos(texto).match(/[a-z0-9ñ]+/g) ?? [];
  const [primera, ...demas] = dichas;
  return primera !== undefined && PALABRAS_DE_BAJA.has(primera) && dichas.length <= MAX_PALABRAS_DE_BAJA && demas.every((p) => CORTESIAS_DE_BAJA.has(p));
}

/**
 * ¿Pidió que no le escriban más / dijo que ya no le interesa? Una sola vez basta: no se le
 * vuelve a escribir (regla 10). Conservador a propósito: un seguimiento de menos no molesta.
 */
export function noQuiereSeguimiento(texto: string): boolean {
  const t = sinAcentos(texto);
  if (soloDiceBaja(texto) || DARSE_DE_BAJA.test(t)) return true;
  return /\b(no (me )?interes|ya no (me )?interes|no estoy interesad|sin interes|no,? gracias|no me (escriba|escriban|escribas|contacte|contacten|contactes|moleste|molesten|molestes|llame|llamen)|dej(e|en|a) de (escribir|mandar|molestar)|no (me )?(vuelva|vuelvan|vuelvas) a (escribir|contactar)|no quiero (nada|mas|recibir)|ya (lo |la |los |las )?compre en otr[oa] (lado|parte|sitio|lugar|tienda)|ya (lo )?consegui|ya no (lo |los |las )?necesito|no necesito nada|borr(e|en|a) mi numero|no me escribas)/.test(t);
}

/** Molestia o reclamo: sube al modelo inteligente. */
export function hayFrustracion(texto: string): boolean {
  const t = sinAcentos(texto);
  return /\b(no sirve|no funciona|horrible|pesim[oa]|mal servicio|molest[oa]|queja|reclamo|estafa|harto|harta|inaceptable|decepcion|me enganaron|es la (segunda|tercera|cuarta) vez|nadie me (contesta|responde)|no me (contestan|responden)|ya les escribi|garantia|devolucion|devolver|defectuos[oa]|danado|dañado|roto|llego mal|llego danado)\b/.test(t);
}
