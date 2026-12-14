/**
 * «Plantilla»: la persona de la Zona le manda al cliente una plantilla aprobada del WhatsApp oficial (piloto de la API
 * oficial, docs/JUAN_CANALES.md › «Plantillas»). El botón solo aparece cuando la ficha dice ``plantilla_oficial``
 * (chat del oficial, el cliente escribió alguna vez, pasaron más de 24 horas y el piloto está encendido con al menos
 * una plantilla aprobada).
 *
 * Al abrirse pide ``za_plantillas``: la lista chica de las aprobadas (con su «Para qué sirve»), el texto de muestra con
 * la firma de quien escribe y el producto del caso (editable; «Buscar en la tienda» lo cambia por otro del catálogo) y
 * «Mandar plantilla» (``za_enviar_plantilla``: los mismos frenos que la herramienta del MCP). Si no se puede, se dice el
 * motivo del servidor tal cual. Nada sale hasta tocar «Mandar plantilla».
 */
import { Component, onMounted, useState } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";
import { mensajeDeError } from "@dcasa_conversaciones/js/utilidades";
import { MODELO } from "./store";

const RE_HUECO = /\{\{(\d+)\}\}/g;
const MAX_RESULTADOS = 5;

/** El texto con cada {{n}} cambiado por lo que lleva su variable (``variables[n - 1]``: nombre, producto o firma). */
export function armarMuestra(texto, variables, valores) {
    return (texto || "").replace(RE_HUECO, (hueco, n) => {
        const clave = variables[Number(n) - 1];
        const valor = clave ? (valores[clave] || "").trim() : "";
        return valor || "[" + (clave || hueco) + "]";
    });
}

export class ZaPlantillaOficial extends Component {
    static template = "dcasa_zona_ataque.PlantillaOficial";
    static props = { casoId: Number, alEnviar: Function, cerrar: Function };

    setup() {
        this.orm = useService("orm");
        this.state = useState({
            cargando: true, error: "", motivo: "", plantillas: [], valores: {}, productos: [],
            elegida: null, producto: "", productoId: null, enviando: false,
            buscando: false, resultados: [], errorBusqueda: "",
        });
        onMounted(() => this.cargar());
    }

    async cargar() {
        const s = this.state;
        s.cargando = true;
        s.error = "";
        try {
            const r = await this.orm.call(MODELO, "za_plantillas", [this.props.casoId]);
            s.plantillas = r.plantillas;
            s.valores = r.valores || {};
            s.productos = r.productos || [];
            s.motivo = r.motivo || "";
            s.elegida = r.plantillas.length ? r.plantillas[0].nombre : null;
            if (r.producto) {
                s.producto = r.producto.nombre;
                s.productoId = r.producto.id;
            }
        } catch (error) {
            s.error = mensajeDeError(error);
        } finally {
            s.cargando = false;
        }
    }

    get plantilla() {
        return this.state.plantillas.find((p) => p.nombre === this.state.elegida) || null;
    }

    get muestra() {
        const p = this.plantilla;
        if (!p) {
            return "";
        }
        return armarMuestra(p.texto, p.variables, { ...this.state.valores, producto: this.state.producto });
    }

    get pideProducto() {
        return !!this.plantilla && this.plantilla.variables.includes("producto");
    }

    get puedeMandar() {
        const s = this.state;
        if (!this.plantilla || s.enviando || s.cargando) {
            return false;
        }
        if (this.plantilla.exige_stock && !s.productoId) {
            return false;
        }
        return !this.pideProducto || !!s.producto.trim();
    }

    elegir(nombre) {
        this.state.elegida = nombre;
        this.state.error = "";
    }

    alEscribirProducto(ev) {
        const s = this.state;
        s.producto = ev.target.value;
        // Lo escrito a mano ya no es el producto de la tienda que estaba elegido (salvo que diga lo mismo).
        const igual = [...s.productos, ...s.resultados].find((p) => p.nombre === s.producto.trim());
        s.productoId = igual ? igual.id : null;
    }

    elegirProducto(p) {
        const s = this.state;
        s.producto = p.nombre;
        s.productoId = p.id;
        s.resultados = [];
        s.errorBusqueda = "";
    }

    async buscar() {
        const s = this.state;
        const texto = s.producto.trim();
        if (!texto || s.buscando) {
            return;
        }
        s.buscando = true;
        s.errorBusqueda = "";
        try {
            const r = await this.orm.call(MODELO, "za_buscar_productos", [texto], { limite: MAX_RESULTADOS });
            s.resultados = r.productos.map((p) => ({
                id: p.id, nombre: p.nombre, publicado: p.publicado, existencias: p.existencias,
            }));
            if (!s.resultados.length) {
                s.errorBusqueda = "No encontré productos con eso.";
            }
        } catch (error) {
            s.errorBusqueda = mensajeDeError(error);
        } finally {
            s.buscando = false;
        }
    }

    async mandar() {
        const s = this.state;
        if (!this.puedeMandar) {
            return;
        }
        s.enviando = true;
        s.error = "";
        try {
            const kwargs = { producto: s.producto.trim() };
            if (s.productoId) {
                kwargs.producto_id = s.productoId;
            }
            const r = await this.orm.call(MODELO, "za_enviar_plantilla", [this.props.casoId, this.plantilla.nombre], kwargs);
            await this.props.alEnviar(r);
        } catch (error) {
            s.error = mensajeDeError(error);
        } finally {
            s.enviando = false;
        }
    }
}
