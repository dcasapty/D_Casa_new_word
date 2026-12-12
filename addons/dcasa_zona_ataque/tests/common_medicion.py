"""Lo común de las pruebas de la medición de la Zona de Ataque: facturas pagadas en el día que se quiera, cifras de la
comisión, notas de crédito, pedidos con su factura y mensajes de la Zona en una fecha.

REGLA DEL 2026-12-12: una venta solo es de la Zona si la Zona le escribió al cliente ANTES del pago. Por eso
``factura()``
deja, por omisión, que la Zona le haya escrito (un mensaje directo en el chat, sin tocar el estado del caso) justo
antes de
pagar: las pruebas que tratan de la comisión, los resultados o las devoluciones parten de una venta que SÍ es de la
Zona.
Las pruebas de la regla misma pasan ``escribio=False``.

Todo con el reloj congelado (``AHORA``: lunes 7 de diciembre de 2026, 10:00 a. m. en Panamá). Los cobros llevan su
propia fecha (``payment_date``), así que se puede probar «a los 30 días justos» sin mover el reloj."""
import itertools
from datetime import date, timedelta

from odoo import fields
from odoo.addons.dcasa_base.models.enlace_factura import CLAVE_ENLACE, ENLACE
from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM

from .common import ZaCase

DIA_DEL_PASE = date(2026, 12, 7)   # AHORA en Panamá


def dia(n):
    """El día ``n`` después del pase (0 = el día del pase)."""
    return DIA_DEL_PASE + timedelta(days=n)


