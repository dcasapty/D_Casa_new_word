/**
 * «Previsualiza tu cuarto» (views/templates.xml, controllers/main.py).
 *
 * Pensado primero para el celular:
 *
 *   · Elegir una cama cierra la lista y deja una línea «Elegiste X · Cambiar cama» (la lista entera, en un teléfono,
 *     son muchas pantallas). Si la cama ya viene elegida (desde la ficha), la lista llega cerrada.
 *   · El botón «Previsualizar mi cuarto» siempre se puede tocar: si falta algo, dice qué y lleva hasta ahí.
 *   · Cada mensaje aparece junto a lo que lo causó (el de la foto, junto a los botones de foto) y la pantalla baja hasta
 *     él; si el mensaje menciona WhatsApp, trae el enlace.
 *   · La espera (hasta ~2 minutos: /generar y, si la revisión lo pide, /reintentar) dice en qué va, se puede cancelar y
 *     no deja tocar lo de atrás. Si se corta la red después del primer intento, el siguiente toque retoma esa misma
 *     vista con /reintentar en vez de gastar otra.
 *   · Turnstile (si el sitio lo tiene) se resuelve antes de la espera, con la acción `previsualiza_cuarto`.
 *
 *   · En el resultado, el botón principal es «Agregar al carrito» (formulario; ver `DcasaCuartoAgregar`) y WhatsApp es
 *     secundario (la dueña, 2026-12-11).
 *
 * Nada de la foto se guarda en el navegador (ni localStorage ni el historial): solo vive en memoria hasta enviarla.
 */
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { prepararFoto, tokenCsrf } from "@dcasa_buscar_foto/js/buscar_foto";

export const RUTA = "/previsualiza-tu-cuarto";
export const ACCION_TURNSTILE = "previsualiza_cuarto";
export const TEXTO_CARGANDO = "Estamos poniendo la cama en tu cuarto…";
export const TEXTO_OTRO_INTENTO = "Un intento más para que quede bien…";
export const TEXTO_ESPERA = "Puede tardar hasta 2 minutos. Deja esta página abierta y la pantalla encendida.";
export const TEXTO_NO_ABRE = "Esa foto no la pudimos abrir. Tómala de nuevo con «Tomar una foto» o elige otra de tu galería.";
export const TEXTO_SIN_RED = "No pudimos conectarnos. Revisa tu internet y toca el botón otra vez.";
export const TEXTO_NO_AHORA = "Ahora no podemos hacerlo. Inténtalo en un momento o escríbenos por WhatsApp.";
/** Camas a la vista antes de «Ver más camas»: con todo el catálogo, el paso 2 quedaba a decenas de pantallas. */
export const CAMAS_A_LA_VISTA = 8;
export const TEXTO_NO_VERIFICA = "No pudimos confirmar que eres tú. Toca el botón otra vez.";
export const TEXTO_CANCELADO = "Cancelaste la previsualización. Si ya habíamos empezado, cuenta como una de las de hoy.";
/** Lo más que se espera cada llamada: el turno (hasta 15 s, models/cuarto.py ESPERA_TURNO_S) más el Worker (Odoo
 * corta a los 55 s) y margen; por debajo de los 100 s con que Cloudflare corta una petición. */
export const PLAZO_LLAMADA_MS = 90_000;
/** Lo más que se espera a Turnstile (si pide un toque, la persona necesita tiempo). */
export const PLAZO_TURNSTILE_MS = 60_000;

