"""La etiqueta de venta en la pantalla de Conversaciones, en un navegador de verdad (2026-12-20): un toque en la ficha
la pone, se ve de color en la fila y la vendedora filtra por ella en «Más filtros»."""
from odoo.addons.dcasa_conversaciones.models import etapa_venta_reglas as EV
from odoo.tests import tagged

from .test_panel_interfaz import PanelUiCase


@tagged('post_install', '-at_install')
class TestEtiquetaDeVentaEnElNavegador(PanelUiCase):

    def test_un_toque_la_pone_se_ve_en_la_fila_y_se_filtra(self):
        self.datos_de_ejemplo()
        self.navegador("""
(async () => {
    await abrirConversacion("Karen");
    const boton = document.querySelector(".o_dcj_boton_ficha");
    if (boton.getAttribute("aria-expanded") !== "true") { boton.click(); }
    const opcion = await esperar(() => document.querySelector(".o_dcj_ficha .o_dcev_opcion[data-etapa=a_punto_de_pagar]"), "el menú de etiquetas");
    if (document.querySelectorAll(".o_dcj_ficha .o_dcev_opcion[data-etapa]").length !== 11) { throw new Error("faltan etiquetas en el menú"); }
    opcion.click();
    await esperar(() => document.querySelector(".o_dcj_ficha .o_dcev_opcion[data-etapa=a_punto_de_pagar]").getAttribute("aria-pressed") === "true", "la etiqueta puesta");
    await esperar(() => aqui(".o_dcj_fila", "Karen").querySelector(".o_dcev_chip[data-etapa=a_punto_de_pagar]"), "la etiqueta en la fila");
    // «Perdió interés» pide el motivo con un toque más.
    document.querySelector(".o_dcj_ficha .o_dcev_opcion[data-etapa=perdio_interes]").click();
    await esperar(() => document.querySelector(".o_dcj_ficha .o_dcev_motivo[data-motivo=no_le_interesa]"), "los motivos");
    document.querySelector(".o_dcj_ficha .o_dcev_cancelar").click();
    // El filtro de «Más filtros».
    aqui(".o_dcj_chip", "Más filtros").click();
    const filtro = await esperar(() => document.querySelector(".o_dcev_filtro"), "el filtro de etiqueta de venta");
    filtro.value = "a_punto_de_pagar";
    filtro.dispatchEvent(new Event("change", { bubbles: true }));
    await esperar(() => document.querySelectorAll(".o_dcj_fila").length === 1 && aqui(".o_dcj_fila", "Karen"), "solo Karen con el filtro");
    filtro.value = "pensativo";
    filtro.dispatchEvent(new Event("change", { bubbles: true }));
    await esperar(() => document.querySelectorAll(".o_dcj_fila").length === 0, "nadie Pensativo");
    console.log("test successful");
})();
""")
        self.karen.invalidate_recordset()
        self.assertEqual((self.karen.etapa_venta, self.karen.etapa_venta_por_id), (EV.A_PUNTO_DE_PAGAR, self.vendedora))
