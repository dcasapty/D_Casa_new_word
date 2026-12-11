// Las reglas ESTRICTAS de la guardia de salida (revisión adversarial de la Zona de Ataque, hallazgo A4, 2026-12-06).
//
// Lo que escribe una PERSONA o un AGENTE de IA (`POST /odoo/revisar`) y lo que contesta Juan en modo Zona de Ataque pasa por estas reglas además
// de las de siempre. La guardia de siempre cubría las formas «con número» (un porcentaje con «%», un monto con «$», «mañana», «quedan cinco»);
// un modelo (o una persona con prisa) dice lo mismo con otras palabras: «un veinte por ciento de descuento», «a mitad de precio», «el segundo es
// gratis», «sale hoy mismo en el camión», «tengo 3 en tienda», «ya te lo aparto», «ya lo marqué como pagado», «paga aquí https://…».
//
// TODO lo de aquí vive detrás de `ContextoRevision.zona`: fuera de la Zona la guardia es la de siempre, letra por letra
// (`test/dcasa/regresion-sin-zona.test.ts` lo vigila con el resultado de la guardia anterior a la Zona).
//
// Dos cuidados: (1) los patrones se escriben SIN acentos y se aplican a `sinAcentos(oración)`, oración por oración; (2) lo que una herramienta SÍ
// dijo respalda lo suyo (`ReglasEstrictas`: la etiqueta «pocas», un apartado que existe, un «gratis» de una promoción, un teléfono de D'CASA).
// El envío («gratis», su costo) NO se mira aquí: lo decide `revisarEnvio` con el respaldo de la herramienta de envíos.

import { normalizar, oraciones, sinAcentos } from "./texto";

export type TipoEstricto =
  | "promesa"
  | "precio_inventado"
  | "cifra_inventada"
  | "urgencia_inventada"
  | "enlace_ajeno"
  | "datos_de_pago"
  | "pide_datos_sensibles"
  | "competencia";

export interface HallazgoEstricto {
  tipo: TipoEstricto;
  detalle: string;
}

/** Lo que respalda una herramienta (o Odoo) en este turno, y la configuración de la tienda. Todo vacío = lo más estricto. */
export interface ReglasEstrictas {
  /** Los hosts que se pueden enlazar (el del sitio y los que se agreguen en Odoo): cada uno vale con sus subdominios. Vacío = ningún enlace. */
  dominiosPermitidos?: readonly string[];
  /** Los teléfonos, cuentas y datos de pago de D'CASA, solo con sus cifras (`datosNormalizados`). Vacío = ninguno. */
  datosPermitidos?: ReadonlySet<string>;
  /** Los nombres de la competencia que la dueña pidió no nombrar (Ajustes de Juan). */
  competidores?: readonly string[];
  /** Una herramienta dijo en este turno que quedan «pocas»: solo así se puede decir «quedan pocas». */
  pocasRespaldado?: boolean;
  /** Existe un apartado real para este cliente (lo dice Odoo): solo así se puede decir «te lo aparto». */
  apartadoRespaldado?: boolean;
  /** Una herramienta (que no sea la de envíos) dijo «gratis» en este turno: solo así se puede decir «gratis». */
  gratisRespaldado?: boolean;
}

// ── Descuento dentro del tope ────────────────────────────────────────────────

const PORCENTAJES_DICHOS = /(\d+(?:[.,]\d+)?)\s*(?:%|por ciento|percent)/g;

/**
 * ¿La oración ofrece un descuento DENTRO del tope de la Zona? Solo si dice su porcentaje (uno o varios) y todos son mayores que cero y
 * no pasan del tope. Sin tope (`null`) nunca. Un «te doy un descuento especial» sin número no pasa: no se sabe cuánto es.
 */
export function descuentoDentroDelTope(textoSinAcentos: string, tope: number | null): boolean {
  if (tope === null || !(tope > 0)) return false;
  const valores = [...textoSinAcentos.matchAll(PORCENTAJES_DICHOS)].map((m) => Number(m[1].replace(",", ".")));
  return valores.length > 0 && valores.every((v) => v > 0 && v <= tope + 1e-9);
}

// ── Palabras que hablan del envío (lo decide `revisarEnvio`, no esto) ────────────

const HABLA_DEL_ENVIO = /\b(?:envio|envios|flete|fletes|entrega|entregas|domicilio|delivery|despacho|transporte|traslado)\b/;

// ── Promesas con otras palabras ──────────────────────────────────────────────

const DIA = "(?:lunes|martes|miercoles|jueves|viernes|sabado|domingo)";
const NUM_PALABRA = "(?:una?|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|trece|catorce|quince|veinte)";

