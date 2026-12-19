/**
 * La franja del pedido en la ficha del cliente (boceto de Hillary, «Franja del pedido: cuándo aparece y qué muestra»,
 * 2026-12-19): «S04053 · 💵 Pago → 📦 Bodega → 🚚 Chofer», en tres tarjetitas. Sale SOLO si hay un pago en camino o
 * hecho (un comprobante mandado a Caja o una venta pagada); un cliente que solo preguntó o tiene cotización no la ve.
 *
 *  - Pago: lo dice Caja o la pasarela de la web (por validar, pagado o rechazado con su motivo). La Zona nunca lo declara.
 *  - Bodega: se avisa sola cuando la venta queda pagada; «Avisar a bodega» / «Avisar otra vez» deja otra nota.
 *  - Chofer: siempre se ve (gris mientras espera el pago). «Mandar al chofer» solo cuando está pagado y listo; en camino
 *    dice con quién y deja poner en la caja el aviso «sale hoy» para el cliente; «Se devolvió», «No estuvo en casa»,
 *    reprogramada… con los botones que ya existen en el tablero de entregas (``dcasa_choferes``: ``za_franja_accion``).
 *
 * Se pone al día sola con el reloj de la pantalla (``za.tick``, cada 20 s) y cuando cambian los comprobantes del cliente
 * (``senal``): si Caja valida o rechaza mientras la ficha está abierta, la franja cambia sin cerrar y abrir.
 */
