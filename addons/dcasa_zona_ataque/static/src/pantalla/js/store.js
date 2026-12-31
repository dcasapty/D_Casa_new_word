/**
 * El estado compartido de la pantalla de la Zona de Ataque: la cola, los filtros, el botón rojo, las cifras del día, el
 * cliente abierto y el reloj que la mantiene al día. Es una clase simple (sin OWL): la pantalla la envuelve con
 * ``useState`` y la pasa a sus hijos por el entorno (``env.za``).
 *
 * TODO lo que cambia algo se decide en el servidor (``dcasa.za.caso.za_*``, ver ``models/caso_api.py``): aquí solo se
 * llama, se muestra lo que contestó y se guarda en pantalla. Los errores del servidor vienen en español y se muestran
 * tal cual; nunca se borra lo que la persona escribió por un error.
 *
 * Los filtros funcionan como en Conversaciones (pedido del dueño, 2026-12-19): cada uno se prende y se apaga con un toque,
 * los prendidos se combinan y sin ninguno se ven TODOS los clientes. La pantalla abre SIN ninguno (aprobado el
 * 2026-12-22; antes abría en «Míos»). No se guardan por navegador (antes el último filtro quedaba
 * puesto para quien usara después la misma computadora). Con «Míos» prendido, la lista avisa si hay clientes de otros
 * esperando respuesta: nunca dice «todo al día» mientras alguien espera.
 *
 * El reloj: cada 20 segundos (solo con la pestaña a la vista) se refresca la cola; si alguien contestó, avisa (una
 * notificación, un sonido corto si la persona lo dejó encendido y el número en el título de la pestaña). Cada minuto
 * (solo con la pestaña a la vista) da su latido para contar las horas conectada.
 */
import { mensajeDeError } from "@dcasa_conversaciones/js/utilidades";
import { borradores, preferencia } from "./almacenamiento";
import { CLAVES_DE_FILTRO, FILTROS_AL_ABRIR } from "./formato";
import { funcionesVisibles } from "./funciones";
import { sonarAviso } from "./sonido";

export const MODELO = "dcasa.za.caso";
/** Cuántos clientes trae cada tanda de la cola (y cuántos suma «Ver más»). */
export const PAGINA = 40;
/** Lo máximo que el servidor da en una sola llamada. */
export const MAXIMO_DE_COLA = 200;
/**
 * Cada cuánto se pone al día la cola y cada cuánto se da el latido (ms). El servidor cuenta el tiempo entre dos latidos
 * seguidos solo si pasan menos de 120 s: uno por minuto. Es un objeto (y no dos números) para que las pruebas del
 * navegador lo acorten sin esperar un minuto de verdad.
 */
export const RITMO = { cola: 20_000, latido: 60_000, lote: 60_000 };
/** Al volver a ver la pestaña, se pone al día salvo que se haya hecho hace menos de esto. */
const AL_VOLVER_SIN_PASAR_DE = 8_000;

/** ¿El servidor dijo «no tienes permiso» (la persona no es de la Zona ni de Gerencia)? */
export function esAccesoNegado(error) {
    return String(error?.data?.name || "").endsWith("AccessError");
}

export class ZaStore {
    /** La pantalla abierta ahora (la deja ``ZaPantalla``): para las pruebas del navegador y para depurar desde la consola. */
    static actual = null;

