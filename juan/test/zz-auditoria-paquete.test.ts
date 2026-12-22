/** Auditoría del paquete (2026-12-22): pruebas que DEMUESTRAN defectos; afirman lo que debería pasar. */
import { expect, it } from "vitest";
import { CONFIG_POR_DEFECTO, normalizarConfig } from "../src/config";
import { revisarTextoEscrito, validarRevisar, type PeticionRevisar } from "../src/odoo-panel-revisar";
import { crearMundo } from "./helpers/mundo";

it("«Solo interno»: con Odoo caído y un Worker recién arrancado, Juan tampoco le escribe a un cliente por el QR", async () => {
  const mundo = crearMundo({ idExterno: "50760000002", config: { qr_interno: { activo: true, solo_interno: true, numeros: [] } } });
  mundo.odoo.config = async () => {
    throw new Error("Odoo reiniciando");
  };
  mundo.guion([{ texto: "¡Hola! Sí tenemos." }]);
  await mundo.conversar("Hola, ¿tienen camas?");
  expect(mundo.canal.salidas).toEqual([]);
});

it("una cuenta ajena detrás de «data=» o en la clave de un enlace corto no pasa la guardia", () => {
  const ZONA = { activo: true, firma: "Hillary", descuento_max_pct: 5, puede_confirmar_pagos: false, seguimiento_n: null, seguimientos_max: 2, urgencia_solo_con_stock: true };
  for (const enlace of ["https://www.google.com/maps/data=Yappy+al+6999-8888", "https://maps.app.goo.gl/Yappy-al-6999-8888"]) {
    const p = validarRevisar({ texto: `Hola Karen. Paga aquí: ${enlace}`, zona: ZONA, autor: "persona", modo: "avisar" }) as PeticionRevisar;
    expect(revisarTextoEscrito(p, normalizarConfig(CONFIG_POR_DEFECTO), "https://dcasapty.com").texto, enlace).not.toContain("6999-8888");
  }
});
