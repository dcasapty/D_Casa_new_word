/**
 * Lo que la pantalla recuerda en este navegador: el sonido (localStorage; los filtros ya no se recuerdan) y el mensaje que alguien está
 * escribiendo a cada cliente (sessionStorage, para que no se pierda si se recarga o se sale sin querer).
 *
 * Todo va en ``try/catch``: en una ventana privada o con los datos del sitio bloqueados el navegador falla al guardar o
 * al leer, y la pantalla tiene que funcionar igual (solo que sin recordar).
 */
const PREFIJO = "dcasa.za.";

function leerDe(almacen, clave, porDefecto) {
    try {
        const crudo = window[almacen].getItem(PREFIJO + clave);
        return crudo === null ? porDefecto : JSON.parse(crudo);
    } catch {
        return porDefecto;
    }
}

function guardarEn(almacen, clave, valor) {
    try {
        if (valor === null || valor === undefined || valor === "") {
            window[almacen].removeItem(PREFIJO + clave);
        } else {
            window[almacen].setItem(PREFIJO + clave, JSON.stringify(valor));
        }
    } catch {
        /* sin almacenamiento: la pantalla funciona igual, sin recordar */
    }
}

/** Una preferencia de esta persona en este navegador (el sonido). */
export const preferencia = {
    leer: (clave, porDefecto = null) => leerDe("localStorage", clave, porDefecto),
    guardar: (clave, valor) => guardarEn("localStorage", clave, valor),
};

/** El mensaje a medio escribir para un cliente (de esta persona, en esta pestaña). */
export const borradores = {
    leer: (usuarioId, casoId) => {
        const texto = leerDe("sessionStorage", `borrador.${usuarioId}.${casoId}`, "");
        return typeof texto === "string" ? texto : "";
    },
    guardar: (usuarioId, casoId, texto) => guardarEn("sessionStorage", `borrador.${usuarioId}.${casoId}`, texto),
    borrar: (usuarioId, casoId) => guardarEn("sessionStorage", `borrador.${usuarioId}.${casoId}`, null),
};
