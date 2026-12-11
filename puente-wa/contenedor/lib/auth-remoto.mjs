// @ts-check
// El equivalente de `useMultiFileAuthState` de Baileys, pero contra el Worker.
//
// Baileys guarda dos cosas: `creds`, que es la identidad del dispositivo vinculado,
// y las llaves de sesión de Signal. Mientras `creds` sobreviva, no hay QR nuevo —
// y eso es lo que hace viable este canal.
//
// Aquí NO tocan el disco: el disco del contenedor es descartable. Van al Worker,
// que las guarda CIFRADAS en el almacenamiento SQLite del Durable Object (en el
// CRM de origen iban a una base D1; aquí no se crea ningún recurso extra).
//
// El almacén por LOTES no es una optimización: es lo que hace que el canal se
// pueda vincular. Al emparejar, WhatsApp exige subir 812 llaves de un solo uso;
// Baileys las entrega al almacén en UNA llamada y enseguida las relee todas.
// Sirviéndolas de a una son ~1.600 viajes y Baileys corta la operación a los 30 s
// (UPLOAD_TIMEOUT). Se midió en el CRM de origen: de a una, el emparejamiento moría
// a mitad de camino y el teléfono quedaba vinculado a un dispositivo que nunca
// terminó de instalarse. Los valores viajan ya serializados con el replacer de
// Baileys (que sabe convertir sus Buffer); el Worker los guarda como texto.

/**
 * @typedef {(ruta: string, init?: any) => Promise<{ ok: boolean, status: number, text(): Promise<string>, json(): Promise<any> }>} Puente
 */

/** El cuerpo del error, recortado. El Worker explica ahí por qué rechazó. */
/** @param {{ text(): Promise<string> }} r */
async function porQue(r) {
  try {
    return (await r.text()).replace(/\s+/g, " ").slice(0, 300);
  } catch {
    return "";
  }
}

/**
 * El Worker rechazó una ESCRITURA con 409: este contenedor ya no es el vigente (arrancó otro con una época
 * más nueva). No se arregla reintentando: hay que soltar el socket y salir, o los dos se pelean el número.
 */
export class EscritorObsoleto extends Error {
  /** @param {string} detalle */
  constructor(detalle) {
    super(`escritor obsoleto: ${detalle}`);
    this.name = "EscritorObsoleto";
    this.code = "ESCRITOR_OBSOLETO";
  }
}

/**
 * Esperas entre reintentos de una llamada al almacén. El Worker deja de contestar unos segundos cada vez que
 * se despliega o su Durable Object se reinicia; sin reintentar, una credencial que cambió justo entonces no
 * se guardaba nunca (y tras el siguiente reinicio la sesión arrancaba con datos viejos).
 */
export const ESPERAS_KV_MS = [300, 1200];

/**
 * Las esperas entre intentos de una ESCRITURA de la sesión (credenciales o llaves): 0, 1, 3 y 6 s. Diez segundos en total,
 * lo que tarda en pasar un tropiezo de red o un despliegue del Worker. Si después de eso no se guardó, no se sigue como si
 * nada: la memoria y lo guardado ya no coinciden (ver `alFallarEscritura`). Las lecturas usan las `ESPERAS_KV_MS` de arriba.
 */
export const ESPERAS_ESCRITURA_MS = [0, 1000, 3000, 6000];

/** @typedef {"llaves" | "creds" | "sesion"} TipoEscritura */

/**
 * Cliente del almacén remoto de claves.
 * @param {Puente} puente
 * @param {{ reviver: any, replacer: any }} BufferJSON
 * @param {{
 *   dormir?: (ms: number) => Promise<void>,
 *   alObsoleto?: (e: EscritorObsoleto) => void,
 *   esperas?: number[],
 *   alFallarEscritura?: (e: Error, detalle: { obsoleto: boolean, tipo: TipoEscritura }) => void,
 * }} [opciones]
 *
 * Las ESCRITURAS se reintentan y, si al final no se guardaron, avisan por `alFallarEscritura` («conectado pero sordo»):
 * Baileys ya avanzó en memoria lo que no quedó guardado, y un contenedor que sigue así descifra con unas llaves y guarda
 * otras (a los 5 min, cuando vence la caché de llaves de Baileys, relee las viejas y deja de poder abrir mensajes). El núcleo
 * decide qué hacer según `tipo`:
 *   · `llaves`: un lote de llaves de Signal. Es un CAMBIO: si se pierde, se perdió (el siguiente no lo repite).
 *   · `creds`: las credenciales. Se guardan ENTERAS cada vez: la próxima escritura que llegue lo arregla sola.
 *   · `sesion`: borrar la sesión al desvincular (lo de memoria se descarta igual).
 */
