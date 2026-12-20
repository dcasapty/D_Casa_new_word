/**
 * «Cotización en PDF» en la Zona: la MISMA ventana de Conversaciones (pedido del dueño, 2026-12-20: «me gusta cómo se
 * forman en las conversaciones normales, no en la zona»). Es ``DialogoCotizacion`` de ``@dcasa_conversaciones`` con otro
 * «almacén» (lo arma ``ZaDetalle.crearAlmacenDeCotizacion``): las cotizaciones abiertas del cliente, el catálogo, crear
 * un borrador y mandarla salen por la API de la Zona (``za_cotizaciones``, ``za_buscar_productos``, ``za_cotizar`` y
 * ``za_enviar_cotizacion``), con todos sus frenos.
 *
 * Lo que cambia frente a Conversaciones (por eso tiene su plantilla, con las mismas clases ``o_dcj_*``):
 *  - cada cotización dice de quién es y sus productos en una línea (la Zona no trae el detalle de las líneas);
 *  - «Cambiar» abre «Cerrar venta» en esa cotización (descuentos, combos, envío), en vez de «Abrir en Odoo»;
 *  - un combo se arma en «Cerrar venta» (hay que elegir sus piezas): aquí se dice y no se agrega a medias;
 *  - el texto solo viaja si se cambió: así el servidor arma el de siempre (con el saludo si es el primer mensaje).
 */
import { onMounted } from "@odoo/owl";
import { DialogoCotizacion } from "@dcasa_conversaciones/js/cotizacion";
import { mensajeDeError } from "@dcasa_conversaciones/js/utilidades";
import { fechaDeDia } from "./formato";

export class ZaDialogoCotizacion extends DialogoCotizacion {
    static template = "dcasa_zona_ataque.Cotizacion";

    setup() {
        super.setup();
        this.local.editado = false;
        this.local.errorDeEnvio = "";
        onMounted(() => {
            // «Armar una cotización nueva» desde la ficha: directo a buscar productos.
            if (this.almacen.empezarNueva) {
                this.local.modo = "crear";
            }
        });
    }

    fechaDeDia(texto) {
        return fechaDeDia(texto);
    }

    /** El texto de siempre lo da el servidor con cada cotización (``texto``). */
    textoPorDefecto(cotizacion) {
        return cotizacion.texto || super.textoPorDefecto(cotizacion);
    }

    async cargar() {
        await super.cargar();
        // «Mandar» desde la ficha: esa cotización ya viene elegida.
        const pedida = this.almacen.elegida;
        if (pedida && this.local.cotizaciones.some((c) => c.id === pedida)) {
            this.elegir(pedida);
        }
        if (this.almacen.empezarNueva) {
            this.local.modo = "crear";
        }
    }

    elegir(id) {
        super.elegir(id);
        this.local.editado = false;
        this.local.errorDeEnvio = "";
    }

    alEscribirTexto(ev) {
        this.local.texto = ev.target.value;
        this.local.editado = this.local.texto.trim() !== (this.cotizacion ? this.textoPorDefecto(this.cotizacion) : "");
    }

    /** Manda la cotización elegida. El error del servidor (un freno, el turno) se muestra tal cual, dentro de la ventana. */
    async enviar() {
        const c = this.cotizacion;
        if (!c || this.local.ocupado || !this.almacen.puedeEscribir) {
            return;
        }
        if (!(c.total > 0)) {
            this.local.errorDeEnvio = "La cotización " + c.nombre + " no tiene nada que cobrar: agrégale productos.";
            return;
        }
        this.local.ocupado = true;
        this.local.errorDeEnvio = "";
        try {
            await this.almacen.enviarCotizacion(c.id, this.local.texto.trim() || null, this.local.editado);
            this.cerrar();
        } catch (error) {
            this.local.errorDeEnvio = mensajeDeError(error);
        } finally {
            this.local.ocupado = false;
        }
    }

    /** «Cambiar»: descuentos, combos y envío se arman en «Cerrar venta», sobre esta misma cotización. */
    cambiar() {
        const c = this.cotizacion;
        if (c) {
            this.almacen.cambiar(c.id);
        }
    }
}
