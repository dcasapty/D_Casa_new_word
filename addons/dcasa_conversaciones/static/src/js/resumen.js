/**
 * «Resumen» de Juan: los números del periodo que se elija (hoy, ayer, 7, 30 o 90 días, 12 meses, este mes, el mes
 * pasado, un mes cualquiera o un «desde / hasta» de hasta un año) con lo que Odoo ya guarda, comparados con el periodo
 * anterior, y el día por día en un gráfico de barras y una tabla (``serie.js``). Sin cifras inventadas: lo que no se
 * puede calcular se muestra como «—» o «sin datos antes». La tasa de cierre sale en una tarjeta del periodo elegido y,
 * abajo, en una tabla con todos los periodos.
 */
import { Component, onMounted, onWillUnmount, useRef, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { SerieDelResumen } from "./serie";
import { RefrescoPeriodico, dolares, mensajeDeError, numero } from "./utilidades";

// Los periodos de la tabla de la tasa de cierre y del Reparto: siempre los mismos cinco.
export const PERIODOS = [
    { id: "hoy", nombre: "Hoy" },
    { id: "7_dias", nombre: "7 días" },
    { id: "30_dias", nombre: "30 días" },
    { id: "90_dias", nombre: "90 días" },
    { id: "12_meses", nombre: "12 meses" },
];

// Los botones del Resumen, en su orden. «Elegir un mes» y «Desde / Hasta» abren sus propios campos.
export const PERIODOS_DEL_RESUMEN = [
    { id: "hoy", nombre: "Hoy" },
    { id: "ayer", nombre: "Ayer" },
    { id: "7_dias", nombre: "7 días" },
    { id: "30_dias", nombre: "30 días" },
    { id: "90_dias", nombre: "90 días" },
    { id: "12_meses", nombre: "12 meses" },
    { id: "este_mes", nombre: "Este mes" },
    { id: "mes_pasado", nombre: "Mes pasado" },
    { id: "mes", nombre: "Elegir un mes" },
    { id: "rango", nombre: "Desde / Hasta" },
];

/** La barra de arriba de Resumen, Costos y Conexiones: título y a dónde ir. */
export class EncabezadoJuan extends Component {
    static template = "dcasa_conversaciones.Encabezado";
    static props = ["*"];

    setup() {
        this.action = useService("action");
        this.refNav = useRef("nav");
        // En el celular la barra se desliza de lado: la pantalla actual queda a la vista.
        onMounted(() => {
            const nav = this.refNav.el;
            const activa = nav?.querySelector(".o_activa");
            if (nav && activa) {
                nav.scrollLeft = activa.offsetLeft - (nav.clientWidth - activa.offsetWidth) / 2;
            }
        });
        this.secciones = [
            { id: "conversaciones", nombre: "Conversaciones", accion: "dcasa_conversaciones.accion_conversaciones", icono: "fa-comments-o" },
            { id: "resumen", nombre: "Resumen", accion: "dcasa_conversaciones.accion_resumen", icono: "fa-tachometer" },
            { id: "reparto", nombre: "Reparto", accion: "dcasa_conversaciones.accion_reparto", icono: "fa-balance-scale" },
            { id: "costos", nombre: "Costos de IA", accion: "dcasa_conversaciones.accion_costos", icono: "fa-usd", gerencia: true },
            { id: "conexiones", nombre: "Conexiones", accion: "dcasa_conversaciones.accion_conexiones", icono: "fa-plug", gerencia: true },
        ];
    }

    get visibles() {
        return this.secciones.filter((s) => !s.gerencia || this.props.esGerencia);
    }

    ir(seccion) {
        if (seccion.id !== this.props.actual) {
            this.action.doAction(seccion.accion);
        }
    }
}

// Lo que se eligió se recuerda mientras la persona sigue en el sistema (al ir a Reparto y volver, o al recargar).
const CLAVE_DE_LA_ELECCION = "dcasa_conversaciones.resumen.periodo";
const PERIODOS_VALIDOS = PERIODOS_DEL_RESUMEN.map((p) => p.id);
const ELECCION_INICIAL = { periodo: "hoy", desde: "", hasta: "", mes: "" };
let eleccionRecordada = null;

function textoONada(valor) {
    return typeof valor === "string" ? valor.slice(0, 10) : "";
}

function leerEleccion() {
    if (!eleccionRecordada) {
        try {
            eleccionRecordada = JSON.parse(window.sessionStorage.getItem(CLAVE_DE_LA_ELECCION) || "null");
        } catch {
            eleccionRecordada = null;
        }
    }
    const e = eleccionRecordada;
    if (!e || !PERIODOS_VALIDOS.includes(e.periodo)) {
        return { ...ELECCION_INICIAL };
    }
    return { periodo: e.periodo, desde: textoONada(e.desde), hasta: textoONada(e.hasta), mes: typeof e.mes === "string" ? e.mes.slice(0, 7) : "" };
}

function recordarEleccion(eleccion) {
    eleccionRecordada = eleccion;
    try {
        window.sessionStorage.setItem(CLAVE_DE_LA_ELECCION, JSON.stringify(eleccion));
    } catch {
        // Sin almacenamiento (ventana privada): se recuerda solo mientras no se recargue la página.
    }
}

const FORMATO_DE_CAMBIO = new Intl.NumberFormat("en-US", { maximumFractionDigits: 1 });
const FORMATO_DE_DIA = new Intl.DateTimeFormat("es-PA", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });

