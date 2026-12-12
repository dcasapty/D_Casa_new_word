"""Cada vista previa pedida: para los topes, el gasto del mes y el registro del administrador. Nunca la foto.

Una fila = la hora, el producto, en qué terminó (lista cerrada), el costo en USD, y tres huellas (de la sesión, de la
conexión y de la cuenta, hechas con la sal del día de «Busca con una foto»; se borran al día siguiente). Las filas se
borran a los 90 días. Solo el servidor escribe aquí.
"""
from datetime import timedelta

from odoo import api, fields, models

RESULTADOS = [
    ('reservado', 'En curso'),
    ('listo', 'Se mostró'),
    ('no_fiel', 'No pasó la revisión de la imagen'),
    ('rechazada', 'La foto no servía'),
    ('falla', 'Falló (proveedor, tiempo o sin conexión)'),
]
HUELLAS_HORAS = 24
GUARDAR_DIAS = 90


class DcasaCuartoUso(models.Model):
    _name = 'dcasa.cuarto.uso'
    _description = 'Previsualiza tu cuarto: vistas previas pedidas (sin la foto)'
    _order = 'fecha desc, id desc'
    _log_access = False

    fecha = fields.Datetime('Cuándo', required=True, default=fields.Datetime.now, index=True, readonly=True)
    producto_id = fields.Many2one('product.template', 'Producto', ondelete='set null', readonly=True, index=True)
    token = fields.Char('Clave de la vista', index=True, readonly=True)
    resultado = fields.Selection(RESULTADOS, 'En qué terminó', required=True, default='reservado', readonly=True)
    motivo = fields.Char('Por qué', readonly=True, help='Una causa de lista cerrada (nunca texto del cliente).')
    intentos = fields.Integer('Intentos con la IA', default=0, readonly=True)
    costo_usd = fields.Float('Costo (USD)', digits=(12, 4), default=0.0, readonly=True)
    proveedor = fields.Char('Proveedor de IA', readonly=True)
    clics_comprar = fields.Integer('Tocó «Agregar al carrito»', default=0, readonly=True)
    clics_whatsapp = fields.Integer('Tocó «WhatsApp»', default=0, readonly=True)
    huella_visitante = fields.Char(index=True, readonly=True)
    huella_conexion = fields.Char(index=True, readonly=True)
    huella_usuario = fields.Char(index=True, readonly=True)

    _token_unico = models.Constraint('UNIQUE(token)', 'Esa clave de vista ya existe.')

    @api.model
    def _cron_limpiar(self):
        """Borra las huellas de más de un día y las filas de más de 90 días."""
        ahora = fields.Datetime.now()
        viejas = self.sudo().search([
            ('fecha', '<', ahora - timedelta(hours=HUELLAS_HORAS)),
            '|', '|', ('huella_visitante', '!=', False), ('huella_conexion', '!=', False),
            ('huella_usuario', '!=', False)])
        viejas.write({'huella_visitante': False, 'huella_conexion': False, 'huella_usuario': False})
        self.sudo().search([('fecha', '<', ahora - timedelta(days=GUARDAR_DIAS))]).unlink()
        return True
