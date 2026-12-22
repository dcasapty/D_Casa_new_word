/**
 * «Zona de Ataque» (CRM › Zona de Ataque): la pantalla de trabajo de quien sigue a los clientes y cierra ventas, en la
 * computadora y en el celular. Acción de cliente OWL (ver ``static/src/README_pantalla.md`` para la arquitectura y para
 * enchufar funciones nuevas).
 *
 *  - Arriba: la marca, las cifras de hoy y el botón rojo. Debajo, una sola fila fina con las funciones (solo las que el
 *    servidor ya tiene; «Ráfaga» y «Lote de hoy» dentro de «Más ▾») y la etiqueta chica del lote, y el cuerpo: la cola a
 *    la izquierda y el cliente abierto a la derecha (en el celular, una cosa a la vez). Rediseño de Hillary, 2026-12-14.
 *  - Se mantiene al día sola (cola cada 20 s con la pestaña a la vista) y avisa cuando un cliente contesta: sube al tope,
 *    suena (si la persona lo dejó encendido y ya tocó la pantalla) y el número queda en el título de la pestaña.
 */
import { Component, onMounted, onWillUnmount, useEffect, useEnv, useRef, useState, useSubEnv } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { usarAtrasDelTelefono } from "@dcasa_conversaciones/js/atras";
import { ZaCola } from "./cola";
import { ZaDetalle } from "./detalle";
import { ZaAvisoDeBloqueo, ZaAvisoDePausa } from "./encabezado";
import { haySonido } from "./sonido";
import { usarVentanasMovibles } from "./movible";
import { ZaAvisoPuesta } from "./puesta_en_marcha";
import { estiloDelAncho, usarAnchoDeLaCola, ZaSeparador } from "./separador";
import { ZaStore } from "./store";

/** El ancho (en px de la ventana) desde el cual la cola y el cliente abierto van lado a lado: el mismo corte de
 * Conversaciones (768). Antes era 1100 y una laptop de 1366 px con zoom 125 % (1093 px) caía en «modo celular». */
export const ANCHO_DE_DOS_COLUMNAS = 768;
const CONSULTA_ESTRECHA = "(max-width: " + (ANCHO_DE_DOS_COLUMNAS - 0.02) + "px)";

/** El «(3) » que se le pone al título de la pestaña. */
const SIN_NUMERO = /^\(\d+\)\s*/;

/** Con menos de esto, la lista entera y el chat no caben cómodos: con un cliente abierto la lista se reduce a una tira
 * de iniciales (como en Conversaciones); con el panel de la derecha abierto pasa lo mismo hasta ``ANCHO_PARA_TODO``. */
export const ANCHO_COMODO = 1100;
export const ANCHO_PARA_TODO = 1500;

function anchoDeLaVentana() {
    return window.innerWidth || document.documentElement.clientWidth || 0;
}

function esEstrecha() {
    try {
        return !!window.matchMedia?.(CONSULTA_ESTRECHA)?.matches;
    } catch {
        return false;
    }
}

/** La etiqueta chica del lote de hoy («⚠ Lote: 12 (por aprobar)»): un toque abre la función «Lote de hoy». */
export class ZaChipLote extends Component {
    static template = "dcasa_zona_ataque.ChipLote";
    static props = [];

    setup() {
        this.za = useState(useEnv().za);
    }

    get banner() {
        return this.za.bannerLote || { titulo: "", detalle: "", corto: "", aviso: false };
    }

    abrir() {
        this.za.abrirPanel("lote");
    }
}

/**
 * La barra de funciones, una fila fina arriba de la lista: las pestañas, los atajos de lo que ya existe en el servidor
 * («Lote de hoy») y el sonido del aviso. «Nuevo cliente», «Ráfaga» y «Pausar la Zona» ya no están (2026-12-20).
 */
export class ZaBarra extends Component {
    static template = "dcasa_zona_ataque.Barra";
    static components = { ZaChipLote };
    static props = ["*"];

    setup() {
        this.za = useState(this.env.za);
        this.haySonido = haySonido();
    }

    /** Las que abren otra página (``accion``) no son una pestaña de la Zona: solo salen en la barra del celular. */
    get pestanas() {
        return this.za.funcionesEn("pestana").filter((f) => !f.accion);
    }

    get botones() {
        return this.za.funcionesEn("barra");
    }

    /** Sin ninguna función del servidor no hay fila (una sola pestaña «Clientes» no dice nada). */
    get hay() {
        return this.pestanas.length + this.botones.length > 0;
    }

    abrirBoton(funcion) {
        this.za.abrirPanel(this.za.panel === funcion.id ? null : funcion.id);
    }
}

/** Donde se dibuja la función de la barra que está abierta (un panel; en el celular, a pantalla completa). */
export class ZaPanelDeFuncion extends Component {
    static template = "dcasa_zona_ataque.PanelDeFuncion";
    static props = ["*"];

