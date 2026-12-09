/**
 * Conversación 836 (2026-12): a cada «Ok» del cliente Juan contestaba «quedas con Zaideth», sin haber pasado la conversación a nadie, y el
 * cliente volvía a decir «Ok». Cuatro arreglos:
 *   1. el modelo ve CUÁNDO escribió cada mensaje una persona del equipo (y si es viejo);
 *   2. el contexto del chat dice quién atiende ahora (él, si el sistema lo deja contestar);
 *   3. un «ok», «gracias» o un emoji después de la despedida de Juan (o de su pase a una persona) no se contesta;
 *   4. decir que una persona atiende o va a escribir solo vale si en ese turno se llamó a pasar_a_vendedora.
 */
import { describe, expect, it } from "vitest";
import { esAcuseSuelto, esCierreDeJuan } from "../../src/dcasa/intencion";
import { contextoDelChat, haceCuanto, marcaDeVendedora, promptEstable } from "../../src/dcasa/prompt";
import { analizar, detectarPaseSinHerramienta, notaDeCorreccion, type ContextoRevision } from "../../src/dcasa/salvaguardas";
import { normalizarConfig } from "../../src/config";
import { crearMundo } from "../helpers/mundo";

const PANAMA = "America/Panama";
const cfg = normalizarConfig({});

describe("1. los mensajes de una persona del equipo llevan el día y la hora", () => {
  it("marca con la hora de Panamá, hace cuánto y si es viejo", () => {
    const ts = Date.UTC(2026, 11, 3, 15, 15); // jueves 3 de diciembre, 10:15 en Panamá
    expect(marcaDeVendedora(ts, ts + 10 * 60_000, PANAMA)).toBe("[Vendedora · jueves, 3 de diciembre, 10:15 · hace 10 minutos]");
    expect(marcaDeVendedora(ts, ts + 6 * 86_400_000, PANAMA)).toBe("[Vendedora · jueves, 3 de diciembre, 10:15 · hace 6 días · mensaje viejo]");
    expect(marcaDeVendedora(ts, ts + 4 * 3600_000, PANAMA)).toContain("hace 4 horas · mensaje viejo]");
  });

  it("hace cuánto, en palabras", () => {
    expect(haceCuanto(30_000)).toBe("hace un momento");
    expect(haceCuanto(3600_000)).toBe("hace 1 hora");
    expect(haceCuanto(86_400_000)).toBe("hace 1 día");
  });

  it("en el turno, un mensaje de la vendedora de hace días llega marcado como viejo", async () => {
    const m = crearMundo();
    const g = m.guion([{ texto: "Hola." }, { texto: "Claro, te ayudo con la cama. ¿Qué medida buscas?" }]);
    await m.conversar("hola");
    await m.motor.enviarVendedora({ texto: "Quedas conmigo, soy Zaideth." });
    await m.pasar(4 * 86_400_000);
    await m.motor.fijarEstado({ estado: "bot" });
    await m.conversar("buenas, sigo interesado en la cama");
    const visto = g.prompts().at(-1)!;
    expect(visto).toMatch(/\[Vendedora · viernes, 9 de octubre, 10:00 · hace 4 días · mensaje viejo\] Quedas conmigo, soy Zaideth\./);
  });
});

describe("2. el contexto dice quién atiende ahora", () => {
  const base = { canal: "whatsapp_cloud" as const, ahora: Date.UTC(2026, 11, 9, 15), presentacionEnviada: false };

  it("tú, y lo último de una persona del equipo es de antes", () => {
    const c = contextoDelChat(cfg, { ...base, atencion: { ultimaPersonaTs: Date.UTC(2026, 11, 3, 15, 15) } });
    expect(c).toContain("Quién atiende este chat ahora: tú. Ninguna persona del equipo lo tiene en este momento");
    expect(c).toContain("Lo último que escribió una persona del equipo en este chat fue el jueves, 3 de diciembre, 10:15 (hace 5 días)");
    expect(c).toMatch(/salvo que en esta misma respuesta llames a pasar_a_vendedora/);
  });

  it("sin mensajes de una persona, solo que atiende él; sin el dato, nada", () => {
    const c = contextoDelChat(cfg, { ...base, atencion: { ultimaPersonaTs: null } });
    expect(c).toContain("Quién atiende este chat ahora: tú.");
    expect(c).not.toContain("Lo último que escribió una persona");
    expect(contextoDelChat(cfg, base)).not.toContain("Quién atiende");
  });

  it("el turno lo manda al modelo", async () => {
    const m = crearMundo();
    const g = m.guion([{ texto: "Hola, ¿en qué te ayudo?" }]);
    await m.conversar("hola");
    expect(g.prompts().at(-1)).toContain("Quién atiende este chat ahora: tú.");
  });
});

