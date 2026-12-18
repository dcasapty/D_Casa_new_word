# Auditoría visual de la Zona de Ataque frente a Conversaciones (18 dic 2026)

Pedido de la dueña: «Debería ser igual que en conversaciones… ahora mismo está el modo oscuro y hay ciertos botones en
blanco con textos blancos, no hay contraste… Es como si fuese un injerto… tiene que parecer igual, con el mismo estilo y
características que las conversaciones normales, solamente que se verá distinto porque tiene funciones extra». También
pidió poder **mover la línea** entre la lista y el chat, y **mover las ventanas**, como en Conversaciones.

## Cómo se revisó

- Una base local con datos de prueba (7 clientes de la Zona, 3 que contestaron), con la persona de la Zona y con un
  administrador para Conversaciones.
- Las dos pantallas abiertas con Chromium (Playwright) a 1440 × 900, de día y de noche (la cookie `color_scheme=dark`,
  la misma que usa Odoo).
- En cada pantalla se midió, en el navegador, el color de letra y el fondo real de **cada texto visible** (178 textos en
  la pantalla de la Zona; 186 con un panel abierto) y su contraste (WCAG AA: 4,5 a 1; 3 a 1 para letra grande).
- Se tomaron los colores, bordes, radios, letras y tamaños calculados de las piezas equivalentes: encabezado, pestañas,
  chips de filtro, filas de la lista, cabecera del cliente, burbujas, caja de escribir y botones.
- Estados revisados: la lista, un cliente abierto, «Ver más», «Programar», «Cerrar venta», «Nuevo cliente», «Lote de
  hoy», «Ráfaga», «Resultados» y «Sugerir».

Capturas (en `docs/capturas/`): `zona_estilo_antes_claro.png` y `zona_estilo_antes_oscuro.png` (antes),
`zona_estilo_claro.png` y `zona_estilo_oscuro.png` (después), `zona_estilo_conversaciones_oscuro.png` (para comparar),
`zona_estilo_separador_arrastrado.png` (la línea movida) y `zona_estilo_ventana_movida.png` («Cerrar venta» despegada).

## Lo que se encontró (antes del arreglo)

| # | Qué | Zona (antes) | Conversaciones | ¿Arreglado? |
|---|-----|--------------|----------------|-------------|
| 1 | **Blanco sobre blanco de noche** | La pestaña «Clientes» elegida y el filtro elegido («Mis casos») salían con letra blanca sobre un fondo casi blanco (`#E3E9F7`): contraste **1,22 a 1**. Pasaba en todas las pantallas de la Zona con el modo oscuro. | Lo elegido va en el azul de relleno (`#3A63CF`) con letra blanca (5,4 a 1). | Sí |
| 2 | **Paleta propia («injerto»)** | De día, fondo hueso cálido (`#F6F5F2`); de noche, azul medianoche (`#131A2A` / `#1B2336`), distinto del resto de Odoo. | Los tokens `--dc-*`: de día niebla fría (`#F4F6FA`) y blanco; de noche los grises de Odoo (`#1F2226` / `#2A2E33`). | Sí: la Zona usa los mismos tokens |
| 3 | **Títulos** | «ZONA DE ATAQUE» y los títulos de sección en Anton, mayúsculas y 24 px; cabeceras de panel en Oswald mayúsculas en azul. | Inter en negrita, 16,8 px, sin mayúsculas («Conversaciones»). | Sí |
| 4 | **Cuerpo de la pantalla** | Dos tarjetas sueltas con aire entre ellas y el cliente abierto en un bloque redondeado (16 px) sobre el fondo. | Columnas de borde a borde separadas por una línea de 1 px. | Sí |
| 5 | **Lista de clientes** | Tarjetas separadas, redondeadas (14 px), con 8 px de aire. | Filas blancas con una línea fina abajo; la elegida, tinte azul y borde azul a la izquierda. | Sí (las tres líneas de la tarjeta y el acento azul de «contestó» se quedan: son funciones extra) |
| 6 | **Botones** | Blancos con letra **azul**, radio 14 px, 44 px de alto en la computadora; el botón rojo, una pastilla en Oswald mayúsculas. | El `.btn-secondary` de Odoo (blanco con letra oscura de día, gris de noche), radio 8 px, 36–40 px; `.btn-primary` en azul de relleno. | Sí (en el celular se quedan en 44 px) |
| 7 | **Chips y pestañas** | Borde gris fuerte, letra navy; la elegida, navy sólido. | `.o_dcj_chip`: borde fino, letra gris; el elegido, azul de relleno. | Sí |
| 8 | **Burbujas del chat** | Lo nuestro en tinte azul claro con letra navy; radio 14 px. | Lo de la vendedora en azul de relleno con letra blanca; lo del asistente en azul claro; radio 12 px. | Sí |
| 9 | **Caja de escribir y campos** | `form-control` de Bootstrap (radio 4 px, borde `#DEE2E6`, fondo transparente). | `.o_dcj_input`: blanco, borde `--dc-linea-fuerte`, radio 8 px. | Sí |
| 10 | **No se podía mover la línea** entre la lista y el cliente. | Fija (360–480 px). | Se arrastra, también con el teclado; el ancho queda guardado por persona; doble clic la devuelve. | Sí: igual que Conversaciones |
| 11 | **Ventanas fijas** | «Nuevo cliente», «Ráfaga», «Lote de hoy» no se movían; «Cerrar venta», «Sugerir» y «Plantilla» van pegadas al chat. | Las ventanas de Odoo se arrastran por su barra de título. | Sí: se toman por la cabecera; las pegadas se despegan y flotan; doble clic las devuelve |
| 12 | Velo de las ventanas y del menú «Más» del celular | Azul marino a mano (`rgba(14, 26, 51, .5)`) también de noche. | Negro al 60 % de noche. | Sí |
| 13 | Encabezado | Un hilo azul de 3 px arriba, 68 px de alto. | Sin hilo, más bajo. | Sí (más bajo y sin hilo) |
| 14 | El gris de apoyo de noche | `#97A2BA` (azulado). | `#A2A9B4` (el de Conversaciones). | Sí |