    setup() {
        this.za = useState(this.env.za);
    }

    get funcion() {
        return this.za.funciones.find((f) => f.id === this.za.panel) || null;
    }

    cerrar() {
        this.za.cerrarPanel();
    }

    alCambiarLaCola() {
        return this.za.cargarCola();
    }

    /** Escape cierra el panel (como en cualquier ventana). */
    alTeclear(ev) {
        if (ev.key === "Escape") {
            ev.stopPropagation();
            this.cerrar();
        }
    }
}

/**
 * La barra inferior del celular: Lista y, de las funciones que hay, Ráfaga, Nuevo, Lote y Resultados. Lo que no existe en
 * el servidor no se ofrece. Sustituye a la barra de arriba (que en el celular se esconde).
 */
export class ZaNavInferior extends Component {
    static template = "dcasa_zona_ataque.NavInferior";
    static props = [];

    setup() {
        this.za = useState(useEnv().za);
        this.action = useService("action");
    }

    get items() {
        const za = this.za;
        const lista = {
            id: "clientes", etiqueta: "Clientes", icono: "fa-users", nav: 0,
            activo: za.pestana === "clientes" && !za.panel,
            alTocar: () => {
                za.cerrarPanel();
                za.irA("clientes");
            },
        };
        const otras = za.funciones
            .filter((f) => (f.lugar === "barra" || f.lugar === "pestana") && f.nav !== false)
            .map((f) => ({
                id: f.id, etiqueta: f.corta || f.etiqueta, icono: f.icono, nav: f.nav ?? 5 + (f.orden || 0) / 100,
                activo: f.lugar === "pestana" ? za.pestana === f.id && !za.panel : za.panel === f.id,
                alTocar: () => {
                    if (f.accion) {
                        this.action.doAction(f.accion);   // p. ej. «Mis pedidos», que es una página propia
                    } else if (f.lugar === "pestana") {
                        za.irA(f.id);
                    } else {
                        za.abrirPanel(za.panel === f.id ? null : f.id);
                    }
                },
            }));
        return [lista, ...otras].sort((a, b) => a.nav - b.nav);
    }
}

/** La pestaña elegida (p. ej. «Resultados»): su componente ocupa el cuerpo. */
export class ZaPestana extends Component {
    static template = "dcasa_zona_ataque.Pestana";
    static props = ["*"];

    setup() {
        this.za = useState(this.env.za);
    }

    get funcion() {
        return this.za.funciones.find((f) => f.id === this.za.pestana && f.lugar === "pestana") || null;
    }

    volver() {
        this.za.irA("clientes");
    }
}

export class ZaPantalla extends Component {
    static template = "dcasa_zona_ataque.Pantalla";
    static components = {
        ZaAvisoDePausa, ZaAvisoDeBloqueo, ZaAvisoPuesta, ZaBarra, ZaChipLote, ZaCola, ZaDetalle, ZaNavInferior,
        ZaPanelDeFuncion, ZaPestana, ZaSeparador,
    };
    static props = ["*"];

