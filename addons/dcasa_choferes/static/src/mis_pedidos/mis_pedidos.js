/**
 * «Mis pedidos» (docs/CHOFERES.md): todo lo que vendió la persona de la Zona y a quién le toca cada pedido, en cuadros. Página
 * propia; la pestaña «Entregas» de la Zona ya no existe.
 *
 * El servidor (``dcasa.mis.pedidos``) decide en qué paso va cada pedido y qué botón lleva; aquí solo se pinta. Tocar el cuadro
 * abre el chat del cliente (la Zona si hay caso; si no, Conversaciones). El botón hace UNA cosa: los que piden un dato (qué foto
 * va a Caja, cómo se entrega, qué se le escribe al cliente) abren una ventana corta.
 */
import { Component, onMounted, onWillUnmount, useEffect, useRef, useState } from "@odoo/owl";
import { Dialog } from "@web/core/dialog/dialog";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { cuando, dolares, mensajeDeError } from "@dcasa_conversaciones/js/utilidades";

const MODELO = "dcasa.mis.pedidos";
const CADA_CUANTO_MS = 60_000;
const ESPERA_AL_ESCRIBIR_MS = 300;

/** Al volver del chat, la página sigue donde se dejó (misma pestaña y misma persona). */
const recordado = { pestana: "activos", personaId: 0 };

// ----------------------------------------------------------------------------------------------------------------------------
// Las ventanas cortas de los botones que piden un dato
// ----------------------------------------------------------------------------------------------------------------------------

/** Lo común: manda la acción, muestra el error ahí mismo y se cierra cuando salió bien. */
class VentanaDeAccion extends Component {
    static components = { Dialog };
    static props = { pedido: Object, hacer: Function, abrirChat: Function, close: Function };

    setup() {
        this.orm = useService("orm");
        this.state = useState({ enviando: false, error: "", ...this.estadoInicial() });
    }

    estadoInicial() {
        return {};
    }

    async mandar(datos) {
        const s = this.state;
        if (s.enviando) {
            return;
        }
        s.enviando = true;
        s.error = "";
        try {
            await this.props.hacer(datos);
            this.props.close();
        } catch (error) {
            s.error = mensajeDeError(error);
            s.enviando = false;
        }
    }

    irAlChat() {
        this.props.close();
        this.props.abrirChat();
    }
}

/** «Mandar a Caja»: cuál de las fotos que mandó el cliente es el comprobante, y cómo dijo que pagó. */
export class VentanaCaja extends VentanaDeAccion {
    static template = "dcasa_choferes.MisPedidosCaja";

    setup() {
        super.setup();
        this.formas = [["yappy", "Yappy"], ["transferencia", "Transferencia"], ["otra", "Otra"]];
        onMounted(() => this.cargar());
    }

    estadoInicial() {
        return { cargando: true, fotos: [], mensajeId: 0, forma: "" };
    }

    async cargar() {
        const s = this.state;
        const casoId = this.props.pedido.casoId;
        try {
            const [chat, enCaja] = await Promise.all([
                this.orm.call("dcasa.za.caso", "za_mensajes", [casoId, null, 100]),
                this.orm.call("dcasa.za.caso", "za_comprobantes", ["todos", 100, casoId]),
            ]);
            const usados = new Set(enCaja.comprobantes.map((c) => c.mensaje_id));
            s.fotos = [...chat.qr.mensajes, ...chat.oficial.mensajes]
                .filter((m) => m.autor === "cliente" && !usados.has(m.id))
                .flatMap((m) => m.adjuntos.filter((a) => ["imagen", "documento"].includes(a.tipo)).slice(0, 1).map((a) => ({
                    id: m.id, cuando: cuando(m.ts), miniatura: a.miniatura, nombre: a.nombre, ts: m.ts,
                })))
                .sort((a, b) => (a.ts < b.ts ? 1 : -1));
            // La más nueva queda escogida: casi siempre es el comprobante que acaba de llegar.
            s.mensajeId = s.fotos[0]?.id || 0;
        } catch (error) {
            s.error = mensajeDeError(error);
        } finally {
            s.cargando = false;
        }
    }
}

/** «Elegir entrega»: retira en la tienda (un toque) o a domicilio (se cotiza en el chat, con su zona y su punto). */
export class VentanaEntrega extends VentanaDeAccion {
    static template = "dcasa_choferes.MisPedidosEntrega";
}

/** «Pedir otra foto»: el mensaje para el cliente, ya escrito y que se puede cambiar. */
export class VentanaOtraFoto extends VentanaDeAccion {
    static template = "dcasa_choferes.MisPedidosOtraFoto";

