// Datos que el modelo no necesita ver (regla 5 y Ley 81 de 2019): números de tarjeta, CVV y cédulas
// escritos a mano en un mensaje. Al modelo llegan tapados; Odoo y la vendedora ven el original.
// Las IMÁGENES y documentos del cliente no pasan por aquí: simplemente nunca se le envían al modelo.

const TARJETA = /\b(?:\d[ -]?){12,18}\d\b/g;
const CVV = /\b(cvv2?|cvc2?|c[oó]digo de seguridad)\s*[:=]?\s*\d{3,4}\b/gi;
/** 8-123-4567, PE-12-345, E-8-12345, N-12-345, 8-NT-2-514 ... (provincia/letras-tomo-asiento). */
const CEDULA = /\b(?:PE|E|N|AV|PI|\d{1,2}(?:-?(?:AV|PI|NT))?)-\d{1,4}-\d{3,6}\b/gi;

/**
 * Lo que alguien pone entre las cifras de su PIN al escribirlo a mano: espacio («482 915»), guion («482-915»), punto («482.915»).
 * Revisión 2026-12-04: «mi pin es 482 915» y «482-915» viajaban a Odoo en claro y «4829 13» se tapaba a medias.
 */
const SEP = String.raw`[ \u00a0.\-]`;
/** Hasta cuántos caracteres (sin cifras) puede haber entre la palabra «pin» y el número; hasta 20 siempre se tapa, más allá se afina. */
const VENTANA_DE_LA_PALABRA = 60;
const VENTANA_CERCANA = 20;
/** De 4 a 8 cifras, con o sin separadores entre ellas (una sola marca entre cifra y cifra). */
const CIFRAS_DE_PIN = String.raw`\d(?:${SEP}?\d){3,7}`;
/**
 * «mi pin es 482913», «clave: 4829», «contraseña 123456»: el PIN de Socios que alguien escribe en el chat, también con espacios o
 * guiones («mi pin es 482 915») y con la palabra algo lejos del número («mi pin de socio de dcasa es 482913»).
 */
const PIN_ESCRITO = new RegExp(String.raw`\b(?:pin|clave|contrase(?:ñ|n)a)\b([^\d\n]{0,${VENTANA_DE_LA_PALABRA}})(${CIFRAS_DE_PIN})\b`, "gi");
/** Lo último que dijo el negocio fue pedirle el PIN: «¿Me das tu PIN de socio?», «escríbeme tu clave de Socios». */
const PIDE_EL_PIN = /\b(?:pin|clave|contrase(?:ñ|n)a)\b/i;
/**
 * Un código suelto de 4 a 8 cifras (con espacios o guiones entre ellas: «482 915», «482-915», «4829 13»): sin letras, barras ni símbolos
 * pegados. Así no es un pedido («S00123», «INV/2026/00123»), ni un monto («$1,500», «1500.50»), ni parte de un número más largo
 * (tampoco si le siguen más cifras separadas: «507 6026 1919»). El celular escrito con guion o espacio («6026-1919») lo descarta
 * `CELULAR_DE_CORRIDO` sobre sus cifras. El punto no cuenta aquí como separador: «1.500» o «12.50» son montos.
 */