export function crearClienteKv(puente, BufferJSON, opciones = {}) {
  const dormir = opciones.dormir ?? ((/** @type {number} */ ms) => new Promise((r) => setTimeout(r, ms)));
  const esperasEscritura = opciones.esperas ?? ESPERAS_ESCRITURA_MS;
  /**
   * Lotes de llaves que no se pudieron guardar (tras reintentar) desde que arrancó. El envío los mira (lib/envio.mjs):
   * Baileys guarda las llaves de un mensaje DESPUÉS de mandarlo, así que si esto sube mientras un envío falla, el mensaje
   * probablemente salió.
   */
  let fallosDeLlaves = 0;

  /**
   * Una llamada con reintentos: se repite ante un fallo de red o un 5xx (pasajeros). Un 4xx es definitivo,
   * y un 409 al escribir es «escritor obsoleto».
   * Las ESCRITURAS (`tipo`) usan `ESPERAS_ESCRITURA_MS` y también reintentan un 408 o un 429; las lecturas, `ESPERAS_KV_MS`.
   * @param {string} nombre @param {string} ruta @param {any} [init] @param {{ escribe?: boolean, admite404?: boolean, tipo?: TipoEscritura }} [o]
   */
  async function llamar(nombre, ruta, init, o = {}) {
    const esperas = o.escribe ? esperasEscritura : ESPERAS_KV_MS;
    /** @param {Error} e @param {boolean} obsoleto */
    const fallo = (e, obsoleto) => {
      if (o.escribe && o.tipo) {
        if (o.tipo === "llaves") fallosDeLlaves += 1;
        try {
          opciones.alFallarEscritura?.(e, { obsoleto, tipo: o.tipo });
        } catch {
          /* avisar nunca rompe al que escribe */
        }
      }
      return e;
    };
    /** @type {unknown} */
    let ultimo = null;
    for (let intento = 0; intento < (o.escribe ? esperas.length : esperas.length + 1); intento++) {
      const espera = o.escribe ? esperas[intento] : intento > 0 ? esperas[intento - 1] : 0;
      if (espera) await dormir(espera);
      /** @type {Awaited<ReturnType<Puente>>} */
      let r;
      try {
        r = await puente(ruta, init);
      } catch (e) {
        ultimo = e;
        continue;
      }
      if (r.ok || (o.admite404 && r.status === 404)) return r;
      const detalle = `${nombre} → ${r.status} · ${await porQue(r)}`;
      if (r.status === 409 && o.escribe) {
        const obsoleto = new EscritorObsoleto(detalle);
        opciones.alObsoleto?.(obsoleto);
        throw fallo(obsoleto, true);
      }
      ultimo = new Error(detalle);
      // Un 4xx es definitivo (cuerpo o token: repetir no lo arregla), salvo «tiempo agotado» (408) y «demasiadas» (429) al escribir.
      if (r.status < 500 && !(o.escribe && (r.status === 408 || r.status === 429))) break;
    }
    throw fallo(ultimo instanceof Error ? ultimo : new Error(`${nombre}: sin respuesta del Worker`), false);
  }

  return {
    /** Cuántos lotes de llaves no se pudieron guardar desde que arrancó el contenedor. */
    get fallosDeLlaves() {
      return fallosDeLlaves;
    },
    async get(/** @type {string} */ clave) {
      const r = await llamar(`kvGet(${clave})`, `/puente/kv?clave=${encodeURIComponent(clave)}`, undefined, { admite404: true });
      if (r.status === 404) return null;
      return JSON.parse(await r.text(), BufferJSON.reviver);
    },
    async set(/** @type {string} */ clave, /** @type {unknown} */ valor) {
      await llamar(
        `kvSet(${clave})`,
        `/puente/kv?clave=${encodeURIComponent(clave)}`,
        { method: "PUT", body: JSON.stringify(valor, BufferJSON.replacer) },
        { escribe: true, tipo: clave === "creds" ? "creds" : "llaves" },
      );
    },
    async del(/** @type {string} */ clave) {
      await llamar(`kvDel(${clave})`, `/puente/kv?clave=${encodeURIComponent(clave)}`, { method: "DELETE" }, { escribe: true, admite404: true, tipo: clave === "creds" ? "creds" : "llaves" });
    },
    async lote(/** @type {{ leer?: string[], escribir?: Record<string, string>, borrar?: string[] }} */ cuerpo) {
      const escribe = Boolean(cuerpo.escribir && Object.keys(cuerpo.escribir).length) || Boolean(cuerpo.borrar?.length);
      const r = await llamar(
        "kvLote",
        "/puente/kv-lote",
        { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(cuerpo) },
        { escribe, tipo: "llaves" },
      );
      return r.json();
    },
    /**
     * Borra la sesión ENTERA (credenciales, sesiones de Signal, pre-keys…). El Worker guarda antes una copia
     * restaurable. Borrar solo `creds` dejaba llaves viejas que el siguiente emparejamiento heredaba.
     */
    async borrarSesion() {
      const r = await llamar("borrarSesion", "/puente/sesion", { method: "DELETE" }, { escribe: true, tipo: "sesion" });
      return r.json().catch(() => ({}));
    },
  };
}

