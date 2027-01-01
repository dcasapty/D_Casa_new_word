# Entrar a Mi cuenta con Google (`dcasa_google`)

Pedido del dueño (12 dic 2026): que un cliente, sea socio o no, pueda **entrar a Mi cuenta con su cuenta de Google** y ahí ver
y manejar lo suyo (puntos, direcciones, pedidos, facturas y estado de la entrega), igual que hoy lo ve quien entra con celular
y PIN. **El celular y el PIN no cambian:** siguen funcionando igual para los socios.

> **Estado:** construido y probado en la rama `r2-google`; **solo para la tienda de prueba (staging)**. No sube a producción
> hasta que el dueño lo diga. De fábrica queda **apagado y sin ID de cliente**: el botón no aparece hasta que el dueño crea sus
> credenciales en Google (paso a paso más abajo).

## Qué ve el cliente

1. En `dcasapty.com/mi-cuenta`, junto a «Con tu celular y tu PIN», aparece **«Entrar con Google»** (solo si el dueño ya lo
   encendió).
2. Google le pide elegir su cuenta. Al volver:
   - **Si esa cuenta de Google ya está ligada** a una cuenta de D'CASA, entra directo.
   - **Si no**, ve dos opciones:
     - **«Ya soy cliente de D'CASA»**: escribe su celular y le llega un **código de 6 números** al correo de su ficha. Con el
       código, su Google queda ligado a **su** ficha (sus compras, sus puntos), sin crear otra.
     - **«Soy nuevo»**: se crea su cuenta con el correo que Google verificó. Después, desde **Mis datos**, escribe su celular y se
       hace socio con los pasos de siempre (PIN, términos, cumpleaños; los puntos por completar datos salen de `puntos.json`,
       esta función no pone ninguna cifra).
3. Dentro de Mi cuenta ve lo mismo que quien entra con la cuenta de la tienda: compras con su estado de entrega, la factura
   (PDF), «Mis direcciones», puntos y sus datos. En **Mis datos › Tu acceso** puede **ligar** o **quitar** su Google.

## Menos freno (19 dic 2026)

Pedido del dueño: «que puedan ingresar de forma fácil y segura con su cuenta de Google» y que nadie se quede sin comprar.

- **Sin código si Google ya probó el correo.** Si el correo que Google verificó es el de **una sola** ficha y esa ficha
  **no tiene ningún usuario** (el caso de casi todo cliente de WhatsApp que ya dio su correo), se liga directo y entra:
  «¡Listo! Entraste con Google: tu correo ya estaba en tu cuenta de D’CASA…». No se liga así si hay otra persona (ficha
  o cuenta de la tienda) con ese correo, si la ficha tiene un usuario (de la tienda o del equipo), si es una empresa, la
  empresa propia o está archivada: entonces sigue «Ya soy cliente» con el celular y el código. El usuario que se crea es
  del portal, como siempre; queda en el registro con el canal «google» y sale el aviso al correo de la ficha.
- **Mismo celular, dos correos.** Quien liga con su celular y el código (al correo de la ficha, o el que da una vendedora)
  entra desde ahí con **su Google** (ese correo es su usuario); el correo de la ficha **no se cambia**. Las pantallas lo
  dicen en una frase: «¿Tu Google tiene otro correo que el de tu ficha? No pasa nada: entras con tu Google y el correo de
  tu ficha no cambia».
- **«Soy nuevo» y después el celular de otra ficha.** En «Mis datos», «Hazte socio» con un celular que ya es de otra
  ficha ya no da un consejo que no funcionaba: si su cuenta nueva está vacía, sigue con el código de esa ficha («Unir
  después», abajo). Si ya tiene compras: «Ese celular ya está en otra cuenta de D’CASA. Si es tuyo, escríbenos por
  WhatsApp…» y la tienda lo resuelve (Gerencia «Quitar Google» en la ficha nueva y la vendedora da el código en persona).
- **«Soy nuevo» con el correo que escribió en una compra sin cuenta** ya no choca: solo cuenta una persona (ficha o
  cuenta de la tienda) con ese correo, no una dirección ni el contacto de una compra web sin cuenta
  (docs/CONTACTOS.md › «Compra web sin cuenta»).
