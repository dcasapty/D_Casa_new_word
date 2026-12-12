# Relevo: «Previsualiza tu cuarto» listo para que lo despliegue otra sesión

> **Archivado el 2026-12-11.** Relevo del 2026-12-10 para que otra sesión desplegara «Previsualiza tu cuarto». Ya está en producción (con el arreglo del formulario de Muse del mismo día). Lo vigente: [PREVISUALIZAR_CUARTO.md](../PREVISUALIZAR_CUARTO.md). Se conserva tal cual, como registro; no se edita.

Escrito el 2026-12-10. La herramienta está **terminada, auditada cinco veces y con el diseño aprobado por la dueña**. La
dueña pidió dejarla subida y que **la sesión que junta los trabajos y los lleva a producción** haga la fusión y el
despliegue (hay otras sesiones trabajando otras secciones al mismo tiempo). Esta sesión NO fusionó, NO abrió PR y NO
desplegó nada.

## Pégale esto a la sesión que despliega

> Vas a llevar a producción **«Previsualiza tu cuarto»** (módulo `dcasa_cuarto`) de D'CASA Panamá. Está en la rama
> `claude/merge-rama-to-main-ty3koz` del repo `dcasapty/D_Casa_new_word`. Lee en este orden: `CLAUDE.md`,
> `docs/RELEVO_PREVISUALIZAR_CUARTO.md` (este archivo), `docs/PREVISUALIZAR_CUARTO.md` («Lista para lanzar» y las
> secciones de auditorías), `docs/DESPLIEGUE.md` y `docs/CONTEXTO_AGENTICO.md`. La dueña **aprobó el diseño**; eso
> no es el «sí» a desplegar: el despliegue sigue la receta de siempre (CI a staging, capturas, su «sí», PR, Desplegar).
> El módulo debe llegar a producción **apagado**. No toques el límite de velocidad de Cloudflare: la dueña dijo que no
> por ahora.

## Qué está aprobado y qué no

| Cosa | Estado |
|---|---|
| Construir la herramienta sin lanzarla | Aprobado («no tirarlo a producción hasta que lo testeemos bien») |
| Nombre «Previsualiza tu cuarto» | Aprobado (descartó «Míralo en tu cuarto») |
| WhatsApp como único botón lleno en el resultado | Aprobado |
| **Diseño en computadora, tablet y celular, con el resultado a dos columnas desde 768 px** | **Aprobado el 2026-12-10: «Sí, lo apruebo»** |
| Desplegar a producción (aunque sea apagado) | **Falta su «sí»**, con la receta de `docs/DESPLIEGUE.md` |
| Texto de privacidad (propuesta en `docs/PREVISUALIZAR_CUARTO.md`) | **NO publicado**: falta ella y el abogado |
| Encender en «Solo administradores» y luego «Público» | Falta: después de la prueba con fotos reales |
| Regla de límite de velocidad (Rate Limiting) en Cloudflare para `/previsualiza-tu-cuarto/generar` | La dueña dijo **no por ahora**. No se toca |

## Qué hay que desplegar (tres piezas)

1. **Odoo**: el módulo nuevo `addons/dcasa_cuarto` (instalar; nace apagado) y cambios chicos en otros módulos:
   - `dcasa_meta_eventos`: `/previsualiza-tu-cuarto` en la lista de páginas sin píxel de Meta.
   - `website_dcasa` (solo una prueba: cuenta los menús visibles) y `dcasa_buscar_foto` (solo una prueba: compila
     los estilos de verdad).
2. **Juan** (`juan/`): el endpoint nuevo `/odoo/cuarto` (`juan/src/odoo-panel-cuarto.ts`), que llama a Muse Image de
   Meta con instrucciones fijas y revisa el cuarto con Workers AI.
3. **Borde** (`edge/`): freno de ráfagas y nada en caché para estas rutas (`edge/src/bots.ts`) y la clave de cada vista
   tapada en los registros (`edge/src/routing.ts`).

Lo que pone la dueña en el panel de Cloudflare (nunca se le piden ni se ven): `META_AI_API_KEY` en el Worker de Juan
(con Muse Image habilitado), las claves de Turnstile del sitio, y la regla de 1 día del bucket R2 para el prefijo
`visualizador/`. Detalle y orden en `docs/PREVISUALIZAR_CUARTO.md` › «Lista para lanzar».

## Ojo al fusionar

