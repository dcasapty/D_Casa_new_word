/**
 * «Previsualiza tu cuarto» (views/templates.xml, controllers/main.py).
 *
 * El cliente elige una cama de la lista, toma o sube la foto de su cuarto y acepta el aviso. Al enviar:
 *
 *   1. Se ve «Estamos poniendo la cama en tu cuarto…» (una capa encima de todo que el lector de pantalla anuncia).
 *   2. La foto ya viene achicada (lado mayor de 1024 px, JPEG: la misma rutina de «Busca con una foto»).
 *   3. Se pide un token CSRF fresco (las páginas pueden venir de la caché del borde) y se manda a /generar con fetch.
 *      Si la revisión del servidor pide un segundo intento, el mismo navegador llama a /reintentar (cada llamada
 *      queda por debajo del minuto). Con «listo» se abre la página del resultado; con cualquier otro estado, el
 *      mensaje claro y el formulario sigue como estaba.
 *
 * Nada de la foto se guarda en el navegador (ni localStorage ni el historial): solo vive en memoria hasta enviarla.
 */
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { prepararFoto, tokenCsrf } from "@dcasa_buscar_foto/js/buscar_foto";

export const RUTA = "/previsualiza-tu-cuarto";
export const TEXTO_CARGANDO = "Estamos poniendo la cama en tu cuarto…";
export const TEXTO_NO_ABRE = "Esa foto no la pudimos abrir. Prueba con otra en JPG, PNG o WebP.";
export const TEXTO_SIN_RED = "No pudimos conectarnos. Revisa tu internet e inténtalo otra vez.";

