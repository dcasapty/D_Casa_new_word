// Los enlaces de Google Maps y Waze que una PERSONA pone en su mensaje (aprobado el 2026-12-22): «te mando la ubicación de la tienda». La
// guardia de salida (`odoo-panel-revisar.ts`) los deja pasar enteros; a un agente de IA se le siguen quitando.
//
// Los hosts son los MISMOS de `addons/dcasa_ubicacion/motor/enlaces_mapa.py` (`HOSTS_GOOGLE`, `HOSTS_CORTOS`, `HOSTS_WAZE`), por host exacto:
// ni subdominios ni parecidos («maps.google.com.evil.example»). En google.com y goo.gl solo valen las rutas de mapa: `google.com/url?q=…` es
// un redirector abierto y se sigue quitando. Si cambias una lista, cambia la otra (`test/dcasa/enlaces-mapa.test.ts` las compara).

export const HOSTS_GOOGLE: ReadonlySet<string> = new Set(["maps.app.goo.gl", "goo.gl", "maps.google.com", "www.google.com", "google.com", "maps.google.com.pa", "www.google.com.pa", "google.com.pa"]);
export const HOSTS_CORTOS: ReadonlySet<string> = new Set(["maps.app.goo.gl", "goo.gl"]);
export const HOSTS_WAZE: ReadonlySet<string> = new Set(["waze.com", "www.waze.com", "ul.waze.com"]);
const MAX_ENLACE = 2000;
/** Más enlaces de mapa que estos en un solo mensaje no se apartan (se revisan como cualquier enlace). */
const MAX_ENLACES = 20;

const escapar = (t: string) => t.replace(/[.]/g, "\\.");
const HOSTS = [...HOSTS_GOOGLE, ...HOSTS_WAZE].sort((a, b) => b.length - a.length).map(escapar).join("|");
// Google deja el apóstrofo tal cual: «/place/McDonald's/», «8°52'48.7"N».
const LETRA = `(?:[^\\s<>"'«»]|'(?=[\\p{L}\\p{N}%]))`;
/** Lo que puede ser un enlace: con esquema (cualquier host: se mira después) o empezando por uno de los hosts de mapas. */
const CANDIDATO = new RegExp(`https?:\\/\\/${LETRA}+|(?<![\\p{L}\\p{N}@./:_-])(?:${HOSTS})\\/${LETRA}*`, "giu");
const PUNTUACION_FINAL = /[.,;:!?)\]}*]+$/;

/** Lo que en un enlace de mapa es una clave de Google y no algo que se lea: el número interno de un lugar (`cid`), nunca una cuenta ni un teléfono. */
const CID = /^\d{16,20}$/;
const CLAVES_OPACAS: ReadonlySet<string> = new Set(["g_st", "g_ep", "ftid", "query_place_id", "origin_place_id", "destination_place_id", "place"]);
/** Siete cifras o más, juntas o separadas por signos: así se lee un teléfono o una cuenta. */
const SE_LEE_COMO_NUMERO = /\d(?:[^\p{L}\p{N}]*\d){6}/u;
/** Un punto del mapa: «8.88,-79.78», «@8.88,-79.78,17z», «loc:8.88,-79.78», «ll.8.88,-79.78» (Waze). */
const PUNTO = /^(?:@|loc:|ll\.)?-?\d{1,3}(?:\.\d+)?,\s*-?\d{1,3}(?:\.\d+)?(?:,\d{1,6}(?:\.\d+)?[a-z])*$/i;
/** Un punto en grados: «8°52'48.7"N 79°47'03.0"W». */
const PUNTO_EN_GRADOS = /^\d{1,3}°\d{1,2}'\d{1,2}(?:\.\d+)?"[NSEWO]\s*\d{1,3}°\d{1,2}'\d{1,2}(?:\.\d+)?"[NSEWO]$/i;
/** El id de un lugar en Google («0x8fac…:0x12…», «/g/11c5…», «/m/0b1…»). */
const ID_HEXADECIMAL = /^0x([0-9a-f]{1,16}):0x([0-9a-f]{1,16})$/i;
const ID_DE_LUGAR = /^\/(?:g\/1|m\/0)[\da-z_]{2,12}$/;
/** El id de un sitio en Waze (`venue_id`): tres números internos. */
const SITIO_DE_WAZE = /^\d{5,10}\.\d{5,12}\.\d{4,12}$/;
const CELULAR = /^(?:507)?6\d{7}$/;

