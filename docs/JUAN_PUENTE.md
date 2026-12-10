# El puente de WhatsApp de D'CASA (para Juan)

Esta guía es para la dueña. Está escrita sin tecnicismos; lo que es solo para quien opera el sistema va
al final, en el apéndice.

> **Estado (2026-12-03):** el puente está construido y probado con un WhatsApp de mentira (un doble), pero **todavía
> no se ha conectado a un WhatsApp real ni se ha desplegado**. El WhatsApp de la tienda lo atiende Juan por la **API
> oficial de Meta** ([JUAN_CANALES.md](JUAN_CANALES.md)). El puente se va a usar para el **WhatsApp de seguimiento**: un
> **segundo número** para seguir a los clientes pasadas las 24 horas ([SEGUIMIENTO_QR.md](SEGUIMIENTO_QR.md)). El
> 2026-12-03 se le hizo una auditoría y se reforzó la conexión (sección 12). Lo que solo se ve con un WhatsApp de verdad
> sigue sin verse: por eso el primer día se hace con calma y con la lista de la sección 3.

---

## En una frase

El puente es el «teléfono» que sostiene WhatsApp las 24 horas para que el asistente («el equipo de D'CASA»)
pueda leer lo que escriben los clientes y contestarles, incluso con fotos y documentos. Funciona vinculando
un número **como si fuera WhatsApp Web** (por código QR).

## Lo importante antes de todo

1. **Es un camino no oficial.** WhatsApp (Meta) no lo aprueba y puede **bloquear el número** sin aviso y sin
   apelación. Tú lo decidiste sabiéndolo. Esta guía te dice cómo bajar ese riesgo (sección 6) y qué hacer si
   pasa (sección 7), pero **nadie puede garantizar que no te bloqueen**.
2. **Tu teléfono sigue funcionando igual.** Sigues leyendo y contestando desde el teléfono. Lo que tú
   escribes desde ahí el asistente lo nota y **se calla** en esa conversación (la toma una persona). Por eso
   conviene **apagar la respuesta automática** de WhatsApp Business en ese teléfono («Gracias por
   comunicarte…»): el asistente la toma por una persona y se calla (decisión 8 de la sección 11).
3. **Nunca pegues una contraseña o clave en un chat ni en GitHub.** Van solo en el panel de Cloudflare.

---

## 1. Qué necesitas tener listo

- La cuenta de Cloudflare de D'CASA (ya la usa la tienda).
- El **teléfono del negocio** con WhatsApp, con internet, en tus manos el día de vincular.
- Un gestor de contraseñas (para crear y guardar los dos secretos de abajo).
- Telegram, si quieres que el sistema te **avise** cuando WhatsApp se desconecte (recomendado).
- El Worker del asistente (`juan`) ya desplegado: el puente se conecta a él.

## 2. Poner los secretos (una sola vez)

Los secretos **no pasan por GitHub**: los pegas tú en Cloudflare, en el Worker del puente
(**dcasa-puente-wa**; el de pruebas se llama **dcasa-puente-wa-staging**):

> Cloudflare → Workers y Pages → **dcasa-puente-wa** → Configuración → **Variables y secretos** →
> Agregar → tipo **Secreto**.

| Nombre | Para qué sirve | Cómo es |
|---|---|---|
| `WA_TOKEN` | La contraseña que comparten el puente y el asistente (`juan`). | Generada por ti con tu gestor: **mínimo 24 caracteres, solo letras, números y guiones** (sin ñ, tildes ni símbolos raros). **El mismo valor** que en el Worker `juan`. |
| `WA_SESION_CLAVE` | Cierra con llave la sesión de WhatsApp guardada (nadie que vea la base de datos puede usarla). | Otra contraseña **distinta**, de **mínimo 32 caracteres**. **No se cambia nunca** una vez puesta (si se pierde o se cambia mal, hay que volver a escanear el QR). Guárdala en tu gestor. |
| `TELEGRAM_BOT_TOKEN_JUAN` | *(Opcional)* El bot de Telegram que te avisa. | El que te da BotFather. |
| `ALERTA_TELEGRAM_CHAT` | *(Opcional)* Tu chat de Telegram, a donde llegan los avisos. | El número de tu chat. |

Mientras falten los dos primeros, **el puente no hace nada peligroso**: no enciende el contenedor, no intenta
conectar WhatsApp y, si le preguntas cómo está, contesta «sin configurar» y **solo los nombres** de lo que
falta. Cuando los pones, empieza solo (en un minuto).

> Al desplegar nuevas versiones **nunca se borran** los secretos que pusiste en el panel.

## 3. Enlazar el número con el código QR

Hazlo **solo cuando hayas decidido el número** y con el asistente ya probado.

### Lista para el primer día

**Antes de empezar**

- [ ] Hazlo **fuera del horario de atención** (de noche o un domingo), sin apuro. Si algo sale mal, nadie se
      queda esperando.
- [ ] El número nuevo ya lleva **unos días de uso normal desde el teléfono**: conversaciones de verdad con
      gente que lo tiene guardado. Un chip recién comprado que el mismo día empieza a escribirle a desconocidos
      es lo que WhatsApp bloquea más rápido.
- [ ] En ese teléfono: WhatsApp → Ajustes → Cuenta → **Verificación en dos pasos** activada (un PIN que solo
      tú sabes) y un correo de recuperación.
- [ ] En ese teléfono: **apagados** el mensaje de bienvenida y el de ausencia de WhatsApp Business.
- [ ] El teléfono con batería, con internet estable y en tus manos.
- [ ] Los dos secretos puestos (sección 2) y el aviso por Telegram configurado.
- [ ] «WhatsApp de seguimiento» **apagado** en los Ajustes de Juan (viene apagado). Se enciende al final.

**Vincular**

1. En el teléfono: **WhatsApp → Ajustes → Dispositivos vinculados → Vincular un dispositivo**.
2. Pide el código QR en Odoo › Conversaciones › Conexiones (solo Gerencia). La pantalla pregunta sola cada pocos
   segundos durante unos 3 minutos; si se detiene, vuelve a pedirlo. (Todavía no muestra cuánto le queda a
   cada código: por eso el paso 3 dice «enseguida».)
3. Apunta la cámara al código **enseguida**. Cada código dura poco: **60 segundos el primero y 20 segundos
   los siguientes**; el sistema va sacando uno nuevo solo mientras tengas la pantalla abierta. Si el teléfono
   dice «Revisa tu conexión y vuelve a intentarlo», el código ya había vencido: espera el siguiente y
   escanéalo apenas aparezca.
4. Después de escanear, **espera hasta un minuto sin tocar nada** (no pidas otro código ni reinicies). El
   estado pasa a **conectado** y en la lista de dispositivos del teléfono aparece uno llamado **DCASA Panama**.
5. **La prueba que de verdad cuenta:** desde **otro** teléfono, escríbele al número. El asistente tiene que
   contestar. Pídele también una foto del catálogo: tiene que llegar la imagen. (Si solo miras que diga
   «conectado», puede pasar que el aparato haya quedado a medio instalar. Quien opera comprueba además que
   `instalacionCompleta` sea `true`, apéndice A.)

**Los primeros días**

- [ ] **Día 1:** no enciendas todavía el «WhatsApp de seguimiento». Deja que el número solo **reciba y
      conteste** a quien le escriba (pruebas tuyas y del equipo).
- [ ] **Días 2 a 7:** enciéndelo con **pocos contactos nuevos por día**: baja el tope en los Ajustes de Juan
      (viene en 10; para la primera semana conviene bastante menos, por ejemplo la mitad, y subirlo de a
      poco; es una recomendación de prudencia, la cifra la pones tú). Empieza por clientes que te conocen y
      que con seguridad van a contestar: que **respondan** es lo que más protege al número.
- [ ] Mira cada día el estado (sección 4) y, en el teléfono, **Dispositivos vinculados**: solo debe estar
      «DCASA Panama».
- [ ] Si alguien contesta molesto, o WhatsApp muestra cualquier aviso, **para** (sección 7) antes de seguir.

Una vez vinculado **no vuelve a pedir el código**, aunque se reinicie todo: la sesión queda guardada,
cifrada, dentro del propio sistema. Si nadie tiene abierta la pantalla del código, el puente **no** sigue
generando códigos: queda quieto hasta que alguien lo pida.

## 4. Cómo saber cómo está

El estado tiene seis posibilidades:

| Estado | Qué significa | Qué haces |
|---|---|---|
| **conectado** | Todo bien. | Nada. |
| **necesita QR** | Nunca se vinculó, o se desvinculó desde el teléfono. | Escanear un código nuevo (sección 3). |
| **desconectado desde hace N min** | Estaba vinculado y se cayó la conexión. Se reintenta solo. | Esperar unos minutos; si pasa de 10, te llega el aviso de Telegram. |
| **bloqueado** | WhatsApp **restringió o cerró** la sesión. El puente se queda quieto: **no reintenta solo**. Te llega un aviso de Telegram al momento. | Sección 7, fila «bloqueado». No reinicies ni vuelvas a vincular varias veces. |
| **apagado** | El interruptor `PUENTE_ACTIVO` no está en «on». | Solo si lo apagaste tú a propósito. |
| **sin configurar** | Faltan secretos (se listan por nombre). | Sección 2. |

## 5. Lo que el puente hace por ti

- **Responde con ritmo humano:** muestra «escribiendo…» mientras el asistente piensa y antes de cada
  burbuja, marca el mensaje como leído, deja **al menos 1 segundo entre burbujas** y un poco más al azar, y
  manda de una persona a la vez (nunca en ráfaga). No contesta nunca a grupos ni a estados.
- **No pierde lo que escribieron mientras estaba desconectado:** si un cliente escribe justo cuando el
  puente se está reconectando o reiniciando, el mensaje se entrega al volver. Si llegó con más de 2 horas de
  atraso, el asistente no lo contesta solo: lo deja para una persona (regla de Juan). Lo de más de un día no
  se toca.
- **Si Juan (el asistente) está caído un rato,** los mensajes de los clientes **no se pierden**: se guardan
  (cifrados, hasta 48 horas) y se entregan en cuanto vuelva.
- **Cuando escribes tú desde el teléfono,** el asistente se entera y deja de contestar esa conversación.
- **Antes de escribirle primero a alguien, comprueba que ese número tenga WhatsApp.** Si no lo tiene, no
  sale nada y el mensaje queda como fallido con ese motivo (escribirle a números que no existen es de lo que
  más delata a un número).
- **Se cuida solo de reconectar con desesperación:** cada reintento espera más que el anterior y nunca a la
  misma hora exacta; si WhatsApp lo desvincula o lo bloquea, **para y espera a una persona**.
- **Copia de seguridad diaria** de la sesión (cifrada), 7 días. También guarda una copia antes de borrar la
  sesión al desvincular.
- **Te avisa por Telegram** si WhatsApp lleva 10 minutos desconectado, **al momento si WhatsApp lo bloquea**,
  y cuando vuelve.

## 6. Cómo bajar el riesgo de bloqueo

Lo que más delata a un bot no es lo que dice, sino **cómo** escribe. Ya está puesto:

- **Topes de envío** (se pueden bajar, no conviene subirlos): 10 mensajes por minuto, 400 por día, 30 por
  hora a una misma persona, y **15 personas nuevas por día** (gente que nunca te escribió; con `LIMITE_FRIOS_DIA` en
  0 no hay este tope, como pide la Zona de Ataque: entonces te protegen el botón rojo y el «un solo intento»).
- **El asistente solo contesta** a quien escribe. Los seguimientos son los dos que tú decidiste (a las 5 horas
  y a los 5 días), nunca campañas masivas.
- **Escribir primero** (el WhatsApp de seguimiento) tiene sus propios frenos en Odoo
  ([SEGUIMIENTO_QR.md](SEGUIMIENTO_QR.md)): pocos por día, minutos entre uno y otro, un solo intento, en
  horario, y siempre diciendo quién escribe (sin la frase «responde BAJA» desde el 2026-12-10; quien escriba BAJA queda en
  «No contactar»). El puente además comprueba que el número
  exista y nunca le muestra «escribiendo…» a quien no ha escrito.
- **Reconexiones con freno:** esperas que crecen (3 s, 6 s, 12 s… hasta 5 minutos), con azar, y un reinicio
  del contenedor que también espera cada vez más (2,5 → 5 → 10 → 20 → 40 minutos, tope 1 hora).

Lo que **te toca a ti**:

- Usa un número **con historia** (de uso real desde hace tiempo), no una línea recién comprada.
- **Pide a la gente que guarde el número** en sus contactos. Los números que muchos guardan y con los que
  se conversa van menos al bloqueo.
- **No envíes mensajes masivos** ni listas de difusión desde ese número, ni por el teléfono.
- Activa la **verificación en dos pasos** de WhatsApp en ese número.
- Mantén el teléfono con batería e internet y **ábrelo al menos una vez cada pocos días**.
- No vincules y desvincules muchas veces seguidas. Si un intento no sale, espera unos minutos antes del
  siguiente.
- **Nunca** vincules el mismo número en dos sitios a la vez (producción y pruebas, u otro programa de
  WhatsApp Web automático): se quitan la conexión el uno al otro y eso se ve muy mal.
- **Despliega fuera de horario.** Cada despliegue del puente lo reinicia; lo recibido se entrega antes de
  apagar, pero es mejor que no haya nadie escribiendo.
- Si alguien reporta o bloquea al número, o WhatsApp muestra un aviso de «actividad inusual», **para** (ver
  sección 7) antes de que se agrave.
- Ten el **plan B** (sección 8) preparado de antemano, no el día del bloqueo.

## 7. Qué hacer si se cae

**Lo primero, siempre:** mira qué dice el estado (Odoo › Conexiones, o el aviso de Telegram) y busca esa
palabra en la tabla. **No aprietes «Reiniciar» por si acaso**: casi todo se arregla solo, y reiniciar o
volver a vincular muchas veces es justo lo que WhatsApp castiga.

| Qué ves | Qué hacer |
|---|---|
| **«Desconectado hace 2 o 3 min»** | Nada: se reconecta solo. |
| Aviso de Telegram: **«lleva 10 min sin conexión»** | 1) Mira que el teléfono del negocio tenga internet y que WhatsApp abra. 2) Espera 10 minutos más: el sistema reinicia solo el contenedor. 3) Si sigue igual, aprieta **«Reiniciar» una vez** (no pide QR) y espera 5 minutos. 4) Si sigue igual, avisa a quien opera: no sigas reiniciando. |
| **«Necesita QR»** o en el teléfono ya no aparece «DCASA Panama» | La vinculación se perdió (la quitaron desde el teléfono, el teléfono estuvo muchos días sin abrir WhatsApp, o WhatsApp la cerró). Abre la pantalla del código y escanea uno nuevo (sección 3, pasos 1 a 5). Hasta entonces el asistente no contesta por ese número. |
| **«Bloqueado»** (aviso de Telegram «ATENCIÓN…») | WhatsApp restringió o cerró la sesión. **No reinicies ni vuelvas a vincular.** 1) Abre WhatsApp en el teléfono de ese número: ¿abre?, ¿muestra un aviso o una cuenta atrás? 2) Si muestra un aviso con tiempo, **espera a que pase** y sigue atendiendo desde el teléfono. 3) Solo después, y una sola vez, «Reiniciar». 4) Si WhatsApp dice que la cuenta está cerrada, ese número ya no sirve para el puente: sección 8. |
| Se desvincula **seguido** | No sigas reintentando: es una señal de WhatsApp. Para (fila de abajo) y mira la sección 8. |
| WhatsApp **avisa o restringe** el número, o mucha gente se queja | **Para de inmediato:** apaga «WhatsApp de seguimiento» en los Ajustes de Juan y borra el secreto `WA_TOKEN` en el panel de Cloudflare (el puente apaga el contenedor en un minuto; nada se borra y se puede reanudar). Sigue atendiendo desde el teléfono con normalidad. |
| El estado dice **conectado** pero el asistente no contesta | Escríbele desde otro teléfono. Si en 2 minutos no contesta: «Reiniciar» **una vez**. Si sigue, avisa a quien opera (puede ser Juan y no el puente). |
| Un mensaje a un cliente quedó **fallido: «ese número no tiene WhatsApp»** | El celular de la ficha está mal o no usa WhatsApp. Corrige el número o llámalo. No lo reintentes. |
| Quieres **cambiar de teléfono o de número** | «Desvincular» (borra la sesión y saca un código nuevo en la misma pantalla) y vincula el otro (sección 3). |
| Se perdió o se dañó la sesión guardada | Se restaura desde la copia diaria (apéndice B). Si no se puede, escanear un QR nuevo. |

