/**
 * La cama sola o con colchón en la ficha (views/product_templates.xml, models/combo_web.py).
 *
 * El servidor pinta un bloque por cada medida o color con combo, con todos los montos y los textos del botón ya
 * escritos. Aquí solo se elige entre lo que viene escrito: el bloque de la variante elegida (Odoo avisa al cambiar
 * de medida o color), «Solo la cama» o «Cama + colchón», el colchón escogido y el texto del único botón de comprar
 * (el de Odoo, `#add_to_cart`). El navegador no calcula ni escribe ningún monto (a lo más reemplaza un `%s` por una
 * cantidad de camas), y al carrito solo van ids: el precio del combo lo pone el carrito en el servidor.
 *
 * · «Solo la cama» marcada: el botón es el de Odoo de siempre (su JavaScript agrega la cama).
 * · «Cama + colchón» marcada: el mismo botón envía el formulario del combo (`/dcasa/carrito/combo`: una cama y un
 *   colchón) y la caja de cantidad se esconde (catalogo.scss), porque el combo siempre es 1 y 1.
 * · Sin JavaScript no corre nada de esto: el botón «o_dcasa_combo_sin_js» envía el mismo formulario.
 */
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";
import { WebsiteSale } from "@website_sale/interactions/website_sale";
import { anunciar, ocupar } from "@website_dcasa/js/carrito";

const SECCION = ".o_dcasa_combo_web[data-dcasa-combo-variante]";
const COMBO = "combo";

/**
 * Muestra el bloque del combo de la variante elegida y esconde los demás (sin combo, ninguno).
 * @param {Element|Document} raiz
 * @param {number|string} varianteId
 */
export function mostrarComboDeVariante(raiz, varianteId) {
    for (const bloque of raiz.querySelectorAll(SECCION)) {
        bloque.classList.toggle("d-none", String(bloque.dataset.dcasaComboVariante) !== String(varianteId || ""));
    }
}

/** El bloque que se ve ahora (el de la variante elegida), o `null` si esa variante no tiene combo. */
export function seccionVisible(raiz) {
    return raiz.querySelector(`${SECCION}:not(.d-none)`);
}

/** «sola» o «combo», según el radio marcado (el navegador puede devolver el estado de la página al volver atrás). */
export function modoDe(seccion) {
    const marcado = seccion.querySelector(".o_dcasa_combo_modo_radio:checked");
    return marcado ? marcado.value : "sola";
}

/**
 * El colchón escogido: el radio marcado de la lista y, si es «Otro colchón», la opción escogida de su lista
 * (los dos traen escritos su total, su botón, su foto y su nombre).
 * @param {Element} seccion
 * @returns {{opcion: string, datos: DOMStringMap}|null}
 */
export function colchonDe(seccion) {
    const marcado = seccion.querySelector(".o_dcasa_colchon_radio:checked");
    if (!marcado) {
        return null;
    }
    if (marcado.value === "otro") {
        const opcion = seccion.querySelector("select[name='otro_id']")?.selectedOptions[0];
        return { opcion: "otro", datos: (opcion || marcado).dataset };
    }
    return { opcion: marcado.value, datos: marcado.dataset };
}

/** La cantidad de camas que pide la caja de cantidad de Odoo (1 si no hay caja). */
function cantidadDe(raiz) {
    const cantidad = parseFloat(raiz.querySelector(".js_main_product input[name='add_qty']")?.value);
    return Number.isFinite(cantidad) && cantidad > 0 ? cantidad : 1;
}

/**
 * Lo que dice el botón de comprar ahora, escrito por el servidor: con «Solo la cama», «Agregar la cama · $X» (o, si
 * piden más de una, «Agregar N camas»); con «Cama + colchón», «Agregar cama + colchón · $Y» del colchón escogido.
 * Con otra variante sin combo, el texto de siempre.
 * @param {Element|Document} raiz
 * @returns {string}
 */
export function textoDelBoton(raiz) {
    const boton = raiz.querySelector("#add_to_cart");
    const seccion = seccionVisible(raiz);
    if (!seccion) {
        return boton?.dataset.dcasaBotonNormal || "";
    }
    if (modoDe(seccion) === COMBO) {
        return colchonDe(seccion)?.datos.boton || "";
    }
    const cantidad = cantidadDe(raiz);
    if (cantidad !== 1 && seccion.dataset.botonSolaN) {
        return seccion.dataset.botonSolaN.replace("%s", String(Math.round(cantidad * 100) / 100));
    }
    return seccion.dataset.botonSola || "";
}

/**
 * Pone en el botón de Odoo el texto que toca. Devuelve el texto (para anunciarlo) o `""` si no hay botón.
 * @param {Element|Document} raiz
 * @returns {string}
 */
export function sincronizarBoton(raiz) {
    const destino = raiz.querySelector("#add_to_cart .o_dcasa_boton_texto");
    if (!destino) {
        return "";
    }
    const texto = textoDelBoton(raiz);
    if (texto && destino.textContent !== texto) {
        destino.textContent = texto;
    }
    return texto;
}

/**
 * Pinta el bloque según el colchón marcado: el «Llevas:» de ese colchón, y el precio y la foto de la opción «Cama +
 * colchón». El modo («Solo la cama» o «Cama + colchón») lo pinta el CSS con el radio marcado.
 * @param {Element} seccion
 */