type Limpio = (legible: string) => boolean;

/** Lo que de verdad dice `t`: se decodifica hasta que ya no cambia («%2536» → «%36» → «6»). Cada vuelta lo acorta: siempre termina. */
function decodificar(t: string): string {
  for (let antes = ""; antes !== t; ) {
    antes = t;
    try {
      t = decodeURIComponent(t);
    } catch {
      // Un «%» suelto no esconde lo demás: se decodifica lo que se pueda.
      t = t.replace(/%([2-7][0-9a-f])/gi, (_, hex: string) => String.fromCharCode(Number.parseInt(hex, 16)));
    }
  }
  return t.replace(/\+/g, " ");
}

/** ¿Es solo una clave (letras y números al azar)? «Yappy-al-6999-8888» también cabe en una clave: se lee y no pasa. */
function esClave(v: string): boolean {
  return /^(?:com\.google\.[\w.]+|[\w:=/ -]*)$/.test(v) && !SE_LEE_COMO_NUMERO.test(v);
}

/** Algo interno de Google o de Waze que nadie lee como un teléfono o una cuenta. */
function esIdInterno(v: string): boolean {
  const hex = ID_HEXADECIMAL.exec(v);
  if (hex) return !hex.slice(1).some((parte) => /^\d{7,14}$/.test(parte));
  if (ID_DE_LUGAR.test(v)) return !/\d{8}/.test(v);
  return PUNTO.test(v) || PUNTO_EN_GRADOS.test(v);
}

/**
 * Lo que se puede leer de los datos de Google («data=!3m1!4b1!…!3d8.88!4d-79.78», «pb=…»): cada parte es un número, una letra y su valor.
 * Las medidas, los puntos y los ids no se leen; un texto (`s`), un número largo o algo que no tenga esa forma, sí.
 */
function legibleDeDatos(datos: string): string[] {
  return datos.split("!").filter(Boolean).flatMap((parte) => {
    const m = /^\d{1,3}([a-z])([^]*)$/i.exec(parte);
    if (!m) return [parte];
    const [, tipo, valor] = m;
    if (esIdInterno(valor)) return [];
    if (/^[df]$/i.test(tipo) && /^-?\d{1,6}(?:\.\d+)?$/.test(valor)) return [];
    if (/^[jv]$/i.test(tipo) && /^1\d{9}(?:\d{3})?$/.test(valor)) return []; // una fecha
    if (/^[a-rt-z]$/i.test(tipo) && /^\d{1,6}$/.test(valor)) return [];
    // Street View: la dirección de la miniatura de Google, con su foto (`panoid`).
    const miniatura = /^https:\/\/[a-z0-9-]+\.googleapis\.com\/v1\/thumbnail\?([^]*)$/i.exec(valor);
    if (miniatura) return [...new URLSearchParams(miniatura[1])].filter(([k, v]) => !(k === "cb_client" && v === "maps_sv.tactile.gps") && !(/^(?:yaw|pitch)$/.test(k) && /^-?\d{1,3}(?:\.\d+)?$/.test(v))).flat();
    return [valor];
  });
}

/** Lo que una persona puede LEER de un enlace largo (el lugar buscado, lo que va en los parámetros), sin las claves internas de Google. */
function legibleDe(u: URL): string[] {
  const partes: string[] = [];
  const leer = (t: string) => {
    if (/^(?:data=)?!/.test(t)) partes.push(...legibleDeDatos(t.replace(/^data=/, "")));
    else if (t && !esIdInterno(t)) partes.push(t);
  };
  u.pathname.split("/").map(decodificar).forEach(leer);
  for (const [clave, crudo] of u.searchParams) {
    const valor = decodificar(crudo);
    if (CLAVES_OPACAS.has(clave) && (esIdInterno(valor) || esClave(valor))) continue;
    if ((clave === "cid" || clave === "ludocid") && CID.test(valor)) continue;
    if (clave === "venue_id" && SITIO_DE_WAZE.test(valor) && !valor.split(".").some((n) => CELULAR.test(n))) continue;
    partes.push(decodificar(clave));
    leer(clave === "venue_id" ? valor.replace(/\./g, " ") : valor);
  }
  partes.push(decodificar(u.hash.slice(1)));
  return partes.filter(Boolean);
}