El aviso de Telegram nunca lleva el código QR ni contraseñas; solo te dice qué pasa y dónde mirar.

## 8. «Coexistencia» y el plan B (la API oficial de Meta)

**La alternativa oficial** se llama *WhatsApp Cloud API*: Meta te da un acceso aprobado y el número está a
salvo. Cuesta poco: responder a un cliente dentro de las 24 horas de su último mensaje es gratis; escribir
primero o después de las 24 horas exige **plantillas aprobadas** que Meta cobra por mensaje (unos centavos).
Hay trámites con Meta (verificar el negocio con el RUC), y Meta ve que la atención es automatizada (lo
correcto: el asistente ya se presenta como automático y ofrece una persona).

**«Coexistencia»** es la forma de usar la API oficial **sin dejar de usar el teléfono**: el mismo número
queda a la vez en la app **WhatsApp Business** del teléfono y en la API. Tú y tus vendedoras siguen
contestando desde el teléfono y el asistente atiende por la API. Condiciones, según lo que leímos (no pudimos
abrir las páginas oficiales de Meta desde aquí: **confírmalas el día que decidas**):

- El número tiene que estar en la app **WhatsApp Business** (no en el WhatsApp normal).
- Hay que abrir la app en el teléfono **al menos cada 14 días** o se pausa el enlace.
- No sincroniza grupos ni mensajes temporales.

