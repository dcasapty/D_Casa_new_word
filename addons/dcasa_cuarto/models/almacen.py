"""Las fotos del cliente y su resultado, guardadas hasta que se cumple el plazo (24 horas por defecto) y borradas.

Dónde viven:

* **Con R2** (producción y staging): objetos ``visualizador/<clave>/<tipo>`` en el bucket de siempre pero FUERA de los
  adjuntos de Odoo y de las copias de seguridad de la base. Nunca van a ``ir.attachment`` (ahí los objetos de R2 se
  borran a los 45 días, para poder restaurar la base a un punto anterior) ni a la base (cada copia la guardaría 45
  días). La regla de vencimiento del bucket (1 día para ese prefijo, docs/PREVISUALIZAR_CUARTO.md) es la red de
  seguridad; el borrado exacto lo hace ``_cron_borrar_vencidos`` cada hora.
* **Sin R2** (CI y desarrollo): en la tabla de este modelo (``attachment=False``), solo para poder probar.

La fila guarda solo la clave, el tipo, el plazo y dónde está: nunca el nombre de quien subió la foto.
"""
import logging
import os
from datetime import timedelta

from odoo import SUPERUSER_ID, api, fields, models, tools
from odoo.addons.dcasa_adjuntos_r2 import r2

_logger = logging.getLogger(__name__)

PREFIJO = 'visualizador/'
TIPOS = [('antes', 'Foto del cuarto'), ('despues', 'Resultado')]