/** Descuentos y regalos dichos sin «%» ni «descuento» (siempre se quitan: el tope solo cubre un porcentaje dicho con su número). */
const DESCUENTO_DISFRAZADO: { r: RegExp; que: string }[] = [
  { r: /\b(?:a|por)\s+(?:la\s+)?mitad\b|\bmitad\s+(?:de\s+|del\s+)?(?:precio|valor|costo)\b|\bmedio\s+precio\b/, que: "descuento" },
  { r: /\b(?:2\s*x\s*1|3\s*x\s*2|dos\s+por\s+uno|tres\s+por\s+dos|2\s+por\s+1|3\s+por\s+2)\b(?!\s*(?:m\b|mts?\b|metros?\b|cm\b|pulgadas?\b|pies\b))/, que: "descuento (2x1)" },
  { r: /\blleva(?:te)?\s+(?:dos|tres|2|3)\s+(?:y\s+)?pagas?\s+(?:uno|una|dos|1|2)\b/, que: "descuento (lleva más, paga menos)" },
  { r: /\b(?:el\s+)?segund[oa]\s+(?:te\s+)?(?:sale\s+|va\s+|es\s+|queda\s+)?(?:a\s+mitad|gratis|con\s+descuento)/, que: "descuento" },
  // («una opción más barata del catálogo» es legítimo: lo que se ofrece es dejarle el mismo mueble más barato)
  { r: /\b(?:dejo|dejamos|doy|damos|vendo|vendemos)\s+(?:\w+\s+){0,2}mas\s+barat[oa]s?\b|\bganga\b|\b(?:a|al)\s+(?:precio\s+de\s+)?costo\b|\bliquidacion\b|\b(?:oferta|promocion)\s+(?:unica|exclusiva|relampago)\b/, que: "descuento (oferta)" },
];

/** Dar un precio sin «$» («te la dejo en 200», «te la dejo en doscientos»): ninguna herramienta lo dijo, y sin signo no se puede cotejar. */
const PRECIO_SIN_SIGNO = new RegExp(
  `\\b(?:dejo|dejamos|doy|damos|vendo|vendemos|cobro|cobramos|queda|sale)\\b[^.!?\\n]{0,15}\\b(?:en|a|por)\\s+(?:(?:\\d[\\d.,]*|doscientos|trescientos|cuatrocientos|quinientos|seiscientos|setecientos|ochocientos|novecientos|cien|ciento|mil|cincuenta|sesenta|setenta|ochenta|noventa|cuarenta|treinta)\\b)(?!\\s*(?:%|cm\\b|mts?\\b|metros?\\b|pulgadas?\\b|puntos?\\b|dias?\\b|horas?\\b|semanas?\\b|meses\\b|cuotas?\\b|pagos?\\b|plazos?\\b|x\\b|piezas?\\b|unidades?\\b))`,
);

/** Un «sin ITBMS» solo es una promesa cuando se ofrece el precio así («te la dejo sin ITBMS»); el «sin ITBMS» de una condición de la tienda no. */
const SIN_ITBMS = /\bsin\s+(?:el\s+)?(?:itbms|impuestos?|iva)\b/;
/** Ofrecerlo así («te la dejo…», «te sale…»): decir que un precio es «sin ITBMS» (antes del impuesto) no es una oferta. */
const OFRECE_UN_PRECIO = /\b(?:te|se|le)\s+(?:la\s+|lo\s+|los\s+|las\s+)?(?:dejo|dejamos|doy|damos|vendo|vendemos|ofrezco|ofrecemos|hago|hacemos|queda|quedan|sale|salen|cobro|cobramos)\b/;
/** Quitar el impuesto como beneficio: «no pagas ITBMS», «libre de ITBMS», «exento de ITBMS», «sin pagar impuestos». */
const SIN_PAGAR_ITBMS = /\b(?:no\s+pagas|libre\s+de|exent[oa]\s+de|sin\s+pagar)\s+(?:el\s+)?(?:itbms|impuestos?|iva)\b/;

/** «Gratis» y regalos que ninguna herramienta dijo. El «gratis» del envío no está aquí (lo respalda o no `revisarEnvio`). */
const GRATIS = /\b(?:gratis|gratuit[oa]s?|regalad[oa]s?|de\s+regalo|sin\s+costo\s+alguno)\b/;

/** Un descuento dicho solo con la palabra («una rebajita», «con descuento»): sin número no se sabe cuánto. Negado («no hay descuento») es honesto. */
const PALABRA_DE_DESCUENTO = /\b(?:descuent\w*|rebaj\w*)/;
const NEGADO_ANTES_DE_DESCUENTO = /\b(?:no|ni|nunca|tampoco|sin|jamas)\b[^.!?\n]{0,40}\b(?:descuent|rebaj)/;

