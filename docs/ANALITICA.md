# Google Analytics (medir las visitas y las campañas)

Módulo `website_dcasa` (archivos `models/analitica.py`, `models/analitica_ajustes.py`, `views/analitica_templates.xml`,
`views/analitica_ajustes_views.xml`, `static/src/js/analitica.js`). **Viene apagado**: mientras no haya un ID de
medición, el sitio se comporta igual que antes (ninguna página lleva nada de Google y no hay errores en la consola).

## En corto (para la dueña)

- **Dónde pegas el ID:** Odoo › **Sitio web › Configuración › Google Analytics** (o Ajustes › **Google Analytics**),
  campo **«ID de medición»**. Empieza por `G-` (por ejemplo `G-ABC123XYZ4`). Guardas y listo: no hay nada más que
  encender. Para vaciarlo y apagar todo, borras el campo y guardas.
- Es el campo de siempre de Odoo (`website.google_analytics_key`), pero la pantalla de Odoo donde vive (Ajustes ›
  **Sitio web**) es del grupo «Editor y diseñador», que en D'CASA nadie tiene (el sitio se edita por código), y escribir
  en el sitio también es de ese grupo: ahí no la encontrarías ni podrías guardar. Por eso hay una pantalla propia,
  que guarda en el mismo campo.
- **Solo mide a quien acepta las cookies.** Antes de aceptar, el navegador de la persona no le pide nada a Google.
  «Solo las necesarias» tampoco. Al pegar el ID, Odoo enciende solo el aviso de cookies del sitio.
- **No manda datos personales** (ni nombre, ni correo, ni celular) y no mide las páginas de tu cuenta, de Socios, de
  contacto, ni las que llevan datos de la persona en la dirección.
- **El personal con sesión no se mide** (tus clics en el sitio no ensucian los números), ni el sitio de pruebas
  (solo el de producción).

## Qué necesita la dueña antes (en analytics.google.com)

Nada de esto lo puede hacer el sistema por ella: son sus cuentas de Google.

1. Entrar a <https://analytics.google.com> con la cuenta de Google del negocio y **crear la cuenta** («D'CASA Panamá»).
2. Crear la **propiedad** (Google Analytics 4): nombre «dcasapty.com», zona horaria **Panamá** (GMT-05:00), moneda
   **dólar estadounidense (USD)**.
3. Crear el **flujo de datos web**: URL `https://dcasapty.com`, nombre «Sitio web». Al terminar, Google muestra el
   **ID de medición** (`G-…`, arriba a la derecha del flujo). Ese es el que se pega en Odoo.
4. En el flujo de datos, dejar encendida la **«Medición mejorada»** (páginas vistas, búsqueda en el sitio, clics de
   salida). Es de Google y no necesita nada del sitio.
5. Recomendado, en Administrar › Configuración de la propiedad › Recopilación de datos: **retención de datos de
   eventos: 14 meses**; dejar apagadas las «señales de Google» y la personalización de anuncios (el sitio ya las manda
   apagadas).
6. **Vincular Search Console** (para ver con qué búsquedas de Google llegan): en Analytics › Administrar › Vinculaciones de
   productos › **Vinculación de Search Console**. Pide que dcasapty.com esté verificado en
   <https://search.google.com/search-console> con la misma cuenta de Google (si aún no está, se verifica con un registro
   TXT en el DNS de Cloudflare, o pegando el nombre del archivo de verificación en la misma pantalla de Google Analytics del
   sitio: paso a paso en [SEO.md](SEO.md) › «Cómo verificar el sitio en Search Console»).
7. Cuando ya salgan datos: en Administrar › Eventos, marcar como **evento clave** `whatsapp_click` (el toque al botón
   «Escríbenos por WhatsApp») y `purchase` (compra en la tienda).
8. **Antes de pegar el ID**: que el abogado vea el texto de abajo («Qué dirá la política de privacidad»), porque aparece
   en `/privacidad` en cuanto el ID queda guardado.

## Qué hace el sitio, caso por caso

