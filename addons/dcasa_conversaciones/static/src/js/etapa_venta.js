/**
 * La etiqueta de venta (pedido del dueño, 2026-12-20: «la Zona como un Super CRM de ventas»): once etiquetas, las mismas
 * en Conversaciones (la ficha) y en la Zona de Ataque («⋯» de la ficha del cliente). Reglas en
 * ``models/etapa_venta_reglas.py``; el servidor vuelve a exigir todo.
 *
 * - ``DcasaEtapaChip``: la etiqueta de color de una fila (vacía si no tiene).
 * - ``DcasaEtapaVenta``: el menú para ponerla con UN toque. «Perdió interés» pide el motivo (un toque más), «Compró» y
 *   «Completado» piden una nota si el sistema no ve la compra, y «Seguimiento» queda puesta al primer toque y ofrece un
 *   día (opcional) para esconderla hasta entonces.
 *
 * Quién guarda es quien lo monta: ``poner(clave, {motivo, fecha, nota})`` devuelve una promesa (verdadero si se guardó).
 */
import { Component, useState } from "@odoo/owl";
import { diaDentroDe } from "./desenlace";

export class DcasaEtapaChip extends Component {
    static template = "dcasa_conversaciones.EtapaChip";
    static props = {
        etapa: { type: [Object, { value: null }], optional: true },
        corto: { type: Boolean, optional: true },
    };

    get e() {
        return this.props.etapa || {};
    }
}

export class DcasaEtapaVenta extends Component {
    static template = "dcasa_conversaciones.EtapaVenta";
    static components = { DcasaEtapaChip };
    static props = {
        etapa: { type: [Object, { value: null }], optional: true },
        opciones: { type: Array, optional: true },
        motivos: { type: Array, optional: true },
        poner: Function,
        // ¿El sistema ya vio la compra? (entonces «Compró» y «Completado» no piden nota).
        hayCompra: { type: Boolean, optional: true },
        // Solo la cadena de la compra (un caso de la Zona que ya compró).
        soloCadena: { type: Boolean, optional: true },
        ayuda: { type: String, optional: true },
        clase: { type: String, optional: true },
    };

    setup() {
        this.estado = useState({ abierto: null, motivo: null, fecha: diaDentroDe(3), nota: "", guardando: false, pendiente: null });
    }

    get actual() {
        return this.props.etapa?.clave || null;
    }

    get opciones() {
        const todas = this.props.opciones || [];
        if (this.props.soloCadena) {
            return todas.filter((o) => ["compro", "espera_envio", "ya_tiene_pedido", "completado"].includes(o.clave));
        }
        return todas;
    }

    get quien() {
        const e = this.props.etapa || {};
        if (!e.clave) {
            return "";
        }
        return e.auto ? "La puso el sistema" : e.por ? `La puso ${e.por}` : "";
    }

    pideNota(opcion) {
        return opcion.pide_nota && !this.props.hayCompra;
    }

    async elegir(opcion) {
        const e = this.estado;
        if (e.guardando) {
            return;
        }
        e.motivo = null;
        e.nota = "";
        if (opcion.pide_motivo) {
            e.pendiente = opcion;
            e.abierto = e.abierto === "motivo" ? null : "motivo";
            return;
        }
        if (this.pideNota(opcion)) {
            e.pendiente = opcion;
            e.abierto = e.abierto === "nota" ? null : "nota";
            return;
        }
        const ok = await this.guardar(opcion.clave);
        if (ok && opcion.pide_fecha) {
            // Ya quedó «Seguimiento»; si quiere, le pone un día (se esconde hasta entonces).
            e.pendiente = opcion;
            e.fecha = diaDentroDe(3);
            e.abierto = "fecha";
        }
    }

    cerrar() {
        this.estado.abierto = null;
        this.estado.pendiente = null;
    }

    async guardar(clave, datos = {}) {
        const e = this.estado;
        if (e.guardando) {
            return false;
        }
        e.guardando = true;
        try {
            const ok = await this.props.poner(clave, datos);
            if (ok) {
                e.abierto = null;
                e.nota = "";
                e.motivo = null;
            }
            return ok;
        } finally {
            e.guardando = false;
        }
    }

    guardarMotivo(motivo) {
        this.estado.motivo = motivo;
        return this.guardar("perdio_interes", { motivo, nota: this.estado.nota.trim() || null });
    }

    guardarNota() {
        const nota = this.estado.nota.trim();
        if (!nota || !this.estado.pendiente) {
            return;
        }
        return this.guardar(this.estado.pendiente.clave, { nota });
    }

    guardarFecha() {
        if (!this.estado.fecha) {
            return;
        }
        return this.guardar("seguimiento", { fecha: this.estado.fecha });
    }

    quitar() {
        return this.guardar("sin");
    }
}
