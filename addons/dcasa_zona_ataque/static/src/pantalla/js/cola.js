/**
 * La cola de la Zona (boceto de Hillary, 2026-12-19): el buscador, el control segmentado de cinco filtros con su número
 * grande (Míos · Esperan · Calientes · Ventana · Cotiz.), «Más filtros ▾» con el resto, «N clientes · Quitar filtros» y
 * las tarjetas (quién y a qué hora; el último mensaje, de quien sea, en negrita y con su número si el cliente escribió y
 * no se ha leído; quién atiende, la temperatura y lo cotizado; la ventana; diseño aprobado el 2026-12-22). Primero los que
 * acaban de contestar, luego por puntuación: el orden lo da el servidor y aquí no se cambia.
 *
 * Los filtros, como en Conversaciones: independientes, se combinan, tocar uno prendido lo apaga y sin ninguno se ven todos.
 * El número de cada uno es cuántos quedarían si se prende además de los que ya están.
 */
import { Component, onWillUnmount, useEnv, useState } from "@odoo/owl";
import {
    FILTROS, FILTROS_A_LA_VISTA, cuando, dolares, haceCorto, haceCuanto, horaDeLista, horaDeTurno, inicialesDe, plural, resumenDeCaso, ventanaCorta,
    ventanaDe,
} from "./formato";
import { DcasaEtapaChip } from "@dcasa_conversaciones/js/etapa_venta";

const FILTRO = Object.fromEntries(FILTROS.map((f) => [f.clave, f]));
/** Espera tras la última tecla antes de buscar (como el buscador de productos de «Cerrar venta»). */
const ESPERA_DE_BUSQUEDA = 350;

export class ZaTarjeta extends Component {
    static template = "dcasa_zona_ataque.Tarjeta";
    static components = { DcasaEtapaChip };
    static props = ["caso", "abierta", "nuevo", "maxPuntuacion", "alAbrir", "alDescartar"];

    setup() {
        this.za = useState(useEnv().za);
    }

    get caso() {
        return this.props.caso;
    }

    get resumen() {
        return resumenDeCaso(this.caso);
    }

    /** «MP» de «María Pérez»: lo único que se ve de la tarjeta con la lista reducida a una tira. */
    get iniciales() {
        return inicialesDe(this.caso.cliente?.nombre || "");
    }

    /**
     * «contestó hace 1 h» (arriba a la derecha, como en el boceto): cuándo escribió el CLIENTE por última vez, por el QR o
     * por el oficial. No cuenta lo que le mandamos ni la hora en que el caso entró a la Zona (auditoría del 19 dic, E17).
     */
    get contesto() {
        const momento = this.caso.ultimo_del_cliente_en;
        return momento ? haceCorto(momento) : "";
    }

    /** El último mensaje, de quien sea: «Tú: …», «Asistente: …», «Pilar: …» o, sin nombre delante, lo que dijo el cliente. */
    get ultimo() {
        const m = this.caso.ultimo_mensaje;
        return { de: m?.de ? m.de + ": " : "", texto: m?.texto || "" };
    }

    /** Su hora, corta: «10:45 a. m.», «Ayer», «5 dic». */
    get horaDelUltimo() {
        void this.za.tick;
        return horaDeLista(this.caso.ultimo_mensaje?.en);
    }

    /** Lo que dice el globo de la hora: «Contestó hace 5 min y espera respuesta» o cuándo escribió el cliente. */
    get ayudaDeLaHora() {
        const hace = this.contesto;
        if (!hace) {
            return null;
        }
        return this.caso.espera_respuesta ? "Contestó " + hace + " y espera respuesta" : "El cliente escribió " + hace;
    }

    /** Cuántos mensajes del cliente no ha leído quien mira («99+» como mucho). */
    get sinLeer() {
        const n = this.caso.sin_leer || 0;
        return { n, texto: n > 99 ? "99+" : String(n), ayuda: n === 1 ? "1 mensaje sin leer" : n + " mensajes sin leer" };
    }