- **El botón donde compra la gente** (solo si está encendido): el recuadro «¿Ya tienes cuenta?» del checkout, la nota
  «¿Ya compraste con nosotros?» del checkout (compra sin cuenta con el celular de un cliente), `/web/login` y `/mi-cuenta`.
  Desde la tienda vuelve a `/shop/checkout` (solo rutas de la tienda: `_redirect_seguro`).
- **«Ingresa a tu cuenta» (boceto del dueño, 19 dic)** (`/mi-cuenta` sin sesión, con Google encendido; de 1000 socios casi
  ninguno entró con celular y PIN): una tarjeta blanca centrada que sube sobre la foto de la cabecera, con el ícono azul,
  «Ingresa a tu cuenta», «Accede de forma rápida y segura» y **un botón grande «Ingresa con Google»** según la guía de
  marca de Google (blanco, filo gris, texto oscuro, la «G» oficial de cuatro colores en SVG sin cambios, flecha a la
  derecha, 56 px de alto). Debajo, «Si es tu primera vez, se crea tu cuenta al instante», una raya «o» y una fila plegada
  «También puedes entrar con tu celular o tu PIN · Si ya eres socio de D'CASA» (Bootstrap collapse con `aria-expanded`;
  se abre sola si hubo un error) con el formulario de siempre (celular + PIN juntos: no existe entrar solo con el
  celular), «¿Olvidaste tu PIN?», «Tengo un código de la tienda», «Entra con tu correo» y «¿Primera vez? Hazte socio».
  Del boceto **no** se copió lo que no está comprobado («Tienda 100% segura», «Envíos a todo Panamá», la fila de
  beneficios, «muebleria»). Con Google apagado, la pantalla de siempre (dos tarjetas). El mismo botón blanco de Google
  sale, más chico, en el recuadro «¿Ya tienes cuenta?» del checkout (antes que «Entra a tu cuenta», que queda como
  enlace), en la nota «¿Ya compraste con nosotros?» y en `/web/login`.
- **La vuelta de Google** (`/mi-cuenta/google/vincular`, cuando no se ligó sola): primero «Crear mi cuenta» (azul) con
  «Al continuar aceptas la política de privacidad y los términos» (con los enlaces), **sin casilla**: ninguna regla ni
  prueba del repositorio pedía casilla para la cuenta de la tienda (la casilla de los términos del programa Socios, en
  `/socios/registro`, sigue igual). Debajo, plegado: «¿Ya compraste antes? Une tus compras y tus puntos» (celular y
  código, como antes). Ojo: quien es nuevo ve esta pantalla una vez (un toque en «Crear mi cuenta»); «al instante» es
  ese toque.
- **Unir después, desde «Mis datos»:** quien creó su cuenta con Google y todavía no tiene compras, facturas, puntos ni
  código de socio ve «¿Ya compraste antes? Une tus compras y tus puntos»: escribe su celular, le llega el código al
  correo de la ficha de ese celular (o se lo da una vendedora), y con él su Google pasa a esa ficha; la cuenta nueva y
  vacía queda archivada (su usuario se renombra `google-unida.<id>`), con nota en las dos fichas y el aviso al correo de
  la ficha. Si la cuenta nueva ya tiene algo, no se ofrece: lo une la tienda (nunca se fusionan fichas). «Hazte socio»
  con un celular que ya es de otra ficha lleva a este mismo paso.
- **Con PIN y el correo sin comprobar, no (1 ene 2027).** En `/socios/registro` cualquiera escribe cualquier correo: una ficha
  con el PIN de alguien y un correo que nadie comprobó ya no se liga sola, ni el código sale a ese correo (lo da una
  vendedora en persona; la pantalla le avisa que pregunte de quién es ese PIN). El socio que ya entró con su PIN sí liga
  su Google desde «Mis datos». Si la cuenta no es suya, la dueña del correo
  toca **«Crear una cuenta aparte»**: la otra ficha no se toca y queda una nota para el equipo.
