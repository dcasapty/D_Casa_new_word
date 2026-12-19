/**
 * La franja del pedido en la ficha del cliente: «Pedido S04053: Pago › Bodega › Chofer» (rediseño de Hillary, aprobado
 * por el dueño el 2026-12-19). Sale solo si el cliente ya mandó un comprobante a Caja o tiene una venta pagada.
 *
 *  - Pago: lo dice Caja (por validar, pagado o rechazado con su motivo). La Zona nunca valida pagos.
 *  - Bodega: se avisa sola cuando la venta queda pagada; «Avisar a bodega» deja otra nota en la salida.
 *  - Chofer: lo dice «Mandar al chofer» (``dcasa_choferes``); sin ese módulo, el paso no sale.
 */
import { Component, onMounted, useEnv, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { mensajeDeError } from "@dcasa_conversaciones/js/utilidades";
import { haceCuanto } from "./formato";
import { MODELO } from "./store";

/** Lo que se dice del chofer, por el estado de la venta frente a los choferes. */
export const TEXTO_DEL_CHOFER = {
    con_chofer: "En camino",
    ofrecida: "Ofrecido a los choferes",
    lista: "Listo para mandar",
    espera: "Espera",
};

/** El paso del chofer de una venta (o ``null`` si no hay módulo de choferes o la venta no sale en su lista). */
export function pasoDelChofer(datos, ordenId) {
    const fila = (datos?.ordenes || []).find((o) => o.id === ordenId);
    if (!fila) {
        return null;
    }
    const listo = fila.estado === "con_chofer";
    return { estado: fila.estado, texto: TEXTO_DEL_CHOFER[fila.estado] || "Espera", clase: listo ? "o_hecho" : "o_espera" };
}

export class ZaFranjaPedido extends Component {
    static template = "dcasa_zona_ataque.FranjaPedido";
    static props = { casoId: Number };

    setup() {
        this.za = useState(useEnv().za);
        this.orm = useService("orm");
        this.state = useState({ datos: null, chofer: null, error: "", avisando: false, avisada: false });
        onMounted(() => this.cargar());
    }

    get metodos() {
        return this.za.estado.funciones || [];
    }

    async cargar() {
        try {
            this.state.datos = await this.orm.silent.call(MODELO, "za_franja_pedido", [this.props.casoId]);
            this.state.chofer = null;
            if (this.state.datos && this.metodos.includes("za_chofer_estado")) {
                const choferes = await this.orm.silent.call(MODELO, "za_chofer_estado", [this.props.casoId]);
                this.state.chofer = pasoDelChofer(choferes, this.state.datos.orden.id);
            }
        } catch {
            // La franja es una ayuda: si falla, la ficha sigue igual (sin franja).
            this.state.datos = null;
        }
    }

    get pago() {
        return this.state.datos.pago;
    }

    get bodega() {
        return this.state.datos.bodega;
    }

    claseDe(estado) {
        return { pagado: "o_hecho", salio: "o_hecho", avisada: "o_hecho", rechazado: "o_mal" }[estado] || "o_espera";
    }

    cuando(iso) {
        return iso ? haceCuanto(iso) : "";
    }

    async avisar() {
        if (this.state.avisando) {
            return;
        }
        this.state.avisando = true;
        this.state.error = "";
        try {
            await this.orm.call(MODELO, "za_avisar_a_bodega", [this.props.casoId, this.state.datos.orden.id]);
            this.state.avisada = true;
            await this.cargar();
        } catch (error) {
            this.state.error = mensajeDeError(error);
        } finally {
            this.state.avisando = false;
        }
    }
}
