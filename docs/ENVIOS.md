# Envíos: la calculadora (`dcasa_envios`)

Pedido de la dueña (2026-11-06): «vamos a poner este sistema en el menú donde están los envíos [el HTML de la propuesta
del 4 nov] … recuerda el problema del scroll … y refactoriza bien este código para que el día de mañana, si tenemos
nuestra propia flota de envíos, el cliente pueda calcular cuánto se le cobrará por envío desde la página web».

## En palabras sencillas

- **Envíos › Calculadora** (todo el equipo): se escribe a dónde va el envío como lo dice el cliente («Villa Lucre»,
  «urb. Costa Verde», «cerca del hospital de Chorrera», «sanmiguelito», con errores de dedo) y sale cada lugar con su
  **precio**, los km desde la tienda, el **desglose**, «**Copiar el precio**» (el texto listo para mandarle al cliente)
  y «**Ver la ruta en Google Maps**» desde la tienda. Filtros por tipo (barrios, edificios y PH, lugares conocidos,
  corregimientos) y por distrito o provincia. Si no lo encuentra: «¿Quisiste decir…?» y «**Agregar este lugar**» (queda
  el nombre de quien lo agregó y la fecha). Abajo, «**Calcular por kilómetros**» (con casilla de peaje) para una
  dirección exacta medida en Google Maps, y la **tabla por tramos**.
- Mientras Gerencia no apruebe la tarifa, arriba dice **«Tarifa en revisión: estos precios todavía no se usan con
  clientes»**. Brian dice lo mismo.
- **Envíos › Lugares** (todo el equipo puede verla; solo Gerencia edita o archiva): la lista completa con el precio de
  hoy. Se exporta a Excel con «Exportar» de Odoo (columna «Precio del envío») solo los administradores: Gerencia trae el
  permiso «Exportar», pero desde el 2026-11-20 solo baja facturas y ventas (`dcasa_base/models/exportar.py`), no esta
  lista.
- **Envíos › Tarifa** (Gerencia y administradores): el mínimo, los dos precios de referencia («a A km cuesta $X» y «a
  B km cuesta $Y»), el redondeo, «cotizar aparte desde», los **cargos aparte** (viático, honorarios, peaje u otros),
  **subir o bajar todo en %** (±5 % con un toque), **Aprobar la tarifa** (queda quién y cuándo), el historial de cada
  cambio y «**Cargar lugares y tarifa desde el archivo**».