Contraste medido después del arreglo, de día y de noche, en la lista, el cliente abierto, «Ver más», «Programar»,
«Cerrar venta», «Nuevo cliente», «Lote de hoy», «Ráfaga», «Resultados» y «Sugerir»: **ningún texto por debajo de AA**
(antes: 2 fallas por pantalla de noche, en cada estado).

## Lo que queda igual a propósito (las funciones extra)

- El botón rojo «Pausar la Zona» (ahora un botón de Odoo rojo, sin mayúsculas, que se sigue viendo siempre).
- Los cuatro contadores, las cifras del día, la etiqueta del lote y las etiquetas del cliente (motivo, temperatura, monto,
  firma, ventana de 24 horas).
- «Tomar», «Devolver al asistente», «Descartar» y «Cerrar venta» como botones redondos con su nombre debajo; el de
  «Cerrar venta» lleva el amarillo sobre azul (el amarillo nunca toca el blanco).
- Lo del WhatsApp oficial sigue en gris: es solo contexto.
- En el celular, una cosa a la vez y la barra de abajo, con tocables de 44 px. No hay línea que mover ni ventanas que
  arrastrar.

## Visto de paso en Conversaciones (no se tocó)

- De noche, el nombre y la hora dentro de la burbuja de la vendedora (`#D5E0FA` sobre `#3A63CF`) dan **4,1 a 1**, un
  poco bajo AA para letra chica. En la Zona esa línea va en blanco (5,4 a 1). Conviene el mismo cambio en
  `dcasa_interfaz/static/src/oscuro/conversaciones.dark.scss` (`--dc-en-relleno-2` en la burbuja).

## Dónde vive

- `addons/dcasa_zona_ataque/static/src/pantalla/scss/tema_conversaciones.scss`: las variables `--za-*` de la pantalla
  apuntan a los tokens `--dc-*` de Conversaciones y las piezas copian las suyas. Se carga después de las otras hojas.
  La paleta propia (`static/src/comun/za_marca*.scss`) sigue para las pantallas de Gerencia y de Caja, que no se
  pidieron cambiar.
- `addons/dcasa_zona_ataque/static/src/pantalla/js/separador.js` y `xml/separador.xml`: la línea que se arrastra
  (320–760 px; el cliente abierto nunca baja de 640 px; flechas de 20 en 20, Inicio y Fin; guardada con las
  preferencias de Conversaciones, clave `za_ancho_cola` por persona).
- `addons/dcasa_zona_ataque/static/src/pantalla/js/movible.js`: mover las ventanas por su cabecera (`o_za_panel_cabeza`
  u `o_za_funcion_cabeza`), sin cambiar sus plantillas.
- Pruebas: `addons/dcasa_zona_ataque/tests/test_tema_conversaciones_navegador.py`.
