/**
 * Atender a un socio (Socios › Atender a un socio).
 *
 * La vendedora, con el cliente enfrente, escribe su celular y ve en una tarjeta quién es y cómo está su cuenta. Desde
 * ahí lo afilia, le da acceso (un enlace de un solo uso con el que EL CLIENTE elige su PIN: nadie del equipo lo ve ni
 * lo elige; va a su correo verificado, y el WhatsApp y el código para dictarlo son solo de Gerencia: con ellos el
 * enlace o el código vuelven a quien atiende), lo desbloquea,
 * le reenvía la verificación del correo o abre «Ajustar puntos» (el asistente de siempre, solo de Gerencia). Gerencia
 * además le cambia el celular cuando cambió de número.
 *
 * La pantalla no decide nada: cada botón le pide la acción al servidor (controllers/atender.py), que exige el permiso,
 * la hace, deja la nota en la ficha y devuelve la tarjeta al día.
 */
import { Component, onMounted, useRef, useState } from "@odoo/owl";
import { browser } from "@web/core/browser/browser";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { Dialog } from "@web/core/dialog/dialog";
import { rpc } from "@web/core/network/rpc";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

const RUTA = "/dcasa/socios/atender/";
const SIN_RED = "No pudimos hablar con el servidor. Revisa tu conexión y vuelve a intentar.";

/** Pide una acción al servidor. Siempre devuelve un objeto con `ok`; nunca lanza. */
export async function pedir(accion, datos = {}) {
    try {
        return (await rpc(RUTA + accion, datos)) || { ok: false, error: SIN_RED };
    } catch (error) {
        return { ok: false, error: error?.data?.message || SIN_RED };
    }
}

/** Qué le conviene hacer a la vendedora con esta ficha, en una frase. */
export function consejo(ficha) {
    if (ficha.archivada) {
        return "Esta ficha está archivada. Pídele a Gerencia que la reactive.";
    }
    if (ficha.suspendido) {
        return "Está suspendido: no suma ni usa puntos. Solo Gerencia lo reactiva, desde su ficha.";
    }
    if (!ficha.en_programa) {
        return "Todavía no está en el programa. Afílialo y después dale acceso para que elija su PIN.";
    }
    if (ficha.llave === "otra") {
        return `Ojo: en el programa esta persona entra con otro celular (${ficha.celular_fmt}).`;
    }
    if (ficha.llave === "ninguna") {
        return "Le falta su celular del programa. Escríbelo en su ficha (pestaña «Socio D'CASA») y vuelve a buscarlo.";
    }
    if (ficha.acceso_pendiente) {
        const que = ficha.acceso_pendiente.tipo === "codigo" ? "un código" : "un enlace";
        return `Ya tiene ${que} pendiente para elegir su PIN (le queda ${ficha.acceso_pendiente.falta}). `
            + "Si le das otro, ese deja de servir.";
    }
    if (!ficha.tiene_pin) {
        return "Tiene su ficha, pero nunca ha entrado a ver sus puntos. Dale acceso para que elija su PIN.";
    }
    if (ficha.bloqueada) {
        return `Su cuenta se bloqueó por escribir mal el PIN (le queda ${ficha.bloqueada_falta}). Desbloquéala o, si `
            + "no recuerda su PIN, restablécelo: eso también quita el bloqueo.";
    }
    return "Su cuenta está bien. Si olvidó su PIN, usa «Restablecer PIN».";
}

/** ¿Se le puede dar acceso? Si no, por qué (el servidor lo vuelve a comprobar). */
export function porQueNoAcceso(ficha) {
    if (ficha.archivada) { return "La ficha está archivada."; }
    if (ficha.suspendido) { return "Está suspendido."; }
    if (!ficha.en_programa) { return "Primero afílialo."; }
    if (ficha.llave === "ninguna") { return "Le falta su celular del programa."; }
    return "";
}

// ------------------------------------------------------------------------------------------------ Dar acceso

/** «¿Cómo se lo mandas?»: WhatsApp, correo o un código para dictarlo. El PIN lo elige el cliente. */
export class DarAcceso extends Component {
    static template = "dcasa_socios.DarAcceso";
    static components = { Dialog };
    static props = {
        ficha: Object,
        correosActivos: Boolean,
        puedeWhatsapp: Boolean,
        puedeCodigo: Boolean,
        minutosEnlace: Number,
        minutosCodigo: Number,
        alCambiar: Function,
        close: Function,
    };

    setup() {
        this.state = useState({ enviando: "", error: "", hecho: null });
    }

    get titulo() {
        const que = this.props.ficha.tiene_pin ? "Restablecer el PIN de" : "Dar acceso a";
        return `${que} ${this.props.ficha.nombre}`;
    }

    /** Por qué no se puede por correo, o "" si sí. */
    get sinCorreo() {
        if (!this.props.ficha.correo) { return "No tiene correo en su ficha."; }
        if (!this.props.ficha.correo_verificado) {
            return "Su correo no está verificado: si estuviera mal escrito, le llegaría a otra persona.";
        }
        if (!this.props.correosActivos) { return "Ahora no están saliendo los correos a clientes."; }
        return "";
    }

