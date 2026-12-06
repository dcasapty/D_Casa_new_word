/**
 * Ayudas PURAS de la pantalla de resultados de la Zona de Ataque (sin Odoo ni OWL): los periodos que se eligen con un toque,
 * cómo se escriben los dólares y los porcentajes y el ancho de las barras. Todos los días son de Panamá (UTC-5 todo el año).
 *
 * El servidor decide cada cifra (``za_resultados``); aquí solo se muestran.
 */
export const ZONA = "America/Panama";
const FORMATO_DIA = new Intl.DateTimeFormat("en-CA", { timeZone: ZONA, year: "numeric", month: "2-digit", day: "2-digit" });
const FORMATO_LARGO = new Intl.DateTimeFormat("es-PA", { timeZone: "UTC", day: "numeric", month: "short", year: "numeric" });
const FORMATO_CORTO = new Intl.DateTimeFormat("es-PA", { timeZone: "UTC", day: "numeric", month: "short" });

/** Hoy, en Panamá, como «AAAA-MM-DD». */
export function hoyEnPanama(ahora = new Date()) {
    return FORMATO_DIA.format(ahora);
}

/** Suma (o resta) días a un «AAAA-MM-DD» sin pasar por la zona horaria del celular. */
export function sumarDias(dia, n) {
    const [a, m, d] = dia.split("-").map(Number);
    const fecha = new Date(Date.UTC(a, m - 1, d + n));
    return fecha.toISOString().slice(0, 10);
}

/** Los periodos de un toque. ``rango`` deja elegir dos días. */
export const PERIODOS = [
    { clave: "hoy", nombre: "Hoy" },
    { clave: "ayer", nombre: "Ayer" },
    { clave: "semana", nombre: "7 días" },
    { clave: "mes30", nombre: "30 días" },
    { clave: "mes", nombre: "Este mes" },
    { clave: "rango", nombre: "Elegir días" },
];

/** ``{desde, hasta}`` de un periodo de un toque, contado hasta hoy (de Panamá). */
export function periodoDe(clave, hoy = hoyEnPanama()) {
    switch (clave) {
        case "hoy":
            return { desde: hoy, hasta: hoy };
        case "ayer":
            return { desde: sumarDias(hoy, -1), hasta: sumarDias(hoy, -1) };
        case "semana":
            return { desde: sumarDias(hoy, -6), hasta: hoy };
        case "mes":
            return { desde: hoy.slice(0, 8) + "01", hasta: hoy };
        case "mes30":
        default:
            return { desde: sumarDias(hoy, -29), hasta: hoy };
    }
}

/** «2026-12-07» → «7 dic 2026». */
export function diaLegible(dia) {
    if (!dia) {
        return "";
    }
    const [a, m, d] = dia.split("-").map(Number);
    return FORMATO_LARGO.format(new Date(Date.UTC(a, m - 1, d))).replace(/\./g, "");
}

/** «2026-12-07» → «7 dic». */
export function diaCorto(dia) {
    if (!dia) {
        return "";
    }
    const [a, m, d] = dia.split("-").map(Number);
    return FORMATO_CORTO.format(new Date(Date.UTC(a, m - 1, d))).replace(/\./g, "");
}

/** El periodo en palabras: «7 dic 2026» o «1 dic – 7 dic 2026». */
export function periodoLegible(desde, hasta) {
    if (!desde || !hasta) {
        return "";
    }
    return desde === hasta ? diaLegible(hasta) : `${diaCorto(desde)} – ${diaLegible(hasta)}`;
}

/** 1234.5 → «$1,234.50». Sin dato: «—». */
export function dinero(valor) {
    if (valor === null || valor === undefined) {
        return "—";
    }
    return new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(valor);
}

/** 66.7 → «66.7 %». Sin con qué comparar (``null``): «—», nunca «0 %». */
export function porcentaje(valor) {
    if (valor === null || valor === undefined) {
        return "—";
    }
    return `${new Intl.NumberFormat("en-US", { maximumFractionDigits: 1 }).format(valor)} %`;
}

/** Un cambio con su signo: 233.3 → «+233.3 %»; −12 → «−12 %». */
export function cambio(valor) {
    if (valor === null || valor === undefined) {
        return "—";
    }
    const texto = porcentaje(Math.abs(valor));
    return valor > 0 ? `+${texto}` : valor < 0 ? `−${texto}` : texto;
}

/** Cuántas horas, escrito corto: 2.5 → «2.5 h». */
export function horas(valor) {
    return `${new Intl.NumberFormat("en-US", { maximumFractionDigits: 1 }).format(valor || 0)} h`;
}

/** El ancho de una barra (0–100) frente al máximo; una barra con algo nunca desaparece (mínimo 2). */
export function ancho(valor, maximo) {
    if (!maximo || !valor || valor <= 0) {
        return 0;
    }
    return Math.max(2, Math.min(100, Math.round((100 * valor) / maximo)));
}

/** El monto de un campo de texto («12.50», «12,50», «$ 12») en dólares, o ``null`` si no es un número válido. */
export function montoEscrito(texto) {
    const limpio = String(texto ?? "").replace(/[$\s]/g, "").replace(",", ".");
    if (!/^\d+(\.\d{1,2})?$/.test(limpio)) {
        return null;
    }
    const valor = Number(limpio);
    return valor > 0 ? valor : null;
}

/** El texto de lo que cambió entre «antes» y «con» una cifra de dinero: «+233.3 %» o, sin con qué comparar, vacío. */
export function sube(valor) {
    return valor === null || valor === undefined ? "" : valor > 0 ? "sube" : valor < 0 ? "baja" : "igual";
}
