/**
 * Las herramientas de la caja de escribir de la Zona: lo mismo que tiene una vendedora en Conversaciones (pedido de la
 * dueña, 2026-12-18), más la calculadora de envíos a un clic.
 *
 *  - Respuestas rápidas: LAS MISMAS de Conversaciones (``dcasa.respuesta.rapida``). Se eligen con el botón o escribiendo
 *    «/» en la caja; Gerencia de ventas y la persona de la Zona guardan lo escrito como una nueva (2026-12-19).
 *  - Adjuntar fotos y documentos propios (también arrastrándolos sobre el chat o pegándolos).
 *  - Foto del catálogo y Cotización en PDF, directo, sin abrir «Cerrar venta». «Cotización PDF» abre un selector con
 *    TODAS las cotizaciones abiertas del cliente (``za_cotizaciones``): se elige cuál, se cambia el texto si hace falta
 *    y sale con ``za_enviar_cotizacion(caso, orden_id, texto)``; o «+ Armar una nueva» abre «Cerrar venta» en blanco.
 *  - La fila de chips del boceto de Hillary: ⚡ Rápidas · ✨ Sugerir · 📄 Cotización PDF · 🖼 Foto · 🚚 Envío (Sugerir y
 *    lo que enchufa el detalle llegan por las ranuras ``sugerir`` y ``extras``). Adjuntar y la nota interna viven en el
 *    «+» de la caja (en el detalle), que llama a ``elegirArchivos`` y ``cambiarModo``.
 *  - Citar un mensaje del cliente (el botón «Citar» de cada mensaje).
 *  - Nota interna (el cliente no la ve) y mencionar a una compañera con «@».
 *  - 🚚 Envío: la calculadora en un panel al lado; «Mandar el precio al cliente» y «Agregar a la cotización».
 *
 * Regla de oro: aquí no se envía nada por otra puerta ni se calcula ningún precio. Todo lo que lee el cliente sale por
 * el servidor de la Zona (``za_enviar``, ``za_enviar_foto_catalogo``, ``za_enviar_cotizacion``, ``za_enviar_envio``)
 * con todos sus frenos; los precios del envío salen del motor del servidor (``dcasa_envios/motor``).
 *
 * El borrador de la caja (``caja``: modo, archivos, cita y menciones) vive en el detalle, que es quien envía.
 */
