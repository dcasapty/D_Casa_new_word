/**
 * La línea del pedido (con «¿Cómo se entrega?») y la tarjeta de la ubicación en la ZONA (2026-12-22): se agregan al detalle del cliente sin tocar
 * su archivo. Las piezas son las de ``entrega.js``; aquí solo está la puerta de la Zona (``za_poner_entrega``,
 * ``za_sumar_ubicacion``, ``za_pedir_ubicacion`` y ``za_enviar_cotizacion``, con sus frenos de siempre).
 */
import { Component, onMounted, useEffect, useEnv, useState } from "@odoo/owl";
import { patch } from "@web/core/utils/patch";
import { useService } from "@web/core/utils/hooks";
import { ZaDetalle } from "../pantalla/js/detalle";
import { ZaFranjaPedido } from "../pantalla/js/franja_pedido";
import { MODELO } from "../pantalla/js/store";
import { DcComoSeEntrega, DcTarjetaUbicacion } from "./entrega";

/** Trae lo de «¿Cómo se entrega?» del caso y lo pone al día con el reloj de la pantalla y con cada cambio. */
export class ZaComoSeEntrega extends Component {
    static template = "dcasa_zona_ataque.ZaComoSeEntrega";
    static components = { DcComoSeEntrega, ZaFranjaPedido };
    static props = { casoId: Number, puerta: Object, puedeEscribir: Boolean, ponerTexto: Function, senal: { type: String, optional: true } };

    setup() {
        this.za = useState(useEnv().za);
        this.orm = useService("orm");
        this.state = useState({ datos: null });
        this.version = 0;
        onMounted(() => this.cargar());
        let primera = true;
        useEffect(() => {
            if (primera) {
                primera = false;
                return;
            }
            this.cargar();
        }, () => [this.za.tick, this.props.senal]);
    }

    async cargar() {
        const version = ++this.version;
        try {
            const datos = await this.orm.silent.call(MODELO, "za_como_se_entrega", [this.props.casoId]);
            if (version === this.version) {
                this.state.datos = datos;
            }
        } catch {
            // Es una ayuda: si falla, el chat sigue igual.
        }
    }
}

patch(ZaDetalle.prototype, {
    setup() {
        super.setup();
        const id = this.props.casoId;
        this.cambiosDeEntrega = useState({ n: 0 });
        this.puertaDelEnvio = {
            entrega: (ordenId, opcion, extra) => this.orm.call(MODELO, "za_poner_entrega", [id, ordenId, opcion], extra),
            sumar: (tarjetaId, ordenId) => this.orm.call(MODELO, "za_sumar_ubicacion", [id, tarjetaId, ordenId]),
            pedir: async (ordenId) => {
                const r = await this.orm.call(MODELO, "za_pedir_ubicacion", [id], { orden_id: ordenId || null });
                if (!r.ya_estaba) {
                    this.alEnviarDesdeHerramienta(r, "Enlace del mapa mandado: esperando su ubicación.");
                }
                return r;
            },
            reenviar: async (ordenId) => {
                const r = await this.orm.call(MODELO, "za_enviar_cotizacion", [id, ordenId]);
                this.alEnviarDesdeHerramienta(r, "Cotización mandada.");
                return r;
            },
            accion: (ordenId, clave, datos) => this.orm.call(MODELO, "za_pedido_accion", [id, ordenId, clave, datos]),
            abrirEnvio: () => this.abrirHerramienta("envio", { abrir: true }),
            alCambiar: () => this.alCambiarElCaso(),
        };
    },

    async alCambiarElCaso() {
        await super.alCambiarElCaso();
        this.cambiosDeEntrega.n++;
    },

    /** ¿El servidor trae «¿Cómo se entrega?»? */
    get hayComoSeEntrega() {
        return (this.za.estado.funciones || []).includes("za_como_se_entrega");
    },

    /** Cambia cuando cambia algo de sus ventas o su ubicación: la barra se vuelve a pedir. */
    get senalDeEntrega() {
        const t = this.tarjeta;
        return [this.cambiosDeEntrega.n, this.senalDeComprobantes, t?.ubicacion_entrega, ...(t?.ordenes || []).map((o) => `${o.id}:${o.estado}:${o.total}`)].join("|");
    },
});

ZaDetalle.components = { ...ZaDetalle.components, ZaComoSeEntrega, DcTarjetaUbicacion };
