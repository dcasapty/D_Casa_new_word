/**
 * «🚚 ¿Cómo se entrega?» y la tarjeta «📍 zona · Envío $X», UNA sola vez para la Zona y para Conversaciones (aprobado por
 * la dueña, 2026-12-22). Aquí solo se pinta: los precios, los permisos y lo que ya no se puede cambiar los decide el
 * servidor (``dcasa.envio.reglas``, models/envio_reglas.py).
 *
 * Cada pantalla pasa un ``puerta`` con lo que sabe hacer:
 *   entrega(ordenId, opcion, extra)  → contestar «¿Cómo se entrega?»      → {orden, envio, mensaje} o null (se canceló)
 *   sumar(tarjetaId, ordenId)        → «Sumar a la cotización»            → {orden, envio, mensaje, ya_estaba}
 *   pedir(ordenId)                   → mandarle el enlace del mapa        → {ya_estaba, …} o null
 *   reenviar(ordenId)                → volver a mandar la cotización      → algo si salió, null si no
 *   abrirEnvio()                     → abrir «🚚 Envío»
 *   alCambiar()                      → poner al día la pantalla
 */
import { Component, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { mensajeDeError } from "@dcasa_conversaciones/js/utilidades";

const ICONOS = { domicilio: "fa-truck", ferguson: "fa-cube", uno_express: "fa-paper-plane-o", retiro: "fa-home" };

/** Lo común de los dos: un botón a la vez y el error o lo que pasó, en palabras sencillas. */
class ConPuerta extends Component {
    setup() {
        this.notification = useService("notification");
        this.state = useState({ ocupado: "", error: "", ...this.inicial });
    }

    async hacer(clave, accion, { exito = (r) => r.mensaje } = {}) {
        if (this.state.ocupado) {
            return null;
        }
        this.state.ocupado = clave;
        this.state.error = "";
        try {
            const r = await accion();
            if (r) {
                const texto = exito(r);
                if (texto) {
                    this.notification.add(texto, { type: "success" });
                }
                await this.props.puerta.alCambiar();
            }
            return r;
        } catch (error) {
            this.state.error = mensajeDeError(error);
            return null;
        } finally {
            this.state.ocupado = "";
        }
    }

    pedir(ordenId) {
        return this.hacer("pedir", () => this.props.puerta.pedir(ordenId), {
            exito: (r) => (r.ya_estaba ? "Ya se lo mandaste hace un momento." : "Le mandaste el enlace del mapa."),
        });
    }

    reenviar(ordenId) {
        return this.hacer("reenviar", () => this.props.puerta.reenviar(ordenId), { exito: () => "Cotización mandada con el total de ahora." });
    }
}

export class DcComoSeEntrega extends ConPuerta {
    static template = "dcasa_zona_ataque.ComoSeEntrega";
    static props = { datos: Object, puerta: Object, puede: Boolean };

    get inicial() {
        return { ordenId: null, abierto: false, monto: "", otraCasa: false };
    }

    get ordenes() {
        return this.props.datos.ordenes || [];
    }

    /** La que se eligió; si no, la primera sin decidir; si no, la primera. */
    get orden() {
        return this.ordenes.find((o) => o.id === this.state.ordenId) || this.ordenes.find((o) => !o.opcion && !o.freno) || this.ordenes[0] || null;
    }

    get opciones() {
        const o = this.orden;
        const d = this.props.datos;
        const domicilio = o.opcion === "domicilio" && !["envio"].includes(o.falta) ? o.precio_texto : "";
        return [
            { clave: "domicilio", nombre: "A domicilio", precio: domicilio },
            { clave: "ferguson", nombre: "Sucursal de Ferguson", precio: o.ferguson_no ? "" : o.ferguson_texto, no: o.ferguson_no },
            ...(d.uno_express ? [{ clave: "uno_express", nombre: "Uno Express", precio: o.opcion === "uno_express" ? o.precio_texto : "Tarifa por confirmar" }] : []),
            ...(d.retiro ? [{ clave: "retiro", nombre: "Retira en la tienda", precio: "Sin envío" }] : []),
        ].map((x) => ({ ...x, icono: ICONOS[x.clave], activa: x.clave === o.opcion }));
    }

    get icono() {
        return ICONOS[this.orden.opcion] || "fa-truck";
    }

    /** Se ven las cuatro formas: nadie lo ha dicho, o se tocó «Cambiar». */
    get eligiendo() {
        return this.props.puede && !this.orden.freno && (!this.orden.opcion || this.state.abierto);
    }

    /** «¿A la misma casa?»: va a domicilio, falta el envío y compró antes con una casa confirmada. */
    get casa() {
        const o = this.orden;
        return this.props.puede && !o.freno && o.opcion === "domicilio" && o.falta === "envio" && !this.state.otraCasa ? this.props.datos.casa : null;
    }

    /** El enlace del mapa que se le pidió para esta cotización (o sin decir para cuál). */
    get esperando() {
        const e = this.props.datos.esperando;
        return e && (!e.orden_id || e.orden_id === this.orden.id) ? e : null;
    }

    alElegirOrden(ev) {
        this.state.ordenId = Number(ev.target.value);
        this.state.abierto = false;
        this.state.error = "";
    }

    alternar() {
        this.state.abierto = !this.state.abierto;
    }

    async elegir(opcion) {
        const id = this.orden.id;
        this.state.ordenId = id;   // la barra no salta a otra cotización al ponerse al día
        const r = await this.hacer(opcion, () => this.props.puerta.entrega(id, opcion, {}));
        if (r) {
            this.state.abierto = false;
        }
    }

    misma() {
        const id = this.orden.id;
        this.state.ordenId = id;
        return this.hacer("misma", () => this.props.puerta.entrega(id, "domicilio", { misma_casa: true }));
    }

    otra() {
        this.state.otraCasa = true;
        this.props.puerta.abrirEnvio();
    }

    async ponerMonto() {
        const monto = Number(String(this.state.monto).replace(",", ".").trim());
        if (!Number.isFinite(monto) || monto <= 0) {
            this.state.error = "Escribe el precio del envío por Uno Express, en dólares.";
            return;
        }
        const id = this.orden.id;
        this.state.ordenId = id;
        const r = await this.hacer("monto", () => this.props.puerta.entrega(id, "uno_express", { monto }));
        if (r) {
            this.state.monto = "";
        }
    }
}

export class DcTarjetaUbicacion extends ConPuerta {
    static template = "dcasa_zona_ataque.TarjetaUbicacion";
    static props = { t: Object, puerta: Object };

    get inicial() {
        return { eligiendo: false };
    }

    get t() {
        return this.props.t;
    }

    /** A cuáles se puede sumar: las que todavía no llevan este envío. */
    get porSumar() {
        return this.t.ordenes.filter((o) => !o.sumado);
    }

    get sumadas() {
        return this.t.ordenes.filter((o) => o.sumado);
    }

    get cambiadas() {
        return this.t.ordenes.filter((o) => o.sumado && o.total_cambio);
    }

    /** Con una sola cotización se suma de una vez; con varias, la persona escoge cuál. */
    sumar() {
        if (this.porSumar.length === 1) {
            return this.sumarA(this.porSumar[0]);
        }
        this.state.eligiendo = !this.state.eligiendo;
    }

    async sumarA(orden) {
        await this.hacer("sumar", () => this.props.puerta.sumar(this.t.id, orden.id));
        this.state.eligiendo = false;
    }
}
