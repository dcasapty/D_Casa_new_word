"""Los avisos de Telegram a Gerencia: uno por cada venta de la Zona y un resumen cada noche.

Es un extra: NUNCA hace fallar nada (ni una venta ni el cron). Un aviso por venta (``avisada_en`` lo marca antes de
mandarlo: no sale dos veces aunque el cron corra otra vez) y un solo resumen por día de Panamá. Sin Telegram
vinculado, no se manda nada y no pasa nada. Solo cuentan en dólares sin ITBMS y con las devoluciones restadas, como en
la pantalla de resultados."""
import logging
from datetime import timedelta

from odoo import api, fields, models

from . import atribucion_reglas as AR

_logger = logging.getLogger(__name__)

PARAMETRO_RESUMEN = 'dcasa_zona_ataque.resumen_enviado_el'
AVISOS_POR_CORRIDA = 50


def monto(valor):
    return f'${valor:,.2f}'


class ZaAtribucionTelegram(models.Model):
    _inherit = 'dcasa.za.atribucion'

    def _pedir_el_aviso(self):
        """Pide que el cron mande ya el aviso (sin esperar la media hora). Si no se puede, el cron lo manda en su
        turno."""
        try:
            with self.env.cr.savepoint():
                cron = self.env.ref('dcasa_zona_ataque.ir_cron_za_medicion', raise_if_not_found=False)
                if cron:
                    cron.sudo()._trigger()
        except Exception:   # noqa: BLE001 — el aviso es un extra
            _logger.warning('Zona de Ataque: no se pudo pedir el aviso de la venta.', exc_info=True)

    def _texto_del_aviso(self):
        """El mensaje de una venta: cuánto, de quién, por dónde compró y el camino que hizo el cliente."""
        self.ensure_one()
        venta = self.sudo()
        caso = venta.caso_id
        ruta = self.env['dcasa.za.caso']._res_rutas(caso)[caso.id]
        canal = dict(AR.CANALES_DE_COMPRA)[venta.canal_de_compra].lower()
        if venta.comision_estado == 'descartado':
            return '\n'.join([
                self.env._('⚠️ Venta pagada de un caso descartado: %(monto)s (sin ITBMS).',
                           monto=monto(venta.neto_centavos / 100.0)),
                self.env._('%(cliente)s · factura %(factura)s · %(canal)s.', cliente=venta.partner_id.display_name,
                           factura=venta.name or '', canal=canal),
                self.env._('La Zona había descartado este caso: la venta queda como dato y sin comisión. Revísala por '
                           'si hay que reabrir el caso.')])
        camino = ' → '.join([r['nombre'] for r in ruta] + [self.env._('Compró (%s)', canal)])
        lineas = [
            self.env._('🎯 Venta de la Zona de Ataque: %(monto)s (sin ITBMS).',
                       monto=monto(venta.neto_centavos / 100.0)),
            self.env._('%(cliente)s · factura %(factura)s · %(canal)s.', cliente=venta.partner_id.display_name,
                       factura=venta.name or '', canal=canal),
            self.env._('Persona: %(persona)s · %(forma)s.', persona=venta.persona_id.name or self.env._('sin persona'),
                       forma=dict(AR.FORMAS)[venta.forma].lower()),
            self.env._('Camino: %s.', camino),
        ]
        if venta.recupera_cotizacion:
            lineas.append(self.env._('Recuperó una cotización que estaba muerta.'))
        if venta.canal_de_compra == 'web':
            lineas.append(self.env._(
                'Fue por el sitio web: la comisión web no cambia; la Zona queda solo como un dato.'))
        elif venta.comision_estado in ('calculada', 'sin-reparto') and (venta.zona_comision_centavos
                                                                          or venta.zona_bono_centavos):
            lineas.append(self.env._('Comisión de la Zona: %(com)s · bono: %(bono)s.',
                                     com=monto(venta.zona_comision), bono=monto(venta.zona_bono)))
        elif venta.comision_estado == 'sin-reparto':
            lineas.append(self.env._('Se divide con una vendedora y falta el % de reparto: ponlo en las cifras de la '
                                     'comisión.'))
        elif venta.comision_estado == 'sin-reglas':
            lineas.append(self.env._('Todavía no hay cifras de comisión: no se calculó.'))
        return '\n'.join(lineas)

    @api.model
    def _enviar_avisos_pendientes(self):
        """Manda el aviso de cada venta que todavía no lo tiene (de los últimos dos días). Devuelve cuántos mandó."""
        desde = fields.Datetime.now() - timedelta(days=2)
        pendientes = self.sudo().search([
            ('estado', '=', 'activa'), ('avisada_en', '=', False), ('atribuida_en', '>=', desde),
            '|', ('comision_estado', '!=', 'pendiente'),
            ('atribuida_en', '<', fields.Datetime.now() - timedelta(days=1))], order='id', limit=AVISOS_POR_CORRIDA)
        mandados = 0
        for venta in pendientes:
            # Primero se marca (el aviso sale una sola vez); si Telegram falla, la venta no se vuelve a avisar.
            venta.write({'avisada_en': fields.Datetime.now()})
            try:
                with self.env.cr.savepoint():
                    self.env['dcasa.za.ajustes'].obtener()._avisar_a_gerencia(venta._texto_del_aviso())
                    mandados += 1
            except Exception:   # noqa: BLE001 — el aviso es un extra
                _logger.warning('Zona de Ataque: no se pudo avisar la venta %s.', venta.id, exc_info=True)
        return mandados

    # ------------------------------------------------------------------
    # El resumen de la noche
    # ------------------------------------------------------------------

    @api.model
    def _texto_del_resumen(self, dia):
        """El resumen de un día de Panamá: lo vendido, lo que pasó con los clientes y el esfuerzo."""
        Caso = self.env['dcasa.za.caso']
        ventas = Caso._res_ventas(dia, dia)
        cohorte = Caso._res_cohorte(dia, dia)
        esfuerzo = Caso._res_esfuerzo(dia, dia)
        comision = Caso._res_comision(dia, dia)
        neto = sum(ventas.mapped('neto_final_centavos')) / 100.0
        por_canal = {c: sum(ventas.filtered(lambda v, c=c: v.canal_de_compra == c).mapped(
            'neto_final_centavos')) / 100.0 for c, _n in AR.CANALES_DE_COMPRA}
        lineas = [self.env._('🌙 Resumen de la Zona de Ataque · %s', dia.strftime('%d/%m/%Y'))]
        if self.env['dcasa.za.ajustes'].obtener().pausada:
            lineas.append(self.env._('🛑 La Zona está pausada (botón rojo).'))
        lineas.append(self.env._(
            'Ventas: %(n)s por %(monto)s (chat %(chat)s, tienda %(tienda)s, web %(web)s).', n=len(ventas),
            monto=monto(neto), chat=monto(por_canal['chat']), tienda=monto(por_canal['tienda']),
            web=monto(por_canal['web'])))
        recuperado = sum(ventas.filtered('recupera_cotizacion').mapped('neto_final_centavos')) / 100.0
        if recuperado:
            lineas.append(self.env._('Recuperado de cotizaciones muertas: %s.', monto(recuperado)))
        lineas.append(self.env._(
            'Clientes nuevos en la Zona hoy: %(pasados)s · ya se les escribió a %(escribio)s · contestaron '
            '%(respondio)s.', pasados=cohorte['llegaron'], escribio=cohorte['escribio'],
            respondio=cohorte['respondio']))
        horas = esfuerzo['horas_conectada']
        lineas.append(self.env._('Esfuerzo: %(mensajes)s %(m)s · %(horas)s %(h)s conectadas.',
                                 mensajes=esfuerzo['mensajes'],
                                 m=self.env._('mensaje') if esfuerzo['mensajes'] == 1 else self.env._('mensajes'),
                                 horas=f'{horas:g}', h=self.env._('hora') if horas == 1 else self.env._('horas')))
        if comision['reglas']['configurada']:
            lineas.append(self.env._('Comisión devengada hoy: %(hoy)s · pendiente de pagar en total: %(pendiente)s.',
                                     hoy=monto(comision['devengado']), pendiente=monto(comision['pendiente'])))
        return '\n'.join(lineas)

    @api.model
    def _cron_resumen_nocturno(self):
        """Cada noche: manda a Gerencia el resumen del día (una sola vez por día de Panamá y solo si la Zona ya empezó).
        Nunca falla. Devuelve si lo mandó."""
        try:
            with self.env.cr.savepoint():
                hoy = self.env['dcasa.za.caso']._res_hoy()
                Parametro = self.env['ir.config_parameter'].sudo()
                if Parametro.get_param(PARAMETRO_RESUMEN) == fields.Date.to_string(hoy):
                    return False
                if not self.env['dcasa.za.ajustes'].obtener()._inicio_efectivo():
                    return False
                Parametro.set_param(PARAMETRO_RESUMEN, fields.Date.to_string(hoy))
                self.env['dcasa.za.ajustes'].obtener()._avisar_a_gerencia(self._texto_del_resumen(hoy))
                return True
        except Exception:   # noqa: BLE001 — el resumen es un extra
            _logger.warning('Zona de Ataque: no se pudo mandar el resumen de la noche.', exc_info=True)
            return False

