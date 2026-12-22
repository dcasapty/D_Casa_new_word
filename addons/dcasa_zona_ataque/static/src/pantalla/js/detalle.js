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
import { elementosDelHilo, fusionarMensajes, iconoDeArchivo, mensajeDeError, tamano } from "@dcasa_conversaciones/js/utilidades";
import { VisorImagenes } from "@dcasa_conversaciones/js/visor";
import { MODELO } from "./store";
import { ZaPlantillaOficial } from "./plantilla_oficial";
import { ZaDesenlace } from "./desenlace";
import { ZaEtapaVenta } from "./etapa_venta";
import { DcasaEtapaChip } from "@dcasa_conversaciones/js/etapa_venta";
import { ZaCajaHerramientas, ZaPanelEnvio, ZaPanelFoto, cajaVacia } from "./caja_herramientas";
import { ZaDialogoCotizacion } from "./cotizacion";
import { ZaCopiarDatos } from "./copiar_datos";
import { ZaEnlaceDePago } from "./enlace_pago";
import { ZaSeparadorLado, estiloDelLado, fichaRecordada, recordarFicha, usarAnchoDelLado } from "./separador";
import { TONOS } from "./tres_versiones";
import {
    ETAPAS, ETAPAS_ABIERTAS, MOTIVOS_DE_DESCARTE, aCampoDeFecha, cuando, deCampoDeFecha, dolares, fechaDeDia, fechaYHora, filasDeLaCaja,
    haceCuanto, hora, horaDeTurno, inicialesDe, limitesParaProgramar, ventanaDe,
} from "./formato";

const MAX_TEXTO = 4000;
const HORA_MS = 60 * 60 * 1000;
const CERCA_DEL_FONDO = 120;
const MS_DEL_AVISO = 6000;

/** Juan (o una persona) dijo que alguno de sus archivos es un comprobante de pago; los de antes solo decían «sensible». */
export function esComprobante(m) {
    return (m.adjuntos || []).some((a) => a.clase === "comprobante" || (a.sensible && !a.clase));
}

/** Todos sus archivos son una cédula u otra cosa que una persona marcó «No es un comprobante». */
export function noEsComprobante(m) {
    const adjuntos = m.adjuntos || [];
    return adjuntos.length > 0 && adjuntos.every((a) => ["identidad", "no_comprobante"].includes(a.clase));
}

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
        alDecirSiEs: { type: Function, optional: true },
        // «Citar»: responder a este mensaje del cliente (como en Conversaciones).
        alCitar: { type: Function, optional: true },
        // «Reintentar» un mensaje nuestro que no salió (como en Conversaciones).
        alReintentar: { type: Function, optional: true },
        reintentando: { type: Boolean, optional: true },
        // Tocar una foto la abre en el visor (el mismo de Conversaciones).
        alAbrirImagen: { type: Function, optional: true },
    };

    abrirImagen(a) {
        this.props.alAbrirImagen?.(a);
    }

    /** A dónde lleva un archivo que no es foto, audio ni video: un PDF se abre a la vista (sin descargarlo). */
    enlaceDe(a) {
        const esPdf = /pdf/i.test(a.mime || "") || /\.pdf$/i.test(a.nombre || "");
        return esPdf && a.id ? "/web/content/" + a.id : a.url;
    }

    iconoDeArchivo(mime, nombre) {
        return iconoDeArchivo(mime, nombre);
    }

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

    /** ¿Lo puede mandar a Caja (o decir que no es un comprobante) quien mira? Lo que Caja ya tiene, no. */
    get porMandar() {
        const c = this.props.comprobante;
        return !!this.props.puedeComprobante && this.puedeSerComprobante && (!c || c.estado === "rechazado");
    }

    /** Juan vio una cédula, o una persona dijo «No es un comprobante»: no se ofrece mandarla a Caja. */
    get noEsComprobante() {
        return noEsComprobante(this.m);
    }

    get mostrarBotonComprobante() {
        return this.porMandar && !this.noEsComprobante;
    }

    /** Marcado como comprobante (por Juan o por una persona): «Mandar a Caja» sale grande. En otra foto, como un enlace. */
    get esComprobante() {
        return esComprobante(this.m);
    }

    get mostrarComprobante() {
        return !!this.props.comprobante || this.porMandar;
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

    setup() {
        this.formas = [["yappy", "Yappy"], ["transferencia", "Transferencia"], ["otra", "Otra"]];
    }

    dolares(valor) {
        return dolares(valor);
    }
}

