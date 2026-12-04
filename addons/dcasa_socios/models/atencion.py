"""«Atender a un socio» (Socios › Atender a un socio): lo que hace la vendedora con el cliente enfrente.

Escribe el celular y ve en una tarjeta quién es, si está en el programa, si tiene PIN, si está bloqueado o suspendido,
sus puntos y los que puede usar, su correo y su última compra. Desde ahí:

* **Afiliar**: le abre la ficha de socio a un cliente que ya existe (también al que solo tiene su celular en el
  teléfono de la ficha: el que le escribió a Juan o compró en la tienda), o crea la ficha con su nombre y su celular
  (como la persona: valen las reglas de contactos, «un celular, una persona»).
* **Dar acceso / Restablecer PIN**: nadie del equipo ve ni elige un PIN. Sale un enlace de un solo uso y con
  vencimiento con el que el CLIENTE elige su PIN (``acceso.py``), y solo hacia lo que ya es suyo: el WhatsApp de su
  celular del programa o su correo VERIFICADO. El código para dictarlo en el mostrador lo genera solo Gerencia: con
  él y el celular, cualquiera le pondría PIN a la cuenta de otro (auditoría 2026-12-03). El canal WhatsApp también es
  solo de Gerencia: el enlace de un solo uso vuelve al navegador de quien atiende (para abrir WhatsApp) y con él
  cualquiera del equipo elegiría el PIN de cualquier socio (revisión adversarial, 2026-12-04). Vendedora y Caja dan
  acceso por correo: ahí el enlace sale del servidor al buzón del cliente y nunca vuelve al navegador.
* **Desbloquear**: quita el candado de intentos fallidos.
* **Reenviar la verificación del correo**.
* **Cambiar su celular** (solo Gerencia): cuando el cliente cambió de número; queda la nota con el de antes.
* **Ajustar puntos** no vive aquí: la pantalla abre el asistente de siempre (``dcasa.ajuste.wizard``), que sigue siendo
  solo de Gerencia.

Quién puede: Ventas (vendedora, Caja, Gerencia). Con «Solo Gerencia da acceso a la cuenta de un socio» encendido
(Ajustes › Ventas), dar acceso y desbloquear pasan a ser solo de Gerencia. Cada acción deja una nota en la ficha a
nombre de quien la hizo (nunca el enlace ni el código).

Modelo abstracto SIN ACL y con todos sus métodos privados: por RPC no se llama ninguno. La pantalla entra por
``controllers/atender.py``; aquí se exige el grupo ANTES de cualquier ``sudo()``.
"""
from datetime import timedelta

from odoo import api, fields, models
from odoo.addons.dcasa_base import whatsapp
from odoo.exceptions import AccessError, UserError
from odoo.tools import email_normalize, format_date, str2bool

from . import reglas as R
from .res_partner import GRUPO_GERENTE, GRUPO_VENDEDORA

# Ajustes › Ventas: si está encendido, dar acceso y desbloquear son solo de Gerencia.
PARAM_SOLO_GERENCIA = 'dcasa_socios.acceso_solo_gerencia'
ACCIONES = ('buscar', 'afiliar', 'acceso', 'whatsapp', 'codigo', 'desbloquear', 'verificar', 'ajustar', 'celular')
# Lo que es SIEMPRE de Gerencia: ajustar puntos (el asistente de siempre), los dos canales que entregan el enlace o el
# código a quien atiende (WhatsApp y código para dictar) y cambiar el celular.
SOLO_DE_GERENCIA = ('ajustar', 'whatsapp', 'codigo', 'celular')
CANALES = ('whatsapp', 'correo', 'codigo')
MAXIMO_DE_FICHAS = 8


