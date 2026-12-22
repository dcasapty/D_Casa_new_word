/**
 * «Pagos por validar» del Inicio: los comprobantes que esperan, con «Sí entró», «No entró» y «Entró otro monto» (docs/WHATSAPP_INTERNO.md).
 *
 * Todo lo decide el servidor (`dcasa.za.comprobante`: quién puede, cuánto falta, qué se registra). «Sí entró» manda el
 * monto que la persona vio: si cambió mientras tanto, el servidor no registra nada y lo dice.
 */
import { Component, onWillUnmount, useState } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { useService } from "@web/core/utils/hooks";

const CADA_CUANTO = 60000;

export class PagosPorValidar extends Component {
    static template = "dcasa_interfaz.PagosPorValidar";
    static props = { datos: Object, dinero: Function };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.aviso = useService("notification");
        // `abierto`: el pago que se está contestando y qué se tocó ("si" y "otro" piden confirmar; "no", el motivo).
        this.state = useState({ datos: this.props.datos, abierto: null, que: "", motivo: "", ocupado: false, error: "" });
        const reloj = browser.setInterval(() => this.refrescar(), CADA_CUANTO);
        onWillUnmount(() => browser.clearInterval(reloj));
    }

    async refrescar() {
        if (this.state.abierto || this.state.ocupado || document.hidden) {
            return;
        }
        const datos = await this.orm.silent.call("dcasa.za.comprobante", "inicio_pagos", []).catch(() => null);
        if (datos && !this.state.abierto && !this.state.ocupado) {
            this.state.datos = datos;
        }
    }

    abrir(fila, que) {
        Object.assign(this.state, { abierto: fila.id, que, motivo: "", error: "" });
    }

    volver() {
        Object.assign(this.state, { abierto: null, que: "", motivo: "", error: "" });
    }

    siEntro(fila) {
        return this.contestar("inicio_si_entro", [fila.id, fila.monto], `Registraste ${this.props.dinero(fila.monto)} de ${fila.orden}.`);
    }

    otroMonto(fila) {
        return this.contestar("inicio_otro_monto", [fila.id], `El pago de ${fila.orden} queda para resolver en Odoo.`);
    }

    noEntro(fila, motivo) {
        if (motivo.trim().length < 3) {
            this.state.error = "Escribe por qué no entró.";
            return;
        }
        return this.contestar("inicio_no_entro", [fila.id, motivo], `El pago de ${fila.orden} quedó rechazado.`);
    }

    async contestar(metodo, argumentos, listo) {
        if (this.state.ocupado) {
            return;
        }
        Object.assign(this.state, { ocupado: true, error: "" });
        try {
            const datos = await this.orm.call("dcasa.za.comprobante", metodo, argumentos);
            this.volver();
            this.state.datos = datos;
            this.aviso.add(listo, { type: "success" });
        } catch (error) {
            // No se registró nada: se dice aquí mismo, al lado del pago.
            this.state.error = error?.data?.message || "No se pudo guardar. Revisa la conexión y vuelve a intentar.";
        } finally {
            this.state.ocupado = false;
        }
    }

    verComprobante(fila) {
        return this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "dcasa.za.comprobante",
            res_id: fila.id,
            views: [[false, "form"]],
        });
    }

    verTodos() {
        return this.action.doAction("dcasa_zona_ataque.accion_za_comprobantes");
    }
}
