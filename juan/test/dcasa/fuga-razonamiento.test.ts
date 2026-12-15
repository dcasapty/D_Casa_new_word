/**
 * Incidente del 2026-12-15 (versión 0e734716): Juan le mandó a clientes su razonamiento en vez de una respuesta.
 *   · «Reviso la ficha del estante de 2 niveles más parecido para descartarlo bien antes de contestarte.» (preguntó dónde queda la tienda)
 *   · «Te confirmo uno de los estantes similares para no confundirlo con el exacto del anuncio.» (nota de voz «¿dónde están ubicados?», venía de un anuncio)
 *   · «Te escribo para retomar con calidez lo del tocador / vanity que preguntaste.» (seguimiento: copió su instrucción)
 * Causa: `generateText` corta el bucle al llegar al tope de pasos y `r.text` es el texto del ÚLTIMO paso, que todavía llamaba
 * herramientas: el preámbulo de esa llamada («reviso la ficha… antes de contestarte») salía como respuesta. La entrega del 15 hizo que
 * el modelo buscara más (sinónimos, categoría, el producto del anuncio) y llegara más seguido al tope.
 */
import { jsonSchema, tool } from "ai";
import { describe, expect, it } from "vitest";
import { CONFIG_POR_DEFECTO } from "../../src/config";
import { promptEstable, promptSeguimiento, REGLA_SIN_NARRAR } from "../../src/dcasa/prompt";
import { promptSeguimientoZona } from "../../src/dcasa/prompt-zona";
import { analizar, CATALOGO_SIN_CONSULTAR, detectarNarracion, notaDeCorreccion, quitarGraves, type ContextoRevision } from "../../src/dcasa/salvaguardas";
import { leerZona } from "../../src/dcasa/zona";
import { AVISO_RESPONDE_YA, notaDeContexto } from "../../src/motor/conversacion";
import { correrTurno, PASOS_MAXIMOS } from "../../src/motor/modelo";
import { modeloGuionado } from "../helpers/modeloGuionado";
import { AHORA_INICIAL, crearMundo } from "../helpers/mundo";

const NARRACION = "Reviso la ficha del estante de 2 niveles más parecido para descartarlo bien antes de contestarte.";
const BUSCAR = { nombre: "buscar_productos", args: { consulta: "estante" } };
const DIRECCION = "Estamos frente al Parque Libertadores, diagonal a la Discoteca Seven, en La Chorrera.";

describe("correrTurno: el texto de un paso que todavía llamaba herramientas no es la respuesta", () => {
  const herramientas = {
    buscar_productos: tool({
      description: "Busca productos",
      inputSchema: jsonSchema({ type: "object", properties: { consulta: { type: "string" } } } as never),
      execute: async () => ({ ok: true, resultado: { productos: [] } }),
    }),
  };
  const base = {
    proveedor: "anthropic" as const,
    nivel: "rapido" as const,
    sistemaEstable: "estable",
    sistemaDinamico: "dinámico",
    mensajes: [{ role: "user" as const, content: "¿dónde están ubicados?" }],
    herramientas,
  };

  it("cortado por el tope con texto + llamada: texto vacío, sinTexto y cortadoConHerramientas (el motor pide la respuesta sin herramientas)", async () => {
    const modelo = modeloGuionado([{ llamadas: [BUSCAR] }, { llamadas: [BUSCAR], texto: NARRACION }]);
    const salida = await correrTurno({ ...base, modelo, pasosMaximos: 2 });
    expect(modelo.doGenerateCalls.length).toBe(2);
    expect(salida.texto).toBe("");
    expect(salida.sinTexto).toBe(true);
    expect(salida.cortadoConHerramientas).toBe(true);
    // Lo consultado no se pierde: viaja a la pasada sin herramientas.
    expect(salida.consultas).toHaveLength(2);
  });

  it("un último paso que terminó de verdad (sin llamadas) sí es la respuesta", async () => {
    const modelo = modeloGuionado([{ llamadas: [BUSCAR] }, { texto: DIRECCION }]);
    const salida = await correrTurno({ ...base, modelo, pasosMaximos: 4 });
    expect(salida.texto).toBe(DIRECCION);
    expect(salida.sinTexto).toBe(false);
    expect(salida.cortadoConHerramientas).toBeUndefined();
  });

  it("el tope de pasos es 8 (lo justifica el comentario de PASOS_MAXIMOS)", () => {
    expect(PASOS_MAXIMOS).toBe(8);
  });
});