export class ZaDetalle extends Component {
    static template = "dcasa_zona_ataque.Detalle";
    static components = {
        ZaMensaje, ZaFormularioComprobante, ZaPlantillaOficial, ZaCajaHerramientas, ZaPanelEnvio, ZaPanelFoto,
        ZaDesenlace, ZaEtapaVenta, DcasaEtapaChip, ZaSeparadorLado, VisorImagenes, ZaDialogoCotizacion, ZaEnlaceDePago, ZaCopiarDatos,
    };
    static props = { casoId: Number, estrecha: { type: Boolean, optional: true }, alCerrar: Function };

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.accionDeOdoo = useService("action");
        this.za = useState(useEnv().za);
        this.cuerpo = useRef("cuerpo");
        this.caja = useRef("caja");
        this.titulo = useRef("titulo");
        this.principal = useRef("principal");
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
            // El panel de la derecha: ¿está abierta la ficha del cliente? (se recuerda por persona; en el celular nace
            // cerrada). El menú de la etiqueta de venta; «✨ Resumen»; el «+» de la caja.
            ficha: !this.props.estrecha && fichaRecordada(),
            anchoChat: "",
            etiqueta: false,
            // «Cambiar» la etiqueta de venta dentro de la ficha (el menú de la cabecera es ``etiqueta``).
            etiquetaEnFicha: false,
            copiado: false,
            resumen: { abierto: false, cargando: false, datos: null, error: "" },
            menuCaja: false,
            // Las cotizaciones abiertas del cliente (``za_cotizaciones``) y la que se eligió para mandar en PDF.
            cotizaciones: [],
            cotizacionElegida: null,
            cotizacionNueva: false,
            // Lo que dijo ``za_caja`` (lo carga la caja): si el resumen con IA está encendido.
            resumenIa: false,
            reintentando: null,
        });
        /** El ancho del panel de la derecha (se arrastra su borde; se recuerda por persona). */
        this.anchoLado = usarAnchoDelLado();
        /** El visor de fotos de Conversaciones pide un «almacén» con ``visor`` y ``cerrarVisor()``: este es el de la Zona. */
        this.visor = useState({
            visor: null,
            cerrarVisor() {
                this.visor = null;
            },
        });
        this.abrirImagen = (a) => this.verImagen(a);
        /** Lo que «Cotización en PDF» (el diálogo de Conversaciones) le pide a su almacén, con la API de la Zona. */
        this.almacenDeCotizacion = useState(this.crearAlmacenDeCotizacion());
        /** Las herramientas de la caja (se registran al montarse): el teclado de «/» y «@» pasa primero por ellas. */
        this.herramientas = null;
        /** «Citar» para los mensajes del cliente (una sola función: no cambia en cada repintado). */
        this.citarMensaje = (m) => this.citar(m);
        this.reintentarMensaje = (m) => this.reintentar(m);
        // Esc cierra los menús abiertos («⋯», «+» y «Resumen»).
        this.alTeclaGlobal = (ev) => {
            if (ev.key === "Escape" && (this.state.mas || this.state.menuCaja || this.state.resumen.abierto || this.state.etiqueta)) {
                this.state.mas = false;
                this.state.menuCaja = false;
                this.state.resumen.abierto = false;
                this.state.etiqueta = false;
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
            // La columna del chat mide su propio ancho: angosta, la cabecera y las herramientas se compactan (zz_comodidad.scss).
            try {
                this.vigiaDeAncho = new ResizeObserver((entradas) => {
                    const w = entradas[0]?.contentRect?.width || 0;
                    this.state.anchoChat = w <= 600 ? "o_chat_a o_chat_b o_chat_c" : w <= 700 ? "o_chat_a o_chat_b" : w <= 820 ? "o_chat_a" : "";
                });
                this.vigiaDeAncho.observe(this.principal.el);
            } catch {
                /* sin ResizeObserver la pantalla sirve igual, sin compactarse */
            }
        });
        onPatched(() => {
            if (this.pegarAlFondo && this.cuerpo.el) {
                this.cuerpo.el.scrollTop = this.cuerpo.el.scrollHeight;
                this.pegarAlFondo = false;
            }
        });
        onWillUnmount(() => {
            this.za.capasDelCliente = 0;
            this.za.ladoAbierto = false;
            this.vigiaDeAncho?.disconnect();
            document.removeEventListener("keydown", this.alTeclaGlobal);
            for (const reloj of this.relojes) {
                clearTimeout(reloj);
            }
        });
        // El «atrás» del teléfono cierra primero lo de más arriba (las fotos, una ventana, el panel) y después el chat:
        // la pantalla cuenta estas capas (``capasDelCliente``) y pide cerrar la de arriba (``cerrarCapaPedida``).
        useEffect((capas, lado) => {
            this.za.capasDelCliente = capas;
            this.za.ladoAbierto = !!lado;
        }, () => [this.capas, this.lado]);
        useEffect((pedido) => {
            if (pedido) {
                this.cerrarLaDeArriba();
            }
        }, () => [this.za.cerrarCapaPedida]);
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
    /** Cambia cuando se manda un comprobante o Caja lo resuelve: la línea del pedido se pone al día sin volver a montarse. */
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

    /** Lo del oficial: un rótulo fino (como el de los días) y su nota en el globo de ayuda. La ventana se dice arriba. */
    get oficial() {
        if (this.escribeOficial) {
            return { clase: "o_activo", titulo: "WhatsApp oficial", nota: "Lo que escribas sale por aquí." };
        }
        const abierta = this.ventana?.estado === "abierta";
        return {
            clase: "o_gris",
            titulo: "Antes, por el WhatsApp oficial",
            nota: abierta ? "por el oficial ahora no se le escribe: sigue por el QR" : "por el oficial ya no se puede escribir (ventana cerrada): sigue por el QR",
        };
    }

    /** El botón de enviar: «Enviar» a la vista; por dónde sale lo dice la cabecera (y el lector de pantalla lo oye aquí). */
    get botonEnviar() {
        if (this.esNota) {
            return { texto: "Guardar nota", corto: "Guardar nota" };
        }
        return { texto: this.escribeOficial ? "Enviar por el oficial" : "Enviar por el QR", corto: "Enviar" };
    }

    /** La pista de la caja de texto, corta (cabe en una línea también en el celular). */
    get pista() {
        if (this.esNota) {
            return "Nota interna (@ avisa a una compañera)";
        }
        return this.props.estrecha || this.state.anchoChat.includes("o_chat_c") ? "Escribe tu respuesta…" : "Escribe tu respuesta… (/ para rápidas)";
    }

    /** ¿No se puede escribir por ningún lado ahora? (el QR no se puede y no se escribe por el oficial). */
    get sinCanal() {
        return !this.motivoSinCaja && !this.escribeOficial && !!this.contacto && this.contacto.clase === "o_no";
    }

    /** Qué hacer cuando no sale por ningún lado, en palabras sencillas. */
    get queHacer() {
        const c = this.tarjeta?.contacto || {};
        if (this.puedePlantilla) {
            return this.props.estrecha
                ? "la ventana del oficial está cerrada: manda una plantilla (toca «+» y luego «Plantilla»)."
                : "la ventana del oficial está cerrada: manda una plantilla con el chip «Plantilla».";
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
            ? { clase: "o_oficial", icono: "fa-whatsapp", texto: "Sale por el WhatsApp oficial", corto: "Sale por el oficial" }
            : { clase: "o_qr", icono: "fa-qrcode", texto: "Sale por el QR", corto: "Sale por el QR" };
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
        // Una línea que crece con lo escrito (como en Conversaciones): vacía no le quita alto al chat.
        return filasDeLaCaja(this.state.texto, 1, this.props.estrecha ? 5 : 8, this.props.estrecha ? 30 : 64);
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
            return { clase: "o_mio", icono: "fa-lock", texto: "Lo tienes tú" + hasta, corto: t.reclamado_hasta ? "Tuyo hasta " + horaDeTurno(t.reclamado_hasta) : "" };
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

    /** Qué se ve en el panel de la derecha: la función del caso, una herramienta, la ficha, o nada (``null``). */
    get lado() {
        if (!this.tarjeta) {
            return null;
        }
        if (this.funcionAbierta?.lugar === "caso") {
            return "funcion";
        }
        if (["envio", "foto"].includes(this.state.herramienta)) {
            return "herramienta";
        }
        return this.state.ficha ? "ficha" : null;
    }

    get estiloDelLado() {
        return this.props.estrecha ? "" : estiloDelLado(this.anchoLado.ancho);
    }

    /** Cuántas cosas hay abiertas ENCIMA del chat (para el «atrás» del teléfono). */
    get capas() {
        return (this.lado ? 1 : 0) + (["cotizacion", "pago"].includes(this.state.herramienta) ? 1 : 0) + (this.visor.visor ? 1 : 0);
    }

    cerrarLaDeArriba() {
        const s = this.state;
        if (this.visor.visor) {
            this.visor.visor = null;
        } else if (["cotizacion", "pago"].includes(s.herramienta)) {
            s.herramienta = null;
        } else if (this.lado === "funcion") {
            this.cerrarFuncion();
        } else if (this.lado === "herramienta") {
            s.herramienta = null;
        } else if (this.lado === "ficha") {
            s.ficha = false;
        }
    }

    /** La etiqueta de venta del caso (``null`` si todavía no tiene). */
    get etiquetaDeVenta() {
        const e = this.tarjeta?.etapa_venta;
        return e?.clave ? e : null;
    }

    /** Lo que el servidor explica de por qué cayó aquí, solo si dice algo más que el nombre del motivo. */
    get motivoAparte() {
        const t = this.tarjeta;
        const limpio = (x) => String(x || "").replace(/[.\s]+$/, "").trim().toLowerCase();
        return t?.motivo_texto && limpio(t.motivo_texto) !== limpio(t.motivo_ingreso_nombre) ? t.motivo_texto : "";
    }

    /** Las ventas del cliente a las que se les puede sacar el enlace de pago (con algo por cobrar y sin pago). */
    get ordenesParaPago() {
        return (this.tarjeta?.ordenes || []).filter((o) => ["draft", "sent", "sale"].includes(o.estado) && o.total > 0 && !o.pago_confirmado);
    }

    get nombreDeHerramienta() {
        return { envio: "Envío", cotizacion: "Cotización en PDF", foto: "Foto del catálogo", pago: "Enlace de pago" }[this.state.herramienta] || "";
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
            if (tarjeta.sin_leer) {
                this.za.marcarLeido(id);   // ya lo tiene a la vista
            }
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
                this.state.comprobantes = r.comprobantes;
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
            // Mientras el servidor contestaba, la persona pudo escoger la hora («Mañana 8:00 a. m.»): esa manda.
            if (!s.cuando) {
                s.cuando = aCampoDeFecha(sugerido);
            }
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
        this.state.etiqueta = false;
    }

    cerrarMas() {
        this.state.mas = false;
    }

    /** Tocar fuera cierra el menú que esté abierto («⋯», la etiqueta de venta o «✨ Resumen»). */
    cerrarMenus() {
        this.state.mas = false;
        this.state.etiqueta = false;
        this.state.resumen.abierto = false;
    }

    /** La etiqueta de venta de la cabecera: un toque abre sus opciones; otro toque en una y queda. */
    alternarEtiqueta() {
        this.state.etiqueta = !this.state.etiqueta;
        this.state.mas = false;
        this.state.menuCaja = false;
        this.state.resumen.abierto = false;
    }

    /** Se guardó la etiqueta: el menú se cierra solo, salvo que pida algo más (el día del «Seguimiento»). */
    async alCambiarEtiqueta(r, pedido = {}) {
        await this.cargar({ silencioso: true });
        if (!(pedido.clave === "seguimiento" && !pedido.fecha)) {
            this.state.etiqueta = false;
            this.state.etiquetaEnFicha = false;
        }
    }

    alternarEtiquetaEnFicha() {
        this.state.etiquetaEnFicha = !this.state.etiquetaEnFicha;
        this.state.etiqueta = false;
    }

    /**
     * Las opciones de «Atiende»: quien lo atiende ahora, la persona que mira («Tomar») y el asistente («Devolver al
     * asistente»). Pasárselo a otra persona no se hace desde aquí: nadie le pone el turno a otra.
     */
    get quienesAtienden() {
        const t = this.tarjeta;
        const ahora = t.atiende_por || { tipo: "nadie", id: null, nombre: "Sin atender" };
        const yo = this.za.usuario;
        const opciones = [{ clave: "ahora", nombre: ahora.nombre, actual: true, puede: true }];
        if (yo && ahora.id !== yo.id) {
            opciones.push({ clave: "yo", nombre: yo.nombre + " (tú)", actual: false, puede: this.puedeTomar });
        }
        if (ahora.tipo !== "asistente") {
            opciones.push({ clave: "asistente", nombre: "Asistente", actual: false, puede: this.puedeDevolver });
        }
        return opciones;
    }

    /** Elegir en «Atiende» hace lo mismo que los botones: tomarlo, o pedir la nota y devolverlo al asistente. */
    alElegirQuienAtiende(ev) {
        const clave = ev.target.value;
        ev.target.value = "ahora";   // cambia cuando el servidor diga que cambió
        if (clave === "yo") {
            return this.tomar();
        }
        if (clave === "asistente" && !this.state.devolviendo) {
            if (this.props.estrecha) {
                this.state.ficha = false;   // en el celular la nota se escribe en el chat
            }
            this.pedirDevolver();
        }
    }

    abrirContacto() {
        this.accionDeOdoo.doAction({
            type: "ir.actions.act_window", res_model: "res.partner", res_id: this.tarjeta.cliente.id,
            views: [[false, "form"]], target: "current", name: this.nombre,
        });
    }

    // ------------------------------------------------------------------
    // El panel de la derecha: la ficha del cliente (👤)
    // ------------------------------------------------------------------

    /** 👤: abre o cierra la ficha. Si había otra cosa en el panel (envío, cerrar venta), la ficha la reemplaza. */
    alternarFicha() {
        const s = this.state;
        const abrir = this.lado !== "ficha";
        s.mas = false;
        s.etiqueta = false;
        if (abrir) {
            s.funcion = this.funcionAbierta?.lugar === "caso" ? null : s.funcion;
            s.herramienta = ["envio", "foto"].includes(s.herramienta) ? null : s.herramienta;
        }
        s.ficha = abrir;
        if (!this.props.estrecha) {
            recordarFicha(abrir);
        }
    }

    cerrarFicha() {
        this.state.ficha = false;
        if (!this.props.estrecha) {
            recordarFicha(false);
        }
    }

    /** «Copiar datos» (copiar_datos.js): el texto lo arma el servidor; sin cotización elegida, la más reciente. */
    pedirDatos(ordenId = null) {
        return this.orm.call(MODELO, "za_datos_para_confirmar", [this.props.casoId], ordenId ? { orden_id: ordenId } : {});
    }

    /** «Mandar al cliente»: queda en la caja para revisarlo y enviarlo; lo que ya estaba escrito no se pierde. */
    ponerDatosEnCaja(texto) {
        const antes = (this.state.texto || "").trim();
        this.ponerTexto(antes && antes !== texto ? `${antes}\n\n${texto}` : texto);
        if (this.props.estrecha) {
            this.state.ficha = false;   // en el celular la ficha tapa el chat
        }
    }

    async copiarCelular() {
        try {
            await navigator.clipboard.writeText(this.tarjeta?.cliente?.celular || "");
            this.state.copiado = true;
            const reloj = setTimeout(() => {
                this.relojes.delete(reloj);
                this.state.copiado = false;
            }, 2000);
            this.relojes.add(reloj);
        } catch {
            /* sin portapapeles: el número se puede seleccionar a mano */
        }
    }

    // ------------------------------------------------------------------
    // Las fotos: el visor de Conversaciones
    // ------------------------------------------------------------------

    /** Abre la foto en el visor, con todas las fotos del chat para pasar de una a otra con las flechas. */
    verImagen(adjunto) {
        const todos = [...this.state.oficial.mensajes, ...this.state.qr.mensajes, ...this.state.programados];
        const fotos = todos.flatMap((m) => (m.adjuntos || []).filter((a) => a.tipo === "imagen"));
        const imagenes = fotos.length ? fotos : [adjunto];
        const indice = Math.max(0, imagenes.findIndex((a) => a.id === adjunto.id));
        this.visor.visor = { imagenes, indice };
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

    alElegirFormaDelComprobante(forma) {
        this.state.comprobando.forma = this.state.comprobando.forma === forma ? "" : forma;
    }

    /** «No es un comprobante» o «Sí es un comprobante» de la foto del cliente (de las dos formas queda sensible). */
    async decirSiEsComprobante(mensaje, es) {
        try {
            await this.orm.call(MODELO, "za_es_comprobante", [this.props.casoId, mensaje.id, es]);
            await this.cargar({ silencioso: true });
        } catch (error) {
            this.state.errorAccion = mensajeDeError(error);
        }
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
        if (this.herramientas) {
            this.herramientas.state.rapidasAbiertas = false;   // una cosa a la vez sobre la caja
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
            s.cotizacionNueva = false;
        }
        s.herramienta = s.herramienta === id && !abrir ? null : id;
        // «Envío» y «Foto» van al panel de la derecha (uno a la vez); la cotización y el enlace de pago son ventanas.
        if (["envio", "foto"].includes(s.herramienta) && this.funcionAbierta?.lugar === "caso") {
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

    alternarResumen() {
        const r = this.state.resumen;
        r.abierto = !r.abierto;
        this.state.mas = false;
        this.state.etiqueta = false;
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

    /** «Mandar» una cotización de la ficha: abre «Cotización en PDF» con esa ya elegida. */
    elegirCotizacion(c) {
        this.state.cotizacionElegida = c.id;
        this.state.cotizacionNueva = false;
        this.abrirHerramienta("cotizacion", { abrir: true });
    }

    /** «Armar una cotización nueva»: la misma ventana de Conversaciones, directo en «buscar productos». */
    nuevaCotizacion() {
        this.state.cotizacionElegida = null;
        this.state.cotizacionNueva = true;
        this.abrirHerramienta("cotizacion", { abrir: true });
    }

    /** Abre «Cerrar venta» en una cotización NUEVA (``nueva``) o en la que se diga (``ordenId``): descuentos y combos. */
    armarCotizacion({ nueva = false, ordenId = null } = {}) {
        if (!this.funcionCerrarVenta) {
            return;
        }
        this.za.cotizacionPedida = { casoId: this.props.casoId, nueva, ordenId, vez: Date.now() };
        this.state.herramienta = null;
        this.state.mas = false;
        this.state.funcion = "cerrar_venta";
    }

    /**
     * El «almacén» que usa la ventana «Cotización en PDF» de Conversaciones (``DialogoCotizacion``), con la API de la
     * Zona: las cotizaciones abiertas del cliente (``za_cotizaciones``), el catálogo (``za_buscar_productos``), crear un
     * borrador (``za_cotizar`` con ``nueva``) y mandarla en PDF (``za_enviar_cotizacion``, con todos los frenos).
     */
    crearAlmacenDeCotizacion() {
        const detalle = this;
        const comoLaPide = (c) => ({ ...c, nombre: c.numero });
        return {
            panel: "cotizacion",
            notification: this.notification,
            get elegida() {
                return detalle.state.cotizacionElegida;
            },
            get empezarNueva() {
                return detalle.state.cotizacionNueva;
            },
            get puedeEscribir() {
                return detalle.puedeEscribir;
            },
            get puedeCambiar() {
                return !!detalle.funcionCerrarVenta;
            },
            cerrarPanel() {
                detalle.state.herramienta = null;
            },
            async cotizacionesAbiertas() {
                const r = await detalle.orm.call(MODELO, "za_cotizaciones", [detalle.props.casoId]);
                detalle.state.cotizaciones = r.cotizaciones;
                return { cliente: true, cotizaciones: r.cotizaciones.map(comoLaPide) };
            },
            async buscarCatalogo(consulta) {
                const r = await detalle.orm.silent.call(MODELO, "za_buscar_productos", [consulta, 8]);
                return {
                    productos: r.productos.map((p) => ({
                        id: p.id, nombre: p.nombre, precio_texto: p.precio_texto, es_combo: p.es_combo,
                        variante_id: p.es_combo ? null : p.producto_id,
                        variantes: p.es_combo ? [] : (p.variantes || []).map((v) => ({ id: v.producto_id, nombre: v.nombre, precio_texto: v.precio_texto })),
                    })),
                };
            },
            async crearCotizacion(lineas) {
                const r = await detalle.orm.call(MODELO, "za_cotizar", [
                    detalle.props.casoId, lineas.map((l) => ({ producto_id: l.variante_id, cantidad: l.cantidad })),
                ], { nueva: true });
                const lista = await detalle.orm.call(MODELO, "za_cotizaciones", [detalle.props.casoId]);
                detalle.state.cotizaciones = lista.cotizaciones;
                detalle.cargar({ silencioso: true });
                const nueva = lista.cotizaciones.find((c) => c.id === r.id) || { ...r, productos: "", texto: "" };
                return { cotizacion: comoLaPide(nueva) };
            },
            async enviarCotizacion(ordenId, texto, editado) {
                const kwargs = { orden_id: ordenId };
                if (editado && texto) {
                    kwargs.texto = texto;   // solo si se cambió: así el servidor arma el de siempre (con el saludo si toca)
                }
                const r = await detalle.orm.call(MODELO, "za_enviar_cotizacion", [detalle.props.casoId], kwargs);
                detalle.despuesDeEnviar(r, { deLaCaja: false, exito: "Cotización " + (r.orden?.numero || "") + " mandada en PDF." });
                return { ...r, enviado: r.mensaje?.estado_envio !== "por_enviar" };
            },
            cambiar(ordenId) {
                detalle.armarCotizacion({ ordenId });
            },
        };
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
