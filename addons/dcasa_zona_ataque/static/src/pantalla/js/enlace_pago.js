/**
 * «🔗 Enlace de pago»: un botón propio de la caja del chat (pedido del dueño, 2026-12-20: «no entiendo por qué el link de
 * pago está relacionado con el envío. Debería ser un botón más»). Antes vivía dentro de «Cerrar venta › Mandar al
 * cliente», debajo del envío.
 *
 * El servidor decide todo (``za_enlace_de_pago``, models/enlace_pago.py): con la cotización y los datos completos del
 * cliente devuelve el enlace para pagar el total en línea sin iniciar sesión; si falta algo, la lista de lo que falta en
 * palabras sencillas (y aquí «Completar los datos» abre la ficha del cliente). «Enviar al cliente» sale por el chat del
 * caso con todos sus frenos (``za_enviar_pago`` con la forma «web»); «Copiar» lo deja en el portapapeles.
 */
import { Component, onMounted, onWillUnmount, useExternalListener, useRef, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { dolares, mensajeDeError } from "@dcasa_conversaciones/js/utilidades";
import { MODELO } from "./store";

export class ZaEnlaceDePago extends Component {
    static template = "dcasa_zona_ataque.EnlaceDePago";
    static props = {
        casoId: Number,
        ordenes: Array,
        puedeEscribir: Boolean,
        cerrar: Function,
        alEnviar: Function,
        alCambiar: { type: Function, optional: true },
    };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.panel = useRef("panel");
        this.state = useState({
            ordenId: this.props.ordenes[0]?.id || null, cargando: false, ocupado: "", error: "", enlace: null, copiado: false, enviado: false,
        });
        this.previo = document.activeElement;
        useExternalListener(window, "keydown", (ev) => {
            if (ev.key === "Escape") {
                ev.preventDefault();
                ev.stopPropagation();
                this.props.cerrar();
            }
        }, { capture: true });
        onMounted(() => {
            this.panel.el?.querySelector("button")?.focus();
            this.pedir();
        });
        onWillUnmount(() => this.previo?.focus?.());
    }

    get orden() {
        return this.props.ordenes.find((o) => o.id === this.state.ordenId) || null;
    }

    dolares(valor) {
        return dolares(valor);
    }

    alElegirOrden(ev) {
        this.state.ordenId = Number(ev.target.value);
        this.pedir();
    }

    /** Le pide el enlace al servidor: o viene listo, o dice qué le falta a la ficha del cliente. */
    async pedir() {
        const s = this.state;
        if (!this.orden || s.cargando) {
            return;
        }
        s.cargando = true;
        s.error = "";
        s.copiado = false;
        s.enviado = false;
        try {
            s.enlace = await this.orm.call(MODELO, "za_enlace_de_pago", [this.props.casoId, this.orden.id]);
        } catch (error) {
            s.enlace = null;
            s.error = mensajeDeError(error);
        } finally {
            s.cargando = false;
        }
    }

    async copiar() {
        const enlace = this.state.enlace?.enlace;
        if (!enlace) {
            return;
        }
        try {
            await navigator.clipboard.writeText(enlace);
            this.state.copiado = true;
        } catch {
            this.state.error = "No se pudo copiar solo: selecciona el enlace y cópialo a mano.";
        }
    }

    /** «Enviar al cliente»: por el chat del caso, con todos sus frenos (el mismo camino de «Pagar en el sitio»). */
    async enviar() {
        const s = this.state;
        if (s.ocupado || !s.enlace?.listo || !this.props.puedeEscribir) {
            return;
        }
        s.ocupado = "enviar";
        s.error = "";
        try {
            const r = await this.orm.call(MODELO, "za_enviar_pago", [this.props.casoId, this.orden.id, "web"]);
            s.enviado = true;
            this.props.alEnviar(r, "Enlace de pago mandado al cliente.");
            this.props.cerrar();
        } catch (error) {
            s.error = mensajeDeError(error);
        } finally {
            s.ocupado = "";
        }
    }

    /** Abre la ficha del cliente para completar lo que falta; al cerrarla se vuelve a revisar. */
    completarDatos() {
        const id = this.state.enlace?.partner_id;
        if (!id) {
            return;
        }
        this.action.doAction({
            type: "ir.actions.act_window", res_model: "res.partner", res_id: id, views: [[false, "form"]], target: "new",
        }, { onClose: () => this.pedir() });
    }
}