class MedicionCase(ZaCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.Atribucion = cls.env['dcasa.za.atribucion']
        cls.Libro = cls.env['dcasa.za.comision.movimiento']
        cls.Reglas = cls.env['dcasa.za.comision.reglas']
        cls.Caso = cls.env['dcasa.za.caso']
        cls.cama = cls.env['product.product'].create({
            'name': 'Cama de la medición', 'type': 'consu', 'invoice_policy': 'order', 'list_price': 100.0,
            'taxes_id': [(5, 0, 0)]})

    # ------------------------------------------------------------------
    # Las cifras de la comisión
    # ------------------------------------------------------------------

    def cifras(self, comision=None, tienda=None, bono=None, desde=None):
        """Gerencia guarda una versión de las cifras (vacío = no se puso): ``comision`` = venta cerrada por el chat,
        ``tienda`` = venta en tienda de un cliente al que la Zona le escribió, ``bono`` = bono por meta."""
        valores = {'comision_pct': comision or 0.0, 'tienda_pct': tienda or 0.0, 'bono_pct': bono or 0.0}
        if desde:
            valores['vigente_desde'] = desde
        return self.Reglas.with_user(self.gerente).create(valores)

    # ------------------------------------------------------------------
    # Ventas
    # ------------------------------------------------------------------

    def pedido(self, partner, precio=100.0, usuario=None, **extra):
        """Un pedido en borrador (no se confirma: no hace falta) con una cama al precio dado."""
        return self.env['sale.order'].create({
            'partner_id': partner.id, 'user_id': (usuario or self.vendedora).id,
            'order_line': [(0, 0, {'product_id': self.cama.id, 'product_uom_qty': 1, 'price_unit': precio})], **extra})

    def factura(self, partner, precio=100.0, cobro=None, pagar=True, vendedora=None, orden=None, monto=None,
                escribio=True):
        """Una factura de cliente publicada. Con ``orden``, ligada a sus líneas (así la venta sabe de qué pedido viene).
        Pagada el día ``cobro`` (por defecto el del pase); con ``monto`` el pago es parcial (un abono). Con ``escribio``
        (por omisión) la Zona ya le escribió al cliente antes de pagar, como exige la regla; ``False`` = no le
        escribió."""
        cobro = cobro or DIA_DEL_PASE
        if escribio:
            for caso in self.Caso.sudo().search([('partner_id', '=', partner.id)]):
                self.la_zona_ya_le_escribio(caso)
        linea = {'product_id': self.cama.id, 'quantity': 1, 'price_unit': precio}
        if orden:
            linea['sale_line_ids'] = [(6, 0, orden.order_line.ids)]
        valores = {'move_type': 'out_invoice', 'partner_id': partner.id, 'invoice_date': cobro,
                   'invoice_line_ids': [(0, 0, linea)]}
        if vendedora:
            valores['invoice_user_id'] = vendedora.id
        # El enlace con el pedido lo pone el sistema al facturar: aquí, la llave interna de dcasa_base.
        factura = self.env['account.move'].with_context(**{CLAVE_ENLACE: ENLACE}).create(valores)
        factura.action_post()
        if pagar:
            self.pagar(factura, cobro, monto)
        return factura

    def pagar(self, factura, cobro, monto=None):
        asistente = {'payment_date': cobro}
        if monto is not None:
            asistente['amount'] = monto
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=factura.ids).create(asistente)._create_payments()

    def nota_de_credito(self, factura, precio=None, fecha=None):
        """Una nota de crédito publicada de la factura (total, o parcial si se da el ``precio`` sin ITBMS)."""
        nota = factura._reverse_moves([{'invoice_date': fecha or DIA_DEL_PASE, 'date': fecha or DIA_DEL_PASE}])
        if precio is not None:
            nota.invoice_line_ids.price_unit = precio
        nota.action_post()
        return nota

    # ------------------------------------------------------------------
    # La Zona le escribe al cliente
    # ------------------------------------------------------------------

    def zona_escribe_el(self, caso, momento, texto='Hola, ¿seguimos con tu cama?', usuario=None, responde=False):
        """Un mensaje de la persona por el QR enviado en ``momento`` (UTC, texto): un mensaje de verdad por la API de la
        Zona, con el reloj puesto en ese momento. Con ``responde``, el cliente le contesta un minuto después: solo los
        mensajes que dependieron de una respuesta del cliente renuevan los 30 días (``AR.ultimo_que_renueva``)."""
        from freezegun import freeze_time  # noqa: PLC0415
        with freeze_time(momento):
            enviado = self.Caso.with_user(usuario or caso.persona_id or self.persona).za_enviar(
                caso.id, f'{texto} {momento}')
            if responde:
                self.cliente_escribe_el(caso, momento, minutos=1)
            return enviado

    _numeros_de_mensaje = itertools.count(1)

    def la_zona_le_escribio(self, caso, momento=None, usuario=None, autor='vendedora'):
        """Un mensaje de la Zona YA enviado, escrito directo en el chat del QR (a diferencia de ``zona_escribe_el``, no
        pasa por los frenos ni cambia el estado del caso: sirve para probar la atribución sin mover el embudo).
        ``autor='bot'`` es Juan en modo Zona; ``'vendedora'``, una persona o un agente de la Zona (``usuario``, por
        omisión
        la persona del caso). ``momento``: UTC, por omisión ahora."""
        caso = caso.sudo()
        chat = caso.conversacion_id
        if not chat:
            chat = self.Conversacion._dcasa_conversacion_qr(caso.partner_id, crear=True)
            caso.invalidate_recordset()
            if not caso.conversacion_id:   # un caso ya cerrado no engancha solo el chat que se crea
                caso._ligar_chat_qr(chat)
        usuario = usuario or caso.persona_id or self.persona
        return self.Mensaje.create({
            'conversacion_id': chat.id, 'id_mensaje': f'za.med.{next(self._numeros_de_mensaje)}',
            'direccion': 'saliente', 'autor': autor, 'tipo': 'mensaje', 'texto': 'Hola, ¿seguimos con tu cama?',
            'estado_envio': 'enviado', 'ts': momento or fields.Datetime.now(),
            'usuario_id': usuario.id if autor == 'vendedora' else False})

    def la_zona_ya_le_escribio(self, caso):
        """Deja escrito UN mensaje de la Zona si el caso todavía no tiene ninguno (ver ``factura``)."""
        chat = caso.sudo().conversacion_id
        usuarios = self.persona | self.persona2 | self.agente | caso.sudo().persona_id
        if chat and self.Mensaje.sudo().search_count([
                ('conversacion_id', '=', chat.id), ('tipo', '=', 'mensaje'), ('direccion', '=', 'saliente'),
                ('estado_envio', '=', 'enviado'), '|', ('autor', '=', 'bot'), ('usuario_id', 'in', usuarios.ids)],
                limit=1):
            return
        self.la_zona_le_escribio(caso)

    def cliente_escribe_el(self, caso, momento, texto='Sí, cuéntame más', minutos=0):
        """El cliente le escribe a la Zona por el QR (``minutos`` después de ``momento``, UTC)."""
        from freezegun import freeze_time  # noqa: PLC0415
        with freeze_time(momento):
            return self.del_cliente(caso.conversacion_id, texto, minutos=minutos)

    # ------------------------------------------------------------------
    # Clientes
    # ------------------------------------------------------------------

    def caso_nuevo(self, nombre='Marta Medida', celular='61100001', persona=None, motivo='caliente', **kw):
        """Un cliente del WhatsApp oficial que Sofía ya pasó a la Zona: ``(partner, chat oficial, oportunidad,
        caso)``. El chat empezó hace dos días y la ventana de 24 horas se venció hace seis horas (así la ruta queda en
        orden)."""
        partner, conv, lead = self.cliente(nombre, celular, temperatura=kw.pop('temperatura', CRM.CALIENTE), **kw)
        ahora = fields.Datetime.now()
        conv.write({'inicio': ahora - timedelta(days=2)})
        caso = self.pasar(partner, conv, lead, motivo=motivo, persona=persona or self.persona,
                          desde=ahora - timedelta(hours=6))
        return partner, conv, lead, caso

    def caso_propio(self, nombre='Rita Propia', celular='61100099', persona=None):
        """Un cliente que consiguió la propia Zona (sin Juan ni vendedora)."""
        partner = self.Partner.create({'name': nombre, 'phone': f'+507 {celular[:4]}-{celular[4:]}',
                                       'email': f'{celular}@example.com'})
        return partner, self.Caso._abrir(partner, 'propio', ingreso_por='persona', origen='propio',
                                         usuario=persona or self.persona, canal='pantalla', persona=persona or
                                         self.persona)
