# SEO: aparecer en Google y medir lo que pasa

Auditoría técnica del sitio del 2026-12-12 (rama `r2-seo`). Aquí está **qué hay**, **qué se mide**, **cómo verificar el sitio
en Search Console**, **qué páginas se indexan y por qué**, lo que se arregló, lo que quedó como propuesta y las **10 acciones
de SEO orgánico** que más convienen a una mueblería de La Chorrera. Nada de lo que está aquí cambia cómo se ve el sitio, ni
sus textos de marca, ni sus precios; no hay cifras ni reseñas inventadas.

Documentos hermanos: [ANALITICA.md](ANALITICA.md) (Google Analytics tras el aviso de cookies), [META_EVENTOS.md](META_EVENTOS.md)
(el píxel de Meta) y [SEGURIDAD_ACCESO.md](SEGURIDAD_ACCESO.md) (el borde y los rastreadores de IA).

## En corto (para el dueño)

- El sitio **ya está bien armado para Google**: una dirección canónica por página, `robots.txt` y `sitemap.xml` abiertos,
  datos estructurados con los datos reales de la tienda y del producto, y las páginas privadas (entrar, cuenta, chofer,
  Socios) marcadas para que Google no las muestre.
- Esta ronda arregló lo que **Google leía mal**: la página de contacto salía con el título «Contact Us» y un texto de
  ejemplo de Odoo; «Visítanos», la política de privacidad y los términos no tenían descripción; al pegar un enlace en
  WhatsApp salían títulos internos («D'CASA: página Visítanos», «Products»); el carrito y el estado de un pago se podían
  indexar; y **`/website/info` mostraba a cualquiera la lista de módulos instalados** (Nómina, Conversaciones de Juan…) y
  estaba en el sitemap. Ahora esa página es solo del personal.
- **Lo que falta no lo puede hacer el sistema, es tuyo:** (1) verificar `dcasapty.com` en Google Search Console (paso a
  paso más abajo), (2) pegar el ID de Google Analytics (ANALITICA.md), (3) completar la ficha de Google de la tienda
  (acción 1 de la lista) y (4) decidir si Google puede mostrar «Agotado» junto a cada mueble.
- **No se puso ningún ID real.** Search Console y Google Analytics se pegan en una sola pantalla del administrador:
  **Sitio web › Configuración › Google Analytics** (o Ajustes › Google Analytics).

## Qué hay (lo que Google lee)

| Qué | Cómo está | Dónde vive |
|---|---|---|
| `<html lang>` | `es-419` en todo el sitio; un solo idioma, así que no hay `hreflang` | Odoo |
| Título y descripción | Portada y contacto con SEO propio (`Mueblería en La Chorrera \| D'CASA Panamá`, `Contáctanos \| D'CASA Panamá`); catálogo, Visítanos, privacidad y términos dicen el suyo desde su plantilla; cada categoría, la suya con su nombre; cada ficha usa el nombre del mueble y su descripción | `models/website.py` (`SEO_PORTADA`), `models/seo.py` (`SEO_PAGINAS`), `views/seo_templates.xml` |
| Etiquetas al compartir (`og:`/`twitter:`) | El mismo título y la misma descripción que Google; la ficha usa el nombre del producto y su foto | `models/seo.py` (`_dcasa_meta_social`) |
| Dirección canónica | `rel="canonical"` sin parámetros (`?order=`, `?attribute_values=`, `?search=`); `/shop/<categoría>/<producto>` apunta a `/shop/<producto>`; `www` → sin `www` (301); `/shop/` → `/shop` (301) | Odoo + `edge/src/routing.ts` |
| Un solo `<h1>` por página | Sí (portada, catálogo, categorías, ficha, Visítanos, legales, contacto) | plantillas |
| Texto alternativo de las fotos | Fotos de producto: el nombre del mueble en formato título («Cama King Beige 6877») y, en las demás fotos, «… - foto 2», «… - foto 3» (antes: «CAMA KING BEIGE 6877», «Cama king (2)»). Las fotos de adorno de la portada llevan `alt=""` a propósito | `models/seo.py` (`alt_de_foto`) |
| `robots.txt` | Deja rastrear todo (a propósito: Google tiene que poder leer el `noindex`), apunta al sitemap y pide a los rastreadores de IA que **entrenan** modelos que no lo usen (política «equilibrada»: los que buscan y responden sí pueden). Se sirve desde Odoo, sin pasar por la caché del borde ni por la puerta | `dcasa_seguridad`, `edge/src/routing.ts` |
| `sitemap.xml` | Una sola lista con **todas las fichas publicadas**, **las categorías**, la portada, el catálogo, Visítanos, contacto, privacidad, términos, Socios y la campaña mientras esté activa. Cada ficha lleva `lastmod` (su última modificación). Odoo lo guarda 12 horas: un mueble nuevo entra al sitemap dentro de ese plazo | `models/seo.py` (`_enumerate_pages`) |
| Datos estructurados (JSON-LD) | **Todas las páginas:** `Organization` (nombre, dirección web, logo). **Portada:** además `FurnitureStore` (nombre, teléfono, correo, dirección, coordenadas, redes) y `WebSite` (nombre del sitio). **Ficha:** `Product` (nombre en formato título, foto, **SKU = código público**, **precio real** sin ITBMS y moneda, descripción) y `BreadcrumbList`; con varias medidas, `ProductGroup` (con `productGroupID` = el código del mueble) y una oferta por medida. **Sin** `aggregateRating` salvo las opiniones publicadas de quienes compraron, **sin** rango de precios, **sin** horarios inventados | `models/website.py`, `models/producto.py`, `models/seo.py` |
| Disponibilidad en la ficha de Google | **Apagada de fábrica.** Si se enciende: `InStock` / `LimitedAvailability` / `OutOfStock` con la misma regla de la ficha («Disponible», «Quedan pocas», «Agotado»), nunca el número. Ver «Para decidir» | `models/producto.py`, `dcasa_catalogo/models/product.py` |
| Medición | Google Analytics 4 tras el aviso de cookies (apagado hasta pegar el ID) | [ANALITICA.md](ANALITICA.md) |

Datos reales que usa el JSON-LD (los de `CLAUDE.md`): D'CASA Panamá · +507 6026-1919 · info@dcasapty.com · frente al Parque
Libertadores, diagonal a la Discoteca Seven, La Chorrera, Panamá Oeste. Salen de la ficha de la empresa en Odoo: si allí
cambian, el JSON-LD cambia solo.

## Qué páginas se indexan y por qué

| Página | ¿Indexa? | Por qué |
|---|---|---|
| `/` (portada), `/shop`, `/shop/category/<categoría>`, `/shop/<producto>` | **Sí** | Es lo que se busca en Google: la tienda, cada categoría y cada mueble. Van en el sitemap |
| `/visitanos`, `/contactus`, `/privacidad`, `/terminos` | **Sí** | Dicen dónde está la tienda y cómo escribirle; Google las pide para confiar en una tienda |
| `/socios`, `/socios/premios`, `/socios/terminos`, `/vendedores/terminos` | **Sí** | Es el programa público (cómo funciona); en el sitemap |
| `/promociones` (la campaña) | **Sí, mientras la campaña esté activa** | Fuera de sus fechas devuelve 404 y sale del sitemap |
| `/shop?search=…`, `/website/search` | No (`noindex, follow`) | Resultados de búsqueda: duplican el catálogo; se sigue a las fichas |
| `/shop/page/2…` | No (`noindex`, Odoo) | Las fichas se descubren por el sitemap; evita páginas casi iguales |
| `?order=…`, `?attribute_values=…`, `?tags=` | La que manda es la canónica | Variantes de la misma página |
| `/shop/cart`, `/shop/checkout`, `/shop/address`, `/shop/payment`, `/shop/confirmation`, `/payment/*` | **No** (`noindex`, nuevo en esta ronda) | Son de una persona y de su carrito |
| `/my/*`, `/mi-cuenta`, `/web/login`, `/web/signup`, `/web/reset_password`, `/socios/registro`, `/socios/cuenta`, `/socios/pin/*`, `/choferes`, `/previsualiza-tu-cuarto`, `/shop/foto`, `/u/`, `/entrega/`, `/dcasa/doc/…`, el panel (`/odoo`, `/master`) | **No** | Cuenta, entrada o datos de una persona. Algunas llevan `noindex` en la cabecera (`X-Robots-Tag`) y otras el borde las bloquea o las manda a iniciar sesión |
| `/website/info` | **No existe para el público** (404) | Era la página «Odoo Information» con la lista de módulos instalados |
| `/dcasa/*` (imágenes, carrito de un clic, API) | No son páginas | Las rutas internas devuelven redirecciones, imágenes o JSON |
| Todo el sitio de pruebas (staging) | **No** (`X-Robots-Tag: noindex, nofollow`) | Para que nunca compita con el sitio real |

**Por qué `noindex` y no `Disallow` en `robots.txt`:** si `robots.txt` prohíbe una página, Google no la abre y no ve su
`noindex`; si alguien la enlaza, puede quedar en Google «sin contenido». Con `noindex` y rastreo permitido, Google entra, lee
«no me muestres» y la quita. Por eso `robots.txt` solo trae el sitemap y la política de IA.

## Qué se mide (Google Analytics 4)

Apagado hasta pegar el ID. La etiqueta de Google **solo se descarga si la persona acepta las cookies** (el aviso del sitio) y
nunca para el personal con sesión ni en el sitio de pruebas. Detalle de privacidad y de las páginas que no se miden:
[ANALITICA.md](ANALITICA.md).

| Evento (nombre estándar de GA4) | Cuándo | Quién lo manda |
|---|---|---|
| `page_view` | cada página | Google (`config`) |
| `view_item` | abrir la ficha de un mueble (y al cambiar de medida) | Odoo, con el código público |
| `add_to_cart` | «Agregar al carrito» desde la ficha o el catálogo | Odoo, con el código público |
| `add_to_cart` | «Agregar» de un clic de la portada y de la campaña | **`analitica.js`** (nuevo: antes no mandaba nada) |
| `begin_checkout` | llegar a «Ir a pagar» (`/shop/checkout`); no se repite si recargas con el mismo carrito | **`analitica.js`** (nuevo: Odoo solo mandaba una «página virtual») |
| `purchase` | la página «Gracias por tu compra» | Odoo, ahora con el número del pedido y las ventas sin ITBMS |
| `whatsapp_click` | tocar un botón de WhatsApp | `analitica.js` |
| `search`, `click`, `file_download`, `scroll` | medición mejorada (si se deja encendida en Google) | Google |

**Un mismo mueble, un mismo código en todo el recorrido:** `item_id` = el código público (`DC-K7M4PX`, el mismo SKU del JSON-LD)
en `view_item`, `add_to_cart`, `begin_checkout` y `purchase`. Antes Odoo mandaba la referencia del proveedor en unos, el código de
barras o el id en otros: Analytics habría contado tres muebles donde hay uno. `item_name` va en formato título.

**`purchase`:** `transaction_id` = el número del pedido (el que ve la vendedora), `value` = ventas **sin ITBMS y sin el
envío** (criterio contable de D'CASA), con `tax` y `shipping` aparte. Un evento que nace antes de que la persona acepte las
cookies espera y sale al aceptar; si no acepta, se descarta.

**Límite conocido:** Odoo manda `purchase` al llegar a la confirmación del pedido, no cuando la factura queda pagada. Un pedido con
Yappy o Tilopay pendiente puede contarse. Las **ventas pagadas** siempre se leen en Odoo. Cambiarlo (mandar la compra desde el
servidor al quedar pagada, con el Measurement Protocol) necesita tu «sí» y un secreto de API que se crea en Analytics.

En Analytics, cuando ya salgan datos: Administrar › Eventos › marca como **evento clave** `purchase`, `begin_checkout` y
`whatsapp_click`.

## Cómo verificar el sitio en Search Console (se hace una sola vez)

Search Console es gratis y te dice **con qué búsquedas aparece el sitio, cuánta gente entra desde Google y qué páginas
tienen problemas**. Necesitas la cuenta de Google del negocio.

**Opción A (la recomendada): propiedad de dominio con el registro DNS.** Cubre `http`, `https`, `www` y cualquier subdominio, y no
depende de nada del sitio.
1. Entra a <https://search.google.com/search-console> › **Agregar propiedad** › **Dominio** › escribe `dcasapty.com`.
2. Google muestra un registro **TXT** (empieza por `google-site-verification=`). Cópialo.
3. En Cloudflare › el dominio `dcasapty.com` › **DNS** › **Agregar registro** › Tipo **TXT**, Nombre **@**, Contenido: lo
   que copiaste › Guardar.
4. Vuelve a Search Console y toca **Verificar** (puede tardar unos minutos).

**Opción B: archivo HTML** (si prefieres no tocar el DNS).
1. En Search Console › **Agregar propiedad** › **Prefijo de URL** › `https://dcasapty.com/` › método **Archivo HTML**.
2. Google te da un archivo llamado, por ejemplo, `google1234567890abcdef.html`. **No lo subas a ningún lado**: copia solo su
   nombre.
3. En Odoo: **Sitio web › Configuración › Google Analytics** (o Ajustes › Google Analytics) › bloque **Search Console** › pega el
   nombre en «Archivo de verificación» › **Guardar**. (Si pegas la línea completa que trae el archivo,
   `google-site-verification: google….html`, también sirve.)
4. Vuelve a Search Console y toca **Verificar**. El sitio ya responde en `https://dcasapty.com/google1234567890abcdef.html` con
   lo que Google espera.

Es el campo nativo de Odoo (`website.google_search_console`); la pantalla de Odoo donde normalmente se pega (Ajustes › Sitio web)
es del grupo «Editor y diseñador», que en D'CASA nadie tiene, y por eso hay esta pantalla. Si el nombre no tiene la forma
`google` + 16 letras o números + `.html`, la pantalla no lo guarda y dice por qué.

**Después de verificar:**
1. **Sitemaps** › agrega `https://dcasapty.com/sitemap.xml` › Enviar. Debe decir «Correcto».
2. **Inspección de URLs** › pega `https://dcasapty.com/` › **Solicitar indexación** (la portada, la tienda y tus 5 o 6 muebles
   más importantes). No hace falta repetirlo: el sitemap hace el resto.
3. **Configuración › Vinculaciones › Google Analytics**: vincula Search Console con la propiedad de Analytics para ver las dos
   cosas juntas.
4. Una vez por semana, 5 minutos: **Rendimiento** (qué búsquedas traen gente y en qué posición), **Indexación › Páginas** (qué
   páginas no se indexan y por qué; deben estar fuera las del carrito, el pago y las cuentas, y nada más) y **Experiencia**
   (velocidad en el celular).

## Lo que se arregló en esta auditoría (2026-12-12)

| Hallazgo | Antes | Ahora |
|---|---|---|
| `/website/info` | Pública, en el sitemap, con la lista de módulos instalados (Nómina, Conversaciones de Juan, Socios…) y el título «Odoo Information» | 404 para el público, solo para el personal; fuera del sitemap (`controllers/seo.py`) |
| Descripción de `/visitanos`, `/privacidad`, `/terminos` | Ninguna: Odoo pisaba el texto que decía cada plantilla | La que dice cada página, también en `og:description`/`twitter:description` (`views/seo_templates.xml`) |
| `og:title` / `twitter:title` de catálogo, Visítanos, legales y campaña | «Products», «D'CASA: página Visítanos», «D'CASA: marco de página legal» (nombres internos de la vista) | El título de la pestaña («Catálogo \| D'CASA Panamá», «Visítanos \| D'CASA Panamá»…) |
| Descripción de las categorías (`/shop/category/…`) | Todas decían la descripción de toda la tienda (duplicadas para Google) | Cada una dice la suya con su nombre real: «Recámaras en D'CASA Panamá, La Chorrera. Precios claros y entregas en Panamá Oeste, Panamá y Colón. Escríbenos por WhatsApp.» (lo que el sitio ya promete; si el dueño la escribe en el editor, manda la suya) |
| `/contactus` | Título «Contact Us» y descripción «Esta es la página "Contáctenos" del sitio web» (texto de ejemplo de Odoo; está en el sitemap) | «Contáctanos \| D'CASA Panamá» y una descripción real con WhatsApp y la dirección (no pisa lo que escriba el dueño en el editor) |
| `/shop/cart`, `/payment/status`, `/socios/registro` | Indexables | `noindex` (cabecera `X-Robots-Tag` y `<meta name="robots">`) |
| Sitemap | Sin fechas (solo `/contactus` la traía) | Cada ficha lleva `lastmod` |
| JSON-LD de la ficha | `url` con `?attribute_values=4`, distinta de la canónica; última miga en MAYÚSCULAS | `url` = la canónica (producto de una medida); la miga y el grupo en formato título |
| JSON-LD de la portada | Sin `WebSite` | `WebSite` con el nombre y la dirección reales |
| Fotos de la ficha | `alt` = nombre interno en MAYÚSCULAS o el nombre del archivo | `alt` = nombre en formato título (+ «foto 2», «foto 3») |
| Eventos de compra de GA4 | Faltaba `begin_checkout`; el «Agregar» de un clic de la portada no mandaba nada; el mismo mueble salía con 3 identificadores; `purchase` sumaba el ITBMS y el envío dos veces | Ver «Qué se mide» |
| Search Console | El campo existía en Odoo pero nadie podía alcanzarlo | Pantalla propia para administradores, con validación |

## Lo que se revisó y está bien (no se tocó)

`www` → sin `www` con 301 que conserva la ruta y la consulta · `/shop/` → `/shop` (301) · `/catalogo` y `/tienda` → `/shop`
(301) · `/terms` → `/terminos` (301) · un solo `<h1>` por página · `lang="es-419"` · canónica sin parámetros · fichas por
`/shop/<categoría>/<producto>` con canónica a `/shop/<producto>` · `robots.txt` y `sitemap.xml` por Odoo directo (el borde no los
guarda ni los filtra, y `Googlebot` nunca se bloquea: `edge/src/bots.ts`) · staging con `noindex, nofollow` en toda respuesta ·
fuentes locales y fotos al ancho justo con `width`/`height` · sin reseñas ni calificaciones inventadas.

## Para decidir (propuestas: no se hicieron porque cambian algo visible o necesitan tu «sí»)

1. **«Decirle a Google si hay existencias»** (ajuste nuevo, **apagado**). Encendido, Google puede mostrar «Disponible»,
   «Quedan pocas» o «Agotado» junto al mueble, igual que la ficha. Riesgo: si el inventario está desactualizado, Google mostrará
   «Agotado» en un mueble que sí tienes (y la ficha ya lo dice a tus clientes). **Recomendación:** enciéndelo cuando el
   inventario esté al día. Está en la misma pantalla, bloque «Existencias en Google». Nota: «Agotado» se publica como
   `OutOfStock` aunque el sitio deje pedirlo y se confirme por WhatsApp (lo que dice la ficha).
2. **Imagen al compartir.** Hoy, al pegar la portada o una categoría en WhatsApp o Facebook sale el logo (892 × 405). Una
   foto de ambiente (la del hero, 1400 × 787) se ve mucho mejor. Es el campo «Imagen para compartir» del sitio en Odoo, que hoy
   nadie alcanza desde pantalla (es del grupo «Editor y diseñador»); se pone con un cambio pequeño de código. No cambia la
   página, pero sí cómo se ve el enlace: **te la enseñamos antes** (regla de diseño).
3. **Horario de la tienda en Google** (`openingHoursSpecification`). El horario real vive en los Ajustes de Juan
   (`dcasa_conversaciones`) y la portada ya lo muestra; falta pasarlo al JSON-LD con un gancho nuevo en ese módulo. No se hizo
   para no tocar un módulo de 2 000 pruebas en esta ronda.
4. **Texto con contenido en cada categoría y en cada mueble.** La descripción para Google de cada categoría ya dice su nombre
   (antes era una sola para todas), pero falta el texto que lee la persona; y muchas fichas usan el texto del proveedor. Google
   premia el texto propio (acciones 3 y 4 de la lista). Lo escribe el dueño o la vendedora; el sitio no inventa contenido.
5. **Ficha de Google de la tienda** (acción 1): es la que más pesa en «mueblería cerca de mí».
6. **Página 404 con título en español** («Page Not Found» sale en la pestaña) y **el enlace oculto «Lista de precios»** (`/shop/
   change_pricelist/1`, que Google sigue y redirige): detalles menores, se pueden quitar con una plantilla.
7. **Un SKU distinto por medida.** Hoy todas las medidas de un mueble dicen el mismo SKU (el código público del mueble) y el grupo lleva
   `productGroupID`. Para las fichas gratuitas de Google Shopping (acción 10) conviene uno por medida; es un cambio de datos
   (nuevo código por variante) que toca el catálogo y Meta: se decide con el dueño antes.
8. **Cloudflare › SSL/TLS › Edge Certificates › «Always Use HTTPS»**: desde esta máquina no se pudo comprobar que `http://` →
   `https://` redirija (el proxy de pruebas sube solo a https). Compruébalo una vez en el panel: debe estar encendido.

## Las 10 acciones de SEO orgánico para una mueblería en La Chorrera

Solo recomendaciones, en el orden en que más suelen mover la aguja para un comercio local. Ninguna lleva cifras prometidas.

1. **Ficha de Google de la tienda (Google Business Profile).** Es lo que sale en el mapa cuando alguien busca «mueblería en La
   Chorrera». Verifica la tienda, completa categoría (tienda de muebles), horario, teléfono, fotos reales de la tienda y de
   los muebles, y pon `https://dcasapty.com/?utm_source=google&utm_medium=perfil` como sitio web. Que el nombre, la dirección y el
   teléfono sean **idénticos** a los del sitio (ya salen igual en el JSON-LD). Responde cada reseña.
2. **Search Console y el sitemap enviado** (la sección de arriba) y revisarlo cada semana: sin esto no sabes qué busca la gente.
3. **Texto propio en cada categoría** (Recámaras, Colchones, Salas, Zapateras, Estantes…): dos o tres párrafos reales, con lo que
   un cliente pregunta (medidas, materiales, cómo elegir) y su descripción para Google (se escribe en el editor,
   «Optimizar SEO»). Las categorías son las páginas que más búsquedas generales pueden traer.
4. **Texto propio en los muebles que más vendes** en vez del texto del proveedor: material, medidas reales, colores, qué incluye,
   para qué cuarto sirve. Empieza por 10 y mide en Search Console cuáles ya traen visitas.
5. **Una página de entregas** (qué zonas cubres: Panamá Oeste, Panamá y Colón, y al interior por encomienda; cómo se pide; qué
   pasa si no está el mueble). Responde la duda que más frena una compra y es una página local que Google entiende. Sin plazos ni
   costos hasta que los confirmes.
6. **Guías cortas que responden preguntas reales**: «medidas de una cama twin, full, queen y king», «cómo medir tu cuarto antes
   de comprar», «cómo escoger un colchón». Cada una enlaza a las categorías. Escríbelas con lo que ya le explicas a la gente por
   WhatsApp.
7. **Fotos que Google Imágenes entienda**: el mueble en un cuarto real, no solo sobre fondo blanco; nombre de archivo descriptivo
   (`cama-king-tapizada-beige.webp`). El texto alternativo ya sale solo con el nombre del mueble.
8. **Opiniones de clientes reales.** El sistema ya publica las opiniones de quienes compraron y pagaron (con tu aprobación) y
   las manda a Google como estrellas del producto. No pongas calificaciones a la tienda en el JSON-LD (Google no las muestra para
   la propia tienda): las de la ficha de Google ya cuentan allá.
9. **Enlaces desde otros sitios de Panamá**: el enlace en Instagram, TikTok y Facebook (que ya están en el JSON-LD), directorios
   locales y de la Cámara de Comercio, y cualquier medio, decorador, constructor o inmobiliaria con quien trabajes. Pocos y
   buenos pesan más que muchos.
10. **Merchant Center (fichas gratuitas de Google Shopping).** El catálogo para Meta (`dcasa_meta_catalogo`) ya tiene precio,
    foto y disponibilidad por mueble: el mismo archivo puede servir para que los muebles salgan gratis en Google Shopping y en
    Imágenes, si Merchant Center lo ofrece para Panamá (se ve al crear la cuenta). Es una cuenta de Google más y se hace
    después de Search Console.

Apoyo técnico que ya está: velocidad en el celular (otro frente, `docs/PRIORIDADES.md`), enlaces entre categorías y fichas por
las migas de pan y el menú, y UTM en lo que publiques en redes para medir qué trae ventas.

## Cómo comprobar que quedó bien

- **Con un ID de prueba** (nunca el real hasta que lo pegues tú): `website_dcasa/tests/test_analitica_eventos_navegador.py` abre
  Chrome de verdad, acepta las cookies y revisa `view_item`, `add_to_cart` (ficha y un clic), `begin_checkout` y `purchase`, y
  que **sin aceptar no sale ninguno**.
- A mano, después de pegar el ID: ventana privada › `https://dcasapty.com` › antes de aceptar, en la pestaña Red no debe salir
  nada de `googletagmanager.com`; acepta, agrega un mueble y llega a «Ir a pagar»; en Analytics › Informes › **Tiempo real**
  deben verse `add_to_cart` y `begin_checkout` (puede tardar un minuto). Detalle en [ANALITICA.md](ANALITICA.md).
- Datos estructurados: <https://search.google.com/test/rich-results> con la dirección de una ficha: debe leer `Product` (con
  precio) y «Migas de pan», sin errores.
- Pruebas automáticas: `website_dcasa/tests/test_seo.py` (títulos, descripciones, `noindex`, sitemap, JSON-LD, Search Console,
  fotos), `test_analitica_eventos.py` (lo que el servidor escribe para los eventos de compra),
  `dcasa_catalogo/tests/test_disponibilidad_google.py` y `edge/test/seo.test.ts`.

## Cómo volver atrás

- **Existencias en Google:** apaga el interruptor (o no lo enciendas): Google no recibe nada de existencias.
- **Search Console:** vacía el campo y guarda.
- **Eventos de GA4:** vacía el ID de medición (ANALITICA.md) y el sitio no lleva nada de Google.
- **`/website/info` para el público:** revierte `controllers/seo.py`.
- Todo lo demás es código: se vuelve atrás revirtiendo el commit de esta rama.

## Dónde está en el código

| Qué | Archivo |
|---|---|
| Títulos, descripciones, `og:`/`twitter:`, `lastmod`, `WebSite`, `alt` de fotos, Search Console | `addons/website_dcasa/models/seo.py`, `views/seo_templates.xml` |
| Pantalla (Search Console y existencias) | `models/seo_ajustes.py`, `views/seo_ajustes_views.xml` |
| `noindex` del recorrido de compra | `models/buscador.py` (`robots_de`) |
| `/website/info` | `controllers/seo.py` |
| JSON-LD de la ficha | `models/producto.py`, `controllers/main.py` (migas), `dcasa_catalogo/models/product.py` (disponibilidad) |
| Eventos de GA4 | `models/analitica_eventos.py`, `controllers/analitica.py`, `views/analitica_eventos_templates.xml`, `static/src/js/analitica.js` |
| Guía | `addons/dcasa_guia/data/guia.json` (`google-search-console`, `google-existencias`) |
