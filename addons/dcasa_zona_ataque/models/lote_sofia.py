"""Sofía arma la lista del envío masivo cada mañana.

El gancho ``_despues_de_la_manana`` (``dcasa_sofia/models/manana.py``) corre una vez, justo después de la revisión de la
mañana: aquí se arma, para cada persona de la Zona, la lista en BORRADOR de los clientes nuevos a los que hoy se les
puede escribir. Sofía NO envía nada: la lista espera a que la persona la revise y la apruebe ella sola
(``lote_api.py``).
"""
import logging

from odoo import api, models
from odoo.service.model import PG_CONCURRENCY_EXCEPTIONS_TO_RETRY

_logger = logging.getLogger(__name__)


class SofiaLote(models.AbstractModel):
    _inherit = 'dcasa.sofia'

    @api.model
    def _despues_de_la_manana(self, corrida):
        super()._despues_de_la_manana(corrida)
        Caso = self.env['dcasa.za.caso']
        if not Caso._za_envio_masivo_encendido():
            # Apagado (decisión del dueño, 2026-12-18): no se arma nada y las listas en borrador que quedaron se
            # descartan, para que ninguna espere aprobación.
            viejas = self.env['dcasa.za.lote'].sudo().search([('estado', '=', 'borrador')])
            if viejas:
                viejas.linea_ids.filtered(lambda lin: lin.estado == 'borrador').write({'estado': 'quitada'})
                viejas.write({'estado': 'descartado'})
                _logger.info('Zona de Ataque: envío masivo apagado; se descartaron %s listas en borrador.', len(viejas))
            return
        lotes = self.env['dcasa.za.lote'].sudo()._armar(origen='sofia', corrida=corrida)
        for lote in lotes:
            _logger.info('Zona de Ataque: Sofía armó la lista del envío masivo %s (%s clientes).', lote.id,
                         len(lote.linea_ids))
        self._za_avisar_las_listas(lotes)

    @api.model
    def _za_avisar_las_listas(self, lotes):
        """Le avisa por Telegram a la persona de cada lista que Sofía le armó (un aviso por lista). Es un extra: nunca
        hace fallar la corrida de Sofía."""
        for lote in lotes:
            try:
                clientes = len(lote.linea_ids.filtered(lambda lin: lin.estado == 'borrador'))
                if not clientes:
                    continue
                cuantos = self.env._('1 cliente nuevo por revisar') if clientes == 1 else self.env._(
                    '%s clientes nuevos por revisar', clientes)
                texto = self.env._('☀️ Sofía te armó la lista de hoy: %(cuantos)s. Nada sale hasta que la apruebes tú. '
                                   'Ábrela en CRM › Zona de Ataque › Envío masivo.', cuantos=cuantos)
                self.env['dcasa.za.caso']._za_avisar_a(lote.persona_id or self.env['res.users']._za_personas(), texto)
            except PG_CONCURRENCY_EXCEPTIONS_TO_RETRY:
                raise
            except Exception:   # noqa: BLE001 — el aviso es un extra
                _logger.warning('Zona de Ataque: no se pudo avisar de la lista %s.', lote.id, exc_info=True)