    /** Quién atiende: la persona (con el candado si tiene el turno), un agente de IA o el asistente. */
    get atiende() {
        const a = this.caso.atiende_por || { tipo: "nadie", nombre: "Sin atender" };
        const conTurno = this.caso.reclamado_por_mi || this.caso.reclamado_por;
        const icono = { persona: conTurno ? "fa-lock" : "fa-user-o", agente: "fa-bolt", asistente: "fa-magic", nadie: "fa-circle-o" }[a.tipo];
        return { clase: "o_" + a.tipo, icono, nombre: a.nombre };
    }

    /** Lo que lleva sin respuesta: «Contestó hace 5 min» o «Última actividad hace 2 días» (para el lector de pantalla). */
    get actividad() {
        const caso = this.caso;
        const cuanto = haceCuanto(caso.ultima_interaccion);
        if (!cuanto) {
            return "";
        }
        return caso.espera_respuesta ? "Contestó " + cuanto : "Última actividad " + cuanto;
    }

    get enLaZona() {
        return this.caso.pasado_en ? "En la Zona " + haceCuanto(this.caso.pasado_en) : "";
    }

    get valor() {
        return this.caso.valor > 0 ? dolares(this.caso.valor) : "";
    }

    get puntuacionTexto() {
        return "Puntuación " + (this.caso.puntuacion || 0).toFixed(2);
    }

    /** De quién es el turno, en una línea corta. */
    get turno() {
        const caso = this.caso;
        if (caso.reclamado_por_mi) {
            return { texto: "Lo tienes tú", icono: "fa-lock", mio: true };
        }
        if (caso.reclamado_por) {
            return { texto: "Lo atiende " + caso.reclamado_por.nombre, icono: "fa-lock", mio: false };
        }
        if (caso.espera_persona) {
            return { texto: "Espera a una persona", icono: "fa-hand-paper-o", mio: false };
        }
        const sin = { espera: "Nadie lo ha tomado", juan: "Lo atiende el asistente (Juan)", agente: "Lo atiende un agente de IA",
            persona: "Su turno venció" };
        return { texto: sin[caso.atiende] || caso.atiende_nombre, icono: "fa-user-o", mio: false };
    }

    /** La ventana de 24 horas del WhatsApp oficial (abierta o cerrada); ``null`` si no tiene chat por el oficial. */
    get ventana() {
        return ventanaDe(this.caso);
    }

    /** La línea 4 en corto: «● Ventana abierta · cierra en 22 h» (``tick`` la vuelve a contar con el reloj de la cola). */
    get ventanaCorta() {
        void this.za.tick;
        return ventanaCorta(this.caso);
    }

    /** «No por el QR» solo cuando NO se puede y la ventana del oficial no está abierta (el boceto no lo dice si se puede). */
    get avisoQr() {
        const v = this.ventanaCorta;
        return !this.caso.contacto?.se_puede && (!v || v.estado !== "abierta") ? this.contacto : null;
    }

    /** Si se le puede escribir por el QR: ``corto`` va en la tarjeta («QR» o «No por el QR») y ``texto`` dice por qué. */
    get contacto() {
        const c = this.caso.contacto;
        if (c.se_puede) {
            return { clase: "o_si", icono: "fa-check-circle", corto: "QR", texto: "Se puede escribir por el QR" };
        }
        const cuandoSi = c.cuando_si ? " · podrás " + cuando(c.cuando_si) : "";
        return { clase: "o_no", icono: "fa-ban", corto: "No por el QR", texto: "No por el QR: " + (c.por_que_no || "ahora no se puede") + cuandoSi };
    }

    abrir() {
        this.props.alAbrir(this.caso.id);
    }

    /** «Descartar» sin abrir primero el chat: abre la ficha con los motivos a la vista. */
    descartar() {
        this.props.alDescartar(this.caso.id);
    }
}

export class ZaCola extends Component {
    static template = "dcasa_zona_ataque.Cola";
    static components = { ZaTarjeta };
    static props = { alAbrir: Function, alDescartar: Function };

    setup() {
        this.za = useState(useEnv().za);
        this.state = useState({ mas: false, texto: this.za.busqueda || "" });
        this.esperaDeBusqueda = null;
        onWillUnmount(() => clearTimeout(this.esperaDeBusqueda));
        this.filtrosALaVista = FILTROS_A_LA_VISTA.map((clave) => FILTRO[clave]);
        this.filtrosEnMas = FILTROS.filter((f) => !FILTROS_A_LA_VISTA.includes(f.clave));
    }

