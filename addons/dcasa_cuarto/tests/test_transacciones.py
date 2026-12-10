"""Con transacciones de verdad (sin ``registry_enter_test_mode``), como en el servidor.

En las demás pruebas todas las transacciones son una sola, y por eso no se vio que la foto no se podía guardar: la
vista la crea ``_reservar`` en una transacción propia, confirmada después de que empezó la de la petición; en
REPEATABLE READ la petición no la ve y la llave foránea fallaba. Lo encontró la prueba de carga del 2026-12-10."""
import secrets

from odoo import SUPERUSER_ID, api
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestTransaccionesReales(TransactionCase):

    def test_la_foto_se_guarda_aunque_la_vista_nazca_despues_de_empezar_la_peticion(self):
        registro = self.registry
        token = secrets.token_urlsafe(16)
        ids = {}
        try:
            with registro.cursor() as cr_peticion:
                cr_peticion.execute('SELECT 1')   # la petición ya empezó: su foto de la base es de antes de la reserva
                with registro.cursor() as cr_reserva:
                    env = api.Environment(cr_reserva, SUPERUSER_ID, {})
                    producto = env['product.template'].create({'name': 'CAMA TRANSACCION REAL'})
                    uso = env['dcasa.cuarto.uso'].create({'producto_id': producto.id, 'token': token,
                                                          'proveedor': 'muse'})
                    ids = {'producto': producto.id, 'uso': uso.id}
                env = api.Environment(cr_peticion, SUPERUSER_ID, {})
                imagen_id = env['dcasa.cuarto.imagen']._dcasa_guardar(
                    ids['uso'], token, 'antes', b'\xff\xd8\xff\xd9', 'image/jpeg', 24)
                cr_peticion.rollback()
            with registro.cursor() as cr:
                cr.execute('SELECT uso_id FROM dcasa_cuarto_imagen WHERE id = %s', [imagen_id])
                self.assertEqual(cr.fetchone(), (ids['uso'],), 'la foto quedó guardada aunque la petición se deshaga')
        finally:
            with registro.cursor() as cr:
                if ids:
                    cr.execute('DELETE FROM dcasa_cuarto_imagen WHERE uso_id = %s', [ids['uso']])
                    cr.execute('DELETE FROM dcasa_cuarto_uso WHERE id = %s', [ids['uso']])
                    api.Environment(cr, SUPERUSER_ID, {})['product.template'].browse(ids['producto']).unlink()
