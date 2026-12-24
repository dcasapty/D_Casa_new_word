/**
 * La línea del pedido (Pago → Bodega → Chofer y «¿Cómo se entrega?») y la tarjeta «📍 zona · Envío $X», UNA sola vez para la
 * Zona y para Conversaciones (aprobado por la dueña, 2026-12-22). Aquí solo se pinta: en qué paso va, los precios, los
 * permisos y lo que ya no se puede cambiar los decide el servidor (``dcasa.pedido.linea`` y ``dcasa.envio.reglas``).
 *
 * Cada pantalla pasa un ``puerta`` con lo que sabe hacer:
 *   entrega(ordenId, opcion, extra)  → contestar «¿Cómo se entrega?»      → {orden, envio, mensaje} o null (se canceló)
 *   sumar(tarjetaId, ordenId)        → «Sumar a la cotización»            → {orden, envio, mensaje, ya_estaba}
 *   pedir(ordenId)                   → mandarle el enlace del mapa        → {ya_estaba, …} o null
 *   reenviar(ordenId)                → volver a mandar la cotización      → algo si salió, null si no
 *   accion(ordenId, clave, datos)    → el botón de la línea (mandar al chofer, pedir otra foto…) → {mensaje, avisos}
 *   abrirEnvio()                     → abrir «🚚 Envío»
 *   alCambiar()                      → poner al día la pantalla
 */
import { Component, useExternalListener, useRef, useState } from "@odoo/owl";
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

/** Los dibujos de los tres pasos. El tercero cambia con la forma de entrega (chofer, transportista o retiro). */
const ICONOS_DE_PASO = {
    pago: "fa-money", bodega: "fa-cube", chofer: "fa-truck", ferguson: "fa-building-o", uno_express: "fa-paper-plane-o", retiro: "fa-shopping-bag",
};
const COMO_VA = { hecho: "(listo)", ahora: "(en esto va)", mal: "(hay un problema)", espera: "(todavía no)" };
const SIN_LINEA = { paso: "", pasos: [], motivo: "", accion: null };
const PEDIR_OTRA_FOTO = "Hola, no pudimos confirmar tu pago con la foto que nos mandaste. ¿Me mandas otra foto del comprobante, "
    + "completa y que se lea bien? Gracias.";

export class DcComoSeEntrega extends ConPuerta {
    static template = "dcasa_zona_ataque.ComoSeEntrega";
    static props = { datos: Object, puerta: Object, puede: Boolean, slots: { type: Object, optional: true } };

    setup() {
        super.setup();
        this.raiz = useRef("raiz");
        this.iconosDePaso = ICONOS_DE_PASO;
        this.comoVa = COMO_VA;
        // Lo que se abre encima del chat se cierra con Esc o tocando afuera.
        useExternalListener(document, "pointerdown", (ev) => {
            if (this.state.abierto && !this.state.ocupado && this.raiz.el && !this.raiz.el.contains(ev.target)) {
                this.state.abierto = "";
            }
        }, { capture: true });
        useExternalListener(document, "keydown", (ev) => {
            if (ev.key === "Escape" && this.state.abierto) {
                ev.stopPropagation();
                this.state.abierto = "";
            }
        }, { capture: true });
    }

    get inicial() {
        return { ordenId: null, abierto: "", monto: "", otraCasa: false, texto: PEDIR_OTRA_FOTO, avisos: [] };
    }

    /** Los pedidos del cliente, el que manda primero (lo ordena el servidor). */
    get ordenes() {
        return this.props.datos.pedidos || [];
    }

    get orden() {
        return this.ordenes.find((o) => o.id === this.state.ordenId) || this.ordenes[0] || null;
    }

    get linea() {
        return this.orden.linea || SIN_LINEA;
    }

    /** Lo chico debajo de un paso. El motivo de un problema va completo en su renglón: aquí no se repite. */
    textoDe(paso) {
        return paso.estado === "mal" && this.linea.motivo ? "" : paso.texto;
    }

    get puedeCambiar() {
        return this.props.puede && !this.orden.freno;
    }