    /** Los filtros prendidos que están dentro de «Más filtros ▾»: el botón dice cuántos y queda marcado. */
    get activosEnMas() {
        const activos = this.za.filtros.filter((clave) => !FILTROS_A_LA_VISTA.includes(clave));
        return this.za.etapaVenta ? [...activos, "etapa_venta"] : activos;
    }

    /** Las etiquetas de venta del menú «Más filtros», con cuántos hay de cada una (con los filtros de arriba). */
    get etapasDelMenu() {
        return (this.za.etapasVenta.opciones || []).map((o) => ({ ...o, cuenta: this.za.conteosEtapa[o.clave] || 0 }));
    }

    elegirEtapa(clave) {
        this.za.elegirEtapaVenta(clave);
    }

    get textoMas() {
        const n = this.activosEnMas.length;
        return n ? "Más filtros (" + n + ")" : "Más filtros";
    }

    /** «12 clientes» con los filtros (o la búsqueda) puestos. */
    get resumenFiltros() {
        return plural(this.za.total, "cliente", "clientes");
    }

    /**
     * Con filtros (o una búsqueda): cuántos clientes esperan respuesta y NO se ven en esta lista (la cifra de arriba menos
     * los que esperan aquí). Así, con «Míos» en 0, la lista nunca dice «todo al día» mientras otros esperan (auditoría del
     * 19 dic, E2): dice cuántos hay y ofrece «Ver todos».
     */
    get otrosEsperando() {
        if (!this.za.hayFiltros) {
            return 0;
        }
        return Math.max(0, this.za.respondieron - (this.za.conteos.respondieron || 0));
    }

    get textoOtros() {
        const n = this.otrosEsperando;
        const quien = this.za.filtros.length === 1 && this.za.filtros[0] === "mios" ? (n === 1 ? " que no es tuyo" : " que no son tuyos") : " fuera de estos filtros";
        return (n === 1 ? "1 cliente" + quien + " espera" : n + " clientes" + quien + " esperan") + " respuesta.";
    }

    /** Los nombres de los filtros prendidos, para leerlos de corrido («Míos y Esperan respuesta»). */
    get nombresPrendidos() {
        return this.za.filtros.map((c) => this.nombreDelFiltro(c)).join(" y ");
    }

    /** El buscador (pedido del dueño, 2026-12-18): nombre o últimos números del celular, como en Conversaciones. */
    alEscribirBusqueda(ev) {
        this.state.texto = ev.target.value;
        clearTimeout(this.esperaDeBusqueda);
        const texto = this.state.texto;
        const listo = texto.trim().length === 0 || texto.replace(/\D/g, "").length >= 4 || /\p{L}{2}/u.test(texto);
        if (!listo) {
            return;
        }
        this.esperaDeBusqueda = setTimeout(() => this.za.buscar(texto), ESPERA_DE_BUSQUEDA);
    }

    alTeclearBusqueda(ev) {
        if (ev.key === "Enter") {
            clearTimeout(this.esperaDeBusqueda);
            this.za.buscar(this.state.texto);
        } else if (ev.key === "Escape" && this.state.texto) {
            ev.stopPropagation();
            this.limpiarBusqueda();
        }
    }

    limpiarBusqueda() {
        clearTimeout(this.esperaDeBusqueda);
        this.state.texto = "";
        this.za.buscar("");
    }

    alternarMas() {
        this.state.mas = !this.state.mas;
    }

    cerrarMas() {
        this.state.mas = false;
    }

    /** Escape cierra «Más». */
    alTeclear(ev) {
        if (ev.key === "Escape" && this.state.mas) {
            ev.stopPropagation();
            this.state.mas = false;
        }
    }

    nombreDelFiltro(clave) {
        return (FILTRO[clave] || { nombre: clave }).nombre;
    }

    cuenta(clave) {
        return this.za.conteos[clave] || 0;
    }

