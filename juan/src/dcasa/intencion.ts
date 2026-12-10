// Intenciones del cliente que se resuelven SIN esperar al modelo: son reglas del contrato
// (docs/JUAN.md, reglas 1 y 10) y no pueden depender de que la IA obedezca.

import { normalizar, oraciones, sinAcentos } from "./texto";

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

// ── «Ok» después de la despedida ────────────────────────────────────────────
// Conversación 836 (2026-12): a cada «Ok» del cliente Juan volvía a despedirse («quedas con Zaideth»), y el cliente volvía a decir «Ok».
// Un acuse suelto después de la despedida de Juan o de su pase a una persona no se contesta: no hay nada que agregar.

const PALABRAS_DE_ACUSE = new Set([
  "ok", "oka", "okay", "okey", "oki", "okis", "k", "vale", "va", "sale", "listo", "lista", "listos", "perfecto", "perfecta", "dale", "bueno",
  "buena", "bien", "muy", "entendido", "entendida", "entiendo", "claro", "si", "sip", "ya", "genial", "excelente", "super", "chevere",
  "gracias", "muchas", "muchisimas", "mil", "thanks", "thank", "thx", "ty", "you", "igualmente", "igual", "tambien", "a", "ti", "usted", "ustedes",
  "de", "nada", "amen", "bendiciones", "dios", "lo", "le", "te", "los", "bendiga", "saludos", "chao", "chau", "bye", "adios", "hasta", "luego",
  "pronto", "nos", "vemos", "hablamos", "estamos", "hablando", "quedo", "atento", "atenta", "pendiente", "espero", "esperando", "feliz", "buen",
  "buenas", "dia", "tarde", "noche", "ja", "je", "perfect", "great", "cool", "fine", "good", "alright", "pues", "porfa", "por", "favor",
  "cuidese", "cuidate", "y", "e", "o",
]);
const MAX_PALABRAS_DE_ACUSE = 6;
const STICKER = /^\(el cliente mandó un sticker\)$/i;
const SOLO_SIGNOS_Y_EMOJIS = /^[\p{Extended_Pictographic}\u{1F3FB}-\u{1F3FF}\u{FE0F}\u{200D}\s.!¡,]+$/u;

/** «okkk» → «ok», «graciasss» → «gracias», «jajaja» → «ja»: así se reconoce la palabra. */
const sinRepetir = (p: string) => p.replace(/([a-zñ])\1+/g, "$1").replace(/^((?:ja|je))+$/, "$1");

/** ¿El mensaje es solo un «ok», un «gracias», un «listo», un emoji o un sticker? Una pregunta nunca lo es. */
export function esAcuseSuelto(texto: string): boolean {
  const t = texto.trim();
  if (!t || t.includes("?") || t.includes("¿")) return false;
  if (STICKER.test(t)) return true;
  if (SOLO_SIGNOS_Y_EMOJIS.test(t)) return /\p{Extended_Pictographic}/u.test(t);
  const palabras = normalizar(t).split(" ").filter(Boolean);
  return palabras.length > 0 && palabras.length <= MAX_PALABRAS_DE_ACUSE && palabras.every((p) => PALABRAS_DE_ACUSE.has(p) || PALABRAS_DE_ACUSE.has(sinRepetir(p)));
}

/** Una oferta o una pregunta: el cliente puede contestarla con un «ok» o un «sí», y eso SÍ se contesta. */
const PIDE_RESPUESTA =
  /\?|\bsi (?:quieres|prefieres|gustas|deseas|te parece|necesitas)\b|\bquieres que\b|\bte gustaria\b|\bprefieres\b|\bpuedo\b|\bavisame\b|\bdime\b|\bcuentame\b|\bconfirmame\b|\bescribeme\b|\bif you (?:want|like|prefer)\b|\bwould you like\b|\blet me know\b/;
