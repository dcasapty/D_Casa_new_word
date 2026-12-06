"""Lo mínimo que la pantalla de trabajo de la Zona (``static/src/pantalla``) necesita del servidor y que la API del
núcleo no da: ``za_estado`` también dice (a) qué funciones ``za_*`` existen en este servidor y (b) a qué hora sugiere
programar un mensaje.

* ``funciones``: los nombres de los métodos públicos ``za_*`` que este servidor trae. La pantalla enciende un botón
  (Resultados, Cerrar venta, Nuevo cliente, Ráfaga, Lote de hoy, Tres versiones…) SOLO si el método que lo sirve está
  aquí: así una pieza que todavía no existe no rompe nada. No es un método nuevo (sigue siendo ``za_estado``, que ya
  exige el rol), solo unas llaves más en lo que devuelve.
* ``programar_sugerido``: la próxima apertura del horario laboral (ISO, UTC), para el «Programar» del mensaje (la
  persona escribe a cualquier hora, y el cliente lo lee cuando abre el negocio). ``horario_texto``: ese horario en
  palabras.
"""
from datetime import datetime, timedelta

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import horario as H
from odoo.exceptions import AccessError
from odoo.service.model import get_public_method

MINUTOS_DE_MARGEN = 2   # la apertura sugerida tiene que quedar a más de un minuto (lo que pide el servidor)


def proxima_apertura(horario, ahora):
    """El próximo INICIO del horario laboral (UTC ingenuo) que queda a más de ``MINUTOS_DE_MARGEN`` minutos de
    ``ahora``. Con el negocio cerrado es la apertura de hoy o del próximo día de trabajo; con el negocio abierto, la de
    mañana (programar adentro del horario es poco útil: ya se puede enviar). ``None`` si no hay ningún día activo."""
    if not horario.dias:
        return None
    zona = H.cargar_zona(horario.zona)
    local = H.a_local(ahora, horario)
    minimo = local + timedelta(minutes=MINUTOS_DE_MARGEN)
    for desplazamiento in range(H.DIAS_MAX_BUSQUEDA + 1):
        candidato = datetime.combine(local.date() + timedelta(days=desplazamiento), horario.inicio, tzinfo=zona)
        if H.dia_js(candidato) in horario.dias and candidato >= minimo:
            return H.a_utc(candidato)
    return None


class ZaCasoPantalla(models.Model):
    _inherit = 'dcasa.za.caso'

    @api.private
    @api.model
    def _za_funciones_del_servidor(self):
        """Los métodos públicos ``za_*`` de este servidor (los que se pueden llamar por RPC), ordenados."""
        nombres = []
        for nombre in dir(type(self)):
            if not nombre.startswith('za_'):
                continue
            try:
                get_public_method(self, nombre)
            except (AccessError, AttributeError):   # privado o no es un método: no se ofrece
                continue
            nombres.append(nombre)
        return sorted(nombres)

    @api.model
    def za_estado(self):
        """El botón rojo y, para la pantalla, qué funciones trae este servidor y a qué hora sugiere programar."""
        datos = super().za_estado()
        horario = self.env['dcasa.juan.ajustes'].obtener().horario()
        sugerido = proxima_apertura(horario, fields.Datetime.now())
        datos.update({
            'funciones': self._za_funciones_del_servidor(),
            'programar_sugerido': H.a_iso(sugerido) if sugerido else None,
            'horario_texto': horario.texto(),
        })
        return datos
