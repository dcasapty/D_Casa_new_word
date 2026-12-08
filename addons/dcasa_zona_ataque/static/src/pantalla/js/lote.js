/**
 * «Lote de hoy»: la lista de clientes que Sofía armó para escribirles hoy (``za_lote_*``). La persona la mira cliente por
 * cliente, con el mensaje EXACTO que le saldría a cada uno y a qué hora, saca a quien no quiera y la APRUEBA ELLA SOLA
 * (el servidor no deja aprobar a nadie más). Aprobar pide una confirmación en la misma pantalla (nunca el cuadro del navegador).
 *
 * Lo que sale lo cuenta el servidor: «enviadas» (salieron al aprobar), «programadas» (quedan para la hora que dice el
 * renglón, por el límite por hora) y «saltadas» (un freno no lo dejó, con su porqué). Si el servidor dice que faltan, esta
 * pantalla lo vuelve a llamar sola hasta que no falte nada. Después se pueden ver los resultados: quién contestó, quién
 * compró y quién se dio de baja.
 */
import { Component, onMounted, useEnv, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { mensajeDeError } from "@dcasa_conversaciones/js/utilidades";
import { plural, porcentaje, sinPuntoDoble } from "./formato";
import { CATEGORIA } from "./funciones";
import { MODELO } from "./store";

const POR_PAGINA = 50;
/** Cuántas veces se vuelve a llamar a «aprobar» mientras el servidor diga que faltan (una llamada manda hasta 40). */
const MAX_VUELTAS = 30;
const SIN_ENVIAR = ["borrador", "pendiente"];

/** Cómo se llama cada estado de la lista, en palabras de la tienda. */
export const NOMBRES_DEL_LOTE = { borrador: "Por aprobar", aprobado: "Aprobada", descartado: "Descartada" };
const ICONOS_DE_LINEA = {
    borrador: "fa-hourglass-half", pendiente: "fa-hourglass-half", programada: "fa-clock-o", enviada: "fa-check",
    quitada: "fa-times", saltada: "fa-ban",
};

export class ZaLote extends Component {
    static template = "dcasa_zona_ataque.Lote";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.za = useState(useEnv().za);
        this.state = useState({
            cargando: true, error: "", lote: null, aviso: "", limite: null,
            lineas: [], total: 0, hayMas: false, cargandoVista: false, errorVista: "",
            vista: "mensajes", resultados: null, cargandoResultados: false, errorResultados: "",
            confirmando: null, trabajando: null, errorAccion: "", progreso: null, quitando: null,
        });
        onMounted(() => this.cargar());
    }

    // ------------------------------------------------------------------
    // Lo que se deduce
    // ------------------------------------------------------------------

    get lote() {
        return this.state.lote;
    }

    get nombreDelEstado() {
        return NOMBRES_DEL_LOTE[this.lote?.estado] || "";
    }

    get conteos() {
        return this.lote?.conteos || {};
    }

    get porSalir() {
        const c = this.conteos;
        return (c.borrador || 0) + (c.pendiente || 0);
    }

    get descartada() {
        return this.lote?.estado === "descartado";
    }

    get puedeQuitar() {
        return !!this.lote && !this.descartada && !this.state.trabajando;
    }

    get puedeDescartar() {
        return !!this.lote && !this.descartada && this.porSalir > 0 && !this.state.trabajando;
    }

    get puedeAprobar() {
        return !!this.lote?.puede_aprobar && !this.state.trabajando;
    }

    /** Las horas del plan con su cuenta («8:00 a. m.: 20»). */
    get plan() {
        return this.lote?.plan || { salen_ahora: 0, por_hora: [], sin_lugar: 0 };
    }

    /** ¿Ya salió o ya está programado algo de la lista? (entonces tiene sentido mirar los resultados). */
    get hayResultados() {
        const c = this.conteos;
        return (c.enviada || 0) + (c.programada || 0) > 0;
    }

    estadoDe(linea) {
        return linea.estado_nombre;
    }

    iconoDe(linea) {
        return ICONOS_DE_LINEA[linea.estado] || "fa-circle-o";
    }

    sePuedeQuitar(linea) {
        return this.puedeQuitar && SIN_ENVIAR.includes(linea.estado);
    }

    porcentaje(valor) {
        return porcentaje(valor);
    }

    sinPuntoDoble(texto) {
        return sinPuntoDoble(texto);
    }

    plural(n, uno, varios) {
        return plural(n, uno, varios);
    }

    /** Cuántos hay de cada cosa, en palabras: «3 por aprobar», «1 enviado»… (solo lo que no es cero). */
    get conteosTexto() {
        const c = this.conteos;
        return [
            c.borrador && plural(c.borrador, "por aprobar", "por aprobar"),
            c.pendiente && plural(c.pendiente, "por enviar", "por enviar"),
            c.enviada && plural(c.enviada, "enviado", "enviados"),
            c.programada && plural(c.programada, "programado", "programados"),
            c.saltada && plural(c.saltada, "saltado", "saltados"),
            c.quitada && plural(c.quitada, "quitado", "quitados"),
        ].filter(Boolean);
    }

    // ------------------------------------------------------------------
    // Cargar
    // ------------------------------------------------------------------

    async cargar() {
        const s = this.state;
        s.cargando = true;
        s.error = "";
        try {
            const datos = await this.orm.call(MODELO, "za_lote_actual", []);
            s.lote = datos.lote || null;
            s.aviso = datos.aviso || "";
            s.limite = datos.limite_por_hora;
            s.puedeArmar = !!datos.puede_armar;
            if (s.lote) {
                await this.cargarVista(0);
            } else {
                s.lineas = [];
                s.total = 0;
            }
        } catch (error) {
            s.error = mensajeDeError(error);
        } finally {
            s.cargando = false;
        }
    }

    /** El mensaje exacto de cada cliente (por tandas: «Ver más»). */
    async cargarVista(desde) {
        const s = this.state;
        if (!s.lote) {
            return;
        }
        s.cargandoVista = true;
        s.errorVista = "";
        try {
            const datos = await this.orm.call(MODELO, "za_lote_vista_previa", [s.lote.id], { limite: POR_PAGINA, offset: desde });
            s.lote = datos.lote;
            s.lineas = desde ? [...s.lineas, ...datos.lineas] : datos.lineas;
            s.total = datos.total;
            s.hayMas = datos.hay_mas;
        } catch (error) {
            s.errorVista = mensajeDeError(error);
        } finally {
            s.cargandoVista = false;
        }
    }

    verMas() {
        return this.cargarVista(this.state.lineas.length);
    }

    /** Se puso al día algo de la lista: el aviso de arriba de la pantalla también. */
    avisarALaPantalla() {
        this.za.lote = this.state.lote;
        this.za.cargarLote();
    }

    // ------------------------------------------------------------------
    // Lo que se hace
    // ------------------------------------------------------------------

    async armar() {
        const s = this.state;
        if (s.trabajando) {
            return;
        }
        s.trabajando = "armar";
        s.errorAccion = "";
        try {
            const r = await this.orm.call(MODELO, "za_lote_armar", []);
            s.aviso = r.aviso || "";
            if (r.lotes && r.lotes.length) {
                s.lote = r.lotes[0];
                await this.cargarVista(0);
                this.avisarALaPantalla();
            }
        } catch (error) {
            s.errorAccion = mensajeDeError(error);
        } finally {
            s.trabajando = null;
        }
    }

    async quitar(linea) {
        const s = this.state;
        if (s.trabajando || s.quitando) {
            return;
        }
        s.quitando = linea.id;
        s.errorAccion = "";
        try {
            const r = await this.orm.call(MODELO, "za_lote_quitar", [linea.id]);
            s.lineas = s.lineas.map((l) => (l.id === linea.id ? { ...l, ...r.linea } : l));
            s.lote = r.lote;
            this.avisarALaPantalla();
        } catch (error) {
            s.errorAccion = mensajeDeError(error);
        } finally {
            s.quitando = null;
        }
    }

    pedir(accion) {
        this.state.confirmando = this.state.confirmando === accion ? null : accion;
        this.state.errorAccion = "";
    }

    cancelar() {
        this.state.confirmando = null;
    }

    /** Aprueba la lista y manda lo que cabe ahora; lo demás queda programado. Repite mientras el servidor diga que faltan. */
    async aprobar() {
        const s = this.state;
        if (s.trabajando || !s.lote) {
            return;
        }
        s.trabajando = "aprobar";
        s.errorAccion = "";
        s.progreso = { enviadas: 0, programadas: 0, saltadas: 0, detenido: "" };
        try {
            for (let vuelta = 0; vuelta < MAX_VUELTAS; vuelta++) {
                const r = await this.orm.call(MODELO, "za_lote_aprobar", [s.lote.id]);
                s.progreso = {
                    enviadas: s.progreso.enviadas + r.enviadas,
                    programadas: s.progreso.programadas + r.programadas,
                    saltadas: s.progreso.saltadas + r.saltadas,
                    detenido: r.detenido || "",
                };
                s.lote = r.lote;
                if (!r.faltan || r.detenido || (!r.enviadas && !r.programadas && !r.saltadas)) {
                    break;
                }
            }
            s.confirmando = null;
            await this.cargarVista(0);
            this.avisarALaPantalla();
            this.za.cargarEsfuerzo();
            await this.props.alCambiarLaCola();
        } catch (error) {
            s.errorAccion = mensajeDeError(error);
            // Lo que ya salió salió: se vuelve a mirar cómo quedó la lista.
            await this.cargarVista(0);
        } finally {
            s.trabajando = null;
        }
    }

    async descartar() {
        const s = this.state;
        if (s.trabajando || !s.lote) {
            return;
        }
        s.trabajando = "descartar";
        s.errorAccion = "";
        try {
            const r = await this.orm.call(MODELO, "za_lote_descartar", [s.lote.id]);
            s.lote = r.lote;
            s.confirmando = null;
            await this.cargarVista(0);
            this.avisarALaPantalla();
        } catch (error) {
            s.errorAccion = mensajeDeError(error);
        } finally {
            s.trabajando = null;
        }
    }

    // ------------------------------------------------------------------
    // Resultados
    // ------------------------------------------------------------------

    async verVista(vista) {
        const s = this.state;
        s.vista = vista;
        if (vista === "resultados") {
            await this.cargarResultados();
        }
    }

    async cargarResultados() {
        const s = this.state;
        if (!s.lote) {
            return;
        }
        s.cargandoResultados = true;
        s.errorResultados = "";
        try {
            s.resultados = await this.orm.call(MODELO, "za_lote_resultados", [s.lote.id]);
        } catch (error) {
            s.errorResultados = mensajeDeError(error);
        } finally {
            s.cargandoResultados = false;
        }
    }

    /** Abre el chat de un cliente de la lista (cierra este panel). */
    abrirCaso(linea) {
        if (linea.caso_id) {
            this.za.abrir(linea.caso_id);
        }
    }
}

registry.category(CATEGORIA).add("lote", { Componente: ZaLote });
