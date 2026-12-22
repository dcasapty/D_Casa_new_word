/**
 * «🚚 Envío», la línea del pedido (con «¿Cómo se entrega?») y la tarjeta de la ubicación en CONVERSACIONES (aprobado por la dueña, 2026-12-22): la
 * misma herramienta de la Zona, también para clientes sin caso.
 *
 * Vive en la Zona por lo mismo que «🔗 Enlace de pago» (``enlace_pago_chat.js``): las reglas son de la Zona y Conversaciones no
 * depende de ella. Se reusa el MISMO panel (``ZaPanelEnvio``) con otra puerta (``dcasa.conversacion.envio_*``). Todo se ve solo
 * si el servidor lo dice en la ficha (``ficha().envio.activo``): apagado para las vendedoras de fábrica.
 */
import { Component, onMounted, onWillUnmount, useExternalListener, useRef, useState } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";
import { useService } from "@web/core/utils/hooks";
import { CajaRespuesta } from "@dcasa_conversaciones/js/caja";
import { DcasaConversaciones } from "@dcasa_conversaciones/js/conversaciones";
import { HiloConversacion } from "@dcasa_conversaciones/js/hilo";
import { DcComoSeEntrega, DcTarjetaUbicacion } from "../envio/entrega";
import { ZaPanelEnvio } from "../pantalla/js/caja_herramientas";

const MODELO_CHAT = "dcasa.conversacion";

export class DcEnvioChat extends Component {
    static template = "dcasa_zona_ataque.EnvioChat";
    static components = { ZaPanelEnvio };
    static props = { almacen: Object };

    setup() {
        this.almacen = useState(this.props.almacen);
        this.orm = useService("orm");
        this.hoja = useRef("hoja");
        // El chat en el que se abrió: si se cambia de chat, el panel sigue hablando de este.
        this.conversacionId = this.almacen.seleccionadaId;
        this.previo = document.activeElement;
        useExternalListener(window, "keydown", (ev) => {
            if (ev.key === "Escape" && !this.almacen.tomaPendiente) {
                ev.preventDefault();
                ev.stopPropagation();
                this.cerrar();
            }
        }, { capture: true });
        onMounted(() => this.hoja.el?.querySelector("button")?.focus());
        onWillUnmount(() => this.previo?.focus?.());
    }

    /** Lo que ``ZaPanelEnvio`` le pide a la Zona, por la puerta del chat. */
    llamar(metodo, args = [], kwargs = {}, silencioso = false) {
        const id = this.conversacionId;
        const orm = silencioso ? this.orm.silent : this.orm;
        const pedir = (nombre, argumentos = [], extra = {}) => orm.call(MODELO_CHAT, nombre, [id, ...argumentos], extra);
        const orden = kwargs.orden_id;
        switch (metodo) {
            case "za_envio_ubicacion":
                return pedir("envio_ubicacion");
            case "za_envio_buscar":
                return pedir("envio_buscar", args, kwargs);
            case "za_envio_precio":
                return pedir("envio_precio", args);
            case "za_envio_con_ubicacion":
                return pedir("envio_precio");
            case "za_poner_ubicacion":
                return pedir("envio_poner_ubicacion", args);
            case "za_pedir_ubicacion":
                return this.almacen._confirmandoLaToma((extra = {}) => pedir("envio_pedir_ubicacion", [], { orden_id: orden || null, ...extra }), id);
            case "za_envio_a_la_cotizacion":
                return pedir("envio_poner_entrega", [orden, "domicilio"], { lugar_id: args[0] });
            case "za_envio_agregar_con_ubicacion":
                return pedir("envio_poner_entrega", [orden, "domicilio"], { con_ubicacion: true });
            case "za_poner_entrega":
                return pedir("envio_poner_entrega", args, kwargs);
        }
        throw new Error("Eso no se hace desde Conversaciones: " + metodo);
    }

    /** «Mandar el precio»: aquí queda escrito en la caja para que la persona lo revise y lo envíe. */
    ponerTexto(texto) {
        if (this.almacen.seleccionadaId === this.conversacionId) {
            const borrador = this.almacen.borrador;
            borrador.modo = "respuesta";
            borrador.texto = borrador.texto.trim() ? borrador.texto.trimEnd() + "\n" + texto : texto;
            this.almacen.enfocarCaja++;
        }
        this.cerrar();
    }

    cerrar() {
        this.almacen.cerrarPanel();
    }

    async alEnviar(r) {
        if (r.conversacion) {
            this.almacen.actualizarFila(r.conversacion);
        }
        await this.almacen.refrescarAbierta();
    }

    alCambiar() {
        return this.almacen.refrescarAbierta();
    }
}

patch(CajaRespuesta.prototype, {
    get hayEnvio() {
        return !!this.almacen.ficha?.envio?.activo;
    },
    abrirEnvio() {
        this.almacen.abrirPanel("envio");
    },
});

patch(HiloConversacion.prototype, {
    setup() {
        super.setup();
        this.orm = useService("orm");
        const llamar = (nombre, args, extra = {}) => this.orm.call(MODELO_CHAT, nombre, [this.almacen.seleccionadaId, ...args], extra);
        this.puertaDelEnvio = {
            entrega: (ordenId, opcion, extra) => llamar("envio_poner_entrega", [ordenId, opcion], extra),
            sumar: (tarjetaId, ordenId) => llamar("envio_sumar_ubicacion", [tarjetaId, ordenId]),
            pedir: (ordenId) => {
                const id = this.almacen.seleccionadaId;
                return this.almacen._confirmandoLaToma(
                    (extra = {}) => this.orm.call(MODELO_CHAT, "envio_pedir_ubicacion", [id], { orden_id: ordenId || null, ...extra }), id);
            },
            reenviar: (ordenId) => this.almacen.enviarCotizacion(ordenId),
            accion: (ordenId, clave, datos) => {
                const id = this.almacen.seleccionadaId;
                return this.almacen._confirmandoLaToma(
                    (extra = {}) => this.orm.call(MODELO_CHAT, "pedido_accion", [id, ordenId, clave, datos], extra), id);
            },
            abrirEnvio: () => this.almacen.abrirPanel("envio"),
            alCambiar: () => this.almacen.refrescarAbierta(),
        };
    },
    get envio() {
        const envio = this.almacen.ficha?.envio;
        return envio?.activo && envio.pedidos?.length ? envio : null;
    },
});

HiloConversacion.components = { ...HiloConversacion.components, DcComoSeEntrega, DcTarjetaUbicacion };
DcasaConversaciones.components = { ...DcasaConversaciones.components, DcEnvioChat };