import { Component, onMounted, onWillUnmount, onWillUpdateProps, useEnv, useRef, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import {
    atajoEnCurso, coincideConNombre, iconoDeArchivo, mencionEnCurso, mensajeDeError, tamano,
} from "@dcasa_conversaciones/js/utilidades";
import { MODELO } from "./store";

/** Lo que se puede mandar (lo mismo que acepta Conversaciones; el servidor vuelve a mirar el contenido). */
export const TIPOS_QUE_SE_SUBEN = /\.(jpe?g|png|webp|gif|pdf|docx?|xlsx?|txt|csv)$/i;
const ESPERA_DE_BUSQUEDA = 300;

/** El borrador vacío de la caja (lo que no es el texto). */
export function cajaVacia() {
    return { modo: "respuesta", adjuntos: [], cita: null, menciones: [] };
}

/** Un texto corto para mostrar lo citado (una línea). */
export function resumenDeCita(m) {
    const t = (m?.texto || "").replace(/\s+/g, " ").trim();
    if (t) {
        return t.length > 90 ? t.slice(0, 89) + "…" : t;
    }
    return (m?.adjuntos || []).length ? "(un archivo)" : "(mensaje)";
}

/** Lee un archivo del navegador en base64 (sin el «data:…,»). */
function enBase64(archivo) {
    return new Promise((ok, mal) => {
        const lector = new FileReader();
        lector.onload = () => ok(String(lector.result).split(",")[1] || "");
        lector.onerror = () => mal(new Error("No pude leer el archivo."));
        lector.readAsDataURL(archivo);
    });
}

export class ZaCajaHerramientas extends Component {
    static template = "dcasa_zona_ataque.CajaHerramientas";
    static props = {
        casoId: Number,
        tarjeta: { type: [Object, { value: null }], optional: true },
        caja: Object,
        texto: String,
        puedeEscribir: Boolean,
        herramienta: { type: [String, { value: null }], optional: true },
        estrecha: { type: Boolean, optional: true },
        // En el celular, mientras se descarta o se devuelve el caso, la fila de herramientas se esconde: así la caja
        // de escribir sigue a la vista (como las etiquetas de la cabecera).
        compacta: { type: Boolean, optional: true },
        // ¿Tiene el cliente alguna cotización abierta? (las trae el detalle con ``za_cotizaciones``).
        hayCotizaciones: { type: Boolean, optional: true },
        ponerTexto: Function,
        abrirHerramienta: Function,
        alEnviar: Function,
        registrar: Function,
        // Lo que trajo ``za_caja`` (p. ej. si el resumen con IA está encendido), para el detalle.
        alCargar: { type: Function, optional: true },
        slots: { type: Object, optional: true },
    };

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.za = useState(useEnv().za);
        this.archivo = useRef("archivo");
        this.raiz = useRef("raiz");
        this.state = useState({
            datos: { rapidas: [], equipo: [], puede_guardar_rapidas: false, limites: { adjuntos: 5, bytes: 10 * 1024 * 1024 } },
            rapidasAbiertas: false,
            opcion: 0,
            guardando: null, // el formulario «Guardar como respuesta rápida»: {atajo, descripcion, ocupado, error}
            ocupado: "",
            arrastrando: false,
            error: "",
        });
        this.contador = 0;
        this.props.registrar(this);
        onMounted(() => {
            this.cargar();
            // Soltar un archivo sobre el cliente abierto (el chat o la caja) lo adjunta.
            this.zona = this.raiz.el?.closest(".o_za_detalle_principal") || this.raiz.el?.closest(".o_za_caja");
            this.alArrastrar = (ev) => {
                if (ev.dataTransfer?.types?.includes("Files") && this.props.puedeEscribir && this.props.caja.modo !== "nota") {
                    ev.preventDefault();
                    this.state.arrastrando = true;
                }
            };
            this.alSalir = (ev) => {
                if (!this.zona?.contains(ev.relatedTarget)) {
                    this.state.arrastrando = false;
                }
            };
            this.alSoltar = (ev) => {
                const archivos = [...(ev.dataTransfer?.files || [])];
                this.state.arrastrando = false;
                if (archivos.length) {
                    ev.preventDefault();
                    this.agregarArchivos(archivos);
                }
            };
            this.zona?.addEventListener("dragover", this.alArrastrar);
            this.zona?.addEventListener("dragleave", this.alSalir);
            this.zona?.addEventListener("drop", this.alSoltar);
        });
        onWillUnmount(() => {
            this.props.registrar(null);
            this.zona?.removeEventListener("dragover", this.alArrastrar);
            this.zona?.removeEventListener("dragleave", this.alSalir);
            this.zona?.removeEventListener("drop", this.alSoltar);
            for (const a of this.props.caja.adjuntos) {
                if (a.local) {
                    URL.revokeObjectURL(a.local);
                }
            }
        });
    }

    async cargar() {
        try {
            this.state.datos = await this.orm.silent.call(MODELO, "za_caja", [this.props.casoId]);
            this.props.alCargar?.(this.state.datos);
        } catch {
            /* sin la lista la caja sigue sirviendo para escribir */
        }
    }

    get caja() {
        return this.props.caja;
    }

    get esNota() {
        return this.caja.modo === "nota";
    }

    get hayCotizacion() {
        return !!this.props.tarjeta?.cotizacion || !!this.props.hayCotizaciones;
    }

    // --- Modo: respuesta o nota interna -------------------------------------------------------------------

    cambiarModo(modo) {
        this.caja.modo = modo;
        this.state.rapidasAbiertas = false;
        if (modo === "nota") {
            this.caja.cita = null; // una nota no sale al cliente: no lleva cita
        }
    }

    // --- Respuestas rápidas ----------------------------------------------------------------------------------

    /** ¿Se ve la lista? Al escribir «/» al principio, o con el botón. */
    get hayRapidas() {
        return !this.esNota && this.props.puedeEscribir && (atajoEnCurso(this.props.texto) !== null || this.state.rapidasAbiertas);
    }

    get opcionesRapidas() {
        if (!this.hayRapidas) {
            return [];
        }
        const filtro = atajoEnCurso(this.props.texto) ?? "";
        return this.state.datos.rapidas.filter((r) => r.atajo.slice(1).startsWith(filtro.toLowerCase()));
    }

    alternarRapidas() {
        this.cambiarModo("respuesta");
        this.state.rapidasAbiertas = !this.state.rapidasAbiertas;
        this.state.opcion = 0;
    }

    async elegirRapida(r) {
        if (this.state.ocupado) {
            return;
        }
        this.state.ocupado = "rapida";
        this.state.error = "";
        try {
            const { texto } = await this.orm.call(MODELO, "za_texto_rapida", [this.props.casoId, r.atajo]);
            // Escribiendo «/hor» se reemplaza lo escrito; desde el botón, se agrega debajo de lo que ya había.
            const previo = this.props.texto.trim();
            const nuevo = previo && atajoEnCurso(previo) === null ? `${this.props.texto.trimEnd()}\n${texto}` : texto;
            this.state.rapidasAbiertas = false;
            this.props.ponerTexto(nuevo, { cerrar: false });
        } catch (error) {
            this.state.error = mensajeDeError(error);
        } finally {
            this.state.ocupado = "";
        }
    }

    pedirGuardarRapida() {
        this.state.guardando = { atajo: "", descripcion: "", ocupado: false, error: "" };
    }

    cancelarGuardarRapida() {
        this.state.guardando = null;
    }

    async guardarRapida() {
        const g = this.state.guardando;
        const texto = this.props.texto.trim();
        if (!g || g.ocupado) {
            return;
        }
        if (!g.atajo.trim() || !texto) {
            g.error = "Escribe el atajo (por ejemplo /envio) y el texto en la caja.";
            return;
        }
        g.ocupado = true;
        g.error = "";
        try {
            const r = await this.orm.call(MODELO, "za_guardar_rapida", [g.atajo, texto], { descripcion: g.descripcion || null });
            this.state.datos.rapidas = r.rapidas;
            this.state.guardando = null;
            this.notification.add(`Guardada como ${r.rapida.atajo}: ya la puede usar todo el equipo, aquí y en Conversaciones.`, { type: "success" });
            this.state.rapidasAbiertas = false;
        } catch (error) {
            g.error = mensajeDeError(error);
            g.ocupado = false;
        }
    }

    // --- Menciones con «@» (solo en una nota) --------------------------------------------------------------

    get mencionActual() {
        if (!this.esNota) {
            return null;
        }
        const el = document.getElementById("o_za_texto");
        return mencionEnCurso(this.props.texto, el ? el.selectionStart ?? this.props.texto.length : this.props.texto.length);
    }

    get opcionesMencion() {
        const m = this.mencionActual;
        return m ? this.state.datos.equipo.filter((u) => coincideConNombre(u.nombre, m.filtro)).slice(0, 8) : [];
    }

    /** Quiénes siguen mencionadas de verdad (si se borró el «@Nombre», ya no se le avisa). */
    get mencionadas() {
        return this.state.datos.equipo.filter((u) => this.caja.menciones.includes(u.id) && this.props.texto.includes(`@${u.nombre}`));
    }

    elegirMencion(u) {
        const m = this.mencionActual;
        if (!m) {
            return;
        }
        const el = document.getElementById("o_za_texto");
        const cursor = el ? el.selectionStart ?? this.props.texto.length : this.props.texto.length;
        const insertado = `@${u.nombre} `;
        const nuevo = `${this.props.texto.slice(0, m.desde)}${insertado}${this.props.texto.slice(cursor).replace(/^\s/, "")}`;
        if (!this.caja.menciones.includes(u.id)) {
            this.caja.menciones.push(u.id);
        }
        this.props.ponerTexto(nuevo, { cerrar: false });
        const fin = m.desde + insertado.length;
        Promise.resolve().then(() => el?.setSelectionRange(fin, fin));
    }

    /** El teclado de la caja (lo llama el detalle): flechas, Enter/Tab y Esc en las listas de «/» y «@». */
    alTeclear(ev) {
        const personas = this.opcionesMencion;
        const rapidas = this.opcionesRapidas;
        const lista = personas.length ? personas : rapidas;
        if (!lista.length) {
            if (ev.key === "Escape" && this.hayRapidas) {
                this.state.rapidasAbiertas = false;
                return true;
            }
            return false;
        }
        if (ev.key === "ArrowDown" || ev.key === "ArrowUp") {
            ev.preventDefault();
            const n = lista.length;
            this.state.opcion = (this.state.opcion + (ev.key === "ArrowDown" ? 1 : n - 1)) % n;
            return true;
        }
        if ((ev.key === "Enter" || ev.key === "Tab") && !ev.shiftKey && !ev.ctrlKey && !ev.metaKey) {
            ev.preventDefault();
            const elegida = lista[Math.min(this.state.opcion, lista.length - 1)];
            if (personas.length) {
                this.elegirMencion(elegida);
            } else {
                this.elegirRapida(elegida);
            }
            return true;
        }
        if (ev.key === "Escape") {
            ev.preventDefault();
            this.state.rapidasAbiertas = false;
            if (rapidas.length && atajoEnCurso(this.props.texto) !== null) {
                this.props.ponerTexto("", { cerrar: false });
            }
            return true;
        }
        return false;
    }

    // --- Archivos propios ---------------------------------------------------------------------------------

    elegirArchivos() {
        this.cambiarModo("respuesta");
        this.archivo.el?.click();
    }

    alElegirArchivos(ev) {
        const archivos = [...ev.target.files];
        ev.target.value = "";
        this.agregarArchivos(archivos);
    }

    /** Pegar una captura en la caja la adjunta (lo llama el detalle). */
    alPegar(ev) {
        const archivos = [...(ev.clipboardData?.files || [])];
        if (archivos.length && !this.esNota) {
            ev.preventDefault();
            this.agregarArchivos(archivos);
            return true;
        }
        return false;
    }

    motivoDeRechazo(archivo) {
        const limites = this.state.datos.limites;
        if (this.caja.adjuntos.length >= limites.adjuntos) {
            return `Máximo ${limites.adjuntos} archivos por mensaje.`;
        }
        if (archivo.size > limites.bytes) {
            return `«${archivo.name}» pesa demasiado (máximo ${Math.round(limites.bytes / 1024 / 1024)} MB).`;
        }
        if (!archivo.size) {
            return `«${archivo.name}» está vacío.`;
        }
        if (!TIPOS_QUE_SE_SUBEN.test(archivo.name)) {
            return `«${archivo.name}» no se puede enviar. Adjunta una foto, un PDF, un Word, un Excel o un texto.`;
        }
        return null;
    }

    async agregarArchivos(archivos) {
        if (!this.props.puedeEscribir) {
            return;
        }
        this.cambiarModo("respuesta");
        for (const archivo of archivos) {
            const motivo = this.motivoDeRechazo(archivo);
            if (motivo) {
                this.notification.add(motivo, { type: "warning" });
                continue;
            }
            this.caja.adjuntos.push({
                clave: `za${++this.contador}`, nombre: archivo.name, tamano: archivo.size, mime: archivo.type, estado: "subiendo",
                local: /^image\//.test(archivo.type) ? URL.createObjectURL(archivo) : null, id: null, error: null,
            });
            const ficha = this.caja.adjuntos[this.caja.adjuntos.length - 1];
            try {
                const datos = await enBase64(archivo);
                const r = await this.orm.call(MODELO, "za_subir_adjunto", [this.props.casoId, archivo.name, datos, archivo.type || null]);
                ficha.id = r.adjunto.id;
                ficha.mime = r.adjunto.mime || ficha.mime;
                ficha.estado = "listo";
            } catch (error) {
                ficha.estado = "error";
                ficha.error = mensajeDeError(error);
                this.notification.add(ficha.error, { type: "danger" });
            }
        }
    }

    quitarAdjunto(a) {
        const i = this.caja.adjuntos.findIndex((x) => x.clave === a.clave);
        if (i < 0) {
            return;
        }
        const [quitado] = this.caja.adjuntos.splice(i, 1);
        if (quitado.local) {
            URL.revokeObjectURL(quitado.local);
        }
        if (quitado.id) {
            this.orm.silent.call(MODELO, "za_descartar_adjunto", [quitado.id]).catch(() => {
                /* un archivo sin enviar se limpia solo a los 2 días */
            });
        }
    }

    quitarCita() {
        this.caja.cita = null;
    }

    resumenDeCita(m) {
        return resumenDeCita(m);
    }

    iconoDeArchivo(mime, nombre) {
        return iconoDeArchivo(mime, nombre);
    }

    tamano(bytes) {
        return tamano(bytes);
    }

    // --- La cotización en PDF: abre el selector (elegir cuál, cambiar el texto o armar una nueva) ------------------

    abrirCotizacion() {
        this.state.rapidasAbiertas = false;
        this.props.abrirHerramienta("cotizacion");
    }
}