- La rama `claude/merge-rama-to-main-ty3koz` lleva **también trabajos de otras secciones** (no solo este módulo) y
  `main` avanzó desde que se abrió (al 2026-12-10 iba 3 commits por delante, PR #154 «Reyes»). Hay que traer `main`
  y resolver antes de fusionar.
- Commits de esta herramienta (del más nuevo al más viejo): `26fd34c` aprobación en docs · `73221ca` dos columnas ·
  `3aa68de` auditorías 4 y 5 y estilos del sitio · `882159b` auditoría de diseño 5 · `ef4496a` prueba de menús de
  `website_dcasa` · `cbce37e` carga, red y auditoría final · `584952b` auditoría de diseño en el celular · `f1f8932`
  primera auditoría · `6cb9e16` endpoint de Juan · `abda013` borde y La Guía · `c631831` módulo nuevo (y los de docs
  y pruebas entre medio).
- **Antes de desplegar, compilar los estilos del sitio.** Un `min(…calc…)` en el SCSS dejó una vez TODO el sitio con
  «Error de estilo». Ya está arreglado y la prueba `test_los_estilos_del_sitio_compilan` lo atrapa; si al fusionar
  entra SCSS de otras ramas, esa prueba lo dice.

## Cómo quedó probado (2026-12-10, todo en verde)

- `scripts/test.sh dcasa_cuarto`: **101 pruebas, 0 fallas** (con `dcasa_meta_eventos`: 200). Incluye pruebas en un
  navegador de verdad a 1366, 810 y 390 px de ancho, y pruebas con cursores reales de la base.
- `cd juan && npm test`: 2547 pasan (40 omitidas, como siempre); `npm run typecheck` sin errores.
- `cd edge && npm test`: 325 pasan; `npm run typecheck` sin errores.
- `ruff check addons` sin errores en los módulos tocados.
- Cada arreglo de las auditorías tiene una prueba que **falló con el código anterior** (comprobado en una copia aparte).
- Regresión de los módulos vecinos (2343 pruebas): una prueba de menús de `website_dcasa` arreglada; las otras fallas de
  esa corrida parcial eran de módulos no instalados en ella.

**No se pudo probar desde aquí:** Safari en un iPhone de verdad (solo Chromium emulando) y **la IA real** (falta la llave
de Meta). Eso se ve en la prueba con fotos reales (paso 3 de la «Lista para lanzar»).

## Qué se hizo, auditorías y problemas (resumen; el detalle está en `docs/PREVISUALIZAR_CUARTO.md`)

| Ronda | Lo más grave que encontró | Cómo se resolvió |
|---|---|---|
| 1. Auditoría independiente (2026-12-09) | Respuestas de Muse de más de 256 KB se perdían y el gasto no se anotaba; Turnstile nunca se enviaba; una imagen chica podía abrirse como 1 GB en memoria; sin R2 las fotos caían a la base | Límite de respuesta mayor, token enviado, tamaño revisado antes de abrir, sin R2 no se guarda nada |
| 2. Diseño en el celular (2026-12-09) | Lista de camas de ~9 pantallas, errores tapados por el botón flotante, el «antes» primero | 8 camas y «Ver más», sin botón flotante, el «después» primero |
| Prueba de carga (2026-12-10) | **En un servidor de verdad todas las vistas fallaban** por una llave foránea entre transacciones que las pruebas de Odoo escondían | La foto se guarda en un cursor propio con la vista ya confirmada; prueba con cursores reales |
| 3. Auditoría final (2026-12-10) | La foto original visible para quien recibía el enlace; `/reintentar` podía cobrar dos veces | El «antes» solo para quien lo subió; el segundo intento se toma en la base de una vez |
| 4. Seguridad y dinero (2026-12-10) | Unas vistas en curso podían **apagar la herramienta todo el mes**; se llamaba a la IA aunque el cliente ya no esperaba; fotos fallidas guardadas 24 h; píxel de Meta posible en estas páginas | Apagado solo con gasto real; no se llama pasados 30 s; borrado inmediato; sin píxel; y 10 arreglos más |
| 5. Diseño (2026-12-10) | Sin precio en el resultado; foco invisible con teclado | Precio con «+ ITBMS», foco visible, avisos más claros |
| Capturas para aprobar (2026-12-10) | **El SCSS de la ronda 5 rompía los estilos de todo el sitio** (libsass no entiende `min()` con `calc()`) | `unquote(...)` y prueba que compila los estilos de verdad (`preprocess_css`: `css()` reusa la copia guardada y no lo ve) |
| Pedido de la dueña | En computadora y tablet la imagen quedaba angosta y WhatsApp fuera de la pantalla | Dos columnas desde 768 px; aprobado |

Trampas nuevas que quedaron en `docs/CONTEXTO_AGENTICO.md`: `registry_enter_test_mode()` esconde fallas entre
transacciones; libsass y `min()`/`calc()`; `css()` de un paquete reusa la copia guardada; Odoo no corre pruebas
heredadas sin `allow_inherited_tests_method = True`; PostgreSQL local se detuvo dos veces a mitad de la sesión
(`service postgresql start` y repetir).

## Cuando la sesión que despliega termine

Agregar una línea abajo, en «Avance», con qué se desplegó, en qué versión y con qué resultado; y poner al día
`docs/PRIORIDADES.md` y la bitácora de `docs/LEEME_PRIMERO.md`.

## Avance

- 2026-12-10: terminado, auditado y con el diseño aprobado; subido a `claude/merge-rama-to-main-ty3koz`. Sin fusionar
  y sin desplegar, a pedido de la dueña.
