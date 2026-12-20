/**
 * El detalle de un cliente de la Zona: su ficha completa (``za_tarjeta``), el chat del QR, lo del WhatsApp oficial
 * (``za_mensajes``), la caja de escribir con «Enviar» y «Programar», y
 * «Tomar», «Devolver al asistente» y «Descartar». En el celular ocupa toda la pantalla; en la computadora, el panel de
 * al lado.
 *
 * Como el boceto de Hillary (2026-12-19): «Tomar» y «Cerrar venta» al frente (también en el celular), el 👤 y «⋯» con
 * lo demás; «Ver más: Datos · Cotizaciones · Historial» y «✨ Resumen ▾» (el resumen con IA de Conversaciones,
 * ``za_resumen``); la caja en una fila de chips con «+» (Adjuntar · Nota interna · Programar) y un botón que dice por
 * dónde sale («Enviar por el oficial» o «Enviar por el QR»); si no sale por ninguno, dice qué hacer. Los mensajes
 * llevan palomitas y «Reintentar» si no salieron (``za_reintentar``), como en Conversaciones.
 *
 * Por dónde sale «Enviar» lo dice el servidor (``escribe_por`` de la ficha, 2026-12-18): con la ventana de 24 horas del
 * oficial abierta y el cliente escribiéndole ahí después del pase, sale por el WhatsApp oficial; entonces ese chat se ve
 * abierto, como el chat de trabajo, abajo junto a la caja. Si no, sale por el QR y lo del oficial se ve abierto pero en
 * gris, como contexto (se puede plegar).
 *
 * Reglas que esta pantalla cuida (el servidor las vuelve a exigir):
 *  - Lo que la persona escribió NUNCA se pierde: ante un error se queda en la caja (y se guarda aparte por si se
 *    recarga); solo se borra cuando el servidor dijo que salió o quedó programado.
 *  - Los errores del servidor se muestran tal cual, en español.
 *  - Mientras un envío está en camino los botones quedan apagados. Un envío repetido (doble clic o reintento) no sale
 *    dos veces: eso ya lo cubre el servidor, aquí no se hace ningún truco.
 *  - Con la Zona pausada (botón rojo) o el caso cerrado, la caja no deja escribir.
 */