/**
 * «📄 Cotización PDF»: el selector de las cotizaciones abiertas del cliente (como el de Conversaciones). Se elige cuál
 * (número, estado, total con ITBMS y de quién es), se cambia el texto si hace falta y «Mandar» la manda en PDF por el
 * camino de la Zona (``za_enviar_cotizacion`` con ``orden_id`` y ``texto``: todos los frenos). «+ Armar una nueva» abre
 * «Cerrar venta» con una cotización en blanco: la que ya tiene el cliente no se toca.
 */
export class ZaPanelCotizacion extends Component {
    static template = "dcasa_zona_ataque.PanelCotizacion";
    static props = {
        casoId: Number,
        puedeEscribir: Boolean,
        cotizaciones: Array,
        elegida: { type: [Number, { value: null }], optional: true },
        puedeArmar: { type: Boolean, optional: true },
        cerrar: Function,
        alEnviar: Function,
        armar: Function,
    };

    setup() {
        this.orm = useService("orm");
        const inicial = this.props.cotizaciones.find((c) => c.id === this.props.elegida) || this.props.cotizaciones[0] || null;
        this.state = useState({ elegida: inicial?.id || null, texto: inicial?.texto || "", editado: false, ocupado: false, error: "" });
        onWillUpdateProps((siguientes) => {
            // Las cotizaciones llegaron después (o se pidió otra desde «Ver más»): se elige sin perder lo escrito.
            const pedida = siguientes.elegida && siguientes.elegida !== this.props.elegida
                ? siguientes.cotizaciones.find((c) => c.id === siguientes.elegida) : null;
            const primera = !this.state.elegida ? siguientes.cotizaciones[0] : null;
            const nueva = pedida || primera;
            if (nueva) {
                this.state.elegida = nueva.id;
                if (!this.state.editado) {
                    this.state.texto = nueva.texto;
                }
            }
        });
    }