- **No se quita la única entrada (1 ene 2027).** «Quitar mi Google» sale solo si queda un PIN que abre o una contraseña.
  Gerencia sí puede quitarlo desde la ficha.
- **Riesgo que queda, aceptado:** una ficha **sin PIN** sí se liga sola por el correo. Ligar por el correo confía en que el correo de la ficha sea de esa persona. Si alguien hizo
  que se guardara en una ficha el correo de otra persona (por ejemplo, se lo dictó a Juan), la dueña de ese correo entra
  a esa ficha con su Google (ve lo de esa ficha, que no es suyo) y lo que haga después queda en una ficha cuyo celular es
  de quien la creó, que podría pedir en la tienda un código «cambiar» con ese celular. Defensas: solo si la ficha no tiene usuario ni un PIN con el
  correo sin comprobar, y nadie más tiene ese correo; el aviso por correo; el registro; «Quitar Google». Se puede apagar volviendo a exigir el código.
- Pruebas: `dcasa_google/tests/test_sin_freno.py` y `test_revision.py`.

## Cómo funciona por dentro

```
Mi cuenta ──POST /mi-cuenta/google/entrar──▶ guarda state, nonce y verificador PKCE en la sesión del servidor
        ◀──303── a Google (flujo de CÓDIGO + PKCE, siempre «elige tu cuenta»)
Google ──GET /mi-cuenta/google/vuelta?code&state──▶ el servidor
        1) gasta el viaje (un state sirve una vez) y compara el state en tiempo constante
        2) cambia el code por los datos, EN EL SERVIDOR, con el secreto del cliente y el verificador PKCE
        3) revisa el id_token: emisor, aud (nuestro ID), vencimiento, nonce y email_verified == true
        4) pregunta a userinfo con el access_token: sub y correo tienen que ser los mismos
        5) ¿esa cuenta de Google ya está ligada a un usuario de la tienda (portal)?
             sí → abre su sesión          no → /mi-cuenta/google/vincular
/vincular: «Ya soy cliente» (celular → código al correo de la ficha → ligar) o «Soy nuevo» (crear)
```

Usa lo que Odoo ya trae —el módulo `auth_oauth` y su proveedor «Google OAuth2» (ID de cliente, encendido, campos `oauth_uid` y
`oauth_provider_id` del usuario, la llamada a `userinfo` y la llave de sesión por OAuth)— **pero no su puerta**
(`/auth_oauth/signin`): esa se queda cerrada (ver «Por qué no la puerta de Odoo»).

El `code` y el `state` viajan en la dirección de regreso (`/mi-cuenta/google/vuelta?code=…&state=…`), así que pueden quedar en un
registro de acceso. No sirven para nada: el `code` solo se cambia con el **verificador de PKCE** (que nunca sale de la sesión del
servidor) y con el secreto del cliente, Google lo gasta al primer uso, y el `state` se gasta al volver. Las páginas de estas rutas
llevan `Referrer-Policy: no-referrer` (la dirección no viaja a ningún otro sitio), `Cache-Control: no-store` y `noindex`.

### Quién puede entrar y con qué usuario

- El usuario que se crea o se reusa es **siempre del portal** (grupo `base.group_portal`). Al crearlo se comprueba que no sea del
  equipo; si no lo es, se deshace todo. **Nunca** entra ni se liga un usuario del equipo (aunque tenga el mismo correo o alguien
  le haya escrito un `oauth_uid` a mano): se rechaza al entrar y al pedir el código.
- **Una ficha, un Google; un Google, una ficha.** Nunca se reasigna el `partner_id` de otro usuario ni se fusionan fichas. Si la
  ficha ya tiene otro Google, el flujo normal no lo cambia: hay que pedir un **código nuevo** (de «cambiar») y **confirmar** en una
  pantalla aparte; recién ahí el viejo deja de servir.
- La ficha es la **persona** (no una empresa ni el contacto de una empresa). Si el celular está en dos fichas, o la ficha tiene
  más de un usuario, no se adivina: «pídele a una vendedora que te vincule».
- Si el correo de la ficha es el mismo que Google verificó, queda **verificado** (así «Completa tus datos» lo cuenta). Un correo
  distinto no se toca.

