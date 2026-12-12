/**
 * Google Analytics (GA4) tras el aviso de cookies (docs/ANALITICA.md).
 *
 * El servidor solo escribe `data-dcasa-ga="<G-…>"` en `#wrapwrap` cuando: la dueña puso el ID de medición, el sitio
 * muestra el aviso de cookies, es producción, quien visita no es del personal y la página no lleva datos de la
 * persona en su dirección (`website._dcasa_analitica_html`). Sin ese atributo este archivo no hace nada: sin ID no
 * carga nada y no hay errores en la consola.
 *
 *   · Mientras la persona no acepte las cookies opcionales (la cookie `website_cookies_bar` con `optional: true`, o el
 *     evento `optionalCookiesAccepted` del aviso de Odoo) NO se descarga `gtag.js` ni se crea `gtag`.
 *   · Al aceptar: `gtag.js` se descarga UNA sola vez. Si Odoo ya puso la suya (la plantilla nativa
 *     `#tracking_code`, que aquí se quita del servidor) no se duplica: no se hace nada más.
 *   · Consentimiento por defecto: lo de anuncios (`ad_storage`, `ad_user_data`, `ad_personalization`) denegado; solo
 *     `analytics_storage` concedido, porque la persona aceptó medir las visitas. Sin señales de Google ni
 *     personalización de anuncios.
 *   · Si la persona cambia de opinión («Solo las necesarias» sin recargar), se frena la medición y se borran las
 *     cookies `_ga*`.
 *
 * Datos personales: nunca. No hay `user_id`, ni `user_data`, ni nombre, correo o celular en ningún evento. Los eventos
 * que Odoo ya manda cuando `gtag` existe (`view_item`, `add_to_cart`, `purchase`) llevan producto, precio y moneda, y
 * solo salen con las cookies aceptadas. Aquí se agregan, con los nombres estándar de GA4 (docs/SEO.md):
 *   · `begin_checkout`: «Ir a pagar» (la página /shop/checkout lleva los productos en `#dcasa-ga-datos`).
 *   · `add_to_cart` del «Agregar» de un clic de la portada y de la campaña (un formulario sin el JavaScript de Odoo;
 *     el producto va en `data-dcasa-ga-item`).
 *   · `whatsapp_click` (toque al botón de WhatsApp), sin parámetros.
 * Un evento que nace antes de que la persona acepte las cookies se guarda y sale al aceptar; si no acepta, se descarta.
 */

const ATRIBUTO = "data-dcasa-ga";
const RE_ID_MEDICION = /^G-[A-Z0-9]{4,20}$/;
const URL_GTAG = "https://www.googletagmanager.com/gtag/js?id=";
const SELECTOR_WHATSAPP = 'a[href*="wa.me/"], a[href*="api.whatsapp.com/send"], a[href^="/whatsapp"]';
const FORMULARIO_AGREGAR = 'form[action="/dcasa/carrito/agregar"]';
const EVENTOS_DE_PAGINA = ["begin_checkout"];

/** Estado de esta página (uno solo, aunque el archivo se evalúe más de una vez). */
export const estado = { id: null, cargado: false, rechazado: false, cola: [] };

/** `true` aceptó las opcionales · `false` eligió «Solo las necesarias» · `null` todavía no eligió. */
export function leerConsentimiento() {
    const encontrado = document.cookie.match(/(?:^|;\s*)website_cookies_bar=([^;]*)/);
    if (!encontrado) {
        return null;
    }
    for (const texto of [encontrado[1], decodeURIComponent(encontrado[1])]) {
        try {
            const valor = JSON.parse(texto);
            return Boolean(valor && valor.optional === true);
        } catch {
            // se prueba la otra forma
        }
    }
    return null;
}

/** ¿Ya hay una etiqueta de Google en la página (la nativa de Odoo, o la de otro código)? Entonces no se duplica. */
function hayEtiquetaDeGoogle() {
    return Boolean(
        document.getElementById("tracking_code") ||
            document.querySelector('script[src*="googletagmanager.com/gtag/js"]')
    );
}

