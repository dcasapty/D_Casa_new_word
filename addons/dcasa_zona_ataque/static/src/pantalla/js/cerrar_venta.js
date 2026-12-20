/**
 * «Cerrar venta»: el panel que se abre al lado del chat para cotizar y cobrar sin salir de la conversación: buscar un
 * producto (con su precio «+ ITBMS» y las existencias REALES), armar la cotización, el envío, mandar por el QR la
 * cotización, las fotos, cómo pagar y la factura, ver en qué quedó cada comprobante y, ya pagada, cerrar la venta.
 *
 * Reglas que esta pantalla cuida (el servidor las vuelve a exigir):
 *  - Los precios salen del catálogo: aquí nunca se escribe un precio. El descuento solo se ofrece si Gerencia autorizó
 *    un tope para la Zona (``descuento_max_pct``); si el servidor lo rechaza, se muestra su error tal cual.
 *  - La persona NO valida pagos: solo Caja. La pantalla lo dice claro; «Cerrar venta a mano» solo aparece cuando el
 *    dinero ya está confirmado (por Caja o por la pasarela de la tienda).
 *  - La cotización que se edita es la que armó la Zona. Si el cliente tiene una de una vendedora, se muestra aparte y
 *    sin tocarla. Arriba se elige cuál de las de la Zona se cambia («Cotización: [S04053 ▾] · + Nueva»); «+ Nueva»
 *    arma OTRA (``za_cotizar(…, nueva=True)``) y la que el cliente ya tiene queda como está (2026-12-19).
 *  - Las cuentas las hace el servidor: después de cada cambio se vuelve a pedir la ficha (``alCambiar``) y de ahí sale lo
 *    que se ve.
 */
import { Component, onWillUnmount, useEffect, useEnv, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { dolares, mensajeDeError } from "@dcasa_conversaciones/js/utilidades";
import {
    FORMAS_DE_PAGO, NOMBRES_DE_ESTADO, diaCorto, existenciasTexto, fechaDeDia, precioMasItbms,
} from "./formato";
import { CATEGORIA } from "./funciones";
import { MODELO } from "./store";

const ESTADOS_EDITABLES = ["draft", "sent"];
const ESTADOS_PARA_COBRAR = ["draft", "sent", "sale"];
const ESPERA_DE_BUSQUEDA = 350;
const MAX_RESULTADOS = 8;
const MAX_CANTIDAD = 999;
/** Lo que dice el servidor cuando una forma de pago todavía no está encendida en esta instalación. */
const NO_HABILITADA = /no está habilitado/i;

/**
 * Las líneas de una cotización agrupadas como se ven: cada producto con sus piezas (si es un combo). Quita el envío (va
 * aparte). Cada grupo conserva la línea del producto y sus ``piezas``.
 */
export function agruparLineas(lineas) {
    const grupos = [];
    for (const linea of lineas || []) {
        if (linea.es_envio) {
            continue;
        }
        if (linea.es_pieza) {
            const ultimo = grupos[grupos.length - 1];
            if (ultimo) {
                ultimo.piezas.push(linea);
            }
            continue;
        }
        grupos.push({ ...linea, piezas: [] });
    }
    return grupos;
}

/**
 * La lista COMPLETA que ``za_cotizar`` quiere (la que debe quedar): ``{producto_id, cantidad, descuento_pct,
 * elecciones}``. Un combo lleva sus piezas como ``elecciones`` ({grupo: producto}) para que se rearme igual. Nunca lleva
 * precios: salen del catálogo.
 */
export function lineasParaCotizar(grupos) {
    return grupos.map((grupo) => {
        const fila = { producto_id: grupo.producto_id, cantidad: grupo.cantidad };
        if (grupo.descuento_pct) {
            fila.descuento_pct = grupo.descuento_pct;
        }
        const elecciones = {};
        for (const pieza of grupo.piezas || []) {
            if (pieza.grupo_id) {
                elecciones[pieza.grupo_id] = pieza.producto_id;
            }
        }
        if (grupo.es_combo && Object.keys(elecciones).length) {
            fila.elecciones = elecciones;
        }
        return fila;
    });
}

/** El nombre de un producto sin el «[CÓDIGO]» que Odoo le pone delante. */
export function nombreCorto(nombre) {
    return String(nombre || "").replace(/^\[[^\]]*\]\s*/, "");
}