    estadoInicial() {
        return { texto: "Hola, no pudimos confirmar tu pago con la foto que nos mandaste. ¿Me mandas otra foto del comprobante, "
            + "completa y que se lea bien? Gracias." };
    }
}

const VENTANAS = { caja: VentanaCaja, entrega: VentanaEntrega, otra_foto: VentanaOtraFoto };

// ----------------------------------------------------------------------------------------------------------------------------
// Un cuadro
// ----------------------------------------------------------------------------------------------------------------------------

export class TarjetaDePedido extends Component {
    static template = "dcasa_choferes.MisPedidosTarjeta";
    static props = { pedido: Object, ocupado: Boolean, conDia: { type: Boolean, optional: true }, alAbrir: Function, alActuar: Function };

    get monto() {
        return dolares(this.props.pedido.monto);
    }

    /** «Cama queen · La Chorrera»; sin destino todavía, solo el producto. */
    get linea() {
        return [this.props.pedido.producto, this.props.pedido.destino].filter(Boolean).join(" · ");
    }

    get entregado() {
        return this.props.pedido.paso === "entregado";
    }

    get textoDelEstado() {
        const p = this.props.pedido;
        if (!this.entregado || !p.hora) {
            return p.estado;
        }
        return this.props.conDia ? `${p.estado}, ${p.dia_texto.toLowerCase()}, ${p.hora}` : `${p.estado}, ${p.hora}`;
    }
}

// ----------------------------------------------------------------------------------------------------------------------------
// La página
// ----------------------------------------------------------------------------------------------------------------------------