    get elegida() {
        return this.props.cotizaciones.find((c) => c.id === this.state.elegida) || null;
    }

    elegir(c) {
        this.state.elegida = c.id;
        this.state.error = "";
        if (!this.state.editado) {
            this.state.texto = c.texto;
        }
    }

    alEscribir(ev) {
        this.state.texto = ev.target.value;
        this.state.editado = this.state.texto.trim() !== (this.elegida?.texto || "");
    }

    async mandar() {
        const s = this.state;
        const c = this.elegida;
        if (s.ocupado || !c || !this.props.puedeEscribir) {
            return;
        }
        if (!(c.total > 0)) {
            s.error = "La cotización " + c.numero + " no tiene nada que cobrar: agrégale productos en «Cerrar venta».";
            return;
        }
        s.ocupado = true;
        s.error = "";
        try {
            // El texto solo viaja si se cambió: así el servidor arma el de siempre (con el saludo si es el primer mensaje).
            const kwargs = { orden_id: c.id };
            if (s.editado && s.texto.trim()) {
                kwargs.texto = s.texto.trim();
            }
            const r = await this.orm.call(MODELO, "za_enviar_cotizacion", [this.props.casoId], kwargs);
            this.props.alEnviar(r, "Cotización " + (r.orden?.numero || c.numero) + " mandada en PDF.");
        } catch (error) {
            s.error = mensajeDeError(error);
        } finally {
            s.ocupado = false;
        }
    }