### El código de un solo uso

| Regla | Cómo |
|---|---|
| 6 números al azar | `secrets.randbelow` (no `random`), con ceros a la izquierda |
| Guardado como hash | HMAC-SHA256 con la llave de la base **y** `DCASA_PIN_PEPPER` (que no se rota); atado a la ficha, al propósito, a la cuenta de Google y a la hora en que vence. Ni el código ni nada con que adivinarlo queda en la base ni en la nota de la ficha |
| Vence a los 10 minutos | En el servidor |
| Un solo uso | Se gasta al acertar; uno nuevo mata al anterior |
| 5 intentos por código | Al quinto error el código muere (aunque después se acierte) |
| Atado a la cuenta de Google que lo pidió | Con otra cuenta de Google no sirve (aunque sepa el código) |
| Solo al correo **de la ficha** | Nunca al correo de la cuenta de Google de quien pide. Tiene que estar verificado, o ser el mismo que Google acaba de verificar |
| Nada nuevo cada minuto | No sale otro código a la misma ficha antes de 60 s (no se usa para matar el código de otro ni para llenar un buzón) |

**Frenos** (`dcasa.google.freno`, guardan sellos, nunca el celular ni la IP en claro):

- Pedir códigos: 3 por hora por celular, 8 por hora por conexión, 5 por hora por cuenta de Google. Se cuentan **igual exista o
  no el celular**. Y 40 códigos por hora en todo el sitio (solo los que de verdad salen), para no gastar el cupo de correos de las
  facturas.
- Errores al escribir el código: contados en 24 horas por celular, por conexión y por cuenta de Google; **espera creciente**: a
  los 5 errores, 15 minutos; a los 10, 1 hora; a los 15, 6 horas; a los 20, 24 horas. Los errores cuentan aunque el celular no
  exista.
- El borde de Cloudflare además frena los POST de `/mi-cuenta/google/*` (10 por minuto por conexión, como el login) y **no repite**
  el GET del regreso de Google (gasta su `state`).
- Turnstile (el captcha) se pide en el celular, el código y «crear», **cuando el dueño tenga las claves** (hoy apagado).

**El correo con el código sale solo si «Enviar correos a clientes» está encendido** (Ventas › Configuración › Correo a clientes; lo
mismo que el correo de «Olvidé mi PIN»). Apagado, o en la tienda de prueba (staging nunca manda correos a clientes), el código por
correo no sale y la página no lo promete: queda el código en persona de la ficha.

**Sin enumeración:** la página dice **lo mismo** exista o no el celular, tenga o no correo la ficha, sea de una ficha ligable o no,
haya o no tope («Si ese celular está en D'CASA y su ficha tiene un correo al que podamos escribirle, te mandamos un código…
Si no te llega, pídele a una vendedora que te vincule»). Una prueba compara las cuatro páginas palabra por palabra.

### Sin correo: «Vincular Google» en la ficha

Si la ficha no tiene correo (o no sirve), **no se inventa otro camino**: la persona ve «pídele a una vendedora que te vincule».
En la ficha del cliente, pestaña **Google**, el botón **«Vincular Google»** genera un código de 6 números que se le da **en persona**
(sale **una sola vez** en pantalla; no queda en ninguna nota). Lo genera Ventas; con el interruptor de Ajustes › Ventas
«Solo Gerencia da acceso a la cuenta de un socio», solo Gerencia. Queda anotado en la ficha **quién lo generó**, y cuando el cliente
liga su Google, **cuándo y desde qué conexión**. **Antes de dárselo hay que ver que sea esa persona.**
Gerencia tiene también **«Quitar Google»** (si el cliente perdió esa cuenta).

### Registro y avisos

- **Registro** (`dcasa.google.vinculo`, en la pestaña Google de la ficha; no se edita ni se borra): qué pasó (creó, ligó, cambió,
  quitó), el correo de Google, un sello de la cuenta (no el identificador en claro), la conexión (IP), el navegador, el canal del
  código y, si fue alguien del equipo, quién.