**Cuándo conviene pasar a la API oficial:**

- WhatsApp avisó, restringió o bloqueó el número, o se desvincula seguido sin explicación.
- El número de ventas se volvió demasiado importante para arriesgarlo (perderlo es perder el teléfono de la tienda).
- Quieres escribirle primero a muchos clientes (campañas, recordatorios): por QR eso es lo que más riesgo da.
- WhatsApp cambia su protocolo y el puente se rompe más de lo razonable.

El asistente **ya tenía el adaptador de la API oficial preparado** como plan B, y así se hizo: desde el 2026-11-02
WhatsApp va por la API oficial ([JUAN_CANALES.md](JUAN_CANALES.md)) y el puente nunca se encendió.

> Recomendación honesta de la auditoría (docs/auditoria/ronda7/crm-whatsapp.md): para **el número de
> ventas**, lo más seguro es la API oficial con coexistencia; el QR queda mejor sobre **un segundo número**
> o como respaldo. La decisión de usarlo igual es tuya y ya la tomaste sabiéndolo.

## 9. Qué guarda el puente y qué no

- **Guarda**, cifrada, la sesión de WhatsApp (lo que evita escanear el QR cada vez) y sus copias de 7 días.
- **No guarda** los mensajes ni los archivos de los clientes: pasan directo al asistente. La única excepción
  son los mensajes que el asistente no pudo recibir, que esperan cifrados hasta 48 horas.
