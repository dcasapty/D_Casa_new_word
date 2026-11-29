# Estado final: ubicación exacta de entrega en D'CASA

Cerrado el **2026-11-29**. La ubicación está **en producción** (`56e4a0b1a0b0`, PR #139, Desplegar #81 y reinicio #82; Juan desplegado el mismo día).
Desarrollo de D'CASA cerrado: sin más despliegues previstos. El repositorio es **privado**; Dependabot está apagado (`.github/dependabot.yml` quitado).

## Hecho
- Módulo `dcasa_ubicacion` y cambios asociados traídos de Baby Caleb y adaptados a D'CASA (chofer, tuteo, marca, «Ruta sin corredores», retiro en
  tienda, privacidad, Guía, borde, Juan). Auditoría de claridad del formulario (instrucción única, resumen de la dirección, errores legibles, punto lejano).
- Revisión adversarial independiente: 3 cierres (enlaces «Cómo llegar», envío con un pago abierto, QR que no tumba una venta).
- Claves de Google creadas por la gerencia y guardadas como secretos en `dcasa-staging` y `dcasa`; **el contenedor las lee solo tras reiniciar**
  (Desplegar #82). El mapa de Google carga en producción (comprobado en un navegador a 390 px).
- Documentos: `docs/UBICACION.md`, `docs/REPLICAR.md` (§3, §6.15, §9, §12), bitácora de `LEEME_PRIMERO.md`, `PRIORIDADES.md`, `CONTEXTO_AGENTICO.md`,
  Brian, Juan, índice; capturas antes/después en `docs/capturas/ubicacion/`.

## Probado (resultado real)
- `scripts/test.sh` con todos los módulos y las etiquetas de la guía: 3.410 pruebas, 2 fallos de `website_dcasa` que fallan igual en `main`
  (portada a 390 px y texto de ayuda del buscador a 360 px). CI/CD #400 sobre `56e4a0b`: 7.513 pruebas de Odoo, 0 fallos; staging sano.
- `ruff check addons` limpio; borde 321, Juan 2.091, puente 678 pruebas, tipos limpios.
- Producción: `/dcasa/salud` con la versión nueva y `base_al_dia: true`; el pago trae el bloque nuevo y el mapa; `/u/…` inválido da 404 sin caché.
- Compra de ensayo local a 390 y 1280 px; en producción, «Entrega a domicilio» se elige sola al marcar la casa. En esa prueba el envío salió
  «por cotizar»; más tarde el 2026-11-29 la tarifa figura **aprobada por Gerencia** en el sistema (no se repitió la compra con la tarifa aprobada).

## No probado / pendiente (anotado en `PRIORIDADES.md`)
- **Km sin corredores:** la tabla de envíos se midió en carro, por corredores; los choferes no los usan. Volver a medir (archivo `envios-dcasa.html` de
  Gerencia y clave temporal de Routes API). La tarifa aprobada usa esos km: al medir de nuevo, los precios pueden cambiar.
- **Google en cuenta de pago y límite diario:** la cuenta está en prueba gratis (si termina así, el mapa deja de funcionar) y Google no deja poner el límite diario de cuota (propuesto: 300 por API).
- **`puente-wa`:** su cambio de ubicación compartida **no se desplegó** porque el canal de WhatsApp por QR no está configurado en producción (faltan
  `PUENTE` y `WA_TOKEN`); desplegarlo cuando se configure.
- **Pruebas en vivo con personas y celulares reales** de WhatsApp oficial, Instagram, Messenger y Telegram; y con 3 o 4 personas que nunca compraron
  en línea (claridad del formulario).
- El conocimiento de Juan (sus respuestas sobre entregas) no se reescribió.
- Las dos pruebas visuales rojas de `website_dcasa` (ya estaban en `main`).

## Seguridad
- 2026-11-28 21:06 UTC: el sistema anti-abuso de GitHub suspendió la cuenta y le puso contraseña aleatoria (a la misma hora de un PR unido desde la
  nube); soporte (#5073229) la reactivó. El registro de actividad **no muestra accesos ajenos** (la exportación no trae IP). Contraseña nueva, verificación
  en dos pasos, Claude reconectado; Cloudflare y Resend pierden la autorización de GitHub y hay que volver a darla si se usan con «Iniciar sesión con GitHub».
- Con el repositorio privado y el plan gratis, GitHub ignora los secretos de los *environments*: **un despliegue de arreglo a producción pide plan de pago
  o volver público el repositorio un momento** (confirmar en la cuenta). Producción sigue funcionando.

## Ramas y respaldos (no se borró nada)
- **Estable 5:** etiqueta `estable-5` en `56e4a0b` (la puso la sesión orquestadora) y anotada en `.github/versiones_estables.json`, en el botón
  «Volver a una versión estable» y en `docs/VERSIONES_ESTABLES.md`. **No se ensayó en staging**, y con el repositorio privado en plan gratis el botón
  no puede usar los secretos del entorno.
- Quedarán solo `main`, las ramas `estable-*` y la `estable-2026-11-29` (copia de `main` al cerrar). Sobran: `claude/ubicacion-dcasa-probada` (la creé
  por error; GitHub no me dejó borrarla), `claude/ubicacion-dcasa`, `claude/great-pascal-aps0z5` y las demás `claude/…`. **No borré ninguna:** las borra la
  gerencia en GitHub › Branches cuando confirme la lista.
- Respaldos de la base: sin tocar.

## Siguiente paso
Nada del lado del código. Si la gerencia retoma: tarifa y km sin corredores, cuenta de Google de pago, y probar los canales en vivo.