/** Un número que escribió la persona («5», «5,5», «5 %») → número, o ``null`` si no es uno. */
export function numeroDe(texto) {
    const limpio = String(texto === null || texto === undefined ? "" : texto).replace("%", "").replace(",", ".").trim();
    if (!limpio) {
        return null;
    }
    const n = Number(limpio);
    return Number.isFinite(n) ? n : null;
}

export class ZaCerrarVenta extends Component {
    static template = "dcasa_zona_ataque.CerrarVenta";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.za = useState(useEnv().za);
        this.formasDePago = FORMAS_DE_PAGO;
        this.reloj = null;
        this.vBusqueda = 0;
        this.state = useState({
            busqueda: "", buscando: false, resultados: null, errorBusqueda: "",
            cantidades: {}, descuentos: {}, variantes: {},
            lugar: "", ocupado: "", error: "", exito: "", avisos: [], envio: null, reenviar: false,
            ordenDePago: null, formasNoDisponibles: {}, confirmandoCierre: null, cierre: null,
            enlace: null, copiado: false,
            // Qué cotización de la Zona se arma: ``nueva`` (una en blanco, sin guardar todavía) o la elegida (``null``:
            // la última sin confirmar).
            nueva: false, ordenElegida: null,
        });
        onWillUnmount(() => clearTimeout(this.reloj));
        // «Armar una nueva» o «Cambiar» desde la caja o «Ver más»: el detalle deja el pedido en el almacén de la Zona.
        useEffect(() => {
            const pedido = this.za.cotizacionPedida;
            if (pedido && pedido.casoId === this.caso?.id) {
                this.za.cotizacionPedida = null;
                this.state.nueva = !!pedido.nueva;
                this.state.ordenElegida = pedido.nueva ? null : pedido.ordenId;
                this.state.avisos = [];
                this.state.error = "";
                this.state.exito = "";
            }
        }, () => [this.za.cotizacionPedida]);
    }

    // ------------------------------------------------------------------
    // Lo que se deduce de la ficha
    // ------------------------------------------------------------------

    get caso() {
        return this.props.caso;
    }

    get ordenes() {
        return this.caso?.ordenes || [];
    }

    /** Las cotizaciones de la Zona que todavía se pueden cambiar (la más nueva primero). */
    get editables() {
        return this.ordenes.filter((o) => o.de_la_zona && ESTADOS_EDITABLES.includes(o.estado));
    }

    /** La cotización de la Zona que se está armando: la elegida, o la última sin confirmar; ``null`` si es una nueva. */
    get mia() {
        if (this.state.nueva) {
            return null;
        }
        const elegida = this.state.ordenElegida;
        return (elegida && this.editables.find((o) => o.id === elegida)) || this.editables[0] || null;
    }

    /** «+ Nueva»: la próxima vez que se agregue un producto se crea OTRA cotización (la que hay no cambia). */
    nuevaCotizacion() {
        this.state.nueva = true;
        this.state.ordenElegida = null;
        this.state.avisos = [];
        this.state.envio = null;
        this.state.error = "";
        this.state.exito = "";
    }

    alElegirCotizacion(ev) {
        const valor = ev.target.value;
        this.state.nueva = valor === "nueva";
        this.state.ordenElegida = valor === "nueva" ? null : Number(valor);
        this.state.avisos = [];
        this.state.envio = null;
    }

    /** Cotizaciones de una vendedora (u otra persona) del mismo cliente: se ven, no se tocan. */
    get ajenas() {
        return this.ordenes.filter((o) => !o.de_la_zona && ESTADOS_EDITABLES.includes(o.estado));
    }

    get grupos() {
        return agruparLineas(this.mia?.lineas);
    }

    get envioLinea() {
        return (this.mia?.lineas || []).find((l) => l.es_envio) || null;
    }

    /** El tope de descuento de la Zona (vacío: nadie puede dar descuento y el campo ni se ofrece). */
    get tope() {
        const tope = this.caso?.descuento_max_pct;
        return tope ? tope : null;
    }

    get cobrables() {
        return this.ordenes.filter((o) => ESTADOS_PARA_COBRAR.includes(o.estado) && o.total > 0);
    }

    get ordenDePagoId() {
        const elegida = this.state.ordenDePago;
        if (elegida && this.cobrables.some((o) => o.id === elegida)) {
            return elegida;
        }
        return (this.mia && this.mia.total > 0 ? this.mia.id : this.cobrables[0]?.id) || null;
    }

    get ordenDePago() {
        return this.cobrables.find((o) => o.id === this.ordenDePagoId) || null;
    }

    get facturas() {
        return this.ordenes.flatMap((o) => (o.facturas || []).map((f) => ({ ...f, orden: o.numero })));
    }

    /** Ventas con el pago ya confirmado que todavía no volvieron al panel de ventas. */
    get porCerrar() {
        return this.ordenes.filter((o) => ["sale", "done"].includes(o.estado) && o.pago_confirmado && !o.cerrada);
    }

    get yaCerradas() {
        return this.ordenes.filter((o) => o.cerrada);
    }

    /** Ventas confirmadas a las que Caja todavía no les confirma el pago. */
    get esperandoPago() {
        return this.ordenes.filter((o) => ["sale", "done"].includes(o.estado) && !o.pago_confirmado && !o.cerrada);
    }

    /** Las formas de pago que el servidor dijo que todavía no están encendidas, con sus mismas palabras. */
    get formasSinHabilitar() {
        return this.formasDePago
            .filter((f) => this.state.formasNoDisponibles[f.clave])
            .map((f) => ({ clave: f.clave, nombre: f.nombre, motivo: this.state.formasNoDisponibles[f.clave] }));
    }

    /** Los comprobantes de ESTE cliente (sin imagen): los carga el detalle y se los pasa. */
    get comprobantes() {
        return this.props.comprobantes || [];
    }

    get hayLineas() {
        return this.grupos.length > 0;
    }

    get puedeMandarCotizacion() {
        return !!this.mia && this.mia.total > 0 && !this.state.ocupado;
    }

    /** El aviso del buscador del servidor: trae «%%» (un % escapado de más); aquí se dice con uno solo. */
    get avisoDeBusqueda() {
        return String(this.state.resultados?.aviso || "").replace(/%%/g, "%");
    }

    /** Los avisos del servidor, menos el de «ya se la mandaste» (la pantalla ya lo dice junto al botón). */
    get avisos() {
        return this.state.avisos.filter((a) => !/^Ya se la mandaste/.test(a));
    }

    nombreDeEstado(estado) {
        return NOMBRES_DE_ESTADO[estado] || estado;
    }

    // ------------------------------------------------------------------
    // Buscar y agregar
    // ------------------------------------------------------------------

    alEscribirBusqueda(ev) {
        this.state.busqueda = ev.target.value;
        clearTimeout(this.reloj);
        this.reloj = setTimeout(() => this.buscar(), ESPERA_DE_BUSQUEDA);
    }

    alTeclearBusqueda(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            clearTimeout(this.reloj);
            this.buscar();
        }
    }

    async buscar() {
        const s = this.state;
        const texto = s.busqueda.trim();
        const version = ++this.vBusqueda;
        s.errorBusqueda = "";
        if (texto.length < 2) {
            s.resultados = null;
            s.buscando = false;
            return;
        }
        s.buscando = true;
        try {
            const r = await this.orm.silent.call(MODELO, "za_buscar_productos", [texto, MAX_RESULTADOS]);
            if (version === this.vBusqueda) {
                s.resultados = r;
            }
        } catch (error) {
            if (version === this.vBusqueda) {
                s.resultados = null;
                s.errorBusqueda = mensajeDeError(error);
            }
        } finally {
            if (version === this.vBusqueda) {
                s.buscando = false;
            }
        }
    }

    cantidadDe(p) {
        const c = this.state.cantidades[p.id];
        return c === undefined ? 1 : c;
    }

    descuentoDe(p) {
        const d = this.state.descuentos[p.id];
        return d === undefined ? "" : d;
    }

    varianteDe(p) {
        const v = this.state.variantes[p.id];
        return v === undefined ? (p.variantes[0] ? p.variantes[0].producto_id : null) : v;
    }

    /** La variante elegida de un producto con varias medidas o colores (o él mismo si solo tiene una). */
    elegidaDe(p) {
        if (!p.variantes.length) {
            return p;
        }
        const id = this.varianteDe(p);
        return p.variantes.find((v) => v.producto_id === id) || p.variantes[0];
    }

    productoIdDe(p) {
        return p.producto_id || this.elegidaDe(p).producto_id || null;
    }

    precioDe(p) {
        return this.elegidaDe(p).precio_texto || precioMasItbms(this.elegidaDe(p).precio);
    }

    existenciasDe(p) {
        return existenciasTexto(this.elegidaDe(p).existencias);
    }

    sinExistencias(p) {
        const libres = this.elegidaDe(p).existencias;
        return libres !== null && libres !== undefined && libres <= 0;
    }

    alCambiarCantidadBusqueda(p, ev) {
        this.state.cantidades = { ...this.state.cantidades, [p.id]: ev.target.value };
    }

    alCambiarDescuentoBusqueda(p, ev) {
        this.state.descuentos = { ...this.state.descuentos, [p.id]: ev.target.value };
    }

    alElegirVariante(p, ev) {
        this.state.variantes = { ...this.state.variantes, [p.id]: Number(ev.target.value) };
    }

    /** Agrega el producto a la cotización de la Zona (la crea si no hay): el precio lo pone el catálogo. */
    async agregar(p) {
        const s = this.state;
        const productoId = this.productoIdDe(p);
        if (!productoId) {
            s.error = "Elige la medida o el color antes de agregarlo.";
            return;
        }
        const cantidad = Math.max(1, Math.min(MAX_CANTIDAD, Math.round(numeroDe(this.cantidadDe(p)) || 1)));
        const descuento = this.tope ? numeroDe(this.descuentoDe(p)) : null;
        const lineas = lineasParaCotizar(this.grupos);
        const igual = lineas.find((l) => l.producto_id === productoId && !l.elecciones);
        if (igual) {
            igual.cantidad = Math.min(MAX_CANTIDAD, igual.cantidad + cantidad);
            if (descuento) {
                igual.descuento_pct = descuento;
            }
        } else {
            lineas.push({ producto_id: productoId, cantidad, ...(descuento ? { descuento_pct: descuento } : {}) });
        }
        if (await this.guardar(lineas)) {
            this.state.cantidades = { ...this.state.cantidades, [p.id]: 1 };
            this.state.descuentos = { ...this.state.descuentos, [p.id]: "" };
        }
    }

    // ------------------------------------------------------------------
    // La cotización
    // ------------------------------------------------------------------

    /** Manda la lista COMPLETA al servidor (``za_cotizar``) y vuelve a pedir la ficha. Devuelve si se pudo. */
    async guardar(lineas, { envio = null } = {}) {
        const s = this.state;
        if (s.ocupado) {
            return false;
        }
        s.ocupado = "cotizar";
        s.error = "";
        s.exito = "";
        try {
            const kwargs = {};
            if (s.nueva) {
                kwargs.nueva = true;
            } else if (this.mia) {
                kwargs.orden_id = this.mia.id;
            }
            if (envio) {
                kwargs.envio = envio;
            }
            const r = await this.orm.call(MODELO, "za_cotizar", [this.caso.id, lineas], kwargs);
            if (s.nueva) {
                // Ya existe: desde ahora se arma ESA (la del cliente sigue como estaba).
                s.nueva = false;
                s.ordenElegida = r.id;
                s.exito = "Cotización nueva " + r.numero + ": la que ya tenía el cliente no cambió.";
            }
            s.avisos = r.avisos || [];
            s.reenviar = !!r.reenviar;
            if (envio) {
                s.envio = r.envio || null;
            }
            await this.props.alCambiar();
            return true;
        } catch (error) {
            s.error = mensajeDeError(error);
            return false;
        } finally {
            s.ocupado = "";
        }
    }

    alCambiarCantidad(grupo, ev) {
        const cantidad = Math.round(numeroDe(ev.target.value) || 0);
        if (cantidad < 1 || cantidad === grupo.cantidad) {
            ev.target.value = grupo.cantidad;
            return;
        }
        return this.guardar(this.conCambio(grupo, { cantidad: Math.min(MAX_CANTIDAD, cantidad) }));
    }

    alCambiarDescuento(grupo, ev) {
        const descuento = numeroDe(ev.target.value) || 0;
        if (descuento === (grupo.descuento_pct || 0)) {
            return;
        }
        return this.guardar(this.conCambio(grupo, { descuento_pct: descuento }));
    }

    /** La lista de ahora con un cambio en un producto. */
    conCambio(grupo, cambio) {
        return lineasParaCotizar(this.grupos.map((g) => (g.linea_id === grupo.linea_id ? { ...g, ...cambio } : g)));
    }

    async quitar(linea) {
        const s = this.state;
        if (s.ocupado) {
            return;
        }
        s.ocupado = "quitar";
        s.error = "";
        s.exito = "";
        try {
            const r = await this.orm.call(MODELO, "za_quitar_linea", [this.caso.id, linea.linea_id], { orden_id: this.mia.id });
            s.avisos = r.avisos || [];
            await this.props.alCambiar();
        } catch (error) {
            s.error = mensajeDeError(error);
        } finally {
            s.ocupado = "";
        }
    }

    // ------------------------------------------------------------------
    // El envío
    // ------------------------------------------------------------------

    alEscribirLugar(ev) {
        this.state.lugar = ev.target.value;
    }

    alTeclearLugar(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            this.cotizarEnvio();
        }
    }

    /** Cotiza el envío con la calculadora del servidor; si el lugar no está claro, dice qué falta. */
    async cotizarEnvio(opcion = null) {
        const lugar = opcion ? null : this.state.lugar.trim();
        if (!this.hayLineas || (!opcion && !lugar)) {
            this.state.error = !this.hayLineas ? "Primero agrega un producto: el envío se suma a la cotización." : "Escribe a dónde va el envío (el barrio, el PH o un punto de referencia).";
            return;
        }
        const envio = opcion ? { lugar_id: opcion.lugar_id } : { lugar };
        await this.guardar(lineasParaCotizar(this.grupos), { envio });
    }

    /** Lo que dice el servidor del envío, con sus palabras. */
    get textoDelEnvio() {
        const e = this.state.envio;
        if (!e) {
            return "";
        }
        return e.frase || e.frase_para_el_cliente || e.mensaje || "";
    }

    quitarEnvio() {
        return this.quitar(this.envioLinea);
    }

    /** «Retira en la tienda»: sin envío; Bodega lo pone para retirar y no le cae a un chofer. */
    async retiraEnLaTienda() {
        if (!this.hayLineas) {
            this.state.error = "Primero agrega un producto a la cotización.";
            return;
        }
        await this.guardar(lineasParaCotizar(this.grupos), { envio: { retiro: true } });
    }

    /** «Sucursal de Ferguson» (2026-12-19): lo retira en una sucursal; lleva el flete de la tienda a Ferguson. */
    async retiraEnFerguson() {
        if (!this.hayLineas) {
            this.state.error = "Primero agrega un producto a la cotización.";
            return;
        }
        await this.guardar(lineasParaCotizar(this.grupos), { envio: { ferguson: true } });
    }

    /** Cómo se entrega la cotización y qué le falta (``entrega_obligatoria.py``), si el servidor lo dice. */
    get entrega() {
        return this.mia?.entrega || null;
    }

    /** «📍 Ubicación y envío»: abre «🚚 Envío» al lado del chat (pedir o pegar su ubicación, calcular con ella). */
    abrirEnvio() {
        this.za.herramientaPedida = { casoId: this.caso.id, id: "envio", vez: Date.now() };
    }

    // ------------------------------------------------------------------
    // Mandar por el QR
    // ------------------------------------------------------------------

    /** Una llamada que manda algo al cliente: se apaga todo mientras va, se dice qué pasó y se pone al día la ficha. */
    async mandar(clave, llamada, textoOk) {
        const s = this.state;
        if (s.ocupado) {
            return;
        }
        s.ocupado = clave;
        s.error = "";
        s.exito = "";
        try {
            const r = await llamada();
            s.exito = r.ya_estaba ? "Eso ya había salido: no se mandó otra vez." : r.programado ? "Quedó programado." : textoOk;
            this.za.cargarEsfuerzo();
            await this.props.alCambiar();
        } catch (error) {
            s.error = mensajeDeError(error);
            return mensajeDeError(error);
        } finally {
            s.ocupado = "";
        }
    }

    enviarCotizacion() {
        return this.mandar("cotizacion", () => this.orm.call(MODELO, "za_enviar_cotizacion", [this.caso.id], { orden_id: this.mia.id }),
            "Cotización mandada por el QR.");
    }

    enviarFoto(p) {
        return this.mandar("foto:" + p.id, () => this.orm.call(MODELO, "za_enviar_foto_catalogo", [this.caso.id, p.id]),
            "Foto mandada por el QR.");
    }

    async enviarPago(forma) {
        const orden = this.ordenDePago;
        if (!orden) {
            this.state.error = "Primero arma la cotización: sin una venta no hay cómo cobrar.";
            return;
        }
        const error = await this.mandar("pago:" + forma.clave, () => this.orm.call(MODELO, "za_enviar_pago", [this.caso.id, orden.id, forma.clave]),
            forma.nombre + ": se lo dijiste al cliente.");
        if (error && NO_HABILITADA.test(error)) {
            this.state.formasNoDisponibles = { ...this.state.formasNoDisponibles, [forma.clave]: error };
        }
    }

    enviarFactura(factura) {
        return this.mandar("factura:" + factura.id, () => this.orm.call(MODELO, "za_enviar_factura", [this.caso.id, factura.id]),
            "Factura " + factura.numero + " mandada por el QR.");
    }

    alElegirOrdenDePago(ev) {
        this.state.ordenDePago = Number(ev.target.value);
    }

    // ------------------------------------------------------------------
    // El enlace de pago (el cliente paga el total sin iniciar sesión; solo con sus datos completos)
    // ------------------------------------------------------------------

    /** Lo que dijo el servidor del enlace, solo si es del pedido que está elegido ahora. */
    get enlace() {
        const e = this.state.enlace;
        return e && e.ordenId === this.ordenDePagoId ? e : null;
    }

    async pedirEnlace() {
        const s = this.state;
        const orden = this.ordenDePago;
        if (s.ocupado) {
            return;
        }
        if (!orden) {
            s.error = "Primero arma la cotización: sin una venta no hay enlace de pago.";
            return;
        }
        s.ocupado = "enlace";
        s.error = "";
        s.exito = "";
        s.copiado = false;
        try {
            const r = await this.orm.call(MODELO, "za_enlace_de_pago", [this.caso.id, orden.id]);
            s.enlace = { ...r, ordenId: orden.id };
        } catch (error) {
            s.enlace = null;
            s.error = mensajeDeError(error);
        } finally {
            s.ocupado = "";
        }
    }

    async copiarEnlace() {
        const enlace = this.enlace?.enlace;
        if (!enlace) {
            return;
        }
        try {
            await navigator.clipboard.writeText(enlace);
            this.state.copiado = true;
        } catch {
            this.state.error = "No se pudo copiar solo: selecciona el enlace y cópialo a mano.";
        }
    }

    /** «Enviar al cliente»: el mismo camino de «Pagar en el sitio» (por el chat del caso, con todos sus frenos). */
    enviarEnlace() {
        return this.mandar("enlace:enviar", () => this.orm.call(MODELO, "za_enviar_pago", [this.caso.id, this.enlace.ordenId, "web"]),
            "Enlace de pago mandado al cliente.");
    }

    /** Abre la ficha del cliente para completar lo que falta; al cerrarla se vuelve a revisar. */
    completarDatos() {
        const id = this.enlace?.partner_id;
        if (!id) {
            return;
        }
        this.action.doAction({
            type: "ir.actions.act_window", res_model: "res.partner", res_id: id, views: [[false, "form"]], target: "new",
        }, { onClose: () => this.pedirEnlace() });
    }

    // ------------------------------------------------------------------
    // Cerrar a mano (solo con el pago ya confirmado)
    // ------------------------------------------------------------------

    pedirCierre(orden) {
        this.state.confirmandoCierre = this.state.confirmandoCierre === orden.id ? null : orden.id;
    }

    async cerrarAMano(orden) {
        const s = this.state;
        if (s.ocupado) {
            return;
        }
        s.ocupado = "cierre";
        s.error = "";
        try {
            const r = await this.orm.call(MODELO, "za_cerrar_venta", [this.caso.id, orden.id]);
            s.cierre = { numero: orden.numero, entrega: r.entrega || null, yaEstaba: !!r.ya_estaba };
            s.confirmandoCierre = null;
            await this.props.alCambiar();
            this.za.refrescar();
        } catch (error) {
            s.error = mensajeDeError(error);
        } finally {
            s.ocupado = "";
        }
    }

    get textoDelCierre() {
        const c = this.state.cierre;
        if (!c) {
            return "";
        }
        if (c.yaEstaba) {
            return "La venta " + c.numero + " ya había pasado a ventas.";
        }
        return c.entrega ? "La venta pasó a ventas; le tocó a " + c.entrega.nombre + "." : "La venta pasó a ventas.";
    }

    // ------------------------------------------------------------------
    // Para las plantillas
    // ------------------------------------------------------------------

    nombreCorto(nombre) {
        return nombreCorto(nombre);
    }

    dolares(valor) {
        return dolares(valor);
    }

    precioMasItbms(valor) {
        return precioMasItbms(valor);
    }

    fechaDeDia(texto) {
        return fechaDeDia(texto);
    }

    diaCorto(texto) {
        return diaCorto(texto);
    }
}

registry.category(CATEGORIA).add("cerrar_venta", { Componente: ZaCerrarVenta });