    armarNueva() {
        this.props.armar({ nueva: true });
    }

    cambiar(c) {
        this.props.armar({ ordenId: c.id });
    }
}

/**
 * «Foto del catálogo»: buscar un producto y mandar su foto con su pie (nombre, precio + ITBMS, medidas y enlace), sin
 * abrir «Cerrar venta». Sale por ``za_enviar_foto_catalogo`` (con todos los frenos de la Zona).
 */
export class ZaPanelFoto extends Component {
    static template = "dcasa_zona_ataque.PanelFoto";
    static props = { casoId: Number, puedeEscribir: Boolean, cerrar: Function, alEnviar: Function };

    setup() {
        this.orm = useService("orm");
        this.buscador = useRef("buscador");
        this.state = useState({ q: "", buscando: false, productos: [], error: "", ocupado: null });
        this.reloj = null;
        this.vuelta = 0;
        onMounted(() => this.buscador.el?.focus());
        onWillUnmount(() => clearTimeout(this.reloj));
    }

    alEscribir(ev) {
        this.state.q = ev.target.value;
        clearTimeout(this.reloj);
        this.reloj = setTimeout(() => this.buscar(), ESPERA_DE_BUSQUEDA);
    }

    async buscar() {
        const q = this.state.q.trim();
        const vuelta = ++this.vuelta;
        if (q.length < 2) {
            this.state.productos = [];
            return;
        }
        this.state.buscando = true;
        try {
            const r = await this.orm.silent.call(MODELO, "za_buscar_productos", [q, 8]);
            if (vuelta === this.vuelta) {
                this.state.productos = r.productos.filter((p) => p.publicado && p.foto);
                this.state.error = r.productos.length && !this.state.productos.length ? "Ninguno de esos tiene foto publicada." : "";
            }
        } catch (error) {
            if (vuelta === this.vuelta) {
                this.state.error = mensajeDeError(error);
            }
        } finally {
            if (vuelta === this.vuelta) {
                this.state.buscando = false;
            }
        }
    }

