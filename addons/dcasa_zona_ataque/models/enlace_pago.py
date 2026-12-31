"""El enlace de pago de la Zona (pedido del dueño, 2026-12-19): la persona de la Zona arma la cotización y saca un
enlace que el cliente abre SIN iniciar sesión para pagar el TOTAL en línea (Tilopay con tarjeta y, si está encendido
para el público, Yappy). Iniciar sesión sigue siendo opcional: sirve para ver sus puntos y sus pedidos, nunca para
pagar.

La regla del dueño: el enlace solo sale si la cotización tiene los datos COMPLETOS del cliente, los cinco:

1. nombre y apellidos (al menos dos palabras de verdad: ni un emoji, ni el apodo de WhatsApp, ni números);
2. cédula o RUC con forma de Panamá («8-123-456», «PE-12-345», «155779346-2-2026»);
3. correo electrónico bien escrito (las mismas reglas que la tienda: ``bien_escrito.problema_del_correo``);
4. dirección exacta de la entrega (calle o barriada, ciudad o distrito, y número de casa o cómo reconocer el sitio).
   Si la cotización es «Retira en la tienda» (el método de entrega de retiro de Bodega), la dirección no se exige;
5. número de celular válido (``claves.llave_telefono``: 8 números de Panamá o el número completo con su país).

Si falta algo, se dice qué en palabras sencillas; nunca se inventa ni se rellena un dato, y no se manda nada.

El enlace NO depende del envío (el dueño, 2026-12-20: «no entiendo por qué el link de pago está relacionado con el
envío. Debería ser un botón más… si la cotización está hecha antes»). Lo único que se pregunta de la entrega es **si es
envío o retiro** (con «Envío o retiro obligatorio» de la Zona encendido): se contesta con un toque
(``za_enlace_de_pago(..., entrega='retiro' | 'domicilio')``) y no hace falta que la cotización tenga la zona, el precio
del envío ni el punto del mapa. Lo que falte del envío sale en ``avisos`` (no frena): el enlace cobra el total de la
cotización TAL COMO ESTÁ, así que un envío que no se sumó no va cobrado. El comprobante a Caja sigue con su regla
completa (``entrega_obligatoria.py``).

Nunca cae en un abono: el enlace cobra el 100 % o no sale. El mensaje de «Abonos» de ``za_enviar_pago`` es otra cosa
(un texto con la regla del primer abono, sin enlace) y solo sale si la persona lo pide con ``como='abono'``.

Cómo funciona el enlace (Odoo 19, ``sale/controllers/portal.py``): es la página del pedido
``/my/orders/<id>?access_token=<token>&allow_payment=yes``. El ``access_token`` deja entrar a quien no tiene cuenta y
``allow_payment=yes`` abre solo la ventana «Pagar» (``sale_sidebar.js``). Para que esa ventana cobre el total sin firma
se ajustan TRES valores de ESA cotización (no los de la empresa): ``require_payment = True`` (pide pago en línea),
``require_signature = False`` (sin firma) y ``prepayment_percent = 1.0`` (el 100 %: nada de anticipo). Con el pago hecho
Odoo confirma la venta sola y la Zona la cierra como siempre (``cierre_pago``). Una venta ya confirmada que aún no tiene
pago (``sale``) se cobra con ``payment_amount`` = su total.
"""
from odoo import api, fields, models
from odoo.addons.dcasa_contactos.models import claves
from odoo.addons.dcasa_contactos.models import identificacion as I
from odoo.addons.dcasa_sofia.models import reglas as RS
from odoo.exceptions import UserError

from .cierre_api import ESTADOS_PARA_COBRAR

# Lo que se le agrega a la página del pedido para que abra directo la ventana «Pagar» (``sale_sidebar.js``).
ABRIR_EL_PAGO = '&allow_payment=yes'
MINIMO_CALLE = 4   # letras que hacen falta para que la calle o la barriada diga algo («Ca», «-» no dicen nada)
# Lo que la persona contesta a «¿envío o retiro?» desde el botón del enlace.
ENTREGAS_DEL_ENLACE = ('retiro', 'domicilio')