    /** ``{forma, donde, completo}`` de cómo se entrega: «A domicilio · La Chorrera». */
    get entrega() {
        const o = this.orden;
        if (!o.opcion) {
            return { forma: "", donde: "¿Cómo se entrega?", completo: "Escoge cómo se entrega" };
        }
        let donde = "";
        if (o.falta === "envio") {
            donde = this.esperando?.estado === "esperando" ? "Esperando ubicación" : "Falta el envío";
        } else if (o.falta === "tarifa") {
            donde = "Falta la tarifa";
        } else if (o.opcion === "domicilio") {
            donde = o.zona;
        }
        return { forma: o.nombre, donde, completo: [o.nombre, o.zona, o.precio_texto].filter(Boolean).join(" · ") };
    }

    get opciones() {
        const o = this.orden;
        const d = this.props.datos;
        const uno = o.opcion === "uno_express" && !o.falta;
        return [
            { clave: "domicilio", nombre: "A domicilio", nota: o.zona || "Con su zona y su ubicación", precio: o.opcion === "domicilio" && !o.falta ? o.precio_texto : "" },
            { clave: "ferguson", nombre: "Sucursal de Ferguson", nota: "El cliente la recoge en su sucursal", precio: o.ferguson_no ? "" : o.ferguson_texto, no: o.ferguson_no },
            ...(d.uno_express ? [{ clave: "uno_express", nombre: "Uno Express", nota: uno ? "" : "Tarifa por confirmar", precio: uno ? o.precio_texto : "" }] : []),
            ...(d.retiro ? [{ clave: "retiro", nombre: "Retira en la tienda", nota: "Sin envío", precio: "" }] : []),
        ].map((x) => ({ ...x, icono: ICONOS[x.clave], activa: x.clave === o.opcion }));
    }

    get icono() {
        return ICONOS[this.orden.opcion] || "fa-truck";
    }

    /** «¿A la misma casa?»: va a domicilio, falta el envío y compró antes con una casa confirmada. */
    get casa() {
        const o = this.orden;
        return this.puedeCambiar && o.opcion === "domicilio" && o.falta === "envio" && !this.state.otraCasa ? this.props.datos.casa : null;
    }

    /** El enlace del mapa que se le pidió para esta cotización (o sin decir para cuál). */
    get esperando() {
        const e = this.props.datos.esperando;
        return e && (!e.orden_id || e.orden_id === this.orden.id) ? e : null;
    }

    /** El cliente tiene una cotización con otro total: se dice aquí y en ningún otro lado. */
    get cambio() {
        return this.orden.total_cambio ? this.orden : this.ordenes.find((o) => o.total_cambio) || null;
    }

    alElegirOrden(ev) {
        Object.assign(this.state, { ordenId: Number(ev.target.value), abierto: "", error: "", avisos: [] });
    }

    alternar(que) {
        if (que === "detalle" && !this.props.slots?.detalle) {
            return;
        }
        this.state.abierto = this.state.abierto === que ? "" : que;
        this.state.error = "";
    }

    async elegir(opcion) {
        const id = this.orden.id;
        this.state.ordenId = id;   // la línea no salta a otro pedido al ponerse al día
        const r = await this.hacer(opcion, () => this.props.puerta.entrega(id, opcion, {}));
        if (r && !(r.orden || this.orden).falta) {
            this.state.abierto = "";
        }
    }

    async misma() {
        const id = this.orden.id;
        this.state.ordenId = id;
        if (await this.hacer("misma", () => this.props.puerta.entrega(id, "domicilio", { misma_casa: true }))) {
            this.state.abierto = "";
        }
    }

    otra() {
        this.state.otraCasa = true;
        this.abrirEnvio();
    }

    abrirEnvio() {
        this.state.abierto = "";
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
        if (await this.hacer("monto", () => this.props.puerta.entrega(id, "uno_express", { monto }))) {
            Object.assign(this.state, { monto: "", abierto: "" });
        }
    }

    /** El botón de la línea. «Pedir otra foto» primero deja ver (y cambiar) el mensaje; lo demás se hace de una vez. */
    actuar() {
        const { clave } = this.linea.accion;
        return clave === "otra_foto" ? this.alternar("otra_foto") : this.mandarAccion(clave, {});
    }

    async pedirFoto() {
        if (await this.mandarAccion("otra_foto", { texto: this.state.texto })) {
            Object.assign(this.state, { abierto: "", texto: PEDIR_OTRA_FOTO });
        }
    }

    async mandarAccion(clave, datos) {
        const id = this.orden.id;
        this.state.ordenId = id;
        this.state.avisos = [];
        const r = await this.hacer("accion", () => this.props.puerta.accion(id, clave, datos));
        this.state.avisos = r?.avisos || [];
        return r;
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
