// Tuteo panameño (2026-12-14): desde el 13 de diciembre Juan se colaba con voseo y mexicanismos («¿Querés?», «¿te late?»).
// La regla de marca es tutear como en Panamá. Dos piezas: la regla corta que va en las instrucciones del sistema, y una
// guardia de salida LIVIANA que corrige las pocas formas que se vieron, sin tocar nada más del texto.

/** La regla que va en las instrucciones del sistema (Juan, la tienda, el modo Zona y los borradores de las vendedoras). */
export const REGLA_TUTEO =
  "Tutea como en Panamá: tú, puedes, quieres. Nunca voseo (vos, querés, tenés, podés) ni mexicanismos (te late, padre, órale, güey).";

const L = String.raw`\p{L}`;
// Las formas de voseo con tilde (solo existen en voseo: «quieres» y «queres» no se tocan) y su forma tuteada.
const VOSEO: Record<string, string> = { querés: "quieres", tenés: "tienes", podés: "puedes", sabés: "sabes" };
const RE_VOSEO = new RegExp(`(?<!${L})(querés|tenés|podés|sabés)(?!${L})`, "giu");
const RE_TE_LATE = new RegExp(`(?<!${L})(te)\\s+(late)(?!${L})`, "giu");
const RE_ORALE = new RegExp(`(?<!${L})(órale)(?!${L})`, "giu");

/** Con la mayúscula inicial de `original` (o todo en mayúsculas si así venía). */
function conLaMismaCaja(original: string, nueva: string): string {
  if (original.length > 1 && original === original.toUpperCase()) return nueva.toUpperCase();
  return original[0] === original[0].toUpperCase() ? nueva[0].toUpperCase() + nueva.slice(1) : nueva;
}

/**
 * querés→quieres, tenés→tienes, podés→puedes, sabés→sabes; «te late» → «te parece» («¿te late?» → «¿te parece?»); «órale» → «dale».
 * Respeta la mayúscula inicial. Nada más del texto cambia.
 */
export function corregirVoseo(texto: string): string {
  // Una tilde escrita aparte (NFD) también cuenta; solo si hay algo que corregir se normaliza el texto.
  const nfc = texto.normalize("NFC");
  if (!/(?:querés|tenés|podés|sabés|te\s+late|órale)/iu.test(nfc)) return texto;
  return nfc
    .replace(RE_VOSEO, (m) => conLaMismaCaja(m, VOSEO[m.toLowerCase()]))
    .replace(RE_TE_LATE, (_m, te: string, late: string) => `${te} ${conLaMismaCaja(late, "parece")}`)
    .replace(RE_ORALE, (m) => conLaMismaCaja(m, "dale"));
}
