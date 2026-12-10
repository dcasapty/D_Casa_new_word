/**
 * Primero la barriada, la ubicación exacta después; la ubicación de antes y la de ahora (2026-12-10).
 *
 *   · La dueña: «Puede preguntar antes el nombre exacto de la barriada, sí. Y me parece bien la ubicación exacta después.» Sin punto
 *     guardado, Odoo devuelve `sin_ubicacion` con la orden de preguntar la barriada por texto (la pregunta con 📍 del contexto del chat, que
 *     la guardia de la salida deja pasar con su ícono) y se cotiza con lo que escriba.
 *   · Un punto guardado de antes (una compra de hace semanas) no se cotiza sin preguntar: Odoo devuelve `confirmar_ubicacion` (sin precio ni
 *     vendedora) y solo con el sí del cliente (`confirmada: true`) da el precio. El modelo ve `confirmada` en el esquema de `cotizar_envio`
 *     (si Odoo no lo declara, el Worker lo pone y no se lo manda).
 *   · Si en ese turno el cliente dijo que se mudó o pide su ubicación actual, el Worker no deja usar la de antes: quita `confirmada` y cambia
 *     `confirmar_ubicacion` por la orden de preguntarle su barriada de ahora (en la otra tienda, 2026-12-02, se cotizó con la de antes); desde
 *     la revisión del 2026-12-10, también el precio que Odoo ya dio con el punto guardado (`por_ubicacion`), salvo que ese punto lo haya
 *     compartido en ese mismo turno.
 *   · Con su ubicación, el destino se nombra con SU zona («Envío a Brisas del Golf, San Miguelito: $5.»), no con el lugar de la tabla que
 *     pone el precio (un sitio conocido): la guardia lo deja pasar porque Odoo pone esa zona entre los nombres del respaldo.
 */
import { describe, expect, it } from "vitest";
import { diceQueNoEstaAhi } from "../../src/dcasa/intencion";
import { PREGUNTA_DE_LA_BARRIADA } from "../../src/dcasa/prompt";
import { analizar, type LugarDeEnvio } from "../../src/dcasa/salvaguardas";
import { PARAMETRO_CONFIRMADA, sinLaUbicacionDeAntes } from "../../src/motor/herramientas";
import { bloqueDeEnvioPorUbicacion } from "../../src/motor/ubicacion";
import { crearMundo, type Mundo } from "../helpers/mundo";
import { ENVIO_POR_UBICACION, ENVIOS, HERRAMIENTAS_DE_PRUEBA } from "../helpers/odooFalso";
import { TEXTO_UBICACION_COMPARTIDA } from "../../src/canales/ubicacion";
import type { LlamadaGuionada } from "../helpers/modeloGuionado";

/** Lo que devuelve Odoo sin punto guardado (dcasa_ubicacion, `SIN_UBICACION`): primero la barriada. */
const SIN_UBICACION = {
  estado: "sin_ubicacion",
  instruccion:
    "Todavía no tenemos su ubicación (no es un error): pregúntale por texto, en una sola pregunta corta, en qué barriada o sector es la entrega (la pregunta de la barriada de tu guía) y cotiza con cotizar_envio con el lugar que escriba (lugar=…).",
};

/** Lo que devuelve Odoo con un punto guardado de antes (dcasa_ubicacion, `_j_envio_confirmar_ubicacion`). */
const CONFIRMAR = {
  estado: "confirmar_ubicacion",
  ubicacion_guardada: "Villa Lucre, San Miguelito",
  instruccion: "Tenemos guardada su ubicación de antes. Todavía no des ningún precio: pregúntale primero si el envío es ahí, como la vez pasada.",
};

