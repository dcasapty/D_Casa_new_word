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

Si falta algo, se dice qué en palabras sencillas; nunca se inventa ni se rellena un dato.

Cómo funciona el enlace (Odoo 19, ``sale/controllers/portal.py``): es la página del pedido
``/my/orders/<id>?access_token=<token>&allow_payment=yes``. El ``access_token`` deja entrar a quien no tiene cuenta y
``allow_payment=yes`` abre solo la ventana «Pagar» (``sale_sidebar.js``). Para que esa ventana cobre el total sin firma
se ajustan TRES valores de ESA cotización (no los de la empresa): ``require_payment = True`` (pide pago en línea),
``require_signature = False`` (sin firma) y ``prepayment_percent = 1.0`` (el 100 %: nada de anticipo). Con el pago hecho
Odoo confirma la venta sola y la Zona la cierra como siempre (``cierre_pago``). Una venta ya confirmada que aún no tiene
pago (``sale``) se cobra con ``payment_amount`` = su total.
"""
import re

from odoo import api, fields, models
from odoo.addons.dcasa_contactos.models import claves
from odoo.addons.dcasa_contactos.models.coincidencias import CEDULA_O_RUC
from odoo.addons.dcasa_socios.models import bien_escrito as B
from odoo.addons.dcasa_sofia.models import reglas as RS
from odoo.exceptions import UserError

from .cierre_api import ESTADOS_PARA_COBRAR

# Lo que se le agrega a la página del pedido para que abra directo la ventana «Pagar» (``sale_sidebar.js``).
ABRIR_EL_PAGO = '&allow_payment=yes'
# El «DV» del RUC de una empresa («155779346-2-2026 DV7»): es parte del RUC, no estorba.
_DV = re.compile(r'-?DV-?\d{1,2}$')
MINIMO_CALLE = 4   # letras que hacen falta para que la calle o la barriada diga algo («Ca», «-» no dicen nada)


def cedula_valida(texto):
    """¿``texto`` es una cédula o un RUC de Panamá? Se normaliza como en dcasa_contactos (``llave_vat``) y se mira que
    tenga la forma de dos guiones («8-123-456», «E-8-123456», «PE-12-345», «155779346-2-2026», con o sin su DV)."""
    llave = claves.llave_vat(texto)
    if not llave:
        return False
    return bool(CEDULA_O_RUC.match(_DV.sub('', llave)))


def _con_letras(texto, minimo=1):
    texto = ' '.join((texto or '').split())
    return len(texto) >= minimo and any(c.isalpha() for c in texto)


class ZaCasoEnlacePago(models.Model):
    _inherit = 'dcasa.za.caso'

    # ------------------------------------------------------------------
    # Los datos del cliente
    # ------------------------------------------------------------------

    @api.private
    @api.model
    def _za_datos_que_faltan(self, orden):
        """Lo que le falta a la cotización para sacar el enlace de pago, en palabras sencillas (lista vacía: completa).
        Mira la ficha del cliente de la venta (y la de su empresa para la cédula) y la dirección de entrega."""
        orden = orden.sudo()
        cliente = orden.partner_id
        faltan = []
        motivo = RS.falta_el_nombre(cliente.name)
        if motivo:
            faltan.append(self.env._('Falta el nombre y apellidos del cliente (hoy dice «%(nombre)s»: %(motivo)s).',
                                     nombre=(cliente.name or '').strip(), motivo=motivo)
                          if (cliente.name or '').strip() else self.env._('Falta el nombre y apellidos del cliente.'))
        cedula = cliente.vat or cliente.commercial_partner_id.vat
        if not (cedula or '').strip():
            faltan.append(self.env._('Falta la cédula del cliente.'))
        elif not cedula_valida(cedula):
            faltan.append(self.env._('La cédula del cliente está mal escrita («%s»): se escribe con sus guiones, como '
                                     '8-123-456.', cedula.strip()))
        correo = (cliente.email or '').strip()
        codigo, sugerencia = B.problema_del_correo(correo)
        if codigo == 'vacio':
            faltan.append(self.env._('Falta el correo electrónico del cliente.'))
        elif codigo == 'dedo' and sugerencia:
            faltan.append(self.env._('Revisa el correo del cliente («%(correo)s»): ¿quisiste decir %(sugerencia)s?',
                                     correo=correo, sugerencia=sugerencia))
        elif codigo:
            faltan.append(self.env._('El correo del cliente no sirve («%s»): pídele uno de verdad.', correo))
        telefono = (cliente.phone or '').strip() or (orden.partner_shipping_id.phone or '').strip()
        if not telefono:
            faltan.append(self.env._('Falta el número de celular del cliente.'))
        elif not claves.llave_telefono(telefono):
            faltan.append(self.env._('El celular del cliente no es válido («%s»): en Panamá son 8 números, como '
                                     '6123-4567; si es de otro país, con + y el código del país.', telefono))
        if not self._za_es_retiro(orden):
            faltan += self._za_falta_en_la_direccion(orden.partner_shipping_id or cliente)
        # Envío o retiro obligatorio (2026-12-19): el enlace cobra y confirma la venta, así que antes se dice cómo se
        # entrega (a domicilio, con su zona, su precio y la ubicación exacta).
        entrega = self._za_lo_que_falta_para_entregar(orden)
        if entrega:
            faltan.append(entrega[:1].upper() + entrega[1:])
        return faltan

    @api.private
    @api.model
    def _za_falta_en_la_direccion(self, destino):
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
    def _za_exigir_cobrable(self, orden):
        """La venta se puede cobrar en línea: con algo que cobrar, sin pago ya registrado y sin vencer."""
        orden = orden.sudo()
        if orden.state not in ESTADOS_PARA_COBRAR:
            raise UserError(self.env._('La venta %s está cancelada o cerrada: no se le saca enlace de pago.',
                                       orden.name))
        if orden.currency_id.compare_amounts(orden.amount_total, 0) <= 0:
            raise UserError(self.env._('La venta %s no tiene nada que cobrar.', orden.name))
        if self._za_pago_confirmado(orden) or orden.transaction_ids.filtered(lambda t: t.state in ('done',
                                                                                                   'authorized')):
            raise UserError(self.env._('La venta %s ya tiene un pago registrado: el enlace es solo para pagar el '
                                       'total de una venta sin pagar.', orden.name))
        if orden.state in ('draft', 'sent') and orden.validity_date \
                and orden.validity_date < fields.Date.context_today(orden):
            raise UserError(self.env._('La cotización %s ya venció: rehazla a los precios de hoy antes de sacar el '
                                       'enlace de pago.', orden.name))

    @api.private
    @api.model
    def _za_url_de_pago(self, orden):
        """Deja ESA venta lista para pagarse completa sin firma ni sesión y devuelve su enlace con el ``access_token``.
        Quien llama ya revisó los datos y que se pueda cobrar."""
        orden = orden.sudo()
        if orden.state in ('draft', 'sent'):
            valores = {'require_payment': True, 'require_signature': False, 'prepayment_percent': 1.0}
            if any(orden[campo] != valor for campo, valor in valores.items()):
                orden.write(valores)
            extra = ABRIR_EL_PAGO
        else:   # confirmada sin pago: Odoo cobra lo que diga el enlace (el total)
            extra = f'{ABRIR_EL_PAGO}&payment_amount={orden.amount_total:.2f}'
        return orden.get_base_url() + orden.get_portal_url(query_string=extra)

    @api.private
    @api.model
    def _za_enlace_listo(self, orden):
        """El enlace de pago de ``orden`` o un ``UserError`` con lo que falta (para los que lo mandan al cliente)."""
        self._za_exigir_cobrable(orden)
        faltan = self._za_datos_que_faltan(orden)
        if faltan:
            raise UserError(self.env._('Para mandar el enlace de pago faltan datos del cliente:\n%s',
                                       '\n'.join(f'• {falta}' for falta in faltan)))
        return self._za_url_de_pago(orden)

    @api.model
    def za_enlace_de_pago(self, caso_id, orden_id):
        """«Enlace de pago» de la pantalla: ``{listo, faltan, enlace, orden, total}``. Con datos incompletos no cambia
        nada y dice qué falta (``listo`` falso); con todo, deja la venta lista para pagarse completa en línea y devuelve
        el enlace para copiar o mandar al cliente."""
        usuario = self._za_quien(escribe=True)
        return self._za_enlace_de_pago(caso_id, orden_id, usuario)

    @api.private
    @api.model
    def _za_enlace_de_pago(self, caso_id, orden_id, usuario, brian_accion=None):
        caso = self._za_caso_para(caso_id)
        orden = self._za_orden_del_caso(caso, orden_id, estados=ESTADOS_PARA_COBRAR)
        self._za_exigir_que_no_sea_ajena(caso, orden)
        self._za_exigir_cobrable(orden)
        respuesta = {'orden': self._za_orden_como_dict(orden), 'total': round(orden.amount_total, 2),
                     'partner_id': orden.partner_id.id, 'retiro': self._za_es_retiro(orden)}
        faltan = self._za_datos_que_faltan(orden)
        if faltan:
            return {**respuesta, 'listo': False, 'faltan': faltan, 'enlace': None}
        self._za_marcar_venta(caso, orden)
        enlace = self._za_url_de_pago(orden)
        caso = self._za_como(caso, usuario, brian_accion)
        caso.env['dcasa.za.evento']._anotar(
            caso, 'nota', caso.env['dcasa.conversacion']._za_canal_de(usuario),
            self.env._('Sacó el enlace de pago de %s.', orden.name), usuario, datos={'orden_id': orden.id})
        return {**respuesta, 'listo': True, 'faltan': [], 'enlace': enlace}
