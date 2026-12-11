/**
 * «Día por día» del Resumen de Juan: un gráfico de barras (HTML y CSS, sin librerías) y, debajo, la misma información en
 * una tabla con totales. Una sola métrica por gráfico, un solo eje y un solo azul (el de la marca). Las cifras las arma
 * el servidor (``dcasa.juan.panel.serie_por_dia``); aquí solo se dibujan.
 *
 * Accesible: la tabla trae todos los datos (el gráfico no es la única forma de leerlos); el gráfico se recorre con las
 * flechas y cada barra se anuncia con su día y su valor.
 */
import { Component, onMounted, onWillUnmount, onWillUpdateProps, useRef, useState } from "@odoo/owl";
import { dolares, numero } from "./utilidades";

/** Cuánto ancho necesita cada rótulo del eje de abajo, en píxeles (si no caben todos, se rotula uno de cada tantos). */
const ANCHO_POR_ETIQUETA = 34;
/** La mitad del ancho más grande del globo con el valor (en píxeles). */
const MEDIO_GLOBO = 125;

/**
 * Una escala «redonda» para el eje: el tope y las marcas (de cero al tope). Las cantidades van de uno en uno como mínimo.
 * Sin datos (todo en cero), una escala corta de cero a cuatro.
 */
export function escala(maximo, esDinero = false, intervalos = 4) {
    if (!(maximo > 0)) {
        return { tope: intervalos, marcas: [0, intervalos / 2, intervalos] };
    }
    const bruto = maximo / intervalos;
    const exponente = Math.floor(Math.log10(bruto));
    const base = bruto / 10 ** exponente;
    let paso = [1, 2, 5, 10].find((m) => base <= m + 1e-9) * 10 ** exponente;
    if (!esDinero && paso < 1) {
        paso = 1;
    }
    const cuantos = Math.ceil(maximo / paso - 1e-9);
    const marcas = Array.from({ length: cuantos + 1 }, (_x, i) => Math.round(i * paso * 1e6) / 1e6);
    return { tope: marcas[marcas.length - 1], marcas };
}

/** 1200 → «1,200»; 12500 → «12.5K» (en el eje, compacto desde 10,000). */
export function marcaDelEje(valor, esDinero) {
    const compacto = valor >= 10000
        ? `${new Intl.NumberFormat("en-US", { maximumFractionDigits: 1 }).format(valor / 1000)}K`
        : new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 }).format(valor);
    return esDinero ? `$${compacto}` : compacto;
}

/** El número de los días y, el 1 y la primera barra, también el mes («1 nov»): para el eje de abajo. */
export function etiquetaDelEje(fila, indice, agrupado) {
    if (agrupado === "mes") {
        return fila.etiqueta;
    }
    const dia = fila.fecha.split("-")[2];
    const numeroDelDia = String(Number(dia));
    if (indice === 0 || dia === "01") {
        const corto = new Intl.DateTimeFormat("es-PA", { month: "short", timeZone: "UTC" }).format(new Date(`${fila.fecha}T00:00:00Z`));
        return `${numeroDelDia} ${corto.replace(".", "")}`;
    }
    return numeroDelDia;
}

export class SerieDelResumen extends Component {
    static template = "dcasa_conversaciones.SerieDelResumen";
    static props = ["*"];

    setup() {
        this.numero = numero;
        this.refArea = useRef("area");
        this.state = useState({ metrica: "mensajes", marcado: null, ancho: 640 });
        this.observador = null;
        onMounted(() => {
            const area = this.refArea.el;
            if (area && typeof ResizeObserver !== "undefined") {
                this.observador = new ResizeObserver(() => {
                    this.state.ancho = area.clientWidth || this.state.ancho;
                });
                this.observador.observe(area);
            }
            this.state.ancho = area?.clientWidth || this.state.ancho;
        });
        onWillUnmount(() => this.observador?.disconnect());
        // Otro periodo, otras barras: la que estaba marcada ya no es la misma.
        onWillUpdateProps(() => {
            this.state.marcado = null;
        });
    }

    get serie() {
        return this.props.serie;
    }

    get metricas() {
        return this.serie.metricas;
    }

    /** La métrica que se ve (si la elegida ya no existe, p. ej. la de la Zona, la primera). */
    get metrica() {
        return this.metricas.find((m) => m.clave === this.state.metrica) || this.metricas[0];
    }

    get esDinero() {
        return this.metrica.tipo === "dinero";
    }

    get filas() {
        return this.serie.filas;
    }

    /** Las columnas de la tabla (la de la Zona solo si quien mira es de Gerencia). */
    get columnas() {
        const todas = [
            { clave: "mensajes", nombre: "Mensajes" },
            { clave: "mensajes_recibidos", nombre: "Recibidos" },
            { clave: "mensajes_enviados", nombre: "Enviados" },
            { clave: "clientes_unicos", nombre: "Clientes únicos", una_vez: true },
            { clave: "resueltas_sin_humano", nombre: "Resueltas sin una persona", una_vez: true },
            { clave: "facturado_asistente", nombre: "Facturado por el asistente", dinero: true },
            { clave: "facturado_zona", nombre: "Facturado por la Zona", dinero: true },
            { clave: "facturado_total", nombre: "Total facturado", dinero: true },
        ];
        return todas.filter((c) => c.clave !== "facturado_zona" || this.serie.zona_visible);
    }

