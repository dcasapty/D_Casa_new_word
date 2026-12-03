"""Misiones del programa Socios: puntos por registrarse, por completar los datos y por dejar una reseña.

Las cifras viven SOLO en ``data/puntos.json`` (sección «misiones», versión 6, decididas por la dueña el 2026-12-02).
Una misión en ``null`` está apagada: no se paga y no se enseña.

Reglas (no negociables):

* Se paga UNA sola vez por socio, nunca dos: lo cuida un índice único del libro (``dcasa.movimiento``,
  ``_mision_una_vez``) y, antes de mirar, se bloquea la fila del socio (como al pedir un premio). Un asiento de misión
  anulado con su asiento contrario sigue ocupando su lugar: esa misión ya no se vuelve a pagar.
* Se paga a quien ya entró al programa (con PIN), activo y no suspendido. Si hizo la misión antes de entrar, se le paga
  al entrar.
* No son retroactivas: cuenta lo que pasa desde que las misiones existen en el servidor (parámetro
  ``dcasa_socios.misiones_desde``, se pone solo al instalar o actualizar el módulo). Quien ya era socio antes no cobra
  «registrarse», ni una reseña que ya estaba publicada.
* Los puntos de misiones se ven en el saldo enseguida, pero no se canjean hasta la primera compra que dé puntos
  (``_dcasa_saldo_canjeable``). Todo lo que pide un premio pregunta aquí.
* «Registrarse» no se suma con el bono por venir invitado: quien tiene padrino no la gana (y si el padrino se anotó
  después, con su primera compra no recibe el bono de invitado: ver ``dcasa.compra._pagar_referido``).
* Revisar las misiones NUNCA hace fallar lo que la llamó (reclamar la cuenta, publicar una reseña, el reloj): corre en
  su propio punto de guardado y, si algo falla, queda en el registro del servidor y el reloj lo vuelve a intentar.

Todos los métodos son privados: nada de esto se llama por RPC.
"""
import calendar
import hashlib
import logging
import secrets
from datetime import timedelta
from email.utils import formataddr

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import consteq, email_normalize
from odoo.tools.misc import hmac as firmar

from . import bien_escrito
from . import reglas as R

_logger = logging.getLogger(__name__)

PARAM_DESDE = 'dcasa_socios.misiones_desde'
# Lo que el socio lee en «Tu actividad» cuando se le paga una misión.
MOTIVOS = {
    'registro': 'Misión: registrarte en el programa',
    'perfil': 'Misión: completar tus datos',
    'resena': 'Misión: dejar una reseña',
}
ALCANCE_FIRMA = 'dcasa_socios.verificar_correo'
# La marca que lee la política de correos (dcasa_correo/models/politica.py): este correo es de D'CASA, no un
# automático de Odoo, y sale con el mismo interruptor que la factura (apagado de fábrica, nunca en staging).
CABECERA_CORREO = 'X-Dcasa-Correo'
CLASE_CORREO = 'verificacion'
# Cuántas fichas revisa el reloj en cada vuelta (las que faltan, en la siguiente).
LOTE_DEL_RELOJ = 500
# Lo que solo escribe el enlace del correo (nunca una persona a mano).
CAMPOS_DEL_ENLACE = frozenset({'dcasa_correo_verificado', 'dcasa_correo_verificado_en', 'dcasa_correo_secreto',
                               'dcasa_correo_enlace_en', 'dcasa_correo_enlace_usado'})


def _huella(token):
    """La huella (SHA-256) del enlace ya usado: se guarda la huella, nunca el enlace."""
    return hashlib.sha256((token or '').encode()).hexdigest()


def _segundos(momento):
    """Un ``datetime`` de Odoo (UTC sin zona) en segundos desde 1970."""
    return calendar.timegm(momento.utctimetuple())


