// El reloj de la prueba de integración: la escena abre el horario «todo el día», pero Odoo no deja abrirlo hasta las 24:00,
// así que el último minuto de Panamá queda fuera. Estas pruebas (sin Odoo) fijan cuándo la integración espera a la medianoche.

import { describe, expect, it, vi } from "vitest";
import { MARGEN_FIN_DE_DIA_MIN, esperarQueNoSeaElFinDelDia, msParaPasarElFinDelDia, segundosDelDiaEnPanama } from "./ayuda";

// Panamá es UTC−5 todo el año: las 23:59:00 allá son las 04:59:00 UTC del día siguiente.
const panama = (iso: string) => new Date(`${iso}-05:00`);

describe("el último minuto del día en Panamá", () => {
  it("cuenta el día con la hora de Panamá y no la del servidor", () => {
    expect(segundosDelDiaEnPanama(new Date("2027-01-01T05:00:00Z"))).toBe(0);
    expect(segundosDelDiaEnPanama(new Date("2027-01-01T04:59:59Z"))).toBe(86_399);
    expect(segundosDelDiaEnPanama(new Date("2026-12-12T17:00:00Z"))).toBe(12 * 3600);
  });

  it("a mediodía, de madrugada o recién pasada la medianoche no espera nada", () => {
    for (const hora of ["2026-12-12T12:00:00", "2026-12-12T00:00:10", "2026-12-12T03:00:00", "2026-12-12T23:50:00", "2026-12-31T00:01:00"]) {
      expect(msParaPasarElFinDelDia(panama(hora)), hora).toBe(0);
    }
  });

  it("a menos de los minutos de margen de la medianoche espera hasta pasarla (con 5 s de holgura)", () => {
    expect(msParaPasarElFinDelDia(panama("2026-12-31T23:57:00"))).toBe((180 + 5) * 1000);
    expect(msParaPasarElFinDelDia(panama("2026-12-31T23:59:00"))).toBe((60 + 5) * 1000);
    expect(msParaPasarElFinDelDia(panama("2026-12-31T23:59:59"))).toBe((1 + 5) * 1000);
    // Justo en el borde del margen todavía espera; un segundo antes, no.
    const borde = 86_400 - MARGEN_FIN_DE_DIA_MIN * 60;
    expect(msParaPasarElFinDelDia(new Date(Date.UTC(2026, 11, 31, 5, 0, 0) + borde * 1000))).toBeGreaterThan(0);
    expect(msParaPasarElFinDelDia(new Date(Date.UTC(2026, 11, 31, 5, 0, 0) + (borde - 1) * 1000))).toBe(0);
  });

  it("la espera usa el reloj que se le pasa y no duerme de más cuando no hace falta", async () => {
    const esperar = vi.fn(async () => {});
    expect(await esperarQueNoSeaElFinDelDia(() => panama("2026-12-31T12:00:00"), esperar)).toBe(0);
    expect(esperar).not.toHaveBeenCalled();
    expect(await esperarQueNoSeaElFinDelDia(() => panama("2026-12-31T23:58:30"), esperar)).toBe((90 + 5) * 1000);
    expect(esperar).toHaveBeenCalledWith((90 + 5) * 1000);
  });
});