    /**
     * Los que acaban de contestar van arriba y aparte; los demás, por puntuación (el orden ya viene del servidor). La cuenta
     * de cada sección es la de verdad (con los filtros), no solo lo que ya se cargó.
     */
    /** Las secciones en el orden del servidor (pedido del dueño, 2026-12-20): «Acaban de contestar» (esperan respuesta),
     * «Ya escribieron» (escribieron desde que entraron a la Zona y ya se les contestó: se quedan arriba hasta salir con
     * «Completado» o «Perdió interés»), lo demás por prioridad y, al final, «Después de la venta» (esperan su entrega). */
    get secciones() {
        const casos = this.za.casos;
        const contestaron = casos.filter((c) => c.espera_respuesta);
        const escribieron = casos.filter((c) => !c.espera_respuesta && c.escribio_en);
        const postventa = casos.filter((c) => !c.espera_respuesta && !c.escribio_en && c.etapa_venta?.postventa);
        const demas = casos.filter((c) => !c.espera_respuesta && !c.escribio_en && !c.etapa_venta?.postventa);
        const enEspera = this.za.conteos.respondieron ?? contestaron.length;
        const salida = [];
        if (contestaron.length) {
            salida.push({ clave: "contestaron", nombre: "Acaban de contestar", urgente: true, casos: contestaron,
                cuenta: Math.max(enEspera, contestaron.length) });
        }
        if (escribieron.length) {
            salida.push({ clave: "escribieron", nombre: "Ya escribieron", urgente: false, casos: escribieron,
                cuenta: escribieron.length });
        }
        if (demas.length) {
            salida.push({ clave: "demas", nombre: contestaron.length || escribieron.length ? "Lo que sigue por prioridad" : "Por prioridad",
                urgente: false, casos: demas,
                cuenta: Math.max(this.za.total - enEspera - escribieron.length - postventa.length, demas.length) });
        }
        if (postventa.length) {
            salida.push({ clave: "postventa", nombre: "Después de la venta", urgente: false, casos: postventa,
                cuenta: postventa.length });
        }
        return salida;
    }

    get maxPuntuacion() {
        return this.za.casos.reduce((max, c) => Math.max(max, c.puntuacion || 0), 0);
    }

    /** Lo que dice la lista cuando no hay nadie (amable; con filtros, siempre ofrece quitarlos). */
    get textoVacio() {
        const filtros = this.za.filtros;
        const otros = this.za.total === 0 && filtros.length ? " Quita los filtros para ver a todos." : "";
        if (this.za.busqueda) {
            return {
                titulo: `Nadie coincide con «${this.za.busqueda}»`,
                texto: "Solo busca entre los clientes de la Zona que siguen abiertos, por el nombre o por los ÚLTIMOS números del celular."
                    + (filtros.length ? " Quita los filtros o borra la búsqueda." : " Borra la búsqueda para ver a todos."),
            };
        }
        if (filtros.length === 1 && filtros[0] === "mios") {
            return { titulo: "No tienes clientes tuyos ahora", texto: "Ninguno te tocó a ti todavía." + otros };
        }
        if (filtros.length === 1 && filtros[0] === "respondieron") {
            return { titulo: "Aún nadie contesta", texto: "Cuando un cliente conteste, sube aquí solo y te avisamos." + otros };
        }
        if (filtros.length) {
            return { titulo: "No hay clientes con esos filtros", texto: "Ninguno es «" + this.nombresPrendidos + "» por ahora." + otros };
        }
        return { titulo: "Todo al día", texto: "No hay clientes por seguir. Buen trabajo: tómate un respiro, que cuando llegue alguien te avisamos." };
    }

    esDelFiltro(clave) {
        return this.za.tieneFiltro(clave);
    }

    /** Un toque prende el filtro; otro lo apaga (como en Conversaciones). El menú «Más filtros» queda abierto para combinar. */
    elegir(clave) {
        this.za.alternarFiltro(clave);
    }

    quitarFiltros() {
        this.state.mas = false;
        this.za.quitarFiltros();
    }

    verMas() {
        this.za.verMas();
    }

    reintentar() {
        this.za.cargarCola();
    }

    estaAbierta(caso) {
        return this.za.seleccionadoId === caso.id;
    }

    esNuevo(caso) {
        return !!this.za.nuevos[caso.id];
    }

    get ultimaActualizacion() {
        return this.za.ultimaCarga ? horaDeTurno(new Date(this.za.ultimaCarga).toISOString()) : "";
    }
}