    constructor({ orm, notification }) {
        this.orm = orm;
        this.notification = notification;
        // La cola
        this.cargando = true;
        this.cargandoCola = false;
        this.cargandoMas = false;
        this.error = null;
        this.errorCola = null;
        this.errorMas = null;
        this.sinPermiso = false;
        this.sinConexion = false;
        this.casos = [];
        this.total = 0;
        this.hayMas = false;
        // Los filtros prendidos (claves de ``za_cola``, en el orden de ``FILTROS``); vacío = todos los clientes.
        this.filtros = [...FILTROS_AL_ABRIR];
        // El buscador de la cola (nombre o últimos números del celular): vacío = la cola de siempre.
        this.busqueda = "";
        this.conteos = {};
        // La etiqueta de venta (models/etapa_venta.py): la que se filtra (vacío = todas), cuántos hay de cada una y el
        // menú (las once, con lo que pide cada una, y los motivos de «Perdió interés»).
        this.etapaVenta = "";
        this.conteosEtapa = {};
        this.etapasVenta = { opciones: [], motivos: [], ayuda: "" };
        // Las cifras del encabezado (rediseño de Hillary): ventanas que cierran hoy y lo cotizado hoy.
        this.encabezado = {};
        this.usuario = null;
        // El botón rojo y lo que el servidor trae (``za_estado``)
        this.estado = {
            pausada: false, pausada_por: "", pausada_en: null, pausada_motivo: "", whatsapp_bloqueado: false,
            primeros_hoy: 0, primeros_por_dia: null, puede_pausar: false, puede_reanudar: false,
            qr_disponible: true, qr_por_que_no: "", funciones: [], programar_sugerido: null, horario_texto: "",
        };
        this.pausando = false;
        // La lista de hoy que armó Sofía (el aviso de arriba); ``null`` si no hay o la función no está
        this.lote = null;
        this.ultimoLote = 0;
        // La puesta en marcha (solo Gerencia y administración): lo que trae ``za_puesta_en_marcha`` para el aviso de arriba
        this.puesta = null;
        this.puestaOculta = false;
        // El día de la persona
        this.esfuerzo = { mensajes: 0, horas: 0 };
        // Qué se ve
        this.seleccionadoId = null;
        // El caso cuya ficha debe abrirse con «Descartar» ya desplegado (el botón de la tarjeta de la lista).
        this.descartarAlAbrir = null;
        // «🚚 Envío» pedido desde «Cerrar venta» (falta la ubicación exacta): ``{casoId, vez}``; el detalle lo abre.
        this.herramientaPedida = null;
        // El «atrás» del teléfono: cuántas cosas tiene abiertas el cliente encima del chat (la ficha, una ventana, las
        // fotos) y el pedido de cerrar la de más arriba (lo atiende ``ZaDetalle``).
        this.capasDelCliente = 0;
        // ¿Tiene el cliente abierto su panel de la derecha? y ¿la lista está reducida a una tira de iniciales?
        this.ladoAbierto = false;
        this.listaCompacta = false;
        this.cerrarCapaPedida = 0;
        this.pestana = "clientes";
        this.panel = null;
        this.tick = 0;
        this.nuevos = {};
        this.sonido = preferencia.leer("sonido", true) !== false;
        this.interaccion = false;
        // Internos
        this.version = 0;
        this.refrescando = false;
        this.ultimaCarga = 0;
        this.latidoRechazado = false;
        this.reloj = null;
        this.relojLatido = null;
        this.alCambiarVisibilidad = null;
    }

    // ------------------------------------------------------------------
    // Lo que se deduce
    // ------------------------------------------------------------------

    /** Las funciones enchufadas que se pueden mostrar (con su componente y con su método en el servidor). */
    get funciones() {
        return funcionesVisibles(this.estado.funciones);
    }

    funcionesEn(lugar) {
        return this.funciones.filter((f) => f.lugar === lugar);
    }

    /** Cuántos esperan respuesta en TODA la Zona (sin búsqueda ni filtros): la cifra roja de arriba y los avisos. */
    get respondieron() {
        return this.encabezado.esperan ?? this.conteos.respondieron ?? 0;
    }

    get hayFiltros() {
        return this.filtros.length > 0 || !!this.etapaVenta;
    }

    tieneFiltro(clave) {
        return this.filtros.includes(clave);
    }

    get esGerencia() {
        return !!this.usuario?.es_gerencia;
    }

    get pausada() {
        return !!this.estado.pausada;
    }