/** El precio con el punto guardado, ya confirmado, nombrando su zona (no el lugar de la tabla que pone el precio). */
const CON_SU_ZONA = {
  estado: "precio",
  por_ubicacion: true,
  zona_de_entrega: "Brisas del Golf, San Miguelito",
  lugar: { lugar_id: 501, nombre: "Brisas del Golf, San Miguelito", zona: "Zona: Rufina Alfaro · San Miguelito · Panamá" },
  envio_normal: 5,
  envio_normal_texto: "$5",
  envio_lleva_itbms: false,
  promocion: null,
  frase_para_el_cliente: "Envío a Brisas del Golf, San Miguelito: $5.",
  cotizacion: null,
  instruccion: "Dile al cliente la frase tal cual.",
  respaldo_envio: {
    lugares: [{ nombres: ["Super 99 Brisas", "Rufina Alfaro", "San Miguelito", "Brisas del Golf"], normal: 5, final: 5, ahorro: null, gratis: false, condicional: false, minimo: null, compra: null, cargos: [], lleva_itbms: false }],
    total: null,
  },
};

/** Un Odoo con la ficha del cliente: sin lugar, lo que diga `sinLugar`; con `confirmada: true`, el precio de su punto. */
function conOdoo(m: Mundo, sinLugar: unknown, declaraConfirmada = true) {
  m.odoo.manejadores.cotizar_envio = (a) => (a.lugar || a.lugar_id ? ENVIOS.villaLucre : a.confirmada === true ? CON_SU_ZONA : sinLugar);
  if (declaraConfirmada) conOdooQueDeclaraConfirmada(m);
}
/** Solo el esquema: Odoo declara `confirmada` en cotizar_envio (la respuesta la pone cada prueba). */
function conOdooQueDeclaraConfirmada(m: Mundo) {
  m.odoo.defs = HERRAMIENTAS_DE_PRUEBA.map((d) =>
    d.nombre === "cotizar_envio" ? { ...d, parametros: { type: "object", properties: { lugar: { type: "string" }, lugar_id: { type: "integer" }, confirmada: { type: "boolean" } } } } : d,
  );
}
const conUbicacionDeAntes = (m: Mundo, declaraConfirmada = true) => conOdoo(m, CONFIRMAR, declaraConfirmada);

const cotizar = (args: Record<string, unknown>, texto: string) => [{ llamadas: [{ nombre: "cotizar_envio", args } satisfies LlamadaGuionada] }, { texto }];
/** Lo que le devolvieron las herramientas al modelo en su último paso (sin el prompt del sistema), como texto. */
const loQueVio = (m: Mundo) => JSON.stringify((m.modelo.doGenerateCalls.at(-1)?.prompt ?? []).filter((p) => p.role === "tool"));

describe("primero la barriada, por texto; la ubicación exacta después (la dueña, 2026-12-10)", () => {
  it("sin punto guardado: la pregunta de la barriada sale con su ícono y sin precio", async () => {
    const m = crearMundo();
    conOdoo(m, SIN_UBICACION);
    m.guion(cotizar({}, PREGUNTA_DE_LA_BARRIADA));
    await m.conversar("¿y cuánto es el envío?");
    expect(loQueVio(m)).toContain("barriada o sector");
    expect(m.canal.textos.join("\n")).toContain(PREGUNTA_DE_LA_BARRIADA);
    expect(m.canal.textos.join("\n")).not.toContain("$");
    expect(m.odoo.de("pasar_a_vendedora")).toHaveLength(0);
  });

  it("cuando llega la ubicación exacta y ese envío ya está sumado, no le repite el precio: solo que ya quedó para el chofer", () => {
    const bloque = bloqueDeEnvioPorUbicacion([{ ...ENVIOS.villaLucre, cotizacion: { numero: "S00042", envio_ya_sumado: true } }]);
    expect(bloque).toContain("el resultado dice que ese envío ya está en su cotización (envio_ya_sumado), no le repitas el precio");
    expect(bloque).toContain("ya quedó su ubicación para el chofer");
  });

  // Revisión del 2026-12-10: el punto exacto manda sobre la barriada escrita (Odoo corrige el envío o lo deja a una vendedora).
  it("si el punto exacto cambió el envío de su cotización, le da el precio nuevo; si no se pudo cambiar solo, ningún precio y a una vendedora", () => {
    const bloque = bloqueDeEnvioPorUbicacion([{ ...ENVIOS.villaLucre, envio_corregido: true }]);
    expect(bloque).toContain("Si trae envio_corregido");
    expect(bloque).toContain("dile su frase_para_el_cliente tal cual (lleva el precio nuevo)");
    expect(bloque).toContain("Si el estado es envio_sin_cambiar, no le digas ningún precio del envío");
  });

  it("con la barriada escrita, el precio de la calculadora tal cual", async () => {
    const m = crearMundo();
    conOdoo(m, SIN_UBICACION);
    m.guion(cotizar({ lugar: "Villa Lucre" }, ENVIOS.villaLucre.frase_para_el_cliente));
    await m.conversar("en Villa Lucre");
    expect(m.odoo.de("cotizar_envio").map((l) => l.args)).toEqual([{ lugar: "Villa Lucre" }]);
    expect(m.canal.textos.join("\n")).toContain("cuesta normalmente $15");
  });
});

