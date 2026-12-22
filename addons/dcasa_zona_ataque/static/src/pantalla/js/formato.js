/**
 * Ayudas PURAS de la pantalla de la Zona de Ataque (sin Odoo ni OWL): textos de tiempo, la hora de Panamá del selector de
 * «Programar», los filtros de la cola y los motivos para descartar. Se pueden probar aparte.
 *
 * La hora de todo el negocio es la de Panamá (UTC-5 todo el año, sin horario de verano): el selector de fecha y hora de
 * «Programar» habla en hora de Panamá aunque el celular esté en otra zona, y al servidor le llega ISO en UTC (``…Z``).
 */
import { claveDia, cuando, dolares, hora, iniciales, ZONA } from "@dcasa_conversaciones/js/utilidades";

export { cuando, dolares, hora, iniciales };

const MINUTO = 60 * 1000;
const HORA = 60 * MINUTO;
const DIA = 24 * HORA;
const DESFASE_DE_PANAMA = -5 * HORA;

/**
 * Los filtros de la cola (las claves son las de ``za_cola``). Como en Conversaciones (pedido del dueño, 2026-12-19): cada
 * uno se prende y se apaga solo, los prendidos se combinan (Y) y sin ninguno se ven TODOS. Por eso «todos» del servidor no
 * es un botón aquí: es «Quitar filtros».
 */
export const FILTROS = [
    { clave: "mios", corto: "Míos", nombre: "Mis casos", icono: "fa-user", ayuda: "Los que te tocaron a ti" },
    { clave: "por_escribir", nombre: "Por escribir", icono: "fa-pencil", ayuda: "Los que hay que escribir o que ya contestaron" },
    { clave: "libres", nombre: "Libres", icono: "fa-unlock", ayuda: "Los que todavía no son de nadie" },
    { clave: "respondieron", corto: "Esperan", nombre: "Esperan respuesta", icono: "fa-bell", ayuda: "Contestaron y esperan respuesta" },
    { clave: "ya_escritos", nombre: "Ya les escribimos", icono: "fa-paper-plane-o", ayuda: "Les escribimos y esperamos su respuesta (hasta 2 días)" },
    { clave: "cotizacion", corto: "Cotiz.", nombre: "Cotización", icono: "fa-file-text-o", ayuda: "Con una cotización sin pagar" },
    { clave: "calientes", corto: "Calientes", nombre: "Calientes", icono: "fa-fire", ayuda: "Con mucho interés" },
    { clave: "apartados", nombre: "Apartados", icono: "fa-bookmark-o", ayuda: "Con un apartado o carrito sin completar" },
    { clave: "sin_seguimiento", nombre: "Sin seguimiento", icono: "fa-clock-o", ayuda: "Nadie les dio seguimiento" },
    { clave: "esperan_persona", nombre: "Esperan persona", icono: "fa-hand-paper-o", ayuda: "Esperan a una persona" },
    { clave: "ventana_abierta", corto: "Ventana", nombre: "Ventana abierta", icono: "fa-hourglass-half", ayuda: "La ventana de 24 horas del WhatsApp oficial está abierta: ahí contesta Juan o una vendedora y la Zona espera" },
    { clave: "ventana_cerrada", nombre: "Ventana cerrada", icono: "fa-hourglass-end", ayuda: "La ventana de 24 horas del WhatsApp oficial ya se cerró: por el QR se le puede escribir" },
];
export const CLAVES_DE_FILTRO = FILTROS.map((f) => f.clave);

/**
 * Los cinco del control segmentado del boceto de Hillary (número grande y nombre corto), en el orden que pidió el dueño el
 * 2026-12-19: Míos, Esperan respuesta y Calientes primero; luego Ventana y Cotiz. Los demás van en «Más filtros ▾».
 */
export const FILTROS_A_LA_VISTA = ["mios", "respondieron", "calientes", "ventana_abierta", "cotizacion"];

/** Con qué filtros abre la pantalla: ninguno, se ven todos (aprobado por la dueña el 2026-12-22; antes, «Míos»). */
export const FILTROS_AL_ABRIR = [];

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

