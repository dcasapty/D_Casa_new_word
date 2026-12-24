"""Pago semanal a los choferes (el dueño, 2026-12-23): todo el envío que paga el cliente es del chofer.

Lo que se prueba: el chofer ve en su aplicación el envío de cada viaje y lo que tiene por cobrar en la semana, solo con
el ajuste encendido y nunca nada del cliente antes de tomar; el cierre semanal de Gerencia suma por chofer y por semana
y «Marcar pagada la semana» paga con el flujo de siempre, nunca dos veces, nunca sin contacto y nunca un agente de IA;
y los dos lados (Gerencia y el chofer) ven la misma cuenta. Datos inventados.
"""
from datetime import date, datetime
from unittest.mock import patch

import pytz

from odoo.addons.dcasa_base import DCASA_TZ
from odoo.addons.dcasa_choferes.motor import reglas
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, tagged

from .common import FLETE, CuentasComun
from .test_permisos import LISTA, PIN

CIFRA = f'B/. {FLETE:,.2f}'


class PagoComun(CuentasComun):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ajustes.pago_chofer_ve = True
        cls.Semana = cls.env['dcasa.chofer.semana']
        hoy = datetime.now(pytz.timezone(DCASA_TZ)).date()
        cls.lunes = reglas.inicio_de_semana(hoy, 0)

    def semana_de(self, chofer, usuario=None):
        self.env.invalidate_all()
        return self.Semana.with_user(usuario or self.contadora).search(
            [('chofer_id', '=', chofer.id), ('semana', '=', self.lunes)])

    def ventana_de_pago(self, chofer, usuario=None):
        """«Marcar pagada la semana» como la toca la persona: el botón manda lo que ve y abre la ventana."""
        usuario = usuario or self.contadora
        fila = self.semana_de(chofer, usuario)
        accion = fila.with_context(visto_chofer=fila.chofer_id.id, visto_semana=str(fila.semana),
                                   visto_monto=fila.monto_pendiente).action_pagar_semana()
        self.assertEqual((accion['res_model'], accion['target']), ('dcasa.chofer.semana.pago', 'new'))
        return self.env['dcasa.chofer.semana.pago'].with_user(usuario).browse(accion['res_id'])

    def pagar_semana(self, chofer):
        return self.ventana_de_pago(chofer).action_pagar()

    def facturas_de_proveedor(self):
        return self.env['account.move'].search_count([('move_type', '=', 'in_invoice')])