def cedula_valida(texto, tipo=None):
    """¿``texto`` es una cédula, un RUC o un pasaporte? Una sola revisión para el equipo y para el cliente
    (``dcasa_contactos/models/identificacion.py``). ``tipo``: lo que dice la ficha (``dcasa_tipo_id``), si lo dice."""
    return I.revisar(texto, tipo)['ok']


def _con_letras(texto, minimo=1):
    texto = ' '.join((texto or '').split())
    return len(texto) >= minimo and any(c.isalpha() for c in texto)


class SaleOrderEnlacePago(models.Model):
    _inherit = 'sale.order'

    dcasa_za_a_domicilio = fields.Boolean(
        'Zona: va a domicilio (el envío se ve aparte)', readonly=True, copy=False,
        help='La persona de la Zona dijo, al sacar el enlace de pago, que esta venta va a domicilio aunque la '
             'cotización todavía no tenga el envío sumado. Sirve solo para el enlace de pago: el comprobante a Caja '
             'sigue pidiendo la zona, el precio del envío y la ubicación exacta. Lo marca el sistema, nunca a mano.')


class EnlaceDePagoReglas(models.AbstractModel):
    """LAS reglas del enlace de pago, en un solo lugar: las usan la Zona (``dcasa.za.caso.za_enlace_de_pago``) y las
    vendedoras de tienda desde «Conversaciones» (``dcasa.conversacion.enlace_de_pago``, ``enlace_pago_vendedoras.py``,
    con su interruptor de Ajustes de la Zona). Ninguna mira quién llama ni el caso: eso lo revisa cada puerta antes."""
    _name = 'dcasa.enlace.pago'
    _description = 'Reglas del enlace de pago (Zona y vendedoras)'

    # ------------------------------------------------------------------
    # ¿Envío o retiro? (lo único de la entrega que le importa al enlace)
    # ------------------------------------------------------------------

    @api.private
    @api.model
    def _entrega(self, orden):
        """Cómo se entrega, para el enlace: ``retiro``, ``ferguson``, ``uno_express``, ``domicilio`` o ``''`` (falta
        decirlo). No mira
        la zona, el precio del envío ni el punto del mapa: eso no frena el enlace. Con «Envío o retiro obligatorio»
        apagado (o sin un método de retiro que escoger) lo que no dice nada se toma como a domicilio, como siempre."""
        Caso = self.env['dcasa.za.caso']
        orden = orden.sudo()
        if Caso._za_es_retiro(orden):
            return 'retiro'
        opcion = orden._dcasa_entrega_opcion()
        if opcion:
            return opcion
        if orden.dcasa_za_a_domicilio:
            return 'domicilio'
        return '' if Caso._za_lo_que_falta_para_entregar(orden) else 'domicilio'

    @api.private
    @api.model
    def _poner_retiro(self, orden):
        """«Retira en la tienda»: sin envío y con el método de retiro, así Bodega lo pone en «Para retirar en tienda» y
        no le cae a un chofer (lo mismo que «🚚 Envío › Retira en la tienda»)."""
        metodo = self.env['dcasa.za.caso']._za_metodo_retiro()
        if not metodo:
            raise UserError(self.env._(
                'No hay un método de entrega de «Retiro en tienda». Pídele a Gerencia que marque uno en '
                'Inventario › Configuración › Métodos de entrega («Es retiro en la tienda»).'))
        orden.order_line.filtered(lambda lin: lin._dcasa_es_envio()).unlink()
        orden.carrier_id = metodo
        return metodo

    @api.private
    @api.model
    def _decir_entrega(self, orden, entrega, poner_retiro=None):
        """La persona contesta «¿envío o retiro?» desde el enlace. ``retiro``: lo mismo que «Retira en la tienda» de
        la cotización (sin envío y con el método de retiro; ``poner_retiro`` lo hace, de fábrica ``_poner_retiro``).
        ``domicilio``: va a su casa; el envío se suma cuando se cotice (el enlace cobra lo que la cotización tenga)."""
        if entrega not in ENTREGAS_DEL_ENLACE:
            raise UserError(self.env._('«entrega» es «retiro» (retira en la tienda) o «domicilio» (se le lleva).'))
        orden = orden.sudo()
        Envio = self.env['dcasa.envio.reglas']
        retira = self._entrega(orden) == 'retiro'
        if entrega == 'domicilio':
            if orden.state in ('draft', 'sent') and (retira or not Envio._freno(orden)):
                antes = orden.amount_total
                Envio._pasar_a_domicilio(orden)   # ya no retira: va a su casa
                Envio._anotar_total(orden, antes)
            if not orden.dcasa_za_a_domicilio:
                orden.dcasa_za_a_domicilio = True
            return
        if retira:
            return
        if orden.state not in ('draft', 'sent'):
            raise UserError(self.env._('La venta %s ya está confirmada: el retiro en la tienda se le pone en la venta '
                                       '(«Método de entrega»), no desde el enlace.', orden.name))
        orden = Envio._tocable(orden)   # con un pago en curso, el total no se cambia
        antes = orden.amount_total
        (poner_retiro or self._poner_retiro)(orden)
        Envio._anotar_total(orden, antes)
        orden.dcasa_za_a_domicilio = False

    @api.private
    @api.model
    def _avisos(self, orden):
        """Lo que conviene mirar antes de mandar el enlace y NO lo frena: el envío que no va cobrado y el punto que le
        falta al chofer."""
        orden = orden.sudo()
        if self._entrega(orden) != 'domicilio':
            return []
        sin_tarifa = self._aviso_sin_tarifa(orden)
        avisos = [sin_tarifa] if sin_tarifa else []
        como = orden._dcasa_como_se_entrega()
        envios = orden.order_line.filtered(lambda linea: linea._dcasa_es_envio() and not linea.display_type)
        if not envios and not sin_tarifa:
            avisos.append(self.env._(
                'El enlace cobra $%(total)s: el envío a domicilio NO va incluido. Si se lo vas a cobrar, súmalo en '
                '«🚚 Envío» antes de mandar el enlace.', total=f'{orden.amount_total:,.2f}'))
        if not como['punto_confirmado']:
            avisos.append(self.env._(
                'Todavía no está la ubicación exacta del cliente (el punto en el mapa para el chofer): pídesela en '
                '«🚚 Envío». No frena el enlace.'))
        return avisos

    @api.private
    @api.model
    def _aviso_sin_tarifa(self, orden):
        """Va a domicilio a una zona SIN tarifa (2026-12-22): hay que leerlo y confirmarlo antes de que el enlace le
        llegue al cliente, o pagaría sin ese envío. ``''`` si no es el caso."""
        no_vamos = orden.sudo()._dcasa_no_vamos()
        if no_vamos:
            return self.env._(
                'A %(donde)s no vamos (Gerencia lo puso en Envíos › A dónde no vamos): no sale enlace de pago con '
                'entrega a domicilio. Ofrécele retirar en la tienda.', donde=no_vamos)
        donde = self.env['dcasa.envio.reglas']._sin_tarifa(orden)
        if not donde:
            return ''
        return self.env._(
            'El envío a %(donde)s se cotiza aparte: esa zona no tiene tarifa y NO va cobrado en el enlace (cobra '
            '%(total)s). Dile al cliente cuánto le sale ese envío antes de mandárselo.', donde=donde,
            total=f'${orden.sudo().amount_total:,.2f}')

    # ------------------------------------------------------------------
    # Los datos del cliente
    # ------------------------------------------------------------------

    @api.private
    @api.model
    def _datos_que_faltan(self, orden):
        """Lo que le falta a la cotización para sacar el enlace de pago, en palabras sencillas (lista vacía: completa).
        Mira la ficha del cliente de la venta (y la de su empresa para la cédula) y la dirección de entrega."""
        return [frase for _codigo, frase in self._faltantes(orden)]

    @api.private
    @api.model
    def _faltantes(self, orden):
        """``[(código, frase)]`` de lo que falta: ``nombre``, ``cedula``, ``correo``, ``celular``, ``entrega``,
        ``uno_express`` o ``direccion``. El código dice quién lo puede completar (``compra_cliente.py``)."""
        orden = orden.sudo()
        cliente = orden.partner_id
        faltan = []
        motivo = RS.falta_el_nombre(cliente.name)
        if motivo:
            faltan.append(('nombre', self.env._(
                'Falta el nombre y apellidos del cliente (hoy dice «%(nombre)s»: %(motivo)s).',
                nombre=(cliente.name or '').strip(), motivo=motivo) if (cliente.name or '').strip()
                else self.env._('Falta el nombre y apellidos del cliente.')))
        ficha = cliente if cliente.vat else cliente.commercial_partner_id
        if not (ficha.vat or '').strip():
            faltan.append(('cedula', self.env._('Falta la cédula del cliente.')))
        elif not cedula_valida(ficha.vat, ficha.dcasa_tipo_id):
            faltan.append(('cedula', self.env._(
                'La cédula del cliente está mal escrita («%s»): se escribe con sus guiones, como 8-123-456. Si es un '
                'pasaporte, escoge «Pasaporte» en la ficha.', ficha.vat.strip())))
        correo = (cliente.email or '').strip()
        codigo, sugerencia = cliente._dcasa_problema_del_correo(correo)
        if codigo == 'vacio':
            faltan.append(('correo', self.env._('Falta el correo electrónico del cliente.')))
        elif codigo == 'dedo' and sugerencia:
            faltan.append(('correo', self.env._(
                'Revisa el correo del cliente («%(correo)s»): ¿quisiste decir %(sugerencia)s?', correo=correo,
                sugerencia=sugerencia)))
        elif codigo:
            faltan.append(('correo', self.env._('El correo del cliente no sirve («%s»): pídele uno de verdad.',
                                                correo)))
        telefono = (cliente.phone or '').strip() or (orden.partner_shipping_id.phone or '').strip()
        if not telefono:
            faltan.append(('celular', self.env._('Falta el número de celular del cliente.')))
        elif not claves.llave_telefono(telefono):
            faltan.append(('celular', self.env._(
                'El celular del cliente no es válido («%s»): en Panamá son 8 números, como 6123-4567; si es de otro '
                'país, con + y el código del país.', telefono)))
        # Del envío, el enlace solo pregunta si es envío o retiro (2026-12-20): ni la zona, ni el precio del envío, ni
        # el punto del mapa lo frenan. Si retira en la tienda, la dirección no hace falta.
        entrega = self._entrega(orden)
        if not entrega:
            faltan.append(('entrega', self._frase_falta_entrega()))
        elif entrega != 'retiro':
            if orden._dcasa_uno_express_por_confirmar():
                faltan.append(('uno_express', self.env._(
                    'Va por Uno Express y todavía no tiene precio: pónselo en «🚚 ¿Cómo se entrega?». Sin eso el '
                    'enlace cobraría sin el envío.')))
            faltan += [('direccion', frase)
                       for frase in self._falta_en_la_direccion(orden.partner_shipping_id or cliente)]
        return faltan

    @api.private
    @api.model
    def _frase_falta_entrega(self):
        return self.env._(
            'Falta decir si es envío o retiro: toca «Retira en la tienda» si viene a buscarlo, o «Se le lleva a '
            'domicilio» si va a su casa (el enlace sale igual; el envío se puede sumar antes en «🚚 Envío»).')

    @api.private
    @api.model
    def _falta_en_la_direccion(self, destino):
        """La dirección exacta de la entrega: calle o barriada, ciudad o distrito, y el número de casa o cómo reconocer
        el sitio (lo lee el chofer)."""
        destino = destino.sudo()
        faltan = []
        if not _con_letras(destino.street, MINIMO_CALLE):
            faltan.append(self.env._('Falta la dirección exacta: la calle o la barriada.'))
        distrito = destino.dcasa_distrito if 'dcasa_distrito' in destino._fields else ''
        if not (_con_letras(destino.city) or destino.state_id or _con_letras(distrito)):
            faltan.append(self.env._('Falta la ciudad o el distrito de la dirección.'))
        referencia = destino.dcasa_referencia if 'dcasa_referencia' in destino._fields else ''
        if not ((destino.street2 or '').strip() or (referencia or '').strip()):
            faltan.append(self.env._('Falta el número de casa o cómo llegar (las indicaciones para el chofer).'))
        return faltan

    # ------------------------------------------------------------------
    # El enlace
    # ------------------------------------------------------------------

    @api.private
    @api.model
    def _exigir_cobrable(self, orden):
        """La venta se puede cobrar en línea: con algo que cobrar, sin pago ya registrado y sin vencer."""
        orden = orden.sudo()
        if orden.state not in ESTADOS_PARA_COBRAR:
            raise UserError(self.env._('La venta %s está cancelada o cerrada: no se le saca enlace de pago.',
                                       orden.name))
        if orden.currency_id.compare_amounts(orden.amount_total, 0) <= 0:
            raise UserError(self.env._('La venta %s no tiene nada que cobrar.', orden.name))
        if self.env['dcasa.za.caso']._za_pago_confirmado(orden) or orden.transaction_ids.filtered(
                lambda t: t.state in ('done', 'authorized')):
            raise UserError(self.env._('La venta %s ya tiene un pago registrado: el enlace es solo para pagar el '
                                       'total de una venta sin pagar.', orden.name))
        if orden.state in ('draft', 'sent') and orden.validity_date \
                and orden.validity_date < fields.Date.context_today(orden):
            raise UserError(self.env._('La cotización %s ya venció: rehazla a los precios de hoy antes de sacar el '
                                       'enlace de pago.', orden.name))

    @api.private
    @api.model
    def _url_de_pago(self, orden, vence=None):
        """Deja ESA venta lista para pagarse completa sin firma ni sesión y devuelve su enlace con el ``access_token``.
        Quien llama ya revisó los datos y que se pueda cobrar."""
        orden = orden.sudo()
        if orden._dcasa_no_vamos():
            raise UserError(self._aviso_sin_tarifa(orden))
        if orden._dcasa_aparte_por_confirmar():
            raise UserError(self.env._('%s Una persona tiene que confirmarlo al mandar el enlace: no se mandó nada.',
                                       self._aviso_sin_tarifa(orden)))
        # Cada enlace que sale arranca su reloj (``enlace_pago_vigencia``): vale las horas de Ajustes de la Zona.
        orden._dcasa_marcar_enlace(vence)
        if orden.state in ('draft', 'sent'):
            valores = {'require_payment': True, 'require_signature': False, 'prepayment_percent': 1.0}
            if any(orden[campo] != valor for campo, valor in valores.items()):
                orden.write(valores)
            # El enlace cobra el TOTAL o no sale: nunca un anticipo (si algo dejara la venta pidiendo menos, se dice).
            if not orden._has_to_be_paid() or orden.currency_id.compare_amounts(
                    orden._get_prepayment_required_amount(), orden.amount_total) != 0:
                raise UserError(self.env._(
                    'No se pudo dejar %s lista para pagarse completa en línea: no se sacó el enlace ni se mandó nada. '
                    'Avísale a Gerencia.', orden.name))
            extra = ABRIR_EL_PAGO
        else:   # confirmada sin pago: Odoo cobra lo que diga el enlace (el total)
            extra = f'{ABRIR_EL_PAGO}&payment_amount={orden.amount_total:.2f}'
        return orden.get_base_url() + orden.get_portal_url(query_string=extra)

    @api.private
    @api.model
    def _enlace_listo(self, orden):
        """El enlace de pago de ``orden`` o un ``UserError`` con lo que falta (para los que lo mandan al cliente)."""
        self._exigir_cobrable(orden)
        faltan = self._datos_que_faltan(orden)
        if faltan:
            raise UserError(self.env._(
                'Todavía no sale el enlace de pago. Falta:\n%s\nNo se le mandó nada al cliente: complétalo y vuelve a '
                'tocar «Enlace de pago».', '\n'.join(f'• {falta}' for falta in faltan)))
        return self._url_de_pago(orden)

    @api.private
    @api.model
    def _respuesta(self, orden):
        """Lo común de la respuesta de «Enlace de pago» (sin ``listo``/``faltan``/``enlace`` ni la orden en dict, que
        pone cada puerta): el total, el cliente, cómo se entrega, los avisos y que cobra el total."""
        como = self._entrega(orden)
        return {'total': round(orden.amount_total, 2), 'partner_id': orden.partner_id.id, 'retiro': como == 'retiro',
                'entrega': como, 'falta_entrega': not como, 'avisos': self._avisos(orden), 'cobra': 'total',
                'enviado': False, 'programado': False, 'programado_para': None, 'ya_estaba': False,
                'confirmar': None}