    get qr() {
        return "/report/barcode/?barcode_type=QR&width=200&height=200&value="
            + encodeURIComponent(this.state.hecho.donde);
    }

    async elegir(canal) {
        if (this.state.enviando) { return; }
        this.state.enviando = canal;
        this.state.error = "";
        const respuesta = await pedir("acceso", { partner_id: this.props.ficha.id, canal });
        this.state.enviando = "";
        if (!respuesta.ok) {
            this.state.error = respuesta.error;
            return;
        }
        this.state.hecho = respuesta;
        if (canal === "whatsapp") {
            // Si el navegador no deja abrir la pestaña, el botón «Abrir WhatsApp» queda en la ventana.
            browser.open(respuesta.url, "_blank", "noopener");
        }
        this.props.alCambiar();
    }

    otraVez() {
        this.state.hecho = null;
        this.state.error = "";
    }
}

// ------------------------------------------------------------------------------------------------ La pantalla

export class AtenderSocio extends Component {
    static template = "dcasa_socios.Atender";
    static props = ["*"];

    setup() {
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.orm = useService("orm");
        this.celular = useRef("celular");
        this.state = useState({
            celular: "", nombre: "", buscando: false, ocupada: 0, error: "", resultado: null, ayudaAjuste: 0,
            cambiaCelular: 0, celularNuevo: "",
        });
        this.consulta = null;   // lo último que se buscó, para refrescar la tarjeta después de cada acción
        onMounted(() => {
            const fichaId = this.props.action?.context?.dcasa_atender_partner_id;
            if (fichaId) {
                this.consultar({ partner_id: fichaId });
            } else {
                this.celular.el?.focus();
            }
        });
    }

    // --- Buscar ----------------------------------------------------------------------------------------------------
    async buscar() {
        const celular = this.state.celular.trim();
        if (!celular) {
            this.state.error = "Escribe el celular del cliente.";
            this.celular.el?.focus();
            return;
        }
        await this.consultar({ celular });
    }

    async consultar(consulta) {
        this.state.buscando = true;
        this.state.error = "";
        const respuesta = await pedir("buscar", consulta);
        this.state.buscando = false;
        this.mostrar(respuesta, consulta);
    }

    /** Pinta lo que contestó el servidor (una búsqueda o el resultado de una acción). */
    mostrar(respuesta, consulta) {
        if (!respuesta.ok) {
            this.state.error = respuesta.error;
            return false;
        }
        this.consulta = consulta || this.consulta;
        this.state.resultado = respuesta;
        this.state.ayudaAjuste = 0;
        this.state.cambiaCelular = 0;
        this.state.celularNuevo = "";
        if (respuesta.celular_fmt && !this.state.celular.trim()) {
            this.state.celular = respuesta.celular_fmt;
        }
        return true;
    }

    /** Vuelve a pedir lo último que se buscó: así, si había dos fichas con el celular, se refrescan las dos. */
    async refrescar() {
        if (this.consulta) {
            this.mostrar(await pedir("buscar", this.consulta));
        }
    }

    get resultado() {
        return this.state.resultado;
    }

    get permisos() {
        return this.resultado?.permisos || {};
    }

    consejo(ficha) {
        return consejo(ficha);
    }

    porQueNoAcceso(ficha) {
        return porQueNoAcceso(ficha);
    }

    // --- Acciones --------------------------------------------------------------------------------------------------
    preguntar(titulo, texto, si, alConfirmar) {
        this.dialog.add(ConfirmationDialog, {
            title: titulo, body: texto, confirmLabel: si, cancelLabel: "No, volver",
            confirm: alConfirmar, cancel: () => {},
        });
    }

    async hacer(ficha, accion, datos, listo) {
        if (this.state.ocupada) { return; }
        this.state.ocupada = ficha ? ficha.id : -1;
        this.state.error = "";
        const respuesta = await pedir(accion, datos);
        this.state.ocupada = 0;
        if (!respuesta.ok) {
            this.state.error = respuesta.error;
            return;
        }
        await this.refrescar();
        this.notification.add(typeof listo === "function" ? listo(respuesta) : listo, { type: "success" });
    }

    afiliar(ficha) {
        this.preguntar(
            `¿Afiliar a ${ficha.nombre}?`,
            "Le abrimos su ficha de socio con su código. Desde hoy, sus compras pagadas le suman puntos. Para que entre a "
            + "verlos, después dale acceso. Queda anotado en su ficha con tu nombre.",
            "Sí, afiliar",
            () => this.hacer(ficha, "afiliar", { partner_id: ficha.id }, `${ficha.nombre} ya está en el programa.`),
        );
    }