describe("¿dice que no está en la ubicación guardada?", () => {
  it.each([
    "no estoy allá… envíenlo a mi ubicación actual, cuánto sería hasta donde estoy",
    "Me mudé y quiero saber cuánto cuesta el envío",
    "(nota de voz) no, ya no vivo ahí, nos mudamos",
    "es a otra dirección",
    "mándenmelo a donde estoy ahora",
    "ya no es ahí",
    "I moved, how much is shipping to my current location?",
    // Revisión del 2026-12-10: los que se le escapaban.
    "Me cambié de casa",
    "me mudé hace un mes",
    "ya no vivo allá",
    "vivo en otro lado ahora",
    "ahora vivo en Arraiján",
    "no, eso era antes, ahora estoy en Vacamonte",
    "nos fuimos a vivir a Chorrera",
    "estoy viviendo en otro sitio",
    // Segunda revisión: decir que se mudó gana a «la misma».
    "me mudé, pero en la misma barriada, otra casa",
    "ya no vivo ahí, ahora vivo en la misma calle pero en otra casa",
    "no es la misma casa, me mudé",
  ])("sí: «%s»", (t) => expect(diceQueNoEstaAhi(t)).toBe(true));

  it.each([
    "¿cuánto cuesta el envío?",
    "sí, a la misma de la vez pasada",
    "estoy interesado en la cama queen",
    "¿dónde están ubicados?",
    "estoy en casa",
    "",
    // Revisión del 2026-12-10: sigue en la misma (o solo no está ahorita); con la de antes no se pierde nada.
    "sí, mándalo a la casa, ahorita no estoy ahí pero mi mamá lo recibe",
    "no tengo otra dirección, es la misma de la vez pasada",
    "sí, a la misma, mi dirección actual es la misma",
    "a donde estoy siempre, la misma casa de la otra vez",
    "si es la misma ubicación, no hay nueva dirección",
    // Segunda revisión: estar ahora en otro sitio no es mudarse.
    "ahora estoy en el trabajo, pero mándalo a mi casa de siempre",
    "sí, ahora estamos en casa para recibirlo",
  ])("no: «%s»", (t) => expect(diceQueNoEstaAhi(t)).toBe(false));
});

