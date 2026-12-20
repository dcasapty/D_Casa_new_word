/**
 * «En qué quedó» (decisión del dueño, 2026-12-19): la etiqueta (✅ Compró · 🚚 En entrega · 📦 Entregado · ❌ Perdido ·
 * ⏰ Volver a escribir el…), la línea de ayuda y las acciones para marcarlo a mano. Es el MISMO componente en
 * Conversaciones (la ficha) y en la Zona de Ataque (``dcasa_zona_ataque/static/src/pantalla/js/desenlace.js`` lo
 * envuelve): el mismo vocabulario en las dos pantallas.
 *
 * Quién guarda es quien lo monta: ``marcar(accion, {motivo, fecha, nota})`` devuelve una promesa (verdadero si se
 * guardó). El servidor vuelve a exigir todo: «Compró» a mano solo una persona y con nota, el motivo de una lista fija y
 * una fecha que todavía no pasó.
 *
 * ``modo``: ``todo`` (etiqueta, ayuda y acciones), ``etiqueta`` (solo la etiqueta y la ayuda) o ``acciones`` (solo las
 * acciones, para el menú «⋯»).
 */
import { Component, useState } from "@odoo/owl";

export const MOTIVOS_DE_PERDIDA = [
    { clave: "no_le_interesa", nombre: "No le interesa" },
    { clave: "compro_en_otro_lado", nombre: "Compró en otro lado" },
    { clave: "numero_equivocado", nombre: "Número equivocado" },
    { clave: "duplicado", nombre: "Duplicado" },
    { clave: "otro", nombre: "Otro" },
];

export const AYUDA_DEL_DESENLACE = "¿Ya compró? No hagas nada, se cierra solo · ¿No quiere? Toca ⋯ › Perdió interés";

/** «AAAA-MM-DD» de dentro de ``dias`` días (en la hora del navegador). */
export function diaDentroDe(dias) {
    const d = new Date();
    d.setDate(d.getDate() + dias);
    const dos = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${dos(d.getMonth() + 1)}-${dos(d.getDate())}`;
}

export class DcasaDesenlace extends Component {
    static template = "dcasa_conversaciones.Desenlace";
    static props = {
        desenlace: { type: [Object, { value: null }], optional: true },
        marcar: { type: Function, optional: true },
        puedeMarcarCompro: { type: Boolean, optional: true },
        // El caso ya está cerrado (Zona): no se marca nada más; solo se ve en qué quedó.
        cerrado: { type: Boolean, optional: true },
        // «Seguir» quita el desenlace (en Conversaciones; en la Zona solo devuelve a la cola un «Volver a escribir»).
        puedeSeguir: { type: Boolean, optional: true },
        modo: { type: String, optional: true },
        clase: { type: String, optional: true },
    };

    setup() {
        this.motivos = MOTIVOS_DE_PERDIDA;
        this.estado = useState({ abierto: null, motivo: null, fecha: diaDentroDe(3), nota: "", guardando: false });
    }

    get d() {
        return this.props.desenlace || {};
    }

    get modo() {
        return this.props.modo || "todo";
    }

    get ayuda() {
        return this.d.ayuda || AYUDA_DEL_DESENLACE;
    }

    /** Lo que acompaña a la etiqueta: la venta y quién vendió, el motivo, la nota. */
    get detalle() {
        const d = this.d;
        const partes = [];
        if (d.clave === "compro") {
            if (d.orden) {
                partes.push(d.orden);
            }
            if (d.vendio) {
                partes.push(`vendió ${d.vendio}`);
            } else if (d.vendio_por_nombre) {
                partes.push(d.vendio_por_nombre);
            }
            if (d.a_mano) {
                partes.push(d.por ? `marcado a mano por ${d.por}` : "marcado a mano");
            }
        } else if (d.clave === "perdido" && d.motivo_nombre) {
            partes.push(d.motivo_nombre);
        }
        if (d.nota) {
            partes.push(`«${d.nota}»`);
        }
        return partes.join(" · ");
    }

    get claseDeLaEtiqueta() {
        const clave = this.d.entrega || this.d.clave || "";
        return `o_dcd_etiqueta o_dcd_${clave}`;
    }

    get hayAcciones() {
        return !!this.props.marcar && !this.props.cerrado;
    }

    abrir(cual) {
        this.estado.abierto = this.estado.abierto === cual ? null : cual;
        this.estado.motivo = null;
        this.estado.nota = "";
        if (cual === "volver") {
            this.estado.fecha = diaDentroDe(3);
        }
    }

    cerrar() {
        this.estado.abierto = null;
    }

    get puedeGuardar() {
        const e = this.estado;
        if (e.guardando) {
            return false;
        }
        if (e.abierto === "perdido") {
            return !!e.motivo;
        }
        if (e.abierto === "volver") {
            return !!e.fecha;
        }
        if (e.abierto === "compro") {
            return !!e.nota.trim();
        }
        return false;
    }

    async guardar(accion = null) {
        const e = this.estado;
        const que = accion || e.abierto;
        if (!que || !this.props.marcar || e.guardando) {
            return;
        }
        e.guardando = true;
        try {
            const datos = { nota: e.nota.trim() || null };
            if (que === "perdido") {
                datos.motivo = e.motivo;
            }
            if (que === "volver") {
                datos.fecha = e.fecha;
            }
            const ok = await this.props.marcar(que, datos);
            if (ok) {
                e.abierto = null;
                e.nota = "";
                e.motivo = null;
            }
        } finally {
            e.guardando = false;
        }
    }
}