    afiliarNuevo() {
        const nombre = this.state.nombre.trim();
        if (nombre.length < 3) {
            this.state.error = "Escribe el nombre y el apellido del cliente.";
            return;
        }
        const celular = this.resultado.celular_fmt;
        this.preguntar(
            `¿Crear la ficha de ${nombre}?`,
            `Se crea su ficha con el celular ${celular} y queda en el programa de socios. Revisa con el cliente que el `
            + "nombre y el celular estén bien escritos. Queda anotado con tu nombre.",
            "Sí, crear y afiliar",
            async () => {
                this.consulta = { celular: this.resultado.celular };
                await this.hacer(null, "afiliar", { nombre, celular: this.resultado.celular },
                                 `${nombre} ya tiene su ficha y está en el programa.`);
                this.state.nombre = "";
            },
        );
    }

    darAcceso(ficha) {
        this.dialog.add(DarAcceso, {
            ficha,
            correosActivos: Boolean(this.resultado.correos_activos),
            puedeWhatsapp: Boolean(this.permisos.whatsapp),
            puedeCodigo: Boolean(this.permisos.codigo),
            minutosEnlace: this.resultado.minutos_enlace,
            minutosCodigo: this.resultado.minutos_codigo,
            alCambiar: () => this.refrescar(),
        });
    }

    desbloquear(ficha) {
        this.preguntar(
            `¿Desbloquear la cuenta de ${ficha.nombre}?`,
            "Se bloqueó por escribir mal el PIN varias veces. Al desbloquearla puede volver a intentar ya mismo. Si no "
            + "recuerda su PIN, mejor usa «Restablecer PIN». Queda anotado en su ficha con tu nombre.",
            "Sí, desbloquear",
            () => this.hacer(ficha, "desbloquear", { partner_id: ficha.id }, "Listo: ya puede volver a intentar."),
        );
    }

    verificar(ficha) {
        this.preguntar(
            "¿Reenviar el correo de verificación?",
            `Le llega a ${ficha.correo} un enlace. Cuando lo abre, su correo queda verificado. Nadie del equipo lo puede `
            + "marcar por él.",
            "Sí, reenviar",
            () => this.hacer(ficha, "verificar", { partner_id: ficha.id },
                             `Enviado a ${ficha.correo}. Que revise también la carpeta de spam.`),
        );
    }

    /** El cliente cambió de número (solo Gerencia): se abre el renglón para escribir el nuevo. */
    abrirCambioDeCelular(ficha) {
        this.state.cambiaCelular = this.state.cambiaCelular === ficha.id ? 0 : ficha.id;
        this.state.celularNuevo = "";
    }

    cambiarCelular(ficha) {
        const nuevo = this.state.celularNuevo.trim();
        if (!nuevo) {
            this.state.error = "Escribe el celular nuevo del cliente.";
            return;
        }
        this.preguntar(
            `¿Cambiar el celular de ${ficha.nombre}?`,
            `Desde ahora entra a su cuenta con el ${nuevo} y su PIN de siempre. Hazlo solo con la persona enfrente y su `
            + `cédula a la vista. Queda anotado en su ficha con tu nombre y el celular de antes (${ficha.celular_fmt || "ninguno"}).`,
            "Sí, cambiar",
            async () => {
                this.consulta = { partner_id: ficha.id };
                await this.hacer(ficha, "celular", { partner_id: ficha.id, celular: nuevo },
                                 `Listo: ${ficha.nombre} entra ahora con el ${nuevo}.`);
            },
        );
    }

    /** «Ajustar puntos» es el asistente de siempre, solo de Gerencia; a quien no lo es se le dice cómo pedirlo. */
    async ajustar(ficha) {
        if (!this.permisos.ajustar) {
            this.state.ayudaAjuste = this.state.ayudaAjuste === ficha.id ? 0 : ficha.id;
            return;
        }
        this.state.error = "";
        try {
            const accion = await this.orm.call("res.partner", "action_dcasa_ajustar", [[ficha.id]]);
            await this.action.doAction(accion, { onClose: () => this.refrescar() });
        } catch (error) {
            this.state.error = error?.data?.message || SIN_RED;
        }
    }

    textoParaGerencia(ficha) {
        return `Gerencia: por favor ajustar los puntos de ${ficha.nombre} (celular ${ficha.celular_fmt || "sin celular"}`
            + `${ficha.codigo ? ", socio " + ficha.codigo : ""}). Puntos a sumar o restar: ____. Motivo: ____.`;
    }

    async copiarPedido(ficha) {
        try {
            await browser.navigator.clipboard.writeText(this.textoParaGerencia(ficha));
            this.notification.add("Copiado. Pégalo en el mensaje para Gerencia y completa los puntos y el motivo.",
                                  { type: "success" });
        } catch {
            this.notification.add("No se pudo copiar. Escríbele a Gerencia el nombre, el celular, los puntos y el motivo.",
                                  { type: "warning" });
        }
    }

    verFicha(ficha) {
        this.action.doAction({
            type: "ir.actions.act_window", res_model: "res.partner", res_id: ficha.id,
            views: [[false, "form"]], target: "current",
        });
    }
}

registry.category("actions").add("dcasa_socios.atender", AtenderSocio);