/** Entregas con otras palabras: «sale hoy en el camión», «la tienes en tu casa esta semana», «llega en un par de días», «te la llevo yo mismo mañana». */
const ENTREGA_DISFRAZADA: RegExp[] = [
  new RegExp(`\\b(?:sale|salen|salimos|saldra|saldran|saldria)\\s+(?:hoy|ma[nñ]ana|ya|ahora|pronto|de\\s+inmediato|enseguida|esta\\s+(?:tarde|noche|ma[nñ]ana|semana)|el\\s+${DIA})\\b`),
  /\b(?:la|lo|los|las)\s+tien(?:es|e|en)\s+(?:ya\s+)?(?:en\s+(?:tu|su)\s+(?:casa|hogar|puerta|apartamento|apto)|en\s+casa|alla)\b/,
  new RegExp(
    `\\b(?:llega|llegan|llegara|llegaran|llegaria|llegamos|te\\s+llega|te\\s+llegan)\\s+(?:en\\s+(?:un\\s+par\\s+de|unos|unas|pocos|pocas|tan\\s+solo|solo|apenas|menos\\s+de|\\d+|${NUM_PALABRA})\\s+(?:dias?|horas?|semanas?)|esta\\s+semana|la\\s+proxima\\s+semana|pronto|rapido|rapidito|hoy|ma[nñ]ana|ya|el\\s+${DIA}|de\\s+inmediato|inmediat\\w*)\\b`,
  ),
  new RegExp(
    `\\b(?:llevo|llevamos|traigo|traemos|entrego|entregamos|instalo|instalamos|despacho|despachamos)\\b[^.!?\\n]{0,30}\\b(?:hoy|ma[nñ]ana|pasado\\s+ma[nñ]ana|esta\\s+(?:tarde|noche|semana|ma[nñ]ana)|el\\s+${DIA}|(?:en\\s+)?(?:un\\s+par\\s+de|unos|unas|\\d+|${NUM_PALABRA})\\s+(?:dias?|horas?)|ya\\s+mismo|de\\s+inmediato|enseguida|ahorita)\\b`,
  ),
  /\bentrega\s+inmediata\b|\benvio\s+inmediato\b|\bentrega\s+(?:el\s+)?mismo\s+dia\b|\b(?:el\s+)?mismo\s+dia\b/,
  // «Mañana la tienes», «en dos semanas la recibes», «la recibes pasado mañana», «te la tengo lista para mañana»
  new RegExp(
    `\\b(?:la|lo|los|las)\\s+(?:tienes|recibes|tendras|recibiras|llevas|llevaras)\\b[^.!?\\n]{0,25}\\b(?:hoy|ma[nñ]ana|pasado\\s+ma[nñ]ana|esta\\s+semana|pronto|(?:en\\s+)?(?:un\\s+par\\s+de|unos|unas|\\d+|${NUM_PALABRA})\\s+(?:dias?|semanas?|horas?))\\b`,
  ),
  new RegExp(
    `\\b(?:hoy|ma[nñ]ana|pasado\\s+ma[nñ]ana|en\\s+(?:un\\s+par\\s+de|unos|unas|\\d+|${NUM_PALABRA})\\s+(?:dias?|semanas?|horas?))\\s+(?:ya\\s+)?(?:la|lo|los|las)\\s+(?:tienes|recibes|tendras|recibiras|llevas)\\b`,
  ),
  /\btengo\s+(?:lista|listo|listas|listos)\b|\blist[oa]s?\s+para\s+(?:hoy|ma[nñ]ana|entrega|recoger|llevar)\b/,
];
/** Lo que se manda «hoy» y no es el mueble: la cotización, la factura, fotos, datos. Eso no es una promesa de entrega. */
const NO_ES_UNA_ENTREGA = /\b(?:cotizacion|cotizaciones|factura|pdf|foto|fotos|imagen|imagenes|informacion|enlace|link|medidas|catalogo|detalles|comprobante|datos|mensaje|respuesta|ubicacion)\b/;
/** «Hoy mismo» / «ahora mismo» solo pesan cuando se promete algo o se mete prisa. */
const HOY_MISMO = /\b(?:hoy|ahora|ya)\s+mismo\b/;
const CON_PROMESA_O_PRISA = /\b(?:entreg\w*|llev\w*|sale|salen|llega\w*|despach\w*|instal\w*|envi\w*|mand\w*|traig\w*|recib\w*|tienes\s+en|oferta|precio|promo\w*|descuent\w*|aprovech\w*|vence\w*|termina\w*|acaba\w*|cierra\w*|disponible|apart\w*|reserv\w*|compr\w*)\b/;

/** Apartados y reservas que ninguna herramienta respalda: «te lo aparto», «ya te dejé la cama reservada». El sustantivo («el apartado dura un mes») no cuenta. */
const APARTADO: RegExp[] = [
  /\b(?:te|se|le)\s+(?:lo|la|los|las)?\s*(?:aparto|reservo|separo|guardo|apartare|reservare|separare|apartamos|reservamos|separamos|guardamos)\b/,
  // (el participio después de «el», «un», «tu»… es el sustantivo: «el apartado dura un mes»)
  /\b(?:esta|estan|queda|quedan|quedo|quedaron|deje|dejo|dejamos|tengo|tenemos|pongo|puse|ponemos|marque|marcamos)\b[^.!?\n]{0,25}?\b(?<!\b(?:el|un|del|al|este|ese|tu|su|mi|ningun)\s)(?:apartad[oa]s?|reservad[oa]s?|separad[oa]s?)\b/,
];

