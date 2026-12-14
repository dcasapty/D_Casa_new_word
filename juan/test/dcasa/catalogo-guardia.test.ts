/**
 * La guardia del catálogo (pedido del equipo, 2026-12-14; rondas de Grok del 12 al 14 dic):
 *   · Juan no dice «sí lo tenemos» / «sí hay» sin haber visto el producto disponible EN ESE TURNO (camarotes y cama triple con 0);
 *   · Juan no dice «no lo tenemos» / «no lo manejamos» sin haberlo buscado a fondo (vanity, zapatera, nochero, libreros: todos en la tienda);
 *   · cuando la guardia lo atrapa queda un aviso en el registro, y si insiste la oración no sale;
 *   · qué notas de la base de conocimiento le llegaron al modelo queda en el registro (id y título, nada del cliente).
 */
import { describe, expect, it } from "vitest";
import {
  analizar,
  CATALOGO_SIN_CONSULTAR,
  detectarAfirmaExistencias,
  detectarNiegaSinBuscar,
  notaDeCorreccion,
  quitarGraves,
  TEXTO_SIN_DATO,
  type ContextoRevision,
  type RespaldoDelCatalogo,
} from "../../src/dcasa/salvaguardas";
import { anotarCatalogo, RegistroDelTurno, respaldoDelCatalogo } from "../../src/motor/herramientas";
import { crearMundo } from "../helpers/mundo";

const NADA = CATALOGO_SIN_CONSULTAR;
const DISPONIBLE: RespaldoDelCatalogo = { hayDisponible: true, consultado: true, buscoAFondo: false };
const SOLO_AGOTADO: RespaldoDelCatalogo = { hayDisponible: false, consultado: true, buscoAFondo: false };
const A_FONDO: RespaldoDelCatalogo = { hayDisponible: false, consultado: false, buscoAFondo: true };

const ctx = (catalogo?: RespaldoDelCatalogo, extra: Partial<ContextoRevision> = {}): ContextoRevision => ({
  preciosProducto: new Set([499]),
  cifrasConocidas: new Set([499]),
  ...(catalogo ? { catalogo } : {}),
  ...extra,
});

describe("afirmar que hay sin haberlo visto disponible", () => {
  it("reconoce las formas de decir que sí hay", () => {
    for (const frase of [
      "Sí, la tenemos.",
      "Sí hay, ¿te mando la foto?",
      "Claro que sí tenemos camarotes.",
      "Sí, los camarotes los tenemos disponibles.",
      "Esa cama la tenemos en stock.",
      "La cama triple está disponible.",
      "Sí, ya la tenemos.",
      "Yes, we have it.",
    ]) {
      expect(detectarAfirmaExistencias(frase, NADA), frase).not.toEqual([]);
    }
  });

  it("«si hay…» sin tilde es una condición, y lo que no es un producto no cuenta", () => {
    for (const frase of [
      "Si hay algo más en que te ayude, me dices.",
      "Si tenemos que cambiar la medida, te aviso.",
      "Sí, hay envío a Colón: te digo cuánto con tu barriada.",
      "Sí, tenemos garantía en todos los colchones.",
      "Una vendedora está disponible para ayudarte.",
      "Ahorita está agotado, pero te muestro otra opción.",
      "No la tenemos disponible: sale agotada.",
    ]) {
      expect(detectarAfirmaExistencias(frase, NADA), frase).toEqual([]);
    }
  });

  it("con el producto visto disponible (o «pocas») en este turno, pasa", () => {
    expect(analizar("Sí, la tenemos disponible. ¿Te la aparto con una vendedora?", ctx(DISPONIBLE)).graves.filter((g) => g.tipo === "afirma_sin_consultar")).toEqual([]);
  });

  it("si el catálogo solo la trajo agotada, «sí la tenemos» es grave", () => {
    expect(analizar("Sí, la tenemos.", ctx(SOLO_AGOTADO)).graves).toEqual([{ tipo: "afirma_sin_consultar", detalle: "sí, la tenemos" }]);
  });

  it("«sí lo trabajamos» basta con que el catálogo lo haya traído (o lo tenga sin publicar)", () => {
    expect(detectarAfirmaExistencias("Sí, los trabajamos.", SOLO_AGOTADO)).toEqual([]);
    expect(detectarAfirmaExistencias("Sí, los trabajamos.", NADA, true)).toEqual([]);
    expect(detectarAfirmaExistencias("Sí, los trabajamos.", NADA)).toEqual(["sí, los trabajamos"]);
  });

  it("sin la llave `catalogo` (la tienda, «Sugerir», lo que escribe una persona) no se revisa", () => {
    expect(analizar("Sí, la tenemos.", ctx()).graves).toEqual([]);
  });
});

