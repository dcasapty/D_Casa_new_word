"""Darle acceso a un socio sin que nadie del equipo vea ni elija su PIN (pedido de la dueña, 2026-12-03).

Una sola credencial pendiente por ficha, de uno de dos tipos:

* ``enlace``: una dirección de un solo uso (``/socios/pin/nuevo#<enlace>``). Le llega al socio por correo («Olvidé mi
  PIN», o la vendedora desde «Atender a un socio») o por WhatsApp (la vendedora). El secreto va DESPUÉS del «#»: esa
  parte no sale del navegador con la dirección, así que no queda en el registro de ningún servidor ni del borde, ni
  viaja a otros sitios; la página la lee y la manda en el cuerpo de un POST (``/socios/pin/abrir``).
* ``codigo``: ocho números que la vendedora le dicta en el mostrador; el cliente los escribe con su celular en
  ``/socios/pin/codigo``.

Con cualquiera de los dos, el CLIENTE elige su PIN (y acepta los términos si nunca los aceptó). Elegirlo quita el
candado de intentos fallidos.

Seguridad (no negociable):

* El enlace y el código NUNCA se guardan ni se escriben en el registro del servidor: en la ficha queda solo su sello
  (HMAC-SHA256 con la llave de la base y la pimienta del PIN, que vive fuera de la base), atado a la ficha, al tipo y a
  la hora en que vence. Se compara en tiempo constante.
* Vence en el servidor (30 minutos el enlace, 15 el código): la hora no viaja en el enlace.
* Uno nuevo mata al anterior; cambiar el PIN por cualquier camino mata al pendiente (``_dcasa_guardar_pin``).
* Un código equivocado cuenta: al quinto, deja de servir.
* El enlace solo sale hacia lo que ya es del socio: su correo VERIFICADO (nunca uno sin verificar: un correo mal
  escrito le daría la cuenta a un desconocido) o, cuando lo manda la tienda, el WhatsApp de su celular del programa.
  El código para dictar en el mostrador lo genera solo Gerencia (models/atencion.py).
* Lo que guarda la sesión del navegador entre el paso «abrí el enlace» y el paso «elegí mi PIN» es el sello, no el
  enlace (las sesiones viven en la base, dcasa_sesiones).
* «Olvidé mi PIN» nunca dice si un celular existe: no devuelve nada que la página pueda enseñar.

Todos los métodos son privados: nada de esto se llama por RPC. La pantalla del equipo entra por
``controllers/atender.py``, que exige el grupo en el servidor.
"""
import logging
import secrets
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import consteq, email_normalize
from odoo.tools.misc import hmac as firmar

from . import reglas as R
from .misiones import _segundos

_logger = logging.getLogger(__name__)

ALCANCE_ACCESO = 'dcasa_socios.acceso_pin'
# La clase del correo para la política de dcasa_correo: como «cambiar la contraseña» de la tienda.
CLASE_ACCESO = 'acceso'
TIPOS_ACCESO = [('enlace', 'Enlace'), ('codigo', 'Código')]
CAMPOS_DEL_ACCESO = frozenset({'dcasa_acceso_huella', 'dcasa_acceso_tipo', 'dcasa_acceso_vence',
                               'dcasa_acceso_intentos', 'dcasa_acceso_origen', 'dcasa_acceso_pedido_en'})
ORIGEN_CLIENTE = 'cliente'
# Para preguntarle a la política «¿están saliendo los correos a clientes?» sin el correo de nadie.
CORREO_DE_SONDEO = 'cliente@example.com'