    /**
     * El aviso sobre la lista de hoy, o ``null`` si no hay. Desde el rediseño del 2026-12-14 es una etiqueta chica a la
     * derecha de la barra (``corto``: «Lote: 12 (por aprobar)», «Lote: 12 (pendiente de tope)» si todavía no hay tope por
     * hora, o «Lote: faltan 3»); ``titulo`` y ``detalle`` son la frase entera (el lector de pantalla y el globo de ayuda).
     */
    get bannerLote() {
        const conteos = this.lote?.conteos;
        if (!conteos || !this.funciones.some((f) => f.id === "lote")) {
            return null;
        }
        if (this.lote.estado === "borrador" && conteos.borrador > 0) {
            const n = conteos.borrador;
            const sinTope = !this.lote.limite_por_hora;
            return {
                titulo: "Sofía armó el lote de hoy: " + n + (n === 1 ? " cliente" : " clientes"),
                detalle: sinTope ? "Falta poner el tope por hora en Ajustes para poder aprobarlo." : "Míralo y apruébalo para que salga.",
                corto: "Lote: " + n + (sinTope ? " (pendiente de tope)" : " (por aprobar)"),
                aviso: true,
            };
        }
        if (this.lote.estado === "aprobado" && conteos.pendiente > 0) {
            const n = conteos.pendiente;
            return {
                titulo: "Del lote de hoy " + (n === 1 ? "falta 1 cliente" : "faltan " + n + " clientes") + " por enviar",
                detalle: "Ábrelo para seguir.",
                corto: "Lote: " + (n === 1 ? "falta 1" : "faltan " + n),
                aviso: false,
            };
        }
        return null;
    }

    /** El aviso discreto de la puesta en marcha: solo Gerencia y administración, solo si hay algo en «falta». */
    get avisoPuesta() {
        return this.puesta && this.puesta.faltan > 0 && !this.puestaOculta ? this.puesta : null;
    }

    get seleccionado() {
        return this.casos.find((c) => c.id === this.seleccionadoId) || null;
    }

    // ------------------------------------------------------------------
    // Arranque y reloj
    // ------------------------------------------------------------------

    async iniciar() {
        // El filtro que se guardaba por navegador (hasta el 2026-12-19) se borra; se abre siempre sin filtros.
        preferencia.guardar("filtro", null);
        this.filtros = [...FILTROS_AL_ABRIR];
        this.cargando = true;
        // Los filtros ya se pueden tocar mientras abre: si alguien pidió otra lista, esta primera (sin filtros) no la pisa.
        const version = this.version;
        try {
            const [estado, cola] = await Promise.all([
                this.orm.call(MODELO, "za_estado", []),
                this.orm.call(MODELO, "za_cola", [], this.pedidoDeCola({ limite: PAGINA })),
            ]);
            this.estado = { ...this.estado, ...estado };
            if (version === this.version) {
                this.aplicarCola(cola);
            }
            this.error = null;
            this.ultimaCarga = Date.now();
        } catch (error) {
            this.sinPermiso = esAccesoNegado(error);
            this.error = mensajeDeError(error);
        } finally {
            this.cargando = false;
        }
        if (!this.error) {
            this.cargarEsfuerzo();
            this.latido();
            this.cargarLote();
            this.cargarPuesta();
        }
    }

    /** Una sola vez al abrir y sin estorbar: si algo falla, simplemente no hay aviso (la pantalla sigue). */
    async cargarPuesta() {
        if (!this.esGerencia || !(this.estado.funciones || []).includes("za_puesta_en_marcha")) {
            this.puesta = null;
            return;
        }
        try {
            this.puesta = await this.orm.silent.call(MODELO, "za_puesta_en_marcha", []);
        } catch {
            this.puesta = null;
        }
    }

    iniciarReloj() {
        this.detenerReloj();
        // (se arma aquí y no en el constructor: así «this» es el estado reactivo y lo que cambie vuelve a pintar)
        this.alCambiarVisibilidad = () => {
            if (document.visibilityState === "visible" && Date.now() - this.ultimaCarga > AL_VOLVER_SIN_PASAR_DE) {
                this.refrescar();
            }
        };
        this.reloj = setInterval(() => {
            if (document.visibilityState === "visible") {
                this.refrescar();
            }
        }, RITMO.cola);
        this.relojLatido = setInterval(() => {
            if (document.visibilityState === "visible") {
                this.latido();
            }
        }, RITMO.latido);
        document.addEventListener("visibilitychange", this.alCambiarVisibilidad);
    }

    detenerReloj() {
        clearInterval(this.reloj);
        clearInterval(this.relojLatido);
        this.reloj = this.relojLatido = null;
        if (this.alCambiarVisibilidad) {
            document.removeEventListener("visibilitychange", this.alCambiarVisibilidad);
            this.alCambiarVisibilidad = null;
        }
    }

    // ------------------------------------------------------------------
    // La cola
    // ------------------------------------------------------------------