/** Cada parte por separado, todas seguidas (un número repartido en dos) y con el número despegado de lo que lo rodea («Yappy69998888», «al-6999-8888»). */
function seLeeLimpio(u: URL, limpio: Limpio): boolean {
  const partes = legibleDe(u);
  const seguidas = partes.join(" ");
  return limpio(partes.join("\n")) && limpio(seguidas) && limpio(seguidas.replace(/[_-]+|(?<=\p{L})\.(?=\d)/gu, " ").replace(/\p{L}(?=\d)|\d(?=\p{L})/gu, "$& "));
}

/**
 * ¿Es un enlace de Google Maps o de Waze, sin trucos? (sin usuario ni puerto, sin «\», host exacto y ruta de mapa). `limpio` dice si lo que se
 * puede LEER dentro del enlace (el nombre del lugar, la búsqueda) puede salir: una cuenta o un enlace ajeno escondidos ahí no pasan.
 */
export function esEnlaceDeMapa(enlace: string, limpio: Limpio = () => true): boolean {
  if (enlace.length > MAX_ENLACE || enlace.includes("\\")) return false;
  let u: URL;
  try {
    u = new URL(/^https?:\/\//i.test(enlace) ? enlace : `https://${enlace}`);
  } catch {
    return false;
  }
  if ((u.protocol !== "https:" && u.protocol !== "http:") || u.username || u.password || u.port) return false;
  const host = u.hostname.toLowerCase();
  const camino = u.pathname;
  if (decodificar(camino).includes("..")) return false;
  if (HOSTS_CORTOS.has(host)) {
    // Un enlace corto es solo su clave: `maps.app.goo.gl/AbC123` o `goo.gl/maps/AbC123` (goo.gl a secas acortaba cualquier cosa).
    const clave = (host === "goo.gl" ? /^\/maps\/([\w-]{5,60})\/?$/ : /^\/([\w-]{5,60})\/?$/).exec(camino)?.[1];
    if (!clave || !/[a-z]/i.test(clave) || u.hash) return false;
    return esClave(clave) && [...u.searchParams].every(([k, v]) => (k === "g_st" || k === "g_ep") && esClave(decodificar(v)));
  }
  if (HOSTS_GOOGLE.has(host)) {
    const deMapa = /^\/maps(?:\/|$)/.test(camino) || (host.startsWith("maps.") && camino === "/");
    return deMapa && seLeeLimpio(u, limpio);
  }
  // Waze: solo sus dos rutas de mapa (la segunda puede llevar el idioma: `/es-419/live-map/…`).
  return HOSTS_WAZE.has(host) && /^\/(?:ul|(?:[a-z]{2}(?:-[a-z0-9]{2,4})?\/)?live-map)(?:\/|$)/i.test(camino) && seLeeLimpio(u, limpio);
}

export interface TextoSinMapas {
  /** El texto con cada enlace de mapa cambiado por una palabra neutra (la guardia no lo lee, no lo corrige ni lo parte). */
  texto: string;
  /** Vuelve a poner los enlaces, tal como los escribió la persona. */
  restaurar(t: string): string;
}

/** Aparta los enlaces de Google Maps y Waze de un texto escrito a mano por una persona, para revisar lo demás como siempre. */
export function apartarMapas(texto: string, limpio: (legible: string) => boolean): TextoSinMapas {
  let marca = "enlacedemapa";
  while (texto.toLowerCase().includes(marca)) marca += "x";
  const enlaces: string[] = [];
  const sin = texto.replace(CANDIDATO, (token) => {
    const enlace = token.replace(PUNTUACION_FINAL, "");
    if (enlaces.length >= MAX_ENLACES || !esEnlaceDeMapa(enlace, limpio)) return token;
    enlaces.push(enlace);
    return `${marca}${String.fromCharCode(96 + enlaces.length)}z${token.slice(enlace.length)}`;
  });
  const PUESTA = new RegExp(`${marca}([a-t])z`, "g");
  return { texto: sin, restaurar: (t) => (enlaces.length ? t.replace(PUESTA, (todo, letra: string) => enlaces[letra.charCodeAt(0) - 97] ?? todo) : t) };
}