/** «hace 1 h», «hace 12 h», «hace 3 días»: lo de ``haceCuanto`` sin «un momento» (menos de 1 minuto es «hace 1 min»). */
export function haceCorto(iso, ahora = Date.now()) {
    const texto = haceCuanto(iso, ahora);
    return texto === "hace un momento" ? "hace 1 min" : texto;
}

/** La hora del último mensaje en la lista, corta y en la hora de Panamá: «10:45 a. m.» hoy, «Ayer», «5 dic» o «05/12/25». */
export function horaDeLista(iso, ahora = Date.now()) {
    if (!iso) {
        return "";
    }
    const dia = claveDia(iso);
    const hoy = claveDia(ahora);
    if (dia === hoy) {
        return hora(iso);
    }
    if (dia === claveDia(ahora - DIA)) {
        return "Ayer";
    }
    return dia.slice(0, 4) === hoy.slice(0, 4) ? diaCorto(dia) : fechaDeDia(dia);
}

/** «45 min», «22 h», «1 h 50 min»: lo que falta, corto, para la tarjeta. */
function falta(minutos) {
    if (minutos < 60) {
        return minutos + " min";
    }
    const horas = Math.floor(minutos / 60);
    const resto = minutos % 60;
    // Con más de 2 horas basta la hora; con menos, cada minuto cuenta («cierra en 1 h 50 min», en rojo).
    return horas >= 2 || !resto ? horas + " h" : horas + " h " + resto + " min";
}

/** Desde cuántos minutos la ventana que cierra se pinta en rojo (el boceto: «Ventana cierra en 1 h 50 min»). */
export const MINUTOS_VENTANA_URGE = 120;

/**
 * La línea 4 de la tarjeta (boceto de Hillary): la ventana del oficial en corto, con su punto de color.
 * «● Ventana abierta · cierra en 22 h» (verde), «● Ventana cierra en 1 h 50 min» (rojo), «● Ventana cerrada · mandar
 * plantilla» (gris; lo de la plantilla solo si el servidor dice que se puede). ``null`` sin chat por el oficial. Lo que
 * falta se cuenta contra ``cierra_a_las`` (la hora del servidor), así no se queda viejo entre un refresco y otro.
 */
export function ventanaCorta(caso, ahora = Date.now()) {
    const v = caso?.ventana_24h;
    if (!v || (v.estado !== "abierta" && v.estado !== "cerrada")) {
        return null;
    }
    if (v.estado === "abierta") {
        const minutos = v.cierra_a_las ? Math.ceil((new Date(v.cierra_a_las).getTime() - ahora) / 60000)
            : v.cierra_en_minutos || 0;
        if (minutos <= 0) {
            return { estado: "cerrada", clase: "o_cerrada", texto: "Ventana cerrada" };
        }
        if (minutos <= MINUTOS_VENTANA_URGE) {
            return { estado: "abierta", clase: "o_urge", texto: "Ventana cierra en " + falta(minutos) };
        }
        return { estado: "abierta", clase: "o_abierta", texto: "Ventana abierta · cierra en " + falta(minutos) };
    }
    const plantilla = /plantilla/i.test(v.nota || "");
    return { estado: "cerrada", clase: "o_cerrada", texto: "Ventana cerrada" + (plantilla ? " · mandar plantilla" : "") };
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

/**
 * La ventana de 24 horas del WhatsApp oficial (``ventana_24h`` de la fila, que arma el servidor con la hora de Panamá):
 * la insignia de la tarjeta y de la ficha. ``null`` si el cliente no tiene chat por el WhatsApp oficial (sin insignia).
 * Abierta: contesta Juan o la vendedora y la Zona espera. Cerrada: se le puede escribir por el QR. Las palabras vienen
 * hechas del servidor (la pantalla y los agentes de IA leen las mismas).
 */
export function ventanaDe(caso) {
    const v = caso?.ventana_24h;
    if (!v || !v.etiqueta) {
        return null;
    }
    const abierta = v.estado === "abierta";
    return {
        estado: v.estado, clase: abierta ? "o_abierta" : "o_cerrada", icono: abierta ? "fa-hourglass-half" : "fa-hourglass-end",
        etiqueta: sinCortes(v.etiqueta), nota: v.nota || "",
    };
}

/**
 * Espacios que no se parten, para que la insignia no se corte por la mitad de «3:40 p. m.» ni de «(en 2 h 10 min)»: la
 * hora y la cuenta de lo que falta (o de lo que pasó) quedan como un solo bloque. El texto es el mismo del servidor.
 */
export function sinCortes(texto) {
    return String(texto || "")
        .replace(/(a las )(\d{1,2}:\d{2}) ([ap])\. m\./, (_, a, hora, ap) => "a\u00a0las\u00a0" + hora + "\u00a0" + ap + ".\u00a0m.")
        .replace(/\(en ([^)]+)\)$/, (_, resto) => "(en\u00a0" + resto.replace(/ /g, "\u00a0") + ")")
        .replace(/desde hace (.+)$/, (_, resto) => "desde hace\u00a0" + resto.replace(/ /g, "\u00a0"));
}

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