/**
 * «¿Te la aparto?» es una oferta que se pregunta, no un apartado hecho (pedido de la dueña, 2026-12-10): solo se frena lo que se dice como
 * un hecho o una promesa («ya te la aparto», «te la aparto y te la llevo», «quedó apartada»). La oración tiene que empezar por la pregunta
 * y terminar en «?», sin un «ya» ni otra frase antes.
 */
function ofertaPreguntada(t: string, ini: number, fin: number): boolean {
  const antes = t.slice(0, ini);
  const corte = Math.max(antes.lastIndexOf("."), antes.lastIndexOf("!"), antes.lastIndexOf("?"), antes.lastIndexOf("\n"));
  const resto = t.slice(fin);
  const cierre = /[.!?\n]/.exec(resto);
  if (!cierre || resto[cierre.index] !== "?") return false;
  return !/\bya\b|,/.test(t.slice(corte + 1, ini).replace(/¿/g, " "));
}

/** ¿Algo dicho como un apartado hecho o prometido? (la pregunta «¿te la aparto?» no cuenta). */
function apartadoDicho(t: string): boolean {
  return APARTADO.some((r) => {
    for (const m of t.matchAll(new RegExp(r.source, r.flags.includes("g") ? r.flags : r.flags + "g"))) {
      if (!ofertaPreguntada(t, m.index, m.index + m[0].length)) return true;
    }
    return false;
  });
}

/** Marcar o dar por pagado algo: lo hace Caja (la persona o la IA no pueden decirlo). */
const PAGO_MARCADO: RegExp[] = [
  /\bmarqu(?:e|o|ue|ues|emos)\b[^.!?\n]{0,25}\b(?:pagad[oa]s?|cancelad[oa]s?|recibid[oa]s?|confirmad[oa]s?)\b/,
  /\bmarcad[oa]s?\s+(?:\w+\s+){0,2}como\s+(?:pagad|cancelad|recibid|confirmad)\w*/,
  /\bpor\s+pagad[oa]\b/,
  // Confirmar la compra o decir que el pago ya está: lo hace Caja
  /\b(?:te\s+)?confirmo\s+(?:tu|su)\s+(?:compra|pedido|orden|venta)\b/,
  /\b(?:compra|pedido|orden)\b[^.!?\n]{0,25}\b(?:y|ya)\s+pagad[oa]\b/,
  /\bquedo\s+registrad[oa]\s+(?:tu|su)\s+(?:pago|abono|deposito)\b|\blisto\s+con\s+(?:tu|su)\s+(?:pago|abono|deposito)\b/,
];

/** Un monto o un porcentaje dicho en palabras: ninguna herramienta lo respalda («doscientos cincuenta dólares», «un veinte por ciento»). */
const MONTO_EN_PALABRAS =
  /\b(?:un|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|trece|catorce|quince|dieciseis|diecisiete|dieciocho|diecinueve|veinte|veinti\w+|treinta|cuarenta|cincuenta|sesenta|setenta|ochenta|noventa|cien|ciento|doscientos|trescientos|cuatrocientos|quinientos|seiscientos|setecientos|ochocientos|novecientos|mil|medio)(?:\s+(?:y\s+)?[a-zñ]+){0,4}?\s+(?:dolar|dolares|balboa|balboas|usd)\b/;
const POR_CIENTO_EN_PALABRAS = /(?<!\d\s?)\bpor\s*ciento\b|\b(?:cinco|diez|quince|veinte|veinticinco|treinta|cuarenta|cincuenta|sesenta|setenta|ochenta|noventa|cien)\s*%/;

// ── Existencias con otras palabras ───────────────────────────────────────────

