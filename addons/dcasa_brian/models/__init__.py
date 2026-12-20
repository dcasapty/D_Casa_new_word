# Núcleo: registro de herramientas, política, auditoría, proveedores de IA y conversación.
from . import registro, agentes, politica, accion, uso, proveedores, conversacion, ajustes, telegram, importacion, voz
# Herramientas por área (cada archivo agrega métodos @herramienta a brian.herramientas).
from . import herramientas_generales, herramientas_ventas, herramientas_catalogo, \
    herramientas_contabilidad, herramientas_clientes, herramientas_usuarios, herramientas_importacion, \
    herramientas_fe, herramientas_operacion, herramientas_vendedores, herramientas_guia, herramientas_estadisticas, \
    herramientas_bodega_nomina, \
    herramientas_combos, \
    herramientas_decisiones
# Brian al día (2026-11-06): las pantallas propias, Sofía y Meta (módulos que dcasa_brian no exige).
from . import herramientas_pantallas, herramientas_asistentes, herramientas_meta
# Chat interno entre los asistentes de IA y la persona (2026-12-10): el canal «#Agente de Programacion».
from . import herramientas_chat_interno
# Choferes («Mis entregas», 2026-12-11): quién lleva qué pedido y por qué algo no se entregó (solo lectura).
from . import herramientas_choferes
# Agentes de IA por el MCP: pausar y reanudar (2026-12-06, contrato C3 de docs/ZONA_DE_ATAQUE.md).
from . import herramientas_agentes
# Pantalla «Agentes de IA»: crear, ver y quitar agentes y sus llaves (2026-12-06).
from . import agente_ia, agente_ia_asistentes
# Las llaves de API de un agente de IA: solo con alcance «brian» (no sirven en /json/2, xmlrpc ni call_kw).
from . import apikeys
# «Asignar en bloque» de Sofía (2026-12-20): simula y, con el visto bueno de una persona, aplica.
from . import herramientas_sofia_bloque
