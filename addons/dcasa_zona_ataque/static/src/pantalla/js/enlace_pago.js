/**
 * «🔗 Enlace de pago»: un botón propio de la caja del chat (pedido del dueño, 2026-12-20: «no entiendo por qué el link de
 * pago está relacionado con el envío. Debería ser un botón más»). Antes vivía dentro de «Cerrar venta › Mandar al
 * cliente», debajo del envío.
 *
 * El servidor decide todo (``za_enlace_de_pago``, models/enlace_pago.py): con la cotización y los datos completos del
 * cliente devuelve el enlace para pagar el total en línea sin iniciar sesión; si falta algo, la lista de lo que falta en
 * palabras sencillas (y aquí «Completar los datos» abre la ficha del cliente). «Enviar al cliente» sale por el chat del
 * caso con todos sus frenos (``za_enviar_pago`` con la forma «web»); «Copiar» lo deja en el portapapeles.
 *
 * La misma ventana sirve a las vendedoras en «Conversaciones» (2026-12-21, con su interruptor de Ajustes de la Zona):
 * ahí se le pasa ``llamar`` (``dcasa.conversacion.enlace_de_pago`` del chat, ver static/src/conversaciones) en vez del
 * caso. Las reglas son las mismas porque las decide el mismo servidor (``dcasa.enlace.pago``).
 */
import { Component, onMounted, onWillUnmount, useExternalListener, useRef, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { dolares, mensajeDeError } from "@dcasa_conversaciones/js/utilidades";
import { ZaCopiarDatos } from "./copiar_datos";
import { MODELO } from "./store";

export class ZaEnlaceDePago extends Component {
    static template = "dcasa_zona_ataque.EnlaceDePago";
    static props = {
        casoId: { type: Number, optional: true },
        // Otra puerta (Conversaciones): ``llamar(ordenId, kwargs)`` devuelve lo mismo que ``za_enlace_de_pago``.
        llamar: { type: Function, optional: true },
        ordenes: Array,
        puedeEscribir: Boolean,
        cerrar: Function,
        alEnviar: Function,
        alCambiar: { type: Function, optional: true },
        // «Copiar datos» y «Mandar al cliente» (copiar_datos.js): ``pedirTexto(ordenId)`` → ``{texto}`` y dónde se pone.
        pedirTexto: { type: Function, optional: true },
        ponerEnCaja: { type: Function, optional: true },
    };
    static components = { ZaCopiarDatos };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.panel = useRef("panel");
        this.state = useState({
            ordenId: this.props.ordenes[0]?.id || null, cargando: false, ocupado: "", error: "", enlace: null, copiado: false, enviado: false,
            // Va a una zona sin tarifa: el aviso que hay que leer y aceptar antes de mandarlo.
            confirmar: "",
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

    /** ¿Hay un enlace para mandar? Con todo listo o, con «El cliente puede completar sus datos», para que él lo complete. */
    get seManda() {
        const e = this.state.enlace;
        return !!(e && (e.listo || e.completa_cliente));
    }

    pedirTexto() {
        return this.props.pedirTexto(this.orden.id);
    }

    ponerEnCaja(texto) {
        this.props.ponerEnCaja(texto);
        this.props.cerrar();
    }

    /** ``za_enlace_de_pago`` del caso, o la puerta que se le pasó (``llamar``). */
    llamarAlServidor(kwargs = {}) {
        if (this.props.llamar) {
            return this.props.llamar(this.orden.id, kwargs);
        }
        return this.orm.call(MODELO, "za_enlace_de_pago", [this.props.casoId, this.orden.id], kwargs);
    }

    alElegirOrden(ev) {
        this.state.ordenId = Number(ev.target.value);
        this.pedir();
    }

    /**
     * Le pide el enlace al servidor: o viene listo, o dice qué le falta a la ficha del cliente. ``entrega`` («retiro» o
     * «domicilio») es la respuesta a «¿cómo se entrega?» cuando el servidor dice que falta decirlo (``falta_entrega``).
     */
    async pedir(entrega = null) {
        const s = this.state;
        if (!this.orden || s.cargando) {
            return;
        }
        s.cargando = true;
        s.error = "";
        s.copiado = false;
        s.enviado = false;
        s.confirmar = "";
        try {
            s.enlace = await this.llamarAlServidor(entrega ? { entrega } : {});
            if (entrega) {
                this.props.alCambiar?.();   // la cotización cambió (cómo se entrega): la ficha se pone al día
            }
        } catch (error) {
            s.enlace = null;
            s.error = mensajeDeError(error);
        } finally {
            s.cargando = false;
        }
    }

    /** ¿El servidor ya manda el enlace con la misma llamada? (``za_enlace_de_pago(..., enviar=True)``: trae ``enviado``). */
    get enviaElServidor() {
        return !!this.state.enlace && "enviado" in this.state.enlace;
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

    /** «Enviar al cliente»: por el chat del caso, con todos sus frenos. El texto y el enlace los arma el servidor. */
    async enviar() {
        const s = this.state;
        if (s.ocupado || !this.seManda || !this.props.puedeEscribir) {
            return;
        }
        s.ocupado = "enviar";
        s.error = "";
        try {
            const r = this.enviaElServidor
                ? await this.llamarAlServidor({ enviar: true, ...(s.confirmar ? { confirmado: true } : {}) })
                : await this.orm.call(MODELO, "za_enviar_pago", [this.props.casoId, this.orden.id, "web"]);
            if (!r) {
                return;   // Conversaciones: se canceló el «¿lo tomas tú?» del cliente de otra vendedora; no salió nada
            }
            if (r.confirmar) {
                s.confirmar = r.confirmar;   // no salió nada: el siguiente toque lo manda, ya leído
                return;
            }
            // ``mensaje``: Conversaciones ya lo dejó en el chat (enviado o «por enviar», que se reintenta solo).
            if (this.enviaElServidor && !r.enviado && !r.programado && !r.ya_estaba && !r.mensaje) {
                // No salió: el servidor dice por qué (lo que falta o un aviso) y la ventana se queda abierta.
                s.enlace = r;
                s.error = (r.faltan || []).concat(r.avisos || []).join(" ") || "No se pudo mandar el enlace.";
                return;
            }
            s.enviado = true;
            const exito = r.completa_cliente && !r.ya_estaba && !r.programado ? "Enlace mandado: el cliente completa lo que falta y paga."
                : r.ya_estaba ? "Ese enlace ya se le había mandado: no salió otra vez."
                : r.programado ? "El enlace de pago quedó programado." : "Enlace de pago mandado al cliente.";
            if (r.mensaje || r.caso) {
                this.props.alEnviar(r, exito);
            } else {
                await this.props.alCambiar?.();
            }
            this.notification.add(exito, { type: "success" });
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
