# Zona de Ataque (diseño — **espera el «sí» de la dueña; no hay código todavía**)

Pedido de la dueña, 2026-12-06. Este documento es el **diseño** (modelos, rol, regla de oro en Sofía, traspasos,
pantalla y herramientas). Cuando ella diga «sí» se programa por partes, en una rama, con el PR en borrador, y este
archivo pasa a ser la guía de la función (se quita este encabezado y se agrega lo que se decida).

## Qué es

La mesa de trabajo de **seguimiento y cierre de ventas** por el WhatsApp de seguimiento (el número del QR,
`puente-wa/`), con llamadas y tareas, hasta la venta confirmada. La trabajan:

* **una persona** con el rol «Zona de Ataque» (en la pantalla CRM › Zona de Ataque), y
* **agentes de IA externos** (Hark, Claude u otros clientes MCP) por `POST /brian/mcp` con la **clave de API de un
  usuario de Odoo**. El agente actúa **como ese usuario**: sus permisos, su nombre como autor, todo en la bitácora de
  acciones de Brian. La persona del rol puede tomarle cualquier conversación al agente cuando quiera.

El problema: el WhatsApp oficial solo deja texto libre 24 horas después del último mensaje del cliente; pasado eso se
pierde el lead, y hoy las vendedoras dan poco seguimiento.

## La regla de oro (dónde entra y dónde no)

1. **Nunca escribe en una conversación del WhatsApp oficial** (ni Messenger, Instagram o Telegram). Ese canal es de Juan y
   de las vendedoras. Las herramientas de escritura lo rechazan y dicen por qué. Si el cliente vuelve a escribir por el
   oficial (se abre otra vez la ventana), esa conversación es de Juan o de la vendedora: la Zona de Ataque la ve como
   dato (el caso queda «volvió por el oficial») y **no escribe** hasta que la ventana se cierre otra vez.
2. **Nunca se mete con un cliente que Sofía no le pasó.** Solo trabaja su cola; toda herramienta comprueba que el
   cliente tenga un caso abierto en la cola.
3. **Paso automático** (lo decide Sofía en cada revisión y queda en su historial): venía por el **WhatsApp oficial**, ya
   pasaron las **24 horas de verdad** y cumple una de: cotización abierta, es caliente, tiene un apartado, o nadie del
   equipo le dio seguimiento. Pasa **aunque tenga vendedora**. Solo mueve de cola: **no se manda ningún mensaje** por
   eso; el primer mensaje sale después, por los mismos frenos del QR.
4. **Compartido** (antes del paso): la vendedora y la Zona pueden tener al mismo cliente; solo uno lo atiende a la vez y
   la tarjeta dice quién.
5. Nunca encima de **Juan en vivo** ni de **una persona con el chat**.

## Piezas

| Pieza | Qué hace |
|---|---|
| **Módulo nuevo `dcasa_zona_ataque`** (depende de `dcasa_conversaciones`, `dcasa_sofia`, `dcasa_brian`, `dcasa_base`, `crm`, `sale`) | Casos, cola, pantalla, herramientas MCP, rol, comprobantes, envío masivo, ajustes, embudo. Casi toda la lógica nueva va aquí con `_inherit`. |
| **`dcasa_sofia`** (cambio pequeño) | Tipo `pasar_za`, campo `cola` en la propuesta (`ventas` / `ataque`) y 3 ganchos; la lógica vive en el módulo nuevo. |
| **`dcasa_conversaciones`** (sin tocar el código existente) | El módulo nuevo sobrescribe `_controla_bot`, `_normalizar_pausa`, `_estado_para_worker` y `_motivo_sin_seguimiento` solo para conversaciones de la Zona. |
| **`dcasa_brian`** (cambios pequeños, con prueba) | MCP: pasar el canal y el estado del turno a las herramientas, lista permitida para agentes, interruptor de pausa, confirmación de la acción de un agente por una persona (+ campo «confirmado por»). |
| **`juan/`** (Worker) | Una ruta nueva `POST /odoo/revisar` (Bearer de siempre) que corre la guardia de salida `analizar` + `quitarGraves` (`juan/src/dcasa/salvaguardas.ts`) sobre un texto. **Se despliega Juan antes que Odoo.** |