/** ¿Este evento ya salió en esta pestaña con estos mismos datos? (`clave`: lo que lo identifica; sin ella, siempre sale). */
function yaSalio(clave) {
    if (!clave) {
        return false;
    }
    try {
        if (window.sessionStorage.getItem(clave[0]) === clave[1]) {
            return true;
        }
        window.sessionStorage.setItem(clave[0], clave[1]);
    } catch {
        // sin almacenamiento (ventana privada, bloqueado): el evento sale
    }
    return false;
}

function emitir(evento, datos, clave) {
    if (typeof window.gtag === "function" && !yaSalio(clave)) {
        window.gtag("event", evento, datos);
    }
}

/**
 * Manda un evento a Google si la persona ya aceptó; si todavía no eligió, lo guarda para cuando acepte; si no aceptó,
 * no hace nada. `clave` ([nombre, valor] en `sessionStorage`) evita repetirlo al recargar la misma página. Nunca lanza
 * un error.
 */
export function enviar(evento, datos, clave = null) {
    if (!estado.id || estado.rechazado) {
        return;
    }
    if (estado.cargado) {
        emitir(evento, datos, clave);
    } else {
        estado.cola.push([evento, datos, clave]);
    }
}

function vaciarCola() {
    for (const [evento, datos, clave] of estado.cola.splice(0)) {
        emitir(evento, datos, clave);
    }
}

/** Con el consentimiento: define `gtag`, lo configura y descarga `gtag.js`, una sola vez. */
export function activar() {
    if (estado.cargado || !estado.id || estado.rechazado) {
        return;
    }
    estado.cargado = true;
    if (hayEtiquetaDeGoogle()) {
        vaciarCola();
        return; // ya la puso otro: ni segunda descarga ni segundo `config`
    }
    window[`ga-disable-${estado.id}`] = false;
    window.dataLayer = window.dataLayer || [];
    if (typeof window.gtag !== "function") {
        window.gtag = function () {
            window.dataLayer.push(arguments);
        };
    }
    window.gtag("consent", "default", {
        ad_storage: "denied",
        ad_user_data: "denied",
        ad_personalization: "denied",
        analytics_storage: "granted",
    });
    window.gtag("js", new Date());
    window.gtag("config", estado.id, {
        allow_google_signals: false,
        allow_ad_personalization_signals: false,
    });
    const script = document.createElement("script");
    script.async = true;
    script.id = "dcasa_gtag";
    script.src = URL_GTAG + encodeURIComponent(estado.id);
    if (script.dataset.needCookiesApproval) {
        // El vigilante de terceros de Odoo (cookie_watcher.js) lee la cookie del aviso, que Odoo escribe DESPUÉS del
        // evento «aceptar»: la persona ya aceptó, así que se usa la misma vía que el vigilante usa para soltarlo.
        delete script.dataset.needCookiesApproval;
        delete script.dataset.nocookieSrc;
        script._src = URL_GTAG + encodeURIComponent(estado.id);
    }
    document.head.appendChild(script);
    vaciarCola();
}

/** Borra una cookie en esta ruta y en los dominios donde Google la pone. */
function borrarCookie(nombre) {
    const partes = window.location.hostname.split(".");
    const dominios = [""];
    for (let i = 0; i < partes.length - 1; i++) {
        dominios.push(`; domain=.${partes.slice(i).join(".")}`);
    }
    for (const dominio of dominios) {
        document.cookie = `${nombre}=; Max-Age=0; path=/${dominio}`;
    }
}

/** Borra las cookies de Google Analytics (`_ga`, `_ga_<ID>`, `_gid`, `_gat…`). */
export function borrarCookiesDeGoogle() {
    for (const par of document.cookie.split(";")) {
        const nombre = par.split("=")[0].trim();
        if (/^(_ga(_[A-Z0-9]+)?|_gid|_gat(_.*)?)$/.test(nombre)) {
            borrarCookie(nombre);
        }
    }
}