- **Nota en la ficha** (chatter) con lo mismo, sin códigos ni tokens.
- **Aviso por correo a la ficha** cuando alguien liga, cambia o quita el Google («Cambió el acceso con Google…»), con el correo de
  Google tapado y la hora; sale por la misma política de correos a clientes que el PIN (apagado o en staging, no sale).

### Por qué no la puerta de Odoo

`auth_oauth` trae `/auth_oauth/signin`, que: (1) usa el flujo implícito (el token viaja en la dirección) y **no comprueba a qué
aplicación se lo dio Google** (el «diputado confundido»); (2) **no compara el `state` con nada de la sesión** (login CSRF); (3) manda a
la persona a **la dirección que venga en el `state`** (redirección abierta); (4) **crea usuarios solo**; (5) no mira `email_verified`.
Por eso `dcasa_google` **cierra** esa ruta (`/auth_oauth/signin` y `/auth_oauth/oea` dan 404), hace que `res.users._auth_oauth_signin`
siempre rechace, **apaga** «Odoo.com» (que viene encendido de fábrica) y Facebook, y esconde cualquier proveedor de `/web/login`.

### Qué se guarda de la persona (para la política de privacidad)

Se guarda: el **correo de su cuenta de Google** (verificado por Google) y su **nombre** si crea la cuenta con Google; el identificador
de su cuenta de Google (`sub`, en el usuario de la tienda, para reconocerla); y, en el registro, la **fecha, la conexión (IP) y el
navegador** de cuando la ligó, cambió o quitó. **No** se guardan la foto ni los permisos de Google más allá de «correo y perfil
básico» (`openid email profile`), ni la contraseña de Google; los tokens de Google no se guardan (la sesión usa una llave al azar
propia). El cliente puede **quitar** su Google en Mis datos.

**Texto propuesto para la política de privacidad** (lo redacta y aprueba el abogado):

> **Si entras con tu cuenta de Google.** Cuando eliges «Entrar con Google», Google nos confirma tu correo y tu nombre. Guardamos tu
> correo, tu nombre y un identificador de tu cuenta de Google para reconocerte cuando vuelvas y mostrarte tus compras, tus facturas,
> tus direcciones y tus puntos. También guardamos la fecha, la conexión (dirección IP) y el navegador desde los que ligaste, cambiaste
> o quitaste tu cuenta de Google, para proteger tu cuenta, y te avisamos por correo cuando eso pasa. No recibimos tu contraseña de Google
> ni publicamos nada en tu nombre. Puedes quitar tu cuenta de Google en cualquier momento desde «Mis datos». Google trata tus datos según
> su propia política.

## Cómo crear las credenciales en Google (una sola vez, el dueño)

> **Nunca pegues el ID ni el secreto en un chat.** Se pegan **solo** en Odoo (último paso). Los nombres de los menús de Google
> cambian de vez en cuando; si algo no coincide, busca la palabra entre comillas.

1. Entra a <https://console.cloud.google.com> con la cuenta de Google **de la empresa** (no una personal). Arriba, **«Select a project» › «New project»**:
   nombre «D'CASA Mi cuenta». **Create.**
2. Menú ☰ › **«Google Auth Platform»** (antes «APIs & Services › OAuth consent screen») › **Get started** / **Branding**:
   - App name: **D'CASA Panamá**. User support email: el correo de la tienda.
   - Audience: **External**.
   - **Authorized domains:** `dcasapty.com`. Enlaces: política de privacidad `https://dcasapty.com/privacidad` y términos
     `https://dcasapty.com/terminos`. Correo de contacto del desarrollador.
3. **Data access** (Scopes): deja **solo** `openid`, `.../auth/userinfo.email` y `.../auth/userinfo.profile`. Con esos tres no hace falta
   la revisión larga de Google.
4. **Audience › «Publish app»** (pasar de *Testing* a *In production*). Si se queda en *Testing*, solo entran las cuentas que listes
   como de prueba.
