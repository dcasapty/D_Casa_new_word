# Tema del panel por horario (claro de día, oscuro de noche)

> **Estado (2026-12-12): hecho en la rama `r2-tema`, SIN desplegar.** Va primero a la tienda de prueba (staging) y a
> producción en la siguiente subida, con el «sí» del dueño a las capturas (es un cambio de cómo se ve el panel:
> LEEME_PRIMERO §2, «cambios de diseño»).

## Qué pidió el dueño

> «Que el tema dependa del horario: en horas de la noche, oscuro; en horas del día, claro. Que sea una opción
> habilitable pero **automática por defecto**.» (2026-12-12)

- **Oscuro de 6:00 p. m. a 6:00 a. m., hora de Panamá**; claro el resto del día. Las horas las puede cambiar Gerencia.
- **Solo el panel interno** (el que usa el equipo en `/odoo`: Ventas, la Zona de Ataque, Inventario, Facturación,
  Conversaciones, Ajustes…). **El sitio público, Mi cuenta, /choferes, el login y los correos son SIEMPRE claros** y no
  se tocan.
- Sin parpadeo y sin recargas a mitad de lo que alguien escribe.

## Lo que ya traía el sistema (no se inventó CSS nuevo)

El modo oscuro del panel existe desde el 2026-11-12 (Desplegar 67, «modo oscuro gris, estilo Cubase»; ver
CONTEXTO_AGENTICO › «Modo oscuro del panel»): Odoo Community trae el andamio (`web.assets_web_dark`, la hoja oscura) pero
contesta siempre «light»; D'CASA puso la paleta (`dcasa_interfaz/static/src/oscuro/*.dark.scss`) y el interruptor «Modo
oscuro» del menú del usuario, que guardaba una galleta en cada navegador. **Este trabajo no toca esa paleta**: cambia
**quién decide** cuándo se usa.

## Cómo funciona

1. **Cada persona** tiene un ajuste **«Tema del panel»** (`res.users.settings.dcasa_tema`): **Automático** (de fábrica),
   Claro u Oscuro. Se guarda en el servidor, no en el navegador: vale en la computadora y en el celular.
2. **La tienda** tiene una fila de ajustes (`dcasa.tema.ajuste`, una sola): un interruptor general («Cambiar el tema por
   horario») y las dos horas (de fábrica 6:00 p. m. y 6:00 a. m.). Gerencia y los administradores la editan en
   **Ventas › Configuración › Tema del panel**. Las horas son de **Panamá para todos** (`America/Panama`, sin horario de
   verano), sin importar la zona horaria de cada persona.
3. **Al armar cada pantalla** (`/odoo`), el servidor decide y entrega ya la hoja de estilos que toca
   (`ir.http.color_scheme`, en `dcasa_interfaz/models/ir_http.py`). Por eso **no parpadea**: la pantalla llega con su tema.
   El orden de la decisión:
   1. La persona escogió **Claro** u **Oscuro** → ese, a cualquier hora.
   2. «Automático» con el interruptor general **encendido** → la hora de Panamá contra las horas de la tienda.
   3. «Automático» con el interruptor general **apagado** y una galleta `color_scheme=dark` **puesta a mano** en ese navegador
      (la del interruptor de antes; también como piden la noche las pruebas de otros módulos) → oscuro, como antes, hasta que la
      persona escoja su tema en el menú (que la borra).
   4. Cualquier otra cosa → claro, como siempre.

   Con el cambio por horario **encendido** (la tienda real) la galleta vieja del interruptor de antes **ya no manda**: el
   servidor la reescribe. Así nadie se queda en oscuro de día sin saber por qué; quien quiere oscuro fijo lo escoge en el
   menú («Tema oscuro»).
4. **Nunca recarga solo.** Al llegar la hora de cambio, a quien tiene el panel abierto le sale un aviso discreto («Ya son las
   6:00 p. m.: de noche el panel se ve oscuro. ¿Lo cambiamos ahora?») con el botón **«Cambiar ahora»**. Si no lo toca, el
   tema nuevo llega la siguiente vez que abra o recargue la pantalla. Quien dejó su tema fijo (Claro u Oscuro) no recibe
   ese aviso.