export function pintarSeccion(seccion) {
    const colchon = colchonDe(seccion);
    if (!colchon) {
        return;
    }
    for (const resumen of seccion.querySelectorAll(".o_dcasa_lleva_combo")) {
        resumen.classList.toggle("d-none", resumen.dataset.opcion !== colchon.opcion);
    }
    const datos = colchon.datos;
    if (colchon.opcion === "otro") {
        // Con «Otro colchón» el servidor escribió el total de cada uno en su opción: se muestra el del escogido.
        const nombre = seccion.querySelector(".o_dcasa_lleva_otro_nombre");
        const total = seccion.querySelector(".o_dcasa_lleva_otro_total");
        const foto = seccion.querySelector(".o_dcasa_lleva_otro_foto");
        if (nombre && datos.nombre) {
            nombre.textContent = datos.nombre;
        }
        if (total && datos.total) {
            total.textContent = datos.total;
        }
        if (foto && datos.imagen) {
            foto.setAttribute("src", datos.imagen);
        }
    }
    // La opción «Cama + colchón»: su total, su foto y (para quien escucha) con qué colchón.
    const opcionCombo = seccion.querySelector(".o_dcasa_combo_modo:has(.o_dcasa_combo_modo_radio[value='combo'])");
    if (opcionCombo) {
        const montoCombo = opcionCombo.querySelector(".o_dcasa_combo_modo_precio");
        const fotoCombo = opcionCombo.querySelector(".o_dcasa_combo_modo_foto img");
        const nombreCombo = opcionCombo.querySelector(".o_dcasa_combo_modo_colchon");
        if (montoCombo && datos.total) {
            montoCombo.textContent = datos.total;
        }
        if (fotoCombo && datos.imagen) {
            fotoCombo.setAttribute("src", datos.imagen);
        }
        if (nombreCombo && datos.nombre) {
            nombreCombo.textContent = datos.nombre;
        }
    }
}

/**
 * Manda el combo: el mismo botón de comprar envía el formulario del bloque (una cama y un colchón; el precio lo pone
 * el servidor). Su escucha de «submit» (`DcasaAgregarCombo`) pone el botón en «cargando» y evita el segundo envío.
 * @param {Element} seccion
 * @returns {boolean} si había formulario que enviar
 */
export function enviarCombo(seccion) {
    const forma = document.getElementById(seccion.dataset.dcasaForm || "");
    if (!forma) {
        return false;
    }
    forma.requestSubmit();
    return true;
}

patch(WebsiteSale.prototype, {
    _onChangeCombination(ev, parent, combination) {
        super._onChangeCombination(...arguments);
        const pagina = parent?.closest("#product_detail") || document;
        mostrarComboDeVariante(pagina, combination?.product_id);
        sincronizarBoton(pagina);
    },

    async onClickAdd(ev) {
        const boton = ev.currentTarget;
        const seccion = boton.id === "add_to_cart" ? seccionVisible(this.el) : null;
        if (seccion && modoDe(seccion) === COMBO) {
            // «Cama + colchón»: el combo (1 cama y 1 colchón), no la cama sola de Odoo.
            if (!boton.classList.contains("disabled")) {
                enviarCombo(seccion);
            }
            return;
        }
        return super.onClickAdd(...arguments);
    },
});

export class DcasaComboWeb extends Interaction {
    static selector = ".o_dcasa_combo_web_elegir";
    dynamicContent = {
        ".o_dcasa_combo_modo_radio": { "t-on-change.noUpdate": this.alElegirModo },
        ".o_dcasa_colchon_radio": { "t-on-change.noUpdate": this.alEscogerColchon },
        "select[name='otro_id']": { "t-on-change.noUpdate": this.alEscogerOtro },
    };

    start() {
        pintarSeccion(this.el);
        if (!this.el.classList.contains("d-none")) {
            sincronizarBoton(document);
        }
        anunciar(""); // la región de avisos existe antes del primer cambio: así el primero también se oye
    }

    /** «Solo la cama» o «Cama + colchón»: cambia el texto del botón y se avisa a quien escucha. */
    alElegirModo() {
        this.cambio();
    }

    alEscogerColchon() {
        this.cambio();
    }

    /** Escoger un colchón de la lista de «Otro colchón» es escoger «Otro colchón». */
    alEscogerOtro() {
        const otro = this.el.querySelector(".o_dcasa_colchon_radio[value='otro']");
        if (otro && !otro.checked) {
            otro.checked = true;
        }
        this.cambio();
    }

    cambio() {
        pintarSeccion(this.el);
        const texto = sincronizarBoton(document);
        if (texto) {
            anunciar(texto);
        }
    }
}

/**
 * «Agregar el combo al carrito» (la ficha y la tarjeta de la campaña): el botón muestra que se recibió el toque y un
 * segundo toque no agrega otra cama y otro colchón. En la ficha el botón es el de comprar (`#add_to_cart`): se envía
 * el formulario sin botón, y el que gira es ese.
 */
export class DcasaAgregarCombo extends Interaction {
    static selector = 'form[action="/dcasa/carrito/combo"]';
    dynamicContent = {
        _root: { "t-on-submit": this.alEnviar },
        _window: { "t-on-pageshow.noUpdate": this.alVolver },
    };

    alEnviar(ev) {
        if (this.liberar) {
            ev.preventDefault();
            return;
        }
        const boton = ev.submitter || this.el.querySelector('button[type="submit"]')
            || document.querySelector("#add_to_cart");
        setTimeout(() => {
            this.liberar = ocupar(boton) || (() => {});
        });
        this.liberar = () => {};
        anunciar("Agregando el combo al carrito…");
    }

    alVolver(ev) {
        if (ev.persisted && this.liberar) {
            this.liberar();
            this.liberar = null;
        }
    }
}

const interacciones = registry.category("public.interactions");
interacciones.add("dcasa_catalogo.combo_web", DcasaComboWeb);
interacciones.add("dcasa_catalogo.agregar_combo", DcasaAgregarCombo);
