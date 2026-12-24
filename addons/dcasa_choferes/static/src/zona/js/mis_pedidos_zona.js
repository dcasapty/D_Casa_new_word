/**
 * «Mis pedidos» en la barra de abajo de la Zona, SOLO en el celular (donde estaba «Entregas»): un atajo que abre la página
 * propia. En la computadora no hay pestaña: la página está en el menú lateral (diseño de Avalon, 2026-12-21).
 */
import { registry } from "@web/core/registry";
import { CATEGORIA } from "@dcasa_zona_ataque/pantalla/js/funciones";

registry.category(CATEGORIA).add("mis_pedidos", {
    Componente: "accion",   // no dibuja nada en la Zona: ``accion`` dice qué página abre
    accion: "dcasa_choferes.accion_mis_pedidos",
    etiqueta: "Mis pedidos",
    icono: "fa-truck",
    lugar: "pestana",
    orden: 20,
    metodos: ["za_marcar_retiro"],   // el de ``dcasa_choferes``: sin este módulo no hay atajo
});
