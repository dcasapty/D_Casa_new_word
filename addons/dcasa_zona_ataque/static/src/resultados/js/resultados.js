/**
 * Resultados de la Zona de Ataque — la pantalla de Gerencia (CRM › Zona de Ataque › Resultados).
 *
 * Todo lo decide el servidor (``dcasa.za.caso.za_resultados``: solo Gerencia y administración); aquí solo se elige el periodo
 * y el filtro de ventas, se muestran las cifras y se anota un pago. Los tres números estrella arriba (dólares vendidos, tasa
 * de cierre de las dos formas y dólares recuperados de cotizaciones muertas), la tienda ANTES de la Zona contra CON la Zona
 * (sin grupo de control), el embudo con su gráfico y su tabla, las ventas con su ruta completa y el filtro Juan / vendedoras
 * / Zona, el esfuerzo y la comisión.
 */
import { Component, onMounted, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { mensajeDeError } from "@dcasa_conversaciones/js/utilidades";
import {
    ancho,
    cambio,
    dinero,
    horas,
    montoEscrito,
    PERIODOS,
    periodoDe,
    periodoLegible,
    porcentaje,
    diaCorto,
} from "@dcasa_zona_ataque/resultados/js/medidas";

const MODELO = "dcasa.za.caso";

export class ZaResultados extends Component {
    static template = "dcasa_zona_ataque.Resultados";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.periodos = PERIODOS;
        this.dinero = dinero;
        this.porcentaje = porcentaje;
        this.cambio = cambio;
        this.horas = horas;
        this.diaCorto = diaCorto;
        this.ancho = ancho;
        /** La respuesta más nueva gana: si se toca otro periodo mientras llega una, la vieja no pisa a la nueva. */
        this.pedido = 0;
        const inicial = periodoDe("mes30");
        this.state = useState({
            datos: null,
            cargando: true,
            error: null,
            periodo: "mes30",
            desde: inicial.desde,
            hasta: inicial.hasta,
            filtro: "zona",
            abiertas: {},
            pago: null,
            guardando: false,
            // «Entradas por mes» (2026-12-20): no depende del periodo elegido; si falla, el resto de la pantalla sigue.
            entradas: null,
            errorEntradas: null,
        });
        onMounted(() => this.cargar());
    }

    get d() {
        return this.state.datos;
    }

    get leyendaDelPeriodo() {
        return periodoLegible(this.state.desde, this.state.hasta);
    }

    async cargar() {
        this.cargarEntradas();
        const numero = ++this.pedido;
        this.state.cargando = true;
        try {
            const datos = await this.orm.call(MODELO, "za_resultados", [], {
                desde: this.state.desde,
                hasta: this.state.hasta,
                filtro: this.state.filtro,
            });
            if (numero === this.pedido) {
                this.state.datos = datos;
                this.state.error = null;
            }
        } catch (error) {
            if (numero === this.pedido) {
                this.state.error = mensajeDeError(error);
            }
        } finally {
            if (numero === this.pedido) {
                this.state.cargando = false;
            }
        }
    }

    /** «Entradas por mes»: nuevos, del acumulado y los que volvieron, mes por mes (``za_entradas_por_mes``). */
    async cargarEntradas() {
        try {
            this.state.entradas = await this.orm.call(MODELO, "za_entradas_por_mes", [], {});
            this.state.errorEntradas = null;
        } catch (error) {
            this.state.errorEntradas = mensajeDeError(error);
        }
    }

    /** Las columnas: Nuevos, Del acumulado, Volvieron y el total del mes. */
    get columnasDeEntradas() {
        const grupos = this.state.entradas?.grupos || [];
        return [...grupos, { clave: "total", nombre: "Total" }];
    }

    /** Las filas de la tabla: los meses (del más nuevo al más viejo) y, si hay más de uno, el total. */
    get filasDeEntradas() {
        const e = this.state.entradas;
        if (!e) {
            return [];
        }
        const filas = e.meses.map((m) => ({ ...m, clave: m.mes, esTotal: false }));
        if (filas.length > 1) {
            filas.push({ ...e.total, clave: "total", nombre: "Total", esTotal: true });
        }
        return filas;
    }

    elegirPeriodo(clave) {
        this.state.periodo = clave;
        if (clave !== "rango") {
            const { desde, hasta } = periodoDe(clave);
            this.state.desde = desde;
            this.state.hasta = hasta;
            this.cargar();
        }
    }

    cambiarDia(campo, ev) {
        this.state[campo] = ev.target.value;
    }

    get rangoValido() {
        return !!this.state.desde && !!this.state.hasta && this.state.desde <= this.state.hasta;
    }

    aplicarRango() {
        if (this.rangoValido) {
            this.cargar();
        }
    }

    elegirFiltro(clave) {
        this.state.filtro = clave;
        this.state.abiertas = {};
        this.cargar();
    }

    // --- Lo que se muestra --------------------------------------------------------------------------------------

    get estrellas() {
        return this.d?.estrellas;
    }

    /** Las barras del embudo (el ancho es contra el primer paso: los que le pasaron). */
    get pasosDelEmbudo() {
        const pasos = this.d?.embudo?.pasos || [];
        const maximo = pasos.length ? pasos[0].cuantos : 0;
        return pasos.map((p) => ({ ...p, barra: ancho(p.cuantos, maximo) }));
    }

    /** Las filas de «antes contra con la Zona»: cada una con lo de antes, lo de ahora y cuánto cambió. */
    get filasAntesYCon() {
        const c = this.d?.antes_vs_con;
        if (!c || !c.disponible) {
            return [];
        }
        const { antes, con } = c;
        const tasa = (x) => (x.madura ? porcentaje(x.tasa_cotizaciones) : `${porcentaje(x.tasa_cotizaciones)} (aún madurando)`);
        return [
            { clave: "por_dia", nombre: "Ventas por día", antes: dinero(antes.ventas_por_dia), con: dinero(con.ventas_por_dia), cambio: cambio(c.cambio.ventas_por_dia_pct), sube: c.cambio.ventas_por_dia_pct },
            { clave: "ventas", nombre: "Ventas del periodo", antes: dinero(antes.ventas), con: dinero(con.ventas), cambio: "" },
            { clave: "facturas", nombre: "Facturas cobradas", antes: String(antes.facturas), con: String(con.facturas), cambio: "" },
            { clave: "ticket", nombre: "Venta promedio", antes: dinero(antes.ticket), con: dinero(con.ticket), cambio: "" },
            { clave: "cotizaciones", nombre: "Cotizaciones que terminaron pagadas", antes: tasa(antes), con: tasa(con), cambio: c.cambio.tasa_cotizaciones_puntos === null ? "" : `${c.cambio.tasa_cotizaciones_puntos > 0 ? "+" : ""}${c.cambio.tasa_cotizaciones_puntos} puntos` },
        ];
    }

    /** Las barras de la comparación de ventas por día. */
    get barrasAntesYCon() {
        const c = this.d?.antes_vs_con;
        if (!c || !c.disponible) {
            return [];
        }
        const maximo = Math.max(c.antes.ventas_por_dia, c.con.ventas_por_dia);
        return [
            { clave: "antes", nombre: "Antes de la Zona", periodo: periodoLegible(c.antes.desde, c.antes.hasta), valor: c.antes.ventas_por_dia, barra: ancho(c.antes.ventas_por_dia, maximo) },
            { clave: "con", nombre: "Con la Zona", periodo: periodoLegible(c.con.desde, c.con.hasta), valor: c.con.ventas_por_dia, barra: ancho(c.con.ventas_por_dia, maximo) },
        ];
    }

    /** Las barras de mensajes por día (el máximo del periodo es el 100 %). */
    get barrasDeMensajes() {
        const dias = this.d?.esfuerzo?.por_dia || [];
        const maximo = Math.max(0, ...dias.map((x) => x.mensajes));
        return dias.map((x) => ({ ...x, barra: ancho(x.mensajes, maximo) }));
    }

    get reglas() {
        return this.d?.comision?.reglas;
    }

    /** «Rige la versión 2: chat 5 %, tienda 3 %, bono por meta 1 %.» */
    get resumenDeLasCifras() {
        const r = this.reglas;
        if (!r || !r.configurada) {
            return "";
        }
        const partes = [];
        if (r.comision_pct) {
            partes.push(`ventas cerradas por el chat ${porcentaje(r.comision_pct)}`);
        }
        if (r.tienda_pct) {
            partes.push(`ventas en tienda de clientes a quienes escribió, o que ella cotizó o vendió, ${porcentaje(r.tienda_pct)} (se suma, no se le quita a la vendedora)`);
        }
        if (r.bono_pct) {
            partes.push(`bono por meta ${porcentaje(r.bono_pct)}`);
        }
        return `Rige la versión ${r.numero}: ${partes.join(", ")}.`;
    }

    alternarRuta(id) {
        this.state.abiertas[id] = !this.state.abiertas[id];
    }

    // --- El pago ----------------------------------------------------------------------------------------------

    abrirPago(persona) {
        this.state.pago = { usuario: persona.usuario, monto: "", nota: "", error: null };
    }

    cerrarPago() {
        this.state.pago = null;
    }

    async guardarPago() {
        const pago = this.state.pago;
        if (!pago || this.state.guardando) {
            return;
        }
        const monto = montoEscrito(pago.monto);
        if (monto === null) {
            pago.error = "Escribe cuánto le pagaste, en dólares (por ejemplo 25.50).";
            return;
        }
        if (!pago.nota.trim()) {
            pago.error = "Escribe una nota del pago (cómo o cuándo se pagó).";
            return;
        }
        this.state.guardando = true;
        try {
            await this.orm.call(MODELO, "za_registrar_pago", [pago.usuario.id, monto, pago.nota.trim()]);
            this.notification.add(`Pago de ${dinero(monto)} anotado a ${pago.usuario.nombre}.`, { type: "success" });
            this.state.pago = null;
            await this.cargar();
        } catch (error) {
            pago.error = mensajeDeError(error);
        } finally {
            this.state.guardando = false;
        }
    }

    abrirPantalla(xmlid) {
        this.action.doAction(xmlid);
    }
}

registry.category("actions").add("dcasa_zona_ataque.resultados", ZaResultados);
