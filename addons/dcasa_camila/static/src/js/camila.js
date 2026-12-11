/**
 * Camila, la asistente del mail marketing (Marketing › Camila).
 *
 * Todo se decide en el servidor (dcasa.camila): qué productos, qué precios (los de la tienda en línea), qué texto pasa la
 * revisión de marca, a quién le llega (el permiso, la baja y el tope de 15 días por cliente) y si la campaña puede
 * salir. Aquí se arma el correo a todo el ancho (decisión de la dueña, etapa 2: la vista previa no roba espacio; se abre
 * con «Previsualizar»), se cambian productos en un diálogo con buscador y filtros, se escribe con la IA y se elige el
 * público con chips que dicen el número en vivo.
 *
 * El correo libre y «tus puntos» (pedido de la dueña, 2026-12-03): la misma pantalla, pero en vez de productos lleva una
 * imagen, un título, el texto que escribe la persona y un botón. El texto es sencillo (el servidor lo revisa y lo vuelve
 * HTML seguro); los datos de cada persona ({nombre}, {puntos}…) se ponen tocando un chip. La IA no escribe nada ahí.
 */
import { Component, onMounted, onWillUnmount, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { Dialog } from "@web/core/dialog/dialog";
import { mensajeDeError } from "@dcasa_conversaciones/js/utilidades";

const MODELO = "dcasa.camila";
const PAUSA_BUSQUEDA = 250;
// La imagen de un correo libre se achica en el navegador antes de subirla (el servidor la convierte igual a JPEG de
// 1,200 px): así una foto del celular de varios megas no viaja entera.
const ANCHO_AL_SUBIR = 1600;
const MAX_IMAGEN_BYTES = 8 * 1024 * 1024;

/** La copia editable de la campaña (lo que la persona cambia antes de guardar). */
export function borradorEditable(campana) {
    if (!campana) {
        return null;
    }
    return {
        asunto: campana.asunto,
        entrada: campana.entrada,
        idea: campana.idea || "",
        lineas: campana.lineas.map((l) => ({ ...l })),
        // El correo libre: lo que la persona escribe (la imagen se sube aparte, al elegirla).
        libre: campana.libre
            ? {
                preencabezado: campana.libre.preencabezado,
                titulo: campana.libre.titulo,
                texto: campana.libre.texto,
                imagen_alt: campana.libre.imagen_alt,
                nombre_si_falta: campana.libre.nombre_si_falta,
                boton: { ...campana.libre.boton },
            }
            : null,
    };
}

/** Lo que se manda al servidor al guardar: el texto, la idea y los productos en orden (el precio lo pone Odoo). */
export function cambiosParaGuardar(borrador) {
    if (borrador.libre) {
        return cambiosDeUnCorreoLibre(borrador);
    }
    return {
        asunto: borrador.asunto,
        entrada: borrador.entrada,
        idea: borrador.idea || "",
        lineas: borrador.lineas.map((l) => ({ producto_id: l.producto_id, texto: l.texto || "" })),
    };
}

/**
 * Lo que se manda al guardar un correo libre: sus textos y el botón. El botón con enlace solo va cuando ya tiene su
 * texto y su dirección (a medio escribir, lo demás se guarda igual y el botón queda como estaba).
 */
export function cambiosDeUnCorreoLibre(borrador) {
    const libre = borrador.libre;
    const cambios = {
        asunto: borrador.asunto || "",
        preencabezado: libre.preencabezado || "",
        titulo: libre.titulo || "",
        texto: libre.texto || "",
        imagen_alt: libre.imagen_alt || "",
        nombre_si_falta: libre.nombre_si_falta || "",
    };
    const boton = libre.boton || { tipo: "whatsapp" };
    if (boton.tipo !== "enlace") {
        cambios.boton = { tipo: boton.tipo };
    } else if ((boton.texto || "").trim() && (boton.url || "").trim()) {
        cambios.boton = { tipo: "enlace", texto: boton.texto.trim(), url: boton.url.trim() };
    }
    return cambios;
}

/** El texto con «{dato}» puesto donde estaba el cursor (o al final). */
export function textoConCampo(texto, clave, desde = null, hasta = null) {
    const actual = texto || "";
    const inicio = desde === null ? actual.length : desde;
    const fin = hasta === null ? inicio : hasta;
    return actual.slice(0, inicio) + `{${clave}}` + actual.slice(fin);
}

/** La imagen que eligió la persona, achicada en el navegador (JPEG de hasta 1,600 px), como «data:…;base64,…». */
export async function imagenParaSubir(archivo) {
    const leer = () => new Promise((resolver, rechazar) => {
        const lector = new FileReader();
        lector.onload = () => resolver(lector.result);
        lector.onerror = () => rechazar(new Error("No pude leer la imagen."));
        lector.readAsDataURL(archivo);
    });
    try {
        const mapa = await createImageBitmap(archivo, { imageOrientation: "from-image" });
        const escala = Math.min(1, ANCHO_AL_SUBIR / mapa.width);
        const lienzo = document.createElement("canvas");
        lienzo.width = Math.max(1, Math.round(mapa.width * escala));
        lienzo.height = Math.max(1, Math.round(mapa.height * escala));
        const pincel = lienzo.getContext("2d");
        pincel.fillStyle = "#FFFFFF";
        pincel.fillRect(0, 0, lienzo.width, lienzo.height);
        pincel.drawImage(mapa, 0, 0, lienzo.width, lienzo.height);
        return lienzo.toDataURL("image/jpeg", 0.9);
    } catch {
        // El navegador no la pudo achicar: va tal cual (el servidor la revisa y la convierte).
        if (archivo.size > MAX_IMAGEN_BYTES) {
            throw new Error("La imagen pesa demasiado: máximo 8 MB.");
        }
        return leer();
    }
}

/** Los chips elegidos después de tocar uno: «Todos» va solo; los demás se suman; si no queda ninguno, «Todos». */
export function chipsTrasTocar(elegidos, clave) {
    if (clave === "todos") {
        return ["todos"];
    }
    const sinTodos = elegidos.filter((c) => c !== "todos");
    const nuevos = sinTodos.includes(clave) ? sinTodos.filter((c) => c !== clave) : [...sinTodos, clave];
    return nuevos.length ? nuevos : ["todos"];
}

/** «Previsualizar»: el correo grande, como en el celular o en la computadora, con su asunto. */
export class CamilaPrevia extends Component {
    static template = "dcasa_camila.Previa";
    static components = { Dialog };
    static props = ["campana", "close"];

    setup() {
        this.state = useState({ vista: "celular", alto: 900 });
    }

    verComo(vista) {
        this.state.vista = vista;
        this.state.alto = 900;
    }

    /** El marco crece hasta el alto del correo: así se ve entero y el diálogo baja con su propio scroll. */
    ajustar(ev) {
        try {
            const documento = ev.target.contentDocument;
            const alto = documento && documento.documentElement.scrollHeight;
            if (alto) {
                this.state.alto = alto + 8;
            }
        } catch {
            // otro origen: se queda con el alto de siempre
        }
    }
}

/** «Cambiar» y «Agregar producto»: buscador, filtros y tarjetas con foto, precio y existencias. */
export class CamilaProductos extends Component {
    static template = "dcasa_camila.Productos";
    static components = { Dialog };
    static props = ["titulo", "enCampana", "sugeridos?", "onElegir", "close"];

    setup() {
        this.orm = useService("orm");
        this.state = useState({
            texto: "",
            filtros: { en_tienda: true, con_foto: true, publicado: true, categoria_id: false },
            productos: this.props.sugeridos || [],
            categorias: [],
            sugeridos: Boolean(this.props.sugeridos && this.props.sugeridos.length),
            buscando: false,
            error: "",
        });
        this.temporizador = null;
        onMounted(() => this.buscar({ conservarSugeridos: this.state.sugeridos }));
        onWillUnmount(() => clearTimeout(this.temporizador));
    }

    get soloOfrecibles() {
        const f = this.state.filtros;
        return f.en_tienda && f.con_foto && f.publicado;
    }

    alEscribir(ev) {
        this.state.texto = ev.target.value;
        this.state.sugeridos = false;
        clearTimeout(this.temporizador);
        this.temporizador = setTimeout(() => this.buscar(), PAUSA_BUSQUEDA);
    }

    cambiarFiltro(clave, valor) {
        this.state.filtros[clave] = valor;
        this.state.sugeridos = false;
        this.buscar();
    }

    alElegirCategoria(ev) {
        this.cambiarFiltro("categoria_id", parseInt(ev.target.value, 10) || false);
    }

    async buscar({ conservarSugeridos = false } = {}) {
        this.state.buscando = true;
        this.state.error = "";
        try {
            const r = await this.orm.call(MODELO, "buscar_productos", [this.state.texto, this.state.filtros]);
            this.state.categorias = r.categorias;
            if (!conservarSugeridos) {
                this.state.productos = r.productos;
            }
        } catch (error) {
            this.state.error = mensajeDeError(error);
        } finally {
            this.state.buscando = false;
        }
    }

    yaEsta(producto) {
        return this.props.enCampana.includes(producto.id);
    }

    elegir(producto) {
        if (!producto.elegible || this.yaEsta(producto)) {
            return;
        }
        this.props.onElegir(producto);
        this.props.close();
    }
}

/** «Nueva campaña»: desde una idea, lo nuevo, los más vendidos, los quietos, lo que más hay o en blanco. */
export class CamilaNueva extends Component {
    static template = "dcasa_camila.Nueva";
    static components = { Dialog };
    static props = ["temas", "onCrear", "close"];

    setup() {
        // «tipo»: con productos de la tienda (lo de siempre), un correo libre o el recordatorio de «tus puntos».
        this.state = useState({ tipo: "productos", tema: "idea", idea: "", trabajando: false });
    }

    elegirTipo(clave) {
        this.state.tipo = clave;
    }

    elegirTema(clave) {
        this.state.tema = clave;
    }

    get faltaLaIdea() {
        return this.state.tipo === "productos" && this.state.tema === "idea" && !this.state.idea.trim();
    }

    async crear() {
        if (this.faltaLaIdea) {
            return;
        }
        this.state.trabajando = true;
        const opciones = this.state.tipo === "productos"
            ? { tema: this.state.tema, idea: this.state.idea }
            : { tipo: this.state.tipo };
        const listo = await this.props.onCrear(opciones);
        this.state.trabajando = false;
        if (listo) {
            this.props.close();
        }
    }
}

export class CamilaPanel extends Component {
    static template = "dcasa_camila.Panel";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.dialog = useService("dialog");
        this.state = useState({
            cargando: true,
            ocupado: "",
            error: "",
            d: null,
            borrador: null,
            sucio: false,
            // «producto»: de qué producto es el aviso (se muestra junto a él); sin producto, arriba, en la idea.
            ia: { escribiendo: "", error: "", reintentar: null, producto: false },
            // El campo «Remitente de las campañas» (Gerencia y administradores).
            remitente: "",
            // A quién va se calcula aparte (es lo caro: lee a todos los clientes) y no hace esperar el clic.
            calculando: false,
            bloqueosDelPublico: [],
            // La IA está escribiendo el texto de un borrador recién creado (``ia_pendiente``).
            completando: false,
        });
        this.pedidoPublico = 0;
        this.iaFallo = new Set();
        this.inicial = this.props.action?.params?.campana_id || false;
        onMounted(() => this.cargar(this.inicial));
    }

    // --- Datos ---------------------------------------------------------------------------------------------------
    ponerPanel(d) {
        this.state.d = d;
        this.state.borrador = borradorEditable(d.campana);
        this.state.sucio = false;
        this.state.error = "";
        this.state.remitente = (d.remitente && d.remitente.propio) || "";
        this.state.bloqueosDelPublico = d.bloqueos_del_publico || [];
        this.pedidoPublico += 1;   // lo que venía en camino de antes ya no vale
        this.state.calculando = false;
        this.siLaIAFaltaEscribir();
    }

    /**
     * La respuesta ligera de un clic (``panel(modo='ligero')``): la campaña, su fila de las pestañas y lo que impide
     * enviarla sin contar a quién va. Cambia solo lo que cambió: la fila, la campaña y los avisos; «a quién va» se
     * queda como estaba (misma campaña) y se pide aparte si lo cambiado puede moverlo.
     */
    ponerLigero(d) {
        const anterior = this.state.d.campana;
        const igual = Boolean(d.campana && anterior && anterior.id === d.campana.id);
        this.state.d.campana = d.campana ? { ...d.campana, publico: igual ? anterior.publico : null } : null;
        this.state.borrador = borradorEditable(d.campana);
        this.state.sucio = false;
        this.state.error = "";
        if (!igual) {
            this.state.bloqueosDelPublico = [];
            this.pedidoPublico += 1;
            this.state.calculando = false;
        }
        if (d.fila) {
            this.ponerFila(d.fila);
        }
        this.state.d.bloqueos = [...d.bloqueos, ...this.state.bloqueosDelPublico];
        this.siLaIAFaltaEscribir();
    }

    /** Cambia (o agrega arriba, si es nueva) solo la pestaña de esa campaña. */
    ponerFila(fila) {
        const filas = this.state.d.abiertas;
        const i = filas.findIndex((f) => f.id === fila.id);
        if (i >= 0) {
            Object.assign(filas[i], fila);
        } else {
            filas.unshift(fila);
        }
    }

    async cargarLigero(campanaId = false) {
        const d = await this.llamar("cargar", "panel", [campanaId || false, "ligero"]);
        if (d) {
            this.ponerLigero(d);
        }
        return d;
    }

    /** ¿Lo que se guardó puede cambiar a quién le llega? (los chips, o el texto de un correo con datos de cada quien). */
    cambiosMuevenAlPublico(cambios) {
        if ("publico" in cambios) {
            return true;
        }
        const libre = this.campana && this.campana.libre;
        return Boolean(libre && (("texto" in cambios && cambios.texto !== libre.texto)
            || ("nombre_si_falta" in cambios && cambios.nombre_si_falta !== libre.nombre_si_falta)));
    }

    /**
     * A quién va la campaña (y cuántos dijeron que sí): lo caro de la pantalla, aparte del clic. Si llega otra
     * petición después, la vieja no pisa a la nueva.
     */
    async refrescarPublico(campanaId = this.campana && this.campana.id) {
        if (!campanaId) {
            return;
        }
        const pedido = ++this.pedidoPublico;
        this.state.calculando = true;
        try {
            const r = await this.orm.call(MODELO, "panel", [campanaId, "publico"]);
            if (pedido !== this.pedidoPublico || !this.campana || this.campana.id !== r.campana_id) {
                return;
            }
            this.state.d.campana.publico = r.publico;
            this.state.d.con_permiso = r.con_permiso;
            this.state.d.por_camino = r.por_camino;
            this.state.bloqueosDelPublico = r.bloqueos_del_publico;
            this.state.d.bloqueos = r.bloqueos;
        } catch (error) {
            if (pedido === this.pedidoPublico) {
                this.state.error = mensajeDeError(error);
            }
        } finally {
            if (pedido === this.pedidoPublico) {
                this.state.calculando = false;
            }
        }
    }

    /**
     * Un borrador nacido con ``ia_despues`` ya está a la vista con el texto fijo: ahora la IA escribe el suyo (y, con
     * una idea, escoge los productos) sin que nadie haya esperado el clic. Si falla, queda el texto fijo y el aviso;
     * no se vuelve a intentar sola (la persona puede usar «Escribir con IA»).
     */
    siLaIAFaltaEscribir() {
        const c = this.campana;
        if (c && c.ia_pendiente && !this.state.completando && !this.iaFallo.has(c.id)) {
            this.completarIA();
        }
    }

    async completarIA() {
        const c = this.campana;
        if (!c) {
            return;
        }
        this.state.completando = true;
        Object.assign(this.state.ia, { escribiendo: "el texto con la IA", error: "", reintentar: null, producto: false });
        const r = await this.llamar("ia-pendiente", "escribir", [c.id, "pendiente"]);
        this.state.ia.escribiendo = "";
        this.state.completando = false;
        if (!r) {
            this.iaFallo.add(c.id);
            return;
        }
        if (this.campana && this.campana.id === c.id) {
            this.ponerLigero(r.panel);
            this.notification.add("Camila escribió el texto: revísalo y cámbialo si quieres.", { type: "success" });
        }
    }

    async cargar(campanaId = false) {
        this.state.cargando = true;
        try {
            this.ponerPanel(await this.orm.call(MODELO, "panel", [campanaId || false]));
        } catch (error) {
            this.state.error = mensajeDeError(error);
        } finally {
            this.state.cargando = false;
        }
    }

    async llamar(clave, metodo, args = []) {
        this.state.ocupado = clave;
        this.state.error = "";
        try {
            return await this.orm.call(MODELO, metodo, args);
        } catch (error) {
            this.state.error = mensajeDeError(error);
            return null;
        } finally {
            this.state.ocupado = "";
        }
    }

    get campana() {
        return this.state.d && this.state.d.campana;
    }

    get editable() {
        // Mientras la IA escribe el texto de un borrador nuevo, nada se edita (no se pisan).
        return Boolean(this.campana && this.campana.editable && !this.campana.ia_pendiente);
    }

    get publico() {
        return (this.campana && this.campana.publico) || { chips: [], total: 0, fuera: [], elegidos: ["todos"] };
    }

    /** ¿Es un correo libre o «tus puntos»? (una imagen y el texto de la persona, sin productos). */
    get esLibre() {
        return Boolean(this.campana && this.campana.libre);
    }

    get libre() {
        return this.campana && this.campana.libre;
    }

    /** Si el texto que se está escribiendo saluda por el nombre (para ofrecer «si no sabemos su nombre»). */
    get usaNombre() {
        const libre = this.state.borrador && this.state.borrador.libre;
        return Boolean(libre && (libre.texto || "").includes("{nombre}"));
    }

    get puedeEnviar() {
        const d = this.state.d;
        return Boolean(d && this.campana && !d.bloqueos.length && (this.esLibre || this.campana.lineas.length)
            && this.campana.publico && this.publico.total && !this.state.ocupado && !this.state.calculando
            && !this.campana.ia_pendiente);
    }

    get textoEnviar() {
        const n = this.publico.total || 0;
        return n === 1 ? "Enviar a 1 cliente" : `Enviar a ${n} clientes`;
    }

    // --- Campañas ------------------------------------------------------------------------------------------------
    async elegirCampana(id) {
        if (this.campana && id === this.campana.id) {
            return;
        }
        if (this.state.sucio && !(await this.guardar({ aviso: false }))) {
            return;
        }
        const d = await this.cargarLigero(id);
        if (d && d.campana) {
            this.refrescarPublico(d.campana.id);
        }
    }

    nuevaCampana() {
        this.dialog.add(CamilaNueva, {
            temas: this.state.d.temas,
            onCrear: async (opciones) => {
                if (this.state.sucio && !(await this.guardar({ aviso: false }))) {
                    return false;
                }
                // Al instante: el borrador sale con el texto fijo y la IA escribe después (``ia_despues``); a quién
                // va se calcula aparte.
                const d = await this.llamar("nueva", "nueva", [{ ...opciones, ligero: true, ia_despues: !opciones.tipo }]);
                if (!d) {
                    return false;
                }
                this.ponerLigero(d);
                if (d.campana) {
                    this.refrescarPublico(d.campana.id);
                }
                this.notification.add(
                    opciones.tipo
                        ? "Quedó el borrador: escribe el texto y, si quieres, súbele una imagen. Nada sale sin que lo apruebes."
                        : "Camila armó la campaña nueva. Revísala antes de enviarla.",
                    { type: "success" }
                );
                return true;
            },
        });
    }

    async armar() {
        const d = await this.llamar("armar", "armar", [this.campana ? this.campana.id : false, true, true]);
        if (d) {
            this.ponerLigero(d);
            this.notification.add("Camila armó la campaña otra vez con lo que hay hoy en la tienda.", { type: "success" });
        }
    }

    confirmarArmar() {
        this.dialog.add(ConfirmationDialog, {
            title: "¿Volver a armar la campaña?",
            body: "Camila escoge otra vez los productos y escribe el texto de nuevo. Lo que cambiaste a mano se pierde.",
            confirmLabel: "Volver a armar",
            cancelLabel: "Cancelar",
            confirm: () => this.armar(),
            cancel: () => {},
        });
    }

    // --- Editar --------------------------------------------------------------------------------------------------
    marcarSucio() {
        this.state.sucio = true;
    }

    async guardar({ aviso = true, extra = {}, clave = "guardar" } = {}) {
        if (!this.campana || !this.state.borrador) {
            return false;
        }
        // Tocar un chip o un botón sin haber cambiado el texto manda solo eso (el texto sigue siendo de quien lo escribió).
        const soloExtra = !this.state.sucio && Object.keys(extra).length;
        const cambios = soloExtra ? extra : { ...cambiosParaGuardar(this.state.borrador), ...extra };
        const muevePublico = this.cambiosMuevenAlPublico(cambios);
        // Ligero: contesta solo con la campaña; a quién va se pide aparte, y solo si lo guardado puede moverlo.
        const d = await this.llamar(clave, "guardar", [this.campana.id, cambios, true]);
        if (!d) {
            if (muevePublico) {
                this.refrescarPublico();   // un chip tocado y rechazado: los números vuelven a ser los de verdad
            }
            return false;
        }
        this.ponerLigero(d);
        if (muevePublico) {
            this.refrescarPublico();
        }
        if (aviso) {
            this.notification.add("Guardado. La vista previa ya tiene los cambios.", { type: "success" });
        }
        return true;
    }

    async quitar(indice) {
        this.state.borrador.lineas.splice(indice, 1);
        await this.guardar({ aviso: false });
    }

    async mover(indice, paso) {
        const lineas = this.state.borrador.lineas;
        const otro = indice + paso;
        if (otro < 0 || otro >= lineas.length) {
            return;
        }
        [lineas[indice], lineas[otro]] = [lineas[otro], lineas[indice]];
        await this.guardar({ aviso: false });
    }

    abrirProductos(reemplazar = null, sugeridos = null) {
        const lineas = this.state.borrador.lineas;
        this.dialog.add(CamilaProductos, {
            titulo: reemplazar !== null ? `Cambiar «${lineas[reemplazar].nombre}» por…`
                : sugeridos ? "Productos que encajan con tu idea" : "Agregar un producto",
            enCampana: lineas.map((l) => l.producto_id),
            sugeridos,
            onElegir: (producto) => this.elegir(producto, reemplazar),
        });
    }

    async elegir(producto, reemplazar) {
        const lineas = this.state.borrador.lineas;
        const nueva = { producto_id: producto.id, nombre: producto.nombre, texto: "", precio: producto.precio };
        if (reemplazar !== null) {
            lineas.splice(reemplazar, 1, nueva);
        } else {
            lineas.push(nueva);
        }
        await this.guardar({ aviso: false });
    }

    // --- Público -------------------------------------------------------------------------------------------------
    async tocarChip(clave) {
        if (!this.editable || this.state.ocupado) {
            return;
        }
        const elegidos = chipsTrasTocar(this.publico.elegidos, clave);
        // El chip se ve elegido al instante; los números llegan enseguida (``refrescarPublico``).
        if (this.campana.publico) {
            this.campana.publico.elegidos = elegidos;
            for (const chip of this.campana.publico.chips) {
                chip.activo = elegidos.includes(chip.clave);
            }
        }
        await this.guardar({ aviso: false, extra: { publico: elegidos } });
    }

    /** Prende o apaga un botón o enlace del correo (el servidor no deja apagar los dos botones). */
    async cambiarBoton(clave, ev = null) {
        const casilla = ev && ev.target;
        const antes = Boolean(this.campana && this.campana.botones[clave]);
        if (!this.editable || this.state.ocupado) {
            if (casilla) {
                casilla.checked = antes;
            }
            return;
        }
        const botones = { [clave]: !antes };
        if (!(await this.guardar({ aviso: false, extra: { botones } })) && casilla) {
            // Lo rechazó el servidor (p. ej. quedarse sin botones): la casilla vuelve a como estaba, el motivo
            // queda a la vista y lo que la persona escribió sin guardar no se pierde (no se vuelve a cargar).
            casilla.checked = antes;
        }
    }

    // --- El correo libre -----------------------------------------------------------------------------------------
    /** «Subir una imagen»: abre el selector de archivos que está junto al botón. */
    elegirImagen(ev) {
        const archivo = ev.currentTarget.parentElement.querySelector("input.o_camila_imagen_archivo");
        if (archivo) {
            archivo.click();
        }
    }

    /** Sube la imagen que eligió la persona (y guarda de una vez lo que tenía escrito). */
    async subirImagen(ev) {
        const archivo = ev.target.files && ev.target.files[0];
        ev.target.value = "";
        if (!archivo || !this.editable || this.state.ocupado) {
            return;
        }
        if (!archivo.type.startsWith("image/")) {
            this.state.error = "Eso no es una imagen: sube un JPG o un PNG.";
            return;
        }
        this.state.ocupado = "imagen";
        let datos;
        try {
            datos = await imagenParaSubir(archivo);
        } catch (error) {
            this.state.error = error.message || "No pude leer la imagen.";
            this.state.ocupado = "";
            return;
        }
        if (await this.guardar({ aviso: false, extra: { imagen: { datos } }, clave: "imagen" })) {
            this.notification.add("La imagen quedó en el correo. Di qué se ve en ella.", { type: "success" });
        }
    }

    async quitarImagen() {
        if (!this.editable || this.state.ocupado) {
            return;
        }
        await this.guardar({ aviso: false, extra: { imagen: false } });
    }

    /** Pone «{dato}» en el texto, donde está el cursor. */
    ponerCampo(clave) {
        if (!this.editable) {
            return;
        }
        const libre = this.state.borrador.libre;
        const cuadro = document.getElementById("o_camila_texto_libre");
        const desde = cuadro ? cuadro.selectionStart : null;
        const hasta = cuadro ? cuadro.selectionEnd : null;
        libre.texto = textoConCampo(libre.texto, clave, desde, hasta);
        this.marcarSucio();
        if (cuadro) {
            const cursor = (desde === null ? libre.texto.length - clave.length - 2 : desde) + clave.length + 2;
            cuadro.focus();
            requestAnimationFrame(() => cuadro.setSelectionRange(cursor, cursor));
        }
    }

    /** El botón del correo libre: WhatsApp, un enlace a la web de D'CASA o ninguno. */
    async cambiarBotonLibre(tipo) {
        if (!this.editable || this.state.ocupado) {
            return;
        }
        this.state.borrador.libre.boton.tipo = tipo;
        this.marcarSucio();
        if (tipo !== "enlace") {
            // Con enlace falta escribir su texto y a dónde lleva: ese se guarda con «Guardar cambios».
            await this.guardar({ aviso: false });
        }
    }

    async cambiarRedesLibre(ev) {
        const casilla = ev.target;
        const antes = Boolean(this.campana.botones.redes);
        if (!this.editable || this.state.ocupado || !(await this.guardar({ aviso: false, extra: { redes: !antes } }))) {
            casilla.checked = antes;
        }
    }

    // --- La IA ---------------------------------------------------------------------------------------------------
    async escribir(que, productoId = false) {
        if (this.state.sucio && !(await this.guardar({ aviso: false }))) {
            return;
        }
        const etiquetas = { linea: "la línea del producto", asunto: "el asunto", entrada: "la entrada", todo: "todo el texto" };
        Object.assign(this.state.ia, {
            escribiendo: etiquetas[que], error: "", reintentar: null, producto: (que === "linea" && productoId) || false,
        });
        const r = await this.llamar(`ia-${que}-${productoId || ""}`, "escribir", [this.campana.id, que, productoId]);
        this.state.ia.escribiendo = "";
        if (!r) {
            return;
        }
        if (!r.ok) {
            Object.assign(this.state.ia, { error: r.mensaje, reintentar: () => this.escribir(que, productoId) });
            return;
        }
        this.ponerPanel(r.panel);
        this.notification.add("Camila escribió el texto: revísalo y cámbialo si quieres.", { type: "success" });
    }

    async sugerir() {
        if (this.state.sucio && !(await this.guardar({ aviso: false }))) {
            return;
        }
        Object.assign(this.state.ia, { escribiendo: "productos para tu idea", error: "", reintentar: null, producto: false });
        const r = await this.llamar("ia-sugerir", "sugerir_productos", [this.campana.id, this.state.borrador.idea]);
        this.state.ia.escribiendo = "";
        if (!r) {
            return;
        }
        if (!r.ok) {
            Object.assign(this.state.ia, { error: r.mensaje, reintentar: () => this.sugerir() });
            return;
        }
        this.abrirProductos(null, r.productos);
    }

    reintentarIA() {
        const reintentar = this.state.ia.reintentar;
        if (reintentar) {
            reintentar();
        }
    }

    // --- Ver, probar, enviar y descartar ------------------------------------------------------------------------
    async previsualizar() {
        if (this.state.sucio && !(await this.guardar({ aviso: false }))) {
            return;
        }
        this.dialog.add(CamilaPrevia, { campana: this.campana });
    }

    async prueba() {
        if (this.state.sucio && !(await this.guardar({ aviso: false }))) {
            return;
        }
        const r = await this.llamar("prueba", "enviar_prueba", [this.campana.id]);
        if (r) {
            this.notification.add(r.mensaje, { type: "success" });
            await this.cargarLigero(this.campana.id);
        }
    }

    /** Lo que pregunta antes de enviar: a cuántos les llega y, en un correo libre, las cifras que lleva el texto. */
    get textoConfirmarEnviar() {
        const n = this.publico.total;
        const quienes = `Le llega a ${n} ${n === 1 ? "cliente que dijo" : "clientes que dijeron"} que sí (a ninguno le llegó otra en los últimos ${this.state.d.dias} días)`;
        if (!this.esLibre) {
            return `${quienes}, con los precios de hoy. No se puede deshacer.`;
        }
        const cifras = this.libre.cifras.length
            ? ` El texto lleva estas cifras: ${this.libre.cifras.join(", ")}. Revisa que sean las de verdad.`
            : "";
        const datos = this.libre.campos_usados.length
            ? " A cada quien le llega con sus datos de ahora (su nombre, sus puntos)."
            : "";
        return `${quienes}.${datos}${cifras} No se puede deshacer.`;
    }

    confirmarEnviar() {
        this.dialog.add(ConfirmationDialog, {
            title: "¿Enviar la campaña?",
            body: this.textoConfirmarEnviar,
            confirmLabel: this.textoEnviar,
            cancelLabel: "Todavía no",
            confirm: () => this.enviar(),
            cancel: () => {},
        });
    }

    async enviar() {
        if (this.state.sucio && !(await this.guardar({ aviso: false }))) {
            return;
        }
        const r = await this.llamar("enviar", "enviar", [this.campana.id, this.campana.huella]);
        if (!r) {
            return;
        }
        if (r.panel) {
            this.ponerPanel(r.panel);
        }
        if (r.ok) {
            this.notification.add(r.mensaje, { type: "success" });
        } else if (r.cambio) {
            this.notification.add(r.mensaje, { type: "warning", sticky: true });
        } else {
            this.state.error = r.mensaje;
        }
    }

    confirmarDescartar() {
        this.dialog.add(ConfirmationDialog, {
            title: this.editable ? "¿Descartar este borrador?" : "¿Descartar esta campaña?",
            body: this.editable
                ? "Queda en el historial como descartado. Puedes armar otro cuando quieras."
                : "Se revisa en Resend que no haya salido ni vaya a salir. Queda en el historial como descartada.",
            confirmLabel: "Descartar",
            cancelLabel: "Cancelar",
            confirm: async () => {
                const id = this.campana.id;
                const r = await this.llamar("descartar", "descartar", [id, true]);
                if (!r) {
                    return;
                }
                // Solo se quita esa pestaña; la que sigue se pide ligera y su público, aparte.
                const filas = this.state.d.abiertas;
                const i = filas.findIndex((f) => f.id === id);
                if (i >= 0) {
                    filas.splice(i, 1);
                }
                const siguiente = filas[i] || filas[i - 1] || filas[0];
                const d = await this.cargarLigero(siguiente ? siguiente.id : false);
                if (d && d.campana) {
                    this.refrescarPublico(d.campana.id);
                }
            },
            cancel: () => {},
        });
    }

    async cambiarEnlacePie(encendido) {
        const d = await this.llamar("enlace-pie", "ajustar_enlace_pie", [encendido]);
        if (d) {
            this.ponerPanel(d);
            this.notification.add(encendido ? "La línea «Sí, quiero» quedó encendida." : "La línea «Sí, quiero» quedó apagada.",
                { type: "success" });
        }
    }

    // --- El remitente de las campañas ---------------------------------------------------------------------------
    /** Lo que la persona escribió en la campaña se guarda antes (al volver, la pantalla se arma de nuevo). */
    async guardarPendiente() {
        return !(this.state.sucio && this.campana && !(await this.guardar({ aviso: false })));
    }

    async guardarRemitente() {
        if (!(await this.guardarPendiente())) {
            return;
        }
        const correo = (this.state.remitente || "").trim();
        const d = await this.llamar("remitente", "ajustar_remitente", [correo, this.campana ? this.campana.id : false]);
        if (d) {
            this.ponerPanel(d);
            this.notification.add(`Listo: las campañas saldrán de ${d.remitente.correo}.`, { type: "success" });
        }
    }

    /** «Revisar ahora»: pregunta otra vez a Resend por el dominio del remitente (el servidor no martilla a Resend). */
    async revisarRemitente() {
        if (!(await this.guardarPendiente())) {
            return;
        }
        const d = await this.llamar("revisar-remitente", "revisar_remitente", [this.campana ? this.campana.id : false]);
        if (d) {
            this.ponerPanel(d);
        }
    }

    async actualizarResultados(id) {
        const d = await this.llamar(`resultados-${id}`, "actualizar_resultados", [id]);
        if (d) {
            this.ponerPanel(d);
        }
    }
}

registry.category("actions").add("dcasa_camila.panel", CamilaPanel);
