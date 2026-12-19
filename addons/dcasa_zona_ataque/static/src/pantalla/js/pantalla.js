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
import { ZaAvisoDeBloqueo, ZaAvisoDePausa, ZaEncabezado } from "./encabezado";
import { usarVentanasMovibles } from "./movible";
import { ZaAvisoPuesta } from "./puesta_en_marcha";
import { estiloDelAncho, usarAnchoDeLaCola, ZaSeparador } from "./separador";
import { ZaStore } from "./store";

/** El ancho (en px de la ventana) desde el cual la cola y el cliente abierto caben lado a lado. */
export const ANCHO_DE_DOS_COLUMNAS = 1100;
const CONSULTA_ESTRECHA = "(max-width: " + (ANCHO_DE_DOS_COLUMNAS - 0.02) + "px)";

/** El «(3) » que se le pone al título de la pestaña. */
const SIN_NUMERO = /^\(\d+\)\s*/;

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
 * La barra de funciones, en una fila: pestañas y botones de lo que ya existe en el servidor. Las funciones con
 * ``mas: true`` («Ráfaga», «Lote de hoy») van dentro de «Más ▾». Sin ninguna función, no se ve.
 */
export class ZaBarra extends Component {
    static template = "dcasa_zona_ataque.Barra";
    static components = { ZaChipLote };
    static props = ["*"];

    setup() {
        this.za = useState(this.env.za);
        this.state = useState({ mas: false });
    }

    get pestanas() {
        return this.za.funcionesEn("pestana");
    }

    /** Los atajos que se ven en la fila. */
    get botones() {
        return this.za.funcionesEn("barra").filter((f) => !f.mas);
    }

    /** Los que van dentro de «Más ▾». */
    get enMas() {
        return this.za.funcionesEn("barra").filter((f) => f.mas);
    }

    /** «Más» queda marcado mientras está abierta una función de las suyas. */
    get masActivo() {
        return this.enMas.some((f) => f.id === this.za.panel);
    }

    get hay() {
        return this.pestanas.length + this.za.funcionesEn("barra").length > 0;
    }

    abrirBoton(funcion) {
        this.state.mas = false;
        this.za.abrirPanel(this.za.panel === funcion.id ? null : funcion.id);
    }

    alternarMas() {
        this.state.mas = !this.state.mas;
    }

    cerrarMas() {
        this.state.mas = false;
    }

    /** Escape cierra el menú. */
    alTeclear(ev) {
        if (ev.key === "Escape" && this.state.mas) {
            ev.stopPropagation();
            this.state.mas = false;
        }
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
    }

    get items() {
        const za = this.za;
        const lista = {
            id: "clientes", etiqueta: "Lista", icono: "fa-users", nav: 0,
            activo: za.pestana === "clientes" && !za.panel,
            alTocar: () => {
                za.cerrarPanel();
                za.irA("clientes");
            },
        };
        const otras = za.funciones
            .filter((f) => f.lugar === "barra" || f.lugar === "pestana")
            .map((f) => ({
                id: f.id, etiqueta: f.corta || f.etiqueta, icono: f.icono, nav: f.nav ?? 5 + (f.orden || 0) / 100,
                activo: f.lugar === "pestana" ? za.pestana === f.id && !za.panel : za.panel === f.id,
                alTocar: () => {
                    if (f.lugar === "pestana") {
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
        ZaEncabezado, ZaAvisoDePausa, ZaAvisoDeBloqueo, ZaAvisoPuesta, ZaBarra, ZaChipLote, ZaCola, ZaDetalle, ZaNavInferior,
        ZaPanelDeFuncion, ZaPestana, ZaSeparador,
    };
    static props = ["*"];

    setup() {
        const almacen = new ZaStore({ orm: useService("orm"), notification: useService("notification") });
        useSubEnv({ za: almacen });
        this.za = useState(almacen);
        this.estado = useState({ estrecha: esEstrecha() });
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
            document.addEventListener("pointerdown", this.alTocar, { passive: true });
            document.addEventListener("keydown", this.alTocar, { passive: true });
            try {
                this.consulta = window.matchMedia(CONSULTA_ESTRECHA);
                this.consulta.addEventListener("change", this.alCambiarElTamano);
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
            document.title = document.title.replace(SIN_NUMERO, "");
        });
        // El número de quien contestó, en el título de la pestaña: «(3) Zona de Ataque».
        useEffect(
            (cuantos) => {
                const base = document.title.replace(SIN_NUMERO, "");
                document.title = cuantos ? "(" + cuantos + ") " + base : base;
            },
            () => [this.za.respondieron]
        );
        // El «atrás» del teléfono cierra el cliente abierto (en vez de sacar a la persona de la pantalla).
        usarAtrasDelTelefono(
            () => (this.estado.estrecha && this.za.seleccionadoId ? 1 : 0),
            () => this.cerrarDetalle()
        );
    }

    get hayDetalle() {
        return !!this.za.seleccionadoId;
    }

    /** El ancho que la persona eligió para la lista (en el celular no aplica: una cosa a la vez). */
    get estiloDelCuerpo() {
        return this.estado.estrecha ? "" : estiloDelAncho(this.anchoCola.ancho);
    }

    get clases() {
        return [
            this.hayDetalle ? "o_con_detalle" : "",
            this.estado.estrecha ? "o_estrecha" : "o_ancha",
            this.za.pausada ? "o_pausada" : "",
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
