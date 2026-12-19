/**
 * «Entregas» (Zona de Ataque, plan pago → chofer del 2026-12-18): las ventas de la Zona y en qué paso va cada una, para
 * que la persona sepa sin preguntar si Caja ya validó, si está esperando chofer, en camino o entregada.
 *
 * Se enchufa como una pestaña de la pantalla de la Zona (``dcasa_za_funciones``), sin tocar ese módulo; se enciende solo
 * si el servidor trae ``za_mis_entregas`` y ``za_marcar_retiro`` (de ``dcasa_choferes``). Solo lectura, salvo
 * «Retira en la tienda» para una venta que no dice cómo se entrega. Sin dinero ni dirección.
 */
import { Component, onMounted, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { mensajeDeError } from "@dcasa_conversaciones/js/utilidades";
import { CATEGORIA } from "@dcasa_zona_ataque/pantalla/js/funciones";

const MODELO = "dcasa.za.caso";

/** Los pasos que todavía piden algo de alguien (salen arriba, resaltados). */
export const PASOS_QUE_PIDEN_ALGO = ["caja", "pago", "como", "por_mandar", "problema"];

export class ZaEntregas extends Component {
    static template = "dcasa_choferes.EntregasZona";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.state = useState({ cargando: true, error: "", exito: "", filas: [], dias: 0, ocupado: 0 });
        onMounted(() => this.cargar());
    }

    async cargar() {
        const s = this.state;
        s.cargando = true;
        s.error = "";
        try {
            const r = await this.orm.call(MODELO, "za_mis_entregas", []);
            s.filas = r.filas || [];
            s.dias = r.dias || 0;
        } catch (error) {
            s.error = mensajeDeError(error);
        } finally {
            s.cargando = false;
        }
    }

    pideAlgo(fila) {
        return PASOS_QUE_PIDEN_ALGO.includes(fila.paso);
    }

    async retira(fila) {
        const s = this.state;
        if (s.ocupado) {
            return;
        }
        s.ocupado = fila.id;
        s.error = "";
        s.exito = "";
        try {
            await this.orm.call(MODELO, "za_marcar_retiro", [fila.id]);
            s.exito = `${fila.numero}: retira en la tienda.`;
            await this.cargar();
        } catch (error) {
            s.error = mensajeDeError(error);
        } finally {
            s.ocupado = 0;
        }
    }
}

registry.category(CATEGORIA).add("entregas", {
    Componente: ZaEntregas,
    etiqueta: "Entregas",
    icono: "fa-truck",
    lugar: "pestana",
    orden: 20,
    metodos: ["za_mis_entregas", "za_marcar_retiro"],
});