class ZaCasoEnlacePago(models.Model):
    _inherit = 'dcasa.za.caso'

    # Las reglas viven en ``dcasa.enlace.pago`` (una sola regla para la Zona y las vendedoras); estos nombres se quedan
    # porque la Zona (``cierre_api``) y sus pruebas los usan.

    @api.private
    @api.model
    def _za_entrega_del_enlace(self, orden):
        return self.env['dcasa.enlace.pago']._entrega(orden)

    @api.private
    @api.model
    def _za_decir_entrega(self, caso, orden, entrega):
        return self.env['dcasa.enlace.pago']._decir_entrega(
            orden, entrega, poner_retiro=lambda o: caso._za_poner_envio(o, {'retiro': True}))

    @api.private
    @api.model
    def _za_avisos_del_enlace(self, orden):
        return self.env['dcasa.enlace.pago']._avisos(orden)

    @api.private
    @api.model
    def _za_datos_que_faltan(self, orden):
        return self.env['dcasa.enlace.pago']._datos_que_faltan(orden)

    @api.private
    @api.model
    def _za_frase_falta_entrega(self):
        return self.env['dcasa.enlace.pago']._frase_falta_entrega()

    @api.private
    @api.model
    def _za_falta_en_la_direccion(self, destino):
        return self.env['dcasa.enlace.pago']._falta_en_la_direccion(destino)

    @api.private
    @api.model
    def _za_exigir_cobrable(self, orden):
        return self.env['dcasa.enlace.pago']._exigir_cobrable(orden)

    @api.private
    @api.model
    def _za_url_de_pago(self, orden):
        return self.env['dcasa.enlace.pago']._url_de_pago(orden)

    @api.private
    @api.model
    def _za_enlace_listo(self, orden):
        return self.env['dcasa.enlace.pago']._enlace_listo(orden)

    @api.model
    def za_enlace_de_pago(self, caso_id, orden_id, entrega=None, enviar=False, confirmado=False):
        """«Enlace de pago» de la pantalla. Siempre devuelve la misma forma::

            {listo, faltan, enlace, total, orden, partner_id, retiro, entrega, falta_entrega, avisos, cobra,
             enviado, programado, programado_para, ya_estaba, confirmar}

        * ``listo`` falso: ``faltan`` dice, una por una, cada cosa que falta; ``enlace`` es ``None`` y no se mandó nada
          ni se tocó el cobro de la venta. ``falta_entrega`` verdadero: solo falta contestar «¿envío o retiro?»; se
          vuelve a llamar con ``entrega='retiro'`` o ``entrega='domicilio'``.
        * ``listo`` verdadero: la venta queda lista para pagarse COMPLETA en línea (``cobra`` = ``'total'``, nunca un
          abono) y ``enlace`` es lo que se copia o se manda. ``avisos``: lo que conviene mirar y no frena (el envío que
          no va cobrado, el punto del mapa).
        * ``enviar=True``: además se lo manda al cliente por el chat del caso (lo mismo que
          ``za_enviar_pago(caso_id, orden_id, 'web')``, con todos sus frenos). ``enviado`` lo dice; ``programado``, si
          el ritmo del QR lo dejó para más tarde; ``ya_estaba``, si ese mismo enlace ya había salido. Si falta algo,
          no sale nada. Si va a una zona sin tarifa, tampoco: ``confirmar`` trae el aviso y se vuelve a llamar con
          ``confirmado=True`` cuando la persona lo leyó. Hasta entonces ``enlace`` es ``None`` también al copiarlo, y la
          venta no se puede pagar en línea."""
        usuario = self._za_quien(escribe=True)
        return self._za_enlace_de_pago(caso_id, orden_id, usuario, entrega=entrega, enviar=enviar,
                                       confirmado=confirmado is True)

    @api.private
    @api.model
    def _za_enlace_de_pago(self, caso_id, orden_id, usuario, brian_accion=None, entrega=None, enviar=False,
                           confirmado=False):
        caso = self._za_caso_para(caso_id)
        orden = self._za_orden_del_caso(caso, orden_id, estados=ESTADOS_PARA_COBRAR)
        self._za_exigir_que_no_sea_ajena(caso, orden)
        self._za_exigir_cobrable(orden)
        if entrega:
            self._za_decir_entrega(caso, orden, entrega)
            self._za_exigir_cobrable(orden)   # sin el envío, ¿queda algo que cobrar?
        faltan = self._za_datos_que_faltan(orden)
        respuesta = {'orden': self._za_orden_como_dict(orden), **self.env['dcasa.enlace.pago']._respuesta(orden)}
        if faltan:
            # Con «El cliente puede completar sus datos» (compra_cliente.py), el enlace para que los ponga él.
            return self._za_enlace_que_completa(
                caso, orden, usuario, respuesta, enviar=enviar, confirmado=confirmado, brian_accion=brian_accion) or {
                    **respuesta, 'listo': False, 'faltan': faltan, 'enlace': None}
        if confirmado:
            self.env['dcasa.envio.reglas']._confirmar_aparte(orden, usuario)
        if orden._dcasa_aparte_por_confirmar() or (enviar and not confirmado):
            sin_tarifa = self.env['dcasa.enlace.pago']._aviso_sin_tarifa(orden)
            if sin_tarifa:
                return {**respuesta, 'listo': True, 'faltan': [], 'enlace': None, 'confirmar': sin_tarifa}
        if enviar:
            envio = self._za_enviar_pago(caso_id, orden_id, 'web', usuario, brian_accion=brian_accion)
            return {**respuesta, 'listo': True, 'faltan': [], 'enlace': envio['enlace'],
                    'enviado': bool(envio.get('enviado')), 'programado': bool(envio.get('programado')),
                    'programado_para': envio.get('programado_para'), 'ya_estaba': bool(envio.get('ya_estaba'))}
        self._za_marcar_venta(caso, orden)
        enlace = self._za_url_de_pago(orden)
        caso = self._za_como(caso, usuario, brian_accion)
        caso.env['dcasa.za.evento']._anotar(
            caso, 'nota', caso.env['dcasa.conversacion']._za_canal_de(usuario),
            self.env._('Sacó el enlace de pago de %s.', orden.name), usuario, datos={'orden_id': orden.id})
        return {**respuesta, 'listo': True, 'faltan': [], 'enlace': enlace}
