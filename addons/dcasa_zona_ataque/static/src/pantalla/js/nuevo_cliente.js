/**
 * «Nuevo cliente»: la persona registra con su celular a un cliente que consiguió ella por su cuenta
 * (``za_registrar_cliente``). Se abre en una ventana corta (en el celular, a pantalla completa). El servidor dice por qué
 * NO se puede (es del equipo, pidió que no le escribamos, ya está en la cola…) y la pantalla lo muestra tal cual. Al
 * registrar, el cliente queda en la cola y se abre su caso para escribirle el primer mensaje.
 */
import { Component, onMounted, useEnv, useRef, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { mensajeDeError } from "@dcasa_conversaciones/js/utilidades";
import { CATEGORIA } from "./funciones";
import { MODELO } from "./store";

export class ZaNuevoCliente extends Component {
    static template = "dcasa_zona_ataque.NuevoCliente";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.notification = useService("notification");
        this.za = useState(useEnv().za);
        this.celular = useRef("celular");
        this.state = useState({ celular: "", nombre: "", nota: "", enviando: false, error: "" });
        onMounted(() => this.celular.el?.focus());
    }

    get puede() {
        return !!this.state.celular.trim() && !this.state.enviando;
    }

    async registrar() {
        const s = this.state;
        if (!this.puede) {
            return;
        }
        s.enviando = true;
        s.error = "";
        try {
            const kwargs = {};
            if (s.nombre.trim()) {
                kwargs.nombre = s.nombre.trim();
            }
            if (s.nota.trim()) {
                kwargs.nota = s.nota.trim();
            }
            const r = await this.orm.call(MODELO, "za_registrar_cliente", [s.celular.trim()], kwargs);
            const nombre = r.caso?.cliente?.nombre || "El cliente";
            this.notification.add(
                nombre + (r.ficha_nueva ? " quedó registrado y en tu cola." : " ya estaba en el sistema: quedó en tu cola."),
                { type: "success", title: "Cliente nuevo" }
            );
            // La cola se pone al día y se abre su caso para escribirle (abrir() cierra este panel).
            await this.props.alCambiarLaCola();
            this.za.abrir(r.caso_id);
        } catch (error) {
            s.error = mensajeDeError(error);
        } finally {
            s.enviando = false;
        }
    }
}

registry.category(CATEGORIA).add("nuevo_cliente", { Componente: ZaNuevoCliente });