@tagged('post_install', '-at_install')
class TestElChoferVeSuPago(PagoComun):

    def test_apagado_de_fabrica_no_sale_ningun_pago(self):
        self.ajustes.pago_chofer_ve = False
        _pedido, _deuda, entrega = self.envio(self.luis)
        self.assertNotIn('pago', entrega._vista_historial())
        self.assertEqual(self.luis._pago_de_la_semana(), {})
        self.assertFalse(self.env['dcasa.chofer.ajustes'].default_get(['pago_chofer_ve'])['pago_chofer_ve'])

    def test_antes_de_tomar_ve_el_monto_y_nada_del_cliente(self):
        pedido, salida = self.venta(self.cliente_envio, [(self.cama, 1), (self.flete, 1)])
        entrega = self.disponible(salida)
        vista = entrega._vista_disponible()
        self.assertEqual(vista['pago'], {'estado': 'te_pagan', 'monto': CIFRA, 'frase': ''})
        self.assertEqual(set(vista) - set(reglas.CLAVES_DISPONIBLE), set())
        for privada in ('cliente', 'direccion', 'telefono', 'referencia', 'recibe', 'waze', 'google'):
            self.assertNotIn(privada, vista)
        self.assertNotIn(pedido.name, str(vista))
        self.assertNotIn(f'{pedido.amount_total:.2f}', str(vista))

    def test_tomado_te_pagan_y_entregado_por_pagarte(self):
        _pedido, deuda, entrega = self.envio(self.luis, resultado=None)
        self.assertEqual(entrega._vista_tomada()['pago'], {'estado': 'te_pagan', 'monto': CIFRA, 'frase': ''})
        entrega._marcar(self.luis, 'entregada')
        self.assertEqual(entrega._vista_historial()['pago'],
                         {'estado': 'por_pagarte', 'monto': CIFRA, 'frase': 'Por pagarte'})
        self.ventana(deuda).action_pagar()
        pago = entrega._vista_historial()['pago']
        hoy = datetime.now(pytz.timezone(DCASA_TZ))
        self.assertEqual(pago, {'estado': 'pagado', 'monto': CIFRA, 'frase': f'Pagado el {hoy:%d/%m}'})

    def test_pagado_a_otro_contacto_no_dice_que_se_le_pago(self):
        _pedido, deuda, entrega = self.envio(self.luis)
        ventana = self.ventana(deuda)
        ventana.chofer_id = self.otro_contacto
        ventana.action_pagar()
        self.assertEqual(entrega._vista_historial()['pago']['estado'], 'revision')
        # Arriba de su Historial tampoco cuenta como pagado, y la semana de Gerencia lo dice aparte.
        suyo = self.luis._pago_de_la_semana()
        self.assertEqual((suyo['pagado'], suyo['por_cobrar']), ('B/. 0.00', 'B/. 0.00'))
        fila = self.semana_de(self.luis)
        self.assertEqual((fila.monto_pagado, fila.monto_pagado_otro, fila.estado), (0, FLETE, 'pagada_otro'))
        cuenta = self.Cuenta.browse(deuda.id)
        self.assertEqual((cuenta.monto_pagado, cuenta.monto_pagado_otro, cuenta.pagado_a_otro), (0, FLETE, True))
        self.assertEqual(cuenta.monto_pendiente + cuenta.monto_por_decidir + cuenta.monto_pagado
                         + cuenta.monto_pagado_otro, cuenta.monto)

    def test_viaje_fallido_lo_decide_la_tienda_salvo_el_ajuste(self):
        _pedido, _deuda, entrega = self.envio(self.luis, resultado='no_estuvo', nota='No abrió nadie')
        self.assertEqual(entrega._vista_historial()['pago'],
                         {'estado': 'revision', 'monto': '', 'frase': 'Lo decide la tienda'})
        self.assertEqual(self.semana_de(self.luis).monto_pendiente, 0)
        self.assertEqual(self.semana_de(self.luis).monto_por_decidir, FLETE)
        self.ajustes.pago_fallido = True
        self.assertEqual(entrega._vista_historial()['pago']['estado'], 'por_pagarte')
        self.assertEqual(self.semana_de(self.luis).monto_pendiente, FLETE)

    def test_sin_linea_de_envio_dice_sin_envio_cobrado_y_nunca_cero(self):
        _pedido, salida = self.venta(self.cliente_envio, [(self.cama, 1)], metodo=self.metodo_envio)
        entrega = self.disponible(salida)
        pago = entrega._vista_disponible()['pago']
        self.assertEqual(pago, {'estado': 'sin_envio', 'monto': '', 'frase': 'Sin envío cobrado'})
        self.assertNotIn('0.00', str(pago))

    def test_envio_facturado_antes_de_poner_la_cuenta_queda_por_confirmar(self):
        # ``pedido_flete`` se facturó en la preparación, antes de poner la cuenta: su envío quedó en ventas.
        entrega = self.disponible(self.entrega_flete)
        self.assertEqual(entrega._vista_disponible()['pago'],
                         {'estado': 'por_confirmar', 'monto': '', 'frase': 'Pago por confirmar con la tienda'})

    def test_con_los_envios_por_pagar_apagados_no_se_dice_ninguna_cifra(self):
        _pedido, salida = self.venta(self.cliente_envio, [(self.cama, 1), (self.flete, 1)])
        entrega = self.disponible(salida)
        self.env.company.sudo().dcasa_envio_cuenta_pasivo_id = False
        self.assertNotIn('pago', entrega._vista_disponible())

    def test_solo_pasa_la_forma_del_pago(self):
        self.assertIsNone(reglas.pago_limpio({'estado': 'inventado', 'monto': 'B/. 1.00'}))
        self.assertIsNone(reglas.pago_limpio({'estado': 'te_pagan', 'monto': 5}))
        self.assertIsNone(reglas.pago_limpio('B/. 5.00'))
        limpio = reglas.pago_limpio({'estado': 'te_pagan', 'monto': 'B/. 5.00', 'venta': 'S00001', 'total': 99})
        self.assertEqual(limpio, {'estado': 'te_pagan', 'monto': 'B/. 5.00', 'frase': ''})
        self.assertEqual(reglas.monto_txt(0), '')
        self.assertEqual(reglas.monto_txt(1234.5), 'B/. 1,234.50')