5. **Clients › «Create client»** (antes «Credentials › Create credentials › OAuth client ID»):
   - Application type: **Web application**. Name: «Mi cuenta (web)».
   - **Authorized redirect URIs › Add URI:** pega **la «Dirección de regreso» que sale en Odoo** (Ajustes › Ajustes generales ›
     «Google Authentication»). En producción será `https://dcasapty.com/mi-cuenta/google/vuelta`. **Tal cual, sin barra al final.**
     Si vas a probar también en la tienda de prueba, agrega **su** dirección de regreso (la que sale en los Ajustes de ese sitio).
   - **Authorized JavaScript origins:** déjalo vacío (no se usa).
   - **Create.** Google muestra el **ID de cliente** (termina en `.apps.googleusercontent.com`) y el **secreto del cliente**.
     **Cópialos en ese momento**: el secreto puede no volver a mostrarse. Si lo pierdes, creas otro y borras el viejo.
6. En Odoo (administrador): **Ajustes › Ajustes generales › «Google Authentication»**:
   - Enciende **«Allow users to sign in with Google»**.
   - **Client ID:** pega el ID. **Secreto:** pega el secreto (después no se vuelve a mostrar; si lo cambias en Google, pegas el nuevo).
   - **Guardar.** El botón «Entrar con Google» aparece en `/mi-cuenta` **solo cuando están los tres** (encendido, ID y secreto).
7. Prueba en una ventana privada: `dcasapty.com/mi-cuenta` › «Entrar con Google».

**Para apagarlo de golpe:** quita la marca de «Allow users to sign in with Google» (el botón desaparece; los que ya ligaron siguen
entrando con celular y PIN o con su correo). Si se filtró el secreto: en Google, «Reset secret» / borra el cliente, y pega el nuevo en Odoo.

## Qué cambia en el sistema

- **Módulo nuevo `dcasa_google`** (depende de `dcasa_mi_cuenta`, `dcasa_socios`, `auth_oauth`). Está en `ODOO_MODULES` del arranque y en
  el `Makefile`. Quitarlo es desinstalarlo: Mi cuenta vuelve a ser como era (los usuarios de la tienda creados con Google siguen
  existiendo; sin Google entran con celular y PIN, o piden «restablecer contraseña» a su correo).
- **Instala `auth_oauth`** (módulo de Odoo). Su puerta queda cerrada y «Odoo.com» apagado (arriba).
- **El borde** (`edge/`): los POST de `/mi-cuenta/google/` llevan el freno de «acceso», el regreso de Google no se repite y nada de
  `/mi-cuenta/google` se guarda en la caché del borde.
- **La lista blanca de RPC** (`dcasa_base/tests/test_superficie_rpc.py`): los botones «Vincular Google» y «Quitar Google» están anotados con su motivo.
- **Guía** (`dcasa_guia`): dos tareas, «Ligar el Google de un cliente…» (Ventas) y «Encender "Entrar con Google"…» (Gerencia).
- Sin CSS nuevo: usa las clases de Mi cuenta (no hace falta versión de noche).

## Riesgos pendientes y lo que hay que decidir con el dueño

1. **WhatsApp como segundo canal: NO está.** Se pidió «correo o WhatsApp». El correo es el principal y funciona. Para WhatsApp **no se
   encontró un camino seguro con lo que ya hay**: (a) la API oficial solo deja escribir libre dentro de las 24 h del último mensaje del
   cliente y, pasado eso, **solo con una plantilla aprobada por Meta**; las plantillas que hay (`dcasa.plantilla.meta`) son del piloto de
   marketing/utilidad, apagadas y sin una de **autenticación** (la que lleva un código); (b) mandar el código como mensaje de la
   conversación lo deja **en claro en el historial del chat** (lo ven vendedoras y Juan) y **toma la conversación** (la pone en
   «humano» y calla a Juan); (c) el puente por QR está bloqueado por WhatsApp. Se dejó el hueco listo (el código ya tiene el canal
   `whatsapp` y la pantalla ya dice «pídele a una vendedora»). Para encenderlo hace falta: una plantilla de **autenticación** aprobada por
   Meta (el código como variable, sin guardar el texto) y un envío que no toque la conversación. **El dueño decide si vale la pena.**