export class MisPedidos extends Component {
    static template = "dcasa_choferes.MisPedidos";
    static components = { TarjetaDePedido };
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.campo = useRef("campo");
        this.state = useState({
            cargando: true, error: "", exito: "", avisos: [], ocupado: 0,
            pestana: recordado.pestana, personaId: recordado.personaId,
            activos: [], hoy: [], gerencia: false, personas: [],
            buscador: false, texto: "", buscando: false, encontrados: null, sigueBusqueda: null,
            anteriores: null, sigueAnteriores: null, cargandoAnteriores: false,
        });
        this.version = 0;
        // La lupa del celular: con el campo ya pintado, se puede escribir de una vez.
        useEffect((abierto) => {
            if (abierto) {
                this.campo.el?.focus();
            }
        }, () => [this.state.buscador]);
        const refrescar = () => {
            if (document.visibilityState === "visible" && !this.state.ocupado && !this.state.cargando) {
                this.cargar({ callado: true });
            }
        };
        onMounted(() => {
            this.cargar();
            this.reloj = setInterval(refrescar, CADA_CUANTO_MS);
            document.addEventListener("visibilitychange", refrescar);
        });
        onWillUnmount(() => {
            this.version++;
            clearInterval(this.reloj);
            clearTimeout(this.espera);
            document.removeEventListener("visibilitychange", refrescar);
        });
    }

    // --- Lo que se ve ---------------------------------------------------------------------------------------------------------

    get secciones() {
        const s = this.state;
        return [
            { id: "persona", titulo: "Te toca a ti", pedidos: s.activos.filter((p) => p.toca === "persona") },
            { id: "otros", titulo: "En manos de otros", pedidos: s.activos.filter((p) => p.toca === "otros") },
        ].filter((seccion) => seccion.pedidos.length);
    }

    /** Los entregados de antes, agrupados por día (vienen del más nuevo al más viejo). */
    get dias() {
        const dias = [];
        for (const pedido of this.state.anteriores || []) {
            if (dias.at(-1)?.id !== pedido.dia) {
                dias.push({ id: pedido.dia, titulo: pedido.dia_texto, pedidos: [] });
            }
            dias.at(-1).pedidos.push(pedido);
        }
        return dias;
    }

    irA(pestana) {
        this.state.pestana = recordado.pestana = pestana;
    }

    // --- Cargar ---------------------------------------------------------------------------------------------------------------

    async cargar({ callado = false } = {}) {
        const s = this.state;
        const version = ++this.version;
        s.cargando = !callado;
        try {
            const r = await (callado ? this.orm.silent : this.orm).call(MODELO, "panel", [s.personaId || null]);
            if (version !== this.version) {
                return;
            }
            Object.assign(s, { activos: r.activos, hoy: r.entregados_hoy, gerencia: r.gerencia, personas: r.personas, error: "" });
        } catch (error) {
            if (version === this.version && !callado) {
                s.error = mensajeDeError(error);
            }
        } finally {
            if (version === this.version) {
                s.cargando = false;
            }
        }
    }

    async elegirPersona(ev) {
        const s = this.state;
        s.personaId = recordado.personaId = Number(ev.target.value) || 0;
        s.anteriores = null;
        s.sigueAnteriores = null;
        await Promise.all([this.cargar(), s.texto.trim() ? this.buscar() : null]);
    }

    async verAnteriores() {
        const s = this.state;
        if (s.cargandoAnteriores) {
            return;
        }
        s.cargandoAnteriores = true;
        const persona = s.personaId;
        try {
            const r = await this.orm.call(MODELO, "dias_anteriores", [persona || null, s.sigueAnteriores]);
            if (persona === s.personaId) {
                s.anteriores = [...(s.anteriores || []), ...r.pedidos];
                s.sigueAnteriores = r.sigue;
            }
        } catch (error) {
            s.error = mensajeDeError(error);
        } finally {
            s.cargandoAnteriores = false;
        }
    }

    // --- El buscador ------------------------------------------------------------------------------------------------------------

    abrirBuscador() {
        this.state.buscador = !this.state.buscador;
        if (!this.state.buscador) {
            this.limpiarBusqueda();
        }
    }

    limpiarBusqueda() {
        clearTimeout(this.espera);
        this.busqueda = (this.busqueda || 0) + 1;
        Object.assign(this.state, { texto: "", encontrados: null, sigueBusqueda: null, buscando: false });
    }

    alEscribir(ev) {
        this.state.texto = ev.target.value;
        clearTimeout(this.espera);
        if (!this.state.texto.trim()) {
            this.limpiarBusqueda();
            return;
        }
        this.espera = setTimeout(() => this.buscar(), ESPERA_AL_ESCRIBIR_MS);
    }

    async buscar({ mas = false } = {}) {
        const s = this.state;
        const numero = (this.busqueda = (this.busqueda || 0) + 1);
        s.buscando = true;
        try {
            const r = await this.orm.call(MODELO, "buscar", [s.texto, s.personaId || null, mas ? s.sigueBusqueda : 0]);
            if (numero === this.busqueda) {
                s.encontrados = mas ? [...s.encontrados, ...r.pedidos] : r.pedidos;
                s.sigueBusqueda = r.sigue;
            }
        } catch (error) {
            s.error = mensajeDeError(error);
        } finally {
            if (numero === this.busqueda) {
                s.buscando = false;
            }
        }
    }

    // --- Tocar el cuadro: el chat del cliente -------------------------------------------------------------------------------------

    async abrirChat(pedido) {
        try {
            const r = await this.orm.call(MODELO, "chat", [pedido.id]);
            if (r.orden_id) {
                return this.action.doAction({
                    type: "ir.actions.act_window", res_model: "sale.order", res_id: r.orden_id, views: [[false, "form"]],
                });
            }
            const [xmlid, params] = r.caso_id
                ? ["dcasa_zona_ataque.accion_za_pantalla", { caso_id: r.caso_id }]
                : ["dcasa_conversaciones.accion_conversaciones", { conversacion_id: r.conversacion_id }];
            const accion = await this.action.loadAction(xmlid);
            await this.action.doAction({ ...accion, params: { ...accion.params, ...params } });
        } catch (error) {
            this.state.error = mensajeDeError(error);
        }
    }

    // --- El botón ---------------------------------------------------------------------------------------------------------------

    async actuar(pedido) {
        const s = this.state;
        s.error = s.exito = "";
        s.avisos = [];
        if (pedido.accion === "chat") {
            return this.abrirChat(pedido);
        }
        const Ventana = VENTANAS[pedido.accion];
        if (!Ventana) {
            return this.hacer(pedido).catch((error) => {
                s.error = mensajeDeError(error);
            });
        }
        let casoId = 0;
        if (pedido.accion === "caja") {
            casoId = (await this.orm.call(MODELO, "chat", [pedido.id])).caso_id;
        }
        this.dialog.add(Ventana, {
            pedido: { ...pedido, casoId },
            hacer: (datos) => this.hacer(pedido, datos),
            abrirChat: () => this.abrirChat(pedido),
        });
    }

    /** Hace la acción una sola vez y vuelve a cargar (también si el servidor dijo que el pedido cambió). */
    async hacer(pedido, datos = {}) {
        const s = this.state;
        if (s.ocupado) {
            return;
        }
        s.ocupado = pedido.id;
        try {
            const r = await this.orm.call(MODELO, "accion", [pedido.id, pedido.accion, datos]);
            s.exito = `${pedido.cliente}: ${r.mensaje}`;
            s.avisos = r.avisos;
        } finally {
            s.ocupado = 0;
            await this.cargar({ callado: true });
            if (s.encontrados) {
                await this.buscar();
            }
        }
    }
}

registry.category("actions").add("dcasa_choferes.mis_pedidos", MisPedidos);