    /** Pone una respuesta de ``za_cola``. Con ``sondeo`` compara con lo anterior para avisar de quien contestó. */
    aplicarCola(datos, sondeo = false) {
        const antes = sondeo
            ? { espera: new Set(this.casos.filter((c) => c.espera_respuesta).map((c) => c.id)), conteo: this.respondieron }
            : null;
        this.casos = datos.casos;
        this.total = datos.total;
        this.hayMas = datos.hay_mas;
        this.conteos = datos.conteos || {};
        this.conteosEtapa = datos.conteos_etapa || {};
        if (datos.etapas_venta) {
            this.etapasVenta = datos.etapas_venta;
        }
        this.encabezado = datos.encabezado || this.encabezado || {};
        this.usuario = datos.usuario;
        this.estado = { ...this.estado, ...datos.estado };
        this.ultimaCarga = Date.now();
        if (antes) {
            this.detectarRespuestas(antes);
        }
    }

    /** Quien acaba de contestar sube al tope (el servidor ya los ordena así) y se avisa una vez. */
    detectarRespuestas(antes) {
        const nuevos = this.casos.filter((c) => c.espera_respuesta && !antes.espera.has(c.id)
            && c.id !== this.seleccionadoId);
        // Si quien contestó es el cliente que se está viendo, no hace falta avisar: ya lo ve en el chat.
        const delAbierto = this.casos.filter((c) => c.espera_respuesta && !antes.espera.has(c.id)
            && c.id === this.seleccionadoId).length;
        const subio = this.respondieron - antes.conteo - delAbierto > 0;
        if (nuevos.length) {
            const marcados = { ...this.nuevos };
            for (const caso of nuevos) {
                marcados[caso.id] = true;
            }
            this.nuevos = marcados;
        }
        if (nuevos.length || subio) {
            const texto = nuevos.length === 1 ? nuevos[0].cliente.nombre + " contestó."
                : nuevos.length > 1 ? nuevos.length + " clientes contestaron." : "Un cliente contestó.";
            this.notification.add(texto, { type: "info", title: "Te contestaron" });
            if (this.sonido && this.interaccion) {
                sonarAviso();
            }
        }
    }

    async cargarCola() {
        const version = ++this.version;
        this.cargandoCola = true;
        this.errorCola = null;
        try {
            const datos = await this.orm.call(MODELO, "za_cola", [], this.pedidoDeCola({ limite: PAGINA }));
            if (version === this.version) {
                this.aplicarCola(datos);
                this.sinConexion = false;
            }
        } catch (error) {
            if (version === this.version) {
                this.errorCola = mensajeDeError(error);
            }
        } finally {
            if (version === this.version) {
                this.cargandoCola = false;
            }
        }
    }

    /** Lo que se le pide a ``za_cola``: los filtros prendidos, la página y, si hay, lo que se buscó. */
    pedidoDeCola(pagina) {
        const pedido = { filtros: [...this.filtros], ...pagina };
        if (this.etapaVenta) {
            pedido.etapa_venta = this.etapaVenta;
        }
        if (this.busqueda.trim()) {
            pedido.texto = this.busqueda.trim();
        }
        return pedido;
    }

    /** El buscador: guarda el texto y vuelve a pedir la cola (o la de siempre, si se borró). */
    async buscar(texto) {
        this.pestana = "clientes";
        const nuevo = (texto || "").trim();
        if (nuevo === this.busqueda.trim()) {
            return;
        }
        this.busqueda = nuevo;
        await this.cargarCola();
    }

    /** Prende o apaga un filtro (tocar el que está prendido lo apaga, como en Conversaciones) y trae la cola otra vez. */
    async alternarFiltro(clave) {
        if (!CLAVES_DE_FILTRO.includes(clave)) {
            return;
        }
        this.pestana = "clientes";
        const prendidos = new Set(this.filtros);
        if (prendidos.has(clave)) {
            prendidos.delete(clave);
        } else {
            prendidos.add(clave);
        }
        this.filtros = CLAVES_DE_FILTRO.filter((c) => prendidos.has(c));
        await this.cargarCola();
    }

    /** Filtra por una etiqueta de venta (tocar la que está prendida la apaga) y trae la cola otra vez. */
    async elegirEtapaVenta(clave) {
        this.pestana = "clientes";
        this.etapaVenta = this.etapaVenta === clave ? "" : clave;
        await this.cargarCola();
    }

