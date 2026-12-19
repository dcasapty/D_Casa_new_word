"""Lo común de las pruebas del cierre de ventas: productos con existencias, el tope de la Zona, el envío de la
calculadora, el PDF simulado, y los pasos de la venta (confirmar, facturar, cobrar como Caja).

El puente real no está conectado: todo sale por el Worker falso de ``JuanCase`` y la guardia de salida es la simulada de
``common.py``. El PDF se simula (``_render_qweb_pdf``): no hace falta wkhtmltopdf.
"""
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch

from psycopg2.errors import InvalidSavepointSpecification

from odoo import fields
from odoo.addons.dcasa_conversaciones.models import crm_reglas as CRM
from odoo.addons.dcasa_conversaciones.models import transaccion
from odoo.addons.dcasa_envios.tests.common import importar
from odoo.sql_db import BaseCursor
from odoo.tests import new_test_user

from .common import ZaCase

RENDER = 'odoo.addons.base.models.ir_actions_report.IrActionsReport._render_qweb_pdf'
PDF = (b'%PDF-1.4 documento de prueba', 'pdf')
TEXTO_LARGO = 'x' * 4001


class CierreCase(ZaCase):
    """Un caso con su persona, productos con existencias y a Caja lista para cobrar."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.empresa = cls.env.ref('base.main_company')
        cls.itbms = cls.empresa.account_sale_tax_id
        cls.tasa = (cls.itbms.amount / 100.0) if cls.itbms and cls.itbms.amount_type == 'percent' else 0.0
        ubicacion = cls.env['stock.warehouse'].search([('company_id', '=', cls.empresa.id)], limit=1).lot_stock_id

        def producto(codigo, nombre, precio, existencias=None):
            variante = cls.env['product.product'].create({
                'name': nombre, 'default_code': codigo, 'type': 'consu', 'is_storable': existencias is not None,
                'list_price': precio, 'taxes_id': [(6, 0, cls.itbms.ids)], 'invoice_policy': 'order',
                'sale_ok': True, 'is_published': True})
            if existencias:
                cls.env['stock.quant'].with_context(inventory_mode=True).create({
                    'product_id': variante.id, 'location_id': ubicacion.id,
                    'inventory_quantity': existencias})._apply_inventory()
            return variante

        cls.cama = producto('ZC-CAMA', 'CAMA CIERRE DE PRUEBA', 300.0, existencias=5)
        cls.colchon = producto('ZC-COL', 'COLCHON CIERRE DE PRUEBA', 200.0, existencias=2)
        cls.agotado = producto('ZC-AGO', 'MESA AGOTADA DE PRUEBA', 80.0, existencias=0)
        cls.servicio_libre = producto('ZC-SIN', 'LAMPARA SIN CONTROL DE INVENTARIO', 50.0)
        cls.producto.invoice_policy = 'order'   # el de las cotizaciones de las vendedoras: se factura lo pedido
        cls.diario = cls.env['account.journal'].search([('type', 'in', ('bank', 'cash'))], limit=1)
        cls.gerencia = new_test_user(cls.env, login='za_gerencia_cierre', name='Gerencia Cierre',
                                     groups='base.group_user,dcasa_base.group_gerencia')

    def setUp(self):
        super().setUp()
        # El PDF de la cotización y el de la factura (no hace falta wkhtmltopdf).
        parche = patch(RENDER, return_value=PDF)
        parche.start()
        self.addCleanup(parche.stop)
        self.za = self.Caso.with_user(self.persona)

    # ------------------------------------------------------------------
    # El caso
    # ------------------------------------------------------------------

    def caso_de_persona(self, nombre='Marta Cierre', celular='61010001', **kw):
        """Un cliente del WhatsApp oficial ya pasado a la Zona y asignado a ``self.persona``."""
        partner, conv, lead = self.cliente(nombre, celular, temperatura=kw.pop('temperatura', CRM.CALIENTE), **kw)
        caso = self.pasar(partner, conv, lead, persona=self.persona)
        return partner, conv, lead, caso

    def lineas(self, *productos, descuento=None):
        """``[{producto_id, cantidad, descuento_pct}]`` de ``(producto, cantidad)``."""
        filas = []
        for pedido in productos:
            variante, cantidad = pedido if isinstance(pedido, tuple) else (pedido, 1)
            fila = {'producto_id': variante.id, 'cantidad': cantidad}
            if descuento is not None:
                fila['descuento_pct'] = descuento
            filas.append(fila)
        return filas

    def cotizada(self, caso, *productos, descuento=None, usuario=None, retiro=True):
        """La cotización de borrador del caso con esos productos (por la API), como ``usuario`` (la persona). Con
        ``retiro`` (de fábrica), el cliente retira en la tienda si hay ese método: sin decir cómo se entrega, el
        comprobante no se manda a Caja (plan pago → chofer, 2026-12-18)."""
        za = self.por_el_mcp(usuario or self.persona)
        datos = za.za_cotizar(caso.id, self.lineas(*(productos or (self.cama,)), descuento=descuento))
        orden = self.env['sale.order'].browse(datos['id'])
        metodo = self.env['dcasa.za.caso']._za_metodo_retiro()
        if retiro and metodo:
            orden.sudo().carrier_id = metodo
        return orden

    def completar_datos(self, partner, **cambios):
        """La ficha con los cinco datos que pide el enlace de pago (nombre y apellidos, cédula, correo, dirección exacta
        y celular; 2026-12-19). La cédula sale del id de la ficha: dos clientes de una prueba no la comparten."""
        valores = {'vat': f'8-{partner.id % 1000}-{partner.id}', 'street': 'Calle 5, Barriada El Prado',
                   'street2': 'Casa 12, portón negro', 'city': 'La Chorrera'}
        partner.sudo().write({**valores, **cambios})
        return partner

    def con_itbms(self, subtotal):
        """Lo que cuesta ``subtotal`` con el ITBMS de la empresa de prueba (sea cual sea su tasa)."""
        return round(subtotal * (1 + self.tasa), 2)

    def soltar(self, caso):
        """Quita el candado de turno (quien cotizó primero lo tiene unos minutos): para que otra persona actúe."""
        caso.sudo().write({'reclamado_por': False, 'reclamado_hasta': False})

    def tope(self, porcentaje):
        self.za_ajustes = self.env['dcasa.za.ajustes'].obtener()
        self.za_ajustes.descuento_max_pct = porcentaje

    # ------------------------------------------------------------------
    # El envío de la calculadora
    # ------------------------------------------------------------------

    def con_tarifa_aprobada(self):
        """La tarifa de prueba de ``dcasa_envios`` cargada y aprobada por Gerencia."""
        importar(self.env, self.gerencia)
        tarifa = self.env['dcasa.envio.tarifa'].search([], limit=1)
        tarifa.with_user(self.gerencia).action_aprobar()
        return tarifa

    # ------------------------------------------------------------------
    # La venta: confirmar, facturar y cobrar
    # ------------------------------------------------------------------

    def entregar_avisos(self):
        """Los avisos de Telegram de la Zona salen DESPUÉS del commit del cobro; en una prueba el commit no existe y se
        corren a mano. Solo los de la Zona: lo que otros módulos dejaron en la cola puede ser de una prueba anterior."""
        cola = self.env.cr.postcommit._funcs
        for funcion in [f for f in list(cola) if '_za_avisar_despues' in getattr(f, '__qualname__', '')]:
            cola.remove(funcion)
            funcion()

    def confirmada(self, orden):
        """La venta confirmada (con el celular y el correo que ya trae el cliente de prueba)."""
        orden.sudo().action_confirm()
        return orden

    def facturada(self, orden, publicar=True):
        """La factura de la venta (ya confirmada), publicada."""
        factura = orden.sudo()._create_invoices()
        if publicar:
            factura.action_post()
        return factura

    def cobra_caja(self, factura, monto=None, usuario=None, fecha=None):
        """Caja registra el pago con «Pagar» de siempre (como el usuario, sin sudo). ``fecha``: el día que anota Caja
        (el de Panamá); por omisión, el de hoy en UTC."""
        usuario = usuario or self.caja
        asistente = self.env['account.payment.register'].with_user(usuario).with_context(
            active_model='account.move', active_ids=factura.ids).create({
                'amount': monto or factura.amount_residual, 'journal_id': self.diario.id,
                'payment_date': fecha or fields.Date.today()})
        return asistente._create_payments()

    def cobra_caja_sin_que_la_zona_lo_vea(self, factura, **kw):
        """Un cobro que la regla automática no le da a la Zona (como un pago de antes del pase o de antes de la regla
        del 2026-12-18): para probar el cierre a mano y las revisiones M6."""
        with patch.object(type(self.env['dcasa.za.caso']), '_za_caso_abierto_del_cliente',
                          return_value=self.env['dcasa.za.caso']):
            return self.cobra_caja(factura, **kw)

    @contextmanager
    def commit_de_verdad(self):
        """Simula el COMMIT y el ROLLBACK REALES de ``dcasa_conversaciones.models.transaccion`` (fuera de pruebas son de
        verdad; dentro, ``confirmar()`` y ``deshacer()`` no hacen nada y por eso las pruebas no veían el problema): un
        COMMIT destruye los savepoints abiertos, y al salir de su ``with`` el ``RELEASE`` revienta («no such
        savepoint»). Aquí, ``confirmar`` y ``deshacer`` sí llegan al cursor; cada uno anota CUÁNTOS savepoints había
        abiertos (los que abrió ``cr.savepoint()`` dentro de este contexto) y el savepoint que lo vivió revienta al
        cerrarse, igual que en producción. Devuelve ``SimpleNamespace(commits, rollbacks)``: listas con ese número.

        Una operación que no debe confirmar nada (el cierre de la venta, que corre dentro del pago) deja las dos
        listas vacías; una que envía por el QR confirma, pero solo con cero savepoints abiertos."""
        simulador = SimpleNamespace(commits=[], rollbacks=[])
        abiertos = []
        original = BaseCursor.savepoint

        def eventos():
            return len(simulador.commits) + len(simulador.rollbacks)

        def savepoint(cr, flush=True):
            punto = original(cr, flush)
            abiertos.append(punto)
            nacio = eventos()
            cerrar = punto._close

            def _close(rollback):
                if eventos() > nacio:   # un COMMIT o ROLLBACK lo destruyó mientras estaba abierto
                    punto.closed = True
                    raise InvalidSavepointSpecification('no such savepoint')
                return cerrar(rollback)
            punto._close = _close
            return punto

        def con_abiertos():
            return sum(1 for punto in abiertos if not punto.closed)

        def commit():
            simulador.commits.append(con_abiertos())
            self.env.flush_all()
            self.env.invalidate_all()

        def rollback():
            simulador.rollbacks.append(con_abiertos())

        with patch.object(transaccion, 'modulo_odoo', SimpleNamespace(current_test=None)), \
                patch.object(BaseCursor, 'savepoint', savepoint), \
                patch.object(self.env.cr, 'commit', commit), patch.object(self.env.cr, 'rollback', rollback):
            yield simulador

    def telegram(self, *usuarios):
        """Vincula a esas personas a Telegram (con un chat falso) y devuelve la lista de lo que se les mandó."""
        enviados = []
        Enlace = self.env['brian.telegram.enlace'].sudo()
        for n, usuario in enumerate(usuarios, start=1):
            Enlace.create({'user_id': usuario.id, 'chat_id': f'9{usuario.id}{n}'})
        parche = patch.object(type(Enlace), '_enviar', lambda _e, chat_id, texto, botones=None:
                              enviados.append((chat_id, texto)) or {'ok': True})
        parche.start()
        self.addCleanup(parche.stop)
        return enviados

    def eventos(self, caso, tipo=None):
        dominio = [('caso_id', '=', caso.id)] + ([('tipo', '=', tipo)] if tipo else [])
        return self.Evento.sudo().search(dominio, order='id')