    async mandar(p) {
        if (this.state.ocupado || !this.props.puedeEscribir) {
            return;
        }
        this.state.ocupado = p.id;
        this.state.error = "";
        try {
            const r = await this.orm.call(MODELO, "za_enviar_foto_catalogo", [this.props.casoId, p.id]);
            this.props.alEnviar(r, `Foto de ${p.nombre} mandada.`);
        } catch (error) {
            this.state.error = mensajeDeError(error);
        } finally {
            this.state.ocupado = null;
        }
    }
}

/**
 * «🚚 Envío»: la calculadora de envíos al lado del chat. Se busca el lugar como lo dice el cliente; el precio, el ITBMS y
 * el texto los da el servidor (el motor de ``dcasa_envios``). «Mandar el precio al cliente» sale por
 * ``za_enviar_envio``; «Agregar a la cotización» hace lo mismo que el envío de «Cerrar venta».
 *
 * Arriba, la UBICACIÓN EXACTA del cliente (2026-12-19, ``envio_ubicacion.py``): la zona sola no basta para mandarlo a
 * domicilio. Con su punto, «Calcular con su ubicación» (el mismo lugar de la tabla y el mismo motor que usa Juan) y
 * «Agregar a la cotización» (suma ese envío y pone esa dirección de entrega). Sin su punto, «Pedir ubicación al
 * cliente» (el enlace del mapa de Juan, por el camino de la Zona) o pegar el enlace de Google Maps que mandó. Mientras
 * el enlace espera, el panel mira cada 15 segundos si ya lo marcó.
 */
