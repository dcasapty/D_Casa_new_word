/**
 * «Ventas por permitir» del Inicio (docs/VENTAS_POR_PERMITIR.md): las ventas que el sistema frenó porque el producto está
 * apartado para otro pedido y esperan a Gerencia. Misma forma que «Pagos por validar»: una ficha por venta y dos
 * botones grandes, «Sí, véndela» y «No».
 *
 * Es modular: solo se ve cuando hay algo esperando (no es algo de todos los días). Sin nada, no pinta nada y «Pagos por
 * validar» ocupa todo el ancho; sigue mirando cada minuto por si llega una.
 *
 * Todo lo decide el servidor (`dcasa.permiso.venta`: quién puede, si el pedido cambió, la corrección de existencias y la
 * confirmación de la venta en un solo paso). «Sí, véndela» no pide nada más; la casilla «¿Cuántas hay de verdad en
 * bodega?» es opcional. «No» ofrece una línea opcional para quien vende.
 */
import { Component, onWillUnmount, useState } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { useService } from "@web/core/utils/hooks";

const CADA_CUANTO = 60000;

export class VentasPorPermitir extends Component {
    static template = "dcasa_interfaz.VentasPorPermitir";
    static props = { datos: Object };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.aviso = useService("notification");
        // `negando`: la venta a la que se le va a decir que no (pide la línea opcional). `contados`: lo que Gerencia
        // escribió en «¿Cuántas hay de verdad?», por renglón. `errorEn`: en qué ficha se dice el error.
        this.state = useState({
            datos: this.props.datos, negando: null, nota: "", contados: {}, ocupado: false, error: "", errorEn: null,
        });
        const reloj = browser.setInterval(() => this.refrescar(), CADA_CUANTO);
        onWillUnmount(() => browser.clearInterval(reloj));
    }

    get escribiendo() {
        return this.state.negando || Object.values(this.state.contados).some((valor) => `${valor ?? ""}`.trim());
    }

    async refrescar() {
        if (this.escribiendo || this.state.ocupado || document.hidden) {
            return;
        }
        const datos = await this.orm.silent.call("dcasa.permiso.venta", "inicio_ventas", []).catch(() => null);
        if (datos && !this.escribiendo && !this.state.ocupado) {
            this.state.datos = datos;
        }
    }

    /** Lo que Gerencia contó en esta ficha: `[{id, cantidad}]`, o `null` si escribió algo que no es un número. */
    contadosDe(fila) {
        const contados = [];
        for (const linea of fila.lineas) {
            const escrito = `${this.state.contados[linea.id] ?? ""}`.trim().replace(",", ".");
            if (!escrito) {
                continue;
            }
            const cantidad = Number(escrito);
            if (!Number.isFinite(cantidad) || cantidad < 0) {
                return null;
            }
            contados.push({ id: linea.id, cantidad });
        }
        return contados;
    }

    si(fila, porHoy = false) {
        const contados = this.contadosDe(fila);
        if (contados === null) {
            Object.assign(this.state, { error: "En «¿Cuántas hay de verdad?» escribe solo el número.", errorEn: fila.id });
            return;
        }
        return this.contestar(fila, "inicio_permitir", [fila.id, contados, porHoy], `${fila.venta} quedó confirmada.`);
    }

    abrirNo(fila) {
        Object.assign(this.state, { negando: fila.id, nota: "", error: "", errorEn: null });
    }

    volver() {
        Object.assign(this.state, { negando: null, nota: "", error: "", errorEn: null });
    }

    no(fila) {
        return this.contestar(fila, "inicio_negar", [fila.id, this.state.nota], `${fila.venta} se queda sin confirmar.`);
    }

    async contestar(fila, metodo, argumentos, listo) {
        if (this.state.ocupado) {
            return;
        }
        Object.assign(this.state, { ocupado: true, error: "", errorEn: null });
        try {
            const datos = await this.orm.call("dcasa.permiso.venta", metodo, argumentos);
            Object.assign(this.state, { negando: null, nota: "", contados: {}, datos });
            // `aviso`: no se vendió (el pedido cambió o ya no esperaba); no es un error, la ficha ya salió de la lista.
            this.aviso.add(datos.aviso || listo, { type: datos.aviso ? "warning" : "success", sticky: Boolean(datos.aviso) });
        } catch (error) {
            // No se cambió nada: se dice aquí mismo, en la ficha.
            Object.assign(this.state, {
                error: error?.data?.message || "No se pudo guardar. Revisa la conexión y vuelve a intentar.",
                errorEn: fila.id,
            });
        } finally {
            this.state.ocupado = false;
        }
    }

    verTodas() {
        return this.action.doAction("dcasa_existencias.accion_permisos_venta");
    }
}