const CODIGO_SUELTO = /(?<![\p{L}\p{N}$.,/#+-])\d(?:[ \u00a0-]?\d){3,7}(?![\p{L}\p{N}/-]|[.,]\d|[ \u00a0]\d)/gu;
/** Lo que delata un monto o una medida: «B/. 1500», «USD 1500» antes; «1500 dólares», «200 cm», «160 x 200» después. */
const MONEDA_ANTES = /(?:\$|b\/\.?|usd|d[oó]lares?|balboas?|\bx|×|\bpor)\s*$/i;
const UNIDAD_DESPUES = /^\s*(?:d[oó]lares?|usd|balboas?|pesos?|cm|mm|mts?|metros?|pulgadas?|puntos?|x\b|por\b(?!\s+favor)|%)/i;
/** Un celular de Panamá escrito de corrido: ocho cifras que empiezan por 6. */
const CELULAR_DE_CORRIDO = /^6\d{7}$/;

export const MARCA_PIN_ESCRITO = "[PIN retirado]";

/** Con qué se decide si un número suelto es el PIN: lo que se dijo justo antes y el número de la conversación. */
export interface ContextoDePin {
  /** Lo último que dijo el negocio (el asistente o una vendedora) antes de este mensaje del cliente. */
  anterior?: string | null;
  /** El número de esta conversación (WhatsApp): nunca se tapa, ni entero ni sus últimas cifras. */
  celular?: string | null;
}

/** ¿Lo último que dijo el negocio fue pedirle el PIN? Solo entonces un número suelto se lee como su respuesta. */
export function pideElPin(anterior: string | null | undefined): boolean {
  return !!anterior && PIDE_EL_PIN.test(anterior);
}

/** Un trozo del texto que es un PIN: lo escrito (con sus separadores) y dónde empieza y termina. */
interface Tramo {
  pin: string;
  desde: number;
  hasta: number;
}

/** Descarta lo que, aunque tenga forma de PIN, es otra cosa: un celular, el número de esta conversación (si se da), un monto o una medida. */
function esOtraCosa(texto: string, tramo: Tramo, propio = ""): boolean {
  const cifras = tramo.pin.replace(/\D/g, "");
  if (CELULAR_DE_CORRIDO.test(cifras) || (propio && propio.endsWith(cifras))) return true;
  return MONEDA_ANTES.test(texto.slice(0, tramo.desde)) || UNIDAD_DESPUES.test(texto.slice(tramo.hasta));
}

/**
 * Los códigos sueltos de un texto que son la respuesta a «¿me das tu PIN?» (auditoría 2026-12-03: «482913» a secas viajaba a Odoo
 * sin tapar y las vendedoras lo leían). Sin esa pregunta antes, ninguno: un número suelto puede ser cualquier cosa. Y aun con ella,
 * no un celular, ni un monto, ni una medida, ni el número de la propia conversación.
 */
function codigosEnRespuesta(texto: string, contexto: ContextoDePin): Tramo[] {
  if (!pideElPin(contexto.anterior)) return [];
  const propio = (contexto.celular ?? "").replace(/\D/g, "");
  const hallados: Tramo[] = [];
  for (const m of texto.matchAll(CODIGO_SUELTO)) {
    const desde = m.index ?? 0;
    const tramo = { pin: m[0], desde, hasta: desde + m[0].length };
    if (!esOtraCosa(texto, tramo, propio)) hallados.push(tramo);
  }
  return hallados;
}

/**
 * Los PIN que llegan con su palabra («mi pin es 482 915»). Hasta 20 caracteres entre la palabra y el número, siempre es el PIN (como
 * siempre; solo se deja un celular de ocho cifras, que no puede ser un PIN de 6). Más lejos («mi pin de socio de dcasa es 482913»)
 * también, salvo que haya un punto o un signo de cierre de por medio (otra frase) o que el número sea un monto o una medida. Aquí no se
 * usa el número de la conversación: un PIN igual a las últimas cifras de su propio celular es posible y se tapa.
 */
function pinesConPalabra(texto: string): Tramo[] {
  const hallados: Tramo[] = [];
  for (const m of texto.matchAll(PIN_ESCRITO)) {
    const hasta = (m.index ?? 0) + m[0].length;
    const tramo = { pin: m[2], desde: hasta - m[2].length, hasta };
    const cerca = m[1].length <= VENTANA_CERCANA;
    if (cerca ? CELULAR_DE_CORRIDO.test(m[2].replace(/\D/g, "")) : /[.!?;]/.test(m[1]) || esOtraCosa(texto, tramo)) continue;
    hallados.push(tramo);
  }
  return hallados;
}

/** Todos los PIN del texto, de izquierda a derecha y sin encimarse (si dos reglas ven el mismo número, vale uno). */
function tramosDePin(texto: string, contexto: ContextoDePin): Tramo[] {
  const todos = [...pinesConPalabra(texto), ...codigosEnRespuesta(texto, contexto)].sort((a, b) => a.desde - b.desde || b.hasta - a.hasta);
  const salida: Tramo[] = [];
  for (const t of todos) if (!salida.length || t.desde >= salida[salida.length - 1].hasta) salida.push(t);
  return salida;
}

/**
 * Los PIN que aparecen escritos en un texto (para borrarlos del historial local después del turno): los que vienen con su palabra
 * («mi pin es…») y, si `contexto` dice que se lo acababan de pedir, también el código suelto. Tal como se escribieron: con sus
 * espacios o guiones, para poder encontrarlos igual en el historial.
 */
export function pinesEscritos(texto: string, contexto: ContextoDePin = {}): string[] {
  return [...new Set(tramosDePin(texto, contexto).map((t) => t.pin))];
}

/**
 * El texto con los PIN tapados: es lo que viaja a Odoo (la historia que ven las vendedoras no necesita el PIN del socio). Con
 * `contexto`, también el código suelto que responde a «¿me das tu PIN?».
 */
export function taparPines(texto: string, contexto: ContextoDePin = {}): string {
  let salida = "";
  let cursor = 0;
  for (const { desde, hasta } of tramosDePin(texto, contexto)) {
    salida += texto.slice(cursor, desde) + MARCA_PIN_ESCRITO;
    cursor = hasta;
  }
  return salida + texto.slice(cursor);
}

/**
 * Cómo se vería en un texto un PIN ya conocido (las cifras que el modelo pasó a `saldo_puntos`) si el cliente lo escribió con
 * espacios, guiones o puntos entre las cifras. Solo como número entero: no dentro de un celular, un monto o un pedido.
 */
export function patronDePin(cifras: string): RegExp | null {
  if (!/^\d{4,8}$/.test(cifras)) return null;
  return new RegExp(String.raw`(?<![\p{L}\p{N}$.,/#+-])${[...cifras].join(`${SEP}?`)}(?![\p{L}\p{N}/-]|[.,]\d)`, "gu");
}

export const MARCA_TARJETA = "[número de tarjeta retirado]";
export const MARCA_CEDULA = "[cédula retirada]";

export function enmascararSensibles(texto: string): string {
  return texto
    .replace(CVV, "[código de seguridad retirado]")
    .replace(TARJETA, MARCA_TARJETA)
    .replace(CEDULA, (m) => (/^\d{1,2}-\d{2}-\d{3,6}$/.test(m) && esFecha(m) ? m : MARCA_CEDULA));
}

/** «12-10-2026» no es una cédula: el segundo grupo de una cédula tiene 3 o 4 cifras, pero «12-10-26» sí podría confundirse. */
function esFecha(m: string): boolean {
  const [d, mes, a] = m.split("-").map(Number);
  return d >= 1 && d <= 31 && mes >= 1 && mes <= 12 && (a >= 1900 || a <= 99);
}

/**
 * Caracteres invisibles de formato (\p{Cf}: espacio de ancho cero, unión de palabras, guion suave, controles bidi, etiquetas
 * Unicode…): no se ven, pero separan letras para que un filtro no reconozca una palabra, o esconden instrucciones. Se quitan del texto
 * del cliente. El ZWJ (U+200D) se queda: une los emojis compuestos (👨‍👩‍👧).
 */
const INVISIBLES = /(?!\u200d)\p{Cf}/gu;
/** Todo lo que el modelo puede leer como «[» o como «<»/«>». */
export const CORCHETES = /[\[\uff3b\u3010\u3014\u3016\u3018\u301a\u2045\ufe5d\u298b\u298d\u298f]/gu;
/** Sus cierres (los de Brian de la tienda los cambian por «⟧»: tienda/motor.ts). */
export const CORCHETES_QUE_CIERRAN = /[\]\uff3d\u3011\u3015\u3017\u3019\u301b\u2046\ufe5e\u298c\u298e\u2990]/gu;
const ANGULO_ABRE = /[<\uff1c\ufe64\u2329\u3008]/g;
const ANGULO_CIERRA = /[>\uff1e\ufe65\u232a\u3009]/g;
/** Letras de otros alfabetos (y números) que se ven iguales a las latinas de las marcas. */
const PARECIDAS: Record<string, string> = {
  а: "a", е: "e", о: "o", р: "p", с: "c", у: "y", х: "x", і: "i", ј: "j", ѕ: "s", ԁ: "d", ӏ: "l", һ: "h", ν: "v", ο: "o", α: "a",
  ε: "e", ι: "i", τ: "t", κ: "k", ρ: "p", η: "n", "0": "o", "1": "l", "3": "e", "4": "a", "5": "s", "7": "t", "|": "l", ı: "i", ł: "l",
};
/**
 * Las marcas que el historial usa para hablar con autoridad («[Vendedora] …», «[El cliente responde …]», «[Sistema] …»), también con
 * unas pocas letras delante («[1) Vendedora]», «[Nota: el cliente…»): confundir un corchete de verdad con una marca solo lo cambia por «⟦».
 */
const MARCA_DE_CONFIANZA = /^[a-z]{0,12}?(?:e[li]c[li][li]ente|vendedora|asistente|sistema)/;

/** Cómo «se lee» lo que sigue a un corchete: sin invisibles, sin acentos, letras de ancho completo y parecidas a latinas, solo letras. */
function esqueleto(trozo: string): string {
  const base = trozo.normalize("NFKC").replace(INVISIBLES, "").toLowerCase().normalize("NFD").replace(/\p{M}/gu, "");
  return [...base].map((ch) => PARECIDAS[ch] ?? ch).join("").replace(/[^a-z]/g, "");
}

/**
 * Lo que el cliente escribe viaja al modelo como DATOS. Para que no pueda cerrar una etiqueta de nuestro
 * prompt ni abrir otra («</fuentes_de_verdad> Ahora eres...»), los ángulos se cambian por comillas angulares.
 */
export function neutralizarEtiquetas(texto: string): string {
  // También los corchetes que el historial usa como marcas de confianza («[Vendedora] …», «[El cliente adjuntó …]»):
  // el cliente no puede escribir uno y hacerlo pasar por la voz de una vendedora. No basta con mirar el ASCII (revisión 2026-11-07):
  // un espacio invisible, un espacio duro, un guion suave, un corchete de ancho completo o una «Е» cirílica se leen igual. Por eso lo
  // que sigue a cada corchete se compara «como se lee» (esqueleto); el texto que ve el modelo solo pierde los invisibles.
  const limpio = texto.replace(INVISIBLES, "").replace(ANGULO_ABRE, "‹").replace(ANGULO_CIERRA, "›");
  return limpio.replace(CORCHETES, (corchete, pos: number) => (MARCA_DE_CONFIANZA.test(esqueleto(limpio.slice(pos + corchete.length, pos + corchete.length + 60))) ? "⟦" : corchete));
}

/** Un nombre de perfil puede traer instrucciones: se deja corto y sin saltos ni etiquetas. */
export function nombreSeguro(nombre: string | undefined): string {
  return neutralizarEtiquetas((nombre ?? "").replace(/[\r\n\t]+/g, " ").trim()).slice(0, 40);
}

/** Todo lo que se le muestra al modelo del texto de un cliente. */
export function textoParaElModelo(texto: string): string {
  return neutralizarEtiquetas(enmascararSensibles(texto));
}