class DcasaSocioAtencion(models.AbstractModel):
    _name = 'dcasa.socio.atencion'
    _description = 'Atender a un socio en el mostrador'

    # ------------------------------------------------------------------------
    # Quién puede
    # ------------------------------------------------------------------------

    @api.model
    def _solo_gerencia(self):
        valor = self.env['ir.config_parameter'].sudo().get_param(PARAM_SOLO_GERENCIA)
        return str2bool(valor or 'False', False)

    @api.model
    def _grupo_de(self, accion):
        if accion in SOLO_DE_GERENCIA or (accion in ('acceso', 'desbloquear') and self._solo_gerencia()):
            return GRUPO_GERENTE
        return GRUPO_VENDEDORA

    @api.model
    def _puede(self, accion):
        usuario = self.env.user
        return bool(accion in ACCIONES and (self.env.su or (
            usuario._is_internal() and usuario.has_group(self._grupo_de(accion)))))

    @api.model
    def _exigir(self, accion):
        """Corta antes de cualquier ``sudo()`` si quien llama no puede (el superusuario pasa)."""
        if not self._puede(accion):
            if accion in ACCIONES and self._grupo_de(accion) == GRUPO_GERENTE:
                raise AccessError(self.env._('Eso solo lo hace Gerencia. Pídeselo y queda anotado a su nombre.'))
            raise AccessError(self.env._('No tienes permiso para atender socios. Es del equipo de Ventas.'))

    @api.model
    def _permisos(self):
        return {accion: self._puede(accion) for accion in ACCIONES}

    # ------------------------------------------------------------------------
    # Buscar
    # ------------------------------------------------------------------------

    @api.model
    def _fichas_del_celular(self, celular):
        """Las fichas que tienen ese celular como llave del programa o en su teléfono (``res.partner``)."""
        return self.env['res.partner']._dcasa_fichas_del_telefono(celular)[:MAXIMO_DE_FICHAS]

    @api.model
    def _ficha_de(self, partner_id):
        """La ficha comercial de ``partner_id``, si quien pregunta la puede leer. Lanza ``UserError`` si no sirve."""
        if not isinstance(partner_id, int) or isinstance(partner_id, bool) or partner_id <= 0:
            raise UserError(self.env._('Vuelve a buscar al cliente por su celular.'))
        persona = self.env['res.partner'].with_context(active_test=False).browse(partner_id).exists()
        if not persona:
            raise UserError(self.env._('Esa ficha ya no existe. Vuelve a buscar al cliente por su celular.'))
        persona.check_access('read')   # como la persona: las reglas de contactos siguen valiendo
        ficha = persona.commercial_partner_id.sudo()
        if ficha._is_public() or ficha in self.env['res.company'].sudo().search([]).partner_id:
            raise UserError(self.env._('Esa ficha no es de un cliente.'))
        return ficha

    @api.model
    def _buscar(self, celular=None, partner_id=None):
        """Lo que pinta la pantalla para ese celular (o para esa ficha, cuando se viene de la ficha del cliente)."""
        self._exigir('buscar')
        if partner_id:
            fichas = self._ficha_de(partner_id)
            celular = fichas.dcasa_celular or R.celular_de_mostrador(fichas.phone)
        else:
            celular = R.celular_de_mostrador(celular) if isinstance(celular, str) else ''
            if not celular:
                return {'ok': False, 'error': self.env._(
                    'Ese celular no parece de Panamá. Son 8 números, como 6026-1919.')}
            fichas = self._fichas_del_celular(celular)
        return {
            'ok': True,
            'celular': celular,
            'celular_fmt': R.celular_fmt(celular),
            'fichas': [self._tarjeta(ficha, celular) for ficha in fichas],
            'permisos': self._permisos(),
            'correos_activos': self.env['res.partner']._dcasa_correos_a_clientes(),
            'minutos_enlace': R.MINUTOS_ENLACE_PIN,
            'minutos_codigo': R.MINUTOS_CODIGO_PIN,
        }

    @api.model
    def _tarjeta(self, ficha, celular):
        """Lo que se ve de UNA ficha. Solo esto sale de la base: ni el sello del acceso ni la clave del PIN."""
        ficha = ficha.sudo()
        ahora = fields.Datetime.now()
        correo = email_normalize(ficha.email or '')
        bloqueada = ficha._dcasa_bloqueada()
        pendiente = ficha._dcasa_acceso_pendiente(ahora)
        saldo = ficha.dcasa_saldo
        usables = ficha._dcasa_saldo_canjeable() if ficha.dcasa_socio_codigo else 0
        compra = self.env['dcasa.compra'].sudo().search(
            [('partner_id', '=', ficha.id), ('anulada_en', '=', False)], order='registrada_en desc, id desc', limit=1)
        if compra:
            fecha = fields.Datetime.context_timestamp(self.with_context(tz='America/Panama'), compra.registrada_en)
            ultima = self.env._('%(fecha)s · sumó %(puntos)s puntos',
                                fecha=format_date(self.env, fecha.date(), date_format='d MMM y'),
                                puntos=R.como_puntos(compra.puntos))
        elif ficha._dcasa_tiene_compras():
            ultima = self.env._('Tiene compras, pero ninguna que le sume puntos')
        else:
            ultima = self.env._('Todavía no tiene compras')
        return {
            'id': ficha.id,
            'nombre': ficha.name or '',
            'codigo': ficha.dcasa_socio_codigo or '',
            'celular_fmt': R.celular_fmt(ficha.dcasa_celular) if ficha.dcasa_celular else '',
            # ¿Este celular es la llave de ESTA ficha en el programa? («otra»: su llave es otro número.)
            'llave': 'esta' if ficha.dcasa_celular == celular else ('otra' if ficha.dcasa_celular else 'ninguna'),
            'archivada': not ficha.active,
            'en_programa': bool(ficha.dcasa_socio_codigo),
            'tiene_pin': bool(ficha.dcasa_reclamada),
            'suspendido': ficha.dcasa_socio_estado != 'activo',
            'bloqueada': bloqueada,
            'bloqueada_falta': R.cuanto_queda(ficha.dcasa_bloqueado_hasta, ahora) if bloqueada else '',
            'intentos': ficha.dcasa_intentos_fallidos,
            'puntos': saldo,
            'puntos_fmt': R.como_puntos(saldo),
            'usables': usables,
            'usables_fmt': R.como_puntos(usables),
            'correo': correo or '',
            'correo_verificado': bool(correo) and ficha._dcasa_correo_esta_verificado(),
            'ultima_compra': ultima,
            'acceso_pendiente': pendiente and {
                'tipo': ficha.dcasa_acceso_tipo,
                'falta': R.cuanto_queda(ficha.dcasa_acceso_vence, ahora),
            },
        }

    # ------------------------------------------------------------------------
    # Afiliar
    # ------------------------------------------------------------------------

    @api.model
    def _afiliar(self, partner_id=None, nombre=None, celular=None):
        """Abre la ficha de socio de un cliente que ya existe (``partner_id``) o crea la ficha con ``nombre`` y
        ``celular``. No le pone PIN ni acepta términos por nadie: eso lo hace la persona al elegir su PIN."""
        self._exigir('afiliar')
        quien = self.env.user
        if partner_id:
            ficha = self._ficha_de(partner_id)
            if not ficha.active:
                raise UserError(self.env._('Esa ficha está archivada. Pídele a Gerencia que la reactive.'))
            era_socio = bool(ficha.dcasa_socio_codigo)
            ficha = ficha._dcasa_asegurar_ficha(creado_por=quien.login)
            if not ficha.dcasa_celular:
                # Una ficha vieja con código y sin llave: su celular pasa a ser la llave si nadie más la tiene.
                suyo = R.celular_de_mostrador(ficha.phone)
                if suyo and not self.env['res.partner']._dcasa_por_celular(suyo):
                    ficha.write({'dcasa_celular': suyo})
            if not era_socio:
                ficha._dcasa_dejar_rastro(self.env._(
                    '%s la afilió al programa de socios desde «Atender a un socio».', quien.name))
            return self._buscar(partner_id=ficha.id)
        nombre = ' '.join((nombre or '').split()) if isinstance(nombre, str) else ''
        celular = R.celular_de_mostrador(celular) if isinstance(celular, str) else ''
        if len(nombre) < 3:
            raise UserError(self.env._('Escribe el nombre y el apellido del cliente.'))
        if not celular:
            raise UserError(self.env._('Ese celular no parece de Panamá. Son 8 números, como 6026-1919.'))
        otra = self._fichas_del_celular(celular)[:1]
        if otra:
            raise UserError(self.env._(
                'El %(celular)s ya es de «%(nombre)s». Usa esa ficha en vez de crear otra: un celular, una persona.',
                celular=R.celular_fmt(celular), nombre=otra.name))
        # Como la persona (sin sudo): así valen sus permisos y el candado de «Contactos sin duplicados», que salta
        # DESPUÉS de crear la ficha. Todo o nada: si algo la rechaza, no queda una ficha a medias con ese celular.
        with self.env.cr.savepoint():
            persona = self.env['res.partner'].create({'name': nombre, 'phone': R.celular_fmt(celular)})
            ficha = persona._dcasa_asegurar_ficha(creado_por=quien.login)
        ficha._dcasa_dejar_rastro(self.env._(
            '%s creó la ficha y la afilió al programa de socios desde «Atender a un socio».', quien.name))
        return self._buscar(partner_id=ficha.id)

    # ------------------------------------------------------------------------
    # Dar acceso / Restablecer PIN
    # ------------------------------------------------------------------------

    @api.model
    def _dar_acceso(self, partner_id, canal):
        """Crea el acceso (enlace o código) con el que el cliente elige su PIN y lo entrega por ``canal``:

        * ``whatsapp`` (solo Gerencia): devuelve la dirección que abre WhatsApp con el mensaje y el enlace ya escritos;
        * ``correo``: lo manda al correo VERIFICADO de la ficha (quien atiende no ve el enlace);
        * ``codigo`` (solo Gerencia): devuelve el código para dictarlo.

        Los dos canales que le devuelven el enlace o el código a quien atiende (WhatsApp y código) los exige el
        servidor como Gerencia: sin eso, cualquiera del equipo leería el enlace, lo abriría y elegiría el PIN de un
        socio.
        Por WhatsApp y por código el correo que estuviera verificado deja de estarlo (``_dcasa_tienda_toma_el_acceso``).

        El anterior deja de servir. En la ficha queda quién, cuándo y por dónde; nunca el enlace ni el código."""
        self._exigir('acceso')
        if canal not in CANALES:
            raise UserError(self.env._('Elige cómo se lo mandas: WhatsApp, correo o código.'))
        if canal in ('whatsapp', 'codigo'):
            self._exigir(canal)   # el enlace o el código vuelven a quien atiende: con él se elige el PIN
        ficha = self._ficha_de(partner_id)
        ficha._dcasa_acceso_exigir_ficha()
        quien = self.env.user.name
        Partner = self.env['res.partner']
        if canal == 'correo':
            correo = email_normalize(ficha.email or '')
            if not correo:
                raise UserError(self.env._('Ese cliente no tiene correo en su ficha. Mándaselo por WhatsApp.'))
            if not ficha._dcasa_correo_esta_verificado():
                raise UserError(self.env._(
                    'Su correo no está verificado: si estuviera mal escrito, el enlace le llegaría a otra persona. '
                    'Mándaselo por WhatsApp, o reenvíale primero la verificación del correo.'))
            if not ficha._dcasa_puede_mandar_acceso(correo):
                raise UserError(self.env._('Ahora no están saliendo los correos a clientes. Mándaselo por WhatsApp.'))
            ficha._dcasa_enviar_acceso_correo(quien)
            resultado = {'canal': canal, 'correo': correo, 'minutos': R.MINUTOS_ENLACE_PIN}
            rastro = self.env._(
                '%(quien)s le mandó a su correo (%(correo)s) un enlace para elegir su PIN. Vale %(minutos)s minutos y '
                'sirve una sola vez.', quien=quien, correo=correo, minutos=R.MINUTOS_ENLACE_PIN)
        elif canal == 'whatsapp':
            ficha._dcasa_tienda_toma_el_acceso()
            url = ficha._dcasa_acceso_url(ficha._dcasa_acceso_crear('enlace', quien))
            nombre = ficha._dcasa_primer_nombre()
            texto = self.env._(
                "%(saludo)s, te escribimos de D'CASA. Con este enlace eliges tu PIN para ver tus puntos y tus "
                "compras en Mi cuenta: %(url)s\nVale %(minutos)s minutos y sirve una sola vez. Tu PIN lo eliges tú: "
                "no lo compartas con nadie.",
                saludo=f'Hola {nombre}' if nombre else 'Hola', url=url, minutos=R.MINUTOS_ENLACE_PIN)
            resultado = {'canal': canal, 'url': whatsapp.enlace(f'507{ficha.dcasa_celular}', texto),
                         'minutos': R.MINUTOS_ENLACE_PIN}
            rastro = self.env._(
                '%(quien)s preparó un WhatsApp al %(celular)s con un enlace para elegir su PIN. Vale %(minutos)s '
                'minutos y sirve una sola vez.',
                quien=quien, celular=R.celular_fmt(ficha.dcasa_celular), minutos=R.MINUTOS_ENLACE_PIN)
        else:
            ficha._dcasa_tienda_toma_el_acceso()
            codigo = ficha._dcasa_acceso_crear('codigo', quien)
            donde = f'{Partner._dcasa_base_publica()}/socios/pin/codigo'
            resultado = {'canal': canal, 'codigo': R.codigo_pin_fmt(codigo), 'minutos': R.MINUTOS_CODIGO_PIN,
                         'donde': donde, 'donde_corto': donde.split('://', 1)[-1]}
            rastro = self.env._(
                '%(quien)s (Gerencia) generó en el mostrador un código para elegir el PIN de esta cuenta. Vale '
                '%(minutos)s minutos y sirve una sola vez.', quien=quien, minutos=R.MINUTOS_CODIGO_PIN)
        ficha._dcasa_dejar_rastro(rastro)
        resultado.update(ok=True, ficha=self._tarjeta(ficha, ficha.dcasa_celular))
        return resultado

    # ------------------------------------------------------------------------
    # Desbloquear y reenviar la verificación del correo
    # ------------------------------------------------------------------------

    @api.model
    def _desbloquear(self, partner_id):
        self._exigir('desbloquear')
        ficha = self._ficha_de(partner_id)
        if not ficha._dcasa_bloqueada() and not ficha.dcasa_intentos_fallidos:
            raise UserError(self.env._('Esa cuenta no está bloqueada.'))
        ficha._dcasa_desbloquear()
        ficha._dcasa_dejar_rastro(self.env._(
            'Cuenta de socio desbloqueada por %s desde «Atender a un socio».', self.env.user.name))
        return self._buscar(partner_id=ficha.id)

    @api.model
    def _reenviar_verificacion(self, partner_id):
        self._exigir('verificar')
        ficha = self._ficha_de(partner_id)
        correo = email_normalize(ficha.email or '')
        if not correo:
            raise UserError(self.env._('Ese cliente no tiene correo en su ficha. Escríbelo primero en su ficha.'))
        if ficha._dcasa_correo_esta_verificado():
            raise UserError(self.env._('Su correo ya está verificado.'))
        ultimo = ficha.dcasa_correo_enlace_en
        if ultimo and fields.Datetime.now() - ultimo < timedelta(minutes=R.MINUTOS_ENTRE_ENLACES):
            raise UserError(self.env._(
                'Ya se le mandó el enlace hace un momento. Que revise su correo (también la carpeta de spam); se puede '
                'mandar otro en unos minutos.'))
        if not ficha._dcasa_puede_mandar_verificacion(correo):
            raise UserError(self.env._('Ahora no están saliendo los correos a clientes.'))
        ficha._dcasa_enviar_verificacion_correo(self.env['res.partner']._dcasa_base_publica())
        ficha._dcasa_dejar_rastro(self.env._(
            '%(quien)s le reenvió a su correo (%(correo)s) el enlace para verificarlo.',
            quien=self.env.user.name, correo=correo))
        resultado = self._buscar(partner_id=ficha.id)
        resultado['correo'] = correo
        return resultado

    # ------------------------------------------------------------------------
    # Cambió de número: el celular del programa (solo Gerencia)
    # ------------------------------------------------------------------------

    @api.model
    def _cambiar_celular(self, partner_id, celular):
        """El cliente cambió de número: Gerencia, con la persona enfrente y su cédula a la vista, le pone el celular
        nuevo como llave de su cuenta (y en el teléfono de su ficha, si tenía el de antes). El número nuevo no puede
        ser de otra ficha. Su PIN sigue igual; el enlace o código pendiente se anula. Queda la nota con el de antes."""
        self._exigir('celular')
        ficha = self._ficha_de(partner_id)
        nuevo = R.celular_de_mostrador(celular) if isinstance(celular, str) else ''
        if not nuevo:
            raise UserError(self.env._('Ese celular no parece de Panamá. Son 8 números, como 6026-1919.'))
        if not ficha.active or not ficha.dcasa_socio_codigo:
            raise UserError(self.env._('Primero afílialo al programa con «Afiliar».'))
        antes = ficha.dcasa_celular or ''
        if nuevo == antes:
            raise UserError(self.env._('Ese ya es su celular del programa.'))
        otra = (self._fichas_del_celular(nuevo) - ficha)[:1]
        if otra:
            raise UserError(self.env._(
                'El %(celular)s ya es de «%(nombre)s». Si son la misma persona, hay que unir las dos fichas (Socios › '
                'Configuración › Posibles duplicados); si no, revisa el número con el cliente.',
                celular=R.celular_fmt(nuevo), nombre=otra.name))
        valores = {'dcasa_celular': nuevo}
        if not ficha.phone or R.celular_de_mostrador(ficha.phone) == antes:
            valores['phone'] = R.celular_fmt(nuevo)   # el teléfono de la ficha era el de antes: cambia con él
        with self.env.cr.savepoint():
            ficha.write(valores)
            ficha._dcasa_acceso_anular()
        ficha._dcasa_dejar_rastro(self.env._(
            '%(quien)s cambió el celular del programa de %(antes)s a %(nuevo)s desde «Atender a un socio» (el cliente '
            'cambió de número). Su PIN sigue igual.',
            quien=self.env.user.name, antes=R.celular_fmt(antes) or '—', nuevo=R.celular_fmt(nuevo)))
        return self._buscar(partner_id=ficha.id)