describe("un punto guardado de antes se confirma antes de cotizar", () => {
  it("el modelo ve `confirmada` en cotizar_envio aunque Odoo no lo declare, y a ese Odoo no se le manda", async () => {
    const m = crearMundo();
    conUbicacionDeAntes(m, false);
    const g = m.guion(cotizar({ confirmada: true }, "Listo."));
    await m.conversar("sí, a la misma de la vez pasada");
    const esquema = g.doGenerateCalls[0].tools!.find((t) => t.name === "cotizar_envio") as unknown as { inputSchema: { properties: Record<string, { type: string }> } };
    expect(esquema.inputSchema.properties[PARAMETRO_CONFIRMADA].type).toBe("boolean");
    expect(m.odoo.de("cotizar_envio").map((l) => l.args)).toEqual([{}]);
  });

  it("sin lugar, Odoo pide confirmarla: el modelo ve la zona de antes (sin precio) y no se pasa a nadie", async () => {
    const m = crearMundo();
    conUbicacionDeAntes(m);
    m.guion(cotizar({}, "📍 ¿Te lo llevamos a Villa Lucre, San Miguelito, como la vez pasada?"));
    await m.conversar("¿y cuánto es el envío?");
    expect(loQueVio(m)).toContain("confirmar_ubicacion");
    expect(loQueVio(m)).toContain("Villa Lucre, San Miguelito");
    expect(m.canal.textos.join("\n")).toContain("como la vez pasada?");
    expect(m.odoo.de("pasar_a_vendedora")).toHaveLength(0);
  });

  it("con su sí, `confirmada: true` le llega a Odoo y sale el precio con su zona (la guardia lo deja pasar)", async () => {
    const m = crearMundo();
    conUbicacionDeAntes(m);
    m.guion(cotizar({ confirmada: true }, CON_SU_ZONA.frase_para_el_cliente));
    await m.conversar("sí, ahí mismo");
    expect(m.odoo.de("cotizar_envio").map((l) => l.args)).toEqual([{ confirmada: true }]);
    expect(m.canal.textos.join("\n")).toContain("Envío a Brisas del Golf, San Miguelito: $5.");
  });

  it("si dice que se mudó, nunca la de antes: sin `confirmada` y con la orden de preguntarle su barriada de ahora", async () => {
    const m = crearMundo();
    conUbicacionDeAntes(m);
    m.guion(cotizar({ confirmada: true }, PREGUNTA_DE_LA_BARRIADA));
    await m.conversar("Me mudé y quiero saber cuánto cuesta el envío");
    expect(m.odoo.de("cotizar_envio").map((l) => l.args)).toEqual([{}]);
    const visto = loQueVio(m);
    expect(visto).toContain("no_esta_ahi");
    expect(visto).toContain("barriada o sector de ahora");
    expect(visto).not.toContain("confirmar_ubicacion");
    expect(visto).not.toContain("Villa Lucre, San Miguelito");
    expect(m.canal.textos.join("\n")).toContain(PREGUNTA_DE_LA_BARRIADA);
    expect(m.canal.textos.join("\n")).not.toContain("$");
  });

  it("«envíenlo a mi ubicación actual» por nota de voz: igual", async () => {
    const m = crearMundo();
    conUbicacionDeAntes(m);
    m.guion(cotizar({}, PREGUNTA_DE_LA_BARRIADA));
    await m.conversar("(nota de voz) no estoy allá, envíenlo a mi ubicación actual, ¿cuánto sería hasta donde estoy?");
    expect(loQueVio(m)).toContain("no_esta_ahi");
    expect(loQueVio(m)).not.toContain("Villa Lucre, San Miguelito");
  });

  it("si escribe a dónde va, eso se cotiza como siempre (aunque diga que se mudó)", async () => {
    const m = crearMundo();
    conUbicacionDeAntes(m);
    m.guion(cotizar({ lugar: "Villa Lucre" }, ENVIOS.villaLucre.frase_para_el_cliente));
    await m.conversar("me mudé a Villa Lucre, ¿cuánto es el envío?");
    expect(m.odoo.de("cotizar_envio").map((l) => l.args)).toEqual([{ lugar: "Villa Lucre" }]);
    expect(loQueVio(m)).not.toContain("no_esta_ahi");
  });

  it("cambia `confirmar_ubicacion` y el precio de un punto guardado; un lugar escrito o el punto que compartió en este turno pasan tal cual", () => {
    expect(sinLaUbicacionDeAntes(ENVIOS.villaLucre)).toBe(ENVIOS.villaLucre);
    expect(sinLaUbicacionDeAntes(SIN_UBICACION)).toBe(SIN_UBICACION);
    expect(sinLaUbicacionDeAntes(CON_SU_ZONA, true)).toBe(CON_SU_ZONA);
    for (const guardado of [CONFIRMAR, CON_SU_ZONA]) {
      expect(sinLaUbicacionDeAntes(guardado)).toEqual(expect.objectContaining({ estado: "sin_ubicacion", motivo: "no_esta_ahi" }));
    }
    expect(JSON.stringify(sinLaUbicacionDeAntes(CONFIRMAR))).not.toContain("Villa Lucre");
    expect(JSON.stringify(sinLaUbicacionDeAntes(CON_SU_ZONA))).not.toContain("Brisas del Golf");
  });

  // Revisión del 2026-12-10: con un punto de hoy (o ya confirmado en el chat) Odoo no pide confirmarlo y cotiza con él (`por_ubicacion`).
  it("si dice que se mudó y Odoo ya cotizó con el punto guardado, ese precio no le llega al modelo ni respalda ninguna cifra", async () => {
    const m = crearMundo();
    const conElPuntoGuardado = { ...ENVIOS.villaLucre, por_ubicacion: true, zona_de_entrega: "Villa Lucre, San Miguelito" };
    m.odoo.manejadores.cotizar_envio = (a) => (a.lugar || a.lugar_id ? ENVIOS.villaLucre : conElPuntoGuardado);
    conOdooQueDeclaraConfirmada(m);
    m.guion(cotizar({}, PREGUNTA_DE_LA_BARRIADA));
    await m.conversar("me mudé, ¿cuánto sería el envío hasta donde estoy ahora?");
    const visto = loQueVio(m);
    expect(visto).toContain("no_esta_ahi");
    expect(visto).not.toContain("Villa Lucre, San Miguelito");
    expect(visto).not.toContain("$15");
    expect(m.canal.textos.join("\n")).toContain(PREGUNTA_DE_LA_BARRIADA);
    expect(m.canal.textos.join("\n")).not.toContain("$");
  });

  it("si en ese mismo turno compartió su ubicación, ese punto es el de ahora: su precio sí pasa", async () => {
    const m = crearMundo();
    m.odoo.manejadores.cotizar_envio = (a) => (a.lugar || a.lugar_id ? ENVIOS.villaLucre : ENVIO_POR_UBICACION);
    conOdooQueDeclaraConfirmada(m);
    m.guion(cotizar({}, ENVIO_POR_UBICACION.frase_para_el_cliente));
    await m.escribir("me mudé, esta es mi ubicación de ahora");
    await m.conversar(TEXTO_UBICACION_COMPARTIDA, { ubicacion: { lat: 9.0012345, lon: -79.5123456, origen: "whatsapp" } });
    expect(m.odoo.ubicaciones).toHaveLength(1);
    expect(m.odoo.de("cotizar_envio")).toHaveLength(1);
    expect(loQueVio(m)).not.toContain("no_esta_ahi");
    expect(m.canal.textos.join("\n")).toContain(ENVIO_POR_UBICACION.frase_para_el_cliente);
  });
});

describe("el destino con su zona, no con el lugar conocido que pone el precio", () => {
  const lugar = (nombres: string[]): LugarDeEnvio => ({ nombres, normal: 15, final: 15, ahorro: null, gratis: false, condicional: false, minimo: null, compra: null, cargos: [], llevaItbms: false });
  const ctx = (nombres: string[]) => ({ preciosProducto: new Set<number>(), cifrasConocidas: new Set([15]), envio: { lugares: [lugar(nombres)], total: null } });
  const DEL_LUGAR_DE_LA_TABLA = ["super 99 brisas", "rufina alfaro", "san miguelito"];

  it("la guardia deja nombrar su zona porque Odoo la pone entre los nombres del lugar; sin ella, la tomaría por otro lugar", () => {
    for (const frase of ["Envío a Brisas del Golf, San Miguelito: $15.", "El envío a Brisas del Golf, San Miguelito cuesta $15."]) {
      expect(analizar(frase, ctx([...DEL_LUGAR_DE_LA_TABLA, "brisas del golf"])).graves, frase).toEqual([]);
      expect(analizar(frase, ctx(DEL_LUGAR_DE_LA_TABLA)).graves.map((g) => g.detalle), frase).toContain("costo de entrega");
    }
  });
});