class DcasaCuartoImagen(models.Model):
    _name = 'dcasa.cuarto.imagen'
    _description = 'Previsualiza tu cuarto: imagen temporal'
    _order = 'id'
    _log_access = False

    uso_id = fields.Many2one('dcasa.cuarto.uso', required=True, ondelete='cascade', index=True)
    tipo = fields.Selection(TIPOS, required=True)
    vence_en = fields.Datetime('Se borra', required=True, index=True)
    mime = fields.Char(required=True, default='image/jpeg')
    donde = fields.Selection([('r2', 'R2'), ('db', 'Base (solo pruebas)')], required=True)
    datos = fields.Binary(attachment=False, help='Solo cuando no hay R2 (CI y desarrollo).')

    _una_por_tipo = models.Constraint('UNIQUE(uso_id, tipo)', 'Ya hay una imagen de ese tipo para esta vista.')

    @api.model
    def _conf_r2(self):
        return r2.configuracion()

    @api.model
    def _permite_db(self):
        """¿Se puede guardar en la base cuando no hay R2? Solo en pruebas y desarrollo: en producción las fotos irían a
        las copias de seguridad (45 días) y romperían la promesa de borrarlas a las 24 horas."""
        return bool(tools.config.get('test_enable')) or os.environ.get('DCASA_CUARTO_PERMITE_DB') == '1'

    @api.model
    def _clave(self, token, tipo):
        return f'{PREFIJO}{token}/{tipo}'

    @api.model
    def _dcasa_guardar(self, uso_id, token, tipo, datos, mime, horas):
        """Guarda (o reemplaza) la imagen de esa vista con su plazo. Devuelve el id de la fila.

        1. La fila se crea en una transacción PROPIA que se confirma enseguida. La vista (``uso_id``) la creó
           ``_reservar`` en otra transacción confirmada DESPUÉS de que empezó la de la petición: en REPEATABLE READ la
           petición no la ve y la llave foránea fallaba (cada vista real terminaba en «Ahora no podemos»; lo encontró
           la prueba de carga del 2026-12-10).
        2. La fila va ANTES que el objeto de R2: si la subida o el proceso se caen, el cron igual sabe qué borrar (antes
           podía quedar un objeto sin fila, auditoría 4). Y la subida va FUERA de la transacción: no tiene una conexión
           a la base abierta mientras R2 tarda.
        """
        conf = self._conf_r2()
        if not conf and not self._permite_db():
            raise RuntimeError('Sin R2 no se guardan fotos de clientes (DCASA_CUARTO_PERMITE_DB: solo desarrollo).')
        with self.env.registry.cursor() as cr:
            propio = self.with_env(api.Environment(cr, SUPERUSER_ID, {}))
            existente = propio.search([('uso_id', '=', uso_id), ('tipo', '=', tipo)])
            if existente:
                existente._dcasa_borrar()
            valores = {'uso_id': uso_id, 'tipo': tipo, 'mime': mime,
                       'vence_en': fields.Datetime.now() + timedelta(hours=horas)}
            if conf:
                valores['donde'] = 'r2'
            else:
                valores.update(donde='db', datos=datos)
            fila = propio.create(valores).id
        if conf:
            try:
                r2.cliente(conf).put_object(Bucket=conf['bucket'], Key=self._clave(token, tipo), Body=datos,
                                            ContentType=mime)
            except Exception:
                self._dcasa_borrar_de(uso_id, tipo)
                raise
        return fila

    @api.model
    def _dcasa_borrar_de(self, uso_id, tipo):
        """Borra ya la imagen de ese tipo de esa vista (R2 y fila), en una transacción propia: la fila la creó otra."""
        with self.env.registry.cursor() as cr:
            self.with_env(api.Environment(cr, SUPERUSER_ID, {})).search(
                [('uso_id', '=', uso_id), ('tipo', '=', tipo)])._dcasa_borrar()

    @api.model
    def _dcasa_existe(self, token, tipo):
        """¿Hay imagen vigente de ese tipo? Sin bajarla de R2 (para pintar una página)."""
        uso = self.env['dcasa.cuarto.uso'].sudo().search([('token', '=', token)], limit=1) if token else None
        return bool(uso) and bool(self.sudo().search_count(
            [('uso_id', '=', uso.id), ('tipo', '=', tipo), ('vence_en', '>', fields.Datetime.now())]))

    @api.model
    def _dcasa_leer(self, token, tipo):
        """``(bytes, mime)`` de esa imagen, o ``None`` si no existe o ya venció (aunque el cron no haya pasado)."""
        uso = self.env['dcasa.cuarto.uso'].sudo().search([('token', '=', token)], limit=1) if token else None
        if not uso:
            return None
        imagen = self.sudo().search([('uso_id', '=', uso.id), ('tipo', '=', tipo),
                                     ('vence_en', '>', fields.Datetime.now())], limit=1)
        if not imagen:
            return None
        if imagen.donde == 'db':
            return (imagen.datos or b''), imagen.mime
        conf = self._conf_r2()
        if not conf:
            return None
        try:
            cuerpo = r2.cliente(conf).get_object(Bucket=conf['bucket'], Key=self._clave(token, tipo))['Body'].read()
        except Exception as error:  # noqa: BLE001 — si R2 no responde, la imagen «no está» (la página lo dice)
            _logger.warning('Previsualiza tu cuarto: no se pudo leer una imagen de R2 (%s).', type(error).__name__)
            return None
        return cuerpo, imagen.mime

    def _dcasa_borrar(self):
        """Borra el objeto de R2 y la fila. Si R2 falla, la fila se queda para el próximo intento del cron."""
        conf = self._conf_r2()
        for imagen in self:
            if imagen.donde == 'r2':
                if not conf:
                    continue
                try:
                    clave = self._clave(imagen.uso_id.token, imagen.tipo)
                    r2.cliente(conf).delete_object(Bucket=conf['bucket'], Key=clave)
                except Exception as error:  # noqa: BLE001
                    _logger.warning('Previsualiza tu cuarto: no se pudo borrar una imagen de R2 (%s); se reintenta.',
                                    type(error).__name__)
                    continue
            imagen.unlink()

    @api.model
    def _cron_borrar_vencidos(self):
        """Cada hora: borra lo que ya cumplió su plazo (la regla del bucket es solo la red de seguridad)."""
        vencidas = self.sudo().search([('vence_en', '<=', fields.Datetime.now())], limit=500)
        vencidas._dcasa_borrar()
        return True