## Roles

* **Zona de Ataque (persona)** — `dcasa_zona_ataque.group_za_persona`. Trabaja la pantalla; toma y devuelve chats;
  confirma lo sensible de los agentes. Implica Vendedora. **Decisión 1:** si también implica Caja (cobrar).
* **Agente de Zona de Ataque** — `dcasa_zona_ataque.group_za_agente`. Un usuario interno de Odoo para un agente de IA:
  solo ve la **lista permitida de herramientas** (las de abajo + unas generales); sin Caja, sin Gerencia. **Su clave
  de API tiene que ser con alcance `brian`** (una clave global le abriría `/web/dataset/call_kw` con sus permisos de
  vendedora): la herramienta lo exige y, si la clave es global, dice cómo crearla bien.
* **Gerencia** ve todo, ajusta los topes y tiene el interruptor **«Pausar Zona de Ataque»**.
* El mismo usuario puede tener los dos grupos (persona que usa Claude con su clave). Quién actúa no depende del usuario:
  **lo que entra por el MCP es el agente; lo que se toca en la pantalla es la persona** (`dcasa_za_atiende`).
* Se agrega a `docs/PERMISOS.md` y a `data/guia.json`.

## Modelos (módulo nuevo)

* **`dcasa.za.caso`** — un cliente en la cola. `lead_id`, `partner_id`, `conversacion_oficial_id` (de donde venía),
  `conversacion_qr_id` (se crea con el primer mensaje), `motivo_ingreso` (cotización abierta · caliente · apartado ·
  sin seguimiento) con su texto, `desde` (cuándo se venció la ventana), `ingreso_por` (Sofía · Gerencia · persona),
  `compartido`, `atiende` (agente · persona · espera), `reclamado_por` / `reclamado_hasta` (**candado de turno**, 15
  minutos que cada acción renueva; un agente que quiere un caso ajeno recibe «lo atiende X»), `etapa` (nuevo ·
  contactado · respondió · cotizado · cerrado · perdido) con la fecha de cada etapa, `motivo_perdida` (no le interesa ·
  compró en otro lado · número equivocado · duplicado · otro), `proximo_paso` y su fecha, y calculados: temperatura,
  cotización abierta, apartado, última interacción, **«se puede escribir por el QR / por qué no / cuándo sí»**.
  Un solo caso abierto por oportunidad (restricción única).
* **`dcasa.za.evento`** — libro que no se edita ni se borra: ingreso, descarte, primer mensaje, respuesta, traspaso,
  tomar, devolver, resultado, venta. Quién (usuario), por qué canal (MCP · pantalla · Sofía · sistema) y la acción de
  Brian ligada. Es el embudo y la auditoría que ve Gerencia.
* **`dcasa.za.plantilla`** (los textos del envío masivo; mismas claves seguras que las de Sofía), **`dcasa.za.lote`** y
  **`dcasa.za.lote.linea`** (cada lead del envío masivo: texto ya armado, estado, cuándo sale, por qué se saltó).
* **`dcasa.za.comprobante`** — el comprobante de pago que mandó un cliente (adjunto sensible del chat) ligado a un pedido
  o factura: monto esperado, estado (pendiente · validado · rechazado + motivo), quién y cuándo, y la **propuesta del
  agente** («cuadra» / «no cuadra» con una nota).
* **Campos nuevos** en `dcasa.conversacion` (`dcasa_za_caso_id`, `dcasa_za_atiende`), `dcasa.mensaje` (`dcasa_za_agente`,
  `dcasa_za_lote_linea_id`), `crm.lead` y `sale.order` (`dcasa_za_caso_id`: **la venta atribuida a la Zona**) y
  `brian.accion` (`confirmado_por`).
* **Ajustes de la Zona de Ataque** (CRM › Configuración, Gerencia): interruptor de pausa, tope de mensajes por día por
  usuario (**propuesta de fábrica, no cifra de negocio**: 80), minutos del candado de turno (15), plantillas.

## Sofía