| Caso | Qué pasa |
|---|---|
| Sin ID | Nada. Ninguna página lleva el atributo ni nada de Google; ni una petición, ni un error en la consola. Lo nativo de Odoo (que sí descargaba la etiqueta) ya no sale. |
| Con ID, sin aceptar (o «Solo las necesarias») | La página lleva solo `data-dcasa-ga="G-…"` en el contenedor principal. El navegador no descarga `gtag.js`, no existe `gtag` y no se crea `dataLayer`. |
| Con ID y «Aceptar» | `analitica.js` define `gtag` y descarga `gtag.js` **una sola vez** (si ya hubiera una etiqueta de Google en la página, no pone otra). Manda `consent default` (anuncios denegados, solo analítica concedida), `js` y `config` con las señales de Google y la personalización de anuncios apagadas. Cada visita a una página cuenta un `page_view`. |
| Se arrepiente («Solo las necesarias» sin recargar, o «Preferencias de cookies» del pie) | Se frena la medición, `gtag('consent','update', analytics_storage: denied)` y se borran las cookies `_ga`, `_ga_<ID>`, `_gid`. |

El atributo solo se escribe cuando se cumple TODO (`website._dcasa_analitica_html`): ID válido, aviso de cookies
encendido, `DCASA_ENTORNO=produccion`, visita que no es del personal y página sin datos de la persona.

### Sin doble carga

Odoo, con la clave puesta, mete en el `<head>` de TODAS las páginas su propio
`<script src="https://www.googletagmanager.com/gtag/js?id=…">` y un `gtag('config', …)` (plantilla `website.layout`,
etiquetas `#tracking_code` y `#tracking_code_config`). Esa etiqueta se descargaba **antes** de que la persona aceptara
(solo ponía el «modo de consentimiento» en «denegado»): no cumple lo que D'CASA promete. `analitica_templates.xml` quita
esas dos etiquetas, y `analitica.js` además revisa si ya hay una etiqueta de Google en la página antes de poner la suya.
Las pruebas lo cuidan (la página no trae `tracking_code` ni `googletagmanager`; el navegador pide `gtag.js` una vez).

### Aviso de cookies y borde al guardar

Al guardar el ID **desde la pantalla de Ajustes** (`website._dcasa_analitica_guardar`) se enciende el aviso de cookies si
estaba apagado y se marca «volver a armar todo» en el borde. Si alguien escribiera la clave por otro camino (código, el
formulario nativo de Odoo), eso no pasa: con el aviso apagado no carga nada (nadie puede aceptar), así que no hay riesgo,
pero tampoco medición hasta encender el aviso (Meta y el mapa también lo usan). No se sobrescribe `write` ni `create` de
`website` a propósito: serían métodos públicos nuevos por RPC (`dcasa_base:TestSuperficieRpc`).

### Validación del ID

Solo se aceptan IDs de medición de GA4 (`G-` y letras mayúsculas o números). Se quitan espacios y se pasa a mayúsculas
si lo copiaron con ellos. Los códigos `GTM-…` (Tag Manager) y `UA-…` (el Analytics anterior) se rechazan al guardar con un
mensaje claro: un contenedor de Tag Manager puede cargar cualquier etiqueta de terceros sin que nadie lo vea en el código.

## Eventos (nada inventado, nada personal)

| Evento | Quién lo manda | Qué lleva |
|---|---|---|
| `page_view` | `gtag('config')` al cargar cada página | lo normal de Google (dirección de la página y de dónde llegó) |
| `whatsapp_click` | `analitica.js`, al tocar un botón de WhatsApp (`wa.me`, `api.whatsapp.com/send`, `/whatsapp`) | nada (solo `transport_type: beacon`) |
| `view_item`, `add_to_cart` (ficha y catálogo), `purchase` y páginas virtuales `/stats/ecom/…` | **Odoo** (módulo `website_sale`, `static/src/interactions/tracking.js`), solo cuando `gtag` existe, o sea con las cookies aceptadas | producto (**código público**, nombre en formato título, categoría), precio sin ITBMS, moneda y cantidad; la compra: **número del pedido**, ventas sin ITBMS ni envío (con `tax` y `shipping` aparte), moneda y productos. Nunca nombre, correo ni celular. Ajustes de D'CASA: [SEO.md](SEO.md) › «Qué se mide» |
| `add_to_cart` (un clic de la portada y de la campaña) y `begin_checkout` («Ir a pagar») | `analitica.js` (desde 2026-12-12) | los productos del formulario o del carrito, con los mismos códigos; si la persona aún no eligió cookies, esperan y salen al aceptar |
| Medición mejorada (clics de salida, búsqueda, formularios, descargas) | Google, si la dueña la deja encendida | no lee lo que escribes en los formularios |

