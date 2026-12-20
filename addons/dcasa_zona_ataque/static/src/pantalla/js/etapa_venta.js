/**
 * La etiqueta de venta en la Zona (pedido del dueño, 2026-12-20: «la Zona como un Super CRM de ventas»): el menú de
 * Conversaciones (``@dcasa_conversaciones/js/etapa_venta``) con la API de la Zona (``za_poner_etapa_venta``,
 * models/etapa_venta.py). Va en la cabecera del chat (la etiqueta se ve siempre; un toque abre sus opciones y otro la pone); también la ven las vendedoras.
 * Un cliente que ya compró solo muestra la cadena (Compró · Espera envío · Ya tiene su pedido · Completado).
 */
import { Component, useEnv, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { mensajeDeError } from "@dcasa_conversaciones/js/utilidades";
import { DcasaEtapaVenta } from "@dcasa_conversaciones/js/etapa_venta";
import { MODELO } from "./store";

export class ZaEtapaVenta extends Component {
    static template = "dcasa_zona_ataque.EtapaVenta";
    static components = { DcasaEtapaVenta };
    static props = {
        casoId: Number,
        tarjeta: { type: [Object, { value: null }], optional: true },
        alCambiar: { type: Function, optional: true },
    };

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.za = useState(useEnv().za);
    }

    get etapa() {
        return this.props.tarjeta?.etapa_venta || null;
    }

    get soloCadena() {
        return this.props.tarjeta?.etapa === "cerrado";
    }

    get hayCompra() {
        return this.soloCadena || this.props.tarjeta?.desenlace?.clave === "compro";
    }

    async poner(clave, { motivo = null, fecha = null, nota = null } = {}) {
        try {
            const r = await this.orm.call(MODELO, "za_poner_etapa_venta", [this.props.casoId, clave, motivo, fecha, nota]);
            this.notification.add(r.resultado || "Listo.", { type: "success" });
            if (this.props.alCambiar) {
                await this.props.alCambiar(r, { clave, fecha });
            }
            this.za.refrescar();
            return true;
        } catch (error) {
            this.notification.add(mensajeDeError(error), { type: "danger" });
            return false;
        }
    }
}
