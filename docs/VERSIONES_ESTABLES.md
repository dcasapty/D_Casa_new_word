# Versiones estables (a dónde volver si algo se rompe)

Pedido de la dueña (2026-10-16): guardar una versión que funciona bien para poder volver a ella si un cambio
posterior rompe algo o si no hay tiempo de arreglarlo. Cada vez que una versión queda en producción y la dueña
confirma que se ve bien, se agrega aquí.

> **En producción hoy no corre ninguna estable guardada**, sino una versión más nueva: ver «Las últimas versiones en
> producción», abajo.
>
> **La última estable guardada es la 6 (2026-12-15)** (`0e734716a5d2`, PR #161). Como la 5,
> **no se ensayó** con el botón de volver; pasó CI 49440983636 y staging antes de producción. Si la 6 diera problemas, la
> anterior es la 5, pero desde la 5 entraron muchos módulos y migraciones (rondas del 8 al 15 dic): volver a ella pide
> `DCASA_PERMITIR_BAJAR` y se pierde lo nuevo. Mejor arreglar hacia adelante.
>
> **La Estable 5 (2026-11-29)** fue la anterior. **No se ensayó en staging con el
> botón de volver** (sí pasó CI/CD #400 y staging antes de producción), y con el repositorio **privado en plan gratis** el
> botón no puede usar los secretos del entorno: para volver hoy hace falta plan de pago o hacer el repositorio público un
> momento (ver `docs/REPLICAR.md` §3). La Estable 4 (2026-11-11) es la anterior y sí se ensayó. La 3 (2026-11-05) ya quedó atrás: no trae `dcasa_envios` (la calculadora de
> envíos y el enlace para choferes) ni `dcasa_camila` (el mail marketing), que entraron después, y la base ya la
> actualizaron versiones más nuevas. La 1 y la 2 son del 2026-10-16 y quedaron muy atrás; no es seguro volver a ellas:
>
> - **No traen el dominio propio.** *Desplegar* usa el `edge/wrangler.jsonc` del commit que despliega (lección de
>   Desplegar 30 en [CONTEXTO_AGENTICO.md](CONTEXTO_AGENTICO.md) › Despliegue), y el de esas versiones no tiene las
>   `routes` de `dcasapty.com` (entraron el 2026-10-26): el sitio podría quedar sin su dominio.
> - **Les faltan 8 módulos** que el contenedor instala hoy (de 20 a 28): `dcasa_abonos`, `dcasa_correo`,
>   `dcasa_existencias`, `dcasa_marketing`, `dcasa_meta_catalogo`, `dcasa_meta_eventos`, `dcasa_mi_cuenta` y
>   `dcasa_sofia`.
> - **La base ya la actualizaron versiones más nuevas:** volver pide `DCASA_PERMITIR_BAJAR` y se pierden los datos de
>   todo lo que esas versiones no conocen.
>
> Se quedan en la tabla y en el botón solo como historia.

## Las últimas versiones en producción

Pasaron el CI completo, staging y 600 segundos de vigilancia. **No son «estables» todavía:** falta que el dueño diga que se ven bien
y agregarlas al botón (pasos al final). Si algo falla, volver a la anterior de esta tabla pierde mucho menos que volver a la 6, con
*Desplegar* a mano. Volver baja la base y pide `DCASA_PERMITIR_BAJAR`; ninguna se ensayó.

| Subió | Qué trae | Pruebas | `app_version` | `imagen_digest` |
|---|---|---|---|---|
| **2026-12-24, 00:18 UTC** (23 dic por la noche en Panamá; Desplegar 51469142922, PR #186) | Arreglo de las facturas de proveedor, «Entregas pendientes» sin montarse, pago semanal a los choferes (apagado para el chofer) | CI 51368881317: 12,878, 0 fallas | `d915c4d59d606e9844751ea314e3e272839e2bce` | `sha256:109b173acd2047ae1c49595cf01a4607402a6ba275c81514856aa94b98f77973` |
| **2026-12-23, 12:01 UTC** (Desplegar 51324356688, PR #185) | Choferes por pestañas y disponibilidad, «Mis pedidos» con filtros, «Pagos por validar» en columnas. **Falla conocida:** guardar por segunda vez una factura de proveedor da error (arreglada en la de arriba) | CI 51300177193: 12,851, 0 fallas | `caf9940a924bc4e85a1ea770175c27fdf9b94e19` | `sha256:073a7f031a5db2017400b752350560f25efde4fadd3a12efca77676d7d2b8dc0` |
| **2026-12-22, 23:41 UTC** (Desplegar 51197347788, PR #184; Juan 51200316707) | Enlaces de pago que vencen y no cobran lo agotado, el cliente completa sus datos (apagado), WhatsApp interno (apagado) | CI 51170183242: 12,778, 0 fallas | `ec1c970d0d4d17fce647a1304cd54dd123cd6b54` | `sha256:c444b5269f4be4bcb164b135e5a87a88eefdec4f2e633b100115c5df76d1790f` |

## Las versiones guardadas

| Versión | Desde | Qué trae | Código | `app_version` | `imagen_digest` |
|---|---|---|---|---|---|
| **Estable 6** | 2026-12-15, 04:05 UTC (Desplegar 49460281793); Juan 49461452825 | Todo hasta la entrega de la noche: flete web de $5 con casilla y Darién fuera, coordinar por WhatsApp y comprobante, PDF corto, Mi cuenta «Pagada», botón «Plantilla» y tope diario, Zona de Avalon, Juan sin afirmar stock ni negar sin buscar, ritmo del QR (apagado). En producción y sana (`base_al_dia: true`, humo ok). **No ensayada** con el botón de volver; pasó CI 49440983636 (todo verde) y staging. | `main` en `23641e0a` (PR #161); sin rama ni etiqueta propia (la sesión no puede crearlas) | `0e734716a5d2a06dc53abab02d028a467664d878` | `sha256:158ea8f71604c491f1bf8c16eff2fcf6d49aff1430d27185e27d6ec9f552e039` |
| **Estable 5** | 2026-11-29, 12:46 UTC (Desplegar 81; reinicio Desplegar 82); Juan desplegado el mismo día | Todo hasta la ubicación exacta de entrega (mapa con punto, QR para el chofer, avisos «pedir ubicación» y «Sale hoy») y el cierre del desarrollo. En producción y sana (`base_al_dia: true`). **No ensayada:** el botón de volver nunca la desplegó en staging; el código sí pasó CI/CD #400 (7.513 pruebas de Odoo, 0 fallos) y staging antes de producción. | etiqueta `estable-5` en `56e4a0b` (PR #139, squash `1ac632f1`) | `56e4a0b1a0b0082b74336a4bd7aa438309976235` | `sha256:979a1599b5f177f0f47b8c7838e1b2dcea024bc016a655b287f4acb33a5a441b` |
| **Estable 4** | 2026-11-09, 23:26 UTC (Desplegar 63); Juan hasta Desplegar Juan 20 (2026-11-11, 02:21 UTC) | Todo hasta el enlace para choferes, «Colchones» → WhatsApp y Dependabot (PR #100). Juan: WhatsApp oficial con el 131070 resuelto (pide el control del chat y anota el `fbtrace_id`), Messenger e Instagram con fotos. Sana y confirmada en producción: la dueña la probó el 2026-11-11 (WhatsApp, Messenger, Instagram con foto y el enlace de choferes encendido). **Ensayada:** el 2026-11-11 el botón la desplegó en staging (run 42951600639, desde la rama de trabajo; terminó bien en unos 24 minutos, con la espera de salud de 600 s). | `main` en `c378382` (PR #107); Odoo y el borde no cambian desde `3e2ccfc` (PR #100) | `3e2ccfc3e9d14161d12003d52267466edfd8b028` | `sha256:acda72c1f49c6cafc83c79ec2cba0a2e0c1930f123d733a8f3c8e147d7f157ab` |
| **Estable 3** | 2026-11-05, 21:45 UTC (Desplegar 47) | Todo hasta Sofía con «Guarda sus datos» y «Guardar y responderle»: el dominio `dcasapty.com` con sus rutas, Juan por WhatsApp oficial y los módulos de Meta, correo y marketing. Sana y confirmada en producción. **Ensayada:** el 2026-11-06 el botón la desplegó en staging (run 42149850218, terminó bien en unos 12 minutos), el primer ensayo de volver que se hace. | `main` en `700c34a` (PR #76) | `e97958e018477297f0aca13a49650c4a885f6248` | `sha256:aa3c4c06cb2b6247af7ca127893e76ca9200f4193316bce7b341e8f30e7262bd` |
| **Estable 2** | 2026-10-16, 15:11 UTC (Desplegar 11) | Todo lo de la Estable 1 más: Etapa 3 (cliente una sola vez al cotizar), prueba de humo del arranque y «nunca hacia atrás», Conversaciones #25, el botón para volver, y el Inicio con cotizaciones y entregas arriba y cifras que cuadran con Contabilidad. La dueña confirmó que se ve bien. | rama `estable-2026-10-16-2` (y PR #47) | `9be426a46e15ac124f991648289b41643cf2bfee` | `sha256:876ca5f5c7f14a6fea91d4b0fb0e4f88be485aba5b167cc3566289fb1ac4f078` |
| **Estable 1** | 2026-10-16, 07:27 UTC (Desplegar 9) | Etapas 1 y 2 (Inicio con ganancia, tope de descuento, fusión segura, existencias solo por Gerencia, Estadísticas, íconos de color) y el arreglo del arranque (incidente 1). La dueña confirmó Inicio y conversaciones. | rama `estable-2026-10-16` (y PR #45) | `3570c3a12e5563621be5ef835837a223904b06c5` | `sha256:4e9b915580dd3d346c2d8ec7f3b2b02809c13172e02fd6e9c392b34c239bc2e3` |

Qué se guarda de cada una:

- **El código:** una rama con su nombre (`estable-AAAA-MM-DD`) que no se toca, hecha desde `main` con el PR ya unido
  (mismo código; desde las sesiones de Claude no se pueden crear etiquetas de git). La Estable 3 y la 4 no tienen rama
  propia: su código es un commit de `main` (`700c34a` y `c378382`), que ya no cambia (`main` solo avanza). El commit exacto con que se
  construyó la imagen es el `app_version` y queda guardado en su PR.
- **La imagen ya construida y probada:** en el registro de Cloudflare, con la etiqueta `dcasa-odoo:<app_version>`.
  No se reconstruye nada para volver. Ningún flujo de este repositorio la borra; cuánto la guarda Cloudflare por su
  cuenta **no está confirmado**.
- **Los datos:** no se guardan «con la versión». Los cuidan los respaldos: cualquier minuto de los **últimos 7 días**
  (pgBackRest), una copia por día de los **últimos 30 días** y la copia anual de cierre (`docs/OPERACION.md`).

## Cómo volver a una versión estable

**Con el botón** (sin copiar nada): Actions → **Volver a una versión estable** → *Run workflow*, en `main`:

- `entorno`: `production` (o `staging` para ensayar primero);
- `version`: la de la tabla (la más nueva arriba: `estable-6`);
- `respaldo_previo`: marcado (desmarcarlo solo si el sitio está caído y el respaldo no puede hacerse).

Llama al mismo flujo *Desplegar*: el último paso espera a que responda esa versión con la base al día y la vigila 600 s
antes de confirmar (`.github/scripts/esperar_salud.sh`), así que cuenta unos 15 minutos, como un despliegue normal. Los
datos de cada versión viven en `.github/versiones_estables.json` (una prueba de CI revisa que estén bien escritos).

**A mano** (si el botón todavía no está en `main`): Actions → **Desplegar** → *Run workflow*, en `main`, con el mismo
`entorno` y `respaldo_previo` y el `app_version` y el `imagen_digest` de la tabla.

**Si un día Cloudflare ya no tuviera la imagen:** lanzar **CI/CD** sobre la rama `estable-AAAA-MM-DD` con
`desplegar_en = staging` (reconstruye y prueba la misma versión) y después desplegar a producción ese commit con el
digest de su resumen, como siempre.

**Qué pasa con los datos.** Hay dos maneras, y se elige según el problema:

1. **Volver solo el programa (lo normal):** las ventas, facturas, clientes y todo lo que se hizo después **se quedan**.
   Lo que solo existía en las versiones nuevas (campos o pantallas que la estable no tiene) deja de verse y sus datos
   se pierden. Si la versión estable es **anterior** al candado «nunca hacia atrás» (la Estable 1 lo es), la base se
   ajusta sola al arrancar. La Estable 2 ya trae el candado: volver a ella desde una versión más nueva pide
   `DCASA_PERMITIR_BAJAR`. Si es **posterior**, el arranque se niega a bajar la base y hay que pegar en el panel de
   Cloudflare del Worker `DCASA_PERMITIR_BAJAR=<su app_version>` antes de desplegar (y quitarla después).
2. **Volver todo a un momento (programa y datos):** solo si un cambio **dañó datos**. Se pierde todo lo hecho después
   de ese momento: decisión de la dueña. Es una sola operación: `DCASA_RESTAURAR_HASTA` con la hora y, en el mismo
   arranque, el despliegue de la versión estable (`docs/OPERACION.md`, «Volver atrás un despliegue»).

**Antes de necesitarlo:** ensayarlo en staging (desplegar ahí la versión estable y abrir Inicio, Conversaciones y una
cotización). Mientras no se haya ensayado, volver puede dar sorpresas (p. ej. un módulo que la versión nueva instaló y
la vieja no conoce). La Estable 3 y la 4 ya se ensayaron (ver la tabla); la 5, la 1 y la 2, nunca.

**Juan va aparte.** El botón vuelve Odoo y el borde (`dcasa`); el Worker de Juan (`dcasa-juan`) se despliega con
*Desplegar Juan* desde la rama o el commit que se quiera. La versión de Juan de cada estable está en su fila («Juan
hasta Desplegar Juan N»); para volver Juan, lanzar *Desplegar Juan* (`production`, `dry_run` sin marcar) sobre ese
commit de `main`.

## Cómo se agrega una versión estable

Cuando un despliegue a producción queda «Confirmado» y la dueña dice que se ve bien:

1. Crear la rama `estable-AAAA-MM-DD` desde `main` (ya con el PR unido), o anotar el commit de `main` si no se puede
   crear la rama desde la sesión.
2. Agregar la versión a `.github/versiones_estables.json` (con el `app_version` y el `imagen_digest` del resumen del
   despliegue) y su nombre a las opciones de `version` en `.github/workflows/volver-a-estable.yml`.
3. Agregar la fila a la tabla de arriba y anotarlo en la bitácora (`docs/LEEME_PRIMERO.md`).
4. Ensayarla en staging con el botón (`entorno: staging`) y anotar el resultado en su fila.