import { Component, onMounted, onPatched, onWillUnmount, useEffect, useEnv, useRef, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { elementosDelHilo, fusionarMensajes, mensajeDeError, tamano } from "@dcasa_conversaciones/js/utilidades";
import { MODELO } from "./store";
import { ZaPlantillaOficial } from "./plantilla_oficial";
import { ZaFranjaPedido } from "./franja_pedido";
import { ZaDesenlace } from "./desenlace";
import { ZaEtapaVenta } from "./etapa_venta";
import { ZaCajaHerramientas, ZaPanelCotizacion, ZaPanelEnvio, ZaPanelFoto, cajaVacia } from "./caja_herramientas";
import { TONOS } from "./tres_versiones";
import {
    ETAPAS, ETAPAS_ABIERTAS, MOTIVOS_DE_DESCARTE, aCampoDeFecha, cuando, deCampoDeFecha, dolares, fechaDeDia, fechaYHora, filasDeLaCaja,
    haceCuanto, hora, horaDeTurno, inicialesDe, limitesParaProgramar, ventanaDe,
} from "./formato";

const MAX_TEXTO = 4000;
const HORA_MS = 60 * 60 * 1000;
/** Cómo se llama cada cosa de «Ver más». */
const VISTAS = { datos: "Datos del cliente", cotizaciones: "Cotizaciones", historial: "Historial" };
const CERCA_DEL_FONDO = 120;
const MS_DEL_AVISO = 6000;

/** Un mensaje del chat. ``contexto``: es del WhatsApp oficial y ahora no se escribe ahí (se ve en gris). */
export class ZaMensaje extends Component {
    static template = "dcasa_zona_ataque.Mensaje";
    static props = {
        m: Object,
        contexto: { type: Boolean, optional: true },
        usuarioId: { type: Number, optional: true },
        ahora: { type: Number, optional: true },
        // «Cerrar venta»: el estado del comprobante de este mensaje (sin imagen) y el botón para mandarlo a Caja.
        comprobante: { type: [Object, { value: null }], optional: true },
        puedeComprobante: { type: Boolean, optional: true },
        alMandarComprobante: { type: Function, optional: true },
        // «Citar»: responder a este mensaje del cliente (como en Conversaciones).
        alCitar: { type: Function, optional: true },
        // «Reintentar» un mensaje nuestro que no salió (como en Conversaciones).
        alReintentar: { type: Function, optional: true },
        reintentando: { type: Boolean, optional: true },
    };

    /** Las palomitas de un mensaje nuestro, solo si el canal las dio (las mismas reglas de Conversaciones). */
    get palomitas() {
        const m = this.m;
        if (m.tipo !== "mensaje" || m.autor === "cliente" || !m.estado_canal) {
            return null;
        }
        if (m.estado_canal === "fallido") {
            return { clase: "fallido", dobles: false, titulo: "No llegó: " + (m.error || "WhatsApp avisó que no lo pudo entregar.") };
        }
        if (m.estado_canal === "leido") {
            return { clase: "leido", dobles: true, titulo: "Leído" + (m.canal_leido_en ? " " + hora(m.canal_leido_en) : "") };
        }
        if (m.estado_canal === "entregado") {
            return { clase: "entregado", dobles: true, titulo: "Entregado" + (m.canal_entregado_en ? " " + hora(m.canal_entregado_en) : "") };
        }
        return { clase: "enviado", dobles: false, titulo: "Enviado" };
    }

    /** ¿Va «Reintentar»? En un mensaje nuestro (de Odoo) que quedó por enviar o que no salió. */
    get puedeReintentar() {
        const m = this.m;
        return !!this.props.alReintentar && m.origen === "odoo" && m.tipo === "mensaje"
            && ["por_enviar", "fallido"].includes(m.estado_envio);
    }

    /** ¿Va «Citar»? Solo en un mensaje del cliente, y si el detalle lo ofrece. */
    get puedeCitar() {
        const m = this.m;
        return !!this.props.alCitar && m.autor === "cliente" && m.tipo === "mensaje";
    }

    get m() {
        return this.props.m;
    }

    get clase() {
        const m = this.m;
        if (m.tipo === "aviso") {
            return "o_za_aviso_sistema";
        }
        if (m.tipo === "nota") {
            return "o_za_msg_nota";
        }
        return m.autor === "cliente" ? "o_za_msg_cliente" : m.autor === "bot" ? "o_za_msg_bot" : "o_za_msg_nuestro";
    }

    get autor() {
        const m = this.m;
        if (m.autor === "cliente") {
            return "Cliente";
        }
        if (m.autor === "bot") {
            return "Asistente";
        }
        if (m.autor === "sistema") {
            return "Sistema";
        }
        if (m.usuario?.id && m.usuario.id === this.props.usuarioId) {
            return "Tú";
        }
        return m.usuario?.nombre || "Equipo";
    }

    get hora() {
        return this.m.ts ? hora(this.m.ts) : "";
    }

    get estadoDeEnvio() {
        const m = this.m;
        if (m.estado_envio === "por_enviar") {
            return { clase: "o_pendiente", texto: "Por enviar: se reintenta solo" };
        }
        if (m.estado_envio === "fallido") {
            return { clase: "o_fallido", texto: "No se pudo enviar" + (m.error ? ": " + m.error : "") };
        }
        if (m.estado_envio === "programado") {
            return { clase: "o_pendiente", texto: "Sale " + fechaYHora(m.programado_para) };
        }
        return null;
    }

    get imagenes() {
        return (this.m.adjuntos || []).filter((a) => a.tipo === "imagen");
    }

    /** Un mensaje del cliente con una foto o un archivo: puede ser un comprobante de pago. */
    get puedeSerComprobante() {
        const m = this.m;
        return m.autor === "cliente" && m.tipo !== "aviso" && m.tipo !== "nota" && (m.adjuntos || []).length > 0;
    }

    get mostrarBotonComprobante() {
        const c = this.props.comprobante;
        return !!this.props.puedeComprobante && this.puedeSerComprobante && (!c || c.estado === "rechazado");
    }

    get mostrarComprobante() {
        return !!this.props.comprobante || this.mostrarBotonComprobante;
    }

    get otros() {
        return (this.m.adjuntos || []).filter((a) => a.tipo !== "imagen");
    }

    tamano(bytes) {
        return tamano(bytes);
    }
}

/**
 * El recuadro que se abre debajo de la foto de un cliente para mandarla a Caja: el pedido y cómo dijo que pagó. Caja la valida
 * o la rechaza; la persona no confirma pagos.
 */
export class ZaFormularioComprobante extends Component {
    static template = "dcasa_zona_ataque.FormularioComprobante";
    static props = {
        estado: Object,
        ordenes: Array,
        alElegirOrden: Function,
        alElegirForma: Function,
        alMandar: Function,
        alCancelar: Function,
    };

    dolares(valor) {
        return dolares(valor);
    }
}

export class ZaDetalle extends Component {
    static template = "dcasa_zona_ataque.Detalle";
    static components = {
        ZaMensaje, ZaFormularioComprobante, ZaPlantillaOficial, ZaCajaHerramientas, ZaPanelEnvio, ZaPanelFoto, ZaFranjaPedido,
        ZaPanelCotizacion,
        ZaDesenlace, ZaEtapaVenta,
    };
    static props = { casoId: Number, estrecha: { type: Boolean, optional: true }, alCerrar: Function };

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.za = useState(useEnv().za);
        this.cuerpo = useRef("cuerpo");
        this.caja = useRef("caja");
        this.titulo = useRef("titulo");
        this.motivos = MOTIVOS_DE_DESCARTE;
        this.maxTexto = MAX_TEXTO;
        this.relojes = new Set();
        this.pegarAlFondo = true;
        /** Cuenta las cargas: la respuesta de una carga vieja nunca pisa lo que llegó después (tomar, devolver, enviar…). */
        this.vCarga = 0;
        this.state = useState({
            cargando: true,
            error: null,
            tarjeta: null,
            qr: { conversacion_id: null, mensajes: [], hay_mas: false, primer_id: null },
            oficial: { conversacion_id: null, mensajes: [], hay_mas: false },
            programados: [],
            cargandoAntes: false,
            texto: this.za.leerBorrador(this.props.casoId),
            enviando: false,
            errorEnvio: null,
            avisoEnvio: null,
            programando: false,
            cuando: "",
            accionando: null,
            errorAccion: null,
            devolviendo: false,
            nota: "",
            descartando: false,
            funcion: null,
            comprobantes: [],
            comprobando: null,
            mas: false,
            plantilla: false,
            // La fila «Sugerencias: Suave · Medio · Directo»: el tono pedido (``null``: «Sugerir» con las tres a la vista)
            // y cuántas veces se pidió (para que tocar el mismo tono otra vez lo vuelva a poner en la caja).
            tono: null,
            pedidoTono: 0,
            ahora: Date.now(),
            // Las herramientas de la caja (``caja_herramientas.js``): el borrador que no es texto (respuesta o nota,
            // archivos, cita y menciones) y el panel abierto al lado («foto» o «envio»).
            caja: cajaVacia(),
            herramienta: null,
            // «Ver más»: lo abierto («datos», «cotizaciones» o «historial»); «✨ Resumen ▾»; el «+» de la caja.
            vista: null,
            resumen: { abierto: false, cargando: false, datos: null, error: "" },
            menuCaja: false,
            // Las cotizaciones abiertas del cliente (``za_cotizaciones``) y la que se eligió para mandar en PDF.
            cotizaciones: [],
            cotizacionElegida: null,
            // Lo que dijo ``za_caja`` (lo carga la caja): si el resumen con IA está encendido.
            resumenIa: false,
            reintentando: null,
        });
        /** Las herramientas de la caja (se registran al montarse): el teclado de «/» y «@» pasa primero por ellas. */
        this.herramientas = null;
        /** «Citar» para los mensajes del cliente (una sola función: no cambia en cada repintado). */
        this.citarMensaje = (m) => this.citar(m);
        this.reintentarMensaje = (m) => this.reintentar(m);
        // Esc cierra los menús abiertos («⋯», «+» y «Resumen»).
        this.alTeclaGlobal = (ev) => {
            if (ev.key === "Escape" && (this.state.mas || this.state.menuCaja || this.state.resumen.abierto)) {
                this.state.mas = false;
                this.state.menuCaja = false;
                this.state.resumen.abierto = false;
            }
        };
        onMounted(() => {
            // En el celular el cliente reemplaza a la lista: el foco pasa a su nombre (el teclado y el lector de pantalla no
            // se quedan en una tarjeta que ya no se ve).
            if (this.props.estrecha && this.titulo.el) {
                this.titulo.el.focus({ preventScroll: true });
            }
            this.cargar();
            document.addEventListener("keydown", this.alTeclaGlobal);
        });
        onPatched(() => {
            if (this.pegarAlFondo && this.cuerpo.el) {
                this.cuerpo.el.scrollTop = this.cuerpo.el.scrollHeight;
                this.pegarAlFondo = false;
            }
        });
        onWillUnmount(() => {
            document.removeEventListener("keydown", this.alTeclaGlobal);
            for (const reloj of this.relojes) {
                clearTimeout(reloj);
            }
        });
        // «Descartar» desde la tarjeta de la lista: la ficha se abre con los motivos a la vista (un toque y queda).
        useEffect(() => {
            if (this.za.descartarAlAbrir === this.props.casoId) {
                this.za.descartarAlAbrir = null;
                this.state.mas = false;
                this.state.devolviendo = false;
                this.state.descartando = true;
                this.state.errorAccion = null;
            }
        }, () => [this.za.descartarAlAbrir]);
        // «📍 Ubicación y envío» desde «Cerrar venta»: abre «🚚 Envío» al lado del chat (2026-12-19).
        useEffect(() => {
            const pedida = this.za.herramientaPedida;
            if (pedida && pedida.casoId === this.props.casoId) {
                this.za.herramientaPedida = null;
                this.abrirHerramienta(pedida.id, { abrir: true });
            }
        }, () => [this.za.herramientaPedida]);
        // Cada vez que la cola se refresca, el chat y la ficha también (sin spinner, sin saltos).
        useEffect(() => {
            if (this.state.tarjeta) {
                this.cargar({ silencioso: true });
            }
        }, () => [this.za.tick]);
    }

    // ------------------------------------------------------------------
    // Lo que se deduce
    // ------------------------------------------------------------------

    /** La ficha completa del caso (``za_tarjeta``); ``null`` mientras carga. */
    /** La franja del pedido sale si el servidor la trae (``za_franja_pedido``). */
    get hayFranja() {
        return (this.za.estado.funciones || []).includes("za_franja_pedido");
    }

    /** Cambia cuando se manda un comprobante o Caja lo resuelve: la franja se recarga sin volver a montarse. */
    get senalDeComprobantes() {
        return (this.state.comprobantes || []).map((c) => c.id + ":" + c.estado).join(",");
    }

    get tarjeta() {
        return this.state.tarjeta;
    }

    /** Lo que ya se sabe del cliente (la fila de la cola, mientras llega la ficha completa). */
    get fila() {
        return this.tarjeta || this.za.casos.find((c) => c.id === this.props.casoId) || null;
    }

    get usuarioId() {
        return this.za.usuario ? this.za.usuario.id : 0;
    }

    /** El chat del QR y lo del oficial, con un separador por día («Hoy», «Ayer», «martes 1 de diciembre»). */
    get hiloQr() {
        return elementosDelHilo(this.state.qr.mensajes, this.state.ahora);
    }

    get hiloOficial() {
        return elementosDelHilo(this.state.oficial.mensajes, this.state.ahora);
    }

    /** ¿«Enviar» sale por el WhatsApp oficial? (la ventana de 24 horas está abierta y el cliente escribió ahí). */
    get escribeOficial() {
        return this.tarjeta?.escribe_por === "oficial";
    }

    /** Lo del oficial: su rótulo y su nota, según se escriba por ahí o por el QR. */
    get oficial() {
        if (this.escribeOficial) {
            const hasta = this.tarjeta.oficial_ventana_hasta ? " hasta las " + hora(this.tarjeta.oficial_ventana_hasta) : "";
            return { clase: "o_activo", titulo: "WhatsApp oficial · ventana abierta" + hasta, nota: "lo que escribas sale por aquí" };
        }
        const abierta = this.ventana?.estado === "abierta";
        return {
            clase: "o_gris",
            titulo: "Antes, por el WhatsApp oficial",
            nota: abierta ? "por el oficial ahora no se le escribe: sigue por el QR" : "por el oficial ya no se puede escribir (ventana cerrada): sigue por el QR",
        };
    }

    /** El botón de enviar dice por dónde sale (boceto de Hillary: «Enviar por el oficial ➤»). */
    get botonEnviar() {
        if (this.esNota) {
            return { texto: "Guardar nota" };
        }
        return { texto: this.escribeOficial ? "Enviar por el oficial" : "Enviar por el QR" };
    }

    /** ¿No se puede escribir por ningún lado ahora? (el QR no se puede y no se escribe por el oficial). */
    get sinCanal() {
        return !this.motivoSinCaja && !this.escribeOficial && !!this.contacto && this.contacto.clase === "o_no";
    }

    /** Qué hacer cuando no sale por ningún lado, en palabras sencillas. */
    get queHacer() {
        const c = this.tarjeta?.contacto || {};
        if (this.puedePlantilla) {
            return "la ventana del oficial está cerrada: manda una plantilla con el chip «Plantilla».";
        }
        if (c.cuando_si) {
            return "prográmalo con «+ › Programar» para " + cuando(c.cuando_si) + ", o usa una nota interna mientras tanto.";
        }
        if (/conect|ca[ií]d|desconect/i.test(c.por_que_no || "")) {
            return "el WhatsApp de seguimiento (QR) está caído: avísale a Gerencia para que lo vuelva a conectar.";
        }
        if (this.ventana?.estado === "abierta") {
            return "el cliente tiene la ventana del oficial abierta: en cuanto vuelva a escribir por ahí, le contestas desde aquí por el oficial.";
        }
        return "deja una nota interna o devuélvelo al asistente desde «⋯»; si urge, avísale a Gerencia.";
    }

    /** Sobre la caja: por dónde sale lo que se escribe. */
    get saleRotulo() {
        return this.escribeOficial
            ? { clase: "o_oficial", icono: "fa-whatsapp", texto: "Sale por el WhatsApp oficial" }
            : { clase: "o_qr", icono: "fa-qrcode", texto: "Sale por el QR" };
    }

    /** La cotización y el apartado con sus líneas (los que existan). */
    get ordenes() {
        const t = this.tarjeta;
        return [["Cotización", t?.cotizacion], ["Apartado", t?.apartado]]
            .filter(([, orden]) => orden)
            .map(([titulo, orden]) => ({ titulo, orden: { ...orden, vence: fechaDeDia(orden.vence) } }));
    }

    /** Cuándo pasó cada etapa del embudo (las que ya pasaron). */
    get fechasDelEmbudo() {
        const fechas = this.tarjeta?.fechas || {};
        return Object.keys(ETAPAS)
            .filter((etapa) => fechas[etapa])
            .map((etapa) => ({ nombre: ETAPAS[etapa], cuando: fechas[etapa] }));
    }

    get nombre() {
        return this.fila?.cliente?.nombre || "Cliente";
    }

    get iniciales() {
        return inicialesDe(this.nombre);
    }

    get cerrado() {
        return !!this.tarjeta && !ETAPAS_ABIERTAS.includes(this.tarjeta.etapa);
    }

    get pausada() {
        return this.za.pausada;
    }

    get puedeEscribir() {
        return !!this.tarjeta && !this.cerrado && !this.pausada;
    }

    get hayTexto() {
        return !!this.state.texto.trim();
    }

    /** ¿Se escribe una nota interna? (el cliente no la ve). */
    get esNota() {
        return this.state.caja.modo === "nota";
    }

    get adjuntosListos() {
        return this.esNota ? [] : this.state.caja.adjuntos.filter((a) => a.estado === "listo");
    }

    get subiendo() {
        return this.state.caja.adjuntos.some((a) => a.estado === "subiendo");
    }

    /** ¿Hay algo para mandar? Texto, o (en una respuesta) archivos ya subidos. */
    get hayQueMandar() {
        return (this.hayTexto || this.adjuntosListos.length > 0) && !this.subiendo;
    }

    get restantes() {
        return MAX_TEXTO - this.state.texto.length;
    }

    get filas() {
        // Cuántas letras caben en una línea (en el celular, menos): para que la caja muestre todo lo escrito.
        return filasDeLaCaja(this.state.texto, 2, 8, this.props.estrecha ? 30 : 64);
    }

    /** Por qué la caja no deja escribir (o vacío si deja). */
    get motivoSinCaja() {
        if (this.cerrado) {
            return "Este caso ya está cerrado.";
        }
        if (this.pausada) {
            return "La Zona está en pausa (botón rojo): no se puede enviar ni programar hasta que Gerencia la reanude.";
        }
        return "";
    }

    /** ¿Va el botón «Plantilla»? Lo dice el servidor (``plantilla_oficial``: chat del oficial, el cliente escribió alguna
     * vez, pasaron más de 24 horas y el piloto está encendido con al menos una aprobada); con la Zona en pausa, no. */
    get puedePlantilla() {
        return !!this.tarjeta?.plantilla_oficial && this.puedeEscribir;
    }

    /** De quién es el turno: el candado, en palabras. */
    get turno() {
        const t = this.tarjeta;
        if (!t) {
            return { clase: "", icono: "fa-user-o", texto: "" };
        }
        const hasta = t.reclamado_hasta ? " hasta las " + horaDeTurno(t.reclamado_hasta) : "";
        if (t.reclamado_por_mi) {
            return { clase: "o_mio", icono: "fa-lock", texto: "Lo tienes tú" + hasta };
        }
        if (t.reclamado_por) {
            return { clase: "o_ajeno", icono: "fa-lock", texto: "Lo atiende " + t.reclamado_por.nombre + hasta };
        }
        if (t.espera_persona) {
            return { clase: "o_espera", icono: "fa-hand-paper-o", texto: "Espera a una persona" + (t.espera_persona_nota ? ": " + t.espera_persona_nota : "") };
        }
        const quien = { juan: "Ahora lo atiende el asistente (Juan)", agente: "Ahora lo atiende un agente de IA", persona: "El turno de quien lo tenía ya venció", espera: "Nadie lo ha tomado" };
        return { clase: "", icono: "fa-unlock", texto: quien[t.atiende] || t.atiende_nombre };
    }

    get puedeTomar() {
        const t = this.tarjeta;
        return !!t && !this.cerrado && !t.reclamado_por_mi && !t.reclamado_por;
    }

    get puedeDevolver() {
        const t = this.tarjeta;
        return !!t && !this.cerrado && (t.reclamado_por_mi || !t.reclamado_por || this.za.esGerencia);
    }

    /** La ventana de 24 horas del WhatsApp oficial (abierta o cerrada); ``null`` si no tiene chat por el oficial. */
    get ventana() {
        return ventanaDe(this.fila);
    }

    get contacto() {
        const c = this.tarjeta?.contacto;
        if (!c) {
            return null;
        }
        if (c.se_puede) {
            const por = this.escribeOficial ? "Se le contesta por el WhatsApp oficial (ventana abierta)" : "Se puede escribir por el QR";
            return { clase: "o_si", icono: "fa-whatsapp", texto: por };
        }
        const cuandoSi = c.cuando_si ? " Podrás " + cuando(c.cuando_si) + "." : "";
        return { clase: "o_no", icono: "fa-ban", texto: "Ahora no se puede escribir por el QR: " + (c.por_que_no || "no disponible") + "." + cuandoSi };
    }

    get funcionesDelCaso() {
        return this.za.funcionesEn("caso");
    }

    /** «Cerrar venta» va al frente, grande; las demás funciones del caso (p. ej. «Mandar al chofer»), en «⋯». */
    get funcionCerrarVenta() {
        return this.funcionesDelCaso.find((f) => f.id === "cerrar_venta") || null;
    }

    /** ¿Ya está «Cerrar caso…» (``desenlace.js``, otra pieza)? Si no, «⋯» muestra su renglón apagado. */
    get tieneDesenlace() {
        return this.funcionesDelCaso.some((f) => f.id === "desenlace");
    }

    /** Tras marcar en qué quedó el caso: recarga la ficha sin parpadeo. */
    alCambiarDesenlace() {
        return this.cargar({ silencioso: true });
    }

    get otrasFuncionesDelCaso() {
        return this.funcionesDelCaso.filter((f) => f.id !== "cerrar_venta");
    }

    /** «S04053 · $80.24 + ITBMS» de la cotización más nueva del cliente (y cuántas más hay). */
    get rotuloCotizaciones() {
        const [primera, ...otras] = this.state.cotizaciones;
        if (!primera) {
            return "";
        }
        return primera.numero + " · " + primera.subtotal_texto + (otras.length ? " · +" + otras.length : "");
    }

    get nombreDeVista() {
        return VISTAS[this.state.vista] || "";
    }

    get nombreDeHerramienta() {
        return { envio: "Envío", cotizacion: "Cotización PDF", foto: "Foto del catálogo" }[this.state.herramienta] || "";
    }

    /** «✨ Resumen ▾»: con el resumen con IA encendido (Ajustes de Juan) y para la persona o Gerencia. */
    get hayResumen() {
        const u = this.za.usuario;
        return this.state.resumenIa && !!u && (u.es_persona || u.es_gerencia);
    }

    get funcionesDeLaCaja() {
        return this.za.funcionesEn("caja");
    }

    /** ¿Está «Sugerir» (``tres_versiones``)? Entonces va también la fila de tonos sobre la caja. */
    get haySugerir() {
        return this.funcionesDeLaCaja.some((f) => f.id === "tres_versiones");
    }

    get tonos() {
        return TONOS;
    }

    get funcionAbierta() {
        return this.za.funciones.find((f) => f.id === this.state.funcion) || null;
    }

    /** ¿Está la función «Cerrar venta»? (de ella salen los comprobantes y los pedidos del cliente). */
    get hayCierre() {
        return this.za.funciones.some((f) => f.id === "cerrar_venta");
    }

    /** ¿Esta persona puede mandar comprobantes a Caja? Solo la persona de la Zona y Gerencia; un agente no. */
    get puedeMandarComprobante() {
        const u = this.za.usuario;
        return this.hayCierre && !!this.tarjeta && !this.cerrado && !!u && (u.es_persona || u.es_gerencia);
    }

    /** El comprobante más reciente de un mensaje (sin imagen), o ``null``. */
    comprobanteDe(mensaje) {
        const del = this.state.comprobantes.filter((c) => c.mensaje_id === mensaje.id);
        return del.length ? del.reduce((a, b) => (b.id > a.id ? b : a)) : null;
    }

    /** Los pedidos a los que se les puede asociar un comprobante (con algo por cobrar). */
    get ordenesParaComprobante() {
        return (this.tarjeta?.ordenes || []).filter((o) => ["draft", "sent", "sale"].includes(o.estado) && o.total > 0);
    }

    get limites() {
        return limitesParaProgramar();
    }

    // ------------------------------------------------------------------
    // Cargar
    // ------------------------------------------------------------------

    async cargar({ silencioso = false } = {}) {
        const id = this.props.casoId;
        const s = this.state;
        const version = ++this.vCarga;
        if (!silencioso) {
            s.cargando = true;
        }
        try {
            const [tarjeta, mensajes, cotizaciones] = await Promise.all([
                this.orm.silent.call(MODELO, "za_tarjeta", [id]),
                this.orm.silent.call(MODELO, "za_mensajes", [id]),
                // Las cotizaciones abiertas del cliente (para «Ver más» y «Cotización PDF»): sin ellas la ficha sigue.
                this.orm.silent.call(MODELO, "za_cotizaciones", [id]).catch(() => null),
            ]);
            if (version !== this.vCarga) {
                return;
            }
            const estabaAbajo = this.estaAbajo();
            s.tarjeta = tarjeta;
            this.za.actualizarFila(tarjeta);
            if (cotizaciones) {
                s.cotizaciones = cotizaciones.cotizaciones;
            }
            s.programados = mensajes.programados;
            s.oficial = mensajes.oficial;
            const antes = s.qr.mensajes;
            const hayNuevos = mensajes.qr.mensajes.some((m) => !antes.some((a) => a.id === m.id));
            // Lo que ya se había cargado hacia atrás se conserva; lo nuevo se junta por id.
            const juntos = silencioso ? fusionarMensajes(antes, mensajes.qr.mensajes) : mensajes.qr.mensajes;
            const tenemosMasViejos = silencioso && antes.length && antes[0].id < (mensajes.qr.primer_id ?? Infinity);
            s.qr = {
                conversacion_id: mensajes.qr.conversacion_id,
                mensajes: juntos,
                hay_mas: tenemosMasViejos ? s.qr.hay_mas : mensajes.qr.hay_mas,
                primer_id: juntos.length ? juntos[0].id : null,
            };
            s.error = null;
            s.ahora = Date.now();
            if (!silencioso || (estabaAbajo && hayNuevos)) {
                this.pegarAlFondo = true;
            }
            await this.cargarComprobantes(version);
        } catch (error) {
            if (version === this.vCarga && (!silencioso || !s.tarjeta)) {
                s.error = mensajeDeError(error);
            }
        } finally {
            if (version === this.vCarga) {
                s.cargando = false;
            }
        }
    }

    /** Los comprobantes que ya se mandaron a Caja por este cliente (sin imagen): su estado se ve debajo de cada foto. */
    async cargarComprobantes(version) {
        if (!this.hayCierre) {
            return;
        }
        try {
            // Los de ESTE cliente (no los últimos 100 de todo el sistema: con más, los de un caso viejo se perdían).
            const r = await this.orm.silent.call(MODELO, "za_comprobantes", ["todos", 100, this.props.casoId]);
            if (version === this.vCarga) {
                this.state.comprobantes = r.comprobantes.filter((c) => c.caso_id === this.props.casoId);
            }
        } catch {
            /* el estado de los comprobantes no es esencial: el chat sigue sin él */
        }
    }

    estaAbajo() {
        const el = this.cuerpo.el;
        return !el || el.scrollHeight - el.scrollTop - el.clientHeight < CERCA_DEL_FONDO;
    }

    async verAnteriores() {
        const s = this.state;
        if (s.cargandoAntes || !s.qr.hay_mas) {
            return;
        }
        s.cargandoAntes = true;
        try {
            const datos = await this.orm.call(MODELO, "za_mensajes", [this.props.casoId], { antes_de_id: s.qr.primer_id });
            const el = this.cuerpo.el;
            const alto = el ? el.scrollHeight : 0;
            s.qr = {
                ...s.qr,
                mensajes: fusionarMensajes(s.qr.mensajes, datos.qr.mensajes),
                hay_mas: datos.qr.hay_mas,
                primer_id: datos.qr.primer_id,
            };
            // Lo viejo se pone arriba sin mover lo que se estaba leyendo.
            requestAnimationFrame(() => {
                if (this.cuerpo.el) {
                    this.cuerpo.el.scrollTop += this.cuerpo.el.scrollHeight - alto;
                }
            });
        } catch (error) {
            this.state.errorAccion = mensajeDeError(error);
        } finally {
            s.cargandoAntes = false;
        }
    }

    // ------------------------------------------------------------------
    // Escribir
    // ------------------------------------------------------------------

    alEscribir(ev) {
        this.state.texto = ev.target.value;
        this.state.avisoEnvio = null;
        this.za.guardarBorrador(this.props.casoId, this.state.texto);
    }

    alTeclear(ev) {
        // Las listas de «/» (respuestas rápidas) y «@» (menciones) usan las flechas, Enter y Esc.
        if (this.herramientas?.alTeclear(ev)) {
            return;
        }
        // Ctrl o Cmd + Enter envía (en el celular, Enter es salto de línea).
        if (ev.key === "Enter" && (ev.ctrlKey || ev.metaKey)) {
            ev.preventDefault();
            this.enviar();
        }
    }

    /**
     * El texto que otra función (p. ej. «Sugerir») pone en la caja. Por omisión la función se cierra; con
     * ``{ cerrar: false }`` se queda abierta (para elegir otra versión sin volver a pedirlas).
     */
    ponerTexto(texto, { cerrar = true } = {}) {
        this.state.texto = String(texto || "");
        this.state.avisoEnvio = null;
        this.za.guardarBorrador(this.props.casoId, this.state.texto);
        if (cerrar) {
            this.state.funcion = null;
        }
        if (this.caja.el) {
            this.caja.el.focus({ preventScroll: true });
        }
    }

    avisar(texto) {
        this.state.avisoEnvio = texto;
        const reloj = setTimeout(() => {
            this.relojes.delete(reloj);
            if (this.state.avisoEnvio === texto) {
                this.state.avisoEnvio = null;
            }
        }, MS_DEL_AVISO);
        this.relojes.add(reloj);
    }

    async enviar() {
        await this.mandar(null);
    }

    async programar() {
        const s = this.state;
        const cuandoSale = deCampoDeFecha(s.cuando);
        if (!cuandoSale) {
            s.errorEnvio = "Elige el día y la hora a la que quieres que salga.";
            return;
        }
        await this.mandar(cuandoSale);
    }

    /** Envía (o programa) lo escrito. Pase lo que pase con el servidor, el texto no se pierde. */
    async mandar(programarPara) {
        const s = this.state;
        const texto = s.texto.trim();
        if (s.enviando || !this.puedeEscribir || !this.hayQueMandar) {
            return;
        }
        if (this.esNota) {
            return this.guardarNota(texto);
        }
        s.enviando = true;
        s.errorEnvio = null;
        s.avisoEnvio = null;
        try {
            const args = [this.props.casoId, texto];
            const kwargs = programarPara ? { programar_para: programarPara } : {};
            if (s.caja.cita) {
                kwargs.responde_a = s.caja.cita.id;
            }
            if (this.adjuntosListos.length) {
                kwargs.adjuntos_ids = this.adjuntosListos.map((a) => a.id);
            }
            const r = await this.orm.call(MODELO, "za_enviar", args, kwargs);
            this.despuesDeEnviar(r);
        } catch (error) {
            s.errorEnvio = mensajeDeError(error);
        } finally {
            s.enviando = false;
        }
    }

    /** Una nota interna (``za_nota``): no sale al cliente; avisa a las mencionadas. El texto no se pierde si falla. */
    async guardarNota(texto) {
        const s = this.state;
        if (!texto) {
            return;
        }
        s.enviando = true;
        s.errorEnvio = null;
        s.avisoEnvio = null;
        try {
            const menciones = (this.herramientas?.mencionadas || []).map((u) => u.id);
            const r = await this.orm.call(MODELO, "za_nota", [this.props.casoId, texto], menciones.length ? { menciones } : {});
            s.texto = "";
            s.caja.menciones = [];
            this.za.guardarBorrador(this.props.casoId, "");
            if (r.mensaje) {
                s.qr = { ...s.qr, mensajes: fusionarMensajes(s.qr.mensajes, [r.mensaje]) };
            }
            const aviso = r.mencionadas ? ` Les avisé a ${r.mencionadas === 1 ? "la mencionada" : "las " + r.mencionadas + " mencionadas"}.` : "";
            this.avisar("Nota guardada: el cliente no la ve." + aviso);
            this.pegarAlFondo = true;
            this.cargar({ silencioso: true });
        } catch (error) {
            s.errorEnvio = mensajeDeError(error);
        } finally {
            s.enviando = false;
        }
    }

    /** Después de enviar lo de la caja: se vacían el texto, los archivos (ya son del mensaje) y la cita. */
    vaciarCaja() {
        const caja = this.state.caja;
        for (const a of caja.adjuntos) {
            if (a.local) {
                URL.revokeObjectURL(a.local);
            }
        }
        caja.adjuntos = [];
        caja.cita = null;
    }

    despuesDeEnviar(r, { deLaCaja = true, exito = "Enviado." } = {}) {
        const s = this.state;
        if (deLaCaja) {
            s.texto = "";
            s.programando = false;
            this.za.guardarBorrador(this.props.casoId, "");
            this.vaciarCaja();
        }
        if (r.caso) {
            s.tarjeta = { ...s.tarjeta, ...r.caso };
            this.za.actualizarFila(r.caso);
        }
        const m = r.mensaje;
        // Si la guardia de salida le quitó algo al mensaje, se dice junto al resultado (no solo en el libro).
        const guardia = r.aviso_guardia ? " " + r.aviso_guardia : "";
        if (r.ya_estaba) {
            this.avisar("Ese mensaje ya había salido: no se mandó otra vez.");
        } else if (r.programado) {
            this.avisar("Programado para " + fechaYHora(r.programado_para) + "." + guardia);
        } else if (m?.estado_envio === "por_enviar") {
            this.avisar("Quedó por enviar: se reintenta solo." + guardia);
        } else {
            this.avisar(exito + guardia);
        }
        if (m) {
            if (r.programado) {
                s.programados = fusionarMensajes(s.programados, [m]);
            } else if (r.conversacion_id && r.conversacion_id === s.oficial.conversacion_id) {
                // Salió por el WhatsApp oficial: se ve ahí (la recarga de abajo trae el resto).
                s.oficial = { ...s.oficial, mensajes: fusionarMensajes(s.oficial.mensajes, [m]) };
            } else {
                s.qr = { ...s.qr, conversacion_id: r.conversacion_id || s.qr.conversacion_id, mensajes: fusionarMensajes(s.qr.mensajes, [m]) };
            }
        }
        this.pegarAlFondo = true;
        this.za.cargarEsfuerzo();
        this.cargar({ silencioso: true });
    }

    async abrirProgramar() {
        const s = this.state;
        s.programando = !s.programando;
        s.errorEnvio = null;
        if (s.programando && !s.cuando) {
            // La apertura del horario laboral (la que sugiere el servidor); si ya pasó, se pide de nuevo.
            let sugerido = this.za.estado.programar_sugerido;
            try {
                const estado = await this.orm.silent.call(MODELO, "za_estado", []);
                sugerido = estado.programar_sugerido || sugerido;
                this.za.estado = { ...this.za.estado, ...estado };
            } catch {
                /* se usa la que ya se tenía */
            }
            s.cuando = aCampoDeFecha(sugerido);
        }
    }

    ponerApertura() {
        const sugerido = this.za.estado.programar_sugerido;
        if (sugerido) {
            this.state.cuando = aCampoDeFecha(sugerido);
        }
    }

    alCambiarCuando(ev) {
        this.state.cuando = ev.target.value;
    }

    // ------------------------------------------------------------------
    // El turno y el descarte
    // ------------------------------------------------------------------

    async accion(nombre, metodo, args, alTerminar) {
        const s = this.state;
        if (s.accionando) {
            return;
        }
        s.accionando = nombre;
        s.errorAccion = null;
        try {
            const respuesta = await this.orm.call(MODELO, metodo, args);
            await alTerminar(respuesta);
        } catch (error) {
            s.errorAccion = mensajeDeError(error);
        } finally {
            s.accionando = null;
        }
    }

    /** «⋯»: Devolver al asistente, Descartar y las demás funciones del caso. */
    alternarMas() {
        this.state.mas = !this.state.mas;
        this.state.menuCaja = false;
        this.state.resumen.abierto = false;
    }

    cerrarMas() {
        this.state.mas = false;
    }

    tomar() {
        this.state.mas = false;
        return this.accion("tomar", "za_tomar", [this.props.casoId], (tarjeta) => {
            this.vCarga++;
            this.state.tarjeta = tarjeta;
            this.za.actualizarFila(tarjeta);
            this.avisar("Listo: lo tienes tú. El asistente se calla mientras lo tengas.");
        });
    }

    pedirDevolver() {
        this.state.mas = false;
        this.state.devolviendo = !this.state.devolviendo;
        this.state.descartando = false;
        this.state.errorAccion = null;
    }

    devolver() {
        const nota = this.state.nota.trim();
        const args = nota ? [this.props.casoId, nota] : [this.props.casoId];
        return this.accion("devolver", "za_devolver_al_asistente", args, (tarjeta) => {
            this.vCarga++;
            this.state.tarjeta = tarjeta;
            this.state.devolviendo = false;
            this.state.nota = "";
            this.za.actualizarFila(tarjeta);
            this.avisar("Se lo devolviste al asistente.");
        });
    }

    pedirDescartar() {
        this.state.mas = false;
        this.state.descartando = !this.state.descartando;
        this.state.devolviendo = false;
        this.state.errorAccion = null;
    }

    /** «En qué quedó» (js/desenlace.js) guardó algo: la ficha se recarga para pintar el desenlace nuevo. */
    alCambiarDesenlace() {
        return this.cargar({ silencioso: true });
    }

    descartar(motivo) {
        const nombre = this.nombre;
        const texto = (MOTIVOS_DE_DESCARTE.find((m) => m.clave === motivo) || { nombre: motivo }).nombre;
        return this.accion("descartar", "za_descartar", [this.props.casoId, motivo], () => {
            this.za.guardarBorrador(this.props.casoId, "");
            this.notification.add(nombre + ": " + texto.toLowerCase() + ".", { type: "success", title: "Descartado" });
            this.za.quitarCaso(this.props.casoId);
            this.props.alCerrar();
        });
    }

    // ------------------------------------------------------------------
    // «Plantilla» del WhatsApp oficial
    // ------------------------------------------------------------------

    alternarPlantilla() {
        this.state.mas = false;
        this.state.plantilla = !this.state.plantilla;
    }

    cerrarPlantilla() {
        this.state.plantilla = false;
    }

    /** Lo que devolvió ``za_enviar_plantilla``: se cierra la lista, se avisa y se recarga la ficha (y el chat oficial). */
    async alEnviarPlantilla(r) {
        const s = this.state;
        s.plantilla = false;
        if (r.caso) {
            s.tarjeta = { ...s.tarjeta, ...r.caso };
            this.za.actualizarFila(r.caso);
        }
        if (r.estado === "fallido") {
            s.errorEnvio = r.nota;
        } else {
            this.avisar(r.estado === "por_enviar" ? "La plantilla quedó por enviar: se reintenta sola." : "Plantilla enviada por el WhatsApp oficial.");
        }
        this.za.cargarEsfuerzo();
        await this.cargar({ silencioso: true });
    }

    // ------------------------------------------------------------------
    // El comprobante del cliente, a Caja (lo valida SOLO Caja)
    // ------------------------------------------------------------------

    /** Abre el recuadro para mandar a Caja el comprobante de este mensaje (con el pedido y cómo dijo que pagó). */
    pedirComprobante(mensaje) {
        const ordenes = this.ordenesParaComprobante;
        this.state.comprobando = {
            mensajeId: mensaje.id, ordenId: ordenes.length ? ordenes[0].id : null, forma: "", enviando: false, error: "",
        };
        // El recuadro se abre debajo de la foto: se deja a la vista sin mover el resto del chat.
        requestAnimationFrame(() => requestAnimationFrame(() => {
            this.cuerpo.el?.querySelector(".o_za_comprobante_caja")?.scrollIntoView({ block: "nearest" });
        }));
    }

    cancelarComprobante() {
        this.state.comprobando = null;
    }

    alElegirOrdenDelComprobante(ev) {
        this.state.comprobando.ordenId = Number(ev.target.value);
    }

    alElegirFormaDelComprobante(ev) {
        this.state.comprobando.forma = ev.target.value;
    }

    async mandarComprobante() {
        const c = this.state.comprobando;
        if (!c || c.enviando || !c.ordenId) {
            return;
        }
        c.enviando = true;
        c.error = "";
        try {
            const kwargs = c.forma ? { forma: c.forma } : {};
            const r = await this.orm.call(MODELO, "za_enviar_comprobante_a_caja", [this.props.casoId, c.mensajeId, c.ordenId], kwargs);
            this.state.comprobando = null;
            this.notification.add(
                r.ya_estaba ? "Ese comprobante ya estaba con Caja." : "Comprobante mandado a Caja. Ella lo valida; tú no.",
                { type: "success", title: "Caja" }
            );
            await this.cargar({ silencioso: true });
        } catch (error) {
            c.error = mensajeDeError(error);
            c.enviando = false;
        }
    }

    // ------------------------------------------------------------------
    // Funciones enchufadas (de otras piezas)
    // ------------------------------------------------------------------

    abrirFuncion(id) {
        const s = this.state;
        s.mas = false;
        s.menuCaja = false;
        if (this.za.funciones.find((f) => f.id === id)?.lugar === "caso") {
            s.herramienta = null;   // un solo panel al lado del chat
        }
        if (id === "tres_versiones" && s.funcion === id && s.tono) {
            // Venía de un tono (vista compacta): «Sugerir» muestra las tres sin volver a pedirlas.
            s.tono = null;
            return;
        }
        s.tono = null;
        s.funcion = s.funcion === id ? null : id;
    }

    /** Un tono de la fila «Sugerencias»: abre «Sugerir» en compacto y pone en la caja la versión de ese tono. */
    pedirTono(tono) {
        const s = this.state;
        if (!this.puedeEscribir) {
            return;
        }
        s.mas = false;
        s.tono = tono;
        s.pedidoTono++;
        s.funcion = "tres_versiones";
    }

    cerrarFuncion() {
        this.state.funcion = null;
        this.state.tono = null;
    }

    // ------------------------------------------------------------------
    // Las herramientas de la caja (``caja_herramientas.js``)
    // ------------------------------------------------------------------

    registrarHerramientas(componente) {
        this.herramientas = componente;
    }

    /** «Foto del catálogo» o «🚚 Envío»: un panel al lado del chat (cierra la función del caso que estuviera abierta). */
    abrirHerramienta(id, { abrir = false } = {}) {
        const s = this.state;
        s.mas = false;
        s.menuCaja = false;
        if (id === "cotizacion" && !abrir && s.herramienta !== id) {
            s.cotizacionElegida = null;   // desde el chip: la más nueva
        }
        s.herramienta = s.herramienta === id && !abrir ? null : id;
        if (s.herramienta && this.funcionAbierta?.lugar === "caso") {
            s.funcion = null;
        }
    }

    cerrarHerramienta() {
        this.state.herramienta = null;
    }

    /** Lo que mandó una herramienta (foto, cotización, envío): sin tocar lo que estaba escrito en la caja. */
    alEnviarDesdeHerramienta(r, exito) {
        this.despuesDeEnviar(r, { deLaCaja: false, exito });
    }

    /** «Citar» un mensaje del cliente: queda arriba de la caja hasta enviar o quitarlo. */
    citar(m) {
        const caja = this.state.caja;
        caja.modo = "respuesta";
        caja.cita = m;
        this.caja.el?.focus({ preventScroll: true });
    }

    alPegar(ev) {
        this.herramientas?.alPegar(ev);
    }

    /** Lo que una función del caso cambió: se vuelve a pedir todo (tarjeta y chat). */
    alCambiarElCaso() {
        return this.cargar({ silencioso: true });
    }

    // ------------------------------------------------------------------
    // «Ver más», «✨ Resumen ▾», el «+» de la caja y «Reintentar»
    // ------------------------------------------------------------------

    /** Abre (o cierra, si ya estaba) «Datos», «Cotizaciones» o «Historial». */
    verVista(vista) {
        this.state.mas = false;
        this.state.vista = vista && this.state.vista !== vista ? vista : null;
    }

    alternarResumen() {
        const r = this.state.resumen;
        r.abierto = !r.abierto;
        this.state.mas = false;
        this.state.menuCaja = false;
        if (r.abierto && !r.datos && !r.cargando) {
            this.cargarResumen(false);
        }
    }

    /** El resumen con IA (``za_resumen``); «Actualizar» pide uno nuevo. Cuesta un poco de IA: solo al tocarlo. */
    async cargarResumen(regenerar) {
        const r = this.state.resumen;
        if (r.cargando) {
            return;
        }
        r.cargando = true;
        r.error = "";
        const casoId = this.props.casoId;
        try {
            const datos = await this.orm.call(MODELO, "za_resumen", [casoId], { regenerar: !!regenerar });
            if (casoId === this.props.casoId) {
                r.datos = datos;
            }
        } catch (error) {
            r.error = mensajeDeError(error);
        } finally {
            r.cargando = false;
        }
    }

    /** Lo que trajo ``za_caja`` (la caja lo carga al abrir el cliente). */
    alCargarLaCaja(datos) {
        this.state.resumenIa = !!datos?.resumen_ia;
    }

    alternarMenuCaja() {
        this.state.menuCaja = !this.state.menuCaja;
        this.state.mas = false;
        this.state.resumen.abierto = false;
    }

    cerrarMenuCaja() {
        this.state.menuCaja = false;
    }

    /** «+ › Adjuntar»: el selector de archivos de la caja. */
    adjuntar() {
        this.state.menuCaja = false;
        this.herramientas?.elegirArchivos();
    }

    /** «+ › Nota interna» (o volver a «Respuesta»). */
    cambiarModo(modo) {
        this.state.menuCaja = false;
        if (this.herramientas) {
            this.herramientas.cambiarModo(modo);
        } else {
            this.state.caja.modo = modo;
        }
        if (modo === "nota") {
            this.state.programando = false;
        }
        this.caja.el?.focus({ preventScroll: true });
    }

    /** Los atajos de «Programar» (como en Conversaciones): en 1 hora, o mañana a las 8:00 a. m. (hora de Panamá). */
    ponerAtajo(cual) {
        const ahora = Date.now();
        if (cual === "hora") {
            this.state.cuando = aCampoDeFecha(new Date(ahora + HORA_MS).toISOString());
        } else {
            this.state.cuando = aCampoDeFecha(new Date(ahora + 24 * HORA_MS).toISOString()).slice(0, 10) + "T08:00";
        }
    }

    /** «Reintentar» un mensaje que no salió (``za_reintentar``: con los frenos del caso). */
    async reintentar(m) {
        const s = this.state;
        if (s.reintentando) {
            return;
        }
        s.reintentando = m.id;
        s.errorEnvio = null;
        try {
            const r = await this.orm.call(MODELO, "za_reintentar", [this.props.casoId, m.id]);
            if (r.caso) {
                s.tarjeta = { ...s.tarjeta, ...r.caso };
                this.za.actualizarFila(r.caso);
            }
            this.avisar(r.salio ? "Listo: ahora sí salió." : "Sigue sin salir: se reintenta solo. Si no sale, avísale a Gerencia.");
            await this.cargar({ silencioso: true });
        } catch (error) {
            s.errorEnvio = mensajeDeError(error);
        } finally {
            s.reintentando = null;
        }
    }

    // ------------------------------------------------------------------
    // Las cotizaciones: elegir cuál mandar o armar una nueva
    // ------------------------------------------------------------------

    /** «Mandar» una cotización de «Ver más › Cotizaciones»: abre «Cotización PDF» con esa ya elegida. */
    elegirCotizacion(c) {
        this.state.cotizacionElegida = c.id;
        this.state.vista = null;
        this.abrirHerramienta("cotizacion", { abrir: true });
    }

    /** Abre «Cerrar venta» en una cotización NUEVA (``nueva``) o en la que se diga (``ordenId``). */
    armarCotizacion({ nueva = false, ordenId = null } = {}) {
        if (!this.funcionCerrarVenta) {
            return;
        }
        this.za.cotizacionPedida = { casoId: this.props.casoId, nueva, ordenId, vez: Date.now() };
        this.state.herramienta = null;
        this.state.vista = null;
        this.state.mas = false;
        this.state.funcion = "cerrar_venta";
    }

    /** Lo que devolvió ``za_enviar_cotizacion`` desde el selector: se cierra el panel y se pone al día la ficha. */
    alEnviarCotizacion(r, exito) {
        this.state.herramienta = null;
        this.despuesDeEnviar(r, { deLaCaja: false, exito });
    }

    fechaDeDia(texto) {
        return fechaDeDia(texto);
    }

    // ------------------------------------------------------------------
    // Para las plantillas
    // ------------------------------------------------------------------

    dolares(valor) {
        return dolares(valor);
    }

    haceCuanto(iso) {
        return haceCuanto(iso);
    }

    fechaYHora(iso) {
        return fechaYHora(iso);
    }

    cuando(iso) {
        return cuando(iso);
    }
}
