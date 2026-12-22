"""El cálculo de la comisión de una venta atribuida y su asiento en el libro de la Zona (``comision_libro.py``).

* Corre DENTRO DE UN SAVEPOINT justo después de la atribución: un error o cualquier cosa rara NUNCA hace fallar una
  venta (la regla de CLAUDE.md para las comisiones). Lo que no se pudo calcular queda «por calcular» y el cron lo
  reintenta.
* Las cifras son las de la VERSIÓN QUE REGÍA al pagarse (``dcasa.za.comision.reglas``): nunca retroactiva. Se guardan en
  ``calculo`` y una devolución las usa tal cual (lo ya acreditado no se recalcula con cifras nuevas).
* Una devolución o una venta que se deshace resta con ASIENTOS CONTRARIOS por la diferencia (idempotente: correrlo dos
  veces no asienta nada nuevo).
* La base es ``_comision_base_centavos``: la venta neta sin ITBMS, sin el envío cuando ya no cuenta (decisión del
  dueño, 2026-12-12; ``dcasa.envio.regla``) y con las devoluciones restadas. Antes de esa fecha, y sin regla, es
  exactamente lo que era: ``neto_final_centavos``.
* La comisión de la Zona es ADITIVA (decisión del dueño, 2026-12-12): no se le quita nada a la vendedora. Este módulo NO
  toca ``dcasa.vend.movimiento`` (sus puntos), su bono por meta ni la comisión del sitio web, y ya no calcula «lo que
  le queda a la vendedora» (``vendedora_parte_centavos`` queda en cero)."""
import logging
from datetime import timedelta

from odoo import api, fields, models

from . import comision_reglas as CR

_logger = logging.getLogger(__name__)

COMPONENTES = ('comision', 'bono')


