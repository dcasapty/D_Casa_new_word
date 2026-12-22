/**
 * «🔗 Enlace de pago» en Conversaciones, para las vendedoras de tienda (decisión de la dueña, 2026-12-21).
 *
 * Vive en la Zona porque las reglas del enlace son de la Zona (``dcasa.enlace.pago``) y Conversaciones no depende de
 * ella: aquí se le agrega a la caja de respuesta un botón más (junto a «Cotización en PDF») y se reusa la MISMA ventana
 * de la Zona (``ZaEnlaceDePago``), solo que llamando a ``dcasa.conversacion.enlace_de_pago`` del chat.
 *
 * El botón solo se ve con el interruptor encendido (Ajustes de la Zona › «Enlace de pago para las vendedoras», apagado
 * de fábrica) y si el cliente del chat tiene una cotización por cobrar: los dos los dice el servidor en la ficha
 * (``ficha().enlace_pago``). Apagado, el servidor además rechaza la llamada aunque alguien la haga a mano.
 */
import { Component, useState } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";
import { useService } from "@web/core/utils/hooks";
import { CajaRespuesta } from "@dcasa_conversaciones/js/caja";
import { DcasaConversaciones } from "@dcasa_conversaciones/js/conversaciones";
import { esCelular } from "@dcasa_conversaciones/js/preferencias";
import { FichaCliente } from "@dcasa_conversaciones/js/ficha";
import { ZaCopiarDatos } from "../pantalla/js/copiar_datos";
import { ZaEnlaceDePago } from "../pantalla/js/enlace_pago";

const MODELO_CHAT = "dcasa.conversacion";

/** «Mandar al cliente»: queda escrito en la caja de ESE chat, sin enviarse; lo que ya estaba escrito no se pierde. */
function ponerEnElBorrador(almacen, conversacionId, texto) {
    const borrador = almacen.borradorDe(conversacionId);
    const antes = (borrador.texto || "").trim();
    borrador.texto = antes && antes !== texto ? `${antes}\n\n${texto}` : texto;
    borrador.modo = "respuesta";
}

export class DcEnlacePagoChat extends Component {
    static template = "dcasa_zona_ataque.EnlacePagoChat";
    static components = { ZaEnlaceDePago };
    static props = { almacen: Object };

    setup() {
        this.almacen = useState(this.props.almacen);
        this.orm = useService("orm");
        this.notification = useService("notification");
        // El chat en el que se abrió: si la vendedora cambia de chat, la ventana sigue hablando de este.
        this.conversacionId = this.almacen.seleccionadaId;
    }

    get ordenes() {
        return this.almacen.ficha?.enlace_pago?.ordenes || [];
    }

    /** Lo mismo que ``za_enlace_de_pago``, para el chat. Pasa por el «¿lo tomas tú?» del panel: el cliente que atiende
     * otra vendedora no se toca sin confirmarlo (si se cancela, devuelve null y no pasa nada). */
    llamar(ordenId, kwargs = {}) {
        const conversacion = this.conversacionId;
        const pedir = (extra = {}) => this.orm.call(MODELO_CHAT, "enlace_de_pago", [conversacion, ordenId], { ...kwargs, ...extra });
        return this.almacen._confirmandoLaToma(pedir, conversacion);
    }

    cerrar() {
        this.almacen.cerrarPanel();
    }

    pedirTexto(ordenId) {
        return this.orm.call(MODELO_CHAT, "datos_para_confirmar", [this.conversacionId], { orden_id: ordenId });
    }

    ponerEnCaja(texto) {
        ponerEnElBorrador(this.almacen, this.conversacionId, texto);
    }

    async alEnviar(r) {
        if (r.conversacion) {
            this.almacen.actualizarFila(r.conversacion);
        }
        await this.almacen.refrescarAbierta();
        if (r.mensaje && !r.enviado && !r.programado) {
            this.notification.add("El enlace quedó por enviar: el canal no respondió y se reintenta solo.", { type: "warning" });
        }
    }

    alCambiar() {
        return this.almacen.cargarFicha({ silencioso: true });
    }
}

patch(CajaRespuesta.prototype, {
    /** ¿Se ve «🔗 Enlace de pago»? Interruptor encendido y el cliente del chat con una cotización por cobrar. */
    get hayEnlaceDePago() {
        const enlace = this.almacen.ficha?.enlace_pago;
        return !!(enlace?.activo && enlace.ordenes?.length);
    },
    abrirEnlaceDePago() {
        this.almacen.abrirPanel("enlace_pago");
    },
});

DcasaConversaciones.components = { ...DcasaConversaciones.components, DcEnlacePagoChat };

// «Copiar datos» en la ficha del cliente (2026-12-22): con el mismo interruptor del enlace de pago de las vendedoras.
FichaCliente.components = { ...FichaCliente.components, ZaCopiarDatos };
patch(FichaCliente.prototype, {
    pedirDatos() {
        return this.almacen.orm.call(MODELO_CHAT, "datos_para_confirmar", [this.almacen.seleccionadaId]);
    },
    ponerDatosEnCaja(texto) {
        ponerEnElBorrador(this.almacen, this.almacen.seleccionadaId, texto);
        if (this.almacen.fichaAbierta && esCelular()) {
            this.almacen.cerrarFicha();   // en el celular la ficha tapa el chat
        }
    },
});
