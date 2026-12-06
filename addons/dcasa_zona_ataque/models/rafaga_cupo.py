"""El cupo de cada hora: cuántos mensajes de la ráfaga y del envío masivo salieron (o están apartados) en esa hora de
Panamá.

Es el candado de base del límite por hora (``dcasa.za.ajustes.rafaga_por_hora``): dos clics a la vez, o una ráfaga y una
aprobación a la vez, no se pasan del tope. Reservar un lugar es UN solo ``UPDATE`` con la condición «si todavía
cabe»: la base lo hace de uno en uno (una segunda petición espera a la primera y Odoo la repite sola si chocan), así
que no hace falta contar por aparte.

EL LUGAR Y EL ENVÍO (cuidado, esto ya falló en producción): enviar un mensaje por el QR hace un COMMIT de verdad
(``dcasa_conversaciones.models.transaccion.confirmar``: el Worker y el puente llaman de vuelta a Odoo mientras Odoo
espera y solo ven lo confirmado). Un ``savepoint`` abierto alrededor del envío MUERE con ese COMMIT y al salir de su
``with`` el RELEASE revienta («savepoint … does not exist») aunque el mensaje sí salió. Por eso NUNCA se envuelve un
envío en un savepoint. En su lugar (``_apartar`` y ``_devolver_tras_fallo``):

1. el lugar se aparta y se CONFIRMA solo, antes de enviar (``_apartar``): es su propia escritura y no depende de que el
   envío termine bien;
2. el envío corre sin savepoint;
3. si el envío falla, ``_devolver_tras_fallo`` hace ROLLBACK (se va lo que el intento dejó a medias desde ese COMMIT), y
   * si el mensaje no llegó a quedar en la base (un freno, la guardia de salida, el botón rojo: todo eso pasa ANTES
     del COMMIT del envío), el lugar se devuelve;
   * si el mensaje sí quedó (el error vino DESPUÉS del COMMIT: el mensaje está «por enviar» o salió), el lugar queda
     gastado: es lo correcto, el límite por hora nunca se pasa por error.

Las filas no las toca nadie por RPC: solo Gerencia las lee y se escriben con SQL desde aquí.
"""
import logging

from odoo import api, fields, models
from odoo.addons.dcasa_conversaciones.models import transaccion

from . import rafaga_reglas as RR

_logger = logging.getLogger(__name__)


class ZaCupo(models.Model):
    _name = 'dcasa.za.cupo'
    _description = 'Envíos de la Zona en una hora'
    _order = 'hora desc'
    _rec_name = 'hora'

    hora = fields.Datetime('Hora (comienzo, UTC)', required=True, readonly=True, index=True)
    enviados = fields.Integer('Enviados o apartados', readonly=True, default=0)

    _hora_unica = models.Constraint('UNIQUE(hora)', 'Ya hay un renglón para esa hora.')
    _enviados_no_negativos = models.Constraint('CHECK(enviados >= 0)',
                                               'Los envíos de una hora no pueden ser negativos.')

    @api.private
    @api.model
    def _usados(self, desde):
        """``{comienzo_de_la_hora_utc: enviados}`` de ``desde`` en adelante (las horas de más adelante son lo que ya
        quedó programado)."""
        return {fila['hora']: fila['enviados'] for fila in self.sudo().search_read(
            [('hora', '>=', desde)], ['hora', 'enviados'], limit=RR.MAX_HORAS_ADELANTE + 48)}

    @api.private
    @api.model
    def _reservar(self, hora, cantidad, limite):
        """Aparta ``cantidad`` lugares en la hora que empieza en ``hora`` si caben bajo ``limite``. Devuelve si se pudo.
        Una sola sentencia: el candado es el de la fila."""
        self.env.cr.execute(
            """INSERT INTO dcasa_za_cupo (hora, enviados, create_uid, create_date, write_uid, write_date)
                    VALUES (%s, 0, %s, NOW() AT TIME ZONE 'UTC', %s, NOW() AT TIME ZONE 'UTC')
               ON CONFLICT (hora) DO NOTHING""", [hora, self.env.uid, self.env.uid])
        self.env.cr.execute(
            """UPDATE dcasa_za_cupo SET enviados = enviados + %s, write_date = NOW() AT TIME ZONE 'UTC'
                WHERE hora = %s AND enviados + %s <= %s RETURNING enviados""", [cantidad, hora, cantidad, limite])
        reservado = bool(self.env.cr.fetchone())
        self.invalidate_model(['enviados'])
        return reservado

    @api.private
    @api.model
    def _apartar(self, hora, cantidad, limite):
        """``_reservar`` y, si cupo, lo CONFIRMA (COMMIT de verdad fuera de pruebas) antes de que quien llama envíe: el
        lugar es su propia escritura. Devuelve si se pudo. Si no cupo no escribe nada que valga la pena confirmar."""
        if not self._reservar(hora, cantidad, limite):
            return False
        transaccion.confirmar(self.env)
        return True

    @api.private
    @api.model
    def _devolver_tras_fallo(self, hora, cantidad, salio):
        """Un envío que ya había apartado su lugar con ``_apartar`` falló. ROLLBACK de lo que dejó a medias y, si
        ``salio()`` (se llama DESPUÉS del rollback) dice que el mensaje no quedó en la base, devuelve el lugar. Si
        quedó, el lugar sigue gastado. Nunca lanza: si algo falla aquí se anota y el lugar queda gastado (de más es
        mejor que pasarse del límite)."""
        transaccion.deshacer(self.env)
        try:
            if not salio():
                self._liberar(hora, cantidad)
            transaccion.confirmar(self.env)
        except Exception:   # noqa: BLE001 — el error de verdad es el del envío, que quien llama vuelve a lanzar
            _logger.exception('Zona de Ataque: no pude devolver el lugar de la hora %s tras un envío fallido; queda '
                              'gastado.', hora)

    @api.private
    @api.model
    def _liberar(self, hora, cantidad):
        """Devuelve lugares apartados que al final no se usaron (un envío repetido, por ejemplo)."""
        self.env.cr.execute(
            """UPDATE dcasa_za_cupo SET enviados = GREATEST(enviados - %s, 0), write_date = NOW() AT TIME ZONE 'UTC'
                WHERE hora = %s""", [cantidad, hora])
        self.invalidate_model(['enviados'])