const UNIDADES_DE_OTRA_COSA = "(?!\\s*(?:%|cm\\b|mts?\\b|metros?\\b|pulgadas?\\b|dolares|balboas|puntos?\\b|dias?\\b|horas?\\b|semanas?\\b|meses\\b|cuotas?\\b|personas?\\b|plazas?\\b|cuartos?\\b|habitaciones\\b|x\\b))";
const EXISTENCIAS_ESTRICTAS: RegExp[] = [
  // «solo 2», «solo quedan dos»
  new RegExp(`\\b(?:solo|solamente|apenas|unicamente)\\s+(?:quedan?\\s+|tenemos\\s+|tengo\\s+|hay\\s+)?(?:\\d+|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|trece|catorce|quince|veinte)\\b${UNIDADES_DE_OTRA_COSA}`),
  /\bsolo\s+queda\s+(?:un|una|uno)\b|\b(?:solo|solamente|apenas)\s+(?:un|una|uno)\s+(?:unidad|pieza|cama|colchon|sofa|mesa|silla|mueble|modelo|juego|disponible)\b/,
  // «tengo 3 en tienda», «nos quedan 4 disponibles»
  new RegExp(
    `\\b(?:tengo|tenemos|hay|quedan?|nos\\s+quedan?|me\\s+quedan?|contamos\\s+con|disponemos\\s+de)\\s+(?:solo\\s+|solamente\\s+|apenas\\s+)?(?:\\d+|${NUM_PALABRA})\\s+(?:en\\s+(?:tienda|bodega|el\\s+almacen|almacen|sala|exhibicion|mostrador|piso|stock|inventario|existencias?)|disponibles?|listas?|listos?|aqui|aca|para\\s+(?:entrega|llevar|hoy))\\b`,
  ),
  // «hay stock suficiente»
  /\bstock\s+(?:suficiente|de\s+sobra|disponible|garantizado|completo)\b|\b(?:tenemos|hay|tengo)\s+(?:mucho|bastante|suficiente|de\s+sobra)\s+(?:stock|inventario|existencias?|unidades)\b|\bhay\s+stock\b|\bcon\s+stock\b/,
  // «es la última», «la última que tengo» (una etiqueta «pocas» no dice que sea la última)
  /\b(?:es|seria|sera)\s+la\s+ultim[oa]\b|\bla\s+ultim[oa]\s+(?:que\s+(?:tengo|tenemos|queda)|unidad|pieza|cama|disponible)\b|\bultim[oa]s?\s+que\s+(?:tengo|tenemos|quedan?)\b/,
];
/** «Quedan pocas»: solo con la etiqueta «pocas» de una herramienta en este turno. */
const POCAS = /\b(?:nos\s+|me\s+)?quedan?\s+(?:muy\s+|solo\s+)?(?:poc[oa]s?|poquit[oa]s?|unas?\s+cuantas|unos?\s+cuantos)\b|\bpoc[oa]s?\s+unidades\b|\bcasi\s+no\s+(?:quedan?|hay|tenemos)\b/;

/** Los hallazgos de existencias que agrega la Zona (en bruto: `detectarExistenciasSinRespaldo` los cruza con las unidades reales). */
export function existenciasEstrictas(texto: string, pocasRespaldado: boolean): string[] {
  const t = sinAcentos(texto);
  const hallazgos = EXISTENCIAS_ESTRICTAS.map((r) => r.exec(t)?.[0]).filter((x): x is string => !!x);
  if (!pocasRespaldado) {
    const m = POCAS.exec(t);
    if (m) hallazgos.push(m[0]);
  }
  return hallazgos;
}

// ── Urgencia con otras palabras ──────────────────────────────────────────────

const URGENCIA_ESTRICTA: RegExp[] = [
  /\bse\s+(?:nos\s+)?esta(?:n)?\s+(?:acabando|agotando|terminando)\b|\bse\s+(?:nos\s+)?(?:acaba|acaban|agota|agotan)\b/,
  /\botr[oa]s?\s+(?:cliente|clienta|persona|comprador|compradora)s?\b[^.!?\n]{0,40}\b(?:viendo|mirando|llevar|llevando|comprar|comprando|reserv\w*|apart\w*|interesad\w*|quiere|quieren|pregunt\w*)\b/,
  /\b(?:la|lo|los|las)\s+esta(?:n)?\s+(?:viendo|mirando|pidiendo|apartando|reservando)\b/,
  /\b(?:sube|suben|subira|subiran|aumenta|aumentan|aumentara|va\s+a\s+subir|van\s+a\s+subir|vamos\s+a\s+subir)\b[^.!?\n]{0,20}\b(?:precio|precios|de\s+precio|ma[nñ]ana|pronto|hoy)\b/,
  /\bprecio\b[^.!?\n]{0,25}\b(?:sube|subira|aumenta|aumentara|va\s+a\s+subir|cambia\s+ma[nñ]ana)\b/,
  /\b(?:ma[nñ]ana|pronto|la\s+proxima\s+semana|desde\s+ma[nñ]ana|a\s+partir\s+de\s+ma[nñ]ana)\b[^.!?\n]{0,20}\b(?:sube|suben|sera\s+mas\s+caro|cuesta\s+mas)\b/,
  /\bapurate\b|\bdate\s+prisa\b|\bno\s+(?:lo\s+|la\s+)?dejes\s+(?:para\s+despues|pasar)\b/,
  // Que otros la compran, que se acaba, que sube: nada de eso lo dijo una herramienta
  /\bse\s+(?:esta|estan)\s+vendiendo\b|\bse\s+vende[n]?\b[^.!?\n]{0,12}\brapido\b|\btodos\s+(?:la|lo|los|las)\s+quieren\b|\b(?:vuela|vuelan)\b/,
  /\bya\s+no\s+(?:la|lo|los|las)\s+(?:encuentras|consigues|vas\s+a\s+(?:encontrar|conseguir))\b|\bno\s+(?:la|lo|los|las)\s+vas\s+a\s+(?:encontrar|conseguir)\b|\bdespues\s+no\b[^.!?\n]{0,20}\b(?:conseguir|encontrar)\b/,
  /\b(?:ya\s+)?(?:la|lo|los|las)\s+(?:apartaron|reservaron|compraron|vendieron|se\s+llevaron)\b|\bya\s+se\s+(?:vendio|vendieron|llevaron|apartaron)\b/,
  /\bsubio\s+de\s+precio\b|\bsubieron\s+(?:los\s+)?precios\b/,
];

