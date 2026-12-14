/**
 * «Ráfaga»: hasta 20 clientes seguidos, un toque cada uno (``za_rafaga_*``). Un cliente a la vez, a pantalla completa en el
 * celular: «7 de 20», quién es, una línea de contexto, el mensaje sugerido (editable) y tres botones: Enviar, Saltar,
 * Terminar. El servidor pone todos los frenos (botón rojo, candado, guardia de salida) y el LÍMITE POR HORA; aquí solo se
 * muestra lo que dice, con sus mismas palabras:
 *
 *  - Sin tope por hora en Ajustes la ráfaga está APAGADA: es un aviso amable, no un error.
 *  - Con el tope lleno, el aviso dice a qué hora se puede seguir.
 *  - Lo que la persona escribió no se pierde si el envío falla. Si el mensaje no se tocó, sale con su tono (suave, medio,
 *    directo); si lo cambió, sale como «propio».
 */
import { Component, onMounted, useEnv, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { mensajeDeError } from "@dcasa_conversaciones/js/utilidades";
import { CATEGORIA } from "./funciones";
import { plural } from "./formato";
import { MODELO } from "./store";

const NOMBRE_DE_TONO = { suave: "Suave", medio: "Medio", directo: "Directo", propio: "Escrito por ti" };
const MAX_TEXTO = 4000;

export class ZaRafaga extends Component {
    static template = "dcasa_zona_ataque.Rafaga";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.za = useState(useEnv().za);
        this.maxTexto = MAX_TEXTO;
        this.state = useState({
            cargando: true, error: "", errorEnvio: "", datos: null, texto: "", enviando: false, saltando: false,
            terminando: false, resumen: null, enviadosAhora: 0, saltadosAhora: 0, ultimoEnvio: "",
        });
        onMounted(() => this.siguiente());
    }

    // ------------------------------------------------------------------
    // Lo que se deduce
    // ------------------------------------------------------------------

    get datos() {
        return this.state.datos;
    }

    get caso() {
        return this.datos?.caso || null;
    }

    get sugerido() {
        return this.datos?.sugerido || null;
    }

    get tanda() {
        return this.datos?.tanda || null;
    }

    get hora() {
        return this.datos?.hora || null;
    }

    /** «7 de 20»: el cliente que se está viendo es el siguiente de los que ya salieron. */
    get posicion() {
        const tanda = this.tanda;
        return tanda ? Math.min(tanda.enviados + 1, tanda.maximo) + " de " + tanda.maximo : "";
    }

    /** El tono con el que saldría ahora: el de la versión si no se tocó el texto; «propio» si se escribió o se cambió. */
    get tono() {
        const sugerido = this.sugerido;
        if (sugerido?.ok && sugerido.texto && this.state.texto === sugerido.texto) {
            return sugerido.tono;
        }
        return "propio";
    }

    /** «Llevas 1 enviado y 2 saltados.» */
    get cuenta() {
        const s = this.state;
        const partes = [plural(s.enviadosAhora, "enviado", "enviados")];
        if (s.saltadosAhora) {
            partes.push(plural(s.saltadosAhora, "saltado", "saltados"));
        }
        return "Llevas " + partes.join(" y ") + ".";
    }

    get nombreDelTono() {
        return NOMBRE_DE_TONO[this.tono] || this.tono;
    }

    /** Lo último que dijo el cliente (o lo último de la charla), en una línea. */
    get contexto() {
        const mensajes = this.datos?.contexto || [];
        const ultimo = mensajes[mensajes.length - 1];
        if (!ultimo) {
            return "";
        }
        const quien = ultimo.autor === "cliente" ? "Te dijo" : "Le dijeron";
        const texto = (ultimo.texto || "").replace(/\s+/g, " ").trim();
        return texto ? quien + ": «" + (texto.length > 140 ? texto.slice(0, 139) + "…" : texto) + "»" : "";
    }

    /** ¿Hay un cliente al que se le puede mandar algo ahora? */
    get hayCliente() {
        const d = this.datos;
        return !!d && d.activa && !d.pausada && !!d.caso;
    }

    get hayTexto() {
        return !!this.state.texto.trim();
    }

    get puedeEnviar() {
        return this.hayCliente && this.hayTexto && !this.state.enviando && !this.state.saltando && !this.state.terminando;
    }

    get ocupado() {
        const s = this.state;
        return s.enviando || s.saltando || s.terminando;
    }

    /** Por qué no hay a quién mandarle: el aviso del servidor, con sus palabras. */
    get aviso() {
        return this.datos?.aviso || "";
    }

    get titularDelAviso() {
        const d = this.datos;
        if (!d) {
            return "";
        }
        if (!d.activa) {
            return "La ráfaga está apagada";
        }
        if (d.pausada) {
            return "La Zona está en pausa";
        }
        return d.hora && d.hora.tope && !d.hora.quedan ? "Llegaste al tope de esta hora" : "No hay nadie por ahora";
    }

    // ------------------------------------------------------------------
    // El siguiente cliente
    // ------------------------------------------------------------------

    async siguiente() {
        const s = this.state;
        s.cargando = true;
        s.error = "";
        s.errorEnvio = "";
        try {
            const datos = await this.orm.call(MODELO, "za_rafaga_siguiente", []);
            s.datos = datos;
            s.texto = datos.sugerido && datos.sugerido.ok ? datos.sugerido.texto : "";
        } catch (error) {
            s.error = mensajeDeError(error);
        } finally {
            s.cargando = false;
        }
    }

    alEscribir(ev) {
        this.state.texto = ev.target.value;
        this.state.errorEnvio = "";
    }

    /** Un toque: manda lo que está en la caja (tal como está) y trae al siguiente. */
    async enviar() {
        const s = this.state;
        if (!this.puedeEnviar) {
            return;
        }
        s.enviando = true;
        s.errorEnvio = "";
        try {
            const r = await this.orm.call(MODELO, "za_rafaga_enviar", [this.caso.id, s.texto.trim(), this.tono]);
            if (!r.ya_estaba) {
                s.enviadosAhora++;
            }
            s.ultimoEnvio = r.ya_estaba ? "Ese mensaje ya había salido: no se mandó otra vez."
                : (r.programado ? "Quedó programado." : "Enviado.") + (r.aviso_guardia ? " " + r.aviso_guardia : "");
            this.za.cargarEsfuerzo();
            if (r.tanda && r.tanda.terminada && r.tanda.enviados >= r.tanda.maximo) {
                s.resumen = { enviados: r.tanda.enviados, saltados: r.tanda.saltados, completa: true };
                s.datos = { ...s.datos, tanda: r.tanda, hora: r.hora || s.datos.hora, caso: null, sugerido: null };
                await this.props.alCambiarLaCola();
                return;
            }
            await this.siguiente();
        } catch (error) {
            s.errorEnvio = mensajeDeError(error);
        } finally {
            s.enviando = false;
        }
    }

    async saltar() {
        const s = this.state;
        if (!this.hayCliente || this.ocupado) {
            return;
        }
        s.saltando = true;
        s.errorEnvio = "";
        try {
            await this.orm.call(MODELO, "za_rafaga_saltar", [this.caso.id]);
            s.saltadosAhora++;
            s.ultimoEnvio = "";
            await this.siguiente();
        } catch (error) {
            s.errorEnvio = mensajeDeError(error);
        } finally {
            s.saltando = false;
        }
    }

    async terminar() {
        const s = this.state;
        if (this.ocupado) {
            return;
        }
        s.terminando = true;
        s.errorEnvio = "";
        try {
            const tanda = await this.orm.call(MODELO, "za_rafaga_terminar", []);
            s.resumen = { enviados: tanda.enviados, saltados: tanda.saltados, completa: false };
            await this.props.alCambiarLaCola();
        } catch (error) {
            s.errorEnvio = mensajeDeError(error);
        } finally {
            s.terminando = false;
        }
    }

    /** Su chat completo (cierra la ráfaga y abre al cliente). */
    verChat() {
        if (this.caso) {
            this.za.abrir(this.caso.id);
        }
    }

    plural(n, uno, varios) {
        return plural(n, uno, varios);
    }

    otraTanda() {
        this.state.resumen = null;
        this.state.enviadosAhora = 0;
        this.state.saltadosAhora = 0;
        this.state.ultimoEnvio = "";
        return this.siguiente();
    }
}

registry.category(CATEGORIA).add("rafaga", { Componente: ZaRafaga });