describe("negar sin haber buscado a fondo", () => {
  it("«no lo manejamos» o «no tenemos vanity» sin búsqueda es grave", () => {
    expect(detectarNiegaSinBuscar("No manejamos vanity.", NADA)).toEqual(["no manejamos"]);
    expect(detectarNiegaSinBuscar("Ahorita no tenemos zapateras.", NADA)).toEqual(["no tenemos"]);
    expect(analizar("Libreros no los trabajamos.", ctx(NADA)).graves).toEqual([{ tipo: "niega_sin_buscar", detalle: "no los trabajamos" }]);
  });

  it("lo que no es un producto, o la etiqueta de agotado, no es negar un producto", () => {
    for (const frase of ["No tenemos sucursal en Colón.", "No manejamos financiamiento propio.", "No tenemos envío a Bocas del Toro.", "Ahorita no lo tenemos disponible: está agotado."]) {
      expect(detectarNiegaSinBuscar(frase, NADA), frase).toEqual([]);
    }
  });

  it("después de buscar a fondo (o con productos del catálogo a la vista: «no la tenemos en rojo»), pasa", () => {
    expect(detectarNiegaSinBuscar("No la tenemos en rojo.", SOLO_AGOTADO)).toEqual([]);
    expect(detectarNiegaSinBuscar("No encontré cunas en el catálogo; no las tenemos.", A_FONDO)).toEqual([]);
  });

  it("lo que el catálogo dijo que se vende sin publicar lo revisa `niega_producto` (una sola falta, no dos)", () => {
    const a = analizar("No manejamos colchones.", ctx(NADA, { haySinPublicar: true }));
    expect(a.graves.map((g) => g.tipo)).toEqual(["niega_producto"]);
  });

  it("si insiste, la oración se quita; si no queda nada, sale «te lo confirma una vendedora»", () => {
    expect(quitarGraves("No manejamos vanity. ¿Te muestro las peinadoras?", ctx(NADA))).toBe("¿Te muestro las peinadoras?");
    expect(quitarGraves("Sí, la tenemos.", ctx(NADA))).toBe("");
    expect(TEXTO_SIN_DATO).toMatch(/vendedora/);
  });

  it("las notas de corrección dicen qué hacer: buscar con sinónimos y por categoría, o comprobar la disponibilidad", () => {
    const niega = notaDeCorreccion([{ tipo: "niega_sin_buscar", detalle: "no manejamos" }]);
    expect(niega).toContain("por sinónimos");
    expect(niega).toContain("«juego de comedor» → «comedor»");
    expect(niega).toContain("listar_categorias");
    expect(niega).toContain("ofrécele pasarlo con una persona del equipo");
    const afirma = notaDeCorreccion([{ tipo: "afirma_sin_consultar", detalle: "sí hay" }]);
    expect(afirma).toContain("«disponible» o «pocas»");
    expect(afirma).toContain("si dice «agotado», dilo con honestidad");
  });
});

describe("el respaldo del catálogo sale de lo que devolvió Odoo en el turno", () => {
  it("buscar a fondo = `no_lo_manejamos` y otra búsqueda distinta, o la lista de categorías", () => {
    const r = new RegistroDelTurno();
    anotarCatalogo("buscar_productos", { encontrados: 0, productos: [], estado: "no_lo_manejamos" }, r, { consulta: "cuna" });
    expect(respaldoDelCatalogo(r)).toEqual({ hayDisponible: false, consultado: false, buscoAFondo: false });
    anotarCatalogo("buscar_productos", { encontrados: 0, productos: [], estado: "no_lo_manejamos" }, r, { consulta: "cuna" });
    expect(respaldoDelCatalogo(r).buscoAFondo).toBe(false); // la misma búsqueda otra vez no cuenta
    anotarCatalogo("buscar_productos", { encontrados: 0, productos: [], estado: "no_lo_manejamos" }, r, { consulta: "camita de bebé" });
    expect(respaldoDelCatalogo(r).buscoAFondo).toBe(true);
    const c = new RegistroDelTurno();
    anotarCatalogo("buscar_productos", { productos: [], estado: "no_lo_manejamos" }, c, { consulta: "vanity" });
    anotarCatalogo("listar_categorias", { categorias: ["Camas"] }, c);
    expect(respaldoDelCatalogo(c).buscoAFondo).toBe(true);
  });

  it("productos en la respuesta = consultado; la ficha de ver_producto también, pero no la de hay_sin_publicar", () => {
    const r = new RegistroDelTurno();
    anotarCatalogo("ver_producto", { estado: "hay_sin_publicar" }, r);
    expect(respaldoDelCatalogo(r).consultado).toBe(false);
    anotarCatalogo("ver_producto", { codigo: "DC-1", nombre: "Cama" }, r);
    expect(respaldoDelCatalogo(r).consultado).toBe(true);
  });
});