export class ZaPanelEnvio extends Component {
    static template = "dcasa_zona_ataque.PanelEnvio";
    static props = { casoId: Number, puedeEscribir: Boolean, cerrar: Function, alEnviar: Function, alCambiar: Function };

    setup() {
        this.orm = useService("orm");
        this.buscador = useRef("buscador");
        this.state = useState({
            q: "", buscando: false, resultado: null, elegido: null, precio: null, cargando: false, ocupado: "", error: "", exito: "",
            // La ubicación exacta: lo que dice el servidor (``za_envio_ubicacion``), si el precio es con ella y lo pegado.
            ubic: null, conUbicacion: false, pegar: false, pegado: "",
        });
        this.reloj = null;
        this.vuelta = 0;
        this.vigia = null;
        onMounted(() => {
            this.cargarUbicacion();
            // Mientras el enlace del mapa espera al cliente, se mira cada 15 s si ya marcó su casa.
            this.vigia = setInterval(() => {
                if (this.state.ubic?.estado === "pedida" && !this.state.ocupado) {
                    this.cargarUbicacion();
                }
            }, 15000);
        });
        onWillUnmount(() => {
            clearTimeout(this.reloj);
            clearInterval(this.vigia);
        });
    }

    get lugares() {
        return this.state.resultado?.resultados || [];
    }

    get tarifa() {
        return this.state.resultado?.tarifa || null;
    }

    get ubic() {
        return this.state.ubic;
    }

    /** Lo que le falta a la cotización para decir cómo se entrega (si está encendida la regla). */
    get faltaEntrega() {
        return this.state.ubic?.entrega?.mensaje || "";
    }

    async cargarUbicacion() {
        try {
            const antes = this.state.ubic?.estado;
            this.state.ubic = await this.orm.silent.call(MODELO, "za_envio_ubicacion", [this.props.casoId]);
            if (antes === "pedida" && this.state.ubic.estado === "recibida") {
                this.state.exito = "📍 Ubicación recibida: ya puedes calcular el envío con su ubicación.";
            }
        } catch {
            /* sin esto la calculadora sigue sirviendo con el lugar escrito */
        }
    }

    alEscribir(ev) {
        this.state.q = ev.target.value;
        clearTimeout(this.reloj);
        this.reloj = setTimeout(() => this.buscar(), ESPERA_DE_BUSQUEDA);
    }

    async buscar(q = this.state.q.trim()) {
        const vuelta = ++this.vuelta;
        if (!q) {
            this.state.resultado = null;
            return;
        }
        this.state.buscando = true;
        try {
            const r = await this.orm.silent.call(MODELO, "za_envio_buscar", [q], { limite: 8 });
            if (vuelta === this.vuelta) {
                this.state.resultado = r;
                this.state.error = "";
            }
        } catch (error) {
            if (vuelta === this.vuelta) {
                this.state.error = mensajeDeError(error);
            }
        } finally {
            if (vuelta === this.vuelta) {
                this.state.buscando = false;
            }
        }
    }

    usarSugerencia(nombre) {
        this.state.q = nombre;
        this.buscar(nombre);
    }

    async elegir(lugar) {
        const s = this.state;
        s.elegido = lugar.id;
        s.conUbicacion = false;
        s.precio = null;
        s.error = "";
        s.exito = "";
        s.cargando = true;
        try {
            s.precio = await this.orm.call(MODELO, "za_envio_precio", [this.props.casoId, lugar.id]);
        } catch (error) {
            s.error = mensajeDeError(error);
        } finally {
            s.cargando = false;
        }
    }

    /** «Calcular con su ubicación»: el precio al lugar de la tabla de SU punto (como lo cotiza Juan). */
    async calcularConUbicacion() {
        const s = this.state;
        if (s.ocupado) {
            return;
        }
        s.error = "";
        s.exito = "";
        s.ocupado = "calcular";
        try {
            const r = await this.orm.call(MODELO, "za_envio_con_ubicacion", [this.props.casoId]);
            s.ubic = r.ubicacion;
            s.precio = r;
            s.elegido = r.lugar_id;
            s.conUbicacion = true;
        } catch (error) {
            s.error = mensajeDeError(error);
        } finally {
            s.ocupado = "";
        }
    }