**Ojo con `purchase`:** Odoo lo manda al llegar a la página de confirmación del pedido, no cuando la factura queda pagada.
Un pedido con Yappy o Tilopay aún pendiente puede contarse como compra en Google. Para cifras de ventas pagadas, la fuente
es Odoo (Ventas / Contabilidad), no Analytics. Se puede cambiar más adelante (mandar la compra desde el servidor cuando la
factura queda pagada, con el «Measurement Protocol» y un secreto de API que ella crea en Analytics); necesita su «sí».

### Páginas que no se miden

Google recibe la dirección COMPLETA de cada página y de la anterior. Por eso (igual que el píxel de Meta) no se mide:
`/my` (el portal: sus enlaces llevan `?access_token=`), `/mi-cuenta`, `/socios`, `/web` (inicio de sesión), `/odoo`,
`/payment`, `/brian`, `/contactus`, `/shop/address`, `/previsualiza-tu-cuarto`, ni cualquier página con un parámetro
llamado `*token*` o que traiga un correo o un celular (por ejemplo `/shop?search=6000-1234`). Los parámetros de campaña
(`utm_*`, `gclid`, `fbclid`, `msclkid`, `gbraid`, `wbraid`) sí se miden: de ahí sale saber qué anuncio trajo a cada persona. En
esas páginas, con la medición encendida, el sitio pone `<meta name="referrer" content="origin">` para que la página
siguiente solo sepa que vino de dcasapty.com. La lista vive en `models/analitica.py` (`RUTAS_SIN_ANALITICA`) y debe
mantenerse igual a la de `dcasa_meta_eventos/models/website.py` (`RUTAS_SIN_PIXEL`).

## El borde (Cloudflare) y la CSP

**No hace falta tocar el Worker.** La etiqueta la descarga el navegador de `googletagmanager.com` y manda sus visitas a
`google-analytics.com` / `analytics.google.com` (y `regionN.google-analytics.com`). Solo una Content-Security-Policy con
`script-src`, `connect-src`, `img-src` o `default-src` las frenaría, y el Worker solo pone `frame-ancestors 'self'` (y no
pisa la que mande Odoo, que en las páginas del sitio no manda ninguna). Lo cuida `edge/test/analytics.test.ts`: si algún
día el borde estrena una CSP con listas de dominios, esa prueba falla y hay que permitir ahí SOLO lo de Analytics
(`https://www.googletagmanager.com` en `script-src`; `https://*.google-analytics.com https://*.analytics.google.com
https://*.googletagmanager.com` en `connect-src` e `img-src`), con su prueba.

Las páginas guardadas en el borde llevan el ID en `data-dcasa-ga`: al guardar el ID (o cambiarlo) desde la pantalla el
sistema marca «volver a armar todo» (`dcasa.tienda.pendiente`), igual que con el aviso de cookies. El borde ignora los parámetros de campaña en
su llave de caché, así que `/?utm_source=…` se sirve con la misma página (con el ID).

## Qué dirá la política de privacidad (borrador para el abogado)

Solo aparece en `/privacidad` cuando hay un ID válido (la política nunca dice que usamos algo que no usamos):