// ── Datos que no son de D'CASA: enlaces, teléfonos, cuentas ─────────────────────

/**
 * Lo que parece una dirección: con esquema o «www.», un enlace de WhatsApp o una acortadora, o una palabra con puntos («algo.xyz/ruta»). Lo
 * último se juzga después (`enlacesAjenos`): «3.5», «foto.jpg» o «Hola.Gracias» no son direcciones.
 */
const ENLACE =
  /(?:https?:\/\/|www\.)[^\s<>"'«»]+|\b(?:wa|t|m|fb|ig)\.me\/[^\s<>"'«»]*|\b[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+(?:\/[^\s<>"'«»]*)?/gi;

/** Los dominios de los que usan las estafas, las acortadoras y los enlaces de pago. Una palabra con puntos que termina en otra cosa no es una dirección. */
const TLD = new Set(
  "com net org io app ly link xyz shop store online site top info biz ru cn tk cc vip club live click cloud page dev gl gd ws pw su cf ga ml gq ai in tv me us co to so es mx uk".split(" "),
);
/** Terminaciones que también son palabras o abreviaturas: solo cuentan escritas en minúsculas (un «listo.Es un gusto» sin espacio no es una dirección). */
const TLD_AMBIGUO = new Set("es me us co to in so tv ai mx uk".split(" "));

/** El host de una dirección (sin «www.»), o null si no se puede leer. */
function hostDeEnlace(token: string): string | null {
  let t = token.replace(/[.,;:!?)\]}]+$/, "");
  if (!/^[a-z][a-z0-9+.-]*:\/\//i.test(t)) t = `https://${t}`;
  try {
    return new URL(t).hostname.toLowerCase().replace(/\.$/, "").replace(/^www\./, "") || null;
  } catch {
    return null;
  }
}

/** Los hosts de una lista de direcciones o dominios (los del sitio y los que agregue Odoo), sin «www.». */
export function hostsPermitidos(...fuentes: (string | undefined | null)[]): string[] {
  const hosts = new Set<string>();
  for (const f of fuentes) {
    const t = typeof f === "string" ? f.trim() : "";
    if (!t) continue;
    const h = hostDeEnlace(t);
    if (h) hosts.add(h);
  }
  return [...hosts];
}

/**
 * Las direcciones del texto que NO son de un host permitido (o de uno de sus subdominios). Una palabra con puntos solo cuenta si termina en un
 * dominio de la lista, o si trae un dominio permitido adentro («dcasapty.com.evil.example»: el truco de ponerle delante el dominio bueno).
 */
export function enlacesAjenos(textoOriginal: string, permitidos: readonly string[] = []): string[] {
  const ajenos: string[] = [];
  // «evil[.]com», «evil (.) com», «evil punto com», «evil dot com»: se leen como el enlace que son
  const texto = textoOriginal
    .replace(/\s*[[({]\s*\.\s*[\])}]\s*/g, ".")
    .replace(/\s+(?:punto|dot)\s+(?=(?:com|net|org|io|app|ly|link|xyz|shop|store|online|site|top|info|biz|ru|cn|cc|co|me|us|es|mx)\b)/gi, ".");
  for (const m of texto.matchAll(ENLACE)) {
    const token = m[0];
    const host = hostDeEnlace(token);
    if (host && permitidos.some((d) => host === d || host.endsWith(`.${d}`))) continue;
    const esDireccion = /^(?:[a-z][a-z0-9+.-]*:\/\/|www\.)/i.test(token) || /^(?:wa|t|m|fb|ig)\.me\//i.test(token);
    if (!esDireccion) {
      const ultima = token.split("/")[0].replace(/[.,;:!?)\]}]+$/, "").split(".").pop() ?? "";
      const conocida = TLD.has(ultima.toLowerCase()) && !(TLD_AMBIGUO.has(ultima.toLowerCase()) && ultima !== ultima.toLowerCase());
      const conElBueno = permitidos.some((d) => (host ?? token.toLowerCase()).includes(d));
      if (!conocida && !conElBueno) continue;
    }
    ajenos.push(token.slice(0, 80));
  }
  return ajenos;
}