/** Las cartas que se ven con ese texto y esa medida (sin tildes ni mayúsculas). */
export function coincide(nombre, texto, medida) {
    const limpiar = (s) => (s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
    const n = limpiar(nombre);
    return (!texto || n.includes(limpiar(texto).trim())) && (!medida || n.includes(limpiar(medida)));
}

/** Lo que falta para enviar, en palabras, o "" si está todo. */
export function loQueFalta({ cama, foto, acepta }) {
    const partes = [];
    if (!cama) {
        partes.push("elegir la cama");
    }
    if (!foto) {
        partes.push("subir la foto de tu cuarto");
    }
    if (!acepta) {
        partes.push("marcar la casilla de 18 años y el uso de tu foto");
    }
    if (!partes.length) {
        return "";
    }
    const lista = partes.length === 1 ? partes[0] : `${partes.slice(0, -1).join(", ")} y ${partes.at(-1)}`;
    return `Te falta ${lista}.`;
}

/** ¿El navegador puede mostrar esa foto (base64 de JPEG, PNG o WebP)? */
export function sePuedeVer(base64) {
    return new Promise((ok) => {
        const prueba = new Image();
        prueba.onload = () => ok(prueba.naturalWidth > 0);
        prueba.onerror = () => ok(false);
        prueba.src = "data:image/jpeg;base64," + base64; // el navegador reconoce PNG y WebP aunque diga jpeg
    });
}

/** Bajar (o subir) la pantalla hasta ese elemento y dejarle el foco, sin saltos si la persona pidió menos movimiento. */
function llevarA(el, bloque = "center") {
    if (!el) {
        return;
    }
    const suave = !window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    el.scrollIntoView?.({ block: bloque, behavior: suave ? "smooth" : "auto" });
    el.focus?.({ preventScroll: true });
}

let capa = null;

/** Lo que queda detrás de la capa de espera: todo el sitio (en Odoo, #wrapwrap; si no está, #wrap). */
function fondosDeLaCapa() {
    const todo = document.getElementById("wrapwrap") || document.getElementById("wrap");
    return todo ? [todo] : [];
}

/** La capa de espera: un diálogo que tapa todo, anuncia en qué va y deja cancelar. */
export function mostrarCargando(alCancelar) {
    if (!capa) {
        capa = document.createElement("div");
        capa.className = "o_dcasa_cuarto_cargando";
        capa.setAttribute("role", "dialog");
        capa.setAttribute("aria-modal", "true");
        capa.setAttribute("aria-labelledby", "o_dcasa_cuarto_cargando_titulo");
        const caja = document.createElement("div");
        caja.className = "o_dcasa_cuarto_cargando_caja";
        const giro = document.createElement("span");
        giro.className = "o_dcasa_cuarto_giro";
        giro.setAttribute("aria-hidden", "true");
        const titulo = document.createElement("p");
        titulo.id = "o_dcasa_cuarto_cargando_titulo";
        titulo.className = "o_dcasa_cuarto_cargando_titulo";
        titulo.setAttribute("aria-live", "polite");
        const sub = document.createElement("p");
        sub.className = "o_dcasa_cuarto_cargando_sub";
        sub.textContent = TEXTO_ESPERA;
        const cancelar = document.createElement("button");
        cancelar.type = "button";
        cancelar.className = "btn btn-outline-primary o_dcasa_cuarto_cancelar";
        cancelar.textContent = "Cancelar";
        caja.append(giro, titulo, sub, cancelar);
        capa.append(caja);
    }
    capa.querySelector(".o_dcasa_cuarto_cargando_titulo").textContent = TEXTO_CARGANDO;
    capa.querySelector(".o_dcasa_cuarto_cancelar").onclick = alCancelar || null;
    capa.onkeydown = (ev) => {
        if (ev.key === "Escape" && alCancelar) {
            alCancelar();
        }
    };
    document.body.appendChild(capa);
    document.documentElement.classList.add("o_dcasa_cuarto_ocupado");
    // Todo lo de atrás (encabezado y pie incluidos, no solo el contenido) queda fuera del alcance del teclado.
    for (const fondo of fondosDeLaCapa()) {
        fondo.setAttribute("inert", "");
    }
    capa.querySelector(".o_dcasa_cuarto_cancelar").focus();
}

export function etapaCargando(texto) {
    const titulo = capa?.querySelector(".o_dcasa_cuarto_cargando_titulo");
    if (titulo) {
        titulo.textContent = texto;
    }
}

export function ocultarCargando() {
    capa?.remove();
    document.documentElement.classList.remove("o_dcasa_cuarto_ocupado");
    for (const fondo of fondosDeLaCapa()) {
        fondo.removeAttribute("inert");
    }
}

async function pedir(ruta, campos, señal) {
    const datos = new FormData();
    datos.append("csrf_token", await tokenCsrf());
    for (const [nombre, valor] of Object.entries(campos)) {
        datos.append(nombre, valor);
    }
    const plazo = new AbortController();
    const reloj = setTimeout(() => plazo.abort(), PLAZO_LLAMADA_MS);
    const cortar = () => plazo.abort();
    señal?.addEventListener("abort", cortar);
    try {
        const respuesta = await fetch(RUTA + ruta, {
            method: "POST", body: datos, credentials: "same-origin", cache: "no-store", signal: plazo.signal,
        });
        try {
            return await respuesta.json();
        } catch {
            // Llegó algo que no es nuestra respuesta (una página de error del servidor o de Cloudflare): la red sí
            // funcionó, así que no se le pide al cliente que revise su internet.
            return { estado: "no_ahora", mensaje: TEXTO_NO_AHORA };
        }
    } finally {
        clearTimeout(reloj);
        señal?.removeEventListener("abort", cortar);
    }
}

export class DcasaCuarto extends Interaction {
    static selector = ".o_dcasa_cuarto_form";
    dynamicContent = {
        ".o_dcasa_cuarto_archivo": { "t-on-change.noUpdate": this.alElegirFoto },
        ".o_dcasa_cuarto_buscar": { "t-on-input.noUpdate": this.filtrar },
        ".o_dcasa_cuarto_medida": { "t-on-click.noUpdate": this.alElegirMedida },
        ".o_dcasa_cuarto_cambiar": { "t-on-click.noUpdate": this.abrirLista },
        ".o_dcasa_cuarto_ver_mas": { "t-on-click.noUpdate": this.verTodas },
        "input[name='producto']": { "t-on-change.noUpdate": this.alElegirCama },
        "input[name='consentimiento']": { "t-on-change.noUpdate": this.alAceptar },
        ".o_dcasa_cuarto_grid": { "t-on-keydown.noUpdate": this.teclaEnLaLista },
        _root: { "t-on-submit.noUpdate": this.alEnviar },
        _window: { "t-on-pageshow.noUpdate": this.alVolver },
    };

    setup() {
        this.foto = null;
        this.desde = this.el.dataset.desde || "";
        this.medida = "";
        this.ocupado = false;
        this.pendiente = ""; // la clave de una vista que quedó a medias (se cortó la red antes del segundo intento)
        this.control = null;
        this.cancelado = false;
        this.todas = false; // ¿ya pidió ver todas las camas?
        this.porFlechas = false; // ¿la cama se marcó recorriendo con flechas? (no cierra la lista)
    }

    start() {
        // Volver atrás desde el resultado: el navegador deja marcada la cama; se muestra el resumen, no la lista.
        const marcada = this.el.querySelector("input[name='producto']:checked");
        if (marcada && this.el.querySelector(".o_dcasa_cuarto_elegida")?.hidden) {
            this.mostrarElegida(marcada.closest(".o_dcasa_cuarto_carta"));
        }
        this.filtrar();
        this.el.dataset.listo = "1"; // ya responde (antes, el botón solo recarga la página con la cama elegida)
    }

    // ---- Mensajes ----------------------------------------------------------------------------------------------

    /** Pone el texto en esa caja; si menciona WhatsApp, con el enlace. Vacío la esconde. */
    escribir(caja, texto, traer = true) {
        if (!caja) {
            return;
        }
        caja.replaceChildren();
        caja.hidden = !texto;
        if (!texto) {
            return;
        }
        const whatsapp = this.el.dataset.whatsapp;
        const i = texto.indexOf("WhatsApp");
        if (whatsapp && i >= 0) {
            const enlace = document.createElement("a");
            enlace.href = whatsapp;
            enlace.target = "_blank";
            enlace.rel = "noopener";
            enlace.textContent = "WhatsApp";
            caja.append(texto.slice(0, i), enlace, texto.slice(i + "WhatsApp".length));
        } else {
            caja.textContent = texto;
        }
        if (traer) {
            llevarA(caja);
        }
    }

    aviso(texto, traer = true) {
        this.escribir(this.el.querySelector(".o_dcasa_cuarto_aviso_general"), texto, traer);
    }

    /** «· falta» junto al título de cada paso incompleto (se borra en cuanto se completa). */
    marcarFaltantes(falta) {
        const pasos = { cama: ".o_dcasa_cuarto_paso_cama", foto: ".o_dcasa_cuarto_paso_foto", acepta: ".o_dcasa_cuarto_paso_listo" };
        for (const [que, selector] of Object.entries(pasos)) {
            this.el.querySelector(selector)?.classList.toggle("o_dcasa_cuarto_falta", !!falta[que]);
        }
    }

    quitarFalta(que) {
        const pasos = { cama: ".o_dcasa_cuarto_paso_cama", foto: ".o_dcasa_cuarto_paso_foto", acepta: ".o_dcasa_cuarto_paso_listo" };
        this.el.querySelector(pasos[que])?.classList.remove("o_dcasa_cuarto_falta");
    }

    avisoFoto(texto) {
        this.escribir(this.el.querySelector(".o_dcasa_cuarto_aviso_foto"), texto);
    }

    limpiarAvisos() {
        for (const caja of this.el.querySelectorAll(".o_dcasa_cuarto_aviso")) {
            caja.hidden = true;
            caja.replaceChildren();
        }
    }

    // ---- La cama -----------------------------------------------------------------------------------------------

    /** Muestra las camas que coinciden con lo buscado; sin buscar, solo las primeras hasta «Ver más camas». */
    filtrar() {
        const texto = this.el.querySelector(".o_dcasa_cuarto_buscar")?.value || "";
        const buscando = !!(texto.trim() || this.medida);
        let coinciden = 0;
        for (const carta of this.el.querySelectorAll(".o_dcasa_cuarto_carta")) {
            const sirve = coincide(carta.dataset.nombre, texto, this.medida);
            coinciden += sirve ? 1 : 0;
            carta.hidden = !sirve || (!buscando && !this.todas && coinciden > CAMAS_A_LA_VISTA);
        }
        const nada = this.el.querySelector(".o_dcasa_cuarto_sin_coincidencias");
        if (nada) {
            nada.hidden = coinciden > 0 || !this.el.querySelector(".o_dcasa_cuarto_carta");
        }
        const mas = this.el.querySelector(".o_dcasa_cuarto_ver_mas");
        if (mas) {
            const faltan = buscando || this.todas ? 0 : coinciden - CAMAS_A_LA_VISTA;
            mas.hidden = faltan <= 0;
            mas.textContent = `Ver más camas (${Math.max(faltan, 0)})`;
        }
    }

    verTodas() {
        const primera = [...this.el.querySelectorAll(".o_dcasa_cuarto_carta")].find((c) => c.hidden);
        this.todas = true;
        this.filtrar();
        primera?.querySelector("input")?.focus({ preventScroll: true });
    }

    alElegirMedida(ev) {
        const boton = ev.currentTarget;
        const activa = boton.getAttribute("aria-pressed") === "true";
        for (const otro of this.el.querySelectorAll(".o_dcasa_cuarto_medida")) {
            otro.setAttribute("aria-pressed", "false");
        }
        this.medida = activa ? "" : boton.dataset.medida;
        boton.setAttribute("aria-pressed", activa ? "false" : "true");
        this.filtrar();
    }

    alAceptar() {
        this.limpiarAvisos();
        this.quitarFalta("acepta");
    }

    /**
     * Con el teclado, las flechas recorren las camas (y el navegador las va marcando): la lista no se cierra hasta
     * Enter o Espacio. Antes se cerraba con la primera flecha y no se podían recorrer.
     */
    teclaEnLaLista(ev) {
        if (ev.key.startsWith("Arrow")) {
            this.porFlechas = true;
            setTimeout(() => (this.porFlechas = false)); // el «change» de la flecha llega antes que esto
        } else if ((ev.key === "Enter" || ev.key === " ") && ev.target.matches("input[name='producto']")) {
            ev.preventDefault(); // Enter no envía el formulario: confirma la cama
            ev.target.checked = true;
            this.porFlechas = false;
            this.alElegirCama({ currentTarget: ev.target });
        }
    }

    /** Elegir una cama cierra la lista y deja el resumen, con el paso que sigue justo debajo. */
    alElegirCama(ev) {
        if (this.porFlechas) {
            this.porFlechas = false;
            return; // recorriendo con flechas: se confirma con Enter o Espacio
        }
        const carta = ev.currentTarget.closest(".o_dcasa_cuarto_carta");
        if (!carta || !this.mostrarElegida(carta)) {
            return;
        }
        this.quitarFalta("cama");
        this.pendiente = "";
        this.limpiarAvisos();
        // Atrás desde el resultado vuelve con esta cama elegida.
        const direccion = new URL(window.location.href);
        direccion.searchParams.set("producto", ev.currentTarget.value);
        window.history.replaceState(window.history.state, "", direccion);
        // Con la foto ya puesta («Probar otra cama»), lo que sigue es confirmar.
        const siguiente = this.foto || this.desde ? this.el.querySelector(".o_dcasa_cuarto_paso_listo") : null;
        llevarA(siguiente || this.el.querySelector(".o_dcasa_cuarto_elegida"), "start");
    }

    mostrarElegida(carta) {
        const resumen = this.el.querySelector(".o_dcasa_cuarto_elegida");
        if (!carta || !resumen) {
            return false;
        }
        resumen.querySelector(".o_dcasa_cuarto_elegida_img").src = carta.querySelector("img")?.src || "";
        resumen.querySelector(".o_dcasa_cuarto_elegida_nombre").textContent = carta.dataset.nombre || "";
        // El precio tal cual sale en la tarjeta (con su «+ ITBMS» cuando lo lleva).
        const precio = carta.querySelector(".o_dcasa_cuarto_precio");
        resumen.querySelector(".o_dcasa_cuarto_elegida_precio").replaceChildren(
            ...(precio ? precio.cloneNode(true).childNodes : []));
        resumen.hidden = false;
        this.el.querySelector(".o_dcasa_cuarto_lista").hidden = true;
        return true;
    }

    abrirLista() {
        const lista = this.el.querySelector(".o_dcasa_cuarto_lista");
        lista.hidden = false;
        this.el.querySelector(".o_dcasa_cuarto_elegida").hidden = true;
        const elegida = this.el.querySelector("input[name='producto']:checked");
        const carta = elegida?.closest(".o_dcasa_cuarto_carta");
        if (carta?.hidden && !this.todas) {
            this.todas = true; // la elegida estaba más abajo de las primeras: se ven todas
            this.filtrar();
        }
        if (carta && !carta.hidden) {
            carta.scrollIntoView?.({ block: "center" });
            elegida.focus({ preventScroll: true });
        } else {
            llevarA(this.el.querySelector(".o_dcasa_cuarto_paso_cama"), "start");
        }
    }

    // ---- La foto -----------------------------------------------------------------------------------------------

    async alElegirFoto(ev) {
        const input = ev.currentTarget;
        const archivo = input.files?.[0];
        if (!archivo) {
            return;
        }
        this.limpiarAvisos();
        this.pendiente = "";
        let foto = null;
        try {
            foto = await prepararFoto(archivo);
        } catch {
            foto = null;
        }
        input.value = ""; // la misma foto se puede volver a elegir
        const caja = this.el.querySelector(".o_dcasa_cuarto_vista_caja");
        if (foto && !(await sePuedeVer(foto))) {
            foto = null; // un archivo que el navegador no abre no pasa por «tu foto» (salía una imagen rota)
        }
        if (!foto) {
            // Si había otra foto (o la de la vista anterior) se queda: solo se avisa.
            this.avisoFoto(TEXTO_NO_ABRE);
            return;
        }
        this.foto = foto;
        this.desde = "";
        this.quitarFalta("foto");
        if (caja) {
            caja.querySelector(".o_dcasa_cuarto_vista").src = "data:image/jpeg;base64," + foto;
            caja.querySelector(".o_dcasa_cuarto_vista_texto").textContent = "Esta es tu foto. Si quieres, cámbiala.";
            caja.hidden = false;
        }
        for (const texto of this.el.querySelectorAll(".o_dcasa_cuarto_subir_texto")) {
            texto.textContent = texto.dataset.otra || texto.textContent;
        }
    }

    // ---- Enviar ------------------------------------------------------------------------------------------------

    async alEnviar(ev) {
        ev.preventDefault();
        if (this.ocupado) {
            return;
        }
        const producto = this.el.querySelector("input[name='producto']:checked")?.value;
        const consentimiento = this.el.querySelector("input[name='consentimiento']");
        const falta = { cama: !producto, foto: !(this.foto || this.desde), acepta: !consentimiento?.checked };
        const faltante = loQueFalta({ cama: !falta.cama, foto: !falta.foto, acepta: !falta.acepta });
        this.marcarFaltantes(falta);
        if (faltante) {
            // El mensaje queda junto al botón; la pantalla sube al primer paso que falta (no al mensaje).
            this.aviso(faltante, false);
            const primero = falta.cama ? ".o_dcasa_cuarto_paso_cama" : falta.foto ? ".o_dcasa_cuarto_paso_foto" : null;
            if (primero) {
                if (falta.cama && this.el.querySelector(".o_dcasa_cuarto_lista")?.hidden) {
                    this.abrirLista();
                }
                llevarA(this.el.querySelector(primero), "start");
            } else {
                llevarA(consentimiento, "center");
            }
            return;
        }
        this.ocupado = true;
        this.limpiarAvisos();
        this.control = new AbortController();
        const señal = this.control.signal;
        try {
            let resultado;
            if (this.pendiente) {
                // La vista anterior quedó a medias (se cortó la red): se retoma, sin gastar otra.
                mostrarCargando(() => this.cancelar());
                etapaCargando(TEXTO_OTRO_INTENTO);
                resultado = await pedir("/reintentar", { clave: this.pendiente }, señal);
            } else {
                // Turnstile (si el sitio lo tiene): ANTES de la capa de espera, por si pide un toque.
                const turnstile = this.el.dataset.turnstile ? await this.tokenTurnstile() : "";
                if (this.el.dataset.turnstile && !turnstile) {
                    this.aviso(TEXTO_NO_VERIFICA);
                    return;
                }
                mostrarCargando(() => this.cancelar());
                const campos = { producto, consentimiento: "1" };
                if (this.foto) {
                    campos.foto = this.foto;
                } else {
                    campos.desde = this.desde;
                }
                if (turnstile) {
                    campos.turnstile_captcha = turnstile;
                }
                resultado = await pedir("/generar", campos, señal);
            }
            if (resultado.estado === "reintentar" && resultado.clave) {
                this.pendiente = resultado.clave;
                etapaCargando(TEXTO_OTRO_INTENTO);
                resultado = await pedir("/reintentar", { clave: resultado.clave }, señal);
            }
            // Si el servidor está ocupado o la misma vista sigue en curso, se guarda la clave: el próximo toque la
            // retoma con /reintentar en vez de gastar una vista nueva.
            if (!(this.pendiente && ["ocupado", "en_curso"].includes(resultado.estado))) {
                this.pendiente = "";
            }
            if (resultado.estado === "listo" && resultado.clave) {
                // Atrás desde el resultado: vuelve con esta cama y la misma foto (solo sirve a esta persona).
                const aqui = new URL(window.location.href);
                aqui.searchParams.set("producto", producto);
                aqui.searchParams.set("desde", resultado.clave);
                window.history.replaceState(window.history.state, "", aqui);
                window.location.assign(`${RUTA}/resultado/${encodeURIComponent(resultado.clave)}`);
                return;
            }
            ocultarCargando();
            if (resultado.estado === "formato") {
                this.avisoFoto(resultado.mensaje || TEXTO_NO_ABRE);
            } else {
                this.aviso(resultado.mensaje || TEXTO_SIN_RED);
            }
        } catch {
            ocultarCargando();
            this.aviso(señal.aborted && this.cancelado ? TEXTO_CANCELADO : TEXTO_SIN_RED);
        } finally {
            this.ocupado = false;
            this.cancelado = false;
            this.control = null;
        }
    }

    /** «Cancelar» en la espera: fue la persona (no la red) quien cortó. */
    cancelar() {
        this.cancelado = true;
        this.control?.abort();
    }

    /** El token de Turnstile (el captcha de Cloudflare), o "" si no se pudo a tiempo. */
    tokenTurnstile() {
        const clave = this.el.dataset.turnstile;
        const marco = this.el.querySelector(".o_dcasa_cuarto_turnstile_caja");
        const caja = this.el.querySelector(".o_dcasa_cuarto_turnstile");
        return new Promise((resolver) => {
            let listo = false;
            const fin = (token) => {
                if (!listo) {
                    listo = true;
                    marco.hidden = true;
                    caja.replaceChildren();
                    resolver(token || "");
                }
            };
            const pintar = () => {
                try {
                    marco.hidden = false;
                    window.turnstile.render(caja, {
                        sitekey: clave,
                        action: ACCION_TURNSTILE,
                        callback: fin,
                        "error-callback": () => fin(""),
                        "expired-callback": () => fin(""),
                    });
                } catch {
                    fin("");
                }
            };
            setTimeout(() => fin(""), PLAZO_TURNSTILE_MS);
            if (window.turnstile) {
                pintar();
                return;
            }
            const script = document.createElement("script");
            script.src = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
            script.async = true;
            script.onload = pintar;
            script.onerror = () => fin("");
            document.head.append(script);
        });
    }

    /** Volver atrás desde el resultado (caché de páginas del navegador): la capa no puede quedar puesta. */
    alVolver(ev) {
        if (ev.persisted) {
            ocultarCargando();
        }
    }
}

/**
 * En la página del resultado: «Compartir». La imagen se baja ANTES del toque (Safari solo deja compartir si
 * `navigator.share` se llama enseguida del toque, sin esperar la red). Si el teléfono no comparte archivos, comparte el
 * enlace de esta página; si tampoco, la descarga.
 */
export class DcasaCuartoCompartir extends Interaction {
    static selector = ".o_dcasa_cuarto_compartir";
    dynamicContent = { _root: { "t-on-click.noUpdate": this.compartir } };

    setup() {
        this.archivo = null;
    }

    async willStart() {
        try {
            const blob = await (await fetch(this.el.dataset.imagen, { credentials: "same-origin" })).blob();
            this.archivo = new File([blob], "mi-cuarto-dcasa.jpg", { type: blob.type || "image/jpeg" });
        } catch {
            this.archivo = null;
        }
    }

    compartir() {
        const titulo = "Mi cuarto con una cama de D'CASA";
        const descargar = () => window.location.assign(this.el.dataset.imagen + "?descargar=1");
        let promesa = null;
        try {
            if (this.archivo && navigator.canShare?.({ files: [this.archivo] })) {
                promesa = navigator.share({ files: [this.archivo], title: titulo });
            } else if (navigator.share) {
                promesa = navigator.share({ title: titulo, url: window.location.href });
            }
        } catch {
            promesa = null;
        }
        if (!promesa) {
            descargar();
            return;
        }
        promesa.catch((e) => {
            if (e?.name !== "AbortError") {
                descargar();
            }
        });
    }
}

/**
 * El resultado con el teléfono acostado: el encabezado ocupa casi toda la pantalla y la imagen quedaba abajo. Se trae
 * la imagen a la vista (cabe entera: ver `.o_dcasa_cuarto_despues` en el SCSS).
 */
export class DcasaCuartoResultado extends Interaction {
    static selector = ".o_dcasa_cuarto_despues";

    start() {
        if (!window.matchMedia?.("(orientation: landscape) and (max-height: 500px)").matches) {
            return;
        }
        // A mano y dos veces: al bajar, el encabezado del sitio pasa a fijo y corre la página (scrollIntoView se
        // quedaba a medias). Se cuenta lo que tapa el encabezado fijo.
        const ir = () => {
            const encabezado = document.querySelector("header");
            const tapa = encabezado && getComputedStyle(encabezado).position === "fixed"
                ? Math.max(encabezado.getBoundingClientRect().bottom, 0) : 0;
            window.scrollTo({ top: this.el.getBoundingClientRect().top + window.scrollY - tapa - 8, behavior: "instant" });
        };
        const traer = () => {
            ir();
            setTimeout(ir, 250);
        };
        const imagen = this.el.querySelector("img");
        if (imagen && !imagen.complete) {
            imagen.addEventListener("load", traer, { once: true });
        } else {
            traer();
        }
    }
}

/**
 * En la página del resultado: «Agregar al carrito» (el botón principal; es un formulario que funciona sin JavaScript).
 * Con JavaScript, el botón queda deshabilitado y dice «Agregando…» desde el primer toque: un segundo toque no puede
 * sumar otra unidad al carrito mientras el servidor contesta. Si la persona vuelve atrás (el navegador guarda la página),
 * el botón regresa a su estado.
 */
export const TEXTO_AGREGANDO = "Agregando…";

export class DcasaCuartoAgregar extends Interaction {
    static selector = ".o_dcasa_cuarto_agregar";
    dynamicContent = {
        _root: { "t-on-submit": this.alEnviar },
        _window: { "t-on-pageshow.noUpdate": this.alVolver },
    };

    setup() {
        this.enviado = false;
        this.boton = this.el.querySelector('button[type="submit"]');
        this.textoOriginal = this.boton?.textContent;
    }

    alEnviar(ev) {
        if (this.enviado) {
            ev.preventDefault(); // ya se envió: un segundo envío sumaría otra unidad
            return;
        }
        this.enviado = true;
        // Después del envío (no durante el evento): deshabilitar el botón dentro del propio «submit» podría cancelar el
        // formulario en algunos navegadores.
        setTimeout(() => {
            if (this.boton) {
                this.boton.disabled = true;
                this.boton.setAttribute("aria-busy", "true");
                this.boton.textContent = TEXTO_AGREGANDO;
            }
        });
    }

    alVolver(ev) {
        if (ev.persisted && this.boton) {
            this.enviado = false;
            this.boton.disabled = false;
            this.boton.removeAttribute("aria-busy");
            this.boton.textContent = this.textoOriginal;
        }
    }
}

const interacciones = registry.category("public.interactions");
interacciones.add("dcasa_cuarto.formulario", DcasaCuarto);
interacciones.add("dcasa_cuarto.compartir", DcasaCuartoCompartir);
interacciones.add("dcasa_cuarto.resultado", DcasaCuartoResultado);
interacciones.add("dcasa_cuarto.agregar", DcasaCuartoAgregar);