- **En los registros del sistema nunca** aparece el QR, una contraseña, un texto de cliente ni un número de
  teléfono completo (solo los últimos 4 dígitos).
- Los archivos que **recibimos** de clientes tienen tope de tamaño (fotos y audios hasta 10 MB, documentos y
  videos hasta 12 MB); si uno pasa, el asistente igual recibe el mensaje y sabe que había un archivo.
- Una foto de comprobante de pago o de identidad **no la ve la IA**: se anota para una vendedora (regla del
  asistente, docs/JUAN.md).

## 10. Cuánto cuesta

El contenedor del puente encendido todo el mes se midió en el CRM de origen en **≈ $1.50 a $2.00 al mes**,
dentro del plan de Cloudflare que ya pagas. (La alarma que lo vigila cada 30 segundos no se ha medido aún;
se mirará a las 24 horas del primer despliegue.) La copia en R2 está apagada: si la enciendes, es otro recurso
(centavos).

## 11. Decisiones que te tocan

1. **El número** que se vincula (tú lo decides al final). Recomendación: no el de ventas +507 6026-1919 si
   puedes evitarlo (sección 8).
2. ¿Quieres el **aviso por Telegram**? Necesita `TELEGRAM_BOT_TOKEN_JUAN` y `ALERTA_TELEGRAM_CHAT`.
   Recomendación: sí; sin él un bloqueo o una caída de noche no se ve hasta la mañana.
3. ¿Quieres una **segunda copia de la sesión en R2**, fuera del sistema (protege si se borra el Worker por
   error)? Está apagada. Encenderla es un cambio pequeño de configuración y un bucket nuevo.