describe("3. un «ok» después de la despedida no se contesta", () => {
  it("qué es un acuse suelto", () => {
    for (const t of ["ok", "Ok", "OK 👍", "okkk", "okey", "gracias", "Muchas gracias!", "listo", "vale", "dale gracias", "ok gracias", "👍", "🙏🏽", "(el cliente mandó un sticker)", "perfecto, gracias", "si", "Amén, bendiciones"]) {
      expect(esAcuseSuelto(t), t).toBe(true);
    }
    for (const t of ["", "ok?", "¿ok?", "ok y cuánto cuesta?", "ok, quiero la queen", "gracias, y el envío a Arraiján", "quiero la cama", "hola", "persona", "no", "...?"]) {
      expect(esAcuseSuelto(t), t).toBe(false);
    }
  });

  it("qué es un cierre de Juan: se despide o pasa a una persona, sin preguntar ni ofrecer", () => {
    for (const t of [
      "Listo, ya avisé a una vendedora para que te atienda por aquí. Ella te escribe en cuanto pueda.",
      "Con gusto, que tengas buen día.",
      "Te paso con una persona del equipo para seguir; en un momento te escriben por aquí.",
      "La Cama Queen Milán está disponible. Con gusto te ayudo.",
      "Gracias a ti.",
    ]) {
      expect(esCierreDeJuan(t), t).toBe(true);
    }
    for (const t of [
      "¿Quieres que te pase con una vendedora?",
      "Ese dato te lo confirma una vendedora. Si quieres, le paso tu consulta.",
      "La Cama Queen Milán está en $499 + ITBMS.",
      "Con gusto. La Cama Queen Milán está disponible.",
      "Con gusto te ayudo, ¿qué medida buscas?",
    ]) {
      expect(esCierreDeJuan(t), t).toBe(false);
    }
  });

  it("después de la despedida, «Ok» no gasta IA ni manda nada; una pregunta sí se contesta", async () => {
    const m = crearMundo();
    const g = m.guion([{ texto: "Con gusto, que tengas buen día." }, { texto: "Claro. ¿Es la queen o la king?" }]);
    await m.conversar("gracias por la info");
    const salidas = m.canal.textos.length;
    await m.conversar("Ok");
    await m.conversar("👍");
    expect(g.doGenerateCalls).toHaveLength(1);
    expect(m.canal.textos).toHaveLength(salidas);
    expect(m.registros.some((r) => r.mensaje.includes("solo confirmó después de la despedida"))).toBe(true);
    // Lo que escribió queda en Odoo igual.
    await m.pasar(2_000);
    expect(m.odoo.mensajes.filter((x) => x.autor === "cliente").map((x) => x.texto)).toEqual(expect.arrayContaining(["Ok", "👍"]));
    await m.conversar("ok, y cuánto cuesta la cama milán?");
    expect(g.doGenerateCalls).toHaveLength(2);
    expect(m.canal.textos.at(-1)).toBe("Claro. ¿Es la queen o la king?");
  });

  it("después de pasar a una persona (y aunque se la devuelvan sin que escriba), «ok» no repite el pase", async () => {
    const m = crearMundo();
    const g = m.guion([{ texto: "No debería salir." }]);
    await m.conversar("quiero hablar con una persona");
    expect(m.odoo.de("pasar_a_vendedora")).toHaveLength(1);
    m.odoo.estadoActual = { ...m.odoo.estadoActual, estado: "bot", bot_activo: true };
    await m.motor.fijarEstado({ estado: "bot" });
    const salidas = m.canal.textos.length;
    await m.conversar("ok");
    expect(g.doGenerateCalls).toHaveLength(0);
    expect(m.canal.textos).toHaveLength(salidas);
  });

  it("si lo último lo escribió una vendedora, el «ok» se atiende como siempre", async () => {
    const m = crearMundo();
    const g = m.guion([{ texto: "Con gusto, que tengas buen día." }, { texto: "Perfecto. ¿Te ayudo con algo más?" }]);
    await m.conversar("gracias");
    await m.motor.enviarVendedora({ texto: "Te espero el sábado en la tienda." });
    await m.motor.fijarEstado({ estado: "bot" });
    await m.conversar("ok");
    expect(g.doGenerateCalls).toHaveLength(2);
  });

  it("si Juan preguntó algo, el «sí» es una respuesta y se contesta", async () => {
    const m = crearMundo();
    const g = m.guion([{ texto: "¿Quieres que te mande la cotización?" }, { texto: "Listo." }]);
    await m.conversar("me interesa la cama queen");
    await m.conversar("si");
    expect(g.doGenerateCalls).toHaveLength(2);
  });
});