/** Las cartas que se ven con ese texto y esa medida (sin tildes ni mayúsculas). */
export function coincide(nombre, texto, medida) {
    const limpiar = (s) => (s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
    const n = limpiar(nombre);
    return (!texto || n.includes(limpiar(texto).trim())) && (!medida || n.includes(limpiar(medida)));
}

let capa = null;

export function mostrarCargando() {
    if (!capa) {
        capa = document.createElement("div");
        capa.className = "o_dcasa_cuarto_cargando";
        capa.setAttribute("role", "status");
        capa.setAttribute("aria-live", "assertive");
        const caja = document.createElement("div");
        caja.className = "o_dcasa_cuarto_cargando_caja";
        const giro = document.createElement("span");
        giro.className = "o_dcasa_cuarto_giro";
        giro.setAttribute("aria-hidden", "true");
        const titulo = document.createElement("p");
        titulo.className = "o_dcasa_cuarto_cargando_titulo";
        titulo.textContent = TEXTO_CARGANDO;
        const sub = document.createElement("p");
        sub.className = "o_dcasa_cuarto_cargando_sub";
        sub.textContent = "Puede tardar hasta un minuto. No cierres esta página.";
        caja.append(giro, titulo, sub);
        capa.append(caja);
    }
    document.body.appendChild(capa);
    document.documentElement.classList.add("o_dcasa_cuarto_ocupado");
}

export function ocultarCargando() {
    capa?.remove();
    document.documentElement.classList.remove("o_dcasa_cuarto_ocupado");
}

async function pedir(ruta, campos) {
    const datos = new FormData();
    datos.append("csrf_token", await tokenCsrf());
    for (const [nombre, valor] of Object.entries(campos)) {
        datos.append(nombre, valor);
    }
    const respuesta = await fetch(RUTA + ruta, { method: "POST", body: datos, credentials: "same-origin", cache: "no-store" });
    return respuesta.json();
}

export class DcasaCuarto extends Interaction {
    static selector = ".o_dcasa_cuarto_form";
    dynamicContent = {
        ".o_dcasa_cuarto_archivo": { "t-on-change.noUpdate": this.alElegirFoto },
        ".o_dcasa_cuarto_buscar": { "t-on-input.noUpdate": this.filtrar },
        ".o_dcasa_cuarto_medida": { "t-on-click.noUpdate": this.alElegirMedida },
        "input[name='producto']": { "t-on-change.noUpdate": this.actualizar },
        "input[name='consentimiento']": { "t-on-change.noUpdate": this.actualizar },
        _root: { "t-on-submit.noUpdate": this.alEnviar },
        _window: { "t-on-pageshow.noUpdate": this.alVolver },
    };

    setup() {
        this.foto = null;
        this.medida = "";
        this.ocupado = false;
    }

    start() {
        this.actualizar();
    }

    aviso(texto) {
        const caja = this.el.querySelector(".o_dcasa_cuarto_aviso");
        if (caja) {
            caja.textContent = texto || "";
            caja.hidden = !texto;
        }
    }

    actualizar() {
        const hayProducto = !!this.el.querySelector("input[name='producto']:checked");
        const acepta = !!this.el.querySelector("input[name='consentimiento']")?.checked;
        const boton = this.el.querySelector(".o_dcasa_cuarto_enviar");
        if (boton) {
            boton.disabled = !(hayProducto && this.foto && acepta);
        }
    }

    filtrar() {
        const texto = this.el.querySelector(".o_dcasa_cuarto_buscar")?.value || "";
        for (const carta of this.el.querySelectorAll(".o_dcasa_cuarto_carta")) {
            carta.hidden = !coincide(carta.dataset.nombre, texto, this.medida);
        }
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

    async alElegirFoto(ev) {
        const input = ev.currentTarget;
        const archivo = input.files?.[0];
        if (!archivo) {
            return;
        }
        this.aviso("");
        try {
            this.foto = await prepararFoto(archivo);
        } catch {
            this.foto = null;
        }
        const vista = this.el.querySelector(".o_dcasa_cuarto_vista");
        if (this.foto) {
            if (vista) {
                vista.src = "data:image/jpeg;base64," + this.foto;
                vista.hidden = false;
            }
        } else {
            if (vista) {
                vista.hidden = true;
            }
            this.aviso(TEXTO_NO_ABRE);
        }
        input.value = ""; // la misma foto se puede volver a elegir
        this.actualizar();
    }

    async alEnviar(ev) {
        ev.preventDefault();
        const producto = this.el.querySelector("input[name='producto']:checked")?.value;
        if (this.ocupado || !producto || !this.foto) {
            return;
        }
        this.ocupado = true;
        this.aviso("");
        try {
            // Turnstile (si el sitio lo tiene): se resuelve ANTES de la capa de espera, por si pide un toque.
            const turnstile = this.el.dataset.turnstile ? await this.tokenTurnstile() : "";
            if (this.el.dataset.turnstile && !turnstile) {
                this.aviso(TEXTO_SIN_RED);
                return;
            }
            mostrarCargando();
            const campos = { producto, foto: this.foto, consentimiento: "1" };
            if (turnstile) {
                campos.turnstile_captcha = turnstile;
            }
            let resultado = await pedir("/generar", campos);
            if (resultado.estado === "reintentar") {
                resultado = await pedir("/reintentar", { clave: resultado.clave });
            }
            if (resultado.estado === "listo" && resultado.clave) {
                window.location.assign(`${RUTA}/resultado/${encodeURIComponent(resultado.clave)}`);
                return;
            }
            ocultarCargando();
            this.aviso(resultado.mensaje || TEXTO_SIN_RED);
        } catch {
            ocultarCargando();
            this.aviso(TEXTO_SIN_RED);
        } finally {
            this.ocupado = false;
        }
    }

    /** El token de Turnstile (el captcha de Cloudflare), o "" si no se pudo en 20 segundos. */
    tokenTurnstile() {
        const clave = this.el.dataset.turnstile;
        const caja = this.el.querySelector(".o_dcasa_cuarto_turnstile");
        return new Promise((resolver) => {
            let listo = false;
            const fin = (token) => {
                if (!listo) {
                    listo = true;
                    caja.hidden = true;
                    caja.replaceChildren();
                    resolver(token || "");
                }
            };
            const pintar = () => {
                try {
                    caja.hidden = false;
                    window.turnstile.render(caja, { sitekey: clave, callback: fin, "error-callback": () => fin(""), "expired-callback": () => fin("") });
                } catch {
                    fin("");
                }
            };
            setTimeout(() => fin(""), 20000);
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

/** En la página del resultado: «Compartir» manda la imagen si el teléfono lo permite; si no, la descarga. */
export class DcasaCuartoCompartir extends Interaction {
    static selector = ".o_dcasa_cuarto_compartir";
    dynamicContent = { _root: { "t-on-click.noUpdate": this.compartir } };

    async compartir() {
        const url = this.el.dataset.imagen;
        try {
            const blob = await (await fetch(url, { credentials: "same-origin" })).blob();
            const archivo = new File([blob], "mi-cuarto-dcasa.jpg", { type: blob.type || "image/jpeg" });
            if (navigator.canShare?.({ files: [archivo] })) {
                await navigator.share({ files: [archivo], title: "Mi cuarto con una cama de D'CASA" });
                return;
            }
        } catch {
            // se descarga
        }
        window.location.assign(url + "?descargar=1");
    }
}

const interacciones = registry.category("public.interactions");
interacciones.add("dcasa_cuarto.formulario", DcasaCuarto);
interacciones.add("dcasa_cuarto.compartir", DcasaCuartoCompartir);