/** Cómo se llama cada estado de una venta (los de ``sale.order``), en palabras de la tienda. */
export const NOMBRES_DE_ESTADO = {
    draft: "Borrador", sent: "Enviada al cliente", sale: "Venta confirmada", done: "Venta bloqueada", cancel: "Cancelada",
};

/**
 * Las formas de decirle al cliente cómo pagar (las claves son las de ``za_enviar_pago``). Sin transferencia: D'CASA ya
 * no la recibe (decisión del 2026-12-09).
 */
export const FORMAS_DE_PAGO = [
    { clave: "web", nombre: "Pagar en el sitio", icono: "fa-globe" },
    { clave: "tarjeta", nombre: "Tarjeta", icono: "fa-credit-card" },
    { clave: "yappy", nombre: "Yappy", icono: "fa-mobile" },
    { clave: "abono", nombre: "Abonos", icono: "fa-calendar-check-o" },
];

/**
 * Cómo dijo el cliente que pagó, para el comprobante (las claves son las de ``za_enviar_comprobante_a_caja``). La
 * transferencia se queda aquí: un cliente pudo haber pagado así antes de que se dejara de ofrecer, y Caja lo reconoce.
 */
export const FORMAS_DE_COMPROBANTE = [
    { clave: "yappy", nombre: "Yappy" },
    { clave: "transferencia", nombre: "Transferencia" },
    { clave: "otra", nombre: "Otra" },
];

/** «12.5 %» (o «—» si no hay con qué compararlo: nunca un «0 %» que engañe). */
export function porcentaje(valor) {
    return valor === null || valor === undefined ? "—" : String(valor) + " %";
}

/** «$300.00 + ITBMS»: un precio de lista (sin impuesto) como lo dice la tienda. */
export function precioMasItbms(valor) {
    return valor === null || valor === undefined ? "" : dolares(valor) + " + ITBMS";
}

/** Un texto de unidades libres: «12 libres», «Agotado» o, si no se controla el inventario, «Sin inventario». */
export function existenciasTexto(libres) {
    if (libres === null || libres === undefined) {
        return "Sin control de inventario";
    }
    return libres <= 0 ? "Agotado" : libres === 1 ? "1 libre" : libres + " libres";
}

/** «hace 3 días» → solo el día: «5 dic» (un día como lo da el servidor, ``AAAA-MM-DD``). */
export function diaCorto(texto) {
    const [ano, mes, dia] = String(texto || "").split("-").map(Number);
    if (!ano || !mes || !dia) {
        return texto || "";
    }
    const meses = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
    return dia + " " + meses[mes - 1];
}

/** Un texto del servidor que termina en «m..» (la hora ya lleva su punto): se deja uno solo. */
export function sinPuntoDoble(texto) {
    return String(texto || "").replace(/\.{2,}$/, ".");
}

/** «1 cliente» / «3 clientes»: el número con su palabra en singular o plural. */
export function plural(n, uno, varios) {
    return n + " " + (n === 1 ? uno : varios);
}
