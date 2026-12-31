# Reglas puras (sin base de datos).
from . import reglas
# Modelos y libros de la Zona de Ataque.
from . import protegidos, ajustes, evento, ruta, sesion, res_users, caso, caso_api
# Los precios del catálogo que un mensaje puede decir con su ITBMS (la guardia de salida los respalda).
from . import precios_texto, caso_precios, caso_reintento
# Lo que la Zona cambia en las conversaciones, Sofía, el reparto, las oportunidades y las ventas (solo con _inherit).
from . import conversacion, mensaje, reparto, sofia, crm_lead, sale_order
# La pantalla de trabajo (static/src/pantalla): qué funciones trae el servidor y a qué hora sugiere programar.
from . import caso_pantalla
# Lo que la vendedora no puede ver NI POR RPC: el resumen de sus chats, el bus, el equipo, el resumen con IA y el CRM.
from . import visibilidad_rpc
# Las herramientas MCP de la Zona y los bloqueos propios de sus agentes de IA (docs/ZONA_DE_ATAQUE.md, «Agentes de IA»).
from . import agentes_za, mcp_za, herramientas_za, herramientas_za_conversaciones
# El catálogo del agente de la Zona (solo la etiqueta de existencia) y lo que se le pregunta a la persona cuando un
# agente espera su permiso (un resumen propio por herramienta).
from . import herramientas_za_catalogo, resumenes_za
# El cierre de ventas (docs/ZONA_DE_ATAQUE.md, «Cómo cierra»): comprobantes de pago para Caja, cotizar, mandar la
# cotización, el pago y la factura por el QR, y devolver la venta al panel de ventas (el gancho
# ``_al_cerrarse_la_venta``). Va ANTES de la medición.
from . import comprobante, comprobante_asistentes, cotizacion_stock, cotizacion_api, cotizacion_tope
from . import cierre_orden, cierre_dinero, cierre_caso, cierre_api, cierre_pago, cierre_juan_stock
# Las herramientas MCP del cierre (cotizar, mandar por el QR, proponer comprobantes): van DESPUÉS de la API que llaman.
from . import herramientas_za_cierre
# La medición (docs/ZONA_DE_ATAQUE.md, «Cómo se mide»): atribución de ventas, comisión, resultados y Telegram. Va al
# FINAL: la pieza de cierre define el gancho ``_al_cerrarse_la_venta`` y resultados_caso lo extiende con super().
from . import sale_order_medicion, atribucion, comision_version, comision_libro, comision_calculo, telegram_zona
from . import atribucion_move, atribucion_web, resultados_ajustes, resultados_caso, resultados, resultados_api
from . import resultados_cotizaciones
# Las entradas y envíos especiales (docs/ZONA_DE_ATAQUE.md, «Envíos masivos»): cliente propio, tres versiones del
# mensaje, ráfaga con límite por hora, la lista que arma Sofía y el pase de los clientes de la web sin chat.
from . import rafaga_reglas, plantilla, rafaga_cupo, rafaga_tanda, lote, sugerencias, rafaga, lote_api
from . import lote_redaccion
from . import cliente_propio, lote_sofia, web_reglas, web_sofia
# La pantalla de trabajo, segunda vuelta: el comprobante dice de qué mensaje es (va después del comprobante).
from . import comprobante_pantalla
# La puesta en marcha: qué falta llenar o encender para que cada cosa funcione (solo lectura; va al final: lee de todo).
from . import puesta_en_marcha
# Mejoras de la Zona (2026-12-11): la ficha del caso en una consulta (herramienta MCP ``ficha_del_caso``) y la alerta de
# «caso sin atender» (ajuste, marca por caso y cron). Van al final: leen de todo lo anterior.
from . import ajustes_alerta, ficha_caso, herramientas_za_ficha, caso_alerta
# El revisor de precios del borrador (marca el precio que no coincide con la cotización ni con el catálogo de hoy).
from . import revisor_precios
# Para el agente de ventas, solo lectura (2026-12-11, tanda 3): quién contestó desde su última ronda y buscar un cliente
# de la cola por nombre o celular (``novedades_de_la_zona``, ``buscar_en_la_cola``). Van al final: leen de la cola.
from . import herramientas_za_novedades
# Rehacer una cotización a los precios de hoy (herramienta MCP) y enlazar al caso las cotizaciones que arma Juan
# (2026-12-11, pedido de Grok). Van al final: leen de todo lo anterior.
from . import herramientas_za_recotizar, cotizacion_juan_enlace
# Orden de la cola (tanda 4, 2026-12-11): el escalón «la cotización vence hoy o mañana» (su ajuste). Va al final.
from . import ajustes_cola
# Quién da el seguimiento (2026-12-11): el interruptor «Seguimientos automáticos de Juan» y cuándo la Zona no puede
# atender (Juan sigue como antes). Va al final: lee los Ajustes de la Zona.
from . import ajustes_juan
# Las plantillas del WhatsApp oficial (piloto de la API oficial, 2026-12-11): ver qué hay y mandar una a un cliente de
# la cola (herramientas MCP ``plantillas_oficiales`` y ``enviar_plantilla_oficial``). Van al final: leen de la ficha
# del caso.
from . import herramientas_za_plantillas
# La ventana de 24 horas del WhatsApp oficial, a la vista de la persona y de los agentes (tanda 6, 2026-12-12): la
# etiqueta de la cola, de la ficha y de las herramientas MCP. Va al final: lee la fila de la cola y los Ajustes de Juan.
from . import ventana
# El botón «Plantilla» de la pantalla (2026-12-14): la persona manda una plantilla aprobada con los mismos frenos que la
# herramienta MCP. Va al final: extiende ``za_tarjeta`` y reutiliza ``_za_enviar_plantilla``.
from . import caso_api_plantillas
# El filtro «Ventana de 24 horas: abierta / cerrada» (2026-12-12). Va después de la etiqueta de la ventana.
from . import ventana_filtro
# Descartar a un cliente anula sus cotizaciones abiertas sin pagar (2026-12-12). Va al final: usa el cobro de recotizar.
from . import descarte_cotizaciones
# Avisos al instante por Telegram a la gente de la Zona (2026-12-17): venta web nueva, entró un pago y contestó un
# cliente de la Zona. Van al final: extienden la venta web, los pagos, el comprobante y la llegada de los mensajes.
from . import avisos_al_instante, avisos_al_instante_chat, aviso_entrega_atrasada, usuario_persona_agente
from . import caso_api_rediseno, franja_pedido
# El bot de Telegram de la Zona (2026-12-18): con su token, los avisos al instante salen por él con botones para
# trabajar el caso desde Telegram. Va después de los avisos al instante: los extiende.
from . import telegram_bot_zona
# La caja de escribir con las herramientas de Conversaciones y la calculadora de envíos (2026-12-18): respuestas
# rápidas, archivos propios, citar, notas con menciones y el precio del envío. Va al final: extiende ``_za_enviar``
# (caso_api) y los montos que la guardia deja pasar (caso_precios).
from . import caja_api
# El enlace de pago de la Zona (2026-12-19): el cliente paga el total en línea sin iniciar sesión, solo con sus datos
# completos. Va al final: usa la API del cierre y la cotización.
from . import enlace_pago, enlace_pago_vendedoras, enlace_pago_vigencia
# «✨ Resumen ▾» de la ficha (2026-12-19): el resumen con IA de Conversaciones, para el caso.
from . import resumen_caso
# En qué quedó cada caso (2026-12-19, caso real 2698): ✅ Compró solo con el pago (y la red de seguridad del
# mantenimiento), las cotizaciones viejas reemplazadas por la compra, ❌ Perdido, ⏰ Volver a escribir el… y la API de
# «⋯». Va al final: extiende la cola, la fila, el cierre con el pago y las herramientas de los agentes.
from . import desenlace
# Envío o retiro obligatorio (2026-12-19): retiro, sucursal de Ferguson o a domicilio con su zona, su precio y la
# ubicación exacta; los interruptores de la Zona (encendido), Ventas y Juan (apagados). Va al final: lo usan la
# cotización, el comprobante a Caja y el enlace de pago.
from . import entrega_obligatoria
# LAS reglas del envío (2026-12-22), una sola vez para la Zona y Conversaciones, y la tarjeta «📍 zona · Envío $X» que
# sale en el chat cuando el cliente manda su ubicación.
from . import envio_reglas, envio_tarjeta
# «🚚 Envío» con la ubicación exacta (2026-12-19): «Calcular con su ubicación», «Pedir ubicación al cliente» y pegar un
# enlace de Google Maps. Va después de la caja (usa su calculadora).
from . import envio_ubicacion
# «🚚 Envío» y «¿Cómo se entrega?» en Conversaciones (2026-12-22): la persona de la Zona y Gerencia siempre; las
# vendedoras, con su interruptor (apagado de fábrica).
from . import envio_conversaciones
# LAS reglas de «Mandar a Caja» (2026-12-22), una sola vez para la Zona, Conversaciones y «Mis pedidos»; su puerta en
# Conversaciones (apagada de fábrica) y la línea del pedido arriba del chat (Pago → Bodega → Chofer).
from . import comprobante_reglas, comprobante_conversaciones, pedido_linea
# La Zona como «Super CRM de ventas» (2026-12-20): la etiqueta de venta del caso, espejo de Conversaciones; quién sale
# de la cola (Completado o Perdió interés) y el «En la Zona · persona» que ven las vendedoras. Va al final: extiende la
# cola, la fila, el cierre y las herramientas de los agentes.
from . import etapa_venta
# La Zona le escribe a alguien fuera de la cola (2026-12-20, caso real Belkys Nazareth): al salir el mensaje se abre su
# caso «por su cuenta», para que la venta cuente. Va al final: usa el caso, el chat y los ajustes.
from . import caso_por_su_cuenta
from . import whatsapp_envio
# «Entradas por mes» de Resultados (2026-12-20): la marca nuevo / del acumulado de cada caso (al abrirlo) y la tabla por
# mes de Panamá; la herramienta de Brian ``zona_entradas_por_mes`` (Gerencia). Va al final: extiende el ``create`` del
# caso y lee las atribuciones.
from . import resultados_entradas
from . import herramientas_za_entradas