    setup() {
        const almacen = new ZaStore({ orm: useService("orm"), notification: useService("notification") });
        useSubEnv({ za: almacen });
        this.za = useState(almacen);
        this.estado = useState({ estrecha: esEstrecha(), ancho: anchoDeLaVentana(), listaEntera: false });
        // El borde entre la lista y el cliente se arrastra (como en Conversaciones) y las ventanas se mueven por su
        // cabecera: las dos cosas, solo en la computadora.
        this.anchoCola = usarAnchoDeLaCola();
        this.raiz = useRef("raiz");
        this.devolverVentanas = usarVentanasMovibles(this.raiz, () => !this.estado.estrecha);
        this.alTocar = () => {
            // El sonido solo se permite después de que la persona tocó la pantalla (los navegadores no dejan sonar antes).
            this.za.interaccion = true;
        };
        this.alCambiarElTamano = () => {
            this.estado.estrecha = esEstrecha();
            this.estado.ancho = anchoDeLaVentana();
            if (this.estado.estrecha) {
                this.devolverVentanas();
            }
        };
        this.consulta = null;
        let alturaDeLaCola = 0;
        this.guardarAltura = () => {
            const lista = document.querySelector(".o_za_col_cola");
            alturaDeLaCola = lista ? lista.scrollTop : 0;
        };
        this.restaurarAltura = () => {
            const lista = document.querySelector(".o_za_col_cola");
            if (lista) {
                lista.scrollTop = alturaDeLaCola;
            }
        };
        onMounted(() => {
            ZaStore.actual = this.za;   // el estado reactivo (así lo que se cambie desde fuera también vuelve a pintar)
            this.za.iniciar();
            this.za.iniciarReloj();
            // «Mis pedidos» (y quien quiera) abre la Zona ya con un cliente: ``params.caso_id`` de la acción.
            const casoPedido = Number(this.props.action?.params?.caso_id);
            if (casoPedido) {
                this.abrirCaso(casoPedido);
            }
            document.addEventListener("pointerdown", this.alTocar, { passive: true });
            document.addEventListener("keydown", this.alTocar, { passive: true });
            try {
                this.consulta = window.matchMedia(CONSULTA_ESTRECHA);
                this.consulta.addEventListener("change", this.alCambiarElTamano);
                window.addEventListener("resize", this.alCambiarElTamano);
            } catch {
                /* sin matchMedia la pantalla se acomoda al abrirse */
            }
        });
        onWillUnmount(() => {
            if (ZaStore.actual === this.za) {
                ZaStore.actual = null;
            }
            this.za.detenerReloj();
            document.removeEventListener("pointerdown", this.alTocar);
            document.removeEventListener("keydown", this.alTocar);
            this.consulta?.removeEventListener("change", this.alCambiarElTamano);
            window.removeEventListener("resize", this.alCambiarElTamano);
            document.title = document.title.replace(SIN_NUMERO, "");
        });
        useEffect((compacta) => {
            this.za.listaCompacta = compacta;
        }, () => [this.listaCompacta]);
        // El número de quien contestó, en el título de la pestaña: «(3) Zona de Ataque».
        useEffect(
            (cuantos) => {
                const base = document.title.replace(SIN_NUMERO, "");
                document.title = cuantos ? "(" + cuantos + ") " + base : base;
            },
            () => [this.za.respondieron]
        );
        // El «atrás» del teléfono cierra el cliente abierto (en vez de sacar a la persona de la pantalla).
        // «Atrás» cierra SOLO lo de más arriba (fotos → ventana o panel → chat), como en Conversaciones.
        usarAtrasDelTelefono(
            () => (this.estado.estrecha && this.za.seleccionadoId ? 1 + (this.za.capasDelCliente || 0) : 0),
            () => {
                if (this.za.capasDelCliente > 0) {
                    this.za.cerrarCapaPedida = (this.za.cerrarCapaPedida || 0) + 1;
                } else {
                    this.cerrarDetalle();
                }
            }
        );
    }

    get hayDetalle() {
        return !!this.za.seleccionadoId;
    }

    /**
     * ¿La lista va reducida a una tira de iniciales? Solo en la computadora, con un cliente abierto y sin ancho para todo:
     * así el chat (y el panel de la derecha, si está abierto) tienen su sitio y la lista sigue a un clic. «»» la abre
     * entera hasta que se cierre el cliente.
     */
    get listaCompacta() {
        const e = this.estado;
        if (e.estrecha || !this.hayDetalle || e.listaEntera || this.za.pestana !== "clientes") {
            return false;
        }
        return e.ancho < ANCHO_COMODO || (this.za.ladoAbierto && e.ancho < ANCHO_PARA_TODO);
    }

    alternarLista() {
        this.estado.listaEntera = !this.estado.listaEntera;
    }

    /** El ancho que la persona eligió para la lista (en el celular no aplica: una cosa a la vez). */
    get estiloDelCuerpo() {
        return this.estado.estrecha || this.listaCompacta ? "" : estiloDelAncho(this.anchoCola.ancho);
    }

    get clases() {
        return [
            this.hayDetalle ? "o_con_detalle" : "",
            this.estado.estrecha ? "o_estrecha" : "o_ancha",
            this.za.pausada ? "o_pausada" : "",
            this.listaCompacta ? "o_lista_compacta" : "",
        ].filter(Boolean).join(" ");
    }

    /** En el celular la lista se esconde mientras se ve un cliente: se guarda dónde iba para volver al mismo lugar. */
    abrirCaso(id) {
        this.guardarAltura();
        this.za.abrir(id);
    }

    /** «Descartar» desde la tarjeta: abre la ficha del cliente con los motivos a la vista. */
    descartarCaso(id) {
        this.guardarAltura();
        this.za.abrir(id, { descartar: true });
    }

    cerrarDetalle() {
        const id = this.za.seleccionadoId;
        this.estado.listaEntera = false;
        this.za.cerrarDetalle();
        // Después de que la lista vuelva a pintarse, al mismo lugar donde iba y con el foco en el cliente que se cerró.
        requestAnimationFrame(() => requestAnimationFrame(() => {
            this.restaurarAltura();
            if (this.estado.estrecha && id) {
                document.querySelector('.o_za_tarjeta[data-caso="' + id + '"]')?.focus({ preventScroll: true });
            }
        }));
    }
}

registry.category("actions").add("dcasa_zona_ataque.pantalla", ZaPantalla);
