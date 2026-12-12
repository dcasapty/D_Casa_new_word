/**
 * «Mandar al chofer» (Zona de Ataque, tanda 5): la persona de la Zona (o Gerencia) manda al chofer el pedido ya cerrado y
 * con el pago validado, y le avisa por WhatsApp con un enlace.
 *
 * Se enchufa a la pantalla de la Zona como una función más (lugar ``caso``: se abre al lado del cliente), sin tocar el
 * módulo de la Zona: ``registry.category("dcasa_za_funciones")``. Se enciende solo si el servidor trae sus dos métodos
 * (``za_chofer_estado`` y ``za_mandar_al_chofer``, de ``dcasa_choferes``).
 *
 * Reglas que esta pantalla cuida (el servidor las vuelve a exigir):
 *  - El botón solo manda lo que ya está listo: pago completo validado por Caja y salida de bodega lista. Si falta algo, la
 *    pantalla dice qué en palabras sencillas (el servidor lo calcula).
 *  - «Avisar a <nombre> por WhatsApp» es solo un enlace con el mensaje ya escrito (número de la entrega y zona): el sistema
 *    NO envía nada por su cuenta. Nunca lleva datos del cliente, dinero ni dirección.
 *  - Mandar dos veces no repite nada.
 */
import { Component, onMounted, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { mensajeDeError } from "@dcasa_conversaciones/js/utilidades";
import { CATEGORIA } from "@dcasa_zona_ataque/pantalla/js/funciones";

const MODELO = "dcasa.za.caso";

/** Lo que se dice de cada estado de una venta frente a los choferes. */
export const TEXTO_DEL_ESTADO = {
    con_chofer: "Ya la lleva un chofer",
    ofrecida: "Ya está en la lista de los choferes",
    lista: "Lista para mandar",
    espera: "Todavía no se puede mandar",
};

/** El nombre de pila de un chofer («Alejandro Flores» → «Alejandro»). */
export function nombreDePila(nombre) {
    return String(nombre || "").trim().split(/\s+/)[0] || "";
}

export class ZaMandarChofer extends Component {
    static template = "dcasa_choferes.MandarChofer";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.state = useState({ cargando: true, error: "", datos: null, ocupado: 0, resultado: null });
        onMounted(() => this.cargar());
    }

    get caso() {
        return this.props.caso;
    }

    get ordenes() {
        return this.state.datos?.ordenes || [];
    }

    async cargar() {
        const s = this.state;
        s.error = "";
        try {
            s.datos = await this.orm.call(MODELO, "za_chofer_estado", [this.caso.id]);
        } catch (error) {
            s.error = mensajeDeError(error);
        } finally {
            s.cargando = false;
        }
    }

    async mandar(orden) {
        const s = this.state;
        if (s.ocupado) {
            return;
        }
        s.ocupado = orden.id;
        s.error = "";
        s.resultado = null;
        try {
            const r = await this.orm.call(MODELO, "za_mandar_al_chofer", [this.caso.id, orden.id]);
            s.resultado = { numero: orden.numero, mensaje: r.mensaje, avisos: r.avisos || [] };
            await this.cargar();
        } catch (error) {
            s.error = mensajeDeError(error);
        } finally {
            s.ocupado = 0;
        }
    }

    textoDelEstado(estado) {
        return TEXTO_DEL_ESTADO[estado] || "";
    }

    nombreDePila(nombre) {
        return nombreDePila(nombre);
    }
}

registry.category(CATEGORIA).add("mandar_chofer", {
    Componente: ZaMandarChofer,
    etiqueta: "Mandar al chofer",
    icono: "fa-truck",
    lugar: "caso",
    orden: 20,
    metodos: ["za_chofer_estado", "za_mandar_al_chofer"],
});
