"""Sofía arma la lista del envío masivo cada mañana.

El gancho ``_despues_de_la_manana`` (``dcasa_sofia/models/manana.py``) corre una vez, justo después de la revisión de la
mañana: aquí se arma, para cada persona de la Zona, la lista en BORRADOR de los clientes nuevos a los que hoy se les
puede escribir. Sofía NO envía nada: la lista espera a que la persona la revise y la apruebe ella sola
(``lote_api.py``).
"""
import logging

from odoo import api, models

_logger = logging.getLogger(__name__)


class SofiaLote(models.AbstractModel):
    _inherit = 'dcasa.sofia'

    @api.model
    def _despues_de_la_manana(self, corrida):
        super()._despues_de_la_manana(corrida)
        lotes = self.env['dcasa.za.lote'].sudo()._armar(origen='sofia', corrida=corrida)
        for lote in lotes:
            _logger.info('Zona de Ataque: Sofía armó la lista del envío masivo %s (%s clientes).', lote.id,
                         len(lote.linea_ids))
