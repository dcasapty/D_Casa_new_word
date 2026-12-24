/**
 * «Mandar a Caja» en Conversaciones (diseños 1 y 5, 2026-12-22): sale en la foto del comprobante, también con clientes sin caso
 * de la Zona. El recuadro es el mismo de la Zona (``ZaFormularioComprobante``) y las reglas también
 * (``dcasa.comprobante.reglas``).
 *
 * Solo se ve si el servidor lo dice en la ficha (``ficha().caja.activa``): interruptor encendido (Ajustes de la Zona, apagado de
 * fábrica) y la persona de la Zona, Gerencia o un administrador. En una foto que nadie marcó como comprobante no sale: primero
 * «Es un comprobante», el botón de siempre.
 */
import { Component, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { Burbuja } from "@dcasa_conversaciones/js/hilo";
import { mensajeDeError } from "@dcasa_conversaciones/js/utilidades";
import { ZaFormularioComprobante, esComprobante, noEsComprobante } from "../pantalla/js/detalle";

const MODELO_CHAT = "dcasa.conversacion";

export class DcCajaDelChat extends Component {
    static template = "dcasa_zona_ataque.CajaDelChat";
    static components = { ZaFormularioComprobante };
    static props = { m: Object, almacen: Object };

    setup() {
        this.almacen = useState(this.props.almacen);
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.conversacionId = this.almacen.seleccionadaId;
        this.state = useState({ form: null, ocupado: false });
    }

    get caja() {
        return this.almacen.ficha?.caja || { ordenes: [], comprobantes: {} };
    }

    /** Lo que dijo Caja de esta foto, o ``null`` si nadie la ha mandado. */
    get enviado() {
        return this.caja.comprobantes?.[this.props.m.id] || null;
    }

    get porMandar() {
        return !this.enviado || this.enviado.estado === "rechazado";
    }

    get es() {
        return esComprobante(this.props.m);
    }

    get noEs() {
        return noEsComprobante(this.props.m);
    }

    abrir() {
        const [primera] = this.caja.ordenes;
        this.state.form = { ordenId: primera?.id || null, forma: "", enviando: false, error: "" };
    }

    cerrar() {
        this.state.form = null;
    }

    elegirOrden(ev) {
        this.state.form.ordenId = Number(ev.target.value);
    }

    elegirForma(forma) {
        this.state.form.forma = this.state.form.forma === forma ? "" : forma;
    }

    async mandar() {
        const f = this.state.form;
        if (!f || f.enviando || !f.ordenId) {
            return;
        }
        f.enviando = true;
        f.error = "";
        try {
            const r = await this.orm.call(MODELO_CHAT, "mandar_a_caja", [this.conversacionId, this.props.m.id, f.ordenId, f.forma || null]);
            this.state.form = null;
            this.notification.add(r.ya_estaba ? "Ese comprobante ya estaba en Caja." : "Listo: Caja ya tiene el comprobante.", { type: "success" });
            await this.almacen.refrescarAbierta();
        } catch (error) {
            f.error = mensajeDeError(error);
            f.enviando = false;
        }
    }

    async decir(es) {
        if (this.state.ocupado) {
            return;
        }
        this.state.ocupado = true;
        try {
            await this.orm.call(MODELO_CHAT, "es_comprobante", [this.conversacionId, this.props.m.id, es]);
            this.state.form = null;
            await this.almacen.refrescarAbierta();
        } catch (error) {
            this.notification.add(mensajeDeError(error), { type: "danger" });
        } finally {
            this.state.ocupado = false;
        }
    }
}

Burbuja.components = { ...Burbuja.components, DcCajaDelChat };
