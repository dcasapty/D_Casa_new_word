/**
 * Conversación 537 (2026-12): el modelo vio en el historial «[Vendedora] …» y contestó con una nota para sí mismo,
 * «[No responder: conversación a cargo de vendedora Angel]», que le llegó al cliente cuatro veces; en otros cinco chats la respuesta empezó
 * con «[Vendedora] …». La guardia de salida quita las notas internas y las marcas de quién habla; si no queda nada, el turno no envía nada
 * (ni el «te lo confirma una vendedora» de relleno). Lo mismo en el seguimiento.
 */
import { describe, expect, it } from "vitest";
import { analizar, separarNotasInternas, TEXTO_SIN_DATO, type ContextoRevision } from "../../src/dcasa/salvaguardas";
import { promptEstable, promptSeguimiento } from "../../src/dcasa/prompt";
import { normalizarConfig } from "../../src/config";
import { crearMundo, type Mundo } from "../helpers/mundo";

const NOTA_537 = "[No responder: conversación a cargo de vendedora Angel]";
const ctx = (): ContextoRevision => ({ preciosProducto: new Set([499]), cifrasConocidas: new Set([499]) });

describe("separarNotasInternas: lo que es para el modelo no sale", () => {
  it("la nota de la conversación 537, sola, deja el mensaje vacío", () => {
    const r = separarNotasInternas(NOTA_537);
    expect(r.texto).toBe("");
    expect(r.notas).toEqual([NOTA_537]);
  });

  it("el «[SIN RESPUESTA]» que pide el prompt también es una nota", () => {
    expect(separarNotasInternas("[SIN RESPUESTA]")).toEqual({ texto: "", notas: ["[SIN RESPUESTA]"] });
    expect(separarNotasInternas("  [sin respuesta]. ").texto).toBe("");
  });

  it("la marca de quién habla al empezar se quita y el resto sale", () => {
    expect(separarNotasInternas("[Vendedora] La cama queen está disponible.").texto).toBe("La cama queen está disponible.");
    expect(separarNotasInternas("[Vendedora · jueves, 3 de diciembre, 10:15 · hace 6 días · mensaje viejo] Hola, ¿cómo te ayudo?").texto).toBe("Hola, ¿cómo te ayudo?");
    expect(separarNotasInternas("[Asistente]: Con gusto te ayudo.").texto).toBe("Con gusto te ayudo.");
    expect(separarNotasInternas("Vendedora: Te ayudo con la cama.").texto).toBe("Te ayudo con la cama.");
  });

  it("una nota en medio o al final se quita y el resto queda limpio", () => {
    expect(separarNotasInternas("Claro, la tenemos. [Nota: el cliente ya compró antes]").texto).toBe("Claro, la tenemos.");
    expect(separarNotasInternas("Claro, la tenemos. (Nota interna: el cliente ya compró antes.)").texto).toBe("Claro, la tenemos.");
    expect(separarNotasInternas("No responder: lo atiende Angel\nHola, ¿en qué te ayudo?").texto).toBe("Hola, ¿en qué te ayudo?");
    expect(separarNotasInternas("[Sistema: el cliente está molesto] Entiendo, te ayudo.").texto).toBe("Entiendo, te ayudo.");
  });

  it("los huecos de un borrador, los enlaces y los paréntesis normales NO son notas", () => {
    for (const t of [
      "La entrega es [CONFIRMAR: entrega].",
      "[CONFIRMAR: entrega]",
      "[PENDIENTE]",
      "Mírala aquí: [Cama Queen Milán](https://dcasapty.com/shop/cama-queen-milan)",
      "La Cama Queen Milán está en $499 + ITBMS (disponible).",
      "Tenemos la cama (160 x 200 cm) en gris.",
      "Hola, ¿en qué te ayudo?",
    ]) {
      expect(separarNotasInternas(t), t).toEqual({ texto: t, notas: [] });
    }
  });

  it("analizar avisa de las notas que quitó y deja el texto vacío si no había nada más", () => {
    const solo = analizar(NOTA_537, ctx());
    expect(solo.limpio).toBe("");
    expect(solo.notasInternas).toEqual([NOTA_537]);
    expect(solo.graves).toEqual([]);
    const conTexto = analizar("[Vendedora] La Cama Queen Milán está en $499.", ctx());
    expect(conTexto.limpio).toBe("La Cama Queen Milán está en $499 + ITBMS.");
    expect(conTexto.notasInternas).toHaveLength(1);
    expect(analizar("Hola, ¿en qué te ayudo?", ctx()).notasInternas).toBeUndefined();
  });
});