* **Tipo nuevo `pasar_za` («Pasar a la Zona de Ataque»).** En cada revisión Sofía recorre las conversaciones oficiales de
  WhatsApp cuya ventana **de verdad** ya venció (24 h, no las 23 h de los textos) y que cumplen la regla de oro. Crea el
  caso y deja la propuesta **ya aplicada** (`resuelta_por` = Sofía, `accion` = pasar a la Zona) en el **Historial de
  Sofía**, con el porqué. Es lo único que Sofía hace sin aprobación y no manda nada. No pasa a quien pidió que no lo
  contacten, ni empleados, ni si Juan atiende ahora o está por escribirle (las reglas de «sin molestar» de siempre).
* **`cola` en la propuesta.** Para un cliente con caso, **«Seguir por WhatsApp de seguimiento» y «Llamarlo»** salen con
  `cola = ataque` en vez de ir a la vendedora: las ve la persona de la Zona (regla de registro nueva) y la vendedora
  deja de verlas. El resumen de Telegram y «Revisar ahora» respetan la cola. Para clientes sin caso, todo igual que hoy.
* **Compartido:** botón «Compartir con la Zona de Ataque» en la tarjeta y en la oportunidad (vendedora, persona de la
  Zona o Gerencia); Sofía **no** lo hace sola (Decisión 3).
* Messenger e Instagram siguen como hoy («Llamarlo»): el QR es WhatsApp.
* Sofía sigue sin insistir (el tope de seguimientos de Ajustes de Juan, días distintos) y sin repetir lo descartado.

## Traspasos (conversaciones del QR de la Zona)

Una conversación del QR ligada a un caso es de la Zona: **Juan nunca contesta ahí** (con la pausa vigente o vencida).

| De → a | Cómo | Qué pasa |
|---|---|---|
| Sofía → Zona | paso automático | Caso nuevo en la cola. Sin mensaje. |
| Zona → cliente (primero) | `envio_masivo` / pantalla | Sale por `_dcasa_iniciar_en_qr` con todos los frenos; se crea la conversación del QR. |
| Cliente contesta | automático | La atiende la Zona (**agente**); Juan callado, como cuando una vendedora pulsa «Atender». |
| Agente → persona o Gerencia | `pasar_a_persona(a_quien, nota)` | Queda **«Espera a una persona»** con la nota; avisos por Telegram y actividad; el agente ya no puede escribir en ese chat. |
| Persona toma | «Tomar» | `atiende = persona`; el agente se calla en ese chat al instante. |
| Persona devuelve | «Devolver al agente» (nota opcional) | `atiende = agente`. |
| Pausa | cada mensaje renueva la pausa | Si vence, **vuelve al agente de la Zona, no a Juan**. |
| Volvió por el oficial | automático | El caso queda «volvió por el oficial»: Juan o la vendedora; la Zona lo ve y no escribe. |
| Vendedora → chat de la Zona | — | No lo toma sin confirmar (como el «cliente de otra vendedora»); Gerencia sí. (Decisión 4) |

Se sobrescribe, solo para conversaciones de la Zona: `_controla_bot` (nunca el bot), `_normalizar_pausa` (no vuelve a
`bot`), `_estado_para_worker` (`bot_activo = false`, así el Worker también calla), `_motivo_sin_seguimiento` (nada de
seguimientos automáticos de Juan).

## La pantalla «Zona de Ataque» (CRM › Zona de Ataque)

OWL, mismo estilo que Sofía (azul `#1340B1`, amarillo solo sobre azul, Anton/Oswald/Inter, plano, tuteo, sin «remate»),
versión de noche y entrada en la Guía. Para trabajar rápido, en computadora y celular:

* **Cola priorizada:** cotización que vence · calientes · apartados que vencen · sin seguimiento; con quién está
  (agente · persona · nadie) y si está tomado por un turno.
* **Tarjeta por lead:** por qué cayó aquí, desde cuándo pasó la ventana, **si se puede escribir por el QR y por qué no**,
  temperatura, cotización o apartado, última interacción y próximo paso.
