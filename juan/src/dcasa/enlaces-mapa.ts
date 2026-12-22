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
/** Lo que puede ser un enlace: con esquema (cualquier host: se mira después) o empezando por uno de los hosts de mapas. */
const CANDIDATO = new RegExp(`https?:\\/\\/[^\\s<>"'«»]+|(?<![\\p{L}\\p{N}@./:_-])(?:${HOSTS})\\/[^\\s<>"'«»]*`, "giu");
const PUNTUACION_FINAL = /[.,;:!?)\]}*]+$/;

/** Lo que en un enlace de mapa es una clave de Google y no algo que se lea: el número interno de un lugar (`cid`), nunca una cuenta ni un teléfono. */
const CID = /^\d{16,20}$/;
const CLAVES_OPACAS: ReadonlySet<string> = new Set(["g_st", "g_ep", "ftid", "query_place_id", "origin_place_id", "destination_place_id", "place"]);

function decodificar(t: string): string {
  try {
    return decodeURIComponent(t.replace(/\+/g, " "));
  } catch {
    return t;
  }
}

/** Lo que una persona puede LEER de un enlace largo (el lugar buscado, lo que va en los parámetros), sin las claves internas de Google. */
function legibleDe(u: URL): string {
  const camino = u.pathname.split("/").filter((s) => s && !s.startsWith("data=")).map(decodificar);
  const parametros: string[] = [];
  for (const [clave, valor] of u.searchParams) {
    if (CLAVES_OPACAS.has(clave) && /^[\w:.=-]*$/.test(valor) && !/\d{7}/.test(valor.replace(/0x[0-9a-f]+/gi, ""))) continue;
    if ((clave === "cid" || clave === "ludocid") && CID.test(valor)) continue;
    parametros.push(clave, valor);
  }
  return [...camino, ...parametros, decodificar(u.hash.slice(1))].filter(Boolean).join("\n");
}

/**
 * ¿Es un enlace de Google Maps o de Waze, sin trucos? (sin usuario ni puerto, sin «\», host exacto y ruta de mapa). `limpio` dice si lo que se
 * puede LEER dentro del enlace (el nombre del lugar, la búsqueda) puede salir: una cuenta o un enlace ajeno escondidos ahí no pasan.
 */
export function esEnlaceDeMapa(enlace: string, limpio: (legible: string) => boolean = () => true): boolean {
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
    return !!clave && /[a-z]/i.test(clave) && !u.hash && [...u.searchParams.keys()].every((k) => k === "g_st" || k === "g_ep") && limpio([...u.searchParams.values()].join("\n"));
  }
  if (HOSTS_GOOGLE.has(host)) {
    const deMapa = /^\/maps(?:\/|$)/.test(camino) || (host.startsWith("maps.") && camino === "/");
    return deMapa && limpio(legibleDe(u));
  }
  return HOSTS_WAZE.has(host) && limpio(legibleDe(u));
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