describe("el turno de Juan nunca envía el preámbulo de una llamada", () => {
  it("primera pasada cortada por el tope: el cliente recibe la respuesta de la pasada sin herramientas, no «reviso la ficha…»", async () => {
    const m = crearMundo();
    const pasos = Array.from({ length: PASOS_MAXIMOS }, (_, i) => (i === PASOS_MAXIMOS - 1 ? { llamadas: [BUSCAR], texto: NARRACION } : { llamadas: [BUSCAR] }));
    const g = m.guion([...pasos, { texto: DIRECCION }]);
    await m.conversar("¿dónde están ubicados?");
    const enviado = m.canal.textos.join("\n");
    expect(enviado).not.toMatch(/reviso la ficha|antes de contestarte|descartarlo/i);
    expect(enviado).toContain("Parque Libertadores");
    expect(g.doGenerateCalls.length).toBe(PASOS_MAXIMOS + 1);
    const cierre = g.prompts()[PASOS_MAXIMOS];
    expect(cierre).toContain(AVISO_RESPONDE_YA);
    expect(cierre).toContain("lo_que_ya_consultaste");
    expect(g.doGenerateCalls[PASOS_MAXIMOS].tools ?? []).toHaveLength(0);
    expect(m.registros.some((r) => r.mensaje.includes("tope de pasos todavía consultando"))).toBe(true);
  });

  it("la pasada de corrección también se cierra sin herramientas si el tope la corta", async () => {
    const m = crearMundo();
    // 1) El borrador narra (la guardia lo rechaza) → 2) la corrección vuelve a consultar hasta el tope, con otro preámbulo → 3) cierre.
    const correccion = Array.from({ length: PASOS_MAXIMOS }, (_, i) =>
      i === PASOS_MAXIMOS - 1 ? { llamadas: [BUSCAR], texto: "No apareció en las fichas revisadas, así que sigo buscando." } : { llamadas: [BUSCAR] },
    );
    const g = m.guion([{ texto: NARRACION }, ...correccion, { texto: DIRECCION }]);
    await m.conversar("¿dónde queda la tienda?");
    const enviado = m.canal.textos.join("\n");
    expect(enviado).not.toMatch(/reviso la ficha|fichas revisadas|sigo buscando|antes de contestarte/i);
    expect(enviado).toContain("Parque Libertadores");
    const cierre = g.prompts().at(-1)!;
    expect(cierre).toContain("<correccion>");
    expect(cierre).toContain(AVISO_RESPONDE_YA);
    expect(g.doGenerateCalls.at(-1)!.tools ?? []).toHaveLength(0);
  });

  it("si la corrección vuelve a narrar, la oración se quita y nunca sale", async () => {
    const m = crearMundo();
    m.guion([{ texto: NARRACION }, { texto: `${NARRACION} ${DIRECCION}` }]);
    await m.conversar("¿dónde queda la tienda?");
    const enviado = m.canal.textos.join("\n");
    expect(enviado).not.toMatch(/reviso la ficha|antes de contestarte/i);
    expect(enviado).toContain("Parque Libertadores");
  });
});

describe("la guardia narra_su_trabajo", () => {
  const ctx = (extra: Partial<ContextoRevision> = {}): ContextoRevision => ({ preciosProducto: new Set(), cifrasConocidas: new Set(), ...extra });

  it("atrapa los mensajes reales del incidente", () => {
    for (const t of [
      NARRACION,
      "Te confirmo uno de los estantes similares para no confundirlo con el exacto del anuncio.",
      "No apareció una jardinera con ruedas de 60 × 60 cm en las búsquedas.",
      "No apareció en las fichas revisadas, así que te registro el interés y te lo dejo claro.",
      "Te escribo para retomar con calidez lo del tocador / vanity que preguntaste.",
      "Busqué por sinónimos y por categoría.",
      "Vuelvo a buscar con otra palabra.",
      "Antes de responderte, consulto la ficha.",
    ]) {
      expect(detectarNarracion(t), t).not.toEqual([]);
      expect(analizar(t, ctx()).graves.map((g) => g.tipo), t).toContain("narra_su_trabajo");
    }
  });

  it("no toca frases normales con el cliente (falsos positivos)", () => {
    for (const t of [
      "Si quieres, te busco otras opciones parecidas.",
      "La ficha del producto dice que mide 60 × 60 cm.",
      "Te escribo para retomar lo del tocador que preguntaste. ¿Sigues buscando uno?",
      DIRECCION,
      "No lo encontré en el catálogo. Si quieres, le paso tu consulta a una persona del equipo.",
      "Para no confundirte: la cama queen mide 160 x 200 cm.",
      "Te dejo los resultados: la cama queen y la king.",
      "Antes de venir, revisa el horario: abrimos de lunes a sábado.",
      "Te escribo con gusto la cotización.",
      "Los estantes de 2 niveles vienen en blanco y en madera.",
    ]) {
      expect(detectarNarracion(t), t).toEqual([]);
    }
  });

  it("si insiste, se quita solo la oración que narra; lo demás sale", () => {
    const c = ctx();
    const a = analizar(`${NARRACION} ${DIRECCION}`, c);
    expect(quitarGraves(a.limpio, c)).toBe(DIRECCION);
    // El seguimiento: la oración copiada de la instrucción se va y la pregunta queda.
    const s = analizar("Te escribo para retomar con calidez lo del tocador que preguntaste. ¿Sigues buscando uno?", { ...c, catalogo: CATALOGO_SIN_CONSULTAR });
    expect(quitarGraves(s.limpio, c)).toBe("¿Sigues buscando uno?");
  });

  it("lo que una persona escribe a mano no se revisa («reviso la ficha y te cuento» es cierto si lo dice ella)", () => {
    expect(analizar("Reviso la ficha y te cuento antes de contestarte.", ctx({ escritoAMano: true })).graves).toEqual([]);
    // El borrador de «Sugerir» lo escribe un modelo aunque lo envíe una vendedora: sí se revisa.
    expect(analizar(NARRACION, ctx({ escribePersona: true })).graves.map((g) => g.tipo)).toContain("narra_su_trabajo");
  });

  it("la nota de corrección le dice que conteste, y que lo que preguntó va primero", () => {
    const nota = notaDeCorreccion([{ tipo: "narra_su_trabajo", detalle: "antes de contestarte" }]);
    expect(nota).toContain("escríbele solo la respuesta");
    expect(nota).toContain("dónde queda la tienda");
  });
});

