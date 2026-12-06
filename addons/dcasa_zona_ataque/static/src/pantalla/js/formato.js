/**
 * Ayudas PURAS de la pantalla de la Zona de Ataque (sin Odoo ni OWL): textos de tiempo, la hora de Panamá del selector de
 * «Programar», los filtros de la cola y los motivos para descartar. Se pueden probar aparte.
 *
 * La hora de todo el negocio es la de Panamá (UTC-5 todo el año, sin horario de verano): el selector de fecha y hora de
 * «Programar» habla en hora de Panamá aunque el celular esté en otra zona, y al servidor le llega ISO en UTC (``…Z``).
 */
import { cuando, dolares, hora, iniciales, ZONA } from "@dcasa_conversaciones/js/utilidades";

export { cuando, dolares, hora, iniciales };

const MINUTO = 60 * 1000;
const HORA = 60 * MINUTO;
const DIA = 24 * HORA;
const DESFASE_DE_PANAMA = -5 * HORA;

/** Los filtros de la cola, en el orden en que se muestran (las claves son las de ``za_cola``). */
export const FILTROS = [
    { clave: "mios", nombre: "Mis casos", icono: "fa-user", ayuda: "Los que te tocaron a ti" },
    { clave: "todos", nombre: "Todos", icono: "fa-th-list", ayuda: "Todos los clientes de la Zona" },
    { clave: "libres", nombre: "Libres", icono: "fa-unlock", ayuda: "Los que todavía no son de nadie" },
    { clave: "respondieron", nombre: "Respondieron", icono: "fa-bell", ayuda: "Los que acaban de contestar" },
    { clave: "cotizacion", nombre: "Cotización", icono: "fa-file-text-o", ayuda: "Con una cotización sin pagar" },
    { clave: "calientes", nombre: "Calientes", icono: "fa-fire", ayuda: "Con mucho interés" },
    { clave: "apartados", nombre: "Apartados", icono: "fa-bookmark-o", ayuda: "Con un apartado o carrito sin completar" },
    { clave: "sin_seguimiento", nombre: "Sin seguimiento", icono: "fa-clock-o", ayuda: "Nadie les dio seguimiento" },
    { clave: "esperan_persona", nombre: "Esperan persona", icono: "fa-hand-paper-o", ayuda: "Esperan a una persona" },
];
export const CLAVES_DE_FILTRO = FILTROS.map((f) => f.clave);

/** Los cuatro que se ven grandes arriba, en el orden de lo que más urge. */
export const FILTROS_DEL_TABLERO = ["respondieron", "mios", "calientes", "cotizacion"];

/** Los motivos rápidos para descartar (las claves son las de ``za_descartar``). */
export const MOTIVOS_DE_DESCARTE = [
    { clave: "no_le_interesa", nombre: "No le interesa", icono: "fa-thumbs-o-down" },
    { clave: "compro_en_otro_lado", nombre: "Compró en otro lado", icono: "fa-shopping-cart" },
    { clave: "numero_equivocado", nombre: "Número equivocado", icono: "fa-phone" },
    { clave: "duplicado", nombre: "Duplicado", icono: "fa-clone" },
    { clave: "otro", nombre: "Otro", icono: "fa-ellipsis-h" },
];

/** Cuánto lleva algo, en palabras sencillas: «hace 5 min», «hace 3 h», «hace 2 días». */
export function haceCuanto(iso, ahora = Date.now()) {
    if (!iso) {
        return "";
    }
    const ms = ahora - new Date(iso).getTime();
    if (!(ms >= 90 * 1000)) {
        return "hace un momento";
    }
    if (ms < HORA) {
        return "hace " + Math.round(ms / MINUTO) + " min";
    }
    if (ms < DIA) {
        return "hace " + Math.floor(ms / HORA) + " h";
    }
    const dias = Math.floor(ms / DIA);
    return dias === 1 ? "hace 1 día" : "hace " + dias + " días";
}

/** «jue 10 dic, 8:00 a. m.» en la hora de Panamá (para decir cuándo sale un mensaje programado). */
const FORMATO_PROGRAMADO = new Intl.DateTimeFormat("es-PA", {
    timeZone: ZONA, weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit", hour12: true,
});
export function fechaYHora(iso) {
    return iso ? FORMATO_PROGRAMADO.format(new Date(iso)).replace(/[\u202f\u00a0]/g, " ") : "";
}

/** «2027-01-05» (un día, como lo da el servidor) → «05/01/27»: día/mes/año, como el resto del panel. */
export function fechaDeDia(texto) {
    const [ano, mes, dia] = String(texto || "").split("-");
    return ano && mes && dia ? dia + "/" + mes + "/" + ano.slice(-2) : texto || "";
}

/** Una fecha ISO en UTC → el valor de un ``<input type="datetime-local">`` en hora de Panamá («2026-12-07T08:00»). */
export function aCampoDeFecha(iso) {
    if (!iso) {
        return "";
    }
    const momento = new Date(iso).getTime();
    return isNaN(momento) ? "" : new Date(momento + DESFASE_DE_PANAMA).toISOString().slice(0, 16);
}

/** El valor de un ``<input type="datetime-local">`` (hora de Panamá) → ISO en UTC («…Z»); vacío si no es una fecha. */
export function deCampoDeFecha(valor) {
    if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(valor || "")) {
        return "";
    }
    const momento = new Date(valor + ":00-05:00");
    return isNaN(momento) ? "" : momento.toISOString().replace(/\.\d{3}Z$/, "Z");
}

/** Los límites que acepta el servidor para programar: de 1 minuto a 30 días desde ahora (en hora de Panamá). */
export function limitesParaProgramar(ahora = Date.now()) {
    return {
        min: aCampoDeFecha(new Date(ahora + 2 * MINUTO).toISOString()),
        max: aCampoDeFecha(new Date(ahora + 30 * DIA - 2 * MINUTO).toISOString()),
    };
}

/** «Hasta las 10:15 a. m.» (hora de Panamá) para el candado de turno. */
export function horaDeTurno(iso) {
    return iso ? hora(iso) : "";
}

/** Cuántas líneas necesita la caja para verse completa (sin pasar de ``maximo``). */
export function filasDeLaCaja(texto, minimo = 2, maximo = 8, ancho = 48) {
    const lineas = (texto || "").split("\n").reduce((total, linea) => total + Math.max(1, Math.ceil(linea.length / ancho)), 0);
    return Math.min(maximo, Math.max(minimo, lineas));
}

/** El cliente de la fila para dibujar su inicial (sin emoji suelto): «María Pérez» → «MP». */
export function inicialesDe(nombre) {
    return iniciales(nombre);
}

/** El ícono y el nombre de cada etapa del embudo. */
export const ETAPAS = {
    nuevo: "Nuevo", contactado: "Contactado", respondio: "Respondió", cotizado: "Cotizado", cerrado: "Cerrado",
    perdido: "Perdido",
};
export const ETAPAS_ABIERTAS = ["nuevo", "contactado", "respondio", "cotizado"];

/** Los datos del cliente que el servidor devolvió, en un texto corto para la lectura con lector de pantalla. */
export function resumenDeCaso(caso) {
    const partes = [caso.cliente?.nombre || "Cliente"];
    if (caso.espera_respuesta) {
        partes.push("contestó y espera");
    }
    if (caso.temperatura_nombre) {
        partes.push(caso.temperatura_nombre.toLowerCase());
    }
    if (caso.valor > 0) {
        partes.push(dolares(caso.valor) + " cotizado");
    }
    return partes.join(", ");
}