class ResPartner(models.Model):
    _inherit = 'res.partner'

    # El sello del acceso pendiente (nunca el enlace ni el código). Solo los escribe el sistema.
    dcasa_acceso_huella = fields.Char(copy=False, groups='base.group_system')
    dcasa_acceso_tipo = fields.Selection(TIPOS_ACCESO, copy=False, groups='base.group_system')
    dcasa_acceso_vence = fields.Datetime(copy=False, groups='base.group_system')
    dcasa_acceso_intentos = fields.Integer(copy=False, groups='base.group_system')
    # Quién lo creó: «cliente» (Olvidé mi PIN) o el nombre de la persona del equipo. Para el rastro al usarlo.
    dcasa_acceso_origen = fields.Char(copy=False, groups='base.group_system')
    # La última vez que el cliente pidió «Olvidé mi PIN» (freno por ficha y tope por hora de todo el sitio).
    dcasa_acceso_pedido_en = fields.Datetime(copy=False, groups='base.group_system', index='btree_not_null')

    def write(self, vals):
        # El acceso pendiente solo lo crea y lo gasta el sistema: si alguien pudiera escribir el sello a mano (por RPC),
        # se fabricaría un enlace para la cuenta de cualquier socio.
        if CAMPOS_DEL_ACCESO.intersection(vals) and not self.env.su:
            raise AccessError(self.env._('El acceso de un socio a su cuenta solo lo cambia el sistema.'))
        return super().write(vals)

    # ------------------------------------------------------------------------
    # Crear y comprobar
    # ------------------------------------------------------------------------

    def _dcasa_acceso_sello(self, tipo, secreto, vence):
        """El sello de UN acceso: HMAC-SHA256 con la llave de la base, atado a la ficha, al tipo, a la hora en que
        vence y a la pimienta del PIN (fuera de la base: con un volcado robado no se adivina un código de 8 números)."""
        self.ensure_one()
        return firmar(self.env(su=True), ALCANCE_ACCESO,
                      (self.id, tipo, _segundos(vence), str(secreto), self._dcasa_pimienta()))

    def _dcasa_acceso_exigir_ficha(self):
        """Lo que le hace falta a una ficha para darle acceso. Lanza ``UserError`` en palabras para la vendedora."""
        self.ensure_one()
        ficha = self.sudo()
        if not ficha.active:
            raise UserError(self.env._('Esa ficha está archivada. Pídele a Gerencia que la reactive.'))
        if ficha.dcasa_socio_estado != 'activo':
            raise UserError(self.env._('Ese socio está suspendido. Solo Gerencia lo reactiva.'))
        if not ficha.dcasa_socio_codigo:
            raise UserError(self.env._('Primero afílialo al programa con «Afiliar».'))
        if not R.celular_valido(ficha.dcasa_celular or ''):
            raise UserError(self.env._(
                'A esa ficha le falta su celular del programa (8 números). Escríbelo en la ficha del cliente, en la '
                'pestaña «Socio D’CASA», y vuelve a buscarlo.'))

    def _dcasa_acceso_crear(self, tipo, origen, ahora=None):
        """Crea el acceso pendiente de la ficha (y con él muere el anterior). Devuelve lo ÚNICO que sirve para usarlo
        —el enlace entero o el código—, que no se guarda en ningún sitio: en la ficha queda solo su sello."""
        self.ensure_one()
        ficha = self.commercial_partner_id.sudo()
        ficha._dcasa_acceso_exigir_ficha()
        ahora = (ahora or fields.Datetime.now()).replace(microsecond=0)
        if tipo == 'codigo':
            secreto = R.nuevo_codigo_pin()
            vence = ahora + timedelta(minutes=R.MINUTOS_CODIGO_PIN)
        else:
            tipo = 'enlace'
            secreto = secrets.token_urlsafe(32)
            vence = ahora + timedelta(minutes=R.MINUTOS_ENLACE_PIN)
        ficha.write({
            'dcasa_acceso_huella': ficha._dcasa_acceso_sello(tipo, secreto, vence),
            'dcasa_acceso_tipo': tipo,
            'dcasa_acceso_vence': vence,
            'dcasa_acceso_intentos': 0,
            'dcasa_acceso_origen': origen,
        })
        return secreto if tipo == 'codigo' else f'{ficha.id}-{secreto}'

    def _dcasa_acceso_pendiente(self, ahora=None):
        """¿Tiene un acceso sin usar y sin vencer?"""
        self.ensure_one()
        ficha = self.sudo()
        ahora = ahora or fields.Datetime.now()
        return bool(ficha.dcasa_acceso_huella and ficha.dcasa_acceso_vence and ahora <= ficha.dcasa_acceso_vence)

    def _dcasa_acceso_coincide(self, tipo, secreto, ahora=None):
        self.ensure_one()
        ficha = self.sudo()
        if not secreto or not ficha._dcasa_acceso_pendiente(ahora) or ficha.dcasa_acceso_tipo != tipo:
            return False
        try:
            sello = ficha._dcasa_acceso_sello(tipo, secreto, ficha.dcasa_acceso_vence)
        except R.FaltaConfigurar:
            return False
        return consteq(sello, ficha.dcasa_acceso_huella)

    def _dcasa_acceso_anular(self):
        """Gasta o mata el acceso pendiente: después de esto, ni el enlace ni el código sirven."""
        self.sudo().write({'dcasa_acceso_huella': False, 'dcasa_acceso_tipo': False, 'dcasa_acceso_vence': False,
                           'dcasa_acceso_intentos': 0, 'dcasa_acceso_origen': False})

    def _dcasa_acceso_fallo(self):
        """Un código o un celular equivocado. Al quinto, ese acceso deja de servir."""
        self.ensure_one()
        ficha = self.sudo()
        fallos = ficha.dcasa_acceso_intentos + 1
        if fallos < R.INTENTOS_ACCESO:
            ficha.write({'dcasa_acceso_intentos': fallos})
            return
        ficha._dcasa_acceso_anular()
        ficha._dcasa_dejar_rastro(self.env._(
            'El enlace o código pendiente para elegir el PIN se anuló solo tras %s intentos equivocados.',
            R.INTENTOS_ACCESO))

    @api.model
    def _dcasa_acceso_por_enlace(self, token, ahora=None):
        """La ficha de ese enlace si todavía sirve (bien copiado, sin vencer y sin usar), o vacío. No lo gasta: se
        gasta al elegir el PIN (así no lo quema el revisor de enlaces del correo). Un enlace que no coincide no cuenta
        como intento: quien lo inventa no tumba el enlace de otra persona."""
        vacio = self.browse()
        partes = token.split('-', 1) if isinstance(token, str) else []
        # Solo cifras 0-9: ``isdigit()`` acepta «²» y ``int()`` revienta (error 500 en /socios/pin/abrir).
        if len(partes) != 2 or R.entero_ascii(partes[0]) is None or len(partes[0]) > 9 \
                or not 20 <= len(partes[1]) <= 128:
            return vacio
        ficha = self.sudo().browse(R.entero_ascii(partes[0])).exists()
        if not ficha or not ficha._dcasa_acceso_coincide('enlace', partes[1], ahora):
            return vacio
        return ficha

    @api.model
    def _dcasa_acceso_por_codigo(self, celular, codigo, ahora=None):
        """La ficha de ese celular si ``codigo`` es su código pendiente, o vacío. No lo gasta. Un código equivocado
        cuenta (ocho números se adivinan si se pueden probar sin fin)."""
        vacio = self.browse()
        ficha = self._dcasa_por_celular(R.celular_de_mostrador(celular))
        codigo = R.solo_digitos(codigo) if isinstance(codigo, str) else ''
        if not ficha or not ficha._dcasa_acceso_pendiente(ahora) or ficha.sudo().dcasa_acceso_tipo != 'codigo':
            return vacio
        if len(codigo) == R.LARGO_CODIGO_PIN and ficha._dcasa_acceso_coincide('codigo', codigo, ahora):
            return ficha
        ficha._dcasa_acceso_fallo()
        return vacio

    def _dcasa_acceso_pase(self):
        """Lo que guarda la sesión del navegador cuando el enlace o el código ya se comprobaron: la ficha y el SELLO
        (nunca el enlace ni el código)."""
        self.ensure_one()
        return {'id': self.id, 'sello': self.sudo().dcasa_acceso_huella}

    @api.model
    def _dcasa_acceso_por_pase(self, pase, ahora=None):
        """La ficha del pase de la sesión si su acceso sigue pendiente (mismo sello, sin vencer), o vacío."""
        vacio = self.browse()
        if not isinstance(pase, dict) or not isinstance(pase.get('id'), int) or not isinstance(pase.get('sello'), str):
            return vacio
        ficha = self.sudo().browse(pase['id']).exists()
        if not ficha or not ficha._dcasa_acceso_pendiente(ahora) or not consteq(pase['sello'],
                                                                              ficha.dcasa_acceso_huella):
            return vacio
        return ficha

    def _dcasa_acceso_pide_terminos(self):
        """¿Le toca aceptar los términos al elegir el PIN? Sí, si nunca aceptó los de hoy (el consentimiento lo da la
        persona: nadie del equipo la mete al programa por ella)."""
        self.ensure_one()
        ficha = self.sudo()
        return not ficha.dcasa_terminos_aceptados_en or (ficha.dcasa_terminos_version or 0) < R.VERSION_TERMINOS

    def _dcasa_acceso_elegir_pin(self, pin, pin2, acepta=False, ahora=None):
        """El último paso: el cliente elige su PIN. ``self`` es la ficha de un acceso YA comprobado (enlace, código o
        pase). Lanza ``UserError`` con el texto que ve el cliente. Gasta el acceso (un solo uso), quita el candado y
        deja en la ficha quién le dio el acceso y por dónde."""
        self.ensure_one()
        ficha = self.sudo()
        ahora = ahora or fields.Datetime.now()
        if not ficha._dcasa_acceso_pendiente(ahora):
            raise UserError(self.env._('Ese enlace o ese código ya no sirve. Pide otro.'))
        if not ficha.active or ficha.dcasa_socio_estado != 'activo':
            raise UserError(self.env._('Tu cuenta está suspendida. Escríbenos por WhatsApp y lo revisamos.'))
        pin, pin2 = (pin or '').strip(), (pin2 or '').strip()
        problema = R.problema_del_pin(pin, ficha.dcasa_celular or '')
        if problema:
            raise UserError(R.EXPLICACION_PIN[problema])
        if pin != pin2:
            raise UserError(self.env._('Los dos PIN no coinciden. Escríbelo otra vez.'))
        primera_vez = ficha._dcasa_acceso_pide_terminos()
        if primera_vez and not acepta:
            raise UserError(self.env._('Para entrar al programa hay que aceptar los términos.'))
        origen, tipo = ficha.dcasa_acceso_origen or '', ficha.dcasa_acceso_tipo
        if primera_vez:
            ficha.write({'dcasa_terminos_version': R.VERSION_TERMINOS, 'dcasa_terminos_aceptados_en': ahora})
        ficha._dcasa_asegurar_ficha(creado_por='acceso')
        ficha._dcasa_guardar_pin(pin)   # quita el candado y gasta el acceso pendiente
        if origen == ORIGEN_CLIENTE:
            rastro = self.env._(
                'El socio eligió un PIN nuevo desde la web, con el enlace de «Olvidé mi PIN» que le llegó a su correo '
                'verificado.')
        elif tipo == 'codigo':
            rastro = self.env._(
                'Se eligió el PIN de esta cuenta con el código que %s dio en el mostrador.', origen or '?')
        else:
            rastro = self.env._(
                'Se eligió el PIN de esta cuenta con el enlace que mandó %s desde «Atender a un socio».', origen or '?')
        if primera_vez:
            rastro += ' ' + self.env._('Aceptó los términos del programa (versión %s).', R.VERSION_TERMINOS)
        ficha._dcasa_dejar_rastro(rastro)
        ficha._dcasa_revisar_misiones('socio')   # «registrarse», si acaba de entrar al programa (nunca falla)
        return ficha

    # ------------------------------------------------------------------------
    # Cuando la tienda toma el acceso a la cuenta
    # ------------------------------------------------------------------------

    def _dcasa_tienda_toma_el_acceso(self):
        """La tienda le da acceso a la cuenta por un camino que NO pasa por su correo verificado (el código o el
        WhatsApp del mostrador) o le reinicia el PIN: el correo que estuviera verificado deja de estarlo (quien reclamó
        la ficha antes que su dueña y verificó el suyo no puede retomar la cuenta con «Olvidé mi PIN»; revisión
        adversarial, 2026-12-04) y a ese correo le llega un aviso. Devuelve el correo que estaba verificado, o ''."""
        self.ensure_one()
        ficha = self.commercial_partner_id.sudo()
        anterior = ficha._dcasa_correo_soltar_verificacion()
        ficha._dcasa_avisar_cambio_de_acceso(anterior)
        return anterior

    def _dcasa_avisar_cambio_de_acceso(self, correo):
        """«Cambió el acceso a tu cuenta» al correo que estaba verificado. Mejor esfuerzo: nunca lanza ni tumba lo que
        lo llamó (sin correo, con los correos a clientes apagados o si algo falla, no sale y queda en el registro)."""
        self.ensure_one()
        ficha = self.commercial_partner_id.sudo()
        try:
            if not correo or email_normalize(ficha.email or '') != correo \
                    or not ficha._dcasa_puede_mandar_acceso(correo):
                return False
            with self.env.cr.savepoint():
                ficha._dcasa_encolar_correo(
                    self.env._("Cambió el acceso a tu cuenta de D'CASA"), 'dcasa_socios.correo_aviso_acceso', {},
                    CLASE_ACCESO)
            return True
        except Exception:  # noqa: BLE001 — un aviso que no sale no puede frenar el acceso que ya se dio
            _logger.exception('Acceso: no se pudo avisar el cambio de acceso (sin datos de la persona).')
            return False

    # ------------------------------------------------------------------------
    # El correo con el enlace
    # ------------------------------------------------------------------------

    def _dcasa_puede_mandar_acceso(self, correo):
        """¿Va a salir de verdad el correo con el enlace para elegir el PIN? Sale con la clase «acceso» de dcasa_correo,
        que usa el MISMO interruptor que la de verificar el correo (las dos son correos a clientes; lo cuida
        dcasa_correo/tests/test_politica.py). Por eso pregunta lo mismo: así la web y la vendedora no prometen un
        correo que no va a salir (interruptor apagado, staging)."""
        return self._dcasa_puede_mandar_verificacion(correo)

    @api.model
    def _dcasa_correos_a_clientes(self):
        """¿Están saliendo hoy los correos a clientes? Para no ofrecer un correo que no va a salir."""
        return bool(self._dcasa_puede_mandar_acceso(CORREO_DE_SONDEO))

    def _dcasa_acceso_url(self, token):
        """La dirección que se le manda al socio. El secreto va después del «#» (ver arriba)."""
        return f'{self._dcasa_base_publica()}/socios/pin/nuevo#{token}'

    def _dcasa_enviar_acceso_correo(self, origen, ahora=None):
        """Crea un enlace nuevo y lo manda al correo de la ficha. Devuelve la dirección. Lanza ``UserError`` si no hay
        correo o si los correos a clientes no están saliendo (nunca promete un correo que no sale)."""
        self.ensure_one()
        ficha = self.commercial_partner_id.sudo()
        correo = email_normalize(ficha.email or '')
        if not correo:
            raise UserError(self.env._('Esa ficha no tiene un correo bien escrito.'))
        if not ficha._dcasa_correo_esta_verificado():
            # Nunca a un correo sin verificar: si está mal escrito, el enlace le llega a un desconocido.
            raise UserError(self.env._('El correo de esa ficha no está verificado.'))
        if not ficha._dcasa_puede_mandar_acceso(correo):
            raise UserError(self.env._('Ahora no están saliendo los correos a clientes.'))
        token = ficha._dcasa_acceso_crear('enlace', origen, ahora)
        return ficha._dcasa_encolar_correo(
            self.env._("Elige tu PIN de D'CASA"), 'dcasa_socios.correo_pin',
            {'url': ficha._dcasa_acceso_url(token), 'minutos': R.MINUTOS_ENLACE_PIN,
             'de_la_tienda': origen != ORIGEN_CLIENTE}, CLASE_ACCESO)

    # ------------------------------------------------------------------------
    # «Olvidé mi PIN» (el cliente, desde la web)
    # ------------------------------------------------------------------------

    @api.model
    def _dcasa_olvide_pin(self, celular, ahora=None):
        """El cliente pidió un enlace para elegir un PIN nuevo. Se lo manda a su correo SOLO si ese celular es de un
        socio activo que ya tenía PIN y tiene su correo VERIFICADO, si los correos a clientes están saliendo y si no
        pidió otro hace un momento. NUNCA lanza ni devuelve nada que la página pueda enseñar: la página contesta
        siempre lo mismo, exista o no el celular. Devuelve si mandó el correo (para las pruebas)."""
        try:
            ficha = self._dcasa_por_celular(R.celular_de_mostrador(celular) if isinstance(celular, str) else '')
            if not ficha:
                return False
            with self.env.cr.savepoint():
                return ficha._dcasa_olvide_pin_mandar(ahora or fields.Datetime.now())
        except Exception:  # noqa: BLE001 — una falla no puede cambiar lo que ve quien pregunta por un celular
            _logger.exception('Olvidé mi PIN: no se pudo preparar el correo (sin datos de la persona en este mensaje).')
            return False

    def _dcasa_olvide_pin_mandar(self, ahora):
        self.ensure_one()
        ficha = self.sudo()
        correo = email_normalize(ficha.email or '')
        if not (ficha.active and ficha.dcasa_reclamada and ficha.dcasa_socio_estado == 'activo' and correo
                and ficha._dcasa_correo_esta_verificado() and R.celular_valido(ficha.dcasa_celular or '')
                and ficha._dcasa_puede_mandar_acceso(correo)):
            return False
        ultimo = ficha.dcasa_acceso_pedido_en
        if ultimo and ahora - ultimo < timedelta(minutes=R.MINUTOS_ENTRE_ENLACES):
            return False   # ya se le mandó uno hace un momento: ese sigue valiendo
        en_la_hora = self.sudo().with_context(active_test=False).search_count(
            [('dcasa_acceso_pedido_en', '>=', ahora - timedelta(hours=1))])
        if en_la_hora >= R.ENLACES_PIN_POR_HORA:
            _logger.warning('Olvidé mi PIN: se llegó al tope de %s correos por hora; este no sale.',
                            R.ENLACES_PIN_POR_HORA)
            return False
        ficha._dcasa_enviar_acceso_correo(ORIGEN_CLIENTE, ahora)
        ficha.write({'dcasa_acceso_pedido_en': ahora})
        ficha._dcasa_dejar_rastro(self.env._(
            'Pidió «Olvidé mi PIN» en la web: se le mandó a su correo un enlace para elegir un PIN nuevo.'))
        return True