/** ¿Estas credenciales son de un dispositivo YA vinculado? (Baileys pone `me` al emparejar.) */
/** @param {any} creds */
export function credsVinculadas(creds) {
  return Boolean(creds && typeof creds === "object" && creds.me && creds.me.id);
}

/**
 * Guarda las credenciales EN ORDEN y sin perder ninguna.
 *
 * Antes cada `creds.update` lanzaba su `saveCreds()` «sin esperar»: dos escrituras podían llegar al revés, un
 * fallo se anotaba y se olvidaba, y —lo peor— al escanear el QR WhatsApp pide reconectar (cierre 515) y el
 * puente releía en 1 s unas credenciales que todavía no habían terminado de guardarse: el teléfono quedaba
 * «a medio vincular» o salía otro QR. Aquí hay una sola fila de escrituras, se puede ESPERAR a que termine
 * antes de reconectar, y lo que falló queda marcado para reintentarlo.
 *
 * @param {{ set(clave: string, valor: unknown): Promise<void> }} kv
 * @param {{ alFallar?: (e: unknown) => void }} [opciones]
 */
export function crearGuardadorDeCreds(kv, opciones = {}) {
  /** La referencia VIVA: Baileys la modifica en sitio (`Object.assign`). @type {any} */
  let creds = null;
  /** @type {Promise<void>} */
  let cadena = Promise.resolve();
  /** Hay una escritura en fila que todavía no empezó: llevará también los cambios que lleguen ahora. */
  let enFila = false;
  /** El último intento falló: lo guardado está más viejo que lo de memoria. */
  let sucias = false;

  function guardar() {
    if (!creds || enFila) return cadena;
    enFila = true;
    cadena = cadena.then(async () => {
      enFila = false;
      const actuales = creds;
      if (!actuales) return;
      try {
        await kv.set("creds", actuales);
        sucias = false;
      } catch (e) {
        sucias = true;
        opciones.alFallar?.(e);
      }
    });
    return cadena;
  }

  return {
    /** Toma las credenciales del socket nuevo como las vigentes. @param {any} nuevas */
    adoptar(nuevas) {
      creds = nuevas;
    },
    guardar,
    /** Si el último guardado falló, lo vuelve a intentar (lo llama el vigilante). */
    reintentar() {
      return sucias ? guardar() : cadena;
    },
    /**
     * Espera a que no quede nada por escribir, con tope: un Worker caído no puede colgar la reconexión.
     * @param {number} maxMs
     */
    async esperar(maxMs) {
      /** @type {ReturnType<typeof setTimeout> | undefined} */
      let reloj;
      const tope = new Promise((r) => {
        reloj = setTimeout(r, maxMs);
      });
      try {
        // En bucle: mientras se esperaba pudo entrar otra escritura a la fila.
        let vista;
        do {
          vista = cadena;
          const gano = await Promise.race([vista.then(() => "listo"), tope.then(() => "tope")]);
          if (gano === "tope") return false;
        } while (vista !== cadena);
        return true;
      } finally {
        clearTimeout(reloj);
      }
    },
    /** Tras desvincular: lo de memoria ya no vale y nada pendiente debe volver a escribirse. */
    olvidar() {
      creds = null;
      sucias = false;
    },
    get enMemoria() {
      return creds;
    },
    get sucias() {
      return sucias;
    },
  };
}

/**
 * @param {ReturnType<typeof crearClienteKv>} kv
 * @param {{ BufferJSON: any, initAuthCreds: () => any, proto: any }} baileys
 * @param {{ enMemoria?: any, sucias?: boolean, alEscribir?: (escritas: string[], borradas: string[]) => void }} [previo]
 *   Las credenciales que este proceso ya tenía en memoria. `alEscribir` se entera de cada lote de llaves guardado (solo las
 *   CLAVES, nunca los valores): con eso el /estado cuenta cuántas llaves se escriben y de qué clase (lib/llaves.mjs).
 * @returns {Promise<{ state: any, saveCreds: () => Promise<void>, veniaGuardada: boolean, deMemoria: boolean, vinculada: boolean, esperarEscrituras: (maxMs: number) => Promise<boolean> }>}
 */