    celda(columna, valor) {
        return columna.dinero ? dolares(valor ?? 0) : numero(valor ?? 0);
    }

    valorDe(fila) {
        return fila[this.metrica.clave] ?? 0;
    }

    formato(valor) {
        return this.esDinero ? dolares(valor) : numero(valor);
    }

    get maximo() {
        return Math.max(0, ...this.filas.map((f) => this.valorDe(f)));
    }

    get escala() {
        return escala(this.maximo, this.esDinero);
    }

    get marcas() {
        const { tope, marcas } = this.escala;
        return marcas.map((valor) => ({ valor, texto: marcaDelEje(valor, this.esDinero), abajo: (valor / tope) * 100 }));
    }

    /** Altura de cada barra en %, o ``null`` si vale cero (se dibuja una rayita gris: el día existe y valió cero). */
    alturaDe(fila) {
        const valor = this.valorDe(fila);
        return valor > 0 ? Math.max((valor / this.escala.tope) * 100, 1.5) : null;
    }

    get cadaCuantas() {
        const caben = Math.max(1, Math.floor(this.state.ancho / ANCHO_POR_ETIQUETA));
        return Math.max(1, Math.ceil(this.filas.length / caben));
    }

    /** El rótulo del eje de abajo: solo cada cierto número de barras, para que no se encimen. */
    textoDelEje(indice) {
        return indice % this.cadaCuantas === 0 ? etiquetaDelEje(this.filas[indice], indice, this.serie.agrupado) : "";
    }

    get titulo() {
        return `${this.metrica.nombre} por ${this.serie.agrupado === "mes" ? "mes" : "día"}`;
    }

    get masAlto() {
        const maximo = this.maximo;
        if (!(maximo > 0)) {
            return null;
        }
        const fila = this.filas.find((f) => this.valorDe(f) === maximo);
        return { nombre: fila.nombre, valor: this.formato(maximo) };
    }

    get resumenParaLectores() {
        const mas = this.masAlto;
        return `${this.titulo}, ${this.serie.periodo_nombre}. ${mas ? `El valor más alto: ${mas.valor}, ${mas.nombre}.` : "Todo en cero."} `
            + "Con las flechas recorres cada barra; abajo está la misma información en una tabla.";
    }

    get fila() {
        return this.state.marcado === null ? null : this.filas[this.state.marcado];
    }

    get textoMarcado() {
        const f = this.fila;
        return f ? `${f.nombre}: ${this.formato(this.valorDe(f))}` : "";
    }

    get detalleDelMarcado() {
        const f = this.fila;
        if (f && this.metrica.clave === "mensajes") {
            return `${numero(f.mensajes_recibidos)} recibidos · ${numero(f.mensajes_enviados)} enviados`;
        }
        return "";
    }

    /** Dónde va el globo: sobre la barra, y pegado al borde si la barra está en una punta (para que no se corte). */
    get estiloDelGlobo() {
        const indice = this.state.marcado;
        const fila = this.fila;
        if (!fila) {
            return "";
        }
        const alto = this.alturaDe(fila) || 0;
        return `left:${((indice + 0.5) / this.filas.length) * 100}%;bottom:${Math.min(alto + 3, 70)}%`;
    }

    /** El globo mide hasta ~240 px: si centrado en la barra se saldría por un lado, se pega a ese lado. */
    get ladoDelGlobo() {
        const i = this.state.marcado;
        if (i === null) {
            return "";
        }
        const x = ((i + 0.5) / this.filas.length) * this.state.ancho;
        return x < MEDIO_GLOBO ? "o_izq" : this.state.ancho - x < MEDIO_GLOBO ? "o_der" : "";
    }

    elegirMetrica(clave) {
        this.state.metrica = clave;
    }

    marcarEn(evento) {
        const caja = this.refArea.el?.getBoundingClientRect();
        if (!caja || !caja.width) {
            return;
        }
        const indice = Math.floor(((evento.clientX - caja.left) / caja.width) * this.filas.length);
        this.state.marcado = Math.min(this.filas.length - 1, Math.max(0, indice));
    }

    soltar(evento) {
        // Con el dedo la barra se queda marcada hasta tocar otra; con el mouse, al salir.
        if (evento.pointerType === "mouse") {
            this.state.marcado = null;
        }
    }

    teclas(evento) {
        const n = this.filas.length;
        const actual = this.state.marcado;
        const destinos = {
            ArrowRight: actual === null ? 0 : Math.min(n - 1, actual + 1),
            ArrowLeft: actual === null ? n - 1 : Math.max(0, actual - 1),
            Home: 0,
            End: n - 1,
        };
        if (evento.key === "Escape") {
            this.state.marcado = null;
        } else if (evento.key in destinos) {
            evento.preventDefault();
            this.state.marcado = destinos[evento.key];
        }
    }
}