describe("4. «quedas con…» solo si se pasó la conversación con la herramienta", () => {
  it("lo que promete un pase", () => {
    for (const t of [
      "Listo, quedas con Zaideth.",
      "Perfecto, quedas con una vendedora.",
      "Una vendedora te escribe en un momento.",
      "Ya le pasé tu consulta a una vendedora.",
      "En un momento te escriben por aquí.",
      "Zaideth te atiende por aquí.",
      "Te atiende Marisol.",
      "Ya avisé a una vendedora.",
      "A salesperson will contact you shortly.",
    ]) {
      expect(detectarPaseSinHerramienta(t), t).not.toEqual([]);
    }
  });

  it("lo que no lo promete: ofertas, preguntas, la tienda y lo de siempre", () => {
    for (const t of [
      "Ese dato te lo confirma una vendedora. Si quieres, le paso tu consulta.",
      "¿Quieres que te pase con una vendedora?",
      "Si prefieres, te paso con una vendedora.",
      "En la tienda te atiende una vendedora con gusto.",
      "Te quedas con la queen entonces.",
      "Hola, soy Juan de D'CASA.",
      "Aquí te atiendo yo.",
      "Una vendedora te confirma el día de la entrega.",
      "Claro, te ayudo con la cama.",
    ]) {
      expect(detectarPaseSinHerramienta(t), t).toEqual([]);
    }
  });

  it("la guardia solo lo mira con paseHecho = false (sin la llave, como la tienda o «Sugerir», nada cambia)", () => {
    const base: ContextoRevision = { preciosProducto: new Set(), cifrasConocidas: new Set() };
    expect(analizar("Listo, quedas con Zaideth.", { ...base, paseHecho: false }).graves.map((g) => g.tipo)).toEqual(["pase_sin_herramienta"]);
    expect(analizar("Listo, quedas con Zaideth.", { ...base, paseHecho: true }).graves).toEqual([]);
    expect(analizar("Listo, quedas con Zaideth.", base).graves).toEqual([]);
    expect(notaDeCorreccion([{ tipo: "pase_sin_herramienta", detalle: "quedas con Zaideth" }])).toMatch(/sin haber llamado a pasar_a_vendedora/);
  });

  it("en el turno: sin la herramienta, el modelo reescribe; lo que llega al cliente no promete a nadie", async () => {
    const m = crearMundo();
    const g = m.guion([{ texto: "Ok, quedas con Zaideth, ella te escribe." }, { texto: "Aquí sigo para ayudarte. ¿Qué medida de cama buscas?" }]);
    await m.conversar("ok");
    expect(g.doGenerateCalls).toHaveLength(2);
    expect(g.prompts().at(-1)).toMatch(/<correccion>[\s\S]*pasar_a_vendedora/);
    expect(m.canal.textos.join("\n")).not.toMatch(/Zaideth|te escribe/);
    expect(m.canal.textos.at(-1)).toBe("Aquí sigo para ayudarte. ¿Qué medida de cama buscas?");
  });

  it("con la herramienta, el texto de Odoo sale tal cual", async () => {
    const m = crearMundo();
    m.guion([{ llamadas: [{ nombre: "pasar_a_vendedora", args: { motivo: "Quiere seguir con la compra." } }] }, { texto: "Listo, ya avisé a una vendedora. Te escribe por aquí en unos minutos." }]);
    await m.conversar("quiero comprar la cama, cómo hago?");
    expect(m.canal.textos.at(-1)).toBe("Listo, ya avisé a una vendedora. Te escribe por aquí en unos minutos.");
  });

  it("el prompt lo dice: pasar a una persona es SOLO llamar a pasar_a_vendedora", () => {
    const p = promptEstable(cfg);
    expect(p).toMatch(/Pasar el chat a una persona es SOLO llamar a pasar_a_vendedora/);
    expect(p).toMatch(/Nunca digas que una persona lo está atendiendo, que «queda con» alguien/);
    expect(p.split("<ultimo_recordatorio>")[1]).toMatch(/que una persona te atiende o te va a escribir, solo si llamaste a pasar_a_vendedora/);
  });
});