import { Component, onMounted, useEffect, useEnv, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { mensajeDeError } from "@dcasa_conversaciones/js/utilidades";
import { fechaYHora, haceCuanto, horaDeTurno } from "./formato";
import { MODELO } from "./store";

/** Cómo se pinta cada estado de un paso: ``o_hecho`` (verde, con ✓), ``o_mal`` (rojo, con ✕), ``o_activo`` (lo que
 * está pasando ahora), ``o_espera`` (gris: todavía no le toca). */
export const CLASE_DEL_ESTADO = {
    pagado: "o_hecho", avisada: "o_hecho", salio: "o_hecho", entregada: "o_hecho", recibida: "o_hecho",
    rechazado: "o_mal", devuelta: "o_mal", no_estuvo: "o_mal",
    por_validar: "o_activo", por_avisar: "o_activo", lista: "o_activo", ofrecida: "o_activo", en_camino: "o_activo",
    reprogramada: "o_activo", falta: "o_activo", retiro: "o_activo",
    espera: "o_espera",
};

/** «9:05 a. m.» si fue hoy (hora de Panamá); si no, «jue 17 dic, 9:05 a. m.». */
export function horaDelPago(iso, ahora = Date.now()) {
    if (!iso) {
        return "";
    }
    const dia = (t) => new Date(t - 5 * 3600 * 1000).toISOString().slice(0, 10);
    return dia(new Date(iso).getTime()) === dia(ahora) ? horaDeTurno(iso) : fechaYHora(iso);
}

/** La línea chica de un paso («en Caja hace 2 min», «Caja · 9:05 a. m.», «"El monto no cuadra"»). */
export function detalleDelPaso(paso, ahora = Date.now()) {
    if (!paso) {
        return "";
    }
    const detalle = paso.detalle || "";
    if (paso.estado === "pagado") {
        const hora = horaDelPago(paso.cuando, ahora);
        return [detalle, hora].filter(Boolean).join(" · ");
    }
    if (paso.estado === "rechazado") {
        return detalle ? "«" + detalle + "»" : "";
    }
    if (paso.estado === "por_validar" && paso.cuando) {
        return [detalle, haceCuanto(paso.cuando, ahora)].filter(Boolean).join(" ");
    }
    return detalle;
}

export class ZaFranjaPedido extends Component {
    static template = "dcasa_zona_ataque.FranjaPedido";
    static props = {
        casoId: Number,
        // Cambia cuando cambian los comprobantes del cliente (se manda uno, Caja lo resuelve): la franja se recarga.
        senal: { type: String, optional: true },
        // Pone un texto en la caja de escribir (el aviso «sale hoy»): sale por el camino normal de la Zona.
        ponerTexto: { type: Function, optional: true },
    };

    setup() {
        this.za = useState(useEnv().za);
        this.orm = useService("orm");
        this.state = useState({ datos: null, error: "", ocupado: "", hecho: "", ultimo: "", avisos: [] });
        this.version = 0;
        onMounted(() => this.cargar());
        // El reloj de la pantalla (20 s) y los comprobantes: la franja no se queda vieja con la ficha abierta.
        let primera = true;
        useEffect(() => {
            if (primera) {
                primera = false;
                return;
            }
            this.cargar();
        }, () => [this.za.tick, this.props.senal]);
    }

    get metodos() {
        return this.za.estado.funciones || [];
    }

    async cargar() {
        const version = ++this.version;
        try {
            const datos = await this.orm.silent.call(MODELO, "za_franja_pedido", [this.props.casoId]);
            if (version === this.version) {
                this.state.datos = datos;
            }
        } catch {
            // La franja es una ayuda: si falla, la ficha sigue igual (se queda lo último que se vio).
        }
    }

    get pago() {
        return this.state.datos.pago;
    }

    get bodega() {
        return this.state.datos.bodega;
    }

    get chofer() {
        return this.state.datos.chofer || { estado: "espera", texto: "Chofer", detalle: "espera el pago", acciones: [], avisos: [] };
    }

    claseDe(paso) {
        return CLASE_DEL_ESTADO[paso?.estado] || "o_espera";
    }

    detalleDe(paso) {
        return detalleDelPaso(paso);
    }

    /** El texto grande del paso de Bodega («Bodega avisada», «Salió de bodega» o solo «Bodega»). */
    get textoDeBodega() {
        return this.bodega.texto || "Bodega";
    }

    get puedeAccionar() {
        return this.metodos.includes("za_franja_accion");
    }

    get acciones() {
        return this.puedeAccionar ? this.chofer.acciones || [] : [];
    }

    /** El aviso «sale hoy» se puede poner en la caja (con chofer en camino y la caja a mano). */
    get puedeAvisarSaleHoy() {
        return !!(this.chofer.texto_sale_hoy && this.props.ponerTexto);
    }

    avisarSaleHoy() {
        this.props.ponerTexto(this.chofer.texto_sale_hoy);
        this.state.hecho = "El aviso quedó en la caja: revísalo y envíalo tú.";
        this.state.ultimo = "sale_hoy";
    }

    async avisar() {
        if (this.state.ocupado) {
            return;
        }
        this.state.ocupado = "bodega";
        this.state.error = "";
        this.state.hecho = "";
        try {
            this.state.datos = await this.orm.call(MODELO, "za_avisar_a_bodega", [this.props.casoId, this.state.datos.orden.id]);
            this.state.hecho = "Listo: bodega tiene la nota para alistar.";
            this.state.ultimo = "bodega";
        } catch (error) {
            this.state.error = mensajeDeError(error);
        } finally {
            this.state.ocupado = "";
        }
    }

    async accionar(accion) {
        if (this.state.ocupado) {
            return;
        }
        if (accion.peligro && !window.confirm(accion.texto + ": el chofer deja de verlo y vuelve a la lista de los choferes. ¿Seguro?")) {
            return;
        }
        this.state.ocupado = accion.clave;
        this.state.error = "";
        this.state.hecho = "";
        this.state.avisos = [];
        try {
            const r = await this.orm.call(MODELO, "za_franja_accion", [this.props.casoId, this.state.datos.orden.id, accion.clave], {
                entrega: accion.entrega || null,
            });
            this.state.hecho = r.mensaje || "Listo.";
            this.state.ultimo = accion.clave;
            this.state.avisos = r.avisos || [];
            if (r.franja) {
                this.state.datos = r.franja;
            }
        } catch (error) {
            this.state.error = mensajeDeError(error);
            await this.cargar();
        } finally {
            this.state.ocupado = "";
        }
    }
}
