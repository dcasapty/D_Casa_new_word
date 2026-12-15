/**
 * Envíos › Tablero de entregas (pedido del dueño, 2026-12-15): el kanban de siempre agrupado por columna, con una franja
 * arriba que dice de un vistazo cuántos pedidos hay en cada columna (el número grande) y cuántos van en rojo. Tocar un
 * número lleva a su columna (útil en el celular, donde las columnas se ven de a una).
 *
 * No pide nada al servidor: las cuentas son las de los grupos que el kanban ya cargó (un solo GROUP BY). Todo lo demás
 * (las tarjetas, los botones) es el kanban de Odoo.
 */
import { Component } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { kanbanView } from "@web/views/kanban/kanban_view";
import { KanbanController } from "@web/views/kanban/kanban_controller";

export class DcasaTableroResumen extends Component {
    static template = "dcasa_choferes.TableroResumen";
    static props = { list: Object };

    get columnas() {
        const grupos = this.props.list.groups || [];
        return grupos.map((grupo) => ({
            id: grupo.id,
            clave: grupo.value,
            nombre: grupo.displayName,
            cuantos: grupo.count,
            rojos: grupo.isFolded ? 0 : grupo.list.records.filter((r) => r.data.alerta).length,
        }));
    }

    ir(columna) {
        const destino = document.querySelector(`.o_kanban_group[data-id="${columna.id}"]`);
        if (destino) {
            destino.scrollIntoView({ behavior: "smooth", block: "nearest", inline: "start" });
        }
    }
}

export class DcasaTableroController extends KanbanController {
    static template = "dcasa_choferes.TableroView";
    static components = { ...KanbanController.components, DcasaTableroResumen };
}

export const dcasaTableroEntregas = {
    ...kanbanView,
    Controller: DcasaTableroController,
};

registry.category("views").add("dcasa_tablero_entregas", dcasaTableroEntregas);