> **Medición de visitas con Google Analytics**
>
> **Qué usamos.** Google Analytics, de Google, para contar cuántas personas visitan el sitio, qué páginas y productos
> miran, de dónde llegan (por ejemplo, desde un anuncio) y si tocan el botón de WhatsApp, y así saber qué campañas
> funcionan.
>
> **Qué datos, solo si aceptas.** Un identificador de cookie de Google (`_ga`), las páginas y productos que viste, la
> dirección de la que llegaste, el tipo de dispositivo y de navegador y tu ubicación aproximada. Como en cualquier
> servicio de Google, tu navegador se conecta a los servidores de Google, que reciben tu dirección IP. **Nunca le
> mandamos a Google tu nombre, tu correo ni tu celular**, ni medimos las páginas de tu cuenta, de Socios ni las que
> llevan tus datos en la dirección.
>
> **A quién y dónde.** A Google, fuera de Panamá (Estados Unidos y otros países donde Google tiene servidores).
>
> **Base.** Tu consentimiento: sin aceptar el aviso de cookies, la etiqueta de Google ni se descarga.
>
> **Cómo retirarlo.** En «Preferencias de cookies», en el pie de página, o escribiendo a info@dcasapty.com. Ahí mismo
> ejerces tus derechos de acceso, rectificación, cancelación, oposición y portabilidad.

Además, el párrafo de «Cookies» agrega «También usamos las de Google Analytics para contar las visitas, solo si las
aceptas…», y el aviso de cookies dice: «Si aceptas, también medimos las visitas con Google Analytics, sin tu nombre,
correo ni celular.» (corto a propósito: en un teléfono de 360 px el aviso ya ocupa media pantalla con lo de Meta).

Preguntas para el abogado: (1) ¿basta el aviso con «Aceptar» y nada descargado antes para Google Analytics según la Ley
81 de 2019 y el Decreto 285 de 2021, incluida la transferencia a EE. UU.? (2) El texto de arriba. (3) La fecha «Última
actualización» de la política no se mueve al pegar el ID (la sección aparece sola): ¿hay que publicar una fecha nueva?

## Cómo comprobar que quedó bien (el mismo día que se pega el ID)

1. Ventana privada del navegador, `https://dcasapty.com`: antes de aceptar, en las herramientas del navegador › Red no
   debe salir nada de `googletagmanager.com`. Aceptar: sale `gtag/js?id=G-…` una sola vez.
2. En Analytics › Informes › **Tiempo real**: tu visita aparece en unos segundos (con las cookies aceptadas y fuera de
   una sesión de Odoo: el personal con sesión no se mide).
3. O con el script de Playwright, que revisa los tres casos en un navegador limpio:
   `NODE_PATH=/opt/node-tools/node_modules node scripts/verificar_analytics.mjs https://dcasapty.com`
   (contra un Odoo local, con `--simulado`, no sale nada a Google). `NODE_PATH` apunta al Playwright global de la
   máquina de trabajo; en otra, `npm i playwright` y `npx playwright install chromium`, o `CHROMIUM=/ruta/al/chrome`.

## Cómo volver atrás

Vaciar el campo «ID de medición» y guardar: el sitio vuelve a no llevar nada de Google (el aviso de cookies se queda
encendido porque Meta y el mapa lo usan). Para quitar el código: revertir el commit de esta función; sin ella Odoo vuelve a
descargar la etiqueta antes de aceptar si alguien pega la clave desde su pantalla original.

## Pruebas

- `website_dcasa/tests/test_analitica.py`: el ID (formas válidas e inválidas, normalización, mensaje al rechazarlo),
  páginas con y sin medición, lo que dibuja el servidor (sin ID nada; con ID solo el atributo, nunca el `<script>` de
  Google ni lo nativo de Odoo; sin aviso de cookies, fuera de producción o con sesión del personal, nada), la política y el
  aviso de cookies, y la pantalla de Ajustes (la ve un administrador sin «Editor y diseñador», guarda en el campo nativo,
  rechaza `GTM-…`).
- `website_dcasa/tests/test_analitica_navegador.py` (Chrome): sin ID no carga nada ni hay errores en la consola; con ID
  sin aceptar (o «Solo las necesarias») no se pide nada y no existe `gtag`; con ID y «Aceptar» se descarga `gtag.js` una vez
  (aunque se acepte dos veces o ya hubiera una etiqueta), `consent`/`js`/`config` sin datos personales, evento de WhatsApp,
  y arrepentirse borra las cookies `_ga`.
- `edge/test/analytics.test.ts`: el borde no pone una CSP que frene a Google.
- `scripts/verificar_analytics.mjs`: la misma revisión, con Playwright, contra un sitio de verdad.
