from . import chofer, evento, entrega, ajustes  # noqa: F401
from . import push, push_ganchos  # noqa: F401
# Lo que ve la gente del panel de la entrega del último pedido: en el caso de la Zona y en la venta (solo lectura).
from . import entrega_visible  # noqa: F401
# «Mandar al chofer» (la Zona o Gerencia manda el pedido listo y pagado; aviso por WhatsApp con un enlace) y su API para
# la pantalla de la Zona.
from . import mandar, mandar_zona  # noqa: F401