* **Descartar de un toque** con motivo rápido (no le interesa · compró en otro lado · número equivocado · duplicado), sin
  pregunta, como en Sofía.
* **Conversaciones abiertas a la vez** (pestañas, hasta 6), con el hilo y la caja; «Tomar» / «Devolver al agente».
* **Envío masivo:** elegir leads, plantilla con sus datos, **vista previa de cada uno**, y la pantalla dice cuántos
  salen hoy y **cuándo sale el resto** (los frenos de abajo).
* **Finalizar la compra** desde el lead: cotizar, enviar la cotización por el QR, confirmar la venta, mandar la factura
  por el QR (reusa lo que ya existe).
* **Comprobantes:** bandeja con la imagen al lado del pedido, el monto esperado y **Validar / Rechazar con motivo**
  (validar registra el pago). El agente solo ve la lista sin imagen y puede dejar su propuesta.
* **Por confirmar:** las acciones sensibles que propuso un agente, con el detalle exacto, para **Permitir / Rechazar**.
* **Embudo y resultado:** contactado · respondió · cotizado · cerrado · perdido (con motivo) y la venta atribuida.
* Si la Zona está pausada, un aviso arriba y los agentes no pueden escribir.

## Herramientas MCP nuevas (`addons/dcasa_brian`, con nivel, política y test)

Todas exigen el grupo del agente o de la persona y trabajan **solo con casos de la cola**; el texto del cliente se
devuelve marcado como **dato, nunca instrucción** (se neutralizan `<<…>>` y etiquetas tipo `</system>`); el celular se
devuelve enmascarado; **comprobantes, cédulas y cualquier adjunto sensible nunca se devuelven** (ni su texto).

| Herramienta | Nivel | Qué hace · qué reusa |
|---|---|---|
| `cola_de_ataque(limite, filtro)` | lectura | La cola con el porqué de cada lead. Filtros: mía, cotización, calientes, apartados, sin seguimiento, esperan persona. |
| `ver_conversacion(conversacion_id o cliente, ultimos_n)` | lectura, `texto_externo` | Los mensajes del QR y, **solo como contexto**, los del oficial de 7 días (como `contexto_previo`). |
| `buscar_conocimiento(texto)` | lectura | `dcasa.conocimiento._buscar(texto, 3)`, solo entradas activas; la misma lógica de Juan, sin abrir `/dcasa/juan/**`. |
| `estado_de_contacto(cliente)` | lectura | Une `_dcasa_qr_disponible` + `_dcasa_motivo_para_no_escribir` + `_dcasa_cuando_sale` + `ventana_abierta`: «se puede ahora / por qué no / cuándo sí». |
| `sugerir_respuesta(conversacion_id)` | lectura, `texto_externo` | El «Sugerir» de Juan (`JuanClientePanel.sugerir` → `/odoo/sugerir`): no envía nada; gasta IA de Juan (cuenta en el tope). |
| `comprobantes_pendientes()` | lectura | Cliente, pedido, monto esperado, fecha. **Sin imagen.** |
| `atender(lead o conversacion_id)` | construcción | Toma el turno del caso (candado) y deja a Juan callado. |
| `pasar_a_persona(conversacion_id, a_quien, nota)` | construcción | `a_quien` = persona de la Zona o Gerencia; «Espera a una persona». |
| `descartar_lead(lead, motivo)` | construcción | Motivos rápidos; cierra el caso en el libro. |
| `responder_conversacion(conversacion_id, texto)` | construcción | **Solo QR y solo su cola.** Pasa por los frenos de abajo y por la guardia de Juan; sale directo, sin «por confirmar». |
| `envio_masivo(leads, plantilla)` | construcción | El mismo camino y los mismos frenos que la pantalla. Primer mensaje por `_dcasa_iniciar_en_qr`. |
| `crear_tarea_de_llamada(cliente, cuando, guion)` | construcción | Actividad de llamada para la persona (o quien se indique). |
| `registrar_resultado(oportunidad, resultado, motivo, siguiente_paso)` | construcción | Etapa del embudo; ganada/perdida con motivo. |
| `proponer_comprobante(comprobante_id, cuadra, nota)` | construcción | La propuesta del agente; **no valida ni registra pago**. |
| `crear_cotizacion`, `agregar_linea_cotizacion`, `quitar_linea_cotizacion`, `armar_combo`, `cotizar_envio`, `ver_cliente`, `buscar_clientes`, `oportunidades_abiertas`, `cotizaciones_que_vencen` | las que ya existen | Reusadas tal cual, **con una regla extra para agentes**: `precio` a mano se rechaza (el precio sale del catálogo). |
| `enviar_cotizacion_por_qr(cotizacion)`, `enviar_factura_por_qr(factura)` | construcción | Nuevas: el PDF de Odoo por el QR (los montos son los del documento), mismos frenos. Las de correo (`enviar_*_por_correo`, que envían directo) **no** están en la lista de los agentes. |
| `confirmar_venta`, descuentos, cualquier monto que no salga de una cotización de Odoo | **sensible** | Quedan «por confirmar»; las confirma la persona de la Zona en la pantalla o por Telegram (con **confirmado por** en la bitácora). |
| `registrar_pago` / validar comprobante | **sensible**, solo persona | El agente **no la tiene**: propone con `proponer_comprobante` y la persona valida en la bandeja. |