describe("de punta a punta: el turno de Juan", () => {
  it("«sí la tenemos» sin consultar: se le pide reescribir, consulta, y el registro lo avisa", async () => {
    const m = crearMundo();
    const g = m.guion([
      { texto: "Sí, la tenemos. ¿Para qué cuarto la buscas?" },
      { llamadas: [{ nombre: "buscar_productos", args: { consulta: "cama" } }] },
      { texto: "Sí, la Cama Queen Milán está disponible. ¿Para qué cuarto la buscas?" },
    ]);
    await m.conversar("¿tienen la cama queen milán?");
    expect(g.prompts()[1]).toContain("<correccion>");
    expect(g.prompts()[1]).toContain("sin haberlo comprobado en esta respuesta");
    expect(m.canal.textos.at(-1)).toBe("Sí, la Cama Queen Milán está disponible. ¿Para qué cuarto la buscas?");
    expect(m.registros.some((r) => r.nivel === "warn" && r.mensaje.includes("guardia del catálogo") && r.mensaje.includes("primer borrador"))).toBe(true);
  });

  it("si la herramienta la trae agotada e insiste en «sí la tenemos», esa oración no sale", async () => {
    const m = crearMundo();
    const buscarMesa = { llamadas: [{ nombre: "buscar_productos", args: { consulta: "mesa" } }] };
    m.guion([buscarMesa, { texto: "Sí, la tenemos. Te paso las medidas." }, buscarMesa, { texto: "Sí, la tenemos. Te paso las medidas." }]);
    await m.conversar("¿tienen la mesa nórdica?");
    const texto = m.canal.textos.join("\n");
    expect(texto).not.toContain("Sí, la tenemos.");
    expect(texto).toContain("Te paso las medidas.");
    expect(m.registros.some((r) => r.mensaje.includes("guardia del catálogo") && r.mensaje.includes("se quita de la respuesta"))).toBe(true);
  });

  it("«no manejamos vanity» sin buscar: se le pide buscar con sinónimos y por categoría", async () => {
    const m = crearMundo();
    m.odoo.manejadores.buscar_productos = () => ({ encontrados: 0, mostrados: 0, productos: [], estado: "busca_de_nuevo", nota: "vuelve a buscar" });
    const g = m.guion([
      { texto: "No manejamos vanity. ¿Te muestro otra cosa?" },
      { llamadas: [{ nombre: "listar_categorias", args: {} }] },
      { texto: "No la encontré en el catálogo. ¿Quieres que te pase con una persona del equipo?" },
    ]);
    await m.conversar("¿tienen vanity?");
    expect(g.prompts()[1]).toContain("sin haberlo buscado a fondo");
    expect(m.canal.textos.join("\n")).not.toMatch(/no manejamos/i);
    expect(m.canal.textos.at(-1)).toContain("No la encontré en el catálogo");
  });

  it("qué notas de la base de conocimiento leyó queda en el registro, sin lo que preguntó el cliente", async () => {
    const m = crearMundo();
    m.guion([{ llamadas: [{ nombre: "buscar_conocimiento", args: { consulta: "formas de pago yappy" } }] }, { texto: "Aceptamos efectivo, Yappy, transferencia y tarjeta." }]);
    await m.conversar("¿aceptan yappy? mi cédula es 8-123-456");
    const linea = m.registros.find((r) => r.mensaje.includes("conocimiento usado"));
    expect(linea?.nivel).toBe("info");
    expect(linea?.extra).toMatchObject({ notas: [{ id: null, titulo: "Formas de pago" }], busquedas_flojas: 0 });
    expect(JSON.stringify(linea?.extra)).not.toMatch(/8-123-456|yappy\?|cédula/i);
  });
});