    /** «Quitar filtros»: todos los clientes otra vez. */
    async quitarFiltros() {
        this.pestana = "clientes";
        if (!this.filtros.length && !this.etapaVenta && !this.errorCola) {
            return;
        }
        this.filtros = [];
        this.etapaVenta = "";
        await this.cargarCola();
    }

    async verMas() {
        if (this.cargandoMas || !this.hayMas) {
            return;
        }
        const version = this.version;
        this.cargandoMas = true;
        this.errorMas = null;
        try {
            const datos = await this.orm.call(MODELO, "za_cola", [], this.pedidoDeCola({
                limite: PAGINA, offset: this.casos.length,
            }));
            if (version === this.version) {
                const vistos = new Set(this.casos.map((c) => c.id));
                this.casos = [...this.casos, ...datos.casos.filter((c) => !vistos.has(c.id))];
                this.hayMas = datos.hay_mas;
                this.total = datos.total;
                this.conteos = datos.conteos || this.conteos;
            }
        } catch (error) {
            this.errorMas = mensajeDeError(error);
        } finally {
            this.cargandoMas = false;
        }
    }

    /** Se pone al día sin molestar: mismos filtros, mismos clientes que ya se veían (sin pasar de lo que da el servidor). */
    async refrescar() {
        if (this.refrescando || this.cargandoCola || this.cargando || this.error) {
            return;
        }
        this.refrescando = true;
        const version = this.version;
        try {
            const limite = Math.min(MAXIMO_DE_COLA, Math.max(PAGINA, this.casos.length));
            const datos = await this.orm.silent.call(MODELO, "za_cola", [], this.pedidoDeCola({ limite, offset: 0 }));
            if (version === this.version) {
                this.aplicarCola(datos, true);
                this.sinConexion = false;
                this.tick++;
                if (Date.now() - this.ultimoLote >= RITMO.lote) {
                    this.cargarLote();
                }
            }
        } catch {
            // Sin red o con el servidor ocupado: se queda lo que había y se dice, sin tirar la pantalla.
            this.sinConexion = true;
        } finally {
            this.refrescando = false;
        }
    }

    /** Cambia una fila de la cola por la que devolvió el servidor (``za_tarjeta``, ``za_tomar``, ``za_enviar``…). */
    actualizarFila(fila) {
        if (!fila?.id) {
            return;
        }
        this.casos = this.casos.map((c) => (c.id === fila.id ? { ...c, ...fila } : c));
    }

    /** La persona abrió a este cliente: sus mensajes quedan leídos para ella (la lista le quita la negrita y el número). */
    async marcarLeido(id) {
        this.casos = this.casos.map((c) => (c.id === id && c.sin_leer ? { ...c, sin_leer: 0 } : c));
        try {
            await this.orm.silent.call(MODELO, "za_marcar_leido", [id]);
        } catch {
            /* si no se pudo anotar, la lista lo vuelve a poner en negrita en la próxima vuelta: no estorba */
        }
    }

    quitarCaso(id) {
        this.casos = this.casos.filter((c) => c.id !== id);
        this.total = Math.max(0, this.total - 1);
        if (this.seleccionadoId === id) {
            this.seleccionadoId = null;
        }
        if (this.descartarAlAbrir === id) {
            this.descartarAlAbrir = null;
        }
        this.refrescar();
    }

    // ------------------------------------------------------------------
    // Qué se ve
    // ------------------------------------------------------------------

    /** Abre la ficha de un cliente; con ``descartar`` la abre con los motivos de «Descartar» ya a la vista. */
    abrir(id, { descartar = false } = {}) {
        this.seleccionadoId = id;
        this.descartarAlAbrir = descartar ? id : null;
        this.panel = null;
        this.pestana = "clientes";
        if (this.nuevos[id]) {
            const resto = { ...this.nuevos };
            delete resto[id];
            this.nuevos = resto;
        }
    }

    cerrarDetalle() {
        this.seleccionadoId = null;
    }

    irA(pestana) {
        this.pestana = pestana;
        this.panel = null;
    }

    abrirPanel(id) {
        this.panel = id;
    }

    cerrarPanel() {
        this.panel = null;
    }