# Varias cuentas, UNA persona (2026-12-20, «todos los usuarios de Hillary son el mismo»): «Es una cuenta de…» en el
# usuario, los resultados y la comisión sumados bajo la principal, «Respondió» por el QR o el oficial y la herramienta
# ``unir_cuentas_de_la_zona``. Va al final: extiende los resultados, el libro, la atribución y los ajustes.
from . import persona_unica
from . import herramientas_za_cuentas
# La persona de la Zona cobra por lo que vende en cualquier lado (2026-12-22): cuenta la venta que cotizó o de la que es
# la vendedora, aunque no haya mensaje, y el reporte de las de antes. Va al final: usa las cuentas unidas.
from . import atribucion_propia, herramientas_za_ventas_propias

# Validar pagos sin abrir la bandeja (2026-12-22, docs/WHATSAPP_INTERNO.md): por el WhatsApp interno y en el Inicio, con
# el mismo camino del dinero que «Validar». Apagados de fábrica. Va al final: extiende el comprobante y los ajustes.
from . import pago_cobro, pago_wa, pago_inicio
# El cliente completa lo que falta de su pedido y paga con un solo enlace (2026-12-22, apagado de fábrica), y «Copiar
# datos» / «Mandar al cliente». Van al final: extienden el enlace de pago, el envío y el enlace del mapa.
from . import compra_cliente, datos_cliente
# El enlace de pago por el MCP en las conversaciones regulares (2026-12-31).
from . import herramientas_enlace_conversaciones
# Descartar por volumen a los clientes que ya no sirven, por el MCP (2026-12-31).
from . import herramientas_za_descarte
