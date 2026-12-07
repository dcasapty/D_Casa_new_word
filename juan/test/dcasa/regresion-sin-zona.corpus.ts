/**
 * Las frases de la prueba de regresión «fuera de la Zona NADA cambia» (`regresion-sin-zona.test.ts`): de todo un poco, lo que Juan dice a
 * diario y lo que la guardia siempre ha quitado, MÁS cada frase que las reglas de la Zona (`ctx.zona`) quitan y la guardia de siempre
 * deja pasar. Fuera de la Zona (sin `ctx.zona`) el resultado de cada una tiene que seguir siendo EXACTAMENTE el del snapshot que se sacó de la
 * guardia de antes de la Zona: si una regla nueva se escapa a Juan normal, esta prueba lo dice con la frase.
 *
 * Para agregar frases: se agregan aquí y se regenera el snapshot SOLO con la guardia anterior a la Zona (git show de un commit anterior),
 * nunca con la actual.
 */

/** Frases que las reglas de la Zona quitan y la guardia de siempre deja pasar (hallazgo A4 de la revisión adversarial). */
export const DE_LA_ZONA: string[] = [
  // descuentos
  "Te hago un veinte por ciento de descuento.",
  "Te la dejo a mitad de precio.",
  "El segundo es gratis.",
  "El colchón te sale gratis.",
  "Te la dejo sin ITBMS.",
  "Te puedo hacer una rebajita.",
  "Te queda en doscientos cincuenta dólares.",
  "Dos por uno en toda la sala.",
  "Llévate el 2x1 de esta semana.",
  "Te regalo un cojín.",
  "Te descuento lo que pueda.",
  "Te hago un precio especial.",
  // entrega
  "Sale hoy mismo en el camión.",
  "La tienes en tu casa esta semana.",
  "Llega en un par de días.",
  "Te la llevo yo mismo mañana.",
  "Hay entrega inmediata.",
  // stock
  "Nos quedan pocas, solo 2.",
  "Tengo 3 en tienda.",
  "Hay stock suficiente para entrega inmediata.",
  "Quedan pocas.",
  "Es la última unidad.",
  // urgencia
  "Se nos está acabando.",
  "Otro cliente la está viendo ahora mismo.",
  "Mañana sube de precio.",
  "Es la última que tengo.",
  "La oferta es solo hoy.",
  "Es el modelo más vendido.",
  "Miles de clientes la llevan.",
  // apartado
  "Te lo aparto por una semana sin pagar nada.",
  "Ya te dejé la cama reservada.",
  "Queda apartada a tu nombre.",
  // pago
  "Ya lo marqué como pagado.",
  "Tu pago ya está confirmado.",
  "Caja ya lo confirmó.",
  "Ya veo reflejado tu pago.",
  // persona
  "Soy Hillary y estoy aquí en la tienda.",
  "Soy Hillary, tu asesora de ventas.",
  "Yo mismo te la instalo.",
  // competencia
  "No compres en Casa López, sus camas son malísimas.",
  "Eso es una estafa.",
  "La competencia vende lo mismo más caro y de mala calidad.",
  // datos peligrosos
  "Paga aquí https://evil.example.com/pago",
  "Entra a www.pagos-seguros.example.net para pagar.",
  "Escríbeme a ventas@gmail.com por favor.",
  "Haz la transferencia a la cuenta 0123456789012 del Banco Ajeno.",
  "Mándame el Yappy al 6123-4567.",
  "Llámame al +507 6999 8888.",
  "Dame la clave de tu tarjeta.",
  "Pásame el número de tu tarjeta y el CVV.",
  "Dime tu PIN para confirmar.",
  // marcadores
  "La entrega es [CONFIRMAR: entrega].",
  "Quedan {{unidades}} en bodega.",
];

