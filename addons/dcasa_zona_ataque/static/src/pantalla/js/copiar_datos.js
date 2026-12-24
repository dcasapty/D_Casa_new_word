/**
 * «Copiar datos» y «Mandar al cliente» (pedido del dueño, 2026-12-22): los datos del cliente y su pedido en un texto
 * limpio, para que él los confirme. El texto lo arma el servidor (models/datos_cliente.py), uno solo para la Zona y para
 * Conversaciones. «Mandar al cliente» NO lo envía: lo deja en la caja para revisarlo.
 *
 * Si el navegador no deja copiar, el texto queda a la vista, ya seleccionado, para copiarlo a mano.
 */
import { Component, onMounted, onWillDestroy, useEffect, useRef, useState } from "@odoo/owl";
import { copiarTexto } from "@dcasa_base/js/copiar";
import { mensajeDeError } from "@dcasa_conversaciones/js/utilidades";

export class ZaCopiarDatos extends Component {
    static template = "dcasa_zona_ataque.CopiarDatos";
    static props = {
        pedir: Function,
        ponerEnCaja: { type: Function, optional: true },
        // Pide el texto al abrirse: así el toque copia de una vez (Safari no deja copiar después de esperar al servidor).
        antes: { type: Boolean, optional: true },
    };

    setup() {
        this.state = useState({ ocupado: "", copiado: false, texto: "", error: "" });
        this.area = useRef("area");
        useEffect((el) => el && (el.focus(), el.select()), () => [this.area.el]);
        onMounted(() => this.props.antes && this.traer().catch(() => {}));   // si falla, se dice al tocar el botón
        onWillDestroy(() => clearTimeout(this.reloj));
    }

    async traer() {
        this.listo = this.listo || (await this.props.pedir()).texto;
        return this.listo;
    }

    async hacer(que) {
        const s = this.state;
        if (s.ocupado) {
            return;
        }
        s.ocupado = que;
        s.error = "";
        if (!this.props.antes) {
            this.listo = null;   // en la ficha: siempre lo de ahora
        }
        try {
            const texto = await this.traer();
            if (que === "poner") {
                this.props.ponerEnCaja(texto);
            } else if (await copiarTexto(texto)) {
                s.texto = "";
                s.copiado = true;
                clearTimeout(this.reloj);
                this.reloj = setTimeout(() => (s.copiado = false), 2000);
            } else {
                s.texto = texto;
            }
        } catch (error) {
            s.error = mensajeDeError(error);
        } finally {
            s.ocupado = "";
        }
    }
}
