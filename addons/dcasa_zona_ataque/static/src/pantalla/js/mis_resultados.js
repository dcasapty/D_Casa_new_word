/**
 * «Resultados»: lo que lleva la persona de la Zona, solo lo suyo (``za_mis_resultados``): sus tres números estrella, su
 * embudo, sus ventas, su comisión en tiempo real y su esfuerzo. NADA de lo que venden las vendedoras ni de otras personas
 * (el servidor ni lo manda).
 *
 * Reglas que cuida:
 *  - Un porcentaje que no se puede calcular sale como «—», nunca como «0 %» que engañe.
 *  - Si Gerencia todavía no puso las cifras de la comisión, se dice («Gerencia aún no configura la comisión») y no se
 *    muestra ningún 0.
 *  - Gerencia que no es persona de la Zona no tiene cifras propias: se le dice dónde están las de todas.
 * La pantalla de Gerencia (CRM › Zona de Ataque › Resultados) es otra pieza y no se toca.
 */
import { Component, onMounted, useEnv, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { dolares, mensajeDeError } from "@dcasa_conversaciones/js/utilidades";
import { diaCorto, haceCuanto, porcentaje } from "./formato";
import { CATEGORIA } from "./funciones";
import { MODELO } from "./store";
import { ZaCifrasDeHoy } from "./encabezado";

/** Los periodos que se ofrecen (días hacia atrás desde hoy). */
export const PERIODOS = [7, 30, 90];

export class ZaMisResultados extends Component {
    static template = "dcasa_zona_ataque.MisResultados";
    static components = { ZaCifrasDeHoy };
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.za = useState(useEnv().za);
        this.periodos = PERIODOS;
        this.state = useState({ cargando: true, error: "", dias: 30, datos: null });
        onMounted(() => this.cargar());
    }

    get datos() {
        return this.state.datos;
    }

    get esPersona() {
        return !!this.datos?.es_persona;
    }

    /** Gerencia o un administrador que no trabaja la cola: ve las cifras de TODA la Zona (pedido del dueño, 2026-12-18). */
    get deTodas() {
        return !!this.datos?.de_todas;
    }

    /** El texto en primera persona para quien trabaja la cola; el de toda la Zona para Gerencia. */
    decir(mio, deTodas) {
        return this.deTodas ? deTodas : mio;
    }

    get reglas() {
        return this.datos?.comision?.reglas || {};
    }

    /** ¿Gerencia ya puso las cifras de la comisión? Si no, no se muestra ningún número de comisión. */
    get comisionConfigurada() {
        return !!this.reglas.configurada;
    }

    /** El embudo con lo que mide cada barra (de 0 a 100 sobre los que llegaron). */
    get pasos() {
        return (this.datos?.embudo?.pasos || []).map((p) => ({ ...p, ancho: Math.max(2, Math.min(100, p.pct_del_total || 0)) }));
    }

    /** Las barritas de mensajes por día. */
    get dias() {
        const por_dia = this.datos?.esfuerzo?.por_dia || [];
        const max = por_dia.reduce((m, d) => Math.max(m, d.mensajes), 0);
        return por_dia.map((d) => ({ ...d, nombre: diaCorto(d.dia), alto: max ? Math.max(4, Math.round((d.mensajes / max) * 100)) : 4 }));
    }

    get actualizado() {
        return this.datos?.generado_en ? haceCuanto(this.datos.generado_en) : "";
    }

    get horas() {
        const h = this.datos?.esfuerzo?.horas_conectada || 0;
        return h < 0.05 ? "0" : h.toFixed(1);
    }

    async cargar() {
        const s = this.state;
        s.cargando = true;
        s.error = "";
        try {
            s.datos = await this.orm.call(MODELO, "za_mis_resultados", [], { dias: s.dias });
        } catch (error) {
            s.error = mensajeDeError(error);
        } finally {
            s.cargando = false;
        }
    }

    elegirPeriodo(dias) {
        if (dias !== this.state.dias) {
            this.state.dias = dias;
            return this.cargar();
        }
    }

    /** Abre el chat de un cliente de la lista de ventas. */
    abrirCaso(venta) {
        if (venta.caso_id) {
            this.za.irA("clientes");
            this.za.abrir(venta.caso_id);
        }
    }

    diaCorto(texto) {
        return diaCorto(texto);
    }

    dolares(valor) {
        return dolares(valor);
    }

    porcentaje(valor) {
        return porcentaje(valor);
    }
}

registry.category(CATEGORIA).add("resultados", { Componente: ZaMisResultados });
