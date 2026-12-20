"""Los ajustes del piloto de plantillas de la API oficial y su freno de dinero (docs/JUAN_CANALES.md, «Plantillas»).

Todo sale APAGADO de fábrica. El gasto del mes NO se guarda en ninguna columna: se calcula cada vez de los mensajes
de plantilla que salieron (``dcasa.mensaje.plantilla_id``), así que nadie puede «editar el saldo». Al llegar al tope
no sale nada más hasta el mes siguiente (el mes de Panamá) y se avisa UNA vez al mes a Gerencia y a la Zona, con el
mismo aviso (Telegram o tarea de Odoo) de la caída del WhatsApp de seguimiento."""
import logging
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from . import horario as H

_logger = logging.getLogger(__name__)

# El valor de la dueña (2026-12-11): «tope de US$75 al mes». Es el valor de fábrica; Gerencia lo cambia en Ajustes.
TOPE_MENSUAL_USD = 3000.0   # decisión del dueño, 2026-12-20 (antes US$75)
# El de tablas de terceros para una plantilla de marketing: un ESTIMADO, a confirmar en la tarifa de Meta (nunca un
# dato de
# Meta). Va como ajuste editable y rotulado así.
PRECIO_ESTIMADO_USD = 0.13   # 2026-12-20: Meta facturó entre US$0.12 y 0.14 por plantilla (antes 0.085)
# «Sigue si deja 3 ventas o más al mes; si no, se apaga» (decisión de la dueña, 2026-12-11).
VENTAS_MINIMAS_AL_MES = 3
RESUMEN_DE_LA_TAREA_TOPE = 'Plantillas del WhatsApp oficial: se llegó al tope del mes'


