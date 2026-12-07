# Textos reales de avisos de la Zona (extraídos por código, 2026-12-07) + redacciones propuestas (⚠) — PENDIENTE de aprobación de la dueña
Gerencia: 🎯 venta atribuida (monto sin ITBMS, cliente, factura, canal, persona, forma, camino, comisión/bono o «todavía no hay cifras»); 🌙 resumen 8 p. m.; 🛑/▶️ botón rojo; ⚠️ venta pagada sin vendedora para la entrega.
Vendedora: 📦 «Te tocó la entrega de X (S00322). Caja ya confirmó el pago…» (sin celular ni montos); tarea «Coordinar la entrega de X».
Persona: 💰 Caja confirmó el pago…; 💬 «X te contestó por el WhatsApp de seguimiento»; 🙋 pidió una persona (+ urgente 🔴); ⏸️ mensaje programado que no salió; ⚠️ comprobante rechazado.
Caja: 💵 «Comprobante por validar: X, pedido S…, esperado $…».
Agente: 🙋 lo pasó el agente; tarea de llamada; permiso de agente con botones Permitir/Rechazar.
⚠ PROPUESTAS (aplicar): 
 ⚠0 (= hallazgo A2 del revisor de dinero) comisión no se divide en venta por chat porque la atribución corre antes de asignar entrega_id.
 ⚠1 aviso de permiso de agente: decir cliente (no «Caso id»), un solo motivo legible, una sola voz: «🤖 El agente «Hark Zona» te pide permiso para descartar a <cliente> de la cola (motivo: otro). Si lo permites, se cierra su caso, se cancela lo programado y Juan deja de seguirlo. Te lo pregunto porque el agente acaba de leer mensajes de clientes y, después de eso, nada se hace sin tu visto bueno.»
 ⚠2 «Un cliente te espera» en chat de Zona: no decir «Toca Atender»; «Ábrelo en CRM › Zona de Ataque para contestarle»; decir «WhatsApp de seguimiento».
 ⚠3 títulos de tareas sin paréntesis dobles: «Atender a X · WhatsApp de seguimiento» / «· WhatsApp oficial».
 ⚠4 texto al cliente que volvió por el oficial: «Listo, ya avisé a una persona para que te atienda. Te escribe o te llama en cuanto pueda.»
 ⚠5 sin vendedora para entrega: «La venta S… de X ya está pagada, pero ninguna vendedora puede tomar la entrega. Ábrela en Ventas y ponle una vendedora para que coordine con el cliente.»
 ⚠6 tarea «Validar comprobante»: no asignarla a agentes de IA ni al usuario técnico; solo personas reales de Caja.
 ⚠7 evitar el correo/nota automático «Apreciable X… le acaba de asignar la siguiente actividad» en las tareas de la Zona (mail_activity_quick_update).
 ⚠8 resumen 8 p. m.: «Clientes nuevos en la Zona hoy: 4 · ya se les escribió a 4 · contestaron 0. / Esfuerzo: 4 mensajes · 0 horas conectadas.»
 ⚠9 rechazo de comprobante: «⚠️ Caja rechazó el comprobante de X (pedido S…). Motivo: <en minúscula, sin punto doble>. Avísale al cliente para que mande otro.»
 ⚠10 avisar a la persona cuando Sofía arma la lista: «☀️ Sofía te armó la lista de hoy: N clientes nuevos por revisar. Nada sale hasta que la apruebes tú. Ábrela en CRM › Zona de Ataque › Envío masivo.» y un aviso diario cuando Sofía pasa clientes a su cola.
 ⚠11 quitar el celular completo de la línea de sistema del chat («siguió a este cliente por el WhatsApp de seguimiento (+507 …)»).
