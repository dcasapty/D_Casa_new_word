"""La pantalla de trabajo, segunda vuelta: lo que el servidor le da a las funciones que se enchufan (Cerrar venta,
Nuevo cliente, Sugerir, Ráfaga, Lote de hoy y Resultados) y los archivos nuevos de la pantalla.

* La ficha de un caso (``za_tarjeta``) dice, además de lo de siempre, lo que hace falta para volver a cotizar y para
  cobrar: ids de línea y de producto, descuento, combos con sus piezas, cuál cotización es de la Zona, qué ventas ya
  están pagadas y las facturas. Solo se AGREGAN llaves: lo de siempre no cambia.
* El comprobante dice de qué mensaje es (nada sensible).
* Cada método que la pantalla espera existe de verdad en el servidor (los nombres de ``funciones.js`` son los reales).
* El menú «Trabajo» abre la pantalla y «Resultados» (de Gerencia) no choca con él.
* Las hojas de estilo compilan, siguen la marca y los archivos nuevos no usan lo que el minificador estropea.
"""
import re

from freezegun import freeze_time

from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged

from .common import AHORA, ZaCase
from .test_cierre_comun import CierreCase
from .test_comprobante import ComprobanteCase
from .test_pantalla import PANTALLA, leer

ARCHIVOS_NUEVOS = (
    'js/cerrar_venta.js', 'js/nuevo_cliente.js', 'js/tres_versiones.js', 'js/rafaga.js', 'js/lote.js',
    'js/mis_resultados.js', 'xml/cerrar_venta.xml', 'xml/nuevo_cliente.xml', 'xml/tres_versiones.xml', 'xml/rafaga.xml',
    'xml/lote.xml', 'xml/mis_resultados.xml', 'scss/pantalla_funciones.scss')


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestLaFichaParaCerrarVenta(CierreCase):

    def ficha(self, caso):
        return self.za.za_tarjeta(caso.id)

    def test_las_lineas_traen_lo_que_hace_falta_para_cotizar_otra_vez_y_quitar(self):
        self.tope(10)
        _p, _c, _l, caso = self.caso_de_persona()
        orden = self.cotizada(caso, (self.cama, 2), descuento=5)
        ficha = self.ficha(caso)
        for dato in (ficha['cotizacion'], ficha['ordenes'][0]):
            linea = dato['lineas'][0]
            self.assertEqual(linea['linea_id'], orden.order_line.id)
            self.assertEqual((linea['producto_id'], linea['cantidad'], linea['descuento_pct']), (self.cama.id, 2, 5))
            self.assertEqual((linea['es_combo'], linea['es_pieza'], linea['es_envio'], linea['grupo_id']),
                             (False, False, False, None))
        # Con lo que trae se puede volver a cotizar la lista completa y queda igual
        lineas = [{'producto_id': fila['producto_id'], 'cantidad': int(fila['cantidad']),
                   'descuento_pct': fila['descuento_pct']} for fila in ficha['ordenes'][0]['lineas']]
        self.za.za_cotizar(caso.id, lineas, orden_id=orden.id)
        self.assertEqual(orden.order_line.mapped('product_uom_qty'), [2.0])
        self.assertEqual(orden.order_line.mapped('discount'), [5.0])

    def test_lo_de_siempre_no_cambia_solo_se_agregan_llaves(self):
        _p, _c, _l, caso = self.caso_de_persona()
        orden = self.cotizada(caso)
        cotizacion = self.ficha(caso)['cotizacion']
        self.assertEqual(cotizacion['id'], orden.id)
        self.assertEqual((cotizacion['numero'], cotizacion['estado'], cotizacion['total']),
                         (orden.name, 'draft', round(orden.amount_total, 2)))
        linea = cotizacion['lineas'][0]
        self.assertEqual((linea['cantidad'], linea['precio'], linea['subtotal']), (1.0, 300.0, 300.0))
        self.assertIn('CAMA CIERRE DE PRUEBA', linea['producto'])
        self.assertTrue({'producto', 'cantidad', 'precio', 'subtotal'} <= set(linea))

    def test_el_envio_se_marca_y_un_combo_trae_sus_piezas_con_su_grupo(self):
        _p, _c, _l, caso = self.caso_de_persona()
        grupos = self.env['product.combo'].create([
            {'name': 'Cama', 'combo_item_ids': [(0, 0, {'product_id': self.cama.id})]},
            {'name': 'Colchón', 'combo_item_ids': [(0, 0, {'product_id': self.colchon.id})]}])
        combo = self.env['product.template'].create({
            'name': 'COMBO DE LA FICHA', 'type': 'combo', 'list_price': 450.0, 'sale_ok': True,
            'taxes_id': [(6, 0, self.itbms.ids)], 'combo_ids': [(6, 0, grupos.ids)]})
        self.cotizada(caso, (combo.product_variant_id, 1))
        lineas = self.ficha(caso)['ordenes'][0]['lineas']
        self.assertEqual([(lin['es_combo'], lin['es_pieza']) for lin in lineas],
                         [(True, False), (False, True), (False, True)])
        piezas = [lin for lin in lineas if lin['es_pieza']]
        self.assertEqual({lin['grupo_id'] for lin in piezas}, set(grupos.ids))
        self.assertEqual({lin['producto_id'] for lin in piezas}, {self.cama.id, self.colchon.id})

    def test_dice_cual_cotizacion_es_de_la_zona_y_cual_no(self):
        partner, _c, lead, caso = self.caso_de_persona()
        mia = self.cotizada(caso)
        ajena = self.cotizacion(partner, lead)
        ordenes = {o['id']: o for o in self.ficha(caso)['ordenes']}
        self.assertTrue(ordenes[mia.id]['de_la_zona'])
        self.assertFalse(ordenes[ajena.id]['de_la_zona'])
        self.assertEqual([ordenes[mia.id]['estado'], ordenes[ajena.id]['estado']], ['draft', 'draft'])

    def test_las_facturas_publicadas_y_el_pago_confirmado_salen_de_los_documentos(self):
        _p, _c, _l, caso = self.caso_de_persona()
        orden = self.confirmada(self.cotizada(caso))
        antes = self.ficha(caso)['ordenes'][0]
        self.assertEqual((antes['pago_confirmado'], antes['cerrada'], antes['facturas']), (False, False, []))
        factura = self.facturada(orden)
        despues = self.ficha(caso)['ordenes'][0]
        self.assertEqual(despues['facturas'][0]['id'], factura.id)
        self.assertEqual(despues['facturas'][0]['numero'], factura.name)
        self.assertEqual(despues['facturas'][0]['estado_pago'], 'not_paid')
        self.assertFalse(despues['pago_confirmado'], 'una factura sin cobrar no es un pago')
        self.cobra_caja(factura)
        cerrada = self.ficha(caso)['ordenes'][0]
        self.assertTrue(cerrada['pago_confirmado'])
        self.assertTrue(cerrada['cerrada'], 'el pago de una venta de la Zona la devuelve sola al panel de ventas')

    def test_una_venta_ya_pagada_fuera_de_la_zona_sale_para_cerrarla_a_mano_y_luego_ya_no(self):
        partner, _c, lead, caso = self.caso_de_persona()
        ajena = self.confirmada(self.cotizacion(partner, lead))
        self.assertNotIn(ajena.id, [o['id'] for o in self.ficha(caso)['ordenes']],
                         'confirmada pero sin pagar: no hay nada que cerrar')
        self.cobra_caja_sin_que_la_zona_lo_vea(self.facturada(ajena))
        fila = next(o for o in self.ficha(caso)['ordenes'] if o['id'] == ajena.id)
        self.assertEqual((fila['pago_confirmado'], fila['cerrada'], fila['de_la_zona']), (True, False, False))
        self.za.za_cerrar_venta(caso.id, ajena.id)
        self.assertNotIn(ajena.id, [o['id'] for o in self.ficha(caso)['ordenes'] if not o['de_la_zona']
                                    and not o['pago_confirmado']])
        cerrada = next(o for o in self.ficha(caso)['ordenes'] if o['id'] == ajena.id)
        self.assertTrue(cerrada['cerrada'])

    def test_una_venta_pagada_antes_de_entrar_a_la_zona_no_se_ofrece(self):
        partner, _c, lead, caso = self.caso_de_persona()
        vieja = self.confirmada(self.cotizacion(partner, lead))
        self.cobra_caja_sin_que_la_zona_lo_vea(self.facturada(vieja))
        vieja.date_order = caso.pasado_en.replace(year=caso.pasado_en.year - 1)
        self.assertNotIn(vieja.id, [o['id'] for o in self.ficha(caso)['ordenes']])

    def test_el_agente_y_la_persona_ven_lo_mismo_y_quien_no_es_de_la_zona_no_entra(self):
        partner, _c, lead, caso = self.caso_de_persona()
        self.cotizada(caso)
        lo_de_la_persona = self.ficha(caso)['ordenes']
        self.assertEqual(self.Caso.with_user(self.agente).za_tarjeta(caso.id)['ordenes'], lo_de_la_persona)
        for usuario in (self.vendedora, self.caja):
            with self.assertRaises(AccessError):
                self.Caso.with_user(usuario).za_tarjeta(caso.id)