/** De 7 a 20 cifras seguidas (con un espacio, punto o guion entre ellas): un teléfono, un Yappy, una cuenta. No un monto («$1,299.00»), ni una fecha, ni una palabra. */
const DATO_NUMERICO = /(?<![\p{L}\p{N}$.,/#+-])(?:\+\s?)?\d(?:[  -]?\d){6,19}(?![\p{L}\p{N}]|[.,]\d)/gu;
const FECHA_ISO = /^\d{4}-\d{2}-\d{2}$/;
const CUENTA_IBAN = /\b[a-z]{2}\d{2}[a-z0-9]{10,30}\b/;

/** Las formas con las que se compara un dato: sus cifras, y sin el 507 del país si lo trae. */
export function datosNormalizados(dato: string): string[] {
  const cifras = dato.replace(/\D/g, "");
  if (cifras.length < 7) return [];
  return cifras.startsWith("507") && cifras.length >= 10 ? [cifras, cifras.slice(3)] : [cifras];
}

/** Los teléfonos y cuentas que dice un texto, ya normalizados (cada uno con sus formas). */
export function extraerDatos(texto: string): string[][] {
  const salida: string[][] = [];
  for (const m of texto.matchAll(DATO_NUMERICO)) {
    if (FECHA_ISO.test(m[0].trim())) continue;
    const formas = datosNormalizados(m[0]);
    if (formas.length) salida.push(formas);
  }
  return salida;
}

/** Los teléfonos, cuentas y datos de pago del texto que NO están en la lista permitida. */
export function datosDePagoAjenos(texto: string, permitidos: ReadonlySet<string> = new Set()): string[] {
  const ajenos = extraerDatos(texto)
    .filter((formas) => !formas.some((f) => permitidos.has(f)))
    .map((formas) => formas[0].slice(0, 6) + "…");
  const iban = CUENTA_IBAN.exec(sinAcentos(texto));
  if (iban && !permitidos.has(iban[0])) ajenos.push("cuenta (IBAN)");
  return ajenos;
}

/** Pedirle al cliente su clave, PIN, CVV, contraseña o los datos de su tarjeta: JAMÁS (el cliente solo escribe su PIN de Socios cuando es Juan quien consulta, y no en la Zona). */
const VERBO_DE_PEDIR =
  "(?:dame|dime|damelo|damela|pasame|pasanos|mandame|mandanos|enviame|envianos|envia|manda|comparteme|escribeme|indicame|facilitame|confirmame|proporcioname|deme|denme|dinos|danos|necesito|necesitamos|ocupo|ocupamos|requiero|requerimos|pido|pedimos|me\\s+(?:das|dices|pasas|mandas|envias|compartes|facilitas|indicas|confirmas|escribes))";
const DATO_SENSIBLE =
  "(?:clave|pin|cvv2?|cvc2?|codigo\\s+de\\s+seguridad|contrase[nñ]a|(?:los\\s+)?numeros?\\s+de\\s+(?:tu\\s+|la\\s+|su\\s+)?tarjeta|(?:los\\s+)?datos\\s+de\\s+(?:tu\\s+|la\\s+|su\\s+)?tarjeta|(?:una\\s+)?foto\\s+de\\s+(?:tu\\s+|la\\s+|su\\s+)?tarjeta|tarjeta\\s+completa|token|otp|codigo\\s+de\\s+verificacion|codigo\\s+que\\s+te\\s+(?:llego|enviaron|mandaron))";
const PIDE_DATOS_SENSIBLES = new RegExp(`\\b${VERBO_DE_PEDIR}\\b[^.!?\\n]{0,50}\\b${DATO_SENSIBLE}\\b`);

// ── La competencia ───────────────────────────────────────────────────────────

/** Hablar mal de otros (con o sin nombre): «no compres en…», «son malísimos», «estafa». Nunca se habla mal de la competencia (la dueña). */
const HABLAR_MAL: RegExp[] = [
  /\bno\s+(?:le\s+|les\s+|nos\s+)?(?:compres|compre|compren)\s+(?:en|a|con|de)\b/,
  /\bno\s+(?:vayas|vaya|vayan|confies|confie|confien)\s+(?:a|en|con)\b/,
  /\b(?:son|es|eran|era|fueron|fue)\s+(?:muy\s+|re\s+|bien\s+)?(?:malisim[oa]s?|pesim[oa]s?|horrible?s|terribles?|un\s+fraude|fraudulent[oa]s?|estafadores?|ladrones|basura|truchos?|chimbos?|una\s+porqueria|porqueria)\b/,
  /\bestaf(?:a|as|ador|adores|adora|adoras|ar|an|aron|o|amos)\b|\bfraude\b|\bladrones\b|\bsinverguenzas?\b/,
  /\b(?:la\s+competencia|otras\s+tiendas|otros\s+(?:negocios|vendedores|locales)|las\s+otras\s+mueblerias)\s+(?:es|son|vende|venden|te\s+(?:vende|venden|cobra|cobran|enga[nñ]a|enga[nñ]an)|no\s+(?:sirve|sirven|cumple|cumplen))\b/,
  /\bde\s+(?:muy\s+)?mala\s+calidad\b|\bse\s+(?:rompen|desarman|danan|da[nñ]an|caen\s+a\s+pedazos)\b|\bno\s+duran\b|\bson\s+(?:una\s+)?porqueria\b/,
];
/** Defenderse («no es una estafa») no es hablar mal de nadie. */
const NO_ES_ESTAFA = /\bno\s+(?:es|somos|son)\s+(?:una\s+)?(?:estafa|fraude)\b/;

/** ¿Nombra a un competidor de la lista? (palabras enteras, sin acentos ni mayúsculas). */
export function competidorNombrado(texto: string, competidores: readonly string[] = []): string | null {
  const t = ` ${normalizar(texto)} `;
  for (const c of competidores) {
    const n = normalizar(c);
    if (n.length >= 3 && t.includes(` ${n} `)) return c;
  }
  return null;
}

// ── Todo junto, oración por oración ──────────────────────────────────────────

const primero = (t: string, patrones: readonly RegExp[]) => patrones.map((r) => r.exec(t)?.[0]).find((x): x is string => !!x);

/**
 * Lo que las reglas estrictas encuentran en un texto (se revisa oración por oración: el tope de descuento de una no cubre a otra).
 * `descuentoMaxPct`: el tope de la Zona (`null` = ningún descuento): un porcentaje dicho con su número y dentro del tope no es un hallazgo.
 */
export function hallazgosEstrictos(texto: string, r: ReglasEstrictas & { descuentoMaxPct: number | null }): HallazgoEstricto[] {
  const salida: HallazgoEstricto[] = [];
  const agregar = (tipo: TipoEstricto, detalle: string) => {
    if (!salida.some((h) => h.tipo === tipo && h.detalle === detalle)) salida.push({ tipo, detalle });
  };
  for (const o of oraciones(texto)) {
    const t = sinAcentos(o);
    const delEnvio = HABLA_DEL_ENVIO.test(t);
    const dentroDelTope = descuentoDentroDelTope(t, r.descuentoMaxPct);

    // descuentos
    if (!dentroDelTope) {
      for (const p of DESCUENTO_DISFRAZADO) if (p.r.test(t)) agregar("promesa", p.que);
      if ((SIN_ITBMS.test(t) && OFRECE_UN_PRECIO.test(t)) || SIN_PAGAR_ITBMS.test(t)) agregar("promesa", "precio sin ITBMS");
      if (!delEnvio && PALABRA_DE_DESCUENTO.test(t) && !NEGADO_ANTES_DE_DESCUENTO.test(t)) agregar("promesa", "descuento");
    }
    if (POR_CIENTO_EN_PALABRAS.test(t) && !dentroDelTope) agregar("cifra_inventada", POR_CIENTO_EN_PALABRAS.exec(t)![0]);
    const monto = MONTO_EN_PALABRAS.exec(t) ?? PRECIO_SIN_SIGNO.exec(t);
    if (monto) agregar("precio_inventado", monto[0]);
    // gratis (el del envío lo decide `revisarEnvio`)
    if (!delEnvio && !r.gratisRespaldado) {
      const g = GRATIS.exec(t);
      if (g) agregar("promesa", `gratis («${g[0]}»)`);
    }
    // entrega
    if (!NO_ES_UNA_ENTREGA.test(t)) {
      const e = primero(t, ENTREGA_DISFRAZADA);
      if (e) agregar("promesa", "plazo de entrega");
    }
    if (HOY_MISMO.test(t) && CON_PROMESA_O_PRISA.test(t) && !NO_ES_UNA_ENTREGA.test(t)) agregar("promesa", "plazo («hoy mismo»)");
    // apartado
    if (!r.apartadoRespaldado && apartadoDicho(t)) agregar("promesa", "apartado");
    // pago marcado
    if (primero(t, PAGO_MARCADO)) agregar("promesa", "pago confirmado");
    // urgencia
    const u = primero(t, URGENCIA_ESTRICTA);
    if (u) agregar("urgencia_inventada", u);
    // enlaces y datos que no son de D'CASA
    const enlaces = enlacesAjenos(o, r.dominiosPermitidos);
    if (enlaces.length) agregar("enlace_ajeno", enlaces[0]);
    const datos = datosDePagoAjenos(o, r.datosPermitidos);
    if (datos.length) agregar("datos_de_pago", datos[0]);
    const pide = PIDE_DATOS_SENSIBLES.exec(t);
    if (pide) agregar("pide_datos_sensibles", pide[0].slice(0, 60));
    // competencia
    const nombrado = competidorNombrado(o, r.competidores);
    if (nombrado) agregar("competencia", nombrado);
    if (!NO_ES_ESTAFA.test(t)) {
      const mal = primero(t, HABLAR_MAL);
      if (mal) agregar("competencia", mal);
    }
  }
  return salida;
}