    /** La lista de hoy (``za_lote_actual``) para el aviso de arriba; sin la función o sin red, no pasa nada. */
    async cargarLote() {
        this.ultimoLote = Date.now();
        if (!this.funciones.some((f) => f.id === "lote")) {
            this.lote = null;
            return;
        }
        try {
            const datos = await this.orm.silent.call(MODELO, "za_lote_actual", []);
            this.lote = datos.lote || null;
        } catch {
            /* el aviso no es esencial: se queda lo que había */
        }
    }

    // ------------------------------------------------------------------
    // El botón rojo
    // ------------------------------------------------------------------

    async pausar() {
        if (this.pausando) {
            return;
        }
        this.pausando = true;
        try {
            this.estado = { ...this.estado, ...(await this.orm.call(MODELO, "za_pausar", [])) };
            this.notification.add("La Zona quedó en pausa: nada se envía hasta que Gerencia la reanude.",
                { type: "warning", title: "Pausada" });
        } catch (error) {
            this.notification.add(mensajeDeError(error), { type: "danger", title: "No se pudo pausar" });
        } finally {
            this.pausando = false;
        }
    }

    async reanudar() {
        if (this.pausando) {
            return;
        }
        this.pausando = true;
        try {
            this.estado = { ...this.estado, ...(await this.orm.call(MODELO, "za_reanudar", [])) };
            if (this.estado.whatsapp_bloqueado) {
                // Se reanuda con el botón de siempre, pero se dice claro que el número sigue bloqueado.
                this.notification.add("La Zona se reanudó, pero WhatsApp sigue bloqueando el número: nada sale hasta que el puente se reconecte (CRM › Conexiones).",
                    { type: "warning", title: "WhatsApp sigue bloqueado", sticky: true });
            } else {
                this.notification.add("La Zona volvió a trabajar.", { type: "success", title: "Reanudada" });
            }
        } catch (error) {
            this.notification.add(mensajeDeError(error), { type: "danger", title: "No se pudo reanudar" });
        } finally {
            this.pausando = false;
        }
    }

    // ------------------------------------------------------------------
    // El día de la persona
    // ------------------------------------------------------------------

    /** Un latido: así el servidor cuenta las horas conectada. Un agente (o quien no es de la Zona) no da latidos. */
    async latido() {
        if (this.latidoRechazado || !(this.usuario?.es_persona || this.usuario?.es_gerencia)) {
            return;
        }
        try {
            const datos = await this.orm.silent.call(MODELO, "za_latido", []);
            this.esfuerzo = { mensajes: datos.mensajes_hoy, horas: datos.horas_conectada_hoy };
        } catch (error) {
            if (esAccesoNegado(error)) {
                this.latidoRechazado = true;
            }
        }
    }

    /** Los mensajes de hoy y las horas conectada de quien mira (el renglón de hoy de ``za_esfuerzo``). */
    async cargarEsfuerzo() {
        try {
            const filas = await this.orm.silent.call(MODELO, "za_esfuerzo", [], { dias: 1 });
            const mia = filas.find((f) => f.usuario.id === this.usuario?.id);
            this.esfuerzo = { mensajes: mia?.mensajes || 0, horas: mia?.horas_conectada || 0 };
        } catch {
            /* las cifras no son esenciales: la pantalla sigue sin ellas */
        }
        this.cargarPrimeros();
    }

    /** «Primeros mensajes hoy» (y su tope): el número lo cuenta el servidor; aquí solo se lee, después de cada envío. */
    async cargarPrimeros() {
        try {
            const estado = await this.orm.silent.call(MODELO, "za_estado", []);
            this.estado = { ...this.estado, primeros_hoy: estado.primeros_hoy || 0, primeros_por_dia: estado.primeros_por_dia || null };
        } catch {
            /* el contador no es esencial: se queda el número que había */
        }
    }

    // ------------------------------------------------------------------
    // Sonido y mensajes a medio escribir
    // ------------------------------------------------------------------

    alternarSonido() {
        this.sonido = !this.sonido;
        preferencia.guardar("sonido", this.sonido);
        if (this.sonido && this.interaccion) {
            sonarAviso();
        }
    }

    leerBorrador(casoId) {
        return borradores.leer(this.usuario?.id || 0, casoId);
    }

    guardarBorrador(casoId, texto) {
        if (texto) {
            borradores.guardar(this.usuario?.id || 0, casoId, texto);
        } else {
            borradores.borrar(this.usuario?.id || 0, casoId);
        }
    }
}
