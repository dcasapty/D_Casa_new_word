"""Quién tiene abierta la pantalla de Conversaciones y cuál conversación está viendo (o escribiéndole al cliente).

Sirve para que dos personas no le contesten a la vez al mismo cliente: en la lista y en la cabecera del hilo se ve
«Ana está viendo» o «Ana está escribiendo…». Es un dato de trabajo, no un historial: una fila por persona, que se
reemplaza con cada pulso de su pantalla (cada 20 segundos y mientras teclea) y se borra a las 24 horas.
"""
import logging
from datetime import timedelta

from psycopg2 import IntegrityError

from odoo import api, fields, models

_logger = logging.getLogger(__name__)

# La pantalla avisa cada 20 s; con 50 s de margen aguanta un pulso perdido sin parpadear.
VIVA_SEGUNDOS = 50
# «Escribiendo» dura lo que se tarda en pedir el siguiente aviso al teclear (la pantalla avisa cada 4 s).
ESCRIBIENDO_SEGUNDOS = 8
# Un pulso que no cambia nada y llega a menos de esto del anterior (dos pestañas de la misma persona, un doble disparo
# al abrir la pantalla) no vuelve a escribir en la base: con 20 s entre pulsos de cada pantalla, nunca recorta un pulso
# de verdad, y 10 s son mucho menos que los 50 de ``VIVA_SEGUNDOS``.
ESCRITURA_MINIMA_SEGUNDOS = 10
CANAL_BUS = 'dcasa_conversaciones/evento'


class DcasaPresencia(models.Model):
    _name = 'dcasa.presencia'
    _description = 'Quién está viendo qué conversación'

    usuario_id = fields.Many2one('res.users', required=True, ondelete='cascade', readonly=True)
    conversacion_id = fields.Many2one('dcasa.conversacion', ondelete='cascade', index='btree_not_null', readonly=True)
    visto_en = fields.Datetime('Último pulso', required=True, readonly=True)
    escribe_hasta = fields.Datetime('Escribiendo hasta', readonly=True)

    _usuario_unico = models.Constraint('UNIQUE(usuario_id)', 'Cada persona tiene una sola presencia.')

    @api.model
    def _pulso(self, usuario, conversacion, escribiendo):
        """Anota que ``usuario`` tiene abierta ``conversacion`` (o ninguna) y avisa a las demás pantallas.

        Solo avisa si algo cambió para las demás: otra conversación, empezó o dejó de escribir, o volvió después de
        desaparecer. Devuelve el mapa de quienes están ahora (menos ``usuario``): así cada pulso también refresca lo que
        ve esa pantalla, aunque se haya perdido un aviso.
        """
        ahora = fields.Datetime.now()
        fila = self.sudo().search([('usuario_id', '=', usuario.id)], limit=1)
        anterior = fila.conversacion_id.id or None
        # Lo que las demás pantallas ya saben de esta persona: si el pulso no cambia nada de eso, no se les avisa (cada
        # pantalla refresca el mapa completo con su propio pulso). Antes cada pulso, cada 20 s, avisaba a TODO el equipo
        # de ventas aunque nada cambiara (incidente 9, 2026-12-08: era lo que más servidor gastaba de la pantalla).
        ya_sabian = bool(fila) and fila.visto_en >= ahora - timedelta(seconds=VIVA_SEGUNDOS)
        escribia = bool(fila.escribe_hasta) if fila else False
        escribe = bool(escribiendo and conversacion)
        sin_cambios = ya_sabian and anterior == (conversacion.id or None) and not escribe and not escribia
        if sin_cambios and fila.visto_en >= ahora - timedelta(seconds=ESCRITURA_MINIMA_SEGUNDOS):
            # Nada cambió y el pulso anterior es de hace nada: ni se escribe ni se avisa (solo se devuelve el mapa).
            return self._mapa(excepto=usuario, para=usuario)
        valores = {
            'conversacion_id': conversacion.id or False, 'visto_en': ahora,
            'escribe_hasta': ahora + timedelta(seconds=ESCRIBIENDO_SEGUNDOS) if escribe else False,
        }
        if fila:
            fila.write(valores)
        else:
            try:
                with self.env.cr.savepoint():
                    self.sudo().create({'usuario_id': usuario.id, **valores})
            except IntegrityError:   # otra pestaña de la misma persona se adelantó
                self.sudo().search([('usuario_id', '=', usuario.id)], limit=1).write(valores)
        if not sin_cambios:
            self._avisar(usuario, conversacion.id or None, anterior, escribe)
        return self._mapa(excepto=usuario, para=usuario)

    @api.model
    def _avisar(self, usuario, conversacion_id, anterior, escribiendo):
        """Por el bus, a las demás pantallas, solo ids (jamás texto). Un fallo aquí no importa. Una conversación que
        una pantalla no puede ver en vivo (``_usuarios_que_ven_en_vivo``) no le llega: ni su id ni quién la tiene
        abierta."""
        try:
            with self.env.cr.savepoint():
                Conversacion = self.env['dcasa.conversacion']
                otras = Conversacion._usuarios_del_panel() - usuario
                ven = {}
                for id_ in {conversacion_id, anterior} - {None, False}:
                    chat = Conversacion.sudo().browse(id_).exists()
                    ven[id_] = chat._usuarios_que_ven_en_vivo(otras) if chat else otras
                for otra in otras:
                    actual = conversacion_id if conversacion_id and otra in ven[conversacion_id] else None
                    antes = anterior if anterior and otra in ven[anterior] else None
                    if (conversacion_id or anterior) and not (actual or antes):
                        continue   # lo único que pasó es en una conversación que esta pantalla no ve
                    otra._bus_send(CANAL_BUS, {'evento': 'presencia', 'usuario_id': usuario.id,
                                               'conversacion_id': actual, 'anterior': antes,
                                               'escribiendo': escribiendo and bool(actual)})
        except Exception:   # noqa: BLE001 — es un extra de la pantalla
            _logger.exception('Juan: no se pudo avisar la presencia')

    @api.model
    def _mapa(self, excepto=None, para=None):
        """``{conversacion_id: [{usuario_id, escribiendo}]}`` de quienes dieron un pulso hace poco. ``para``: quien
        lo pide (solo ve las conversaciones que puede ver en vivo)."""
        ahora = fields.Datetime.now()
        dominio = [('conversacion_id', '!=', False), ('visto_en', '>=', ahora - timedelta(seconds=VIVA_SEGUNDOS))]
        if excepto:
            dominio.append(('usuario_id', '!=', excepto.id))
        mapa = {}
        for fila in self.sudo().search(dominio, order='visto_en desc'):
            mapa.setdefault(fila.conversacion_id.id, []).append({
                'usuario_id': fila.usuario_id.id,
                'escribiendo': bool(fila.escribe_hasta and fila.escribe_hasta > ahora),
            })
        if para is not None and mapa:
            Conversacion = self.env['dcasa.conversacion']
            todos = Conversacion._usuarios_del_panel()
            for chat in Conversacion.sudo().browse(list(mapa)).exists():
                if para not in chat._usuarios_que_ven_en_vivo(todos):
                    del mapa[chat.id]
        return mapa

    @api.model
    def _limpiar(self):
        """Borra lo que lleva más de un día sin pulso (cada 5 minutos, con el mantenimiento)."""
        viejas = self.sudo().search([('visto_en', '<', fields.Datetime.now() - timedelta(hours=24))])
        viejas.unlink()
        return len(viejas)