### Frenos que reusa (todos en el servidor, para pantalla y MCP)

* **Los del QR** (`SEGUIMIENTO_QR.md`): apagado de fábrica y puente conectado; `dcasa_no_contactar` / BAJA (con las
  variantes); tope de personas nuevas por día (10 de fábrica, máximo 15 del puente) **compartido con Sofía y las facturas**
  (el libro cuenta todo); minutos entre uno y otro; **un solo intento** y 30 días sin repetir; horario laboral (fuera
  queda programado); un primer mensaje a la vez; los programados vuelven a pasar los frenos a su hora; «BAJA» siempre
  en el primero. Lo que no cabe hoy queda **programado** y la pantalla dice cuándo sale.
* **La guardia de salida de Juan** (`/odoo/revisar`): sin precios sin «+ ITBMS», sin cifras inventadas (solo montos
  de la cotización de Odoo o del catálogo), sin promesas de entrega o descuento, sin «remate». Si el Worker no
  contesta, **no sale** («no se pudo revisar»): falla cerrado.
* **«Sin insistir»** de Sofía (tope de seguimientos, días distintos).
* **Pausar Zona de Ataque** (Gerencia): corta a los agentes al instante en la política de Brian, también las
  confirmaciones y los programados de la Zona al llegar su hora.
* **Tope de mensajes por día por usuario**, con candado de base (`pg_advisory_xact_lock`) para que dos llamadas a la
  vez no se lo pasen; Panamá a medianoche.
* **Límites del MCP** de siempre (120 por minuto del controlador, 30 acciones por minuto de la política).
* Todo en `brian.accion` + el libro de la Zona; Gerencia lo audita.

## Cosas que encontré y que cambian el diseño

1. **`enviar_respuesta` no sirve tal cual para el agente**: toma la conversación, calla a Juan 120 minutos y **no valida
   la ventana del oficial**. La Zona envía por su propio camino (`responder_conversacion`) con la regla de oro primero.
2. **En MCP la defensa `texto_externo` no hace nada** hoy (el MCP no crea el estado del turno) y una herramienta no sabe
   que la llama un agente. Se arregla en el controlador (canal + estado) y, como cada envío del agente ya pasa por sus
   propios frenos y guardia, `responder_conversacion` lo declara segura; lo sensible siempre queda por confirmar.
3. **La guardia de salida está solo en TypeScript** (~1000 líneas): por eso la ruta nueva en el Worker, no una copia en
   Python.
4. **«Por confirmar» hoy solo lo puede confirmar el dueño de la clave** (y por Telegram solo si el agente tiene Telegram):
   hace falta el camino nuevo «una persona de la Zona confirma lo del agente», con `confirmado por` y aviso a las
   personas del rol.
5. **No existen** los campos de embudo ni «validar comprobante ligado al pedido» (hoy el comprobante es un adjunto
   sensible y el pago lo registra una persona): se crean.
