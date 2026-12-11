"""La firma de la Zona de Ataque queda en «Hillary» (pedido de la dueña, 2026-12-10: los mensajes salían firmados por
la vendedora original del cliente: Angel, Yerling, Naylin). Solo si nadie la había puesto; se cambia en Ajustes de la
Zona. Va en una migración y no en un dato: en una base nueva (las pruebas) la firma sigue siendo la de la vendedora
original hasta que alguien la ponga."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['dcasa.za.ajustes']._za_firma_por_omision()