@tagged('post_install', '-at_install')
class TestCierreSemanal(PagoComun):

    def test_una_fila_por_chofer_y_semana_con_sus_sumas(self):
        self.mario.contacto_pago_id = self.contacto_mario
        self.envio(self.luis)
        _p, deuda, _e = self.envio(self.luis)
        self.envio(self.mario)
        self.envio(self.luis, resultado=None)   # va en camino: por decidir
        self.ventana(deuda).action_pagar()
        fila = self.semana_de(self.luis)
        self.assertEqual(len(fila), 1)
        self.assertEqual((fila.viajes, fila.monto_pendiente, fila.monto_pagado, fila.monto_por_decidir),
                         (2, FLETE, FLETE, FLETE))
        self.assertEqual((fila.estado, fila.semana_fin, fila.contacto_pago_id),
                         ('por_pagar', date.fromordinal(self.lunes.toordinal() + 6), self.contacto_luis))
        self.assertEqual(len(fila.cuenta_ids), 3)
        self.assertEqual(self.semana_de(self.mario).monto_pendiente, FLETE)

    def test_marcar_pagada_la_semana_paga_todo_lo_por_pagar_de_ese_chofer(self):
        self.mario.contacto_pago_id = self.contacto_mario
        _p1, deuda1, _e1 = self.envio(self.luis)
        _p2, deuda2, _e2 = self.envio(self.luis)
        _p3, de_mario, _e3 = self.envio(self.mario)
        _p4, en_camino, _e4 = self.envio(self.luis, resultado=None)
        antes = self.facturas_de_proveedor()
        ventana = self.ventana_de_pago(self.luis)
        self.assertEqual((ventana.chofer_id, ventana.semana, ventana.monto, ventana.contacto_pago_id),
                         (self.luis, self.lunes, 2 * FLETE, self.contacto_luis))
        self.assertEqual(self.facturas_de_proveedor(), antes, 'abrir la ventana no paga nada')
        aviso = ventana.action_pagar()
        self.assertEqual(aviso['params']['type'], 'success')
        self.assertIn('2 envío(s)', aviso['params']['message'])
        self.env.invalidate_all()
        for deuda in (deuda1, deuda2):
            self.assertEqual((deuda.estado, deuda.chofer_id, deuda.pagado_por),
                             ('pagado', self.contacto_luis, self.contadora))
            self.assertEqual(deuda.pago_id.journal_id, self.diario)
            self.assertEqual(deuda.pago_id.amount, FLETE)
        self.assertEqual((de_mario.estado, en_camino.estado), ('por_pagar', 'por_pagar'))
        self.assertEqual(self.facturas_de_proveedor(), antes + 2)
        fila = self.semana_de(self.luis)
        self.assertEqual((fila.monto_pendiente, fila.monto_pagado, fila.estado), (0, 2 * FLETE, 'por_decidir'))

    def test_nunca_dos_veces(self):
        self.envio(self.luis)
        ventana = self.ventana_de_pago(self.luis)
        otra = self.ventana_de_pago(self.luis)   # dos personas con la ventana abierta a la vez
        ventana.action_pagar()
        antes = self.facturas_de_proveedor()
        with self.assertRaisesRegex(UserError, 'Esto cambió'):
            otra.action_pagar()
        with self.assertRaises(UserError):
            self.semana_de(self.luis).action_pagar_semana()
        self.assertEqual(self.facturas_de_proveedor(), antes)

    def test_si_cambio_lo_que_la_persona_vio_no_paga_y_lo_dice(self):
        _p, deuda, _e = self.envio(self.luis)
        fila = self.semana_de(self.luis)
        # La fila que la persona tenía en pantalla ya no dice lo mismo (otro chofer, otra semana u otro monto).
        for visto in ({'visto_chofer': self.mario.id, 'visto_semana': str(fila.semana), 'visto_monto': FLETE},
                      {'visto_chofer': self.luis.id, 'visto_semana': '2020-01-06', 'visto_monto': FLETE},
                      {'visto_chofer': self.luis.id, 'visto_semana': str(fila.semana), 'visto_monto': FLETE + 1}):
            with self.subTest(visto=visto), self.assertRaisesRegex(UserError, 'Esto cambió'):
                fila.with_context(**visto).action_pagar_semana()
        # Con la ventana abierta entra otro envío por pagar: el monto ya no es el que vio.
        ventana = self.ventana_de_pago(self.luis)
        _p2, otra_deuda, _e2 = self.envio(self.luis)
        antes = self.facturas_de_proveedor()
        with self.assertRaisesRegex(UserError, 'Esto cambió'):
            ventana.action_pagar()
        self.assertEqual((deuda.estado, otra_deuda.estado, self.facturas_de_proveedor()),
                         ('por_pagar', 'por_pagar', antes))

    def test_sin_contacto_para_pagarle_no_paga_nada_y_lo_dice(self):
        _p, deuda, _e = self.envio(self.mario)
        antes = self.facturas_de_proveedor()
        with self.assertRaisesRegex(UserError, 'Contacto para pagarle'):
            self.pagar_semana(self.mario)
        self.assertEqual((deuda.estado, self.facturas_de_proveedor()), ('por_pagar', antes))

    def test_sin_diario_no_paga_nada(self):
        _p, deuda, _e = self.envio(self.luis)
        self.env.company.sudo().dcasa_envio_diario_id = False
        with self.assertRaisesRegex(UserError, 'diario'):
            self.pagar_semana(self.luis)
        self.assertEqual(deuda.estado, 'por_pagar')

    def test_solo_paga_contabilidad_o_gerencia_y_nunca_un_agente(self):
        _p, deuda, _e = self.envio(self.luis)
        fila = self.semana_de(self.luis)
        for usuario in (self.vend, self.zona, self.sin_rol, self.bodeguero):
            with self.subTest(usuario=usuario.login), self.assertRaises(AccessError):
                self.Semana.with_user(usuario).browse(fila.id).action_pagar_semana()
        ventana = self.ventana_de_pago(self.luis)
        for usuario in (self.vend, self.zona, self.sin_rol, self.bodeguero):
            with self.subTest(ventana=usuario.login), self.assertRaises(AccessError):
                ventana.with_user(usuario).action_pagar()
        with patch.object(type(self.env['res.users']), '_brian_es_agente', lambda self: True):
            with self.assertRaisesRegex(AccessError, 'agente de IA'):
                fila.action_pagar_semana()
            with self.assertRaisesRegex(AccessError, 'agente de IA'):
                ventana.action_pagar()
        self.assertEqual(deuda.estado, 'por_pagar')
        herramientas = self.env['brian.herramientas']._todas()
        self.assertFalse([nombre for nombre in herramientas if 'semana' in nombre],
                         'pagar la semana no es una herramienta de Brian ni del MCP')

    def test_la_semana_empieza_el_dia_del_ajuste(self):
        self.assertEqual(reglas.inicio_de_semana(date(2026, 12, 23), 0), date(2026, 12, 21))
        self.assertEqual(reglas.inicio_de_semana(date(2026, 12, 23), 6), date(2026, 12, 20))
        self.assertEqual(reglas.inicio_de_semana(date(2026, 12, 21), 0), date(2026, 12, 21))
        self.assertEqual(reglas.inicio_de_semana(date(2026, 12, 23), 3), date(2026, 12, 17))
        self.assertEqual(reglas.inicio_de_semana(date(2026, 12, 23), 'x'), date(2026, 12, 21))
        _p, deuda, _e = self.envio(self.luis)
        hoy = datetime.now(pytz.timezone(DCASA_TZ)).date()
        for empieza in range(7):
            self.ajustes.pago_semana_empieza = str(empieza)
            self.env.invalidate_all()
            with self.subTest(empieza=empieza):
                self.assertEqual(self.Cuenta.browse(deuda.id).semana, reglas.inicio_de_semana(hoy, empieza))

    def test_se_filtra_se_agrupa_y_se_exporta(self):
        _p, deuda, _e = self.envio(self.luis)
        self.ventana(deuda).action_pagar()
        self.envio(self.luis)
        Cuenta = self.Cuenta.with_user(self.contadora)
        grupos = Cuenta.formatted_read_group(
            [('chofer_id', '=', self.luis.id)], ['semana:day', 'chofer_id'],
            ['monto_pendiente:sum', 'monto_pagado:sum'])
        self.assertEqual([(g['monto_pendiente:sum'], g['monto_pagado:sum']) for g in grupos], [(FLETE, FLETE)])
        self.assertEqual(Cuenta.search_count([('chofer_id', '=', self.luis.id), ('situacion', '=', 'pagado')]), 1)
        campos = ['chofer_id', 'orden_id', 'cliente_id', 'fecha', 'semana', 'monto', 'situacion', 'pagado_el',
                  'pagado_por_id']
        # Exportar a Excel es de Gerencia y de los administradores (``base.group_allow_export``); contabilidad sola, no.
        with self.assertRaises(UserError):
            Cuenta.search([('envio_id', '=', deuda.id)]).export_data(campos)
        filas = self.Cuenta.with_user(self.ger).search([('envio_id', '=', deuda.id)]).export_data(campos)['datas']
        semanas = self.Semana.with_user(self.ger).search([('chofer_id', '=', self.luis.id)]).export_data(
            ['semana', 'chofer_id', 'viajes', 'monto_pendiente', 'monto_pagado', 'estado'])['datas']
        self.assertEqual(semanas[0][1:5], ['Luis Inventado', 2, FLETE, FLETE])
        self.assertEqual(len(filas), 1)
        fila = dict(zip(campos, filas[0], strict=True))
        self.assertEqual((fila['chofer_id'], fila['monto'], fila['pagado_por_id']),
                         ('Luis Inventado', FLETE, 'Contadora Cuentas'))
        self.assertTrue(all(fila[campo] for campo in campos), fila)
        for tipo in ('list', 'form', 'search', 'pivot', 'graph'):
            with self.subTest(tipo=tipo):
                self.assertIn('<' + tipo, self.Semana.with_user(self.contadora).get_view(view_type=tipo)['arch'])
        buscar = self.Semana.with_user(self.contadora).get_view(view_type='search')['arch']
        self.assertIn('visto_monto', self.Semana.with_user(self.contadora).get_view(view_type='list')['arch'])
        self.assertIn('<form', self.env['dcasa.chofer.semana.pago'].with_user(self.contadora).get_view(
            view_type='form')['arch'])
        for filtro in ('por_pagar', 'pagadas', 'pagadas_otro', 'semana', 'por_semana', 'por_chofer'):
            self.assertIn(f'name="{filtro}"', buscar)

    def test_el_chofer_y_las_vendedoras_no_llegan_al_cierre(self):
        self.envio(self.luis)
        for usuario in (self.vend, self.zona, self.sin_rol, self.portal):
            with self.subTest(usuario=usuario.login), self.assertRaises(AccessError):
                self.Semana.with_user(usuario).search([])


