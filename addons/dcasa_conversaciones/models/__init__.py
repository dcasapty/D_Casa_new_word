# Piezas puras (sin base de datos): horario, celulares, adjuntos, vista pública y reglas de Socios para clientes.
from . import crm_reglas, horario, celulares, adjuntos, publico, reglas_clientes, conocimiento_texto, tienda, firma
from . import transaccion, panel_calculos, avisos_texto
# Modelos.
from . import ajustes, cliente_worker, etiquetas, conversacion, mensaje, mensaje_parte, res_partner, res_users
from . import ir_attachment
from . import conocimiento, pregunta_responder, presencia, crm_lead
from . import reparto, conversacion_reparto
# Los textos de los avisos por Telegram y «de noche nadie recibe clientes» (2026-11-13).
from . import conversacion_avisos, conversacion_noche, conversacion_archivos
from . import conversacion_panel, conversacion_panel_extra, conversacion_panel_catalogo
# El WhatsApp de seguimiento: escribir primero por el QR (2026-12-02, docs/SEGUIMIENTO_QR.md).
from . import seguimiento_qr
# Avisar al equipo cuando el QR se cae o vuelve; poner al día un primer mensaje que «no se sabe si salió» (2026-12-11).
from . import seguimiento_qr_caida, envio_conciliar
# El ritmo del WhatsApp de seguimiento: topes por hora y por día, espera al azar y calentamiento (2026-12-14).
from . import ritmo_qr, mensaje_ritmo
from . import cliente_worker_panel, panel_juan, panel_reparto, telegram_consola
# La serie día por día (o mes por mes) del Resumen, para el gráfico de barras (2026-12-11).
from . import panel_serie
# La guardia de salida y las tres versiones (Zona de Ataque, contrato C2 de docs/ZONA_DE_ATAQUE.md).
from . import cliente_worker_revisar
# Comentarios de Instagram y Facebook que atendió Juan (2026-11-12).
from . import comentario
# «Costos de IA»: anotar que Meta ya cobró y ver lo consumido desde el último pago (2026-11-12).
from . import pagos_ia
# Herramientas de Juan en el registro de Brian.
from . import brian_juan, herramientas_juan, herramientas_juan_cotizacion, herramientas_juan_envios, herramientas_crm
from . import herramientas_juan_cotizacion_corregir
from . import brian_voz
# El origen «Chatbot» de las cotizaciones de Juan (y de sus facturas).
from . import sale_origen
# Brian lee el Resumen, el Reparto y las cotizaciones que vencen solas (2026-11-06).
from . import herramientas_conversaciones
# Brian lee y contesta conversaciones, para Gerencia y los agentes de IA por el MCP (2026-12-06, contrato C3).
from . import brian_conversaciones
# Brian/MCP lee y mantiene el Conocimiento del bot, como la pantalla (solo Gerencia; traído de Baby Caleb, 2026-12-08).
from . import herramientas_conocimiento
# El horario de la tienda en el sitio (Visítanos y el pie), de estos mismos ajustes (2026-11-13).
from . import horario_sitio
# Plantillas de la API oficial de WhatsApp (piloto, 2026-12-11): el catálogo de plantillas de Meta, el mensaje que
# sale con
# una y sus ajustes con el freno de dinero. Apagado de fábrica.
from . import plantilla_meta, mensaje_plantilla, ajustes_plantillas
# Grupos de contactos (compró / cotizó / solo escribió / sin contacto real), olas de invitación a Socios y el tablero
# de solo lectura para Gerencia (2026-12-12, docs/CONTACTOS_LIMPIEZA.md). No envía nada.
from . import contacto_grupos, contacto_ola, contacto_tablero, herramientas_contactos
# Solo para el entorno de prueba.
from . import ejemplos
# En qué quedó cada conversación (2026-12-19): ✅ Compró (solo, con el pago) · 🚚 En entrega / 📦 Entregado ·
# ❌ Perdido · ⏰ Volver a escribir el… El mismo vocabulario de la Zona (desenlace_reglas). Va al final.
from . import desenlace_reglas, desenlace
# La etiqueta de venta (2026-12-20): un solo vocabulario con la Zona («Super CRM de ventas»), espejo del desenlace.
from . import etapa_venta_reglas, etapa_venta, brian_etapa_venta
# El WhatsApp interno (2026-12-22, docs/WHATSAPP_INTERNO.md): el directorio de trabajadores, sus avisos por el QR y
# «Solo interno». Apagado de fábrica. Va al final: sus candados corren antes que los demás.
from . import wa_interno, wa_interno_mensaje, wa_solo_interno