class ResPartner(models.Model):
    _inherit = 'res.partner'

    dcasa_correo_verificado = fields.Char(
        string='Correo verificado', readonly=True, copy=False,
        help='La dirección que el socio comprobó abriendo el enlace que le llegó. Si el correo de la ficha cambia, '
             'deja de estar verificado.')
    dcasa_correo_verificado_en = fields.Datetime(string='Correo verificado el', readonly=True, copy=False)
    # El secreto de UN enlace: se borra al usarlo (un solo uso) y cambia con cada enlace nuevo.
    dcasa_correo_secreto = fields.Char(copy=False, groups='base.group_system')
    # La huella del último enlace usado: si el revisor de enlaces del correo (Outlook, Gmail) lo abrió primero, cuando
    # la persona lo toca ve «listo» y no «el enlace no sirve». Solo con ESE enlace (no con cualquier número de ficha).
    dcasa_correo_enlace_usado = fields.Char(copy=False, groups='base.group_system')
    dcasa_correo_enlace_en = fields.Datetime(string='Último enlace de verificación', readonly=True, copy=False,
                                             groups='base.group_system')
    dcasa_saldo_canjeable = fields.Integer(
        string='Puntos que puede usar', compute='_compute_dcasa_saldo_canjeable',
        help='El saldo menos los puntos de misiones mientras no tenga una compra que le dio puntos. Sale del libro: '
             'no se guarda en ningún sitio.')
    dcasa_misiones_hechas = fields.Char(string='Misiones hechas', compute='_compute_dcasa_misiones_hechas')

    # ------------------------------------------------------------------------
    # Cómputos (para el backend)
    # ------------------------------------------------------------------------

    def _compute_dcasa_saldo_canjeable(self):
        for partner in self:
            partner.dcasa_saldo_canjeable = partner._dcasa_saldo_canjeable() if partner.id else 0

    def _compute_dcasa_misiones_hechas(self):
        nombres = dict(self.env['dcasa.movimiento']._fields['mision'].selection)
        Movimiento = self.env['dcasa.movimiento'].sudo()
        for partner in self:
            if not partner.id:
                partner.dcasa_misiones_hechas = False
                continue
            hechas = Movimiento.search([('partner_id', '=', partner.commercial_partner_id.id), ('tipo', '=', 'mision')],
                                       order='ocurrido_en asc, id asc')
            partner.dcasa_misiones_hechas = ', '.join(nombres.get(m.mision, m.mision) for m in hechas) or False

    # ------------------------------------------------------------------------
    # El correo cambia: deja de estar verificado
    # ------------------------------------------------------------------------

    def write(self, vals):
        # «Correo verificado» solo lo pone el enlace que le llegó al socio (con sudo, en _dcasa_verificar_correo): si
        # una persona del equipo pudiera escribirlo a mano (por RPC), se cobraría la misión «completar tus datos» sin
        # que nadie haya abierto ningún correo.
        if CAMPOS_DEL_ENLACE.intersection(vals) and not self.env.su:
            raise AccessError(self.env._('El correo se verifica solo con el enlace que le llega al socio.'))
        resultado = super().write(vals)
        if 'email' in vals:
            self.sudo()._dcasa_correo_revisar_verificacion()
        return resultado

    def _dcasa_correo_revisar_verificacion(self):
        """Si el correo de la ficha ya no es el que se verificó, deja de estar verificado y el enlace pendiente muere
        (la misión «perfil» ya pagada no se paga otra vez: el libro tiene su asiento)."""
        for partner in self:
            actual = email_normalize(partner.email or '')
            if partner.dcasa_correo_verificado and actual != partner.dcasa_correo_verificado:
                partner.write({'dcasa_correo_verificado': False, 'dcasa_correo_verificado_en': False,
                               'dcasa_correo_secreto': False, 'dcasa_correo_enlace_usado': False})

    # ------------------------------------------------------------------------
    # Lo que se puede usar
    # ------------------------------------------------------------------------

    def _dcasa_puntos_de_misiones(self):
        """Lo que la ficha ganó con misiones, ya descontado lo que se le anuló con un asiento contrario."""
        self.ensure_one()
        Movimiento = self.env['dcasa.movimiento'].sudo()
        asientos = Movimiento.search([('partner_id', '=', self.commercial_partner_id.id), ('tipo', '=', 'mision')])
        if not asientos:
            return 0
        reversos = Movimiento.search([('reversa_id', 'in', asientos.ids)])
        return sum(asientos.mapped('puntos')) + sum(reversos.mapped('puntos'))

    def _dcasa_saldo_canjeable(self):
        """Los puntos que el socio puede USAR hoy (pedir un premio, usarlos en el carrito). Es su saldo, salvo que
        tenga puntos de misiones y todavía ninguna compra que le haya dado puntos: entonces, el saldo menos esos."""
        self.ensure_one()
        ficha = self.commercial_partner_id.sudo()
        saldo = ficha.dcasa_saldo
        de_misiones = ficha._dcasa_puntos_de_misiones()
        if de_misiones <= 0:
            return max(0, saldo)
        return R.saldo_canjeable(saldo, de_misiones, bool(ficha._dcasa_compras_con_puntos()))

    # ------------------------------------------------------------------------
    # Desde cuándo cuentan
    # ------------------------------------------------------------------------

    @api.model
    def _dcasa_misiones_desde(self):
        """El momento en que las misiones empezaron a existir en este servidor. Lo de antes no cuenta."""
        Param = self.env['ir.config_parameter'].sudo()
        try:
            momento = fields.Datetime.to_datetime(Param.get_param(PARAM_DESDE) or None)
        except (TypeError, ValueError):
            momento = None   # un valor ilegible no puede tumbar Mi cuenta: vale desde ahora (nunca hacia atrás)
        if not momento:
            momento = fields.Datetime.now()
            Param.set_param(PARAM_DESDE, fields.Datetime.to_string(momento))
        return momento

    @api.model
    def _dcasa_misiones_marcar_inicio(self):
        """Al instalar o actualizar el módulo: anota desde cuándo valen las misiones (solo la primera vez)."""
        self._dcasa_misiones_desde()
        return True

    # ------------------------------------------------------------------------
    # Qué cumplió
    # ------------------------------------------------------------------------

    def _dcasa_es_socio_para_misiones(self):
        """Socio que ya entró al programa con su PIN, activo y no suspendido."""
        self.ensure_one()
        ficha = self.commercial_partner_id.sudo()
        return bool(ficha.active and ficha.dcasa_socio_codigo and ficha.dcasa_reclamada
                    and ficha.dcasa_socio_estado == 'activo')

    def _dcasa_correo_esta_verificado(self):
        self.ensure_one()
        ficha = self.commercial_partner_id.sudo()
        correo = email_normalize(ficha.email or '')
        return bool(correo and ficha.dcasa_correo_verificado_en and ficha.dcasa_correo_verificado == correo)

    def _dcasa_perfil_faltan(self, reglas=None):
        """Lo que le falta a la ficha para la misión «perfil»: ``'correo'`` (no tiene), ``'verificar'`` (lo tiene sin
        verificar) y ``'cumple'``. Solo lo que pide ``misiones.perfil.campos``."""
        self.ensure_one()
        ficha = self.commercial_partner_id.sudo()
        campos = R.campos_del_perfil(reglas or R.cargar_reglas())
        faltan = []
        if 'correoVerificado' in campos and not ficha._dcasa_correo_esta_verificado():
            faltan.append('verificar' if email_normalize(ficha.email or '') else 'correo')
        if 'cumpleanos' in campos and not ficha.dcasa_cumple:
            faltan.append('cumple')
        return faltan

    def _dcasa_registro_cuenta(self, desde):
        """¿Entró al programa desde que existen las misiones, sin padrino? (con padrino gana el bono de invitado)."""
        self.ensure_one()
        ficha = self.commercial_partner_id.sudo()
        aceptados = ficha.dcasa_terminos_aceptados_en
        return bool(ficha.dcasa_reclamada and not ficha.dcasa_referido_por_id and aceptados and aceptados >= desde)

    def _dcasa_misiones_cumplidas(self, desde, reglas=None):
        """Las misiones que esta ficha ya cumplió (se hayan pagado o no). La de las reseñas la añade website_dcasa,
        que es el dueño de las opiniones."""
        self.ensure_one()
        hechas = set()
        if self._dcasa_registro_cuenta(desde):
            hechas.add('registro')
        if R.campos_del_perfil(reglas or R.cargar_reglas()) and not self._dcasa_perfil_faltan(reglas):
            hechas.add('perfil')
        return hechas

    def _dcasa_gano_mision(self, clave):
        """¿Tiene el asiento de esa misión sin anular?"""
        self.ensure_one()
        Movimiento = self.env['dcasa.movimiento'].sudo()
        asiento = Movimiento.search([('partner_id', '=', self.commercial_partner_id.id), ('tipo', '=', 'mision'),
                                     ('mision', '=', clave)], limit=1)
        return bool(asiento) and not Movimiento.search_count([('reversa_id', '=', asiento.id)], limit=1)

    # ------------------------------------------------------------------------
    # Pagar
    # ------------------------------------------------------------------------

    def _dcasa_revisar_misiones(self, autor='sistema'):
        """Paga las misiones cumplidas que falten. Devuelve los asientos nuevos.

        NUNCA lanza: cada ficha va en su propio punto de guardado y, si algo falla, se deshace solo lo suyo, queda en
        el registro del servidor y el reloj lo vuelve a intentar. Así una misión no rompe nunca lo que la llamó."""
        asientos = self.env['dcasa.movimiento']
        try:
            reglas = R.cargar_reglas()
            activas = R.misiones_activas(reglas)
        except Exception:  # noqa: BLE001 — un puntos.json roto no puede frenar el registro ni la publicación
            _logger.exception('Misiones: no se pudieron leer las reglas de puntos.json.')
            return asientos
        if not activas:
            return asientos
        for ficha in self.commercial_partner_id.sudo():
            try:
                with self.env.cr.savepoint():
                    asientos |= ficha._dcasa_pagar_misiones(activas, reglas, autor)
            except Exception:  # noqa: BLE001 — ver el docstring: nunca rompe lo que la llamó
                _logger.exception('Misiones: no se pudieron revisar las de la ficha %s; el reloj lo vuelve a intentar.',
                                  ficha.id)
        return asientos

    def _dcasa_pagar_misiones(self, activas, reglas, autor):
        self.ensure_one()
        ficha = self.sudo()
        Movimiento = self.env['dcasa.movimiento']
        if not ficha._dcasa_es_socio_para_misiones():
            return Movimiento
        # La fila del socio se bloquea antes de mirar el libro (como dcasa.canje._pedir): dos procesos a la vez no
        # pagan dos veces. Si aun así llegaran a la vez, el índice único del libro frena al segundo.
        self.env.cr.execute('UPDATE res_partner SET write_date = write_date WHERE id = %s', [ficha.id])
        desde = self._dcasa_misiones_desde()
        hechas = ficha._dcasa_misiones_cumplidas(desde, reglas)
        ya = set(Movimiento.sudo().search([('partner_id', '=', ficha.id), ('tipo', '=', 'mision')]).mapped('mision'))
        pagadas = Movimiento
        for clave, puntos in activas.items():
            if clave in hechas and clave not in ya:
                pagadas |= Movimiento._asentar(ficha, 'mision', puntos, autor, mision=clave, motivo=MOTIVOS[clave])
        return pagadas

    @api.model
    def _dcasa_candidatos_misiones(self, desde, activas):
        """Fichas que podrían tener una misión cumplida sin pagar (para el reloj). La de reseñas la añade
        website_dcasa."""
        base = [('active', '=', True), ('dcasa_socio_codigo', '!=', False), ('dcasa_pin_cambiado_en', '!=', False),
                ('dcasa_socio_estado', '=', 'activo')]
        Partner = self.sudo()
        candidatos = Partner.browse()
        if 'registro' in activas:
            candidatos |= Partner.search(base + [
                ('dcasa_referido_por_id', '=', False), ('dcasa_terminos_aceptados_en', '>=', desde),
                ('dcasa_movimiento_ids', 'not any', [('tipo', '=', 'mision'), ('mision', '=', 'registro')]),
            ], limit=LOTE_DEL_RELOJ)
        if 'perfil' in activas:
            # Solo quien de verdad la cumple: sin el cumpleaños (o sin correo verificado, si se exige) la ficha nunca
            # califica, y dejarla entrar llenaría el lote con los mismos para siempre y taparía al resto.
            campos = R.campos_del_perfil(R.cargar_reglas())
            requisitos = []
            if 'correoVerificado' in campos:
                requisitos.append(('dcasa_correo_verificado_en', '!=', False))
            if 'cumpleanos' in campos:
                requisitos.append(('dcasa_cumple', '!=', False))
            if requisitos:
                candidatos |= Partner.search(base + requisitos + [
                    ('dcasa_movimiento_ids', 'not any', [('tipo', '=', 'mision'), ('mision', '=', 'perfil')]),
                ], limit=LOTE_DEL_RELOJ, order='id desc')
        return candidatos

    @api.model
    def _dcasa_cron_misiones(self):
        """Red del reloj: paga lo que no se pudo pagar en su momento. Nunca lanza."""
        try:
            activas = R.misiones_activas(R.cargar_reglas())
            if not activas:
                return self.env['dcasa.movimiento']
            candidatos = self._dcasa_candidatos_misiones(self._dcasa_misiones_desde(), activas)
        except Exception:  # noqa: BLE001 — el reloj sigue con lo demás
            _logger.exception('Misiones: el reloj no pudo buscar a quién pagar.')
            return self.env['dcasa.movimiento']
        return candidatos[:LOTE_DEL_RELOJ]._dcasa_revisar_misiones('sistema')

    # ------------------------------------------------------------------------
    # Lo que ve el socio
    # ------------------------------------------------------------------------

    def _dcasa_misiones(self):
        """Las misiones con cifra, para enseñarlas: ``[{'clave', 'puntos', 'estado', 'faltan'}]``.

        ``estado``: ``'hecha'`` (pagada y se puede usar), ``'bloqueada'`` (pagada; se usa después de la primera compra),
        ``'pendiente'``, ``'invitado'`` (llegó invitado: gana el bono de invitado con su primera compra) o
        ``'invitado_hecha'`` (ya lo ganó). La de registrarse no sale a quien entró antes de que hubiera misiones."""
        self.ensure_one()
        ficha = self.commercial_partner_id.sudo()
        reglas = R.cargar_reglas()
        activas = R.misiones_activas(reglas)
        if not activas:
            return []
        desde = self._dcasa_misiones_desde()
        Movimiento = self.env['dcasa.movimiento'].sudo()
        pagadas = set(Movimiento.search([('partner_id', '=', ficha.id), ('tipo', '=', 'mision')]).mapped('mision'))
        ya_compro = bool(ficha._dcasa_compras_con_puntos()) if pagadas else False
        misiones = []
        for clave, puntos in activas.items():
            faltan = []
            if clave in pagadas:
                estado = 'hecha' if ya_compro else 'bloqueada'
            elif clave == 'registro':
                if ficha.dcasa_referido_por_id:
                    if ficha.dcasa_referido_pagado_en:
                        estado = 'invitado_hecha'
                    elif ficha._dcasa_compras_con_puntos():
                        continue           # ya compró y su referido no se pagó (p. ej. el tope del padrino): no aplica
                    else:
                        estado = 'invitado'
                elif ficha._dcasa_registro_cuenta(desde):
                    estado = 'pendiente'   # la pagó el registro y algo falló: el reloj la paga
                else:
                    continue               # entró antes de que existieran las misiones: no aplica
            else:
                estado = 'pendiente'
                if clave == 'perfil':
                    faltan = ficha._dcasa_perfil_faltan(reglas)
            misiones.append({'clave': clave, 'puntos': puntos, 'estado': estado, 'faltan': faltan})
        return misiones

    # ------------------------------------------------------------------------
    # Completar los datos (Mi cuenta): solo se llena lo vacío
    # ------------------------------------------------------------------------

    def _dcasa_completar_datos(self, correo='', cumple=''):
        """Llena SOLO lo que la ficha tiene vacío, como al reclamar la cuenta: un correo o un cumpleaños ya puestos no
        se cambian desde la web (un cumpleaños movido cobraría el regalo de cumpleaños dos veces en el año). Lanza
        ``UserError`` con el texto que ve el socio. Devuelve lo que guardó: ``{'email': ..., 'dcasa_cumple': ...}``."""
        self.ensure_one()
        ficha = self.commercial_partner_id.sudo()
        valores = {}
        correo = (correo or '').strip() if isinstance(correo, str) else ''
        if correo and not (ficha.email or '').strip():
            problema, sugerencia = bien_escrito.problema_del_correo(correo)
            if problema == 'dedo':
                raise UserError(self.env._('Ese correo parece mal escrito. ¿Quisiste decir %s? Revísalo.', sugerencia))
            if problema == 'relleno':
                raise UserError(self.env._('Si no tienes correo, deja ese campo vacío.'))
            if problema:
                raise UserError(self.env._('Ese correo no parece un correo. Revísalo.'))
            valores['email'] = bien_escrito.correo_limpio(correo)
        cumple = (cumple or '').strip() if isinstance(cumple, str) else ''
        if cumple and not ficha.dcasa_cumple:
            if not R.cumple_valido(cumple):
                raise UserError(self.env._('Esa fecha de cumpleaños no existe.'))
            valores['dcasa_cumple'] = cumple
        if not valores:
            return valores
        try:
            with self.env.cr.savepoint():
                ficha.write(valores)
        except ValidationError:
            # Otra ficha ya tiene ese correo (dcasa_contactos): no se dice de quién.
            raise UserError(self.env._(
                'Ese correo ya está en otra cuenta de D’CASA. Escríbenos por WhatsApp y lo revisamos.')) from None
        return valores

    # ------------------------------------------------------------------------
    # Verificar el correo: un enlace firmado, de un solo uso y con fecha de vencimiento
    # ------------------------------------------------------------------------

    def _dcasa_correo_firma(self, correo, vence, secreto):
        self.ensure_one()
        return firmar(self.env(su=True), ALCANCE_FIRMA, (self.id, correo, vence, secreto))

    def _dcasa_correo_enlace(self, base_url, ahora=None):
        """Crea el enlace (y con él, un secreto nuevo: el enlace anterior deja de servir). Devuelve la URL."""
        self.ensure_one()
        ficha = self.commercial_partner_id.sudo()
        correo = email_normalize(ficha.email or '')
        if not correo:
            raise UserError(self.env._('Primero escribe tu correo.'))
        ahora = ahora or fields.Datetime.now()
        secreto = secrets.token_urlsafe(24)
        vence = _segundos(ahora + timedelta(hours=R.HORAS_ENLACE_CORREO))
        ficha.write({'dcasa_correo_secreto': secreto, 'dcasa_correo_enlace_en': ahora})
        token = f'{ficha.id}-{vence}-{ficha._dcasa_correo_firma(correo, vence, secreto)}'
        return f'{(base_url or "").rstrip("/")}/mi-cuenta/correo/{token}'

    def _dcasa_puede_mandar_verificacion(self, correo):
        """¿Va a salir de verdad el correo de verificación a ``correo``? Sin dcasa_correo, sí (lo decide Odoo).
        dcasa_correo lo sobrescribe con su política (apagado, staging): así la web no promete un correo que no sale."""
        return True

    def _dcasa_enviar_verificacion_correo(self, base_url, ahora=None):
        """Manda el enlace para verificar el correo de la ficha. Lanza ``UserError`` con el texto que ve el socio."""
        self.ensure_one()
        ficha = self.commercial_partner_id.sudo()
        correo = email_normalize(ficha.email or '')
        if not correo:
            raise UserError(self.env._('Primero escribe tu correo.'))
        if ficha._dcasa_correo_esta_verificado():
            raise UserError(self.env._('Tu correo ya está verificado.'))
        ahora = ahora or fields.Datetime.now()
        ultimo = ficha.dcasa_correo_enlace_en
        if ultimo and ahora - ultimo < timedelta(minutes=R.MINUTOS_ENTRE_ENLACES):
            raise UserError(self.env._(
                'Ya te mandamos el enlace hace un momento. Revisa tu correo (también la carpeta de spam) o pide otro '
                'en unos minutos.'))
        if not ficha._dcasa_puede_mandar_verificacion(correo):
            raise UserError(self.env._(
                'Por ahora no podemos mandarte el correo para verificarlo. Inténtalo más adelante o escríbenos por '
                'WhatsApp.'))
        url = ficha._dcasa_correo_enlace(base_url, ahora)
        cuerpo = self.env['ir.qweb']._render('dcasa_socios.correo_verificar', {
            'nombre': (ficha.name or '').split()[0].capitalize() if ficha.name else '',
            'url': url,
            'horas': R.HORAS_ENLACE_CORREO,
        }, minimal_qcontext=True)
        compania = self.env.company
        self.env['mail.mail'].sudo().create({
            'subject': self.env._("Confirma tu correo en D'CASA"),
            'body_html': Markup(cuerpo),
            'email_to': formataddr((ficha.name or '', correo)),
            'email_from': compania.email_formatted or compania.email or False,
            'headers': repr({CABECERA_CORREO: CLASE_CORREO}),
            'model': 'res.partner',
            'res_id': ficha.id,
            'auto_delete': True,   # el enlace es un secreto: no se queda guardado en la cola
        })
        cron = self.env.ref('mail.ir_cron_mail_scheduler_action', raise_if_not_found=False)
        if cron:
            cron.sudo()._trigger()
        return correo

    @api.model
    def _dcasa_verificar_correo(self, token, ahora=None):
        """Abre el enlace del correo. Devuelve la ficha verificada, o vacío si el enlace no sirve (mal copiado, vencido,
        ya usado, o el correo cambió). Un enlace bueno se gasta al usarlo y paga la misión si ya está completa."""
        vacio = self.browse()
        partes = (token or '').split('-', 2) if isinstance(token, str) else []
        if len(partes) != 3 or not partes[0].isdigit() or not partes[1].isdigit():
            return vacio
        ficha = self.sudo().browse(int(partes[0])).exists()
        if ficha and not ficha.dcasa_correo_secreto and ficha._dcasa_correo_esta_verificado() \
                and ficha.dcasa_correo_enlace_usado and consteq(ficha.dcasa_correo_enlace_usado, _huella(token)):
            # ESE mismo enlace ya se usó y el correo sigue verificado: casi siempre lo abrió primero el revisor de
            # enlaces del correo (Outlook, Gmail). Para la persona, funcionó: se muestra el éxito (no se paga de nuevo).
            return ficha
        if not ficha or not ficha.dcasa_correo_secreto:
            return vacio
        vence = int(partes[1])
        ahora = ahora or fields.Datetime.now()
        if _segundos(ahora) > vence:
            return vacio
        correo = email_normalize(ficha.email or '')
        if not correo or not consteq(ficha._dcasa_correo_firma(correo, vence, ficha.dcasa_correo_secreto), partes[2]):
            return vacio
        ficha.write({'dcasa_correo_verificado': correo, 'dcasa_correo_verificado_en': ahora,
                     'dcasa_correo_secreto': False, 'dcasa_correo_enlace_usado': _huella(token)})
        ficha._dcasa_dejar_rastro(self.env._('El socio verificó su correo (%s) con el enlace que le llegó.', correo))
        ficha._dcasa_revisar_misiones('socio')
        return ficha
