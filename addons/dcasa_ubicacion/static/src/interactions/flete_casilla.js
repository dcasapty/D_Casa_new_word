/**
 * La casilla obligatoria de «Lo retiras en una sucursal de Ferguson» en el paso de entrega (models/flete.py,
 * docs/ENVIOS.md › 2026-12-15).
 *
 * Con Ferguson elegido, «Confirmar» no se enciende hasta marcar «Entiendo que Ferguson NO lo lleva a mi casa…». Al
 * marcarla (o desmarcarla) se guarda en el carrito (/dcasa/flete/aceptar, con fecha y hora). El servidor la exige
 * igual: sin ella, /shop/payment no enseña las formas de pago y no se abre ningún pago (esto solo evita el viaje de ida
 * y vuelta).
 *
 * Igual con «Te lo llevamos a tu casa» todavía sin precio («Marca tu casa»: la opción trae el bloque
 * .o_dcasa_marcar_casa): «Confirmar» queda apagado hasta que marque la casa en el mapa (al volver, el servidor pinta la
 * opción con su precio y sin ese bloque) o escoja otra opción que se pueda pagar.
 */
import { patch } from "@web/core/utils/patch";
import { rpc } from "@web/core/network/rpc";
import { Checkout } from "@website_sale/interactions/checkout";

patch(Checkout.prototype, {
    async start() {
        await super.start(...arguments);
        // El formulario de entregas se vuelve a pintar al cambiar la dirección: se escucha en el contenedor.
        this.addListener(this.el, "change", (ev) => {
            if (ev.target?.name === "o_dcasa_flete_casilla") {
                this._dcasaFleteGuardar(ev.target);
            }
        });
    },

    async _dcasaFleteGuardar(casilla) {
        // Todas las copias de la casilla (una por opción con flete) dicen lo mismo.
        for (const otra of this.el.querySelectorAll('input[name="o_dcasa_flete_casilla"]')) {
            otra.checked = casilla.checked;
        }
        this._disableMainButton();
        try {
            const resultado = await this.waitFor(rpc("/dcasa/flete/aceptar", { aceptado: casilla.checked }));
            if (!resultado?.ok || resultado.aceptado !== casilla.checked) {
                casilla.checked = Boolean(resultado?.aceptado);
            }
        } catch {
            casilla.checked = false;
        }
        this._enableMainButton();
    },

    /**
     * ¿A la opción elegida le falta algo para pagar? Ferguson sin la casilla marcada, o «Te lo llevamos a tu casa» sin
     * la casa marcada en el mapa.
     */
    _dcasaFleteFalta() {
        const elegida = this.el.querySelector('input[name="o_delivery_radio"]:checked');
        const opcion = elegida?.closest("li") || elegida?.parentElement?.parentElement;
        if (!opcion) {
            return false;
        }
        if (opcion.querySelector(".o_dcasa_marcar_casa")) {
            return true;
        }
        const casilla = opcion.querySelector('input[name="o_dcasa_flete_casilla"]');
        return Boolean(casilla && !casilla.checked);
    },

    _canEnableMainButton() {
        return super._canEnableMainButton(...arguments) && !this._dcasaFleteFalta();
    },

    _enableMainButton() {
        super._enableMainButton(...arguments);
        if (this._dcasaFleteFalta()) {
            this._disableMainButton();
        }
    },
});