export async function crearEstadoRemoto(kv, { BufferJSON, initAuthCreds, proto }, previo = {}) {
  const guardadas = await kv.get("creds");
  // Lo de memoria gana cuando lo guardado va ATRÁS: el teléfono ya vinculó y esa escritura no llegó (la
  // carrera del 515), o el último guardado falló. Hay un solo escritor, así que memoria nunca es más vieja.
  const deMemoria = credsVinculadas(previo.enMemoria) && (!credsVinculadas(guardadas) || previo.sucias === true);
  const creds = deMemoria ? previo.enMemoria : guardadas || initAuthCreds();

  /**
   * Las escrituras de LLAVES en vuelo. Quien apaga el proceso las espera: salir mientras todavía viaja un lote es dejar
   * lo guardado detrás de lo que Baileys ya tiene en memoria (justo lo que deja al puente «conectado pero sordo»).
   * @type {Set<Promise<unknown>>}
   */
  const enVuelo = new Set();
  /** @template T @param {Promise<T>} p @returns {Promise<T>} */
  const seguir = (p) => {
    enVuelo.add(p);
    p.then(
      () => enVuelo.delete(p),
      () => enVuelo.delete(p),
    );
    return p;
  };

  /**
   * Espera a que terminen las escrituras de llaves en vuelo, como mucho `maxMs`. `true` = ya no viaja nada (se guardaron o
   * fallaron); `false` = se acabó el tiempo con algo todavía en camino.
   * @param {number} maxMs
   */
  async function esperarEscrituras(maxMs) {
    const pendientes = [...enVuelo];
    if (pendientes.length === 0) return true;
    /** @type {ReturnType<typeof setTimeout> | undefined} */
    let reloj;
    const tope = new Promise((r) => {
      reloj = setTimeout(() => r(false), maxMs);
    });
    try {
      return /** @type {boolean} */ (await Promise.race([Promise.allSettled(pendientes).then(() => true), tope]));
    } finally {
      clearTimeout(reloj);
    }
  }

  return {
    veniaGuardada: Boolean(guardadas),
    deMemoria,
    esperarEscrituras,
    vinculada: credsVinculadas(creds),
    state: {
      creds,
      keys: {
        // Una sola petición para TODAS las ids. Baileys pide de a cientos.
        get: async (/** @type {string} */ tipo, /** @type {string[]} */ ids) => {
          /** @type {Record<string, any>} */
          const salida = {};
          if (!ids.length) return salida;
          const { valores } = await kv.lote({ leer: ids.map((id) => `${tipo}-${id}`) });
          for (const id of ids) {
            const crudo = valores[`${tipo}-${id}`];
            if (crudo == null) {
              salida[id] = null;
              continue;
            }
            // El reviver de Baileys reconstruye sus Buffer. El Worker devuelve el
            // texto tal como se guardó, sin interpretarlo.
            let valor = JSON.parse(crudo, BufferJSON.reviver);
            // Caso especial documentado por Baileys: esta llave tiene que volver
            // como mensaje de protobuf, no como objeto pelado.
            if (tipo === "app-state-sync-key" && valor) {
              valor = proto.Message.AppStateSyncKeyData.fromObject(valor);
            }
            salida[id] = valor;
          }
          return salida;
        },
        // El lote entero en una petición: es el camino de las 812 llaves del emparejamiento.
        set: (/** @type {Record<string, Record<string, any>>} */ datos) =>
          seguir(
            (async () => {
              /** @type {Record<string, string>} */
              const escribir = {};
              /** @type {string[]} */
              const borrar = [];
              for (const tipo in datos) {
                for (const id in datos[tipo]) {
                  const valor = datos[tipo][id];
                  const clave = `${tipo}-${id}`;
                  if (valor) escribir[clave] = JSON.stringify(valor, BufferJSON.replacer);
                  else borrar.push(clave);
                }
              }
              if (!Object.keys(escribir).length && !borrar.length) return;
              await kv.lote({ escribir, borrar });
              try {
                previo.alEscribir?.(Object.keys(escribir), borrar);
              } catch {
                // Contar es una ayuda: nunca puede romper el guardado de la sesión.
              }
            })(),
          ),
      },
    },
    saveCreds: () => kv.set("creds", creds),
  };
}