4. ¿Cuándo pasar al **plan B**? (sección 8).
5. **Cuánto espera el asistente a que el cliente termine de escribir** antes de contestar (la «ráfaga»,
   `BUFFER_SEGUNDOS` en `juan/wrangler.jsonc`): hoy **15 segundos**. Otra instalación del mismo sistema lo
   bajó a 7. Más corto = contesta antes, pero puede contestar cuando el cliente todavía está escribiendo.
   Recomendación: dejar 15 el primer mes en el número nuevo (se ve más humano) y revisarlo con datos.
6. **Cuánto dura como máximo el «escribiendo…» de cada burbuja**: hoy **5 segundos**. La otra instalación lo
   bajó a 3. Más corto = respuestas más ágiles y un poco más de aspecto de máquina. Recomendación: dejar 5
   mientras el número sea nuevo.
7. **El tamaño del contenedor** (`lite`: el más pequeño y barato). Recomendación: seguir en `lite`; subir a
   `basic` solo si el estado muestra mensajes en fila sin atender o el contenedor se apaga por memoria.
8. **Apagar la respuesta automática de WhatsApp Business** en el teléfono de ese número. Recomendación: sí,
   apagarla (si no, cada «Gracias por comunicarte…» calla al asistente en esa conversación).
9. **Mensajes atrasados:** hoy el asistente contesta lo que llegó con hasta **2 horas** de atraso (regla de
   Juan) y deja lo demás para una persona. La otra instalación eligió 15 minutos. Recomendación: dejar 2
   horas en un número de seguimiento (mejor contestar tarde que no contestar) y revisarlo si un día el puente
   pasa horas caído.
10. **Aviso «no entran mensajes hace N minutos»** en horario de atención: **no está puesto**. La otra
    instalación avisa a los 60 minutos. Recomendación: no ponerlo todavía; en un número de seguimiento, que
    recibe pocos mensajes, avisaría todos los días sin motivo. Decidirlo con un mes de uso.

## 12. Qué cambió el 2026-12-03 (auditoría del puente)

Se revisó el puente entero y se compararon sus fallas con las que ya había pagado otra instalación del mismo
código. Todo lo de abajo quedó arreglado y con su prueba; **nada de esto se ha visto todavía con un WhatsApp
de verdad**.

| Qué pasaba | Cómo queda |
|---|---|
| Los mensajes que un cliente mandaba **mientras el puente se reconectaba o reiniciaba se perdían** (se tomaban por «historial»). | Se entregan al volver. Lo de más de 2 horas lo ve una persona; lo de más de un día no se toca. |
| Al apagarse para un despliegue, salía a los 500 ms: lo ya recibido y sin entregar se perdía. | Cierra la conexión con orden y espera hasta 20 segundos a entregar lo pendiente y guardar la sesión. |
| Si el Worker tardaba más de 8 segundos en volver, el mensaje recibido se daba por perdido. | Reintenta durante un minuto y medio. |
| **Vincular costaba varios intentos:** al escanear, WhatsApp pide reconectar y el puente releía la sesión antes de terminar de guardarla. | Espera a que la sesión esté guardada antes de reconectar; si no llegó, usa la que tiene en memoria. |
| La vigilancia podía pedir «reconecta», o reiniciar el contenedor, **justo mientras alguien escaneaba**. | Mientras se vincula (o una conexión está abriendo) nadie reconecta ni reinicia. |
| El código QR se mostraba hasta 45 segundos aunque ya hubiera vencido. | Cada código vale lo que WhatsApp lo deja vivo (60 s y 20 s), dice cuánto le queda y se olvida al cerrarse. |
| Sin vincular, el puente generaba códigos día y noche aunque nadie los mirara. | Código a pedido: solo mientras alguien tiene la pantalla abierta. |
| «Desvincular» dejaba restos de la sesión vieja y el código nuevo solo salía tras «Reiniciar». | Borra la sesión entera (queda una copia) y saca el código en la misma pantalla; funciona aunque el contenedor esté colgado. |
| Una conexión que abría y se caía a los segundos reconectaba **cada 3 segundos para siempre**. | La espera solo vuelve a empezar si la conexión duró al menos un minuto; todas las esperas llevan azar. |
| Con la sesión dañada, el contenedor se reiniciaba cada 2 minutos y medio sin fin (miles de intentos al día). | Cada reinicio espera el doble que el anterior, hasta 1 hora. |
| Si WhatsApp restringía o cerraba la cuenta, el puente **seguía insistiendo** cada minuto. | Estado «bloqueado»: se queda quieto, avisa al momento y espera a una persona. |
| Dos sesiones sobre el mismo número se quitaban la conexión cada minuto, sin fin. | Cada vez espera el doble (hasta 15 minutos); y un contenedor viejo que quedó vivo se apaga solo. |
| Consultar la versión de WhatsApp podía colgar la conexión (sin límite de tiempo, en cada reconexión). | Una vez por arranque y con tope de 3 segundos. |
| Un cambio de la sesión que no se pudo guardar se perdía en silencio. | Se guardan en orden, se reintentan y el estado dice si hay algo sin guardar. |
| Un envío que se quedaba colgado bloqueaba la fila de todos los demás. | Tope por mensaje; devuelve lo que sí salió y renueva la conexión. |
| Se podía escribir primero a un número **sin WhatsApp**: quedaba como «enviado» y gastaba el tope del día. | Se comprueba antes; si no tiene, no sale nada ni gasta tope. |
| No había «escribiendo…» mientras el asistente pensaba. | Lo hay, solo para quien escribió hace poco. |
| La foto de perfil podía frenar la respuesta hasta 8 segundos. | Juan deja de esperarla a los 3 segundos y la pide otro día. (Pedirla **después** de contestar es un cambio en el motor de Juan, pendiente.) |

