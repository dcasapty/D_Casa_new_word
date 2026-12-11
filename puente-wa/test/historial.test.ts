import { describe, expect, it } from "vitest";
import { TIPO_HISTORIAL, crearFiltroDeHistorial } from "../contenedor/lib/historial.mjs";

describe("filtro de historial (reconexión liviana)", () => {
  it("baja solo lo chico y necesario; nunca las conversaciones viejas", () => {
    const filtro = crearFiltroDeHistorial(undefined);
    const si = Object.entries(TIPO_HISTORIAL).filter(([, n]) => filtro({ syncType: n })).map(([k]) => k);
    expect(si.sort()).toEqual(["INITIAL_BOOTSTRAP", "NON_BLOCKING_DATA", "PUSH_NAME"]);
    expect(filtro({ syncType: null })).toBe(false);
  });

  it("usa los números del proto de Baileys cuando viene", () => {
    const proto = { HistorySync: { HistorySyncType: { INITIAL_BOOTSTRAP: 10, PUSH_NAME: 14, NON_BLOCKING_DATA: 15, RECENT: 13 } } };
    const filtro = crearFiltroDeHistorial(proto);
    expect(filtro({ syncType: 10 })).toBe(true);
    expect(filtro({ syncType: 13 })).toBe(false);
  });
});
