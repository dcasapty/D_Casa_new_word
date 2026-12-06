"""El cupo de cada hora: cuántos mensajes de la ráfaga y del envío masivo salieron (o están apartados) en esa hora de
Panamá.

Es el candado de base del límite por hora (``dcasa.za.ajustes.rafaga_por_hora``): dos clics a la vez, o una ráfaga y una
aprobación a la vez, no se pasan del tope. Reservar un lugar es UN solo ``UPDATE`` con la condición «si todavía
cabe»: la base lo hace de uno en uno (una segunda petición espera a la primera y Odoo la repite sola si chocan), así
que no hace falta contar por aparte. Un lugar reservado dentro de un ``savepoint`` se devuelve solo si el envío falla.

Las filas no las toca nadie por RPC: solo Gerencia las lee y se escriben con SQL desde aquí.
"""
from odoo import api, fields, models

from . import rafaga_reglas as RR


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
    def _liberar(self, hora, cantidad):
        """Devuelve lugares apartados que al final no se usaron (un envío repetido, por ejemplo)."""
        self.env.cr.execute(
            """UPDATE dcasa_za_cupo SET enviados = GREATEST(enviados - %s, 0), write_date = NOW() AT TIME ZONE 'UTC'
                WHERE hora = %s""", [cantidad, hora])
        self.invalidate_model(['enviados'])