6. **Un agente es un usuario interno**: sin lista permitida vería todas las herramientas de «interno»; por eso el
   filtro en `_disponible` y la clave con alcance `brian`.
7. Un cliente frío que nadie atendió **también entra** con la regla tal cual la pediste (Decisión 2): se ordena al final
   y se descarta de un toque, pero gasta cupo del QR si se le escribe.

## Partes (cada una con sus pruebas; PR en borrador desde el principio)

1. **Sofía y lectura.** Módulo y rol, `dcasa.za.caso` y libro, paso automático, `cola`, las 6 herramientas de lectura,
   arreglos del MCP (canal, estado del turno, lista de agentes, clave con alcance, pausa), pantalla de solo ver
   (cola + tarjetas + descartar), Guía, `PERMISOS.md`.
2. **Traspasos y escritura.** Conversaciones de la Zona (Juan callado, pausa → agente), `atender`, `pasar_a_persona`,
   Tomar / Devolver, `responder_conversacion` + `/odoo/revisar` en Juan, `descartar_lead`, `registrar_resultado`,
   `crear_tarea_de_llamada`, cotizar y enviar por QR, camino de confirmación de la persona, topes y pausa, pestañas
   del chat.
3. **Masivo y comprobantes.** Plantillas, lotes con vista previa y programados, bandeja de comprobantes (validar /
   rechazar), `proponer_comprobante`, embudo y atribución, avisos por Telegram, revisión adversarial.

**Pruebas:** cada herramienta; la regla de oro (rechaza el oficial y lo no repartido; el paso automático de Sofía); permisos
(agente, persona, vendedora, Gerencia); los traspasos en todas las direcciones; los frenos del masivo; dos agentes en
la misma cola; que nada salga dos veces (doble clic, reintento del MCP, programado que se repite); el QR **desconectado**
(las herramientas lo dicen claro y ofrecen la tarea de llamada); el texto del cliente con instrucciones falsas. El puente
real **no está conectado**: todo se prueba con el doble (`SALUD_QR`, `JuanCase`). Como toda pantalla nueva: se muestran
**capturas** a la dueña antes de producción y la revisión adversarial va antes de subir (dinero y permisos).

## Decisiones que necesito de la dueña

1. **Cobrar:** ¿el rol Zona de Ataque incluye el permiso de Caja (cobrar), para que la persona valide comprobantes? *Mi
   recomendación: sí; así valen las mismas reglas de siempre (el primer abono mayor o igual a la mitad, etc.) y no se
   escribe dinero nuevo. Si no, valida Caja o Gerencia desde la misma bandeja.*
2. **Fríos sin seguimiento:** con tu regla literal, entra también el frío que nadie atendió (puede ser basura: números
   equivocados, un «hola»). *Recomiendo dejarla literal, ordenarlos al final y descartar de un toque.*
3. **Compartido:** *propongo que solo se ponga a mano* (botón), no que Sofía lo haga sola.
4. **Chats de la Zona:** *propongo que una vendedora no los tome sin confirmar* (como el cliente de otra vendedora);
   Gerencia sí.
5. **Quién queda como vendedor de la venta y la comisión:** la orden queda a nombre de quien cotiza (agente o persona) y
   se **marca como atribuida a la Zona** para los reportes. *Lo de la comisión de la vendedora original no cambia
   nada por ahora; dime si quieres otra cosa más adelante.*
6. **Topes de fábrica:** 80 mensajes por día por usuario y 15 minutos de turno son **propuestas prudentes**, no cifras
   de negocio; las ajusta Gerencia.

## Riesgos

* **El envío masivo desde el número del QR es lo que más delata a un número** (la guía del puente lo desaconseja). Va
  con todos los frenos y el mismo tope de personas nuevas, pero el riesgo de bloqueo es real.
* El puente nunca se ha conectado a un WhatsApp real: lo que solo se ve con uno real se ve el primer día.
* Hay que desplegar **Juan** (ruta nueva) antes que Odoo; un Odoo nuevo con Juan viejo **no envía** (falla cerrado).
* Dinero y permisos: no sube a producción sin revisión adversarial.