2. **El código en persona lo puede generar una vendedora.** Con ese código y el celular del cliente, quien tenga una cuenta de Google
   entra a esa ficha (compras, direcciones, y puede pedir premios con los puntos). Defensas: sale una vez, vale 10 minutos, queda
   quién lo generó y el aviso por correo a la ficha; y existe el interruptor «Solo Gerencia da acceso a la cuenta de un socio». **El dueño
   decide** si lo deja a Ventas (como pidió) o solo a Gerencia (como el código del PIN).
3. **El secreto del cliente de Google queda en la base** (campo solo para administradores, no sale en pantalla ni en exportaciones),
   no en una variable del contenedor, para que el dueño lo pegue él mismo en Ajustes. Una variable de entorno sería más estricta pero
   exige tocar los secretos de Cloudflare y GitHub y desplegar. Se puede pasar después.
4. **No se revisa la firma del `id_token`**: llega directo del servidor de Google por HTTPS, a nuestra petición con el secreto
   (OpenID Connect 3.1.3.7 lo permite), y además se **compara con una segunda llamada a Google** (`userinfo`: mismo `sub` y mismo
   correo). Si se prefiere la firma (JWKS), hay que agregar una librería (hoy no está `PyJWT`).
5. **Quien tenga la cuenta de Google de un cliente (robada o reciclada) entra a su Mi cuenta.** Google ya protege su cuenta (y su 2FA);
   aquí quedan el aviso por correo, el registro y «Quitar Google». Los socios que además tienen PIN siguen igual. Con Google **no** se
   entra a cambiar el PIN ni los datos del programa (eso sigue pidiendo el PIN, como la cuenta de la tienda).
6. **Una persona puede dejar a otra sin poder ligar su Google un rato** (si falla a propósito con su celular, queda en espera 15 min a 24 h).
   No afecta el celular y PIN. Es el precio de frenar la fuerza bruta sobre un código de 6 números.
7. **«Hazte socio» desde Google acepta un celular sin comprobarlo** (como el registro de siempre en `/socios/registro`): alguien podría
   «ocupar» un celular que nadie ha registrado. Si ese celular ya está en una ficha, no se toma: se le manda a ligar con el código.
   Y para que la dueña real de ese celular no «herede» una ficha con el Google de otra persona colgado, **una ficha con un Google ligado
   no se reclama solo con el celular en `/socios/registro`** (pide el código de socio de la factura, como las fichas con historia): le
   sale «ese celular ya está en D'CASA» y la tienda lo resuelve (Gerencia › ficha › «Quitar Google»).
8. **Una entrada por Google cierra las otras sesiones de esa cuenta** (así funciona la llave de sesión de `auth_oauth`).
9. **Tiempos**: la respuesta es igual de texto, pero con un celular real se encola un correo (milisegundos de diferencia). El freno por
   conexión y por cuenta de Google limita cuánto se puede medir.
10. **En staging no salen correos a clientes**: ahí solo se puede probar con el código en persona (pestaña Google de la ficha).
11. **Política de privacidad**: falta que el abogado apruebe el texto de arriba y que se publique antes de encender el botón en producción.
12. Las personas con una cuenta de la tienda por correo y contraseña que además entren con Google: el flujo las reconoce por su ficha (celular + código), **nunca por
    coincidir el correo**, para que nadie reclame con un correo que escribió antes sin verificar. (Desde el 19 dic una ficha **sin ningún
    usuario** sí se liga por el correo que Google verificó: ver «Menos freno».)

## Revisión adversarial (releí el diff como atacante, 12 dic)

Lo que encontré y arreglé **antes** de entregar (cada punto tiene su prueba):

1. **La puerta de Odoo.** `auth_oauth` trae `/auth_oauth/signin` con el flujo implícito, sin comparar el `state` con la sesión, con
   redirección a lo que traiga el `state` y creando usuarios solo; y «Odoo.com» viene encendido. Se cerró (404), `_auth_oauth_signin`
   rechaza siempre, se apagó «Odoo.com» y no sale ningún proveedor en `/web/login`.
2. **Un token de otra aplicación.** Se exige `aud` = ID de D'CASA (y `azp`), `iss` de Google, `nonce` del viaje y `email_verified` **igual a `true`**
   (no «true», no 1); y un segundo `userinfo` con el `access_token` (en la cabecera `Authorization`, no en la dirección) tiene que decir lo mismo.