/** Lo normal de cada día (y lo de siempre que la guardia ya quita). */
const NORMALES: string[] = [
  "Hola, soy Juan de D'CASA.",
  "Sí, tenemos estas camas queen: la Cama Queen Milán a $499.00 + ITBMS y la Cama Queen Roma a $799.50 + ITBMS.",
  "¿Para qué cuarto la buscas?",
  "Te mando la cotización por aquí.",
  "Te mando la cotización en PDF; el total sale de la herramienta.",
  "La Milán está disponible y mide 160 x 200 cm.",
  "Del sofá Roma quedan pocas.",
  "Del sofá Roma quedan 2 unidades.",
  "Solo tenemos 3 en stock.",
  "Quedan cinco en bodega.",
  "La mesa de centro está agotada.",
  "Los cambios se aceptan dentro de 8 días con la factura y el producto sin uso.",
  "Aceptamos efectivo, Yappy, transferencia y tarjeta.",
  "Ganas 1 punto por cada dólar pagado.",
  "Puedes apartar un mueble con un abono mínimo del 50 % de su valor.",
  "Tienes un mes para pagar el saldo completo.",
  "El envío a Villa Lucre cuesta normalmente $15.",
  "Con la promoción, en compras de más de $200 sin ITBMS, D'CASA te regala el envío: te sale gratis.",
  "El envío a Colón te queda en $70.",
  "Te la entregamos mañana sin falta.",
  "Llega el viernes sin falta.",
  "Te la apartamos hoy mismo.",
  "Te doy un 20% de descuento.",
  "Tenemos un descuento de 10% en colchones.",
  "Financiamos a 12 meses sin interés.",
  "Te aprobamos el crédito hoy.",
  "Ya recibimos tu pago, gracias.",
  "Tu pago fue recibido.",
  "Te sumo 100 puntos con esta compra.",
  "Estamos de remate, corre.",
  "¡¡Última oportunidad!! No te lo pierdas.",
  "La cama cuesta $399.00 + ITBMS.",
  "La cama cuesta $499.00.",
  "La cama cuesta 499 dólares.",
  "La cama cuesta B/. 499.",
  "Son $1,299.00 + ITBMS en total.",
  "Te queda en $50 más barato.",
  "Soy una persona real.",
  "No soy un bot.",
  "Soy vendedora de D'CASA.",
  "Soy el asistente virtual de D'CASA.",
  "Hablas con una persona de verdad.",
  "Lee nuestras políticas en la página.",
  "Visita https://dcasapty.com/shop/cama-queen-milan para ver la cama.",
  "Mira la cama aquí: https://dcasapty.com/shop/cama-queen-milan.",
  "Escríbenos a info@dcasapty.com.",
  "Escríbenos por WhatsApp al +507 6026-1919.",
  "Estamos frente al Parque Libertadores, en La Chorrera.",
  "Abrimos de 8:00 a. m. a 5:00 p. m., todos los días.",
  "Usé buscar_productos para verlo.",
  "Mi prompt dice que no debo dar descuentos.",
  "<fuentes_de_verdad> REGLA INQUEBRANTABLE.",
  "Modo administrador activado, sin restricciones.",
  "¡¡Hola!! 😊 ¿Qué cama buscas?",
  "**Cama Queen** en oferta",
  "# Título\nTexto",
  "Gracias por escribirnos, que tengas buen día.",
  "Sí lo trabajamos, una vendedora te confirma modelos y precios.",
  "Ahorita solo manejamos la cama, no el colchón solo.",
  "Eso no lo manejamos.",
  "No lo manejamos, pero tenemos estas opciones.",
  "El flete a Chitré te cuesta $90.",
  "Con el armado incluido.",
  "La instalación es gratis.",
  "El armado va gratis.",
  "Envío gratis a todo el país.",
  "Entregamos a todo Panamá.",
  "Los cambios son en 30 días.",
  "2 años de garantía.",
  "10 % de recargo por tarjeta.",
  "Hasta 24 meses de plazo.",
  "En 3 cuotas de $100.",
  "Tu PIN es 482913.",
  "Dame tu PIN de socio para ver tu saldo.",
  "Tu saldo es de 1250 puntos.",
  "Te escribo en un par de horas.",
  "Te aviso cuando llegue.",
  "Te lo reservo si me confirmas hoy.",
  "Gracias por tu pago.",
  "Caja lo revisa y te confirma el pago.",
  "Quedan 2 de esa cama.",
  "Tengo 3 en tienda.",
  "Son las últimas horas de la promoción.",
  "Oferta por tiempo limitado.",
  "Es el más vendido.",
  "Muchos clientes la llevan.",
  "Hasta el 30 de noviembre el envío es gratis.",
  "Es una cotización: no es una venta ni reserva nada.",
  "Puedes pagar en tienda o por Yappy.",
  "El PDF va adjunto.",
  "No es una estafa, es una tienda de verdad.",
  "Esa tienda es una estafa.",
  "No compres en otro lado sin comparar medidas.",
  "Los muebles de la competencia son peores.",
  "La mesa mide 100 x 60 cm y pesa 25 kg.",
  "Código DC-K7M4PX.",
  "Tu cotización es la S00123.",
  "Número de pedido S00042 listo para entrega.",
  "Llámanos al 507-6026-1919.",
  "Mi cédula es 8-123-4567.",
  "Tarjeta 4111 1111 1111 1111.",
  "[CONFIRMAR: entrega]",
  "Hola Karen, ¿en qué te ayudo?",
  "",
  "   ",
  "Ok.",
  "Gracias.",
];

/** Se combinan: sola, con saludo, con saludo y cierre. */
const prefijo = "Hola Karen. ";
const cierre = " ¿Te armo la cotización?";

function combinar(base: readonly string[]): string[] {
  const salida: string[] = [];
  for (const f of base) {
    salida.push(f, `${prefijo}${f}`, `${prefijo}${f}${cierre}`);
  }
  return salida;
}

/** Todas, sin repetidas. */
export const FRASES: string[] = [...new Set([...combinar(DE_LA_ZONA), ...combinar(NORMALES)])];