class ZaAtribucionComision(models.Model):
    _inherit = 'dcasa.za.atribucion'

    @api.model
    def _cuando_rige(self, venta):
        """El momento con que se miran las cifras: cuando el sistema registró el cobro que completó la venta. Una
        versión que Gerencia guarda después de ese cobro nunca lo toca."""
        return venta.cobrada_en or fields.Datetime.now()

    def _calcular_comision_segura(self):
        """Calcula y asienta la comisión sin que nada pueda tumbar a quien llama (el cobro de una factura)."""
        for venta in self:
            try:
                with self.env.cr.savepoint():
                    venta._calcular_comision()
            except Exception:   # noqa: BLE001 — una comisión nunca hace fallar una venta
                _logger.exception('Zona de Ataque: no se pudo calcular la comisión de la venta atribuida %s', venta.id)

    def _calcular_comision(self):
        """La comisión por primera vez: busca las cifras de ese día, las congela en la venta y asienta lo que toca."""
        self.ensure_one()
        venta = self.sudo()
        if venta.comision_estado != 'pendiente' or venta.estado != 'activa':
            return False
        self.env.cr.execute('SELECT id FROM dcasa_za_atribucion WHERE id = %s FOR UPDATE', [venta.id])
        venta.invalidate_recordset(['comision_estado', 'estado'])
        if venta.comision_estado != 'pendiente':
            return False
        if venta.caso_id.etapa == 'perdido' and venta.motivo in (False, 'mensaje'):
            # La venta se pagó de un caso que la Zona ya había descartado: queda como dato, sin comisión ni bono (salvo
            # que la venta sea suya: la cotizó o es la vendedora, ``atribucion_propia.py``).
            # Gerencia la ve marcada (y recibe el aviso de la venta) por si hay que reabrir el caso.
            venta.write({'comision_estado': 'descartado'})
            return True
        reglas = self.env['dcasa.za.comision.reglas']._reglas_de(self._cuando_rige(venta))
        base = venta._comision_base_centavos()
        resultado = CR.calcular(base, venta.canal_de_compra, reglas)
        estado = resultado['resultado']
        if estado == 'calculada' and not venta.persona_id:
            estado = 'sin-persona'
        venta.write({
            'comision_estado': estado,
            'calculo': {'version': reglas['numero'], 'version_id': reglas['id'], 'reglas': {
                k: reglas[k] for k in CR.LLAVES_DE_REGLAS}, 'canal': venta.canal_de_compra, 'resultado': resultado,
                # Cómo se armó la base (para la contadora): el envío que no contó ya viene restado de ``base``.
                'base': {'neto': venta.neto_centavos, 'envio_fuera': venta.envio_centavos,
                         'devuelto': venta.devuelto_centavos, 'devuelto_envio': venta.devuelto_envio_centavos,
                         'comision': base}}})
        if estado == 'calculada':
            venta._asentar_diferencias(self.env._('Venta %s', venta.name))
        return True

    def _ajustar_comision(self, motivo, anulada=False):
        """Pone el libro al día con lo que la venta vale ahora (una devolución parcial o una anulación) con asientos
        contrarios por la diferencia. Usa las cifras congeladas al pagarse."""
        self.ensure_one()
        venta = self.sudo()
        calculo = venta.calculo or {}
        if venta.comision_estado in ('pendiente', 'web', 'sin-reglas', 'descartado', 'sin-mensaje') or not calculo:
            return
        reglas = calculo.get('reglas') or {}
        if anulada:
            objetivo = {'zona': 0, 'bono': 0}   # anular = devolver todo lo acreditado, con cualquier cifra
        elif 'tienda_pct' in reglas:
            objetivo = CR.calcular(venta._comision_base_centavos(), calculo.get('canal') or venta.canal_de_compra,
                                   reglas)
        else:
            # Una venta calculada con el reparto de antes del 2026-12-12 (no hay ninguna en producción: nadie puso
            # cifras): no se recalcula con la fórmula nueva; se avisa para que Gerencia la ajuste a mano.
            _logger.warning('Zona de Ataque: la venta %s se calculó con el reparto anterior; ajústala a mano.',
                            venta.id)
            return
        venta._asentar_diferencias(motivo, objetivo=objetivo)

    def _asentar_diferencias(self, motivo, objetivo=None):
        """Compara lo que el libro lleva de esta venta, por parte (comisión y bono), con lo que debería llevar y
        asienta la diferencia: la primera vez, el asiento de la comisión; si debe bajar, un reverso con motivo. Lo que
        ya está bien no se toca (correrlo otra vez no asienta nada)."""
        self.ensure_one()
        venta = self.sudo()
        Libro = self.env['dcasa.za.comision.movimiento'].sudo()
        calculo = venta.calculo or {}
        if objetivo is None:
            objetivo = (calculo.get('resultado') or {})
        persona = venta.persona_id
        if not persona:
            return []
        deberia = {'comision': objetivo.get('zona', 0), 'bono': objetivo.get('bono', 0)}
        canal = calculo.get('canal') or venta.canal_de_compra
        anotados = []
        for componente in COMPONENTES:
            propios = Libro.search([('atribucion_id', '=', venta.id), ('componente', '=', componente)])
            lleva = sum(propios.mapped('centavos'))
            diferencia = deberia[componente] - lleva
            if not diferencia:
                continue
            comun = {'atribucion_id': venta.id, 'caso_id': venta.caso_id.id, 'componente': componente,
                     'version_id': calculo.get('version_id') or False}
            if diferencia > 0:
                if lleva:
                    # Sube después de bajar: se deshizo una devolución. Se anota como ajuste, con su motivo.
                    anotados.append(Libro._asentar(persona, 'ajuste', diferencia, 'sistema', motivo=motivo, **comun))
                    continue
                tipo = 'bono' if componente == 'bono' else ('tienda' if canal == 'tienda' else 'comision')
                texto = self.env._('Bono por meta de la venta %s', venta.name) if componente == 'bono' else motivo
                anotados.append(Libro._asentar(persona, tipo, diferencia, 'sistema', motivo=texto, **comun))
            else:
                original = propios.filtered(lambda a: a.tipo != 'reverso').sorted('id')[:1]
                anotados.append(Libro._asentar(persona, 'reverso', diferencia, 'sistema', motivo=motivo,
                                               de_id=original.id or False, **comun))
        return anotados

    @api.model
    def _calcular_pendientes(self):
        """Las ventas que quedaron «por calcular» (algo falló al pagarse): se reintentan, cada una en su savepoint."""
        desde = fields.Datetime.now() - timedelta(days=30)
        hechas = 0
        for venta in self.sudo().search([('comision_estado', '=', 'pendiente'), ('estado', '=', 'activa'),
                                         ('atribuida_en', '>=', desde)], limit=100):
            try:
                with self.env.cr.savepoint():
                    hechas += 1 if venta._calcular_comision() else 0
            except Exception:   # noqa: BLE001
                _logger.exception('Zona de Ataque: sigue sin poder calcularse la venta atribuida %s', venta.id)
        return hechas