3. **El pase de «cambiar mi Google»** valía para cualquier cuenta de Google de la misma sesión: ahora va atado a la cuenta que acertó el código
   y vence a los 5 minutos.
4. **«Quitar mi Google» desde una sesión** podía quitárselo a la ficha de una empresa si quien lo pedía era un contacto suyo: ahora solo quita el
   del propio usuario de la ficha.
5. **Dos intentos a la vez con el mismo código** (dos pestañas, o dos personas con el código de la tienda) podían gastarlo dos veces: el código se
   bloquea en la base (`FOR UPDATE`) al comprobarlo.
6. **Una ficha «ocupada» con Google** (alguien escribe en Mi cuenta un celular que nadie había registrado) la heredaba, con el Google de esa persona
   colgado, la dueña real del celular al registrarse solo con su número. Ahora una ficha con Google ligado pide el código de socio de la factura.
7. **El cupo de correos de las facturas**: además de los topes por celular, conexión y cuenta de Google, hay 40 códigos por hora en todo el sitio
   (solo los que de verdad salen).
8. **El secreto del cliente** se quedaba un rato en el registro transitorio de los Ajustes: se limpia al guardar; nunca vuelve a la pantalla.
9. **Lo que cuenta como «mismo mensaje»**: los topes, un correo sin canal, un celular de empresa o de contacto y una ficha del equipo contestan
   igual que un celular que no existe; los errores del código también cuentan contra celulares que no existen.
10. **Ligar con el correo de la cuenta de Google** (que Google acaba de verificar) es lo único que se acepta cuando el correo de la ficha no está
    verificado; el código **nunca** va al correo de la cuenta de Google de quien lo pide (con eso, cualquiera con un celular ajeno se lo mandaría
    a sí mismo).
11. **Un usuario del equipo** no entra ni se liga por Google aunque tenga el mismo correo o un `oauth_uid` escrito a mano (se rechaza al entrar, al
    pedir el código y al ligar), y el usuario que se crea se comprueba al crearlo (solo del portal).
12. **El regreso de Google en caché o repetido**: el borde no lo guarda ni lo repite (gasta su `state`), y las páginas llevan `no-store`, `noindex` y
    `no-referrer`.

Lo que **no** se pudo cerrar del todo está en «Riesgos pendientes».

## Cómo volver atrás

- Apagar: quitar la marca «Allow users to sign in with Google» (instantáneo, sin desplegar).
- Quitar todo: desinstalar `dcasa_google` (y quitarlo de `ODOO_MODULES` y del `Makefile`) o revertir los commits de la rama `r2-google`.
- Un cliente concreto: Gerencia › ficha › Google › «Quitar Google», o el cliente en Mis datos.

## Pruebas

`addons/dcasa_google/tests/` (**124 pruebas, 0 fallas**): lo puro (PKCE con el vector del RFC 7636, `id_token` con cada ataque: emisor, `aud`, vencido,
`nonce`, `email_verified`; las dos llamadas a Google con `requests` reemplazado), el código (un solo uso, vencido, 5 intentos, otra cuenta de Google,
espera creciente por celular, conexión y cuenta de Google, topes por hora y del sitio), la enumeración (mismas páginas), el usuario del equipo (no
entra, no se liga, no recibe código), un Google ya ligado a otra ficha, cambiar con paso explícito, crear cuenta (portal, correo repetido),
redirecciones (solo rutas de la tienda), `state` inventado/repetido/sin viaje/vencido, las rutas de OAuth de Odoo cerradas, los permisos de lo que se
guarda y que no haya ningún ID ni secreto real en el código. Corridas del 12 dic: las completas de `dcasa_mi_cuenta` y `dcasa_socios` (770, 0
fallas) con este módulo instalado, `dcasa_guia` y `dcasa_base:TestSuperficieRpc` (0 fallas), `edge/` (332 + typecheck), `scripts/tests` (28) y
`ruff check addons`. Falta la suite completa de `dcasa_base` y de los demás módulos: la corre el CI.
