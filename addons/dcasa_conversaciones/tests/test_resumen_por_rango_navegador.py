"""El Resumen por rango en un navegador de verdad (Chromium): los botones de periodo, «Elegir un mes», «Desde / Hasta» y el
tope de un año, el gráfico de barras (una barra por día, el globo, el teclado), la tabla con los mismos datos y los totales,
la comparación con el periodo anterior, que el periodo elegido se recuerda y que en el celular (390 px) nada se sale de
la pantalla (2026-12-11)."""
from datetime import timedelta

from odoo.tests import tagged

from .test_panel_interfaz import ACCION_RESUMEN, GERENTE, PanelUiCase


@tagged('post_install', '-at_install')
class TestResumenPorRangoEnElNavegador(PanelUiCase):

    def hoy(self):
        return self.env['dcasa.juan.panel']._ahora_local().date()

    def test_periodos_grafico_tabla_y_totales(self):
        self.datos_de_ejemplo()
        hace_400 = self.hoy() - timedelta(days=400)
        self.navegador("""
(async () => {
    await esperar(() => document.querySelector(".o_dcj_r_serie .o_dcj_r_barra"), "el gráfico");
    const botones = () => [...document.querySelectorAll(".o_dcj_r_periodo .o_dcj_p_segmento button")];
    const nombres = botones().map((b) => b.textContent.trim());
    if (nombres.join("|") !== "Hoy|Ayer|7 días|30 días|90 días|12 meses|Este mes|Mes pasado|Elegir un mes|Desde / Hasta") { throw new Error("botones de periodo: " + nombres.join("|")); }
    const boton = (texto) => botones().find((b) => b.textContent.trim() === texto);
    const barras = () => document.querySelectorAll(".o_dcj_r_banda").length;
    const filas = () => document.querySelectorAll(".o_dcj_r_tabla tbody tr").length;
    const valorDe = (titulo) => aqui(".o_dcj_p_dato", titulo).querySelector(".o_dcj_p_valor").textContent.replace(/[^0-9]/g, "");
    // Hoy: un solo día; con las tarjetas de siempre (7) y la comparación con el día anterior.
    if (barras() !== 1 || filas() !== 1) { throw new Error("hoy es un día: " + barras() + " barras y " + filas() + " filas"); }
    if (document.querySelectorAll(".o_dcj_p_dato").length !== 7) { throw new Error("las siete tarjetas de siempre"); }
    if (!document.querySelector(".o_dcj_r_cambio")) { throw new Error("falta la comparación con el periodo anterior"); }
    if (!/sin datos antes|% que el periodo anterior/.test(aqui(".o_dcj_p_dato", "Mensajes").textContent)) { throw new Error("la tarjeta de mensajes no compara"); }
    if (!aqui(".o_dcj_r_viendo", "Viendo")) { throw new Error("falta decir qué días se ven"); }

    // 7 días: siete barras, siete filas y un total que es el de la tarjeta.
    boton("7 días").click();
    await esperar(() => barras() === 7 && filas() === 7, "siete días");
    if (boton("7 días").getAttribute("aria-pressed") !== "true") { throw new Error("el periodo elegido debe verse marcado"); }
    const total = document.querySelector(".o_dcj_r_tabla tfoot td strong").textContent.replace(/[^0-9]/g, "");
    if (total !== valorDe("Mensajes") || Number(total) < 5) { throw new Error("el total de la tabla (" + total + ") es el de la tarjeta (" + valorDe("Mensajes") + ")"); }
    // Los días sin nada siguen ahí, en cero (no desaparecen): hay 7 casilleros aunque solo hoy tenga mensajes.
    const ceros = [...document.querySelectorAll(".o_dcj_r_barra.o_cero")].length;
    if (ceros < 5) { throw new Error("los días sin mensajes se ven como cero (rayita gris): " + ceros); }

    // Las métricas: una por vez y con su título; la Zona no aparece (no es de Gerencia).
    const metricas = [...document.querySelectorAll(".o_dcj_r_metrica")].map((b) => b.textContent.trim());
    if (metricas.includes("Facturado por la Zona")) { throw new Error("la Zona de Ataque es solo de Gerencia"); }
    for (const nombre of ["Clientes únicos", "Resueltas sin una persona", "Facturado por el asistente", "Total facturado", "Mensajes"]) {
        [...document.querySelectorAll(".o_dcj_r_metrica")].find((b) => b.textContent.trim() === nombre).click();
        await esperar(() => document.querySelector(".o_dcj_r_grafico_titulo").textContent === nombre + " por día", "el título «" + nombre + "»");
    }
    // El globo al pasar el mouse: el día y el valor de esa barra (los mismos de la tabla).
    const area = document.querySelector(".o_dcj_r_area");
    const caja = area.getBoundingClientRect();
    area.dispatchEvent(new PointerEvent("pointermove", { clientX: caja.right - 4, clientY: caja.top + 30, bubbles: true, pointerType: "mouse" }));
    const globo = await esperar(() => document.querySelector(".o_dcj_r_globo"), "el globo con el día y el valor");
    const ultima = document.querySelector(".o_dcj_r_tabla tbody tr:last-child");
    if (!globo.textContent.includes(ultima.querySelector("td").textContent.trim())) { throw new Error("el globo dice " + globo.textContent + " y la tabla " + ultima.textContent); }
    area.dispatchEvent(new PointerEvent("pointerleave", { bubbles: true, pointerType: "mouse" }));
    await esperar(() => !document.querySelector(".o_dcj_r_globo"), "que el globo se quite al salir");
    // El teclado recorre las barras.
    area.focus();
    tecla(area, "ArrowLeft");
    await esperar(() => document.querySelector(".o_dcj_r_globo"), "el globo con el teclado");
    tecla(area, "Escape");
    await esperar(() => !document.querySelector(".o_dcj_r_globo"), "que Esc quite el globo");

    // Ayer, este mes y el mes pasado.
    boton("Ayer").click();
    await esperar(() => barras() === 1 && /^Del|^\\d/.test(document.querySelector(".o_dcj_r_viendo strong").textContent) && boton("Ayer").getAttribute("aria-pressed") === "true", "ayer");
    boton("Mes pasado").click();
    await esperar(() => barras() >= 28 && barras() <= 31 && filas() === barras(), "el mes pasado completo, un día por barra");

    // Elegir un mes: aparece la lista y cada mes trae sus días.
    boton("Elegir un mes").click();
    const mes = await esperar(() => document.querySelector(".o_dcj_r_mes"), "la lista de meses");
    await esperar(() => mes.options.length === 24, "los 24 meses");
    mes.value = mes.options[3].value;
    mes.dispatchEvent(new Event("change", { bubbles: true }));
    await esperar(() => barras() >= 28 && barras() <= 31, "los días de otro mes");

    // Desde / Hasta, con el tope de un año.
    boton("Desde / Hasta").click();
    const desde = await esperar(() => document.querySelector(".o_dcj_r_desde"), "el campo «Desde»");
    const hasta = document.querySelector(".o_dcj_r_hasta");
    await escribir(desde, "__DESDE_BUENO__");
    await escribir(hasta, "__HASTA_BUENO__");
    desde.dispatchEvent(new Event("change", { bubbles: true }));
    await esperar(() => barras() === 3 && filas() === 3, "tres días de un rango");
    await escribir(desde, "__HACE_400__");
    desde.dispatchEvent(new Event("change", { bubbles: true }));
    const aviso = await esperar(() => document.querySelector(".o_dcj_r_aviso"), "el aviso del tope");
    if (!aviso.textContent.includes("366 días")) { throw new Error("el aviso debe decir el tope: " + aviso.textContent); }
    if (barras() !== 3) { throw new Error("con un periodo que no sirve se queda lo que ya se veía"); }
    // Un año de «Desde» a hoy sí cabe, y como pasa de 62 días la barra es un mes.
    await escribir(desde, "__HACE_365__");
    desde.dispatchEvent(new Event("change", { bubbles: true }));
    await esperar(() => !document.querySelector(".o_dcj_r_aviso") && barras() >= 12 && barras() <= 13, "un año por meses");
    if (!document.querySelector(".o_dcj_r_serie h2").textContent.includes("Mes por mes")) { throw new Error("de más de 62 días es mes por mes"); }

    // Lo elegido se recuerda: ir a Reparto y volver deja el mismo periodo.
    boton("30 días").click();
    await esperar(() => barras() === 30 && boton("30 días").getAttribute("aria-pressed") === "true", "treinta días");
    aqui(".o_dcj_p_nav_boton", "Reparto").click();
    await esperar(() => document.querySelector(".o_dcj_reparto"), "la pantalla de Reparto");
    aqui(".o_dcj_p_nav_boton", "Resumen").click();
    await esperar(() => document.querySelector(".o_dcj_r_serie") && boton("30 días") && boton("30 días").getAttribute("aria-pressed") === "true", "que Resumen recuerde los 30 días");
    console.log("test successful");
})().catch((e) => console.error(e.message || e));
""".replace('__DESDE_BUENO__', str(self.hoy() - timedelta(days=2)))
           .replace('__HASTA_BUENO__', str(self.hoy()))
           .replace('__HACE_400__', str(hace_400))
           .replace('__HACE_365__', str(self.hoy() - timedelta(days=364))), url=ACCION_RESUMEN)

    def test_gerencia_ve_lo_mismo_mas_por_persona(self):
        self.datos_de_ejemplo()
        self.navegador("""
(async () => {
    await esperar(() => document.querySelector(".o_dcj_r_serie .o_dcj_r_barra"), "el gráfico");
    [...document.querySelectorAll(".o_dcj_r_periodo .o_dcj_p_segmento button")].find((b) => b.textContent.trim() === "30 días").click();
    await esperar(() => document.querySelectorAll(".o_dcj_r_banda").length === 30, "treinta barras");
    await esperar(() => document.querySelector(".o_dcj_p_personas"), "«Por persona» sigue siendo de Gerencia, y con el mismo periodo");
    if (document.querySelectorAll(".o_dcj_p_tasas tbody tr").length !== 5) { throw new Error("la tabla de la tasa de cierre sigue con sus cinco periodos"); }
    console.log("test successful");
})().catch((e) => console.error(e.message || e));
""", url=ACCION_RESUMEN, login=GERENTE)