- La pantalla **baja con la rueda y con el dedo** y en el celular deja 16 px de margen, sin scroll de lado.
- **Enlace para choferes** (Envíos › Tarifa, abajo; Gerencia y administradores): un solo enlace para todos los
  choferes, sin usuario ni clave. Buscan el lugar y ven **solo** el nombre, la zona, el precio **desde D'CASA** y la
  ruta en Google Maps; nunca los km ni la tabla. «Usar mi ubicación» viene **apagado** y solo Gerencia lo enciende.
  Ver [Enlace para choferes](#enlace-para-choferes).
- **Los datos no están en el repositorio** (es público y la dueña no dio su «sí» para subir la matriz ni los precios):
  Gerencia sube el archivo.

## Cargar los datos

1. Envíos › **Tarifa** › «**Cargar lugares y tarifa desde el archivo**» (o, si la calculadora está vacía, el botón que
   sale ahí mismo para Gerencia).
2. Subir el mismo **`envios-dcasa.html`** de la propuesta (o un JSON `{"lugares": [...], "ajustes": {...},
   "agregados": [...]}`; también sirve solo la lista de lugares). Se leen sus tres bloques `<script
   type="application/json">`: `lugares`, `ajustes` (la tarifa) y `agregados-datos` (lo que se agregó a mano en el HTML).
3. Elegir si se cargan los lugares, la tarifa o los dos, y tocar **Cargar**. Al terminar sale un resumen (y queda en el
   historial de la tarifa): nuevos, actualizados, sin cambios, archivados, respetados y omitidos con su motivo.

Volver a cargar es seguro:

- **No duplica.** Cada lugar del archivo tiene una llave: nombre + tipo + distrito + corregimiento, sin tildes ni
  mayúsculas. Si dos lugares distintos comparten la llave (el archivo real tiene 140 casos, p. ej. dos «El Cigual» en
  Los Díaz), se emparejan por sus coordenadas.
- **No toca lo de Odoo:** ni los lugares que el equipo agregó en Odoo, ni los del archivo que Gerencia cambió o archivó
  en Odoo (quedan marcados «Cambiado en Odoo»; para que el archivo vuelva a mandar en uno, su ficha tiene «Que mande el
  archivo otra vez»).
- **Archiva** (no borra) los que ya no vienen en el archivo; si vuelven, vuelven a la lista.
- **La tarifa** del archivo reemplaza a la de Odoo solo si se marca. Si cambia algo, vuelve a revisión. El «aprobada»
  del archivo no cuenta: se aprueba en Odoo.
- Si la tarifa del archivo trae un número que no sirve, no se cambia nada (ni los lugares).
- Medido con el archivo real (11 299 lugares): la primera carga tarda unos 2 s y volver a cargarlo, menos de 1 s.

## La fórmula (`motor/tarifa.py`)

Se define con tres precios que Gerencia conoce: el **mínimo** y dos puntos, «a A km cuesta $X» y «a B km cuesta $Y»:

```
por_km = (Y − X) / (B − A)          salida = X − A × por_km          f = 1 + ajuste % / 100
base(km) = máx( redondear(mínimo × f), redondear( máx(mínimo, salida + por_km × km) × f ) )
total = base + cargos aparte
```

- `redondear` lleva al múltiplo de $1, $5 o $10, hacia arriba o al más cercano; «No redondear» deja los centavos.
- Cargos aparte, cada uno con su forma: fijo por viaje, por cada km, fijo si el viaje llega a cierto km, por km después
  de cierto km, o solo si la ruta pasa por peaje. Cuentan si están marcados «Se cobra» y el monto es mayor que cero;
  con «Sube con el %», también los mueve el ajuste.
- Sin precio (se **cotiza aparte**): más lejos que «cotizar aparte desde», sin carretera, no encontrado o sin medir.
  Con lancha sí tiene precio (y la etiqueta «+ lancha»).
- Nada de cifras de fábrica: una tarifa nueva nace vacía (sin precios) hasta que se carga el archivo o se escriben.

## El buscador (`motor/buscador.py`)

El mismo del HTML: sin tildes ni mayúsculas, abreviaturas («urb.», «res.», «bda.», «hosp», «sanmi»), palabras que
sobran («cuánto cuesta», «llevar», «cerca», «hola»), errores de dedo (Damerau-Levenshtein), nombres escritos juntos o
separados distinto, sinónimos de los tipos de lugar («mall», «super», «policlínica», «metro») y de las zonas
(«chorrera», «la ciudad», «oeste»). Pesa más el nombre que el tipo de lugar y este más que la zona; buscar un distrito o
una provincia trae primero sus corregimientos; a igual puntaje sale el más cercano. Sin resultados, «¿Quisiste
decir…?» por trigramas.

El índice se arma una vez por base de datos y por proceso, en memoria (unos 30 MB y menos de medio segundo con los
11 299 lugares), y se vuelve a armar cuando cambia el parámetro `dcasa_envios.version_lugares`, que sube (con un valor
al azar, no un contador) en cada alta, cambio o baja de un lugar o de la tarifa. Funciona con varios procesos: cada uno
compara su versión con la de la base en cada búsqueda. Buscar no recorre los 11 000 lugares, solo los que comparten
alguna palabra (el resultado es el mismo); con el índice armado, una búsqueda tarda de 5 a 70 ms.

## Una sola fuente de verdad: el motor

`addons/dcasa_envios/motor/` es Python puro, **sin imports de Odoo**: la fórmula (`tarifa.py`), el buscador
(`buscador.py`), lo que se muestra de cada lugar (`tarjeta.py`: chips, zona, precio, desglose, texto para el cliente y
la ruta en Google Maps), los redondeos de JavaScript (`texto.py`) y la lectura del archivo (`archivo.py`). Lo usan la
pantalla (por RPC: no repite la fórmula en JavaScript), Brian (`cotizar_envio`) y, mañana, la web y Juan.

### Paridad con el HTML

El motor es un puerto fiel: mismos pesos, mismo orden de las operaciones y los mismos redondeos de JavaScript
(`Math.round`, `toFixed`, `toLocaleString('es-PA')`, la suma de izquierda a derecha).

- `scripts/envios/paridad.mjs` saca el JavaScript del propio HTML y lo corre en node sobre los datos; escribe los
  esperados (los primeros 10 lugares de cada búsqueda con su tarjeta, las sugerencias, una tabla de km → precio con 8
  tarifas distintas, los tramos y los textos de la regla).
- `scripts/envios/comparar.py` compara con el motor y da el porcentaje.
- En el repositorio solo va un **fixture sintético** (`addons/dcasa_envios/tests/datos/fixture_envios.json`: 39 lugares
  inventados, precios de juguete) con sus esperados sacados del JavaScript en node; `tests/test_motor.py` los compara
  sin base de datos. Para regenerarlos (hace falta el HTML de la dueña, que no está en el repositorio):

```
node scripts/envios/paridad.mjs envios-dcasa.html addons/dcasa_envios/tests/datos/consultas_motor.json \
     addons/dcasa_envios/tests/datos/esperados_motor.json addons/dcasa_envios/tests/datos/fixture_envios.json
```

Resultado el 2026-11-06 con los **datos reales** (en local, sin subirlos): 945 de 946 comparaciones iguales (99.9 %): 54
de 55 búsquedas (con sus 427 tarjetas), 448 precios, 8 tablas de tramos y 8 textos de la regla. La única diferencia es
a propósito: buscar «constructor» rompía el HTML (lee `ABREV['constructor']`, que en JavaScript es una función del
prototipo, y falla); el motor busca normal. Con el fixture: 486 de 486.

## El punto de entrada para la web (mañana)

Datos puros, iguales para cualquier usuario (no dependen de las reglas de quien pregunta):

```python
Lugar = env['dcasa.envio.lugar'].sudo()          # la web llamará con sudo; el equipo, como sí mismo
Lugar.buscar_para_cotizar('villa lucre', tipo=None, distrito=None, limite=20)
# {'texto', 'total', 'resultados': [{id, nombre, tipo, zona, chips, km, km_txt, con_precio, base, extras,
#   total, total_txt, desglose, texto_cliente, url_mapa, dist, prov, corr, cat, ...}], 'sugerencias': [{id, nombre}],
#   'tarifa': {configurada, aprobada, aviso}}

Tarifa = env['dcasa.envio.tarifa'].sudo()
Tarifa.cotizar_lugar(lugar)       # un registro, un id o un dict con la forma del HTML
Tarifa.cotizar_km(34.1, peaje=True)
# {'con_precio', 'km', 'base', 'extras': [{nombre, monto}], 'total', 'total_txt', 'desglose', 'tarifa', ...}
```

Sin `sudo` los puede llamar quien ve los lugares (todo el equipo); un usuario del portal recibe «acceso denegado».

### Cómo se encendería en el sitio (NO está hecho)

Todavía **no hay ninguna ruta pública para clientes** ni nada en el sitio (sería superficie de abuso). La única ruta
pública de envíos es el [enlace para choferes](#enlace-para-choferes), que exige su secreto. El día que D'CASA tenga su
flota y Gerencia lo pida:

1. **Interruptor apagado de fábrica:** un parámetro (p. ej. `dcasa_envios.web_activa`, en Ajustes del sitio, solo
   Gerencia) que por defecto es «no». Apagado, la ruta responde 404.
2. **Solo con la tarifa aprobada:** si `tarifa.aprobada` es falso, la ruta no da precios (responde «escríbenos por
   WhatsApp»), aunque el interruptor esté encendido. Un cambio de precios la devuelve a revisión y la web deja de
   cotizar sola.
3. **La ruta:** `POST /envios/cotizar` (JSON, `auth='public'`, con CSRF del sitio), que recibe `texto` (máx. 120
   letras) o `km`, y devuelve solo los primeros 5 lugares con su `total_txt`, `zona` y `texto_cliente` (sin ids ni
   coordenadas). Por dentro: `buscar_para_cotizar(...)` con `sudo()`.
4. **Límite de peticiones:** en el borde (`edge/`, Worker de Cloudflare) y en Odoo, p. ej. 20 por minuto por IP, con
   Turnstile si se pasa; caché corta de respuestas iguales.
5. **Atribución:** donde se muestren resultados, «Datos de mapas © colaboradores de OpenStreetMap (ODbL) y GeoNames
   (CC BY 4.0)» (los barrios, edificios y lugares conocidos salieron de ahí).
6. **CTA único:** al lado del precio, «Escríbenos por WhatsApp» (+507 6026-1919), como manda la marca.
7. Capturas a la dueña, pruebas (incluida la del límite) y su «sí» antes de staging.

**Juan** tampoco cotiza todavía: espera a que Gerencia apruebe la tarifa. Cuando se encienda, usaría las mismas dos
funciones (y diría «en revisión» si no está aprobada, como Brian).

## Enlace para choferes

Pedido de la dueña (2026-11-09): «generarle un link de calculadora a los choferes … que no vean la tabla de
kilometraje, solamente busquen el lugar y confirmen si ese es el precio, o vean el precio y la dirección en Google Maps
… que la persona desde donde está dé clic y se ponga su ubicación y a partir de ahí se calcule». Decidido: **un solo
enlace secreto para todos** (sin usuario de Odoo) y «Usar mi ubicación» = **el lugar de la tabla más cercano** por sus
coordenadas (gratis, sin API de mapas).

Después (2026-11-09): «quiero que la ubicación por defecto sea nuestra ubicación de D'CASA … por defecto inamovible,
que solamente ellos puedan calcular desde D'CASA hasta el punto … Y si nosotros queremos que ellos desde cualquier
punto de su ubicación puedan medir, que nosotros lo decidamos». Por eso **«Usar mi ubicación» viene apagado** y solo
Gerencia lo enciende (Envíos › Tarifa › «Permitir "Usar mi ubicación"»). El precio siempre es desde la tienda.

### Lo que ve el chofer

- Arriba (en azul): «¿Cuánto cuesta el envío?», la caja **«Busca el barrio, edificio o lugar»** (el mismo buscador de
  la calculadora: sin tildes, abreviaturas, errores de dedo) y la línea «El precio es desde D'CASA hasta el lugar que
  busques». Solo si Gerencia lo permitió: el botón amarillo **«Usar mi ubicación»**, con la línea «Tu ubicación solo se
  usa para buscar el lugar más cercano; no se guarda» (apagado, el botón no sale y `…/cerca` responde 404).
- Cada lugar (hasta 8): el **nombre**, la **zona** («corregimiento · distrito»), el **precio** (el mismo `total_txt` de la
  calculadora, p. ej. «$15»; con lancha, «$70 + lancha») y el botón **«Ver en Google Maps»** (la ruta en carro desde la
  tienda, como la calculadora). Sin resultados: «No encontramos…» y «¿Quisiste decir…?».
- **Sin precio** cuando no toca: si la tarifa no está aprobada, ningún lugar trae precio y arriba dice **«Tarifa en
  revisión: confirma el precio con la tienda»** (el aviso sigue al servidor en cada búsqueda); lo que se cotiza aparte
  (lejos, sin carretera, sin medir) dice **«Se cotiza aparte: confirma con la tienda»**.
- **«Usar mi ubicación»** (solo encendido por Gerencia): el navegador pide permiso; con él, los **3 lugares de la tabla más cercanos a no más de
  3 km**, con su distancia **en metros** («a 300 m de ti»), su precio y la ruta. Si no hay ninguno: «No hay un lugar de
  la tabla cerca de ti: búscalo por nombre o confirma con la tienda». Sin permiso, sin GPS o si tarda, lo dice en
  palabras sencillas y sugiere buscar por nombre.
- **Nunca** ve en la página: los km, la tabla por tramos, el desglose, la fórmula, «Calcular por kilómetros»,
  «Agregar este lugar», ni ids. En la página no aparece la palabra «km». (Ojo: la ruta de «Ver en Google Maps» lleva
  las coordenadas del lugar y Google Maps muestra los km por carretera; ver «Lo que no se puede impedir» abajo.)
- Una página sola (sin el sitio ni el panel), para el celular, con la marca (azul, amarillo solo sobre azul, Anton /
  Oswald / Inter, plana). **Baja con scroll** (el documento entero, sin `overflow: hidden`): probado con el dedo y la
  rueda de verdad.

### Encenderlo, copiarlo y cambiarlo (Gerencia)

Envíos › **Tarifa**, sección **«Enlace para choferes»** (solo Gerencia y administradores la ven):

1. **Encendido** (apagado de fábrica). Encenderlo la primera vez crea el enlace.
2. **Permitir «Usar mi ubicación»** (apagado de fábrica): apagado, los choferes solo buscan el lugar y ven el precio
   desde D'CASA; encendido, también pueden ver el lugar de la tabla más cercano a donde están.
3. **Enlace para choferes**: la dirección completa con su botón de copiar, para mandarla por WhatsApp a los choferes.
4. **Búsquedas de hoy**: cuántas lleva el enlace hoy, de un tope de 1 500 por día (se cuenta desde que arrancó el
   servidor). Al llegar al tope, el enlace responde «llegó a su límite de hoy» hasta el día siguiente y a quien lo creó
   le llega una nota: es mucho más de lo que buscan los choferes, así que puede que el enlace se haya filtrado.
5. **«Crear un enlace nuevo»**: el anterior deja de funcionar al instante (por ejemplo, si se perdió un teléfono, alguien
   dejó de trabajar con la tienda o llegó la nota del tope). Hay que mandarles el nuevo; empieza de 0 búsquedas.

Queda en el historial de la tarifa quién lo encendió o apagó, quién creó cada enlace y cuándo (nunca el secreto: el
historial lo lee todo el equipo). En la Guía: «Darle a los choferes el enlace de la calculadora».

### Seguridad

- **El secreto es la llave:** `secrets.token_urlsafe(24)` (192 bits al azar) en un campo de la tarifa que solo leen
  Gerencia y los administradores (`groups`), también por RPC; `write` ignora el secreto, quién y cuándo si llegan en los
  valores, y también `create`; quien no puede escribir en la tarifa recibe «sin permiso» antes de tocar nada (ni la
  versión del buscador). Se compara en tiempo constante (`hmac.compare_digest`).
- **Rutas** (`controllers/choferes.py`, `auth='public'`, sin sesión: `save_session=False`):
  `GET /envios/choferes/<enlace>` (la página), `POST …/buscar` `{"texto"}` (hasta 60 letras y 6 palabras) y
  `POST …/cerca` `{"lat", "lon"}` (números dentro de Panamá con margen; 404 si Gerencia no permitió la ubicación).
  **Apagado o con otro secreto, las tres responden el mismo 404** de texto plano. Sin CSRF porque el secreto autentica
  (no hay cookie que otra página pueda usar). Cuerpo de a lo sumo 2 KB (`max_content_length`: más grande, 413); un
  JSON roto, anidado mil veces o con un número gigante es un 400, nunca un error del servidor.
- **Solo lo que ve el chofer:** `motor/choferes.py` arma una lista blanca (`nombre`, `zona`, `precio`, `aviso`, `mapa`
  y, cerca, `distancia`). Los lugares se leen con `sudo()` por los métodos privados `_choferes_buscar` y
  `_choferes_cerca` (no se llaman por RPC) **después** de comprobar el enlace; el ACL del portal y del público no cambió.
- **Límites** (en la memoria del proceso de Odoo, como el de Brian; se reinician si el servidor se reinicia):
  60 peticiones por minuto por IP entre las tres rutas (una IPv6 cuenta por su red /64); 300 por minuto entre todas las
  IP (cuenta solo a quien tiene el enlace: sin él nadie se lo gasta a los choferes); **a lo sumo 2 búsquedas a la vez**
  (la tercera recibe «ocupada» al instante, así nadie con el enlace frena el resto de Odoo, que en producción es un
  solo proceso); y **1 500 búsquedas por día** por enlace (ver arriba). Después, 429 con `Retry-After`. Búsqueda: a lo
  sumo 8 lugares; cerca, 3.
- **Nada se guarda ni se indexa:** `Cache-Control: no-store`, `X-Robots-Tag: noindex, nofollow`,
  `Referrer-Policy: no-referrer` (Google Maps no recibe el enlace al tocar «Ver en Google Maps») y CSP con nonce
  (`default-src 'none'`). El borde (`edge/src/routing.ts`) nunca guarda `/envios/choferes/` en caché y escribe
  `/envios/choferes/:token` en su registro (también con idioma delante, `/es/envios/…`, o con letras codificadas). El
  registro de Odoo no guarda las peticiones en producción (`werkzeug` en WARNING, `docker/entrypoint.sh`). La
  ubicación del chofer no se guarda en ningún lado. **Los registros propios de Cloudflare** (Workers Logs, encendidos
  en `edge/wrangler.jsonc`) sí guardan la dirección completa de cada petición, con el secreto, durante su retención:
  los ve solo quien entra al panel de Cloudflare de D'CASA (la dueña y quien ella autorice).
- **Quien tenga el enlace puede abrirlo** (es como una llave compartida): por eso se puede apagar y cambiar en un toque.

#### Lo que no se puede impedir (revisión de seguridad, 2026-11-09)

Quien tenga el enlace ve el precio de cada lugar que busque, y «Ver en Google Maps» lleva las coordenadas del lugar y de
la tienda: Google Maps le muestra los km por carretera. Con mucha paciencia, alguien con el enlace podría ir copiando
lugares y precios y, de ahí, adivinar la fórmula. Una prueba con el índice real: copiar la mitad de los lugares pide
unas 3 900 búsquedas. Con el tope de 1 500 por día eso tarda varios días, y el primer día ya le llega la nota a
Gerencia, que lo corta con «Crear un enlace nuevo». Es lo que se paga por darles el precio sin usuario: el enlace se
manda solo a choferes de confianza.


| | Equipo (vendedora, Caja…) | Gerencia | Administrador |
|---|:---:|:---:|:---:|
| Usar la calculadora, ver la lista de lugares, cotizar por km | Sí | Sí | Sí |
| Agregar un lugar que falta (barrio, edificio o PH, lugar conocido; queda su nombre) | Sí | Sí (también corregimientos) | Sí |
| Editar o archivar un lugar | No | Sí | Sí |
| Borrar un lugar | No | No (se archiva) | Sí |
| Ver, cambiar y aprobar la tarifa; cargar el archivo | No | Sí | Sí |
| Exportar la lista a Excel | No | No (Gerencia solo baja facturas y ventas; 2026-11-20) | Sí |
| Ver, encender, copiar y cambiar el enlace para choferes | No | Sí | Sí |

El servidor lo exige en cada llamada (no solo el menú): `_exigir_gerencia`, los permisos del modelo y, al agregar un
lugar, solo los campos que la persona puede escribir (el origen, quién lo agregó y cuándo los pone el servidor). «Quién
aprobó» lo pone siempre el servidor, aunque alguien mande otra cosa por RPC. Los métodos públicos están en la lista
blanca de `dcasa_base/tests/test_superficie_rpc.py`.

## Brian

`cotizar_envio(lugar? | km? + peaje?, distrito?, limite?)` (lectura, todo el equipo): busca el lugar como lo dice el
cliente o recibe los km; devuelve el precio con su desglose y el texto para el cliente, y dice «en revisión: estos
precios todavía no se usan con clientes» mientras Gerencia no apruebe. Ver [BRIAN.md](BRIAN.md).

## Pruebas

`addons/dcasa_envios/tests/`: el motor sin base de datos (paridad con el HTML y los redondeos de JavaScript), la carga
del archivo (idempotente, respeta lo de Odoo, la tarifa vuelve a revisión), los permisos (también por RPC), cotizar
(el índice se reusa y se rearma con otra versión), el menú y la pantalla en el navegador (buscar, copiar el precio,
«¿Quisiste decir…?», agregar un lugar, calcular por km, el celular sin scroll de lado y **que la pantalla baja con
scroll**: `overflow-y: auto` y `scrollTop` que de verdad se mueve). `dcasa_interfaz/tests/test_scroll.py` también
vigila su regla fuerte.

El enlace para choferes: `tests/test_choferes.py` (el motor sin base de datos: la distancia, los más cercanos y el corte
de 3 km, qué ubicación vale, la lista blanca de claves; las rutas: el mismo 404 apagado u otro secreto, el enlace nuevo
deja sin efecto el anterior, nunca km ni ids, sin tarifa aprobada no hay precios, coordenadas y textos que no sirven,
los límites (por IP y por red IPv6, entre todas las IP, 2 a la vez, el tope del día con su nota a Gerencia), cuerpos
rotos o gigantes sin error del servidor, las cabeceras, «Usar mi ubicación» apagado de fábrica; quién lo ve y lo
cambia, también por RPC, y que nadie elige el secreto al crear la tarifa; la Guía) y `tests/test_choferes_navegador.py`
(a 390 px: busca, ve el precio sin «km», 16 px de margen, **baja con el dedo de verdad**; en la computadora con la
rueda; «Usar mi ubicación» con y sin permiso).

```
PGPASSWORD=odoo TEST_TAGS=/dcasa_envios,/dcasa_interfaz:TestInicioScroll scripts/test.sh dcasa_envios,dcasa_interfaz
```

## Juan cotiza el envío y la promoción del mes

Con el «sí» de la dueña (2026-11-12: «tienes mi sí»; Juan pregunta, como un vendedor, «¿quieres que te lo sume a la
cotización?»). Lo de Juan está en [JUAN.md](JUAN.md) › Reglas (3); aquí, lo de Envíos.

* **Cuándo da precio:** tarifa **aprobada**, el interruptor «Cotizar envíos» de Ajustes de Juan encendido (de fábrica) y un
  lugar claro y **revisado**. Si el lugar es dudoso (varios con el mismo nombre y distinto precio, o más coincidencias de
  las que se muestran), pide un punto de referencia; si es «Cotizar aparte», está «Por revisar» o la tarifa no está
  aprobada, «te lo confirma una vendedora». La dirección exacta del cliente se quita antes de buscar y de la auditoría.
* **`agregar_envio`** pone la línea del envío (transportista «Entrega a domicilio», producto `DCASA-ENTREGA`, con los
  impuestos que diga la posición fiscal de la venta) en la cotización abierta de **esa** conversación y manda el PDF nuevo.
  Solo suma un lugar que `cotizar_envio` cotizó en esa misma conversación; con más de una cotización abierta, pregunta a
  cuál. Nunca toca una venta confirmada ni la de otro cliente.
* **Con la casa ya marcada y la promoción vigente** (2026-12-10, `test_envio_con_casa_marcada`): `_dcasa_envio_poner`
  (Juan, Andrés y la Zona de Ataque) pone el envío con `set_delivery_line` bajo el marcador de contexto `PONIENDO_ENVIO`,
  para que la herencia de `dcasa_ubicacion` no marque la línea ni sume la promoción por su cuenta; la línea del envío es
  la de envío que **no** es la de la promoción. Sin eso quedaban dos líneas «con lugar» y salía «El registro no existe»
  (el mismo error que se vio en la otra tienda el 2026-12-01).
* **Primero la barriada** (la dueña, 2026-12-10): para dar el costo basta la barriada o el sector escrito; la ubicación
  exacta para el chofer se pide cuando el cliente ya dijo que sí ([UBICACION.md](UBICACION.md) › `cotizar_envio` sin
  lugar). Cuando llega, el punto manda: si da otro precio, `_dcasa_ubic_envio_escrito_al_punto` vuelve a poner el
  envío con `_dcasa_envio_poner` (respeta `_dcasa_ubic_no_recalcular`; con pago en curso o venta confirmada, nota en la
  venta y a una vendedora).
* **Frente a los premios de Socios** (la dueña, 2026-11-17): como el premio baja la compra medida (M6), podía
  hacerle perder la promoción y salirle más caro que su descuento. `_dcasa_promocion_si_la_compra_cambia(sin_itbms,
  con_itbms)` contesta «¿cómo quedaría la promoción si la compra fuera otra?» sin tocar nada, y devuelve lo que el
  cliente **deja de pagar** (con los impuestos que lleve la línea, no la base). Van las dos cifras porque la
  promoción puede medir con ITBMS o sin él y una misma línea no mueve igual las dos. Socios la usa para avisar y no
  dejar canjear; el detalle está en [SOCIOS.md](SOCIOS.md).
* **`_dcasa_promocion_volver_a_ofrecer`:** `_dcasa_promocion_sincronizar` solo **quita** o pone al día la línea de la
  promoción; **nunca repone** una que quitó, porque la promoción se ofrece al sumar el envío y no se regala sola. Este
  método la vuelve a poner (con la promoción de **hoy** y la compra de ahora) en una cotización abierta que volvió a
  dar para ella, y es solo para quien sabe que la bajada se deshizo: hoy, Socios al devolver un premio. No toca ventas
  confirmadas ni bloqueadas, no duplica la línea y deja su nota.
* **Promoción de envío** (Envíos › Promoción de envío, Gerencia; modelo `dcasa.envio.promocion`, cuentas en
  `motor/promocion.py`): fechas (inclusive, hora de Panamá), compra mínima **sin ITBMS y después de descuentos y premios
  de Socios** (más de, no igual), provincias con envío gratis, abono fijo para las demás y «no aplica con colchón». La de
  noviembre de 2026 viene cargada (del 1 al 30; más de $200; Panamá y Panamá Oeste gratis; $20 de abono en Colón y el
  interior; no con colchón). En la cotización sale como una línea aparte («Promoción de envío: abono de $20»), exenta del
  tope de descuento de la vendedora **solo mientras siga valiendo**: al cambiar las líneas y antes de confirmar se vuelve a
  revisar (`_dcasa_promocion_sincronizar`); si la compra bajó del mínimo, lleva colchón, se quitó el envío o quedó en $0,
  la línea se quita con una nota en la cotización. **Lo prometido se respeta** (la dueña, 2026-11-12: una cotización de
  noviembre que se confirma en diciembre conserva su envío gratis): la línea guarda el día en que se sumó y los términos
  con que se sumó (`dcasa_promocion_terminos`: promoción, mínimo, zona, gratis o abono y su monto, regla del colchón), y
  la revisión mide la compra contra esos términos, no contra la promoción de hoy, hasta el «Vence el» que tenía la
  cotización cuando se sumó, **nunca más de 30 días** después (si no tenía, 30 días; `vale_hasta`, hora de Panamá).
  Cambiar «Vence el» después no lo alarga ni lo revive; pasado ese día, se vuelve a mirar con la promoción de hoy. Sumar el envío después de que
  terminó la promoción no la da. Si Gerencia cambia o archiva la promoción, vale solo para las cotizaciones nuevas (la
  ficha dice cuántas abiertas la tienen) y una venta confirmada nunca cambia. La marca del lugar de la línea del envío
  solo la escribe el servidor. Al duplicar, la promoción se calcula otra vez con la copia.
* **La frase** (la dueña, 2026-11-12: que no se preste a pensar que no hay descuento) dice el precio normal, lo que D'CASA
  regala o abona, las condiciones y hasta cuándo: «El envío a [lugar] cuesta normalmente $105. Con la promoción de
  noviembre, en compras de más de $200 sin ITBMS, D'CASA te abona $20 del envío: te queda en $85. La promoción es hasta el
  30 de noviembre; después, el envío vuelve a su precio normal. No aplica si la compra lleva colchón.» (cifras de ejemplo).
* **La entrada del Conocimiento** de la promoción no tiene fecha de fin: se borra o archiva al terminar (el precio que da
  Juan sí se apaga solo).

### Lugares «Por revisar»

Un lugar que agrega alguien que no es Gerencia ni administrador nace **«Por revisar»** (la dueña, 2026-11-12). La
calculadora lo usa como siempre, pero Juan no le da ese precio a un cliente («te lo confirma una vendedora») hasta que
Gerencia toque **«Marcar revisado»** en su ficha (queda quién y cuándo; filtro «Por revisar (Gerencia)» en la lista). Los
kilómetros y la provincia de un lugar solo los cambian Gerencia y los administradores. La migración `19.0.1.2.0` dejó
«Por revisar» los lugares que ya había agregado el equipo; los de la tabla cargada nacen revisados.

## A dónde no vamos (2026-12-30)

Pedido de la persona dueña: «tenemos que tener una opción donde podamos poner las zonas a las cuales no vamos o lugares,
para que Juan diga no, allá no vamos, lo siento, pero con mucha educación».

- **Dónde:** *Envíos › A dónde no vamos* (Gerencia y administradores). Se escoge un lugar de la tabla y hasta dónde llega:
  solo ese lugar, su corregimiento, su distrito o su provincia. La ficha dice cuántos lugares se quedan sin envío. Para
  volver a ir se **archiva** y el precio regresa solo: los kilómetros y el estado del lugar nunca se cambian.
- **Qué pasa con un lugar de la lista:** Juan contesta con el estado `no_vamos` (se disculpa, ofrece el retiro en la tienda,
  no da precio y **no** lo pasa a una vendedora por eso); la web no ofrece ni deja pagar «Te lo llevamos a tu casa» (Ferguson
  y «Retiro en tienda» siguen); el enlace de ubicación dice «por ahora no llegamos hasta ahí»; la calculadora, Brian y los
  choferes dicen «no vamos».
- **Cómo está hecho:** `models/no_vamos.py`. El lugar cubierto llega al motor con el estado `no_vamos`, que no está en
  `ESTADOS_CON_PRECIO`: se queda sin precio en un solo sitio (`dcasa.envio.lugar._como_motor` y `_indice`) y de ahí lo
  heredan todos. Guardar una regla sube la versión de la tabla en memoria.
- **Si el cliente escribe solo la zona** («Colón»): es un no si en **todo** lo que se llama así no hay a dónde ir. Con el
  distrito de Colón en la lista pero no la provincia, «provincia de Colón» no se niega; y si un lugar a donde sí se va se
  llama igual, se le pregunta.
- **Una cotización ya mandada:** si después su lugar entra en la lista (o la casa que marca cae ahí), ya no se paga a
  domicilio en línea, no se firma y no sale otro enlace de pago (`dcasa_ubicacion/models/no_vamos.py`): se le ofrece el
  retiro. El equipo lo lee en «¿Cómo se entrega?», «A esa zona no vamos».
- **Lo que no toca:** un envío con el precio que puso una persona en la cotización, ni las ventas confirmadas.
- **La regla guarda su zona:** si después le corrigen el distrito a ese lugar, la regla no se muda. Si al cargar el archivo
  el lugar de una regla «solo ese lugar» se archiva (cambió de nombre), el resumen de la carga lo avisa y la regla sale en
  naranja: hay que escoger el lugar nuevo.
- La regla de Darién (`dcasa_ubicacion/models/flete.py`) sigue aparte: tampoco deja escoger Ferguson.

## El envío no es venta: envíos por pagar al chofer (2026-12-10)

La dueña: «los envíos los tienen que descontar a nivel contable… [los llevan] unos empleados que son externos… hay que
pagarles; si no, se inflaría la contabilidad». Lo que el cliente paga por el envío se le debe al chofer: no es venta.
El detalle para la contadora (qué asienta cada paso) está en
[CONTABILIDAD.md](CONTABILIDAD.md#el-envío-no-es-venta-envíos-por-pagar-al-chofer-para-la-contadora).

- **Envíos › Ajustes de envíos por pagar** (Gerencia y contabilidad): la cuenta de pasivo (la escoge la contadora; no
  sirven la de proveedores, la de un impuesto ni la de anticipos de clientes), el chofer de siempre y el diario con que
  se le paga. **Vacíos de fábrica: con la cuenta vacía todo sigue como hoy.**
- Con la cuenta puesta, la factura del cliente sigue igual (productos y envío), pero las líneas de envío (el envío por
  zona, el de la tienda web, el flete y la línea de la promoción) van a esa cuenta y no a ventas, y **quedan marcadas**
  en el asiento. Lo que se le debe al chofer sale de las líneas marcadas: cambiar o vaciar la cuenta después no deja
  nada varado (se paga contra la cuenta donde quedó), la nota de crédito sigue a la factura que devuelve (la de una
  factura de antes de la cuenta vuelve por ventas), «Duplicar» una factura no copia la deuda con el chofer y una
  factura de varias ventas deja a cada venta con su envío. El «Retiro en tienda» ($0) no es un envío por pagar.
- Cuando Bodega valida la entrega (o, si la factura se publica después, al publicarla) queda **un envío por pagar por
  venta** (aunque salga en dos partes; nunca hace fallar la entrega ni la factura). Aparece aunque falten el chofer o el
  diario: esos dos solo hacen falta para pagarlo, y pagar dice cuál falta. Con los dos puestos, a quien puede pagar le
  llega por Telegram (después de guardar la entrega) la tarjeta con «Permitir» al chofer de siempre.
- **Envíos › Envíos por pagar** (Gerencia y contabilidad): «Pagar al chofer» deja **escoger el chofer que lo llevó**
  (D'CASA trabaja con varios choferes externos; sale el chofer de siempre de la empresa del envío) y hace la factura del
  proveedor y el pago. Una sola vez por venta: si dos personas lo pagan a la vez, a la segunda le dice que ya se pagó
  (también en Telegram). Límites conocidos, sin daño: una tarjeta puede llegar aunque la entrega se haya deshecho
  (tocarla no paga nada), unas pocas consultas más por línea de factura y el freno de acciones por minuto de Brian
  (con muchos despachos en un minuto, alguno queda sin tarjeta y se paga desde la lista); ver
  [CONTABILIDAD.md](CONTABILIDAD.md).
- Promoción del envío gratis: al chofer se le paga lo que pagó el cliente (con el envío gratis, $0; con una promoción
  que solo rebaja, el envío menos la rebaja). **No encender la cuenta durante una promoción de envío gratis hasta que la
  dueña decida** qué se le paga al chofer en ese caso (pregunta abierta, abajo).
- **El Inicio no cambia** («preferiblemente no en el dashboard», la dueña): no hay línea aparte de productos y envíos;
  el cuadre con Contabilidad resta las líneas marcadas. Brian (`reporte_del_dia`) sí da los productos y los envíos
  aparte.

Brian: `envios_por_pagar`, `pagar_envio_al_chofer` (sensible), `ver_ajustes_de_envios_por_pagar` y
`cambiar_ajustes_de_envios_por_pagar` (sensible), de Gerencia y contabilidad (`account.group_account_user`; [BRIAN.md](BRIAN.md)).

Pruebas: `tests/test_por_pagar.py` (de fábrica vacío y como hoy; con la cuenta, el pasivo y su fila en el balance; el
ITBMS; el retiro en tienda; la promoción gratis y la que solo rebaja; Telegram con «Permitir» y «Rechazar»; otro chofer
desde la pantalla; una sola vez; la entrega en dos partes; el abono; Brian y el MCP; las notas de crédito antes y
después de pagar; permisos, agentes de IA y sin sudo; los ajustes; el cuadre con Contabilidad) y
`tests/test_revision_envios_por_pagar.py` (lo que encontró la revisión: la factura de dos ventas, cambiar o vaciar la
cuenta, los ajustes a medias, el anticipo y la factura después del despacho, «Actualizar impuestos y cuentas», la nota
de crédito con la marca, Telegram después del commit, el Inicio sin la línea, la venta por su número, el chofer de la
empresa del envío, las cuentas que no sirven y dos personas que pagan a la vez) y
`tests/test_devoluciones_envios_por_pagar.py` (la segunda revisión: la nota de crédito sigue a su factura, con o sin
enlace, «Duplicar» no copia la deuda y Telegram dice que otra persona lo está pagando).

```
PGPASSWORD=odoo TEST_TAGS=/dcasa_envios scripts/test.sh dcasa_envios
```

## Las dos entregas de la tienda web: a domicilio o retiro en una sucursal de Ferguson (2026-12-15)

**Lo que pasó (pedido S03468, 2026-12-15):** una compra a San Francisco (Ciudad de Panamá, a unos 40 km, con tarifa de la
tabla) pagó solo **$5 de «flete»**. La clienta no pudo escoger: la única opción a domicilio se volvió el flete sin
avisar; creyó que había pagado la entrega a su casa y leyó «aprox. $5 a $15» como el precio del envío.

**La causa, en el código** (`dcasa_ubicacion/models/flete.py` del 2026-12-14): con la «Entrega a domicilio», **toda**
dirección sin precio de la tabla caía en el flete. Dos caminos llevaban ahí con una casa de Panamá:

1. **La dirección escrita** (o un punto sin confirmar): la regla «en Panamá y Panamá Oeste, marca tu casa»
   (`_dcasa_debe_marcar_casa`) miraba `state_id` y `dcasa_provincia`. Odoo **no trae las provincias de Panamá**
   (`res.country.state` no tiene ninguna) y `dcasa_provincia` solo se escribe al guardar un punto: una dirección
   escrita no tiene provincia, la regla no se activaba y se cobraba el flete.
2. **Un punto marcado sin precio:** el precio sale del lugar de la tabla **más cercano a no más de 3 km**
   (`geo.deducir_zona`, `dcasa.ubicacion._precio`). Si ese lugar está **sin revisar** (lo agregó alguien que no es
   Gerencia), sin medir, «cotizar aparte», o no hay ninguno a 3 km, no hay precio aunque la tarifa esté aprobada y la
   zona sí tenga precio en la calculadora: también caía en el flete. (Y mientras la tarifa siga «en revisión», toda
   dirección.)

Sin la base de producción no se puede decir cuál de los dos fue en el S03468; los dos quedan cerrados.

**La regla nueva del dueño (2026-12-15):** el cliente **escoge** entre dos opciones bien separadas, y el $5 **nunca**
reemplaza la entrega a la casa.

- **A. «Te lo llevamos a tu casa»** (la «Entrega a domicilio», `dcasa_por_cotizar`): la tarifa de la tabla desde la
  tienda hasta el punto. Exige el **punto confirmado en el mapa** (una dirección escrita no basta: motivo
  `marcar_casa`; el mapa pregunta «¿Esta es tu dirección?» y el botón dice **«Sí, aceptar»**), el **celular y el
  correo** (`sin_contacto`; el formulario de Odoo ya los pide, el servidor lo vuelve a mirar). Sin el punto, la opción
  sale con «Marca tu casa» en lugar del precio y el botón «Marcar mi casa en el mapa», y **«Confirmar» queda apagado**
  (como con Ferguson sin la casilla; `flete_casilla.js` mira si la opción elegida trae `.o_dcasa_marcar_casa`) hasta
  que marque la casa (al volver, la opción sale con su precio) o escoja otra opción que se pueda pagar. Bajo A va la
  misma línea de la hora de corte que en Ferguson («Antes de las 12 m.: sale hoy…» / «Después de las 12 m.: sale
  mañana…», hora de Panamá; el dueño: después de las 12 no sale ese día hacia la ciudad) **en lugar** de la frase
  general del plazo («máximo 1 o 2 días…»), que la contradecía; el pago y la confirmación siguen con el recuadro del
  plazo. Los dos textos de la hora son los mismos ajustes para las dos opciones. Si la tabla no da precio para
  ese punto (`sin_precio`), la opción **no sale** y arriba se dice: «No llegamos a domicilio hasta tu casa. Elige «Lo
  retiras en una sucursal de Ferguson», «Retiro en tienda» (La Chorrera) o escríbenos por WhatsApp.» con «Corregir mi
  casa» y «Escríbenos por WhatsApp». Lo que ya calcularon Juan, Andrés o la Zona, o un envío que puso una persona, se
  respeta como antes.
- **B. «Lo retiras en una sucursal de Ferguson»** (método nuevo con `dcasa_ferguson`, se crea una sola vez al
  actualizar, después de la entrega a domicilio): cobra el flete de **Ajustes › Sitio web › «Ferguson: lo retiras en
  su sucursal»** (`website.dcasa_flete_transporte`, de fábrica **$5.00**) por llevarlo de la tienda a Ferguson. Ferguson
  lo manda de sucursal a sucursal y **NO lo lleva a la casa**: el cliente lo retira allá y le paga a Ferguson su parte
  al retirar. Debajo, tres líneas cortas: «**$5**: lo llevamos de la tienda a Ferguson.», «Ferguson **NO** lo lleva a
  tu casa: lo retiras en su sucursal y le pagas su envío al retirar.» y la de la hora de Panamá («Antes de las 12 m.:
  sale hoy (lo más probable).» / «Después de las 12 m.: sale mañana (lo más probable).»). La casilla obligatoria:
  «Entiendo que Ferguson NO lo lleva a mi casa: lo retiro en su sucursal y le pago a Ferguson su envío al retirar.»
  (`sin_aceptar`). **Sin la cifra «aprox. $5 a $15»**: se quitó porque se leyó como nuestro precio. Los textos de
  fábrica del 2026-12-14 se cambian solos al actualizar si nadie los había tocado (`_dcasa_ferguson_preparar`).
  El nombre del método no empieza por «Retiro»: Bodega lo despacha (hay que llevarlo a Ferguson), no lo pone en
  «Para retirar en tienda».
- **Qué no lleva Ferguson** (`colchon`): de fábrica, un **colchón** o un **combo con colchón** (`_dcasa_lleva_colchon`
  de dcasa_envios: `dcasa_tipo_combo = colchon`, los «COMBO … + COLCHÓN» y las piezas de un combo de Odoo) y lo de la
  categoría «Colchones» de la tienda (y sus subcategorías). Se cambia en el mismo ajuste («Ferguson no lleva colchones»
  y «Ni de estas categorías»), para cuando entre Servientrega, que sí lleva bultos. Con un colchón y sin precio de la
  tabla para la casa: solo «Retiro en tienda» o WhatsApp.
- **Darién:** ni A ni B (`darien`). **«Retiro en tienda»:** sin cambios, sin cobro.
- **Ferguson nunca llega solo:** si el método escogido deja de servir, Odoo pasa al primero que sirva y ese nunca es
  Ferguson (`_get_preferred_delivery_method`); marcar la casa no cambia Ferguson por domicilio
  (`_dcasa_ubic_elegir_domicilio`).
- **Las tres puertas del servidor** dicen lo mismo (`_dcasa_flete_estado` y `_dcasa_flete_bloqueo`): la lista del
  checkout (`delivery.carrier._is_available_for_order`), `/shop/payment` y `_check_cart_is_ready_to_be_paid`
  (`/shop/payment/transaction`, Tilopay incluido) y `payment.transaction.create` (el enlace de pago, «Pagar» de Mi
  cuenta). **Nunca se toca un pago que ya existe**; un carrito o un enlace de pago de ayer a domicilio con el flete ya
  no abre un pago nuevo («marca tu casa»).
- **Qué escogió, en todas partes:** la orden del panel («Entrega»: A domicilio / Retiro en sucursal de Ferguson /
  Retiro en tienda, `dcasa_entrega_opcion`, y «Aceptó lo de Ferguson»), el PDF del pedido (columna de datos «Entrega» y,
  pagado, «Pagado: $X (incluye el flete de $5)»; la línea «Flete de la tienda a Ferguson (lo retiras en su
  sucursal)»), el recuadro del pago y la confirmación (título con la opción), el correo de confirmación («Entrega: A
  domicilio (te lo llevamos a tu casa).» o «Entrega: Retiro en sucursal de Ferguson.» con el flete y que Ferguson no
  lo lleva a la casa), Mi cuenta (la opción en vez del nombre interno del método) y «Coordinar mi entrega por
  WhatsApp» («… Escogí retirarlo en una sucursal de Ferguson en Chitré: quiero coordinar el envío.» / «… Quiero
  coordinar la entrega a domicilio en La Chorrera.»).
- **Pruebas:** `dcasa_ubicacion/tests/test_flete.py` (el caso S03468 incluido).

Lo de abajo es la primera versión (2026-12-14), que quedó reemplazada por lo de arriba; se deja por la historia.

## El flete hasta la empresa de transporte en la tienda web (2026-12-14, reemplazado el 2026-12-15)

**Lo que pasó:** una compra web de un cliente lejos (fuera de lo que calcula la tabla) se pagó por Tilopay con la
«Entrega a domicilio» en $0 «por cotizar». Con 50 camas habría sido una pérdida grande.

**La regla del dueño (textual):** «Todo pago web que no sea parte de lo que se calcula debe sumarse un flete. El flete no
es lo mismo que el envío: es el envío de la tienda a Ferguson o a la empresa de transporte escogida. Debe incluirse sí o
sí si no es una zona que se calcula (hoy se calcula Chorrera, Arraiján, Ciudad de Panamá; más allá, tipo Colón o más de
100 km, sale "cotizar").» «Nadie puede comprar en Chitré si no paga el flete. Salvo que la persona diga que va a retirar
en la tienda: ahí no se le cobra.» «Si la compra es después de las 12, muy probablemente su envío sea despachado al día
siguiente; si es antes de las 12, muy probablemente se despache el mismo día a provincias cercanas.» Y, el mismo día:
**el flete es $5.00**, lo que cobra la empresa de transporte hasta el destino «suele estar entre $5 y $15
aproximadamente» y **a Darién no se envía**.

Cómo quedó (`dcasa_ubicacion/models/flete.py`, pruebas en `dcasa_ubicacion/tests/test_flete.py`):

- **Cuándo se cobra:** compra de la tienda web (`website_id`), con algo que entregar, con la «Entrega a domicilio»
  (`dcasa_por_cotizar`) y **sin precio de la tabla** para su punto (sin punto confirmado, escrita a mano, lugar «cotizar
  aparte» de más de 100 km como Colón o Chitré, lugar sin revisar o tarifa en revisión). Con precio de la tabla, todo igual
  que antes. Con «Retiro en tienda», nada. Si una persona ya puso un envío o un flete con precio, se respeta. Las
  cotizaciones del panel (Juan, la Zona, una vendedora) no cambian: allí el flete lo cotiza la persona, como hoy.
  **Ojo:** mientras la tarifa siga «en revisión», ninguna dirección tiene precio de la tabla, así que **toda** compra web
  a domicilio paga el flete hasta que Gerencia apruebe la tarifa.
- **Panamá y Panamá Oeste sin la casa marcada** (el dueño, 2026-12-14: «que marquen la casa en el mapa antes de
  pagar»): si la provincia de la dirección de entrega es Panamá o Panamá Oeste y la casa no está marcada en el mapa, **no
  se cobra flete**: la opción dice «Marca tu casa en el mapa para calcular tu envío» y el servidor no deja pagar a
  domicilio (motivo `marcar_casa`) hasta marcarla (o elegir «Retiro en tienda»). Con la casa marcada, la tabla da el
  precio; si aun así no lo da (cotizar aparte), va el flete. `es_provincia_con_tabla`, `_dcasa_debe_marcar_casa`.
- **Cuánto:** Ajustes › Sitio web › **«Flete hasta la empresa de transporte»** (`website.dcasa_flete_transporte`). De
  fábrica **$5.00** (decisión del dueño, 2026-12-14). En el mismo lugar, los textos cortos (ver «En el checkout»; cada
  uno vacío = no sale; la casilla es obligatoria y, vacía, sale la de fábrica). Se dice «aparte» y no «al recibir»
  porque no hay certeza de cómo cobra la transportista.
  Esa pantalla la abren los administradores (la dueña); la ficha de la Guía es `flete-empresa-transporte`.
- **En el checkout** (el dueño, 2026-12-14, segunda vuelta: «demasiado texto y la gente no lee»; corto y asertivo): la
  opción se llama **«Envío a provincia»** con el precio y la palabra «flete» al lado («$5.00 flete»). Debajo, máximo 3
  líneas cortas con ícono (ajustes del sitio; las cifras en negrita):
  «**$5**: lo llevamos a Ferguson u otra transportista.» (el monto sale del ajuste) ·
  «La transportista te cobra aparte el tramo a tu ciudad: aprox. **$5 a $15**.» ·
  y solo la de la hora de Panamá que aplica ahora: «Antes de las 12 m.: sale hoy (lo más probable).» / «Después de las
  12 m.: sale mañana (lo más probable).». Con flete **no** sale además la frase genérica del plazo («máximo 1 o 2
  días…», `_dcasa_plazo_entrega_texto` devuelve vacío: ni en el checkout, ni en el pago, ni en el correo, ni en Mi
  cuenta). Con envío calculado o retiro, todo igual. El resumen ya no dice «por cotizar».
- **La casilla obligatoria:** «Entiendo que la transportista me cobra aparte el envío hasta mi ciudad.» bajo «Envío a
  provincia». Sin marcarla, «Confirmar» no se enciende (`static/src/interactions/flete_casilla.js`); al marcarla se guarda
  en el carrito con fecha y hora (`/dcasa/flete/aceptar` → `sale.order.dcasa_flete_aceptado`, que el equipo ve en la
  orden, bajo la dirección de entrega). El servidor la exige: sin ella, `/shop/payment` no enseña las formas de pago y
  no se abre ningún pago nuevo (motivo `sin_aceptar` de `_dcasa_flete_bloqueo`). Un pago ya en curso no se toca. Una
  venta confirmada no se cambia.
- **Flete en 0** (o dirección en **Darién**, también la comarca Emberá-Wounaan; Guna Yala no, el dueño solo dijo Darién):
  la «Entrega a domicilio» no sale en la lista (`delivery.carrier._is_available_for_order`) y el paso de entrega dice por
  qué, con salida: «Retiro en tienda» o escribirnos por WhatsApp. Marcar la casa en el mapa no la pasa sola a domicilio.
- **El servidor lo cierra de verdad** (no solo el botón): `/shop/payment` enseña el aviso sin formas de pago
  (`controllers/checkout.py`, `_get_shop_payment_errors`); `sale.order._check_cart_is_ready_to_be_paid` frena
  `/shop/payment/transaction` (Tilopay, Yappy y «Pago en la tienda») y la compra en $0; y **cualquier transacción de pago
  nueva** de una venta web abierta (`payment.transaction.create`: el enlace de pago del portal, «Pagar» de Mi cuenta,
  los enlaces que manda la Zona o Juan cuando la venta es de la web) no se abre si es a Darién, si el flete está en 0 o si
  le toca el flete y la venta no lo tiene (un carrito o un enlace de antes de hoy: «Vuelve al paso de entrega»). **Nunca se
  toca un pago que ya existe**: solo se impide abrir uno nuevo, y con un pago en curso el total no cambia
  (`_dcasa_ubic_no_recalcular`, igual que antes).
- **La línea** es la misma de la entrega de la tienda (`is_delivery`, producto `DCASA-ENTREGA`) con el nombre «Flete hasta
  la empresa de transporte (Ferguson u otra)» y la marca `dcasa_flete_web` (la escribe solo el servidor; si una persona le
  cambia el precio, pasa a ser «de una persona», como las del envío del sistema). **Decisión:** no se usa otro producto
  (`DCASA-FLETE`) porque `DCASA-ENTREGA` ya es «flete y envío» para todo el sistema (`dcasa_invoice.lineas.productos_de_flete`):
  la factura lo imprime en el bloque «Flete y envío», las comisiones y la meta lo tratan como envío y no como venta
  ([ENVIO_Y_COMISION.md](ENVIO_Y_COMISION.md); `dcasa_comision_web` lo cuenta en «envío») y, con la cuenta de envíos por
  pagar puesta, va al pasivo y se le paga al chofer que lo lleva a la empresa de transporte ([CONTABILIDAD.md](CONTABILIDAD.md)).
- **Cambio de punto:** si el cliente marca su casa y la tabla sí da precio, el flete se cambia solo por el envío calculado
  (con su lugar y la promoción de hoy); si vuelve a quedar sin precio, vuelve el flete. Juan y Andrés pueden sumar su envío
  calculado sobre el flete (`_dcasa_envio_poner` no lo trata como «de una persona»).
- **El envío que ya calcularon Juan, Andrés o la Zona se respeta** («flete solo si no se calcula el envío», 2026-12-14):
  la línea de `_dcasa_envio_poner` (con `dcasa_envio_lugar_id` y el precio de la tabla) no lleva flete, y ni el checkout
  ni `/shop/payment` la cambian por el flete mientras valgan las reglas con que se sumó (`_dcasa_envio_sumado_vale`:
  «Juan cotiza envíos» encendido, tarifa aprobada, lugar activo y con precio). Si dejan de valer, vuelve el flete. Si el
  lugar de esa línea es de Darién, igual se bloquea el pago a domicilio (`_dcasa_flete_envio_calculado`,
  `_dcasa_flete_conservar_envio`). La línea que puso el punto de la dirección (su lugar es el del punto) la sigue
  mandando el punto.
- **La hora** (de **Panamá**, nunca UTC) sale solo en el paso de entrega, con la hora de ahora.
- **Pago, confirmación y correo de confirmación:** un recuadro de dos líneas bajo la dirección: «Flete **$5** hasta la
  transportista.» y el ajuste «El tramo a tu ciudad lo pagas aparte (aprox. **$5–$15**).» (`_dcasa_flete_texto_compra`;
  el bloque del correo lo pone `flete_en_correo` al instalar o actualizar `dcasa_ubicacion`). **Nunca lanza un error.**
  Mi cuenta todavía no lo muestra.
- **Después de pagar** (el dueño, 2026-12-14, tercera vuelta: «el cliente paga los $5 y luego un agente lo contacta para
  coordinar la entrega»): en la confirmación (`/shop/confirmation`) y en el detalle de la compra en Mi cuenta, toda compra
  web **pagada** (un pago en línea hecho) con algo que entregar lleva el botón azul **«Coordinar mi entrega por
  WhatsApp»** con el mensaje ya escrito, solo con el número del pedido y la ciudad: con flete «Hola D'CASA, compré por la
  web el pedido S00123 y ya pagué. Quiero coordinar la entrega a Chitré con la transportista.»; con envío calculado, sin
  la transportista. **Decisión:** con «Retiro en tienda» el botón dice «Coordinar mi retiro por WhatsApp» (el retiro
  también se coordina). Las plantillas están en código (`website_dcasa/models/coordinar_entrega.py`). En Mi cuenta no
  sale si ya se entregó o si ya está el botón de «No pudimos entregarla».
- **El comprobante:** «Descargar mi comprobante» en la confirmación (el PDF del pedido con su llave del portal) y en Mi
  cuenta (el botón que ya bajaba el pedido, con la cuenta de la tienda). En el PDF, la columna de datos dice
  «Pagado: $X (incluye el flete de $Y)» (el flete con su ITBMS, si lleva; `_dcasa_datos`); la línea del flete ya salía en
  el bloque «Flete y envío». No se cambió el diseño del PDF (otra rama lo acorta) ni se enciende la factura automática
  (`sale.automatic_invoice`, decisión fiscal: [TILOPAY.md](TILOPAY.md) §9).

## Decisiones pendientes de la dueña / Gerencia

- **Aprobar la tarifa** (y decidir el redondeo, el viático, los honorarios y el peaje): hasta entonces, «en revisión».
- **Hasta dónde se envía:** decidido (2026-11-06): **«Cotizar aparte desde» = 100 km**. Hasta Colón son unos 90 km
  y cuesta alrededor de $90 (el segundo precio de la tarifa), y es lo más lejos que D'CASA envía; los 100 km dejan un
  margen sobre Colón. Más allá, la calculadora (y Brian) dicen «Cotizar aparte». Lo cambió la dueña en Envíos › Tarifa;
  como todo cambio de la fórmula, la tarifa vuelve a «en revisión» hasta aprobarla otra vez.
- **Bajar la lista a Excel:** decidido (2026-11-06): «es innecesario». La lista se ve en Envíos › Lugares; el «Exportar»
  de Odoo queda solo para los administradores (Gerencia lo trae desde el 2026-11-19, pero limitado a facturas y ventas:
  esta lista no) y no se agrega un botón propio.
- **La web:** encenderla cuando haya flota propia (pasos de arriba), con su «sí».
- **Las dos entregas de la tienda web (2026-12-15):** hecho; Ferguson en $5.00 (Ajustes › Sitio web). Falta que
  Gerencia apruebe la tarifa y revise los lugares «por revisar»: mientras la tarifa esté «en revisión», o el lugar
  más cercano a la casa (a 3 km) esté sin revisar, «Te lo llevamos a tu casa» no se puede pagar (antes pagaba el
  flete). Falta saber cuándo entra Servientrega (lleva colchones): se agrega como otro método y se ajusta lo que
  Ferguson no lleva.
- **Enlace para choferes:** hecho (2026-11-09), apagado de fábrica. Falta que Gerencia lo encienda y lo mande a los
  choferes; los precios salen cuando la tarifa esté aprobada.
- ~~**Juan:** que cotice cuando la tarifa esté aprobada~~: hecho (2026-11-12, arriba). Falta saber de la contadora si el
  envío lleva ITBMS (hoy `DCASA-ENTREGA` no lo lleva).
- **Envíos por pagar al chofer (2026-12-10):** construido y apagado de fábrica. Falta que la contadora escoja la cuenta
  de pasivo y que Gerencia ponga el chofer de siempre y el diario (Envíos › Ajustes de envíos por pagar). Preguntas
  abiertas: con la **promoción del envío gratis**, ¿se le paga algo al chofer? (hoy, lo que pagó el cliente: nada);
  si una **nota de crédito** toca el envío antes o después de pagarle, ¿cuánto se le paga o se le cobra? (hoy no se
  paga y lo deciden Gerencia y la contadora); ¿las **comisiones** deben dejar fuera el envío? (hoy lo cuentan; cambiarlo
  necesita el «sí» de la dueña).
