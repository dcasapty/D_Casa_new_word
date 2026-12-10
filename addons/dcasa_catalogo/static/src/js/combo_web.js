/**
 * El combo de la campaña en la ficha de la cama (views/product_templates.xml, models/combo_web.py).
 *
 * El servidor pinta un bloque por cada medida o color con combo, con todos los montos ya escritos. Aquí solo se
 * muestra lo que toca: el bloque de la variante elegida (Odoo avisa al cambiar de medida o color) y el resumen del
 * colchón escogido. El navegador no calcula ni escribe ningún monto, y al carrito solo van ids: el precio del combo
 * lo pone el carrito en el servidor.
 */
import { Interaction } from "@web/public/interaction";
import { registry } from "@web/core/registry";
import { patch } from "@web/core/utils/patch";
import { WebsiteSale } from "@website_sale/interactions/website_sale";
import { anunciar, ocupar } from "@website_dcasa/js/carrito";

/**
 * Muestra el bloque del combo de la variante elegida y esconde los demás (sin combo, ninguno).
 * @param {Element|Document} raiz
 * @param {number|string} varianteId
 */
export function mostrarComboDeVariante(raiz, varianteId) {
    for (const bloque of raiz.querySelectorAll(".o_dcasa_combo_web[data-dcasa-combo-variante]")) {
        bloque.classList.toggle("d-none", String(bloque.dataset.dcasaComboVariante) !== String(varianteId || ""));
    }
}

/**
 * El resumen (total, por separado, ahorro) del colchón escogido en un bloque. Con «Otro colchón», el total es el que
 * el servidor escribió en la opción escogida de la lista.
 * @param {Element} bloque
 */
export function pintarResumen(bloque) {
    const marcado = bloque.querySelector('input[type="radio"]:checked');
    const opcion = marcado ? marcado.value : "";
    for (const resumen of bloque.querySelectorAll(".o_dcasa_combo_web_resumen")) {
        resumen.classList.toggle("d-none", resumen.dataset.opcion !== opcion);
    }
    // Con «Otro colchón» no hay combo: el botón no dice «combo».
    const boton = bloque.querySelector(".o_dcasa_combo_web_boton");
    if (boton) {
        boton.textContent = opcion === "otro" ? boton.dataset.otro : boton.dataset.combo;
    }
    if (opcion === "otro") {
        const lista = bloque.querySelector("select[name='otro_id']");
        const total = lista?.selectedOptions[0]?.dataset.total;
        const destino = bloque.querySelector(".o_dcasa_combo_web_otro_total");
        if (total && destino) {
            destino.textContent = total;
        }
    }
}

patch(WebsiteSale.prototype, {
    _onChangeCombination(ev, parent, combination) {
        super._onChangeCombination(...arguments);
        const pagina = parent?.closest("#product_detail") || document;
        mostrarComboDeVariante(pagina, combination?.product_id);
    },
});

export class DcasaComboWeb extends Interaction {
    static selector = ".o_dcasa_combo_web";
    dynamicContent = {
        'input[type="radio"]': { "t-on-change.noUpdate": this.alEscoger },
        "select[name='otro_id']": { "t-on-change.noUpdate": this.alEscogerOtro },
    };

    start() {
        pintarResumen(this.el);
    }

    alEscoger() {
        pintarResumen(this.el);
    }

    /** Escoger un colchón de la lista es escoger «Otro colchón». */
    alEscogerOtro() {
        const otro = this.el.querySelector('input[type="radio"][value="otro"]');
        if (otro && !otro.checked) {
            otro.checked = true;
        }
        pintarResumen(this.el);
    }
}

/**
 * «Agregar el combo al carrito» (la ficha y la tarjeta de la campaña): el botón muestra que se recibió el toque y un
 * segundo toque no agrega otra cama y otro colchón.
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
        const boton = ev.submitter || this.el.querySelector('button[type="submit"]');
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