**Queda pendiente** (no es del puente o lo decides tú): que la pantalla de Conexiones muestre la cuenta atrás
del código; que Odoo no reintente un «ese número no tiene WhatsApp»; que Juan pida la foto de perfil después
de contestar; la regla «una respuesta automática del teléfono no calla al asistente»; y las decisiones 5 a 10.

---

# Apéndice para quien opera (técnico)

Todo con `WA_TOKEN` (**del gestor de contraseñas, no del chat**) en la variable `WA_TOKEN` de tu terminal:
`export WA_TOKEN='…'` y `PUENTE=https://dcasa-puente-wa.dcasapty.workers.dev` (o el de staging). El token va
siempre en la cabecera `Authorization: Bearer`; **nunca en la URL** (no se acepta).

## A. Rutas (todas con token salvo `/health`)

| Ruta | Para qué |
|---|---|
| `GET /health` | «ok». Sin token. |
| `GET /api/estado` | `estado` (`conectado` · `necesita_qr` · `desconectado` · `bloqueado` · `iniciando` · `apagado` · `sin_configurar`), `conectado`, `desconectado_min`/`desconectado_desde`, la sesión (`vinculado`, `instalacionCompleta`, `siguiente`, `sinSubir`, `preKeys`…), contadores, cuota, copias, `pendientes`, `secretos_faltantes`. En `contenedor`: `ultimoCierre` y `ultimoError` (el código de cierre de WhatsApp y qué significa), `proximoIntentoEn`, `vinculando`, `qrEnReposo`, `bloqueo`, `credencialesSinGuardar`, `atrasadosEntregados`, `sinWhatsApp`, `entrantesEnCola`. En `latido`: `reiniciosSeguidos`. Sin `WA_TOKEN` configurado responde igual, sin token, pero solo con los **nombres** que faltan. |
| `GET /api/qr` | El QR como imagen (`data:image/png;base64,…`) mientras sirve, con `venceEnMs` (cuánto le queda: 60 s el primero, 20 s los siguientes), `edadMs`, `preparando` (viene uno en camino) y `vinculando`; `qr: null` si ya está conectado. **Pedirlo es lo que hace que salgan códigos**: mientras se pida (cada 2 s) hay tandas; 5 minutos sin pedirlo y el puente queda en reposo; con el puente desvinculado, pedirlo abre una sesión nueva. Sin caché. Nunca se imprime en registros. |
| `POST /api/presencia` | `{para}` → «escribiendo…» para ese chat mientras Juan piensa. El puente lo repite cada 10 s, hasta 90 s o hasta que empieza a salir la respuesta, y **solo** si esa persona escribió en los últimos 15 minutos (`mostrado: false` si no). No enciende el contenedor, no cuenta para los topes y nunca devuelve un error que valga reintentar. |
| `POST /api/foto-perfil` | `{para}` (celular, jid de persona o `@lid`) → 200 `{ok, mime, base64}` con la foto pequeña de WhatsApp (`profilePictureUrl(jid,'preview')`, bajada solo de `pps.whatsapp.net` / `mmg.whatsapp.net`, hasta 300 KB); 404 si no tiene foto o no la deja ver (lo normal); 400 destino inválido (grupos y estados nunca); 409 sin conexión; 502 la descarga falló. No escribe nada ni cuenta para los topes de envío. |
| `POST /api/enviar` | `{para, chunks:[…], medios?:[{tipo:"imagen\|documento", url, nombre?, mime?, pie?}]}`. Respuestas: 200 `{ok, id_mensaje, ids, enviados}`; 400 cuerpo inválido; 409 sin conexión; 422 medio rechazado **o `motivo: "sin_whatsapp"`** (primer contacto a un número que no tiene WhatsApp: no salió nada y no se reintenta); 429 tope (`Retry-After`); 502 falla (con `parcial` e `ids` de lo que sí salió; también si un mensaje no salió en 45 s, o 120 s un archivo); 503 apagado, cola llena o `motivo: "sin_comprobar"` (no se pudo saber si el número existe: se reintenta). |
| `POST /api/reiniciar` | Destruye y levanta el contenedor (**no pide QR**). Tras desplegar una imagen nueva, úsalo para que la tome. |
| `POST /api/desvincular` | Cierra la sesión en WhatsApp, borra la sesión **entera** (queda una copia restaurable) y abre una nueva: el QR sale enseguida por `/api/qr`. Si el contenedor no contesta en 20 s, lo hace el Durable Object (apaga, borra con copia y levanta limpio); en ese caso hay que quitar el dispositivo a mano en el teléfono. |
| `GET/POST /api/copias` · `GET /api/copias/exportar?id=` | Listar · sacar una copia ahora · bajar una copia (cifrada) como archivo. |
| `POST /api/restaurar` | Ver B. |
| `POST /api/podar` · `POST /api/recifrar` | Podar pre-keys (válvula manual) · recifrar con la clave nueva (C). |
| `/puente/*` | Solo del contenedor, con **su** token (derivado del `WA_TOKEN` por HMAC). Con `WA_TOKEN` no se abren, y con el del contenedor no se abre `/api/*`. Incluye `DELETE /puente/sesion` (borra la sesión entera, guardando antes una copia). |