/** La despedida de Juan o su pase a una persona («ya avisé a una vendedora», «te escribe en cuanto pueda», «que tengas buen día»). */
const CIERRA = new RegExp(
  [
    "\\bquedas? con\\b",
    "\\bte (?:escribe|escribira|va a escribir|escriben|escribiran|van a escribir|atiende|atendera|va a atender|atienden|contacta|contactara|contactan)\\b",
    "\\bte paso con\\b",
    "\\b(?:le|les) pase tu\\b",
    "\\bya (?:le |les )?avise\\b",
    "\\bdeje tu consulta\\b",
    "\\bque tengas? (?:un |una )?(?:buen|buena|bonito|bonita|lindo|linda|feliz|excelente)",
    "\\bfeliz (?:dia|tarde|noche|fin de semana)\\b",
    "\\bbuen fin de semana\\b",
    "\\bhasta (?:pronto|luego|manana|la proxima)\\b",
    "\\bnos vemos\\b",
    "\\ba la orden\\b",
    "\\bcon (?:mucho )?gusto\\b",
    "\\bgracias a ti\\b",
    "\\bgracias por (?:escribir|escribirnos|tu tiempo|confiar|preferirnos|tu compra)\\b",
    "\\baqui (?:estoy|estamos)\\b",
    "\\bquedo (?:atento|pendiente)\\b",
    "\\bcuando gustes\\b",
    "\\bun abrazo\\b",
    "\\bbendiciones\\b",
    "\\b(?:have a (?:great|nice|good) (?:day|evening|night)|you(?:'re| are) welcome|anytime|take care)\\b",
  ].join("|"),
);

/**
 * ¿Lo último que dijo Juan cerraba la conversación (se despidió o la pasó a una persona), sin preguntar ni ofrecer nada? Cuenta la última
 * oración: «Con gusto. La queen está disponible.» no es una despedida; «La queen está disponible. Con gusto te ayudo.» sí.
 */
export function esCierreDeJuan(texto: string): boolean {
  const t = sinAcentos(texto);
  return !PIDE_RESPUESTA.test(t) && CIERRA.test(oraciones(t).at(-1) ?? "");
}

/**
 * ¿Dice que NO está en la ubicación que teníamos guardada? «me mudé», «ya no vivo ahí», «no estoy allá», «envíenlo a mi ubicación actual»,
 * «hasta donde estoy». En la otra tienda (2026-12-02), con eso Juan cotizó (y pasó a una vendedora) con la dirección de una compra de
 * antes. Entonces nunca se usa la guardada: se le pregunta su barriada de ahora (`motor/herramientas.ts`, `sinLaUbicacionDeAntes`).
 */
export function diceQueNoEstaAhi(texto: string): boolean {
  const t = normalizar(texto);
  if (!t) return false;
  // Decir que se mudó gana a «la misma»: «me mudé, pero en la misma barriada» (segunda revisión, 2026-12-10).
  if (SE_MUDO.some((r) => r.test(t))) return true;
  if (SIGUE_AHI.test(t)) return false;
  return [
    /\b(vivo|vivimos|estoy viviendo|estamos viviendo) en otr[oa] (lado|sitio|lugar|parte|casa)\b/,
    // «ahora estoy en el trabajo, pero mándalo a mi casa» no es mudarse: «ahora estoy en…» solo no basta.
    /\bahora (vivo|vivimos|estoy viviendo|estamos viviendo) en\b/,
    /\b(vivo|vivimos) ahora en\b/,
    /\beso era antes\b/,
    /\b(ubicacion|direccion) (actual|de ahora|nueva)\b/,
    // «no tengo otra dirección», «no hay nueva dirección»: es la misma.
    /(?<!\bno (tengo|hay|es) )\b(nueva|otra) (ubicacion|direccion)\b/,
    /\b(hasta|a|para) donde estoy\b/,
    /\bdonde estoy (ahora|ahorita|en este momento)\b/,
    /\b(i m not there|current location)\b/,
  ].some((r) => r.test(t));
}

/** Dice que se mudó o que ya no vive ahí, con todas las letras. */
const SE_MUDO = [
  /\b(me|nos) (mude|mudamos|cambie de casa|cambiamos de casa)\b/,
  /\b(me|nos) (fui|fuimos) a vivir\b/,
  // «ahorita no estoy ahí, pero mi mamá lo recibe» no es mudarse: con «estoy», solo «ya no estoy ahí».
  /\b(ya )?no (vivo|vivimos) (ahi|alli|alla|ahi mismo|en esa (casa|direccion)|en la misma)\b/,
  /\bya no (estoy|estamos) (ahi|alli|alla|ahi mismo|en esa (casa|direccion)|en la misma)\b/,
  /\bya no es (ahi|alli|alla|esa|la misma)\b/,
  /\bmoved\b/,
];

/** «es la misma», «a la misma», «la misma casa de la otra vez» (sin un «no» delante): sigue en la ubicación de antes. */
const SIGUE_AHI = /(?<!\bno )\b(es|sigue siendo|a|en) la misma\b|(?<!\bno es )\bla misma (casa|direccion|ubicacion)\b/;