/** «2026-10-09» → «9 de octubre de 2026». */
export function diaEnTexto(iso) {
    return /^\d{4}-\d\d-\d\d$/.test(iso || "") ? FORMATO_DE_DIA.format(new Date(`${iso}T00:00:00Z`)) : "";
}

export class ResumenJuan extends Component {
    static template = "dcasa_conversaciones.Resumen";
    static components = { EncabezadoJuan, SerieDelResumen };
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.periodos = PERIODOS_DEL_RESUMEN;
        this.numero = numero;
        this.dolares = dolares;
        this.diaEnTexto = diaEnTexto;
        this.pedido = 0;
        this.recordada = leerEleccion();
        this.state = useState({
            ...this.recordada, datos: null, serie: null, cargando: true, error: null, avisoPeriodo: null, personas: null,
            tasas: null,
        });
        // Cada minuto, solo con la pestaña a la vista; al volver a verla, una vez enseguida si ya tocaba.
        this.refresco = new RefrescoPeriodico(() => this.cargar(true), 60_000);
        onMounted(() => {
            this.cargar();
            this.refresco.iniciar();
        });
        onWillUnmount(() => this.refresco.detener());
    }

    /** Lo que viaja al servidor además del periodo: el mes o el «desde / hasta», solo si se eligieron. */
    get detalleDelPeriodo() {
        const { periodo, desde, hasta, mes } = this.state;
        return {
            desde: periodo === "rango" && desde ? desde : false,
            hasta: periodo === "rango" && hasta ? hasta : false,
            mes: periodo === "mes" && mes ? mes : false,
        };
    }

    async cargar(silencioso = false) {
        if (!silencioso) {
            this.state.cargando = true;
        }
        const numeroDePedido = ++this.pedido;
        const periodo = this.state.periodo;
        const detalle = this.detalleDelPeriodo;
        const llamar = (metodo, ...argumentos) => (silencioso ? this.orm.silent : this.orm).call("dcasa.juan.panel", metodo, [periodo], detalle, ...argumentos);
        const vigente = () => numeroDePedido === this.pedido;
        try {
            // El día por día se pide a la vez: si falla, las tarjetas se ven igual.
            const pedidoSerie = llamar("serie_por_dia").catch(() => null);
            const datos = await llamar("resumen");
            if (!vigente()) {
                return;
            }
            this.state.datos = datos;
            this.state.error = null;
            this.state.avisoPeriodo = null;
            this.state.cargando = false;
            if (!this.state.mes && datos.meses_para_elegir.length) {
                this.state.mes = datos.meses_para_elegir[0].valor;
            }
            recordarEleccion({ periodo, desde: this.state.desde, hasta: this.state.hasta, mes: this.state.mes });
            const serie = await pedidoSerie;
            if (vigente() && serie) {
                this.state.serie = serie;
            }
            // La tasa de cierre de todos los periodos (no cambia al elegir otro): al abrir y en cada refresco.
            if (!this.state.tasas || silencioso) {
                this.cargarTasas();
            }
            // Cómo le fue a cada persona: solo lo ve Gerencia. Si falla, el resto del Resumen sigue igual.
            if (datos.es_gerencia) {
                try {
                    const personas = await this.orm.silent.call("dcasa.juan.panel", "por_persona", [periodo], detalle);
                    if (vigente()) {
                        this.state.personas = personas;
                    }
                } catch {
                    this.state.personas = null;
                }
            } else {
                this.state.personas = null;
            }
        } catch (error) {
            if (silencioso || !vigente()) {
                return;
            }
            if (this.state.datos) {
                // Un periodo que no se puede mirar (por ejemplo, de más de un año): se dice aquí y lo que ya se veía sigue.
                this.state.avisoPeriodo = mensajeDeError(error);
            } else if (this.recordada.periodo !== ELECCION_INICIAL.periodo) {
                // Lo recordado ya no sirve (por ejemplo, un mes que dejó de estar en la lista): se empieza de cero.
                this.recordada = { ...ELECCION_INICIAL };
                Object.assign(this.state, ELECCION_INICIAL);
                recordarEleccion({ ...ELECCION_INICIAL });
                return this.cargar();
            } else {
                this.state.error = mensajeDeError(error);
            }
        } finally {
            if (this.state.error || this.state.datos) {
                this.state.cargando = false;
            }
        }
    }

    async cargarTasas() {
        try {
            this.state.tasas = await this.orm.silent.call("dcasa.juan.panel", "tasas_de_cierre", []);
        } catch {
            // Si falla, el resto del Resumen sigue igual; la tabla no se muestra.
        }
    }

    /** 0.9852 → «0.99 %»; sin conversaciones, «—». */
    porcentaje(valor) {
        return valor === null || valor === undefined
            ? "—"
            : `${new Intl.NumberFormat("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(valor)} %`;
    }

    elegir(periodo) {
        this.state.periodo = periodo;
        if (periodo === "rango" && !this.state.desde && this.state.datos) {
            // El rango empieza con los días que ya se estaban viendo.
            this.state.desde = this.state.datos.desde_dia;
            this.state.hasta = this.state.datos.hasta_dia;
        }
        this.cargar();
    }

    elegirMes(evento) {
        this.state.mes = evento.target.value;
        this.cargar();
    }

    /** Un día cambió en «Desde» o en «Hasta»: si ya hay «Desde», se vuelve a pedir (el servidor dice si no sirve). */
    cambioElRango() {
        if (this.state.desde) {
            this.cargar();
        }
    }

    get nombreDelPeriodo() {
        const nombre = (this.state.datos?.periodo_nombre || "").toLowerCase();
        return {
            hoy: "de hoy",
            "7_dias": "de los últimos 7 días",
            "30_dias": "de los últimos 30 días",
            "90_dias": "de los últimos 90 días",
            "12_meses": "de los últimos 12 meses",
            ayer: "de ayer",
            este_mes: "de este mes",
            mes_pasado: "del mes pasado",
        }[this.state.datos?.periodo] || (nombre ? `(${nombre})` : "");
    }

    /** «Del 3 de octubre al 9 de octubre de 2026 · 7 días»: los días que de verdad se están viendo. */
    get diasQueSeVen() {
        const d = this.state.datos;
        if (!d) {
            return "";
        }
        const dias = `${numero(d.dias)} ${d.dias === 1 ? "día" : "días"}`;
        return d.desde_dia === d.hasta_dia
            ? `${diaEnTexto(d.desde_dia)} · ${dias}`
            : `Del ${diaEnTexto(d.desde_dia)} al ${diaEnTexto(d.hasta_dia)} · ${dias}`;
    }

    /** Lo que subió o bajó contra los días justo antes: «+12 % que el periodo anterior» o «sin datos antes». */
    cambio(clave) {
        const c = this.state.datos?.comparacion?.[clave];
        if (!c) {
            return null;
        }
        if (c.cambio_pct === null || c.cambio_pct === undefined) {
            return { texto: "sin datos antes", sentido: "nada" };
        }
        if (c.cambio_pct === 0) {
            return { texto: "igual que el periodo anterior", sentido: "igual" };
        }
        const valor = FORMATO_DE_CAMBIO.format(Math.abs(c.cambio_pct));
        return c.cambio_pct > 0
            ? { texto: `+${valor} % que el periodo anterior`, sentido: "sube" }
            : { texto: `−${valor} % que el periodo anterior`, sentido: "baja" };
    }

    get periodoAnterior() {
        const c = this.state.datos?.comparacion;
        return c ? `Se compara con los ${numero(c.dias)} ${c.dias === 1 ? "día" : "días"} de antes: ${c.desde_dia === c.hasta_dia ? diaEnTexto(c.desde_dia) : `del ${diaEnTexto(c.desde_dia)} al ${diaEnTexto(c.hasta_dia)}`}.` : "";
    }

    get porcentajeSinHumano() {
        const d = this.state.datos;
        return d && d.conversaciones ? Math.round((d.resueltas_sin_humano / d.conversaciones) * 100) : null;
    }

    /** «37 min», «2 h 5 min»: minutos que lleva esperando un cliente. */
    minutosEnTexto(m) {
        if (m === null || m === undefined) {
            return "—";
        }
        return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ""}`;
    }

    irAConversaciones() {
        this.action.doAction("dcasa_conversaciones.accion_conversaciones");
    }
}

registry.category("actions").add("dcasa_juan_resumen", ResumenJuan);