@tagged('post_install', '-at_install')
class TestResumenPorRangoEnElCelular(PanelUiCase):
    """390 px: la página no se desliza de lado (la tabla sí, dentro de su caja), los botones miden 44 px y el gráfico se
    toca con el dedo."""
    browser_size = '390x844'
    touch_enabled = True

    def test_el_resumen_por_rango_cabe_en_el_celular(self):
        self.datos_de_ejemplo()
        self.navegador("""
(async () => {
    if (window.innerWidth !== 390) { throw new Error("el celular debe medir 390 px y mide " + window.innerWidth); }
    await esperar(() => document.querySelector(".o_dcj_r_serie .o_dcj_r_barra"), "el gráfico");
    const botones = () => [...document.querySelectorAll(".o_dcj_r_periodo .o_dcj_p_segmento button")];
    botones().find((b) => b.textContent.trim() === "30 días").click();
    await esperar(() => document.querySelectorAll(".o_dcj_r_banda").length === 30, "treinta barras");
    await pausa(300);
    const sinDesborde = (donde) => {
        if (document.documentElement.scrollWidth > window.innerWidth + 1) { throw new Error("desborde horizontal " + donde + ": " + document.documentElement.scrollWidth); }
    };
    sinDesborde("con el gráfico y la tabla");
    // La tabla se desliza dentro de su caja, no la página.
    const caja = document.querySelector(".o_dcj_r_tabla_caja");
    if (caja.scrollWidth <= caja.clientWidth) { throw new Error("la tabla de nueve columnas debe deslizarse dentro de su caja"); }
    if (caja.getBoundingClientRect().right > window.innerWidth + 1) { throw new Error("la caja de la tabla se sale de la pantalla"); }
    // Botones de 44 px (los de periodo y los de la métrica) y campos.
    const chicos = [...document.querySelectorAll(".o_dcj_p button")].filter((b) => !b.classList.contains("o_dcj_enlace"))
        .filter((b) => { const r = b.getBoundingClientRect(); return r.width > 0 && (r.height < 43.5 || r.width < 43.5); })
        .map((b) => b.textContent.trim() + " " + Math.round(b.getBoundingClientRect().width) + "x" + Math.round(b.getBoundingClientRect().height));
    if (chicos.length) { throw new Error("botones de menos de 44 px: " + chicos.join(" | ")); }
    // Elegir un mes y Desde / Hasta no desbordan.
    botones().find((b) => b.textContent.trim() === "Desde / Hasta").click();
    const desde = await esperar(() => document.querySelector(".o_dcj_r_desde"), "el campo «Desde»");
    if (desde.getBoundingClientRect().height < 43.5 || desde.getBoundingClientRect().right > window.innerWidth) { throw new Error("el campo «Desde» no cabe o mide menos de 44 px"); }
    await pausa(300);
    sinDesborde("con «Desde / Hasta»");
    botones().find((b) => b.textContent.trim() === "30 días").click();
    await esperar(() => document.querySelectorAll(".o_dcj_r_banda").length === 30 && !document.querySelector(".o_dcj_r_recargando"), "treinta barras otra vez, ya cargadas");
    await pausa(300);
    // Un toque en el gráfico muestra el globo, sin salirse por los lados.
    const area = document.querySelector(".o_dcj_r_area");
    area.scrollIntoView();
    const r = area.getBoundingClientRect();
    area.dispatchEvent(new PointerEvent("pointerdown", { clientX: r.left + r.width * 0.9, clientY: r.top + 40, bubbles: true, pointerType: "touch" }));
    const globo = await esperar(() => document.querySelector(".o_dcj_r_globo"), "el globo al tocar");
    const g = globo.getBoundingClientRect();
    if (g.left < -1 || g.right > window.innerWidth + 1) { throw new Error("el globo se sale de la pantalla: " + Math.round(g.left) + " a " + Math.round(g.right)); }
    await pausa(200);
    if (!document.querySelector(".o_dcj_r_globo")) { throw new Error("con el dedo, la barra se queda marcada"); }
    console.log("test successful");
})().catch((e) => console.error(e.message || e));
""", url=ACCION_RESUMEN)
