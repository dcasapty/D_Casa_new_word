/**
 * Conversación 13508 (2026-12): el cliente hablaba con una vendedora y le llegó el «mañana seguimos» del tope diario del asistente. El
 * tope es de turnos del ASISTENTE: lo que el cliente escribe mientras lo atiende una persona no cuenta, el aviso del tope nunca sale
 * mientras una persona atiende, y al llegar al tope el cliente no se queda hablando solo: se le pasa a una persona del equipo.
 */
import { describe, expect, it } from "vitest";
import { TEXTO_TOPE_DIARIO, TEXTO_TOPE_DIARIO_FUERA_DE_HORARIO } from "../../src/dcasa/textos";
import { Mensajes, crearEsquema } from "../../src/motor/almacen";
import { crearMundo } from "../helpers/mundo";
import { crearSqlNode } from "../helpers/sqlNode";

describe("lo que el cliente habla con una persona no cuenta para el tope", () => {
  it("la vendedora tomó el chat: 10 mensajes después, ningún aviso del tope; al devolverlo, el asistente contesta", async () => {
    const m = crearMundo({ topeDiario: 3 });
    const g = m.guion([{ texto: "Hola, ¿en qué te ayudo?" }, { texto: "Claro, sigo yo. ¿Qué medida buscas?" }]);
    await m.conversar("hola");
    await m.motor.enviarVendedora({ texto: "Hola, soy Marisol, te atiendo yo." });
    for (let i = 0; i < 10; i++) {
      const r = await m.escribir(`pregunta ${i} para Marisol`);
      expect(r.accion).toBe("silencio");
    }
    await m.pasar(20_000);
    expect(m.canal.textos.join("\n")).not.toContain(TEXTO_TOPE_DIARIO);
    await m.motor.fijarEstado({ estado: "bot" });
    const r = await m.escribir("gracias Marisol, ahora otra cosa: busco una cama");
    expect(r.accion).toBe("en_espera");
    await m.pasar(16_000);
    expect(m.canal.textos.at(-1)).toBe("Claro, sigo yo. ¿Qué medida buscas?");
    expect(g.doGenerateCalls).toHaveLength(2);
  });

  it("si Odoo dice que una persona lo tiene (sin pausa local), el tope tampoco corre", async () => {
    const m = crearMundo({ topeDiario: 2 });
    m.guion([{ texto: "Hola." }]);
    m.odoo.estadoActual = { ...m.odoo.estadoActual, estado: "humano", bot_activo: false };
    await m.conversar("hola"); // Odoo contesta que una persona lo tiene
    for (let i = 0; i < 5; i++) expect((await m.escribir(`mensaje ${i}`)).accion).not.toBe("tope_diario");
    await m.pasar(20_000);
    expect(m.canal.textos.join("\n")).not.toContain(TEXTO_TOPE_DIARIO);
    expect(m.odoo.de("pasar_a_vendedora")).toHaveLength(0);
  });

  it("la memoria marca y no cuenta los mensajes que llegaron con una persona atendiendo", () => {
    const sql = crearSqlNode();
    crearEsquema(sql);
    crearEsquema(sql); // idempotente
    const msj = new Mensajes(sql);
    msj.insertar({ id_mensaje: "a", rol: "cliente", texto: "uno", ts: 10 });
    msj.insertar({ id_mensaje: "b", rol: "cliente", texto: "dos", ts: 20, conPersona: true });
    const c = msj.insertar({ id_mensaje: "c", rol: "cliente", texto: "tres", ts: 30 });
    expect(msj.delClienteDesde(0)).toBe(2);
    msj.marcarConPersona([c]);
    expect(msj.delClienteDesde(0)).toBe(1);
    msj.insertar({ id_mensaje: "d", rol: "vendedora", texto: "hola", ts: 40 });
    expect(msj.ultimoTsDe("vendedora")).toBe(40);
    expect(msj.ultimoTsDe("bot")).toBeNull();
  });
});

describe("al llegar al tope, sigue una persona del equipo", () => {
  it("se avisa a una persona (con el motivo), el cliente lo sabe sin promesa de hora y el asistente se calla", async () => {
    const m = crearMundo({ topeDiario: 3 });
    const g = m.guion([{ texto: "Respuesta." }]);
    for (const t of ["uno", "dos", "tres"]) await m.escribir(t);
    expect((await m.escribir("cuatro")).accion).toBe("tope_diario");
    expect(m.canal.textos).toEqual([TEXTO_TOPE_DIARIO]);
    await m.pasar(5_000);
    const pases = m.odoo.de("pasar_a_vendedora");
    expect(pases).toHaveLength(1);
    expect(String(pases[0].args.motivo)).toMatch(/tope diario del asistente \(3 en 24 horas\)/);
    // El aviso queda en el historial de Odoo como un mensaje del asistente.
    expect(m.odoo.mensajes.filter((x) => x.autor === "bot").map((x) => x.texto)).toContain(TEXTO_TOPE_DIARIO);
    expect((await m.escribir("cinco")).accion).toBe("silencio");
    expect(g.doGenerateCalls).toHaveLength(0);
  });

  it("fuera del horario, el aviso dice que le escriben cuando abramos", async () => {
    const m = crearMundo({ topeDiario: 2 });
    m.guion([{ texto: "Respuesta." }]);
    m.odoo.estadoActual = { ...m.odoo.estadoActual, dentro_de_horario: false };
    await m.escribir("uno");
    await m.pasar(1_000); // Odoo ya dijo que está fuera de horario
    m.canal.textos.length = 0;
    await m.escribir("dos");
    expect((await m.escribir("tres")).accion).toBe("tope_diario");
    expect(m.canal.textos.at(-1)).toBe(TEXTO_TOPE_DIARIO_FUERA_DE_HORARIO);
  });

  it("un «ok» después del aviso del tope no se contesta aunque el chat vuelva al asistente sin que nadie escriba", async () => {
    const m = crearMundo({ topeDiario: 2 });
    const g = m.guion([{ texto: "no debería salir" }]);
    await m.escribir("uno");
    await m.escribir("dos");
    expect((await m.escribir("tres")).accion).toBe("tope_diario");
    await m.pasar(5_000);
    m.odoo.estadoActual = { ...m.odoo.estadoActual, estado: "bot", bot_activo: true };
    await m.motor.fijarEstado({ estado: "bot" });
    const salidas = m.canal.textos.length;
    await m.conversar("ok");
    expect(m.canal.textos).toHaveLength(salidas);
    expect(g.doGenerateCalls).toHaveLength(0);
  });
});
