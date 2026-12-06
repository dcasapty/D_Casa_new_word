# Reglas puras (sin base de datos).
from . import reglas
# Modelos y libros de la Zona de Ataque.
from . import ajustes, evento, ruta, sesion, res_users, caso, caso_api
# Lo que la Zona cambia en las conversaciones, Sofía, el reparto, las oportunidades y las ventas (solo con _inherit).
from . import conversacion, mensaje, reparto, sofia, crm_lead, sale_order