class JuanAjustesPlantillas(models.Model):
    _inherit = 'dcasa.juan.ajustes'

    @api.model
    def _dcasa_precio_y_tope_20dic(self):
        """Una sola vez (2026-12-20, pedido del dueño): el precio real de Meta y el tope nuevo. Solo cambia lo que
        sigue con el valor de fábrica viejo; lo que Gerencia ya cambió a mano no se toca."""
        for ajustes in self.sudo().search([]):
            cambios = {}
            if round(ajustes.plantillas_precio_usd, 4) == 0.085:
                cambios['plantillas_precio_usd'] = PRECIO_ESTIMADO_USD
            if round(ajustes.plantillas_tope_mensual_usd, 2) == 75.0:
                cambios['plantillas_tope_mensual_usd'] = TOPE_MENSUAL_USD
            if cambios:
                ajustes.write(cambios)
                _logger.info('Plantillas: precio y tope al día (2026-12-20): %s', cambios)

    plantillas_oficiales_activas = fields.Boolean(
        'Plantillas del WhatsApp oficial encendidas', default=False, tracking=True,
        help='Apagado de fábrica. Enciéndelo solo cuando Meta ya aprobó las plantillas (Conversaciones › '
             'Configuración › Plantillas del WhatsApp oficial). Encendido, la Zona de Ataque puede escribirle con una '
             'plantilla a quien le escribió al WhatsApp oficial, ya pasaron 24 horas y no pidió que no le escribamos. '
             'Cada plantilla cuesta: '
             'mira el tope de abajo.')
    plantillas_precio_usd = fields.Float(
        'Precio estimado por plantilla (USD)', digits=(12, 4), default=PRECIO_ESTIMADO_USD, tracking=True,
        help='ESTIMADO tomado de tablas de terceros, NO es un dato de Meta: confírmalo en la tarifa de Meta y '
             'corrígelo '
             'aquí. Con él se calcula el gasto del mes (plantillas enviadas × este precio) para frenar al llegar al '
             'tope. Meta cobra distinto cada categoría; aquí se usa el mismo precio para todas (el cálculo queda del '
             'lado seguro si pones el más caro).')
    plantillas_tope_mensual_usd = fields.Float(
        'Tope de plantillas al mes (USD)', digits=(12, 2), default=TOPE_MENSUAL_USD, tracking=True,
        help='Decisión de la dueña (2026-12-11): US$75 al mes. Al llegar, no sale ninguna plantilla más hasta el mes '
             'siguiente y se avisa a Gerencia y a la Zona. 0 = no sale ninguna.')
    plantillas_tope_diario = fields.Integer(
        'Tope de plantillas al día', default=0, tracking=True,
        help='Cuántas plantillas pueden salir como mucho en un día (el día de Panamá), contando las de las personas y '
             'las de los agentes de IA. 0 = sin tope diario (solo frena el tope del mes). Al llegar, no sale ninguna '
             'más hasta el día siguiente.')
    plantillas_ventas_minimas = fields.Integer(
        'Ventas mínimas al mes para que siga el piloto', default=VENTAS_MINIMAS_AL_MES, tracking=True,
        help='Decisión de la dueña (2026-12-11): el piloto sigue si deja 3 ventas o más al mes; si no, se apaga. '
             'Solo se '
             'usa para decir «sigue» o «se apaga» en esta pantalla: no apaga nada solo.')
    plantillas_aviso_tope_mes = fields.Char(
        'Último mes avisado del tope', readonly=True, copy=False,
        help='El mes (AAAA-MM) en que ya se avisó que se llegó al tope: así se avisa una sola vez al mes.')
    # Lo que se ve en la pantalla (todo calculado, nada guardado).
    plantillas_enviadas_mes = fields.Integer('Plantillas enviadas este mes', compute='_compute_plantillas_mes')
    plantillas_enviadas_hoy = fields.Integer('Plantillas enviadas hoy', compute='_compute_plantillas_mes')
    plantillas_gasto_mes_usd = fields.Float('Gasto estimado de este mes (USD)', digits=(12, 2),
                                            compute='_compute_plantillas_mes')
    plantillas_pausadas_por_tope = fields.Boolean('Pausadas por el tope', compute='_compute_plantillas_mes')
    plantillas_ventas_mes = fields.Integer('Ventas pagadas de lo enviado este mes', compute='_compute_plantillas_mes')
    plantillas_resultado = fields.Char('Cómo va el piloto', compute='_compute_plantillas_mes')

    @api.constrains('plantillas_precio_usd', 'plantillas_tope_mensual_usd', 'plantillas_ventas_minimas',
                    'plantillas_tope_diario')
    def _check_plantillas(self):
        for registro in self:
            if (registro.plantillas_precio_usd < 0 or registro.plantillas_tope_mensual_usd < 0
                    or registro.plantillas_tope_diario < 0):
                raise ValidationError(self.env._('El precio y los topes de las plantillas no pueden ser negativos.'))
            if registro.plantillas_ventas_minimas < 0:
                raise ValidationError(self.env._('Las ventas mínimas no pueden ser negativas.'))

    # ------------------------------------------------------------------
    # El mes y el gasto (calculados del libro de mensajes)
    # ------------------------------------------------------------------

    @api.private
    def _plantillas_el_mes(self, ahora=None):
        """``(inicio, fin, 'AAAA-MM')``: el mes de Panamá que contiene ``ahora`` (UTC ingenuo); inicio y fin en UTC."""
        horario = self.obtener().horario()
        local = H.a_local(ahora or fields.Datetime.now(), horario)
        primero = local.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        siguiente = (primero.replace(year=primero.year + 1, month=1) if primero.month == 12
                     else primero.replace(month=primero.month + 1))
        return H.a_utc(primero), H.a_utc(siguiente), primero.strftime('%Y-%m')

    @api.private
    def _plantillas_enviadas_del_mes(self, ahora=None):
        """Cuántas plantillas salieron (o van a salir: «por enviar») este mes y Meta no dijo que no llegaron."""
        inicio, fin, _mes = self._plantillas_el_mes(ahora)
        return self.env['dcasa.mensaje'].sudo().search_count([
            ('plantilla_id', '!=', False), ('estado_envio', 'in', ('por_enviar', 'enviado')),
            ('estado_canal', '!=', 'fallido'), ('ts', '>=', inicio), ('ts', '<', fin)])

    @api.private
    def _plantillas_el_dia(self, ahora=None):
        """``(inicio, fin)``: el día de Panamá que contiene ``ahora`` (UTC ingenuo), en UTC."""
        horario = self.obtener().horario()
        local = H.a_local(ahora or fields.Datetime.now(), horario)
        inicio = local.replace(hour=0, minute=0, second=0, microsecond=0)
        return H.a_utc(inicio), H.a_utc(inicio + timedelta(days=1))

    @api.private
    def _plantillas_enviadas_del_dia(self, ahora=None):
        """Cuántas plantillas salieron (o van a salir: «por enviar») hoy, día de Panamá, y Meta no dijo que no
        llegaron. La misma cuenta que la del mes."""
        inicio, fin = self._plantillas_el_dia(ahora)
        return self.env['dcasa.mensaje'].sudo().search_count([
            ('plantilla_id', '!=', False), ('estado_envio', 'in', ('por_enviar', 'enviado')),
            ('estado_canal', '!=', 'fallido'), ('ts', '>=', inicio), ('ts', '<', fin)])

    @api.private
    def _plantillas_gasto_del_mes(self, ahora=None):
        """El gasto estimado del mes en dólares: plantillas enviadas × el precio estimado."""
        ajustes = self.obtener()
        return round(self._plantillas_enviadas_del_mes(ahora) * ajustes.plantillas_precio_usd, 4)

    @api.private
    def _plantillas_cabe_una_mas(self, ahora=None):
        """¿Una plantilla más cabe en el tope del mes?"""
        ajustes = self.obtener()
        siguiente = (self._plantillas_enviadas_del_mes(ahora) + 1) * ajustes.plantillas_precio_usd
        return siguiente <= ajustes.plantillas_tope_mensual_usd + 1e-9

    @api.private
    def _plantillas_motivo_general(self):
        """Por qué NO sale ninguna plantilla ahora (``''`` si sí): apagadas, el WhatsApp oficial apagado o sin
        configurar el Worker."""
        ajustes = self.obtener()
        if not ajustes.plantillas_oficiales_activas:
            return self.env._('Las plantillas del WhatsApp oficial están apagadas (Ajustes de Juan): Gerencia las '
                              'enciende cuando Meta ya las aprobó.')
        if not ajustes.canal_whatsapp_cloud:
            return self.env._('El WhatsApp oficial está apagado en Ajustes de Juan («Dónde contesta»).')
        if not self.env['dcasa.juan.cliente'].configurado():
            return self.env._('Falta configurar la conexión con el Worker de Juan: no puedo mandar plantillas.')
        return ''

    @api.private
    def _plantillas_motivo_del_tope(self, ahora=None):
        """Por qué no cabe una plantilla más hoy o este mes (``''`` si cabe). El tope del día (0 = sin tope) se mira
        primero; corre bajo el candado de ``_enviar_a``."""
        ajustes = self.obtener()
        tope_diario = ajustes.plantillas_tope_diario
        if tope_diario > 0 and self._plantillas_enviadas_del_dia(ahora) >= tope_diario:
            return self.env._(
                'Ya salieron las %(tope)s plantillas de hoy (el tope del día): no sale ninguna más hasta mañana. '
                'Gerencia puede cambiar el tope en Ajustes de Juan.', tope=tope_diario)
        if self._plantillas_cabe_una_mas(ahora):
            return ''
        return self.env._(
            'Se llegó al tope de plantillas de este mes (US$%(tope).2f): no sale ninguna más hasta el mes siguiente. '
            'Gerencia puede subir el tope en Ajustes de Juan.', tope=ajustes.plantillas_tope_mensual_usd)

    # ------------------------------------------------------------------
    # El aviso del tope (una vez al mes)
    # ------------------------------------------------------------------

    @api.private
    def _plantillas_avisar_si_llego_al_tope(self, ahora=None):
        """Si ya no cabe otra plantilla este mes y todavía no se avisó este mes, avisa a Gerencia y a la Zona (Telegram,
        o una tarea de Odoo a quien no lo tiene) y deja una nota en los Ajustes. Devuelve ``True`` si avisó. Nunca
        falla:
        un aviso que no sale no puede frenar nada."""
        try:
            with self.env.cr.savepoint():
                ajustes = self.obtener()
                _inicio, _fin, mes = self._plantillas_el_mes(ahora)
                if ajustes.plantillas_aviso_tope_mes == mes or ajustes._plantillas_cabe_una_mas(ahora):
                    return False
                if ajustes._avisar_al_equipo(ajustes._plantillas_texto_del_tope(ahora), RESUMEN_DE_LA_TAREA_TOPE,
                                             tarea=True) is None:
                    return False   # ni la nota se pudo dejar: se intenta con el próximo envío
                ajustes.sudo().with_context(tracking_disable=True, mail_notrack=True).write(
                    {'plantillas_aviso_tope_mes': mes})
                return True
        except Exception:   # noqa: BLE001 — el aviso es un extra
            _logger.exception('Juan: no se pudo avisar que se llegó al tope de plantillas del mes.')
            return False

    @api.private
    def _plantillas_texto_del_tope(self, ahora=None):
        from .avisos_texto import armar  # noqa: PLC0415 — solo hace falta aquí
        enviadas = self._plantillas_enviadas_del_mes(ahora)
        return armar(
            self.env._('🛑 Plantillas del WhatsApp oficial: se llegó al tope del mes'),
            self.env._('Van %(n)s plantillas este mes, unos US$%(gasto).2f estimados de US$%(tope).2f. No sale ninguna '
                       'más hasta el mes siguiente. Es un estimado (el precio es el de Ajustes de Juan, no un dato de '
                       'Meta): revisa lo que cobró Meta de verdad.',
                       n=enviadas, gasto=self._plantillas_gasto_del_mes(ahora),
                       tope=self.obtener().plantillas_tope_mensual_usd),
            self.env._('Qué hacer: mira cómo va el piloto (Conversaciones › Configuración › Plantillas del WhatsApp '
                       'oficial). Si deja ventas, Gerencia puede subir el tope; si no, apagarlo.'))

    # ------------------------------------------------------------------
    # Lo que se ve en la pantalla
    # ------------------------------------------------------------------

    @api.depends('plantillas_oficiales_activas', 'plantillas_precio_usd', 'plantillas_tope_mensual_usd',
                 'plantillas_ventas_minimas', 'plantillas_tope_diario')
    def _compute_plantillas_mes(self):
        for ajustes in self:
            ajustes.plantillas_enviadas_mes = 0
            ajustes.plantillas_enviadas_hoy = 0
            ajustes.plantillas_gasto_mes_usd = 0.0
            ajustes.plantillas_pausadas_por_tope = False
            ajustes.plantillas_ventas_mes = 0
            ajustes.plantillas_resultado = False
            if not ajustes.id:
                continue
            try:
                with self.env.cr.savepoint():
                    ajustes._calcular_plantillas_mes()
            except Exception:   # noqa: BLE001 — abrir los Ajustes de Juan nunca depende de esta cuenta
                _logger.exception('Juan: no se pudo calcular el gasto del mes de las plantillas.')
                ajustes.plantillas_resultado = self.env._('No se pudo calcular: avisa a quien lleva el sistema.')

    def _calcular_plantillas_mes(self):
        self.ensure_one()
        ajustes = self
        enviadas = ajustes._plantillas_enviadas_del_mes()
        ajustes.plantillas_enviadas_mes = enviadas
        ajustes.plantillas_enviadas_hoy = ajustes._plantillas_enviadas_del_dia()
        ajustes.plantillas_gasto_mes_usd = round(enviadas * ajustes.plantillas_precio_usd, 2)
        ajustes.plantillas_pausadas_por_tope = bool(enviadas) and not ajustes._plantillas_cabe_una_mas()
        inicio, fin, _mes = ajustes._plantillas_el_mes()
        Plantilla = self.env['dcasa.plantilla.meta'].sudo().with_context(active_test=False)
        medidas = Plantilla._medir(Plantilla.search([]), inicio, fin)
        ventas = sum(m['ventas'] for m in medidas.values())
        ajustes.plantillas_ventas_mes = ventas
        if not enviadas:
            ajustes.plantillas_resultado = self.env._('Todavía no se ha enviado ninguna este mes.')
        elif ventas >= ajustes.plantillas_ventas_minimas:
            ajustes.plantillas_resultado = self.env._(
                'El piloto sigue: %(ventas)s ventas pagadas de lo enviado este mes (se piden %(minimo)s o más).',
                ventas=ventas, minimo=ajustes.plantillas_ventas_minimas)
        else:
            ajustes.plantillas_resultado = self.env._(
                'Por ahora %(ventas)s ventas pagadas de lo enviado este mes (se piden %(minimo)s o más para que '
                'siga). Las ventas se van sumando hasta 30 días después de cada envío.',
                ventas=ventas, minimo=ajustes.plantillas_ventas_minimas)