@tagged('post_install', '-at_install')
class TestLosDosLadosVenLoMismo(PagoComun, HttpCase):

    def entrar(self, chofer):
        self.opener.cookies.clear()
        token = self.csrf_de(self.url_open('/choferes').text)
        respuesta = self.url_open('/choferes/entrar', data={'csrf_token': token, 'celular': chofer.celular,
                                                            'pin': PIN}, allow_redirects=False)
        self.assertEqual((respuesta.status_code, respuesta.headers['Location']), (303, LISTA))

    def test_gerencia_y_el_chofer_ven_la_misma_semana(self):
        _p1, pagada, e1 = self.envio(self.luis)
        _p2, _pendiente, e2 = self.envio(self.luis)
        _p3, _otra, e3 = self.envio(self.luis)
        _p4, a_otro, e4 = self.envio(self.luis)
        self.envio(self.mario)   # lo de otro chofer no entra en la cuenta de Luis
        self.ventana(pagada).action_pagar()
        ventana = self.ventana(a_otro)
        ventana.chofer_id = self.otro_contacto
        ventana.action_pagar()
        fila = self.semana_de(self.luis)
        self.assertEqual((fila.monto_pendiente, fila.monto_pagado, fila.monto_pagado_otro),
                         (2 * FLETE, FLETE, FLETE))
        # Lo pagado a otro contacto: Gerencia lo ve aparte y el chofer lee «Pagado a otro contacto», en ningún total.
        self.assertEqual(e4._vista_historial()['pago']['estado'], 'revision')
        # Lo que el chofer lee arriba de su Historial.
        suyo = self.luis._pago_de_la_semana()
        self.assertEqual(suyo['por_cobrar'], f'B/. {fila.monto_pendiente:,.2f}')
        self.assertEqual(suyo['pagado'], f'B/. {fila.monto_pagado:,.2f}')
        # Y viaje por viaje: el mismo monto y el mismo estado que la fila de Gerencia.
        por_viaje = {c.entrega_id: c for c in fila.cuenta_ids}
        sumas = {'por_pagarte': 0.0, 'pagado': 0.0}
        for entrega in (e1, e2, e3):
            pago = entrega._vista_historial()['pago']
            cuenta = por_viaje[entrega]
            self.assertEqual(pago['monto'], f'B/. {cuenta.monto:,.2f}')
            self.assertEqual(pago['estado'], {'pendiente': 'por_pagarte', 'pagado': 'pagado'}[cuenta.situacion])
            sumas[pago['estado']] += cuenta.monto
        self.assertEqual((sumas['por_pagarte'], sumas['pagado']), (fila.monto_pendiente, fila.monto_pagado))
        # En su pantalla de verdad.
        self.entrar(self.luis)
        pagina = self.url_open('/choferes/historial').text
        self.assertIn(f'<b>B/. {2 * FLETE:,.2f}</b> por cobrar', pagina)
        self.assertIn(f'<b>B/. {FLETE:,.2f}</b> ya pagado', pagina)
        self.assertEqual(pagina.count('Por pagarte'), 2)
        self.assertEqual(pagina.count('Pagado el '), 1)
        self.assertEqual(pagina.count('Pagado a otro contacto'), 1)
        for nunca in (self.contacto_luis.name, _p1.name, 'CLIENTE DE PRUEBA', 'Mario'):
            self.assertNotIn(nunca, pagina)
        self.entrar(self.mario)
        de_mario = self.url_open('/choferes/historial').text
        self.assertIn(f'<b>B/. {FLETE:,.2f}</b> por cobrar', de_mario)
        self.assertIn('<b>B/. 0.00</b> ya pagado', de_mario)

    def test_el_pedido_tomado_dice_te_pagan_y_antes_de_tomar_nada_del_cliente(self):
        pedido, salida = self.venta(self.cliente_envio, [(self.cama, 1), (self.flete, 1)])
        entrega = self.disponible(salida)
        self.entrar(self.luis)
        for ruta in ('/choferes/disponibles', f'/choferes/entrega/{entrega.codigo}'):
            previa = self.url_open(ruta).text
            self.assertIn(f'Te pagan <b>{CIFRA}</b>', previa)
            for nunca in ('CLIENTE DE PRUEBA', 'Calle de prueba', '6000-0001', pedido.name, 'Casa verde',
                          f'{pedido.amount_total:.2f}'):
                with self.subTest(ruta=ruta, nunca=nunca):
                    self.assertNotIn(nunca, previa)
        entrega._tomar(self.luis)
        self.env.invalidate_all()
        for ruta in ('/choferes/mias', f'/choferes/entrega/{entrega.codigo}'):
            self.assertIn(f'Te pagan <b>{CIFRA}</b>', self.url_open(ruta).text)
