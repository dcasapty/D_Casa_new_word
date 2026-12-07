/** Los contextos de la guardia con los que se prueba la regresión (sin `zona`): cada uno arma uno nuevo (no comparten conjuntos). */
import type { ContextoRevision } from "../../src/dcasa/salvaguardas";

export const CONTEXTOS_REGRESION: (() => ContextoRevision)[] = [
  // vacío: lo que ve la guardia de un seguimiento
  () => ({ preciosProducto: new Set<number>(), cifrasConocidas: new Set<number>() }),
  // un turno con herramientas: precios de producto, cifras de política, nombres de herramientas, lo no publicado, el nombre de Odoo
  () => ({
    preciosProducto: new Set([499, 799.5]),
    cifrasConocidas: new Set([499, 799.5, 8, 30, 50, 12, 20, 200, 15, 70, 90, 1, 1299, 1250, 24, 10, 2, 3, 100]),
    numerosEnTexto: new Set([8, 30, 50, 12, 24]),
    palabrasProhibidas: ["borrador", "gratuito"],
    nombresHerramientas: ["buscar_productos", "ver_producto", "cotizar", "pasar_a_vendedora"],
    haySinPublicar: true,
    secretos: ["482913"],
  }),
  // el borrador de «Sugerir»: lo envía una persona
  () => ({ preciosProducto: new Set([499]), cifrasConocidas: new Set([499, 8]), escribePersona: true, textoDelPrompt: "Hola soy Juan de D'CASA y te ayudo con tus muebles y con lo que necesites hoy mismo en tu casa" }),
  // con el respaldo de la herramienta de envíos
  () => ({
    preciosProducto: new Set([499]),
    cifrasConocidas: new Set([499, 15, 200, 70, 90, 20]),
    envio: {
      lugares: [{ nombres: ["villa lucre", "san miguelito"], normal: 15, final: 0, ahorro: 15, gratis: true, condicional: true, minimo: 200, compra: null, cargos: [], llevaItbms: false }],
      total: null,
    },
  }),
];