5. **Las dos galletas.** El panel de Odoo mira la galleta `color_scheme` desde JavaScript (gráficas, editor de código,
   selector de color…): el servidor la deja escrita junto con cada pantalla, igual a lo que decidió. Con ella deja una copia
   (`dcasa_tema_espejo`): si las dos dicen lo mismo, la primera es del servidor y no una orden; si no, la puso alguien a mano.
   Ninguna se usa fuera de `/odoo`.

### Dónde se escoge

- **Cada persona:** menú del usuario (la foto o la inicial, arriba a la derecha; en el celular, el menú de arriba a la
  izquierda) → **Tema automático / Tema claro / Tema oscuro**, con una palomita en el elegido.
- **Gerencia y administradores:** Ventas › Configuración › **Tema del panel** (la Guía lo lleva ahí: «Cambiar las horas en que
  el sistema se pone oscuro»). También apaga el cambio por horario para toda la tienda: con él apagado, quien está en
  «Automático» ve el panel claro a toda hora; quien escogió Claro u Oscuro lo conserva.

## Lo que NO cambia (y cómo se comprueba)

- El sitio de la tienda (`/`, `/shop`…), el login, Mi cuenta, /choferes y los correos usan otras hojas de estilo
  (`web.assets_frontend` y las de los correos); la hoja oscura solo se nombra en `web.assets_web_dark`. Lo vigilan:
  `TestModoOscuroPaquetes.test_ningun_archivo_oscuro_entra_en_las_hojas_claras` (ningún archivo oscuro entra en las hojas
  claras) y `TestTemaEnElServidor.test_el_sitio_publico_el_login_y_choferes_no_cambian_con_la_hora` (a las 9:30 p. m., con el
  panel oscuro y hasta con la galleta oscura puesta, esas páginas traen las mismas hojas que de día y ninguna galleta del tema).
- Quien no es del equipo (cliente con cuenta, visitante) no recibe tema: no entra a `/odoo`.

## Por qué una base nueva nace con el cambio APAGADO (decisión de ingeniería)

El campo «Cambiar el tema por horario» nace **apagado** y la **migración 19.0.1.4.0 lo enciende** en la tienda que ya existe.
Así el resultado para D'CASA es el pedido («automático de fábrica»: después de actualizar, queda encendido), pero una base
nueva y las pruebas de todos los módulos no cambian de tema según **la hora de la máquina**: las pruebas del navegador de la
Zona, de Conversaciones, etc. esperan «claro» cuando no hay galleta, y de otro modo fallarían en el CI si corre de noche en
Panamá. (Para instalar este sistema en otro negocio: encender el interruptor en Ventas › Configuración › Tema del panel.)

## Las pruebas

Ninguna depende del reloj de la máquina: la hora sale de un solo lugar (`dcasa.tema.ajuste._dcasa_ahora`) y las pruebas lo
cambian (`reloj()` en `tests/test_tema_horario.py`).

- `TestTemaCuenta`: la cuenta de la noche (6 p. m. a 6 a. m., media hora, noches que no cruzan la medianoche, horas iguales) y
  los segundos que faltan para el cambio.
- `TestTemaAjustes`: de fábrica, restricciones (horas distintas y dentro del día), quién puede cambiarlas (Gerencia sí, la
  vendedora solo ve), el menú, la migración (una vez, repetible).
- `TestTemaDecision`: automático de día = claro; de noche = oscuro; la elección de la persona manda; la zona horaria de la
  persona no cuenta; la galleta puesta a mano; la copia del servidor no es una orden; el interruptor general apagado.
- `TestTemaEnElServidor` (HTTP real): qué hoja enlaza `/odoo`, qué galletas deja, que la mañana siguiente vuelve a claro, la hora
  de corte exacta, y que lo público no cambia.
- `TestTemaEnElNavegador` (Chrome): de noche sin tocar nada el panel sale oscuro (fondo oscuro, letra clara, contraste) y de día
  claro; la elección fija el tema a cualquier hora; el menú con los tres temas y la palomita; «Cambiar ahora» recarga y el
  aviso solo avisa.

## Revisión de colores en oscuro (qué se midió y qué se corrigió)