Variables (en `puente-wa/wrangler.jsonc`): `PUENTE_ACTIVO`, `PUENTE_BASE_URL`, `MEDIOS_HOSTS_PERMITIDOS`
(dominios de los que se descargan medios: por defecto `dcasapty.com` y `dcasapty.workers.dev`),
`LIMITE_POR_MINUTO`, `LIMITE_POR_DIA`, `LIMITE_POR_DESTINATARIO_HORA`, `LIMITE_FRIOS_DIA` (personas nuevas por día,
15 de fábrica; **«0» = sin tope**: nunca contesta 429 «frios», es lo que usa la Zona de Ataque; el máximo es 1000 y un
valor vacío, negativo o raro vuelve a 15, nunca a «sin tope»; se queda en 15 hasta que la dueña encienda la Zona «sin
tope»: entonces se pone `"0"` en `puente-wa/wrangler.jsonc` y se despliega el puente), `VERIFICAR_NUMERO_FRIO`
(«on»; «off» solo como salida de emergencia si WhatsApp cambia esa consulta y empieza a negar números buenos),
`ALERTA_MINUTOS`, `ALERTA_REAVISO_MINUTOS`, `COPIA_R2`. El mínimo entre burbujas (1 s) no baja de eso aunque se
configure menos.

Qué hace el puente con cada cierre de WhatsApp (`contenedor.ultimoCierre`):

| Cierre | Qué significa | Qué hace |
|---|---|---|
| 401 | El teléfono quitó el dispositivo. | Borra la sesión (con copia) y queda **desvinculado**: no reconecta solo; el siguiente pedido de QR empieza de cero. |
| 402 · 403 · 406 | WhatsApp restringió, no deja entrar o cerró la cuenta. | **Bloqueado**: ni un intento más, aviso inmediato; la sesión no se borra. Sale con «Reiniciar» o «Desvincular». |
| 405 | Pide una versión más nueva del cliente. | Vuelve a consultar la versión y espera al menos 60 s. Si persiste, hay que actualizar Baileys. |
| 440 | Otra sesión tomó el número. | Espera 1, 2, 4, 8 y hasta 15 minutos (el doble cada vez). Buscar el otro sitio donde está vinculado. |
| 515 | WhatsApp pide reiniciar (normal al vincular). | Reconecta en 1 s la primera vez, después de guardar la sesión; si se repite, espera creciente. |
| 408 sin vincular | Se acabó la tanda de códigos QR. | Otra tanda si alguien pidió el código hace menos de 5 min; si no, reposo. |
| Los demás (408, 428, 500, 503…) | Caída de red o del servidor. | Reconecta con espera creciente y azar: 3, 6, 12… 60 s; tras diez fallas seguidas, hasta 5 min. |

Cómo Juan debe usarlo (contrato, docs/JUAN.md): el celular va en E.164 sin «+» (`50760261919`); también se
aceptan `6026-1919`, `+507 6026 1919`, `00507…` y un jid. **Grupos, estados y canales se rechazan siempre.**
Se manda primero el texto y después los medios (cada imagen con su pie). Las imágenes y documentos los
**descarga el puente** (solo `https`, solo de los dominios permitidos, direcciones públicas, redirecciones
vigiladas, tipo y tamaño comprobados con el contenido real) y se envían ya descargados.

## B. Copias y restauración de la sesión

La sesión (`creds` y llaves de Signal) vive en el SQLite del Durable Object, **cifrada con `WA_SESION_CLAVE`**
(AES-GCM). Copias:

1. **Dentro del Durable Object**, siempre: una al vincular y luego **diaria**, 7 conservadas.
2. **R2, opcional y apagada** (`COPIA_R2` = «on» + bucket `COPIAS` enlazado en `wrangler.jsonc`). El código
   **no borra** objetos de R2: la retención se pone con una regla de ciclo de vida del bucket.
3. **A mano:** `curl -H "Authorization: Bearer $WA_TOKEN" "$PUENTE/api/copias/exportar" > sesion.json`
   (cifrada). **Guarda la copia y `WA_SESION_CLAVE` en lugares distintos**: la una sin la otra no sirve.

Restaurar (cuando la sesión se dañó pero WhatsApp no la desvinculó):

```
curl -s -H "Authorization: Bearer $WA_TOKEN" "$PUENTE/api/copias"                       # ver las copias
curl -s -X POST -H "Authorization: Bearer $WA_TOKEN" "$PUENTE/api/restaurar" \
     -d '{"copia":"2026-10-09T03-17-00Z"}'                                               # sin «copia»: la más reciente
# o desde un archivo exportado:  -d '{"archivo": <contenido de sesion.json>}'
# o desde R2:                    -d '{"origen":"r2","copia":"2026-10-09T03-17-00Z"}'
```

El puente apaga el contenedor, guarda lo que había como una copia más, comprueba que la copia se descifra con
la clave actual (si no, **no toca nada** y responde 422), la restaura de forma atómica y levanta el
contenedor con una **época nueva**. Si WhatsApp ya desvinculó el dispositivo desde el teléfono, ninguna copia
sirve: hay que escanear un QR nuevo. Si se pierde `WA_SESION_CLAVE`, las copias son inservibles.

## C. Rotar secretos

- **`WA_TOKEN`:** cámbialo en **los dos** Workers (puente y `juan`). El puente nota el cambio y reinicia solo
  el contenedor para que tome el token derivado nuevo (la sesión no se pierde). Habrá unos segundos de 401
  entre un cambio y el otro.