describe("el turno: una nota interna nunca le llega al cliente", () => {
  it("conversación 537: la nota no sale, tampoco el «te lo confirma una vendedora», y una persona toma la pregunta", async () => {
    const m = crearMundo();
    m.guion([{ texto: NOTA_537 }]);
    await m.conversar("¿tienen la cama queen en gris?");
    expect(m.canal.textos).toEqual([]);
    expect(m.canal.textos.join("\n")).not.toContain(TEXTO_SIN_DATO);
    await m.pasar(5_000);
    // El cliente preguntaba algo: no se queda sin respuesta. Una persona del equipo lo toma, sin decirle nada al cliente.
    const pases = m.odoo.de("pasar_a_vendedora");
    expect(pases).toHaveLength(1);
    expect(String(pases[0].args.motivo)).toMatch(/nota interna/);
    expect(m.registros.some((r) => r.nivel === "warn" && r.mensaje.includes("solo una nota interna"))).toBe(true);
    expect(m.odoo.mensajes.filter((x) => x.autor === "bot")).toHaveLength(0);
  });

  it("si el cliente solo agradeció, el «[SIN RESPUESTA]» del modelo es silencio y nadie más se entera", async () => {
    const m = crearMundo();
    m.guion([{ texto: "La Cama Queen Milán es de las más pedidas. ¿Para qué cuarto la buscas?" }, { texto: "[SIN RESPUESTA]" }]);
    await m.conversar("hola, tienen la cama queen milán?");
    await m.conversar("gracias");
    expect(m.canal.textos).toHaveLength(2); // la presentación y la respuesta del primer turno
    expect(m.canal.textos.join("\n")).not.toMatch(/SIN RESPUESTA|\[/);
    await m.pasar(5_000);
    expect(m.odoo.de("pasar_a_vendedora")).toHaveLength(0);
  });

  it("con una marca de quién habla delante, sale el mensaje sin la marca", async () => {
    const m = crearMundo();
    m.guion([{ texto: "[Vendedora] Claro, te ayudo con camas queen. ¿Para qué cuarto la buscas?" }]);
    await m.conversar("tienen camas queen?");
    expect(m.canal.textos.at(-1)).toBe("Claro, te ayudo con camas queen. ¿Para qué cuarto la buscas?");
    expect(m.canal.textos.join("\n")).not.toContain("[Vendedora");
  });
});

describe("el seguimiento tampoco manda una nota interna", () => {
  async function conversacionInteresada(m: Mundo) {
    m.guion([{ texto: "Tenemos camas queen. ¿Te cuento de las medidas?" }]);
    await m.conversar("hola, quiero una cama queen");
    return m.ahora();
  }

  it("un borrador que es solo una nota se descarta y no se le escribe al cliente", async () => {
    const m = crearMundo();
    const ultimo = await conversacionInteresada(m);
    await m.pasar(5 * 3600_000);
    const antes = m.canal.textos.length;
    m.guion([{ texto: NOTA_537 }]);
    const r = await m.motor.seguimiento({ conversacion_id: 12, numero: 1, contexto: { interes: "cama queen", ultimo_mensaje_ts: new Date(ultimo).toISOString() } });
    expect(r).toMatchObject({ ok: true, resultado: "descartado" });
    expect(m.canal.textos).toHaveLength(antes);
    expect(m.odoo.hechos.at(-1)).toMatchObject({ resultado: "descartado", motivo: "el borrador del seguimiento era una nota interna" });
  });

  it("un borrador con la marca «[Vendedora]» sale sin la marca", async () => {
    const m = crearMundo();
    const ultimo = await conversacionInteresada(m);
    await m.pasar(5 * 3600_000);
    m.guion([{ texto: "[Vendedora] Hola, ¿pudiste ver la cama queen? Aquí estoy si te ayudo con las medidas." }]);
    const r = await m.motor.seguimiento({ conversacion_id: 12, numero: 1, contexto: { interes: "cama queen", ultimo_mensaje_ts: new Date(ultimo).toISOString() } });
    expect(r).toEqual({ ok: true, resultado: "enviado" });
    expect(m.canal.textos.at(-1)).toBe("Hola, ¿pudiste ver la cama queen? Aquí estoy si te ayudo con las medidas.");
  });
});

describe("el prompt lo pide", () => {
  const cfg = normalizarConfig({});
  it("regla 7: nunca notas ni marcas entre corchetes; [SIN RESPUESTA] solo tras un cierre", () => {
    const p = promptEstable(cfg);
    expect(p).toMatch(/Nunca escribas notas para ti ni marcas entre corchetes/);
    expect(p).toMatch(/escribe solo \[SIN RESPUESTA\] y el sistema no le envía nada/);
    expect(p.split("<ultimo_recordatorio>")[1]).toMatch(/nunca notas para ti ni marcas entre corchetes/);
  });
  it("el seguimiento también", () => {
    const p = promptSeguimiento(cfg, { numero: 1, interes: "cama queen", ahora: Date.UTC(2026, 11, 9, 15) });
    expect(p).toMatch(/notas para ti ni marcas entre corchetes/);
  });
});