/** La persona no acepta (o se arrepiente): se frena la medición y se borra lo que Google dejó en el navegador. */
export function rechazar() {
    estado.rechazado = true;
    estado.cola.length = 0;
    if (estado.cargado && estado.id) {
        window[`ga-disable-${estado.id}`] = true;
        if (typeof window.gtag === "function") {
            window.gtag("consent", "update", { analytics_storage: "denied" });
        }
    }
    borrarCookiesDeGoogle();
}

/** Toque al botón de WhatsApp: solo si la medición está activa (nada se guarda para después). */
function alTocar(ev) {
    if (estado.cargado && !estado.rechazado && typeof window.gtag === "function" && ev.target?.closest?.(SELECTOR_WHATSAPP)) {
        window.gtag("event", "whatsapp_click", { transport_type: "beacon" });
    }
}

function numero(texto) {
    const valor = Number.parseFloat(texto);
    return Number.isFinite(valor) ? valor : 0;
}

/** «Agregar» de un clic de la portada y de la campaña: un formulario normal que lleva el producto en `data-dcasa-ga-item`. */
export function alEnviarFormulario(ev) {
    const forma = ev.target?.closest?.(FORMULARIO_AGREGAR);
    if (!forma || ev.defaultPrevented || !forma.dataset.dcasaGaItem) {
        return; // un segundo envío cancelado no suma otra unidad: tampoco otro evento
    }
    let item;
    try {
        item = JSON.parse(forma.dataset.dcasaGaItem);
    } catch {
        return;
    }
    enviar("add_to_cart", {
        currency: item.currency,
        value: Math.round(numero(item.price) * (numero(item.quantity) || 1) * 100) / 100,
        items: [item],
        // La página se cambia enseguida: sin `beacon` el evento se perdería con la navegación.
        transport_type: "beacon",
    });
}

/** Lo que la página misma dibuja: hoy, «Ir a pagar» (`begin_checkout`, con los productos del carrito). */
export function eventosDeLaPagina() {
    const nodo = document.getElementById("dcasa-ga-datos");
    if (!nodo) {
        return;
    }
    try {
        const { evento, datos } = JSON.parse(nodo.textContent);
        if (EVENTOS_DE_PAGINA.includes(evento)) {
            // Recargar o volver a «Ir a pagar» con el mismo carrito no cuenta otro inicio de pago.
            const firma = JSON.stringify([datos.value, (datos.items || []).map((i) => [i.item_id, i.quantity])]);
            enviar(evento, datos, [`dcasaGa_${evento}`, firma]);
        }
    } catch {
        // datos ilegibles: no se manda nada
    }
}

/** «Preferencias de cookies» (pie): además de lo de Meta, se borran las cookies de Google antes de recargar. */
function alPedirPreferencias(ev) {
    if (ev.target?.closest?.("a.o_dcasa_cookies_preferencias")) {
        borrarCookiesDeGoogle();
    }
}

export function iniciarAnalitica() {
    const id = document.querySelector(`[${ATRIBUTO}]`)?.getAttribute(ATRIBUTO);
    if (!id || !RE_ID_MEDICION.test(id) || estado.id) {
        return;
    }
    estado.id = id;
    document.addEventListener("optionalCookiesDenied", rechazar);
    document.addEventListener("click", alPedirPreferencias);
    document.addEventListener("click", alTocar, true);
    document.addEventListener("submit", alEnviarFormulario);
    const consentimiento = leerConsentimiento();
    if (consentimiento === true) {
        activar();
    } else if (consentimiento === false) {
        estado.rechazado = true;
    } else {
        document.addEventListener("optionalCookiesAccepted", activar);
    }
    eventosDeLaPagina();
}

if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", iniciarAnalitica, { once: true });
} else {
    iniciarAnalitica();
}