    /** «Pedir ubicación al cliente»: el enlace del mapa de Juan sale por el camino de la Zona (con sus frenos). */
    async pedirUbicacion() {
        const s = this.state;
        if (s.ocupado || !this.props.puedeEscribir) {
            return;
        }
        s.ocupado = "pedir";
        s.error = "";
        s.exito = "";
        try {
            const r = await this.orm.call(MODELO, "za_pedir_ubicacion", [this.props.casoId]);
            s.ubic = r.ubicacion || s.ubic;
            if (r.ya_estaba) {
                s.exito = "Ya se lo mandaste hace un momento: espera a que marque su casa.";
            } else {
                s.exito = "Le mandaste el enlace del mapa. Cuando marque su casa, sale aquí «📍 Ubicación recibida».";
                this.props.alEnviar(r, "Enlace del mapa mandado: esperando su ubicación.");
            }
        } catch (error) {
            s.error = mensajeDeError(error);
        } finally {
            s.ocupado = "";
        }
    }

    alternarPegar() {
        this.state.pegar = !this.state.pegar;
        this.state.error = "";
    }

    alEscribirPegado(ev) {
        this.state.pegado = ev.target.value;
    }

    /** Guarda el enlace de Google Maps (o Waze) o las coordenadas que el cliente mandó por otro lado. */
    async guardarPegado() {
        const s = this.state;
        const texto = s.pegado.trim();
        if (s.ocupado) {
            return;
        }
        if (!texto) {
            s.error = "Pega el enlace de Google Maps (o de Waze) o las coordenadas que mandó el cliente.";
            return;
        }
        s.ocupado = "pegar";
        s.error = "";
        s.exito = "";
        try {
            const r = await this.orm.call(MODELO, "za_poner_ubicacion", [this.props.casoId, texto]);
            s.ubic = r.ubicacion;
            s.pegado = "";
            s.pegar = false;
            s.exito = "📍 Ubicación guardada" + (r.ubicacion.zona ? ": " + r.ubicacion.zona : "") + ".";
        } catch (error) {
            s.error = mensajeDeError(error);
        } finally {
            s.ocupado = "";
        }
    }

    volver() {
        this.state.elegido = null;
        this.state.precio = null;
        this.state.conUbicacion = false;
        this.state.exito = "";
        this.state.error = "";
    }

    async mandarPrecio() {
        const s = this.state;
        if (s.ocupado || !s.precio?.con_precio || !this.props.puedeEscribir) {
            return;
        }
        s.ocupado = "mandar";
        s.error = "";
        try {
            const r = await this.orm.call(MODELO, "za_enviar_envio", [this.props.casoId, s.precio.lugar_id]);
            s.exito = "Le mandaste el precio del envío.";
            this.props.alEnviar(r, `Precio del envío a ${s.precio.lugar} mandado (${s.precio.total_con_itbms_texto}).`);
        } catch (error) {
            s.error = mensajeDeError(error);
        } finally {
            s.ocupado = "";
        }
    }

    async agregarALaCotizacion() {
        const s = this.state;
        if (s.ocupado || !s.precio?.con_precio) {
            return;
        }
        s.ocupado = "agregar";
        s.error = "";
        try {
            const r = s.conUbicacion
                ? await this.orm.call(MODELO, "za_envio_agregar_con_ubicacion", [this.props.casoId])
                : await this.orm.call(MODELO, "za_envio_a_la_cotizacion", [this.props.casoId, s.precio.lugar_id]);
            const e = r.envio || {};
            if (e.agregado) {
                s.exito = `Envío sumado a la cotización ${r.numero}. Total: ${r.total_texto}.`;
                if (r.entrega?.mensaje) {
                    s.error = r.entrega.mensaje;
                }
            } else {
                s.error = e.frase || e.frase_para_el_cliente || "No se pudo sumar el envío.";
            }
            await this.cargarUbicacion();
            await this.props.alCambiar();
        } catch (error) {
            s.error = mensajeDeError(error);
        } finally {
            s.ocupado = "";
        }
    }
}