Como ahora **toda pantalla del panel se verá oscura cada noche**, se repasó el modo oscuro entero (Playwright, Chrome, 1280×800):
un barrido de **312 pantallas** de los menús (Ventas, Facturación, Inventario, CRM, Zona de Ataque, Conversaciones, Socios,
Nómina, Envíos, Marketing…; otros 11 menús abren ventanas que no cargan solas) mide, por cada texto visible, el contraste de su color contra el fondo real compuesto (se avisa por
debajo de 3:1) y cuenta los bloques claros grandes que no deberían estar en oscuro; más 18 estados que el barrido no ve (ventanas,
desplegables, chatter, la Zona con un caso abierto, Bodega con una entrega, Conversaciones con un chat, el aviso del cambio de hora…).

- **Lo ya hecho en noviembre aguantó:** ningún bloque blanco ni ninguna letra ilegible en las pantallas de la Zona, Bodega, Inicio,
  Conversaciones, el chatter, los formularios y las listas. Lo único marcado fueron botones **deshabilitados** (la opacidad
  hace que la medición dé menos del real) y las barras celestes de dos gráficas (a propósito).
- **Dos detalles reales, corregidos solo de noche (el claro no se tocó):** el número del globo de «actividades» de la barra de
  arriba (sale en TODAS las pantallas) era gris sobre azul (2,9:1); y el rótulo del día en el chatter («Hoy») salía a 2,5:1
  (`oscuro/odoo.dark.scss`). **Pendiente, a propósito:** de día ese mismo número del globo también se lee mal (gris sobre
  azul, ya así hoy); arreglarlo cambia el claro y espera el «sí» del dueño: `.o_main_navbar .o-mail-ActivityMenu-counter.badge
  { color: #FFFFFF; }` en `scss/global.scss`.
- **El amarillo de la marca, también de noche:** la regla es «el amarillo nunca toca el blanco» y solo va sobre azul o azul marino;
  de noche tampoco sobre gris. Las insignias de número y fichas que de día eran amarillas sobre una cabeza azul (los contadores del
  Inicio, las fichas de la calculadora de Envíos, la cara y los contadores de Sofía, el aviso de repetidas de Atender a un socio) de
  noche quedaban amarillas sobre gris: ahora son **letra amarilla sobre marino con borde fino**, el mismo estilo que ya usaba «Necesita
  atención» de Conversaciones (`oscuro/solo_sobre_azul.dark.scss`; lo vigila
  `TestModoOscuroServidor.test_de_noche_el_amarillo_va_sobre_marino_no_sobre_gris`). Los íconos amarillos de las cabezas de lista del
  Inicio pasan a celeste. Siguen en amarillo los que ya estaban sobre azul y el aro de foco del teclado.
- **Para repetirlo** (antes de subir una pantalla nueva, contra una base de PRUEBA): `NODE_PATH=/opt/node-tools/node_modules node
  scripts/contraste_panel.mjs http://localhost:8069 <usuario> <clave> [--tema claro] [--rutas /odoo/bodega,…] [--menus]`. Entra,
  guarda el tema de ese usuario, recorre las pantallas y avisa las letras por debajo de 3:1 y, en oscuro, los bloques claros
  grandes (sale con código 1 si encuentra algo; un botón deshabilitado sale como falso positivo).
- **Capturas** en claro y oscuro (1280×800, datos de prueba) de 10 pantallas, más el menú en el celular y el aviso del cambio de hora:
  `scratchpad/capturas_r2/tema/` (no se guardan en el repositorio).

## Para quien agregue una pantalla nueva

La regla de siempre del modo oscuro sigue igual: una hoja con blancos o azules a mano necesita su versión de noche en
`dcasa_interfaz/static/src/oscuro/*.dark.scss` (`TestModoOscuroServidor.test_los_rellenos_propios_se_leen_de_noche` falla si
falta). Con el tema por horario, **toda pantalla del panel se verá en oscuro cada noche**: más razón para mirarla en los dos.

## Cómo volver atrás

- **Apagarlo sin tocar código:** Ventas › Configuración › Tema del panel → apagar «Cambiar el tema por horario». Todos los que
  están en «Automático» ven claro otra vez.
- **Quitarlo del todo:** revertir el commit de la rama; el campo `dcasa_tema` y la tabla `dcasa_tema_ajuste` quedan sin uso
  (inofensivos). El interruptor «Modo oscuro» de antes vuelve con el commit anterior.
