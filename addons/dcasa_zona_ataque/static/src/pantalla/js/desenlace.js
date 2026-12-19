/**
 * «En qué quedó» en la Zona (decisión del dueño, 2026-12-19): ✅ Compró · 🚚 En entrega · 📦 Entregado · ❌ Perdido ·
 * ⏰ Volver a escribir el…, la línea «¿Ya compró? No hagas nada, se cierra solo · ¿No quiere? Toca ⋯ › Perdido» y las
 * acciones. Envuelve el componente de Conversaciones (``@dcasa_conversaciones/js/desenlace``): el mismo vocabulario
 * en las dos pantallas. Guarda con ``za_marcar_desenlace`` (models/desenlace.py), que vuelve a exigir todo: «Compró» a
 * mano solo una persona y con nota, «Perdido» con las reglas de «Descartar», una fecha que todavía no pasó.
 *
 * Dónde se monta (ver el informe de esta pieza):
 *  - en la ficha del cliente (``xml/detalle.xml``, debajo de la cabecera) con ``modo="'todo'"`` hoy; cuando la cabecera
 *    tenga su menú «⋯», ahí ``modo="'etiqueta'"`` (la etiqueta y la ayuda) y dentro de «⋯» ``modo="'acciones'"``.
 *  - ``alCambiar(respuesta)``: quien lo monta recarga la ficha (la respuesta trae ``desenlace`` y ``resultado``). La
 *    ficha se queda abierta para que se vea en qué quedó; la cola lo saca sola en su siguiente vuelta.
 */
import { Component } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { mensajeDeError } from "@dcasa_conversaciones/js/utilidades";
import { DcasaDesenlace } from "@dcasa_conversaciones/js/desenlace";
import { MODELO } from "./store";

export class ZaDesenlace extends Component {
    static template = "dcasa_zona_ataque.Desenlace";
    static components = { DcasaDesenlace };
    static props = {
        casoId: Number,
        tarjeta: { type: [Object, { value: null }], optional: true },
        modo: { type: String, optional: true },
        alCambiar: { type: Function, optional: true },
    };

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
    }

    get desenlace() {
        return this.props.tarjeta?.desenlace || null;
    }

    get cerrado() {
        const etapa = this.props.tarjeta?.etapa;
        return etapa === "cerrado" || etapa === "perdido";
    }

    get puedeMarcarCompro() {
        return !!this.desenlace?.puede_marcar_compro;
    }

    /** «↩ Sigue abierto» solo devuelve a la cola un caso que quedó para «Volver a escribir». */
    get puedeSeguir() {
        return this.desenlace?.clave === "volver";
    }

    async marcar(accion, { motivo = null, fecha = null, nota = null } = {}) {
        try {
            const r = await this.orm.call(MODELO, "za_marcar_desenlace", [this.props.casoId, accion, motivo, fecha, nota]);
            this.notification.add(r.resultado || "Listo.", { type: "success" });
            if (this.props.alCambiar) {
                await this.props.alCambiar(r);
            }
            return true;
        } catch (error) {
            this.notification.add(mensajeDeError(error), { type: "danger" });
            return false;
        }
    }
}
