"""Los interruptores de los avisos por Telegram a la gente de la Zona (pedido del dueño, 2026-12-15).

«Las personas de la Zona de Ataque que tengan vinculado su Telegram tienen que recibir la notificación de todo lo de la
web: si alguien compró por la web y hay que coordinar; si hay un paquete pendiente por mucho tiempo; todo lo que tenga
que ver con la Zona de Ataque.»

Tres avisos, cada uno con su interruptor en los Ajustes de la Zona (solo Gerencia y administración los cambian: el
permiso de escribir los Ajustes ya es solo de ellos):

* ``aviso_compra_web``: una compra web pagada que hay que coordinar (``avisos_web.py``). ENCENDIDO de fábrica: es lo que
  pidió el dueño y solo le escribe al equipo, nunca a un cliente.
* ``aviso_entrega_atrasada`` + ``horas_entrega_atrasada``: una compra web pagada cuya entrega no ha salido después de
  esas horas (``avisos_web.py``). ENCENDIDO de fábrica, por lo mismo. Las 48 horas son una PROPUESTA (no una cifra del
  dueño): el sitio le dice al cliente «máximo 1 o 2 días» para domicilio, así que a las 48 horas ya se pasó lo
  prometido. El dueño la cambia aquí.
* ``aviso_caliente`` + ``horas_caliente_sin_atender``: un caso CALIENTE de la Zona que su persona no ha tocado en esas
  horas (``caso_caliente.py``). ENCENDIDO de fábrica: un cliente caliente es dinero que se enfría; avisa una sola vez
  por cada rato sin atender, en horario laboral y con la Zona sin pausar. Las 3 horas son una PROPUESTA.

Ninguno escribe a un cliente, ninguno cuelga de una compra ni de un pago (los manda un cron aparte) y, si Telegram
falla, se anota en el registro y no pasa nada más.
"""
from odoo import api, fields, models
from odoo.exceptions import ValidationError

# Propuestas (no cifras del dueño): ver arriba.
HORAS_ENTREGA_DE_FABRICA = 48.0
HORAS_CALIENTE_DE_FABRICA = 3.0
MAX_HORAS_AVISO = 24.0 * 30


class ZaAjustesAvisos(models.Model):
    _inherit = 'dcasa.za.ajustes'

    aviso_compra_web = fields.Boolean(
        'Telegram: compra web pagada', default=True, tracking=True,
        help='Cada compra de la tienda web ya pagada le llega por Telegram a las personas de la Zona que tienen su '
             'Telegram vinculado, una sola vez por compra: quién (solo el nombre), el pedido, el monto, la ciudad, si '
             'lleva flete hasta la transportista y si el cliente ya escribió por WhatsApp para coordinar. Encendido '
             'de fábrica.')
    aviso_entrega_atrasada = fields.Boolean(
        'Telegram: entrega web que no sale', default=True, tracking=True,
        help='Una compra web pagada cuya entrega (o retiro) todavía no sale después de las horas de abajo: le llega '
             'por Telegram a las personas de la Zona, a lo sumo una vez al día por compra y durante 30 días. '
             'Encendido de fábrica.')
    horas_entrega_atrasada = fields.Float(
        'Horas para avisar de una entrega web que no sale', default=HORAS_ENTREGA_DE_FABRICA, tracking=True,
        help='Desde que se confirmó la compra web. 48 de fábrica es una propuesta (lo que el sitio promete para '
             'domicilio es «máximo 1 o 2 días»): cámbiala si el negocio usa otra.')
    aviso_caliente = fields.Boolean(
        'Telegram: caso caliente sin atender', default=True, tracking=True,
        help='Un caso CALIENTE de la Zona que su persona no ha tocado en las horas de abajo: le llega a esa persona '
             'por Telegram (con una línea por cliente), una sola vez por cada rato sin atender, en horario laboral y '
             'con la Zona sin pausar. Encendido de fábrica.')
    horas_caliente_sin_atender = fields.Float(
        'Horas para avisar de un caso caliente sin atender', default=HORAS_CALIENTE_DE_FABRICA, tracking=True,
        help='3 de fábrica es una propuesta: un cliente caliente no debería esperar más que eso.')

    @api.constrains('horas_entrega_atrasada', 'horas_caliente_sin_atender')
    def _check_horas_de_los_avisos(self):
        for ajustes in self:
            for horas in (ajustes.horas_entrega_atrasada, ajustes.horas_caliente_sin_atender):
                if not 1 <= horas <= MAX_HORAS_AVISO:
                    raise ValidationError(self.env._(
                        'Las horas de los avisos por Telegram van de 1 a %s. Para no avisar, apaga su casilla.',
                        int(MAX_HORAS_AVISO)))

    @api.private
    def _za_personas_con_telegram(self):
        """Las personas de verdad de la Zona (no los agentes de IA ni el usuario de Juan) que tienen su Telegram
        vinculado y activo. Vacío si nadie."""
        personas = self.env['res.users']._za_personas().filtered(lambda u: u._za_es_persona_real())
        if not personas:
            return personas
        enlazadas = self.env['brian.telegram.enlace'].sudo().search(
            [('activo', '=', True), ('user_id', 'in', personas.ids)]).user_id
        return personas & enlazadas