@tagged('post_install', '-at_install')
@freeze_time(AHORA)
class TestElComprobanteDiceDeQueMensajeEs(ComprobanteCase):

    def test_la_lista_de_comprobantes_trae_el_mensaje_y_nada_sensible(self):
        caso, orden, _factura, mensaje = self.preparar()
        comprobante = self.a_caja(caso, mensaje, orden, 'transferencia')
        lista = self.za.za_comprobantes('todos')['comprobantes']
        fila = next(c for c in lista if c['id'] == comprobante.id)
        self.assertEqual((fila['mensaje_id'], fila['caso_id'], fila['estado']), (mensaje.id, caso.id, 'pendiente'))
        otra_vez = self.za.za_enviar_comprobante_a_caja(caso.id, mensaje.id, orden.id)
        self.assertEqual(otra_vez['comprobante']['mensaje_id'], mensaje.id)
        for secreto in ('texto', 'adjunto', 'adjuntos', 'imagen', 'raw'):
            self.assertNotIn(secreto, fila)
        self.assertNotIn('cédula', str(fila))


@tagged('post_install', '-at_install')
class TestLasFuncionesDeLaPantalla(ZaCase):

    def metodos_que_espera_la_pantalla(self):
        funciones = leer(f'{PANTALLA}/js/funciones.js')
        bloque = re.search(r'export const FUNCIONES_CONOCIDAS = \[(.*?)\n\];', funciones, re.S).group(1)
        return sorted(set(re.findall(r'"(za_[a-z_]+)"', bloque)))

    def test_cada_metodo_que_la_pantalla_espera_existe_en_el_servidor(self):
        self.za.rafaga_por_hora = 20   # la ráfaga se ofrece solo con «Clientes por hora»
        esperados = self.metodos_que_espera_la_pantalla()
        self.assertGreaterEqual(len(esperados), 20, 'las seis funciones declaran sus métodos reales')
        for usuario in (self.persona, self.gerente):
            hay = set(self.Caso.with_user(usuario).za_estado()['funciones'])
            self.assertFalse(set(esperados) - hay, f'{usuario.name}: la pantalla espera {set(esperados) - hay}')

    def test_sin_clientes_por_hora_no_se_ofrece_la_rafaga(self):
        self.za.rafaga_por_hora = 0
        hay = self.Caso.with_user(self.persona).za_estado()['funciones']
        self.assertFalse([n for n in hay if n.startswith('za_rafaga_')])
        self.assertIn('za_cola', hay)
        self.za.rafaga_por_hora = 5
        self.assertIn('za_rafaga_siguiente', self.Caso.with_user(self.persona).za_estado()['funciones'])

    def test_las_seis_funciones_declaran_donde_van(self):
        funciones = leer(f'{PANTALLA}/js/funciones.js')
        for ident, lugar in (('resultados', 'pestana'), ('cerrar_venta', 'caso'), ('nuevo_cliente', 'barra'),
                             ('rafaga', 'barra'), ('lote', 'barra'), ('tres_versiones', 'caja')):
            self.assertRegex(funciones, rf'id: "{ident}",[^}}]*?lugar: "{lugar}"', ident)
        # Cada componente se registra con su propio id al final de su archivo
        for archivo, ident in (('cerrar_venta', 'cerrar_venta'), ('nuevo_cliente', 'nuevo_cliente'),
                               ('tres_versiones', 'tres_versiones'), ('rafaga', 'rafaga'), ('lote', 'lote'),
                               ('mis_resultados', 'resultados')):
            self.assertRegex(leer(f'{PANTALLA}/js/{archivo}.js'),
                             rf'registry\.category\(CATEGORIA\)\.add\("{ident}", \{{ Componente: \w+ \}}\)')

    def test_el_menu_trabajo_abre_la_pantalla_y_resultados_es_solo_de_gerencia_sin_chocar(self):
        trabajo = self.env.ref('dcasa_zona_ataque.menu_za_trabajo')
        resultados = self.env.ref('dcasa_zona_ataque.menu_za_resultados')
        padre = self.env.ref('dcasa_zona_ataque.menu_za')
        pantalla = self.env.ref('dcasa_zona_ataque.accion_za_pantalla')
        self.assertEqual((trabajo.parent_id, resultados.parent_id), (padre, padre))
        self.assertEqual(trabajo.action, pantalla)
        self.assertNotEqual(resultados.action, pantalla)
        self.assertNotEqual(self.env.ref('dcasa_zona_ataque.accion_za_resultados').path, pantalla.path)
        Menu = self.env['ir.ui.menu']
        visibles = {usuario.login: set(Menu.with_user(usuario)._visible_menu_ids())
                    for usuario in (self.persona, self.gerente, self.vendedora, self.agente)}
        self.assertIn(trabajo.id, visibles[self.persona.login])
        self.assertNotIn(resultados.id, visibles[self.persona.login], 'la persona ve lo suyo en la pestaña, no el menú')
        self.assertTrue({trabajo.id, resultados.id, padre.id} <= visibles[self.gerente.login])
        for login in (self.vendedora.login, self.agente.login):
            self.assertFalse({trabajo.id, resultados.id, padre.id} & visibles[login], login)

    def test_los_archivos_nuevos_estan_en_el_paquete_del_panel(self):
        rutas = {ruta for ruta, *_resto in self.env['ir.asset']._get_asset_paths('web.assets_backend', {})}
        esperados = {f'/{PANTALLA}/{archivo}' for archivo in ARCHIVOS_NUEVOS}
        self.assertTrue(esperados <= rutas, esperados - rutas)

    def test_las_hojas_de_estilo_compilan_sin_errores(self):
        """Un SCSS que el compilador de Odoo no entiende deja la pantalla sin estilos («A css error occured»)."""
        paquete = self.env['ir.qweb']._get_asset_bundle('web.assets_backend', css=True, js=False)
        paquete.css()
        self.assertEqual(paquete.css_errors, [])

    def test_la_hoja_nueva_sigue_la_marca_y_usa_solo_lo_que_el_compilador_entiende(self):
        crudo = leer(f'{PANTALLA}/scss/pantalla_funciones.scss')
        scss = re.sub(r'//[^\n]*', '', crudo)
        self.assertNotIn('gradient(', scss, 'sistema plano: sin degradados')
        self.assertNotIn('box-shadow', scss, 'sistema plano: sin sombras')
        self.assertNotIn('!important', scss)
        self.assertNotRegex(scss, r'#FED00F|#fed00f|--za-amarillo', 'el amarillo solo va sobre azul y aquí no se usa')
        self.assertNotRegex(scss, r'\b(min|max|clamp)\(', 'libsass no mezcla unidades en min(), max() ni clamp()')
        self.assertNotRegex(scss, r'#[0-9A-Fa-f]{6}\b', 'los colores salen de las variables --za-*, no de hex sueltos')

    def test_el_javascript_nuevo_no_usa_lo_que_el_minificador_estropea_ni_confirm(self):
        for archivo in ('cerrar_venta', 'nuevo_cliente', 'tres_versiones', 'rafaga', 'lote', 'mis_resultados'):
            codigo = leer(f'{PANTALLA}/js/{archivo}.js')
            with self.subTest(archivo=archivo):
                self.assertNotRegex(codigo, r'\$\{[^}`]*`', 'plantilla anidada')
                self.assertNotRegex(codigo, r'\bdebugger\b')
                self.assertNotIn('console.log', codigo)
                self.assertNotRegex(codigo, r'\b(window\.)?(confirm|alert|prompt)\(', 'confirmar es de la pantalla')

    def test_las_plantillas_nuevas_son_validas_unicas_y_sin_llamadas_globales(self):
        nombres = []
        for archivo in ('cerrar_venta', 'nuevo_cliente', 'tres_versiones', 'rafaga', 'lote', 'mis_resultados',
                        'detalle', 'pantalla'):
            xml = leer(f'{PANTALLA}/xml/{archivo}.xml')
            with self.subTest(archivo=archivo):
                self.assertNotRegex(xml, r'\bt-att-[\w-]+="[^"]*\b(String|Number|Object|JSON|Math)\(')
                self.assertNotRegex(xml, r'\bt-(esc|out)="[^"]*\bObject\.')
                self.assertTrue(re.search(r'<templates xml:space="preserve">', xml))
                self.assertNotIn('onclick=', xml)
            nombres += re.findall(r't-name="([^"]+)"', xml)
        resultados = leer('dcasa_zona_ataque/static/src/resultados/xml/resultados.xml')
        nombres += re.findall(r't-name="([^"]+)"', resultados)
        self.assertEqual(len(nombres), len(set(nombres)), 'una plantilla repetida pisaría a otra')
        # Los nombres de clase de la pantalla de Gerencia son otros (o_zr_*): no se pisan
        self.assertNotRegex(leer(f'{PANTALLA}/scss/pantalla_funciones.scss'), r'\.o_zr_')

    def test_el_readme_cuenta_como_se_conectaron_las_funciones_y_sus_metodos(self):
        texto = leer('dcasa_zona_ataque/static/src/README_pantalla.md')
        for frase in ('Cerrar venta', 'Nuevo cliente', 'Sugerir', 'Ráfaga', 'Lote de hoy', 'za_buscar_productos',
                      'za_cotizar', 'za_enviar_comprobante_a_caja', 'za_rafaga_siguiente', 'za_lote_aprobar',
                      'za_registrar_cliente', 'za_sugerencias', 'za_mis_resultados', 'solo Caja'):
            self.assertIn(frase, texto, frase)


@tagged('post_install', '-at_install')
class TestLosPanelesNoSeInventanCifras(TransactionCase):

    def test_los_textos_de_las_funciones_no_traen_cifras_ni_montos_inventados(self):
        """Marca: nada de precios, porcentajes ni montos puestos a ojo en lo que la pantalla le dice a la persona."""
        for archivo in ('cerrar_venta', 'nuevo_cliente', 'tres_versiones', 'rafaga', 'lote', 'mis_resultados'):
            xml = leer(f'{PANTALLA}/xml/{archivo}.xml')
            sin_atributos = re.sub(r'<[^>]+>', ' ', xml)
            with self.subTest(archivo=archivo):
                self.assertNotRegex(sin_atributos, r'\$\s?\d', 'un precio escrito a mano')
                self.assertNotRegex(sin_atributos, r'\b\d+(\.\d+)?\s?%', 'un porcentaje escrito a mano')
            for mala in ('remate', 'CORRE'):
                self.assertNotIn(mala, xml, f'la voz de la marca no usa «{mala}»')