- **`WA_SESION_CLAVE`** (casi nunca): (1) pon la clave vieja en `WA_SESION_CLAVE_ANTERIOR` y la nueva en
  `WA_SESION_CLAVE`; (2) `POST /api/recifrar`; (3) `POST /api/copias` (las copias anteriores siguen cifradas
  con la clave vieja); (4) cuando ya no necesites las copias viejas, borra `WA_SESION_CLAVE_ANTERIOR`.

## D. Un solo escritor

Dos programas escribiendo la misma sesión de Signal la corrompen. Hay cuatro candados: `max_instances = 1`;
un único Durable Object (`idFromName("unico")`); una **cola** en el contenedor que manda de una petición a la
vez (así tampoco se entrelazan las burbujas de dos clientes); y una **época** que sube con cada arranque del
contenedor y que viaja en cada escritura: un contenedor «zombi» de una época anterior recibe 409 y no escribe,
y **al recibir ese 409 suelta su conexión y termina** (antes seguía vivo, con un segundo socket sobre el mismo
número).

## E. Despliegue (workflow manual)

`.github/workflows/desplegar-puente.yml` (Actions → *Desplegar puente de WhatsApp*), **solo a mano**:
`entorno` (staging / production) y `accion` (**dry-run** por defecto / desplegar). El ensayo corre tipos,
pruebas, la configuración de Wrangler de los dos entornos y construye la imagen, sin tocar Cloudflare. Para
desplegar usa **solo** `CLOUDFLARE_API_TOKEN` y `CLOUDFLARE_ACCOUNT_ID` (con permiso *Cloudflare Images: Edit*
para subir la imagen); no lee ni sube secretos del puente, y el primer despliegue sale bien sin ellos.
Comprueba antes que exista el Worker `dcasa-juan` (producción) o `dcasa-juan-staging` (staging), porque el
puente lo enlaza por service binding y Cloudflare no despliega un enlace a un Worker que no existe.
**Orden:** `juan` primero, puente después, secretos en el panel al final. Wrangler va **fijado** por el
`package-lock.json` (una versión nueva rompió el despliegue del CRM de origen sin que nadie tocara nada).
**Staging** (`dcasa-puente-wa-staging`) tiene su propia sesión y su propio contenedor: vincúlale siempre un
número de **pruebas**, nunca el del negocio, y nunca el mismo número en los dos entornos (se expulsarían).

## F. Tropiezos que ya pagó el CRM de Baby Caleb, y dónde quedaron cubiertos

| Tropiezo | Cómo queda cubierto aquí |
|---|---|
| El contenedor vive mientras vive su Durable Object (una noche muda) | El DO extiende `Container`, vigila por `schedule()` cada 30 s sin retroceso y renueva la actividad; **un cron cada minuto** revive la cadena si se cortó. Un solo dueño programa. |
| Un fallo al reconectar cortaba la cadena para siempre | `programarReconexion` encadena siempre el siguiente intento; el vigilante interno rescata sockets «zombi». |
| Dos sockets sobre el mismo número se expulsan | `cerrarAnterior()` + generaciones, `max_instances = 1`, época. |
| Vinculaba y se caía a los segundos (812 llaves en <30 s) | Almacén **por lotes**: una petición lleva todo el lote; probado con 812 llaves. `instalacionCompleta` (`sinSubir == siguiente`) es la señal que de verdad dice «terminó de instalarse». |
| 401 «mudo» por un token con caracteres fuera de ASCII | `WA_TOKEN` se exige ASCII (se reporta en `/api/estado`); el token del contenedor es hexadecimal. |
| Error 1042 al llamar Worker a Worker por URL pública | Todo por **service binding** (`JUAN`). |
| El bot contestaba encima de la dueña | Cada envío anota su id **antes** de enviar; un mensaje propio no anotado = persona → `propio:true`. Los ids se recuerdan 2 h en el DO (sobreviven a reinicios). |
| Conversaciones fantasma por estados/grupos | `esChatDeUnaPersona` al entrar y al salir. |
| Notas de voz y fotos llegaban vacías | Se descargan en el momento y viajan en base64; si no se puede, se dice (`medio_omitido`). |
| `unhandledRejection` mataba Node 22 | Capturado en `servidor.mjs`. |
| QR vencido → «revisa tu conexión» | Cada QR se sirve solo mientras WhatsApp lo deja vivo (60 s el primero, 20 s los demás), se olvida al cerrarse su conexión y nunca se sirve con la sesión conectada. |
| Vincular costaba ~10 intentos (carrera del cierre 515) | Las credenciales se guardan en fila y se esperan antes de reconectar; la vigilancia no toca nada mientras se vincula. |
| Mensajes que llegaban durante una reconexión se perdían | Lo que Baileys entrega como `append` (lo que WhatsApp guardó mientras no había conexión) se entrega igual que lo en vivo. |
| `npx wrangler@4` rompió el despliegue | Wrangler fijado en el lock; el workflow usa `npm ci`. |
| Una prueba que pasa no dice que el sistema funcione | Prueba de punta a punta (`test/integracion.test.ts`) y el estado muestra `instalacionCompleta`. |

Pendiente de medir en producción real: el costo de 24 horas del Durable Object con su alarma, y todo lo que
solo se ve con WhatsApp de verdad (la primera vinculación y el primer día de uso).