describe("los prompts no traen frases que se puedan copiar y piden no narrar", () => {
  it("seguimiento de Juan y de la Zona: sin «con calidez» ni «con tranquilidad», con la regla de no narrar", () => {
    const d = { interes: "tocador", ahora: AHORA_INICIAL, nombreCliente: "Karen" };
    const z = leerZona({ activo: true, firma: "Hillary", descuento_max_pct: 5.0, puede_confirmar_pagos: false, seguimiento_n: null, seguimientos_max: 2, urgencia_solo_con_stock: true })!;
    for (const p of [
      promptSeguimiento(CONFIG_POR_DEFECTO, { ...d, numero: 1 }),
      promptSeguimiento(CONFIG_POR_DEFECTO, { ...d, numero: 2 }),
      promptSeguimientoZona(CONFIG_POR_DEFECTO, { ...d, numero: 1, zona: z, yaSePresento: false }),
      promptSeguimientoZona(CONFIG_POR_DEFECTO, { ...d, numero: 2, zona: z, yaSePresento: false }),
    ]) {
      expect(p).not.toMatch(/calidez|con tranquilidad/i);
      expect(p).toContain(REGLA_SIN_NARRAR);
    }
  });

  it("el prompt de Juan lleva la regla de no narrar", () => {
    expect(promptEstable(CONFIG_POR_DEFECTO)).toContain(REGLA_SIN_NARRAR);
  });

  it("la nota del anuncio pide contestar primero lo que preguntó (dónde queda, el horario) y después el producto", () => {
    const nota = notaDeContexto(JSON.stringify({ anuncio: { titulo: "Estante de 2 niveles", texto: "Ordena tu casa" } }));
    const primero = nota.indexOf("Lo primero es contestar lo que pregunta en su mensaje");
    const producto = nota.indexOf("contesta sobre el producto de ESE anuncio");
    expect(primero).toBeGreaterThan(-1);
    expect(producto).toBeGreaterThan(primero);
    expect(nota).toMatch(/si pregunta dónde queda la tienda, el horario/);
  });
});

describe("envíos: preguntar el costo se cotiza, no se pasa a una vendedora", () => {
  const prompt = promptEstable(CONFIG_POR_DEFECTO);

  it("con solo «Panamá» (una ciudad o provincia) pregunta la barriada y cotiza con cotizar_envio", () => {
    expect(prompt).toContain("Preguntar cuánto cuesta el envío NO es motivo para pasar a una vendedora");
    expect(prompt).toMatch(/«Panamá», «la capital», «Panamá Oeste»/);
    expect(prompt).toMatch(/pasa a una vendedora solo si cotizar_envio, ya con su barriada, dice que no lo encuentra o que se cotiza aparte/);
    expect(prompt).toContain("(cuánto cuesta el envío a su barriada no: eso lo cotizas tú)");
  });

  it("el retiro en una sucursal de transportista sale de buscar_conocimiento, sin cifras en el prompt", () => {
    expect(prompt).toMatch(/sucursal de transportista[^.]*buscar_conocimiento/);
    expect(prompt).not.toMatch(/\$5 a \$15|\$5–\$15/);
  });
});
