from .test_agentes_navegador import AYUDAS, TestAgentesEnElNavegador as T

CODIGO = """
(async () => {
""" + AYUDAS + """
await abierta();
const q = (s) => document.querySelector(s);
const info = (e) => { if (!e) return null; const c = getComputedStyle(e); return {cls: e.className.toString().slice(0,60), bg: c.backgroundColor, borde: c.borderTopWidth + ' ' + c.borderTopStyle + ' ' + c.borderTopColor, radio: c.borderTopLeftRadius, pad: c.padding, w: Math.round(e.getBoundingClientRect().width)}; };
const salida = {
 vista: info(q('.o_form_view.o_dcasa_agentes_panel')),
 contenido: info(q('.o_form_view.o_dcasa_agentes_panel .o_content')),
 hoja_bg: info(q('.o_form_view.o_dcasa_agentes_panel .o_form_sheet_bg')),
 hoja: info(q('.o_form_view.o_dcasa_agentes_panel .o_form_sheet')),
 accion: info(q('.o_action')),
};
await pulsar(document, "Crear agente");
await esperar(() => q(".modal .o_form_view"), "modal");
await espera(400);
salida.modal_content = info(q('.modal-content'));
salida.modal_body = info(q('.modal-body'));
salida.modal_vista = info(q('.modal .o_form_view'));
salida.modal_hoja_bg = info(q('.modal .o_form_sheet_bg'));
salida.modal_hoja = info(q('.modal .o_form_sheet'));
salida.modal_contenido = info(q('.modal .o_content'));
return JSON.stringify(salida, null, 1);
})()
"""


def test_dbg(self):
    for noche in (False, True):
        with self._chrome(1366, 800, noche=noche) as browser:
            self._abrir(browser)
            self._logger.warning('DBG noche=%s %s', noche, self._js(browser, CODIGO))


T.test_dbg = test_dbg
