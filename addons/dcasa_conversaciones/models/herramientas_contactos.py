"""Brian lee los grupos de contactos y las olas de invitación (2026-12-12, docs/CONTACTOS_LIMPIEZA.md).

Solo cifras, solo Gerencia y administradores, de solo lectura: ni nombres, ni celulares, ni correos. No prepara olas, no
las deshace y no envía nada (eso se hace en la pantalla, con el clic de una persona).
"""
from odoo import models
from odoo.addons.dcasa_brian.models import herramientas_comun as c
from odoo.addons.dcasa_brian.models.registro import herramienta

from .contacto_grupos import GRUPOS

GERENCIA_O_ADMIN = (('sales_team.group_sale_manager', 'base.group_system'),)
NOMBRES = dict(GRUPOS)
MAX_OLAS = 5


class BrianHerramientasContactos(models.AbstractModel):
    _inherit = 'brian.herramientas'

    @herramienta(
        nombre='grupos_de_contactos',
        descripcion='Cuántos contactos hay en cada grupo (compró, cotizó, solo escribió, sin contacto real), cuántos '
                    'son socios o «No contactar», cuántos entrarían a una ola de invitación y las últimas olas. Solo '
                    'cifras; no envía nada.',
        nivel='lectura', categoria='clientes', grupos=GERENCIA_O_ADMIN,
        ejemplos=['¿cuántos contactos compraron y cuántos solo escribieron?',
                  '¿cuántos contactos tenemos que no son socios?', '¿qué olas de invitación hay preparadas?',
                  '¿cuántos están en «No contactar»?'],
    )
    def _h_grupos_de_contactos(self):
        filas = self.env['dcasa.contacto.tablero'].search([])
        grupos = {}
        for fila in filas:
            grupos[NOMBRES.get(fila.grupo, 'Todas las fichas')] = {
                'fichas': fila.total, 'ya_son_socios': fila.socios, 'no_son_socios': fila.no_socios,
                'con_puntos_sin_reclamar': fila.sin_reclamar,
                'no_contactar': fila.no_contactar, 'con_celular': fila.con_celular, 'con_correo': fila.con_correo,
                'ya_en_una_ola': fila.invitados, 'disponibles_para_invitar': fila.disponibles,
            }
        olas = self.env['dcasa.invitacion.ola'].search([], limit=MAX_OLAS)
        return {
            'grupos': grupos,
            'calculado': filas[:1].calculado_en or 'todavía no se ha calculado: «Recalcular ahora» en Grupos '
                                                   'de contactos',
            'ultimas_olas': [{
                'ola': ola.name, 'estado': dict(ola._fields['estado'].selection)[ola.estado],
                'fichas': ola.cantidad, 'compraron': ola.cantidad_compro, 'cotizaron': ola.cantidad_cotizo,
                'solo_escribieron': ola.cantidad_escribio, 'siguen_invitables_hoy': ola.invitables,
                'preparada': c.fecha(ola.create_date.date()) if ola.create_date else None,
            } for ola in olas],
            'importante': 'Una ola solo MARCA fichas: no se ha enviado ningún mensaje ni correo. Enviar la invitación '
                          '(canal y texto) es otra decisión del dueño. Nunca entran «No contactar», socios ni quien ya '
                          'está en otra ola.',
        }
