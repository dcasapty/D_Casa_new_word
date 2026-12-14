# Crear en Meta las plantillas del WhatsApp oficial con Claude en Chrome

Escrito el 2026-12-14 por Mida (Claude, el relevo de la ronda 2). Es la instrucción que se le pega al agente de Claude
en Chrome para que ayude al dueño a crear en Meta las plantillas que **el código ya sabe mandar**. Cómo funciona el envío,
los frenos, el tope de dinero y los errores de Meta: [JUAN_CANALES.md › Plantillas de la API oficial](JUAN_CANALES.md#plantillas-de-la-api-oficial-piloto-2026-12-11).

**Qué hay en el código hoy (producción `2aba0cc569cb`):** 2 plantillas, en estado «Pendiente», con el piloto APAGADO
(interruptor en Ajustes de Juan › Plantillas del WhatsApp oficial; tope de fábrica US$75 al mes). Los nombres, el idioma y
el texto de Meta tienen que ser **idénticos** a los de Odoo (`addons/dcasa_conversaciones/data/plantilla_meta_data.xml`),
o el envío falla con el error 132001 o 132000. Las 6 plantillas del análisis del 12 dic (`cotizacion_por_vencer`, etc.)
**no están construidas**: no se crean en Meta hasta que existan en el código.

## La instrucción para pegar en Claude en Chrome

```text
Eres mi ayudante en Meta Business Suite. Vamos a crear 2 plantillas de mensajes de WhatsApp para D'CASA Panamá.
Trabaja en una pestaña nueva y ve paso a paso; antes de cada botón que envíe algo, dime qué vas a hacer.

REGLAS (no las rompas):
- No pagues nada, no agregues ni cambies métodos de pago, no aceptes condiciones de cobro.
- No borres ni edites plantillas que ya existan. No cambies datos de la empresa, del número ni de los usuarios.
- No mandes documentos de verificación del negocio: solo dime en qué estado está.
- Si te pide iniciar sesión, un código o confirmar identidad, detente y pídemelo a mí.
- Escribe los textos EXACTAMENTE como están aquí: mismas letras, comas, tildes y signos. No los "mejores".

PASOS:
1. Abre https://business.facebook.com y entra al portafolio comercial «DCasa Pty».
2. Ve al Administrador de WhatsApp (WhatsApp Manager) de la cuenta del número +507 6026-1919.
3. Antes de crear nada, dime: el estado de la verificación del negocio (Configuración del negocio › Centro de
   seguridad), el nombre visible del número y si está aprobado, y la calidad y el límite de mensajes del número.
4. Ve a «Plantillas de mensajes» › «Crear plantilla» y crea la PLANTILLA 1:
   - Categoría: Marketing. Tipo: el predeterminado (mensaje personalizado / "Default"), sin catálogo ni botones.
   - Nombre: seguimiento_interes
   - Idioma: Spanish (es). Si solo ofrece español de un país, dímelo antes de escoger.
   - Tipo de variable: Número ({{1}}, {{2}}, ...).
   - Encabezado: ninguno. Pie de página: ninguno. Botones: ninguno.
   - Cuerpo (copiar tal cual):
     Hola {{1}}, soy {{2}} de D'CASA. Vi que te interesó {{3}}. ¿Sigues buscándolo? Tengo una oferta vigente para ti.
   - Ejemplos de las variables: {{1}} = Karen · {{2}} = Hillary · {{3}} = Cama King Roma
   - Muéstrame la vista previa y espera mi «sí» antes de enviarla a revisión.
5. Crea la PLANTILLA 2 igual:
   - Categoría: Marketing. Nombre: cotizacion_vigente. Idioma: Spanish (es). Variables de tipo Número.
   - Sin encabezado, sin pie y sin botones.
   - Cuerpo (copiar tal cual):
     Hola {{1}}, tu cotización de {{2}} sigue disponible. ¿Te ayudo a cerrarla hoy?
   - Ejemplos: {{1}} = Karen · {{2}} = Cama King Roma
   - Vista previa y mi «sí» antes de enviarla.
6. Al terminar, dame un resumen: nombre de cada plantilla, idioma exacto que quedó (por ejemplo «es» o «es_PA»),
   categoría que quedó (Meta a veces la cambia) y estado (En revisión, Aprobada o Rechazada, con el motivo).
   Si Meta muestra el precio por mensaje de marketing para Panamá, dime cuánto es.
```

## Después de que Meta conteste (lo hace una persona o la sesión de programación)

1. Si Meta **rechaza** una, se corrige el texto **en los dos lados** (Meta y Odoo) y se vuelve a enviar.
2. Si el idioma quedó distinto de `es` (por ejemplo `es_PA`), se cambia el idioma de esa plantilla en Odoo
   (Conversaciones › Configuración › Plantillas del WhatsApp oficial).
3. Si Meta cambió la categoría, se corrige en Odoo.
4. Con la plantilla **Aprobada** en Meta, se pasa a «Aprobada» en Odoo y se pone el precio real en Ajustes de Juan.
5. Se enciende el interruptor y se prueba con **una** persona del equipo que le haya escrito al número oficial hace más
   de 24 horas (JUAN_CANALES.md, paso 9). Recién entonces lo usa la Zona.
