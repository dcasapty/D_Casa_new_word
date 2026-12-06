"""Los agentes de IA de la Zona de Ataque (docs/ZONA_DE_ATAQUE.md, «Agentes de IA»): quién ve qué herramientas y lo
que se les cierra SIEMPRE: descuento sobre el tope de la Zona, precios a mano, clientes que Sofía no pasó, confirmar
ventas y pagos, y escribir con la Zona pausada."""
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.addons.dcasa_brian.models.registro import BrianError
from odoo.tests import tagged

from ..models import agentes_za as AZ
from ..models.herramientas_za import HERRAMIENTAS_DE_CONVERSACIONES, HERRAMIENTAS_DE_LA_ZONA
from .comun_agentes_za import TEXTO, AgenteZaCase, abrir_la_cotizacion_de_prueba

TRES = set(HERRAMIENTAS_DE_CONVERSACIONES)
LO_QUE_NO_SE_LE_ABRE_A_UN_AGENTE_DE_LA_ZONA = (
    'crear_cotizacion', 'agregar_linea_cotizacion', 'armar_combo', 'confirmar_venta', 'registrar_pago', 'crear_cliente',
    'buscar_clientes', 'ver_cliente', 'enviar_cotizacion_por_correo', 'enviar_factura_por_correo',
    'aplicar_descuento_con_clave', 'pedir_descuento_a_gerencia', 'decidir_descuento', 'poner_precio_en_combo',
    'pausar_agentes', 'reanudar_agentes', 'estado_de_agentes', 'cambiar_rol_usuario', 'crear_usuario',
    'editar_factura', 'publicar_factura', 'ajustar_existencias')


@tagged('post_install', '-at_install')
class TestComoEstanDeclaradas(AgenteZaCase):

    def test_nivel_texto_externo_y_apertura_a_agentes_de_cada_una(self):
        todas = self.env['brian.herramientas']._todas()
        esperado = {
            # nombre: (nivel, texto_externo, segura_con_adjuntos)
            'cola_de_ataque': ('lectura', True, False), 'ver_caso': ('lectura', True, False),
            'estado_de_contacto': ('lectura', False, False), 'sugerir_respuesta': ('lectura', True, False),
            'pausa_de_la_zona': ('lectura', False, False),
            'atender': ('construccion', False, True), 'devolver_al_asistente': ('construccion', False, True),
            'descartar_lead': ('construccion', False, False), 'pasar_a_persona': ('construccion', False, True),
            'crear_tarea_de_llamada': ('construccion', False, True),
            'registrar_resultado': ('construccion', False, True), 'escribir_al_cliente': ('construccion', False, True),
        }
        self.assertEqual(set(esperado), set(HERRAMIENTAS_DE_LA_ZONA))
        for nombre, (nivel, externo, segura) in esperado.items():
            spec = todas[nombre]
            self.assertEqual((spec['nivel'], spec['texto_externo'], spec['segura_con_adjuntos']),
                             (nivel, externo, segura), nombre)
            self.assertTrue(spec['agentes'], nombre)
            self.assertNotEqual(spec['nivel'], 'sensible', nombre)

    def test_responder_conversacion_sigue_siendo_la_misma_ficha(self):
        """Se vuelve a declarar para enrutar al agente de la Zona, pero con la misma ficha que la de conversaciones."""
        ficha = self.env['brian.herramientas']._todas()['responder_conversacion']
        self.assertEqual((ficha['nivel'], ficha['categoria'], ficha['requeridos'], ficha['agentes'],
                          ficha['segura_con_adjuntos']),
                         ('construccion', 'ventas', ['conversacion_id', 'texto'], True, True))
        self.assertEqual(set(ficha['parametros']), {'conversacion_id', 'texto', 'programar_para'})
        self.assertEqual(ficha['grupos'], (('sales_team.group_sale_manager', 'base.group_system'),))
        self.assertIn('Zona de Ataque', ficha['descripcion'])


@tagged('post_install', '-at_install')
class TestQuienVeQue(AgenteZaCase):

    def test_el_agente_de_la_zona_ve_lo_de_la_zona_las_conversaciones_y_la_consulta(self):
        visibles = self.nombres(self.agente_zona)
        self.assertLessEqual(HERRAMIENTAS_DE_LA_ZONA | TRES, visibles)
        self.assertIn('buscar_productos', visibles)
        self.assertIn('ayuda', visibles)
        self.assertFalse(visibles & set(LO_QUE_NO_SE_LE_ABRE_A_UN_AGENTE_DE_LA_ZONA),
                         sorted(visibles & set(LO_QUE_NO_SE_LE_ABRE_A_UN_AGENTE_DE_LA_ZONA)))
        # Solo lo que se le abrió: nada de lo que no dice «agentes» ni de lo de otras categorías.
        todas = self.env['brian.herramientas']._todas()
        for nombre in visibles - HERRAMIENTAS_DE_LA_ZONA - TRES:
            self.assertTrue(todas[nombre]['agentes'], nombre)
            self.assertIn(todas[nombre]['categoria'], ('general', 'catalogo'), nombre)

    def test_el_agente_de_la_zona_sin_gerencia_ve_las_de_conversaciones(self):
        """Antes no las veía (pedían Gerencia): ``_grupos_de_agente`` le pide su propio grupo."""
        agente_sin_nada_mas = self.agente  # solo el grupo de la Zona, sin el de Brian: también es agente
        self.assertTrue(agente_sin_nada_mas._brian_es_agente())
        self.assertLessEqual(TRES, self.nombres(agente_sin_nada_mas))

    def test_el_agente_de_gerencia_ve_las_de_la_zona_y_sigue_viendo_lo_de_antes(self):
        visibles = self.nombres(self.agente_gerencia)
        self.assertLessEqual(HERRAMIENTAS_DE_LA_ZONA | TRES, visibles)
        self.assertIn('buscar_productos', visibles)
        # Lo siempre bloqueado sigue cerrado también para él.
        for nombre in ('registrar_pago', 'confirmar_venta', 'editar_factura', 'publicar_factura', 'cerrar_mes'):
            self.assertNotIn(nombre, visibles, nombre)

    def test_un_usuario_con_los_dos_perfiles_se_rige_por_el_mas_restrictivo(self):
        """Agente de la Zona + Gerencia: cuando actúa como agente ve exactamente lo del agente de la Zona."""
        self.assertEqual(self.nombres(self.agente_doble), self.nombres(self.agente_zona))
        self.assertEqual(self.nombres(self.persona_con_llave), self.nombres(self.agente_zona))

    def test_la_persona_la_vendedora_y_quien_no_tiene_permiso_no_las_ven(self):
        for usuario in (self.persona, self.vendedora, self.vendedora2, self.interno, self.caja, self.portal):
            visibles = self.nombres(usuario) if not usuario.share else set()
            self.assertFalse(visibles & HERRAMIENTAS_DE_LA_ZONA, usuario.login)
            self.assertNotIn('responder_conversacion', visibles, usuario.login)
        for usuario in (self.persona, self.vendedora, self.interno, self.caja):
            resultado = self.herramientas(usuario).ejecutar('cola_de_ataque', {})
            self.assertFalse(resultado['ok'], usuario.login)
            self.assertIn('no tienes permiso', resultado['error'])

    def test_gerencia_sin_llave_de_agente_si_las_ve(self):
        self.assertLessEqual(HERRAMIENTAS_DE_LA_ZONA | TRES, self.nombres(self.gerente))
        self.assertLessEqual(HERRAMIENTAS_DE_LA_ZONA | TRES, self.nombres(self.admin))

    def test_los_usuarios_que_no_son_agentes_no_cambian(self):
        """Los demás usuarios ven lo mismo que antes: ninguna herramienta de la Zona se les cuela."""
        self.assertIn('crear_cotizacion', self.nombres(self.vendedora))
        self.assertIn('confirmar_venta', self.nombres(self.vendedora))
        self.assertIn('registrar_pago', self.nombres(self.caja))
        self.assertIn('crear_cliente', self.nombres(self.persona))


@tagged('post_install', '-at_install')
class TestLoCerradoSiempre(AgenteZaCase):
    """(c) Confirmar ventas y pagos siguen cerrados para un agente de la Zona, aunque alguien los abriera a mano."""

    def test_aunque_se_abran_con_el_parametro_siguen_cerradas(self):
        self.env['ir.config_parameter'].sudo().set_param(
            'dcasa_brian.herramientas_agentes', ','.join(sorted(AZ.CERRADAS_PARA_EL_AGENTE_DE_LA_ZONA)))
        visibles = self.nombres(self.agente_zona)
        self.assertFalse(visibles & AZ.CERRADAS_PARA_EL_AGENTE_DE_LA_ZONA)
        for nombre in ('confirmar_venta', 'registrar_pago', 'aplicar_descuento_con_clave',
                       'enviar_cotizacion_por_correo'):
            resultado = self.herramientas(self.agente_zona).ejecutar(nombre, {})
            self.assertFalse(resultado['ok'], nombre)
            self.assertIn('no tienes permiso', resultado['error'], nombre)

    def test_el_motivo_de_cada_bloqueo_esta_en_el_punto_de_extension(self):
        Agentes = self.env['brian.agentes'].with_user(self.agente_zona)
        todas = self.env['brian.herramientas']._todas()
        for nombre in ('confirmar_venta', 'cancelar_cotizacion', 'aplicar_descuento_con_clave',
                       'enviar_comprobantes_de_pago', 'poner_precio_en_combo'):
            self.assertEqual(Agentes.motivo_bloqueo(todas[nombre]), AZ.MENSAJE_DINERO, nombre)
        # Los pagos y el historial ya los cerraba dcasa_brian: sigue igual.
        self.assertIn('nunca confirma pagos', Agentes.motivo_bloqueo(todas['registrar_pago']))
        # Un agente de gerencia: lo suyo no cambia (los de dinero son de la Zona; los de pagos, de todos).
        agentes_gerencia = self.env['brian.agentes'].with_user(self.agente_gerencia)
        self.assertEqual(agentes_gerencia.motivo_bloqueo(todas['confirmar_venta']), '')
        self.assertIn('nunca confirma pagos', agentes_gerencia.motivo_bloqueo(todas['registrar_pago']))
        # Y quien no es agente no se entera.
        de_la_vendedora = self.env['brian.agentes'].with_user(self.vendedora)
        self.assertEqual(de_la_vendedora.motivo_bloqueo(todas['confirmar_venta']), '')


@tagged('post_install', '-at_install')
class TestDescuentoYPrecioAMano(AgenteZaCase):
    """(a) Ningún agente da un descuento sobre el tope de la Zona (vacío = ninguno) ni pone precios a mano."""

    def setUp(self):
        super().setUp()
        # Un cliente con caso abierto: así lo único que puede bloquear al agente de la Zona es el descuento o el precio.
        self.partner, _c, _l, self.caso = self.caso_de('Cliente De La Zona', '61008901')

    def motivo(self, usuario, nombre, **argumentos):
        """Por qué se bloquea ``nombre`` (con el cliente de la Zona, si no se dice otro); ``''`` si no."""
        spec = self.env['brian.herramientas']._todas()[nombre]
        if nombre != 'armar_combo':
            argumentos.setdefault('cliente', self.partner.name)
        return self.env['brian.agentes'].with_user(usuario).motivo_bloqueo(spec, argumentos)

    def test_con_el_tope_vacio_ningun_descuento(self):
        self.assertIsNone(self.za.descuento_maximo())
        for usuario in (self.agente_zona, self.agente_gerencia, self.agente_doble):
            for descuento in (1, 0.5, '5', '5 %'):
                self.assertEqual(self.motivo(usuario, 'crear_cotizacion', descuento=descuento),
                                 AZ.MENSAJE_DESCUENTO_SIN_TOPE, (usuario.login, descuento))
        self.assertEqual(self.motivo(self.agente_zona, 'crear_cotizacion', descuento=0), '')
        self.assertEqual(self.motivo(self.agente_zona, 'crear_cotizacion'), '')

    def test_con_tope_se_puede_hasta_el_tope_y_ni_un_centavo_mas(self):
        self.za.descuento_max_pct = 8.0
        for usuario in (self.agente_zona, self.agente_gerencia):
            for permitido in (8, '7.5 %'):
                self.assertEqual(self.motivo(usuario, 'armar_combo', cama='x', colchon='y', descuento=permitido), '')
            mensaje = self.motivo(usuario, 'armar_combo', cama='x', colchon='y', descuento=8.01)
            self.assertIn('tope de la Zona (8 %)', mensaje)
            self.assertTrue(self.motivo(usuario, 'armar_combo', cama='x', colchon='y', descuento='12%'))

    def test_el_descuento_dentro_de_las_lineas_armadas_como_lista_tambien_cuenta(self):
        """La futura «za_cotizar» recibe las líneas como lista de datos con su ``descuento_pct``."""
        self.za.descuento_max_pct = 8.0
        lineas = [{'producto_id': 1, 'cantidad': 1, 'descuento_pct': 5},
                  {'producto_id': 2, 'cantidad': 1, 'descuento_pct': 12}]
        self.assertIn('tope de la Zona (8 %)', self.motivo(self.agente_zona, 'crear_cotizacion', lineas=lineas))
        self.assertEqual(self.motivo(self.agente_zona, 'crear_cotizacion',
                                     lineas=[{'producto_id': 1, 'descuento_pct': 8}]), '')

    def test_un_precio_dentro_de_las_lineas_armadas_como_lista_se_rechaza(self):
        for clave in ('precio', 'precio_unitario', 'price_unit'):
            self.assertEqual(self.motivo(self.agente_zona, 'crear_cotizacion',
                                         lineas=[{'producto_id': 1, 'cantidad': 1, clave: 99}]),
                             AZ.MENSAJE_PRECIO_A_MANO, clave)
        self.assertEqual(self.motivo(self.agente_zona, 'crear_cotizacion',
                                     lineas=[{'producto_id': 1, 'cantidad': 1}]), '')

    def test_un_descuento_que_no_se_entiende_se_rechaza(self):
        self.za.descuento_max_pct = 8.0
        for valor in ('mucho', True, [5], {'pct': 5}):
            self.assertIn('No entendí el descuento', self.motivo(self.agente_zona, 'crear_cotizacion', descuento=valor),
                          valor)

    def test_cualquier_dato_de_descuento_cuenta_aunque_se_llame_distinto(self):
        self.za.descuento_max_pct = 5.0
        for clave in ('descuento', 'descuento_pct', 'Descuento_Porcentaje', 'con_descuento'):
            self.assertTrue(self.motivo(self.agente_zona, 'crear_cotizacion', **{clave: 20}), clave)

    def test_el_precio_tiene_que_ser_el_del_catalogo(self):
        producto = self.producto   # «Cama de prueba Sofía QR»: $300.00
        for usuario in (self.agente_zona, self.agente_gerencia):
            self.assertEqual(self.motivo(usuario, 'crear_cotizacion', producto=producto.name, precio=300), '')
            self.assertEqual(self.motivo(usuario, 'crear_cotizacion', producto=producto.name, precio='300.00'), '')
            self.assertEqual(self.motivo(usuario, 'crear_cotizacion', producto=producto.name), '')
            for precio in (299.99, 100, 301, 0):
                self.assertEqual(self.motivo(usuario, 'crear_cotizacion', producto=producto.name, precio=precio),
                                 AZ.MENSAJE_PRECIO_A_MANO, (usuario.login, precio))
            self.assertEqual(self.motivo(usuario, 'agregar_linea_cotizacion', venta='S0', producto=producto.name,
                                         precio=50, cliente=None), AZ.MENSAJE_PRECIO_A_MANO)

    def test_el_precio_a_mano_en_las_lineas_tambien(self):
        nombre = self.producto.name
        self.assertEqual(self.motivo(self.agente_zona, 'crear_cotizacion', lineas=f'{nombre} x 2 @ 300'), '')
        self.assertEqual(self.motivo(self.agente_zona, 'crear_cotizacion', lineas=f'{nombre} x 2 @ 120'),
                         AZ.MENSAJE_PRECIO_A_MANO)
        # Si el producto no existe o no se entienden las líneas, la herramienta falla sola: nada que bloquear aquí.
        self.assertEqual(self.motivo(self.agente_zona, 'crear_cotizacion', lineas='ZZZ-no-existe x 1 @ 5'), '')
        self.assertEqual(self.motivo(self.agente_zona, 'crear_cotizacion', lineas='@@@;;'), '')

    def test_el_precio_en_combo_del_catalogo_tambien_vale(self):
        if 'dcasa_precio_combo' not in self.producto._fields:
            self.skipTest('dcasa_catalogo no está instalado')
        self.producto.sudo().write({'dcasa_tipo_combo': 'colchon', 'dcasa_precio_combo': 250.0})
        self.assertEqual(self.motivo(self.agente_zona, 'crear_cotizacion', producto=self.producto.name, precio=250), '')

    def test_solo_las_herramientas_de_cotizacion_miran_el_precio(self):
        self.assertEqual(self.motivo(self.agente_zona, 'buscar_productos', cliente=None, texto='cama', precio_max=5),
                         '')

    def test_quien_no_es_agente_cotiza_como_siempre(self):
        self.assertEqual(self.motivo(self.vendedora, 'crear_cotizacion', producto=self.producto.name, precio=12,
                                     descuento=40), '')

    def test_el_bloqueo_corre_en_la_politica_y_queda_como_bloqueada_en_la_bitacora(self):
        self.env['ir.config_parameter'].sudo().set_param('dcasa_brian.herramientas_agentes', 'crear_cotizacion')
        partner = self.Partner.create({'name': 'Cliente de Gerencia Agente', 'phone': '+507 6100-9911'})
        resultado = self.correr(self.agente_gerencia, 'crear_cotizacion', {
            'cliente': partner.name, 'producto': self.producto.name, 'precio': 10})
        self.assertFalse(resultado['ok'])
        self.assertEqual(resultado['error'], AZ.MENSAJE_PRECIO_A_MANO)
        self.assertEqual(self.acciones('crear_cotizacion', self.agente_gerencia)[:1].estado, 'bloqueada')
        self.assertFalse(self.env['sale.order'].search([('partner_id', '=', partner.id)]))
        # Con el precio del catálogo (o sin precio), se cotiza.
        datos = self.bien(self.agente_gerencia, 'crear_cotizacion', {
            'cliente': partner.name, 'producto': self.producto.name, 'precio': 300})
        self.assertIn('creada', datos['mensaje'])


@tagged('post_install', '-at_install')
class TestSoloClientesQueSofiaPaso(AgenteZaCase):
    """(b) Toda cotización o envío de un agente de la Zona exige que el cliente tenga un caso ABIERTO."""

    def setUp(self):
        super().setUp()
        abrir_la_cotizacion_de_prueba(self)
        self.partner, _c, _l, self.caso = self.cliente_de_la_zona('Marta Con Caso', '61008501')
        self.sin_caso = self.Partner.create({'name': 'Pedro Sin Caso', 'phone': '+507 6100-8502',
                                             'email': 'pedro@example.com'})

    def test_con_caso_abierto_pasa(self):
        datos = self.bien(self.agente_zona, 'prueba_za_cotizar', {'cliente': 'Marta Con Caso'})
        self.assertTrue(datos['cotizado'])

    def test_sin_caso_no_pasa_y_no_se_hace_nada(self):
        mensaje = self.mal(self.agente_zona, 'prueba_za_cotizar', {'cliente': 'Pedro Sin Caso'})
        self.assertEqual(mensaje, AZ.MENSAJE_SIN_CASO)
        self.assertEqual(self.acciones('prueba_za_cotizar', self.agente_zona)[:1].estado, 'bloqueada')

    def test_con_el_caso_cerrado_tampoco(self):
        self.Caso.with_user(self.agente_zona).za_descartar(self.caso.id, 'no_le_interesa')
        self.assertEqual(self.mal(self.agente_zona, 'prueba_za_cotizar', {'cliente': 'Marta Con Caso'}),
                         AZ.MENSAJE_SIN_CASO)

    def test_el_error_no_le_cuenta_quienes_mas_existen(self):
        """Ni «hay varios clientes» ni «no encontré» le dan nombres, celulares ni correos de clientes de afuera."""
        self.Partner.create({'name': 'Pedro Sin Caso', 'phone': '+507 6100-8503'})   # dos con el mismo nombre
        for texto in ('Pedro Sin Caso', 'pedro@example.com', '61008502', 'Nadie Que No Existe'):
            mensaje = self.mal(self.agente_zona, 'prueba_za_cotizar', {'cliente': texto})
            self.assertIn(mensaje, (AZ.MENSAJE_SIN_CASO, AZ.MENSAJE_NO_ENCONTRADO), texto)
            for secreto in ('Pedro', '6100', 'example.com', 'Marta'):
                self.assertNotIn(secreto, mensaje)

    def test_el_agente_de_gerencia_no_lo_necesita(self):
        """La regla es del agente de la Zona: el de gerencia cotiza como siempre (sus frenos son los de siempre)."""
        datos = self.bien(self.agente_gerencia, 'prueba_za_cotizar', {'cliente': 'Pedro Sin Caso'})
        self.assertTrue(datos['cotizado'])

    def test_un_usuario_con_los_dos_perfiles_se_rige_por_el_de_la_zona(self):
        self.assertEqual(self.mal(self.agente_doble, 'prueba_za_cotizar', {'cliente': 'Pedro Sin Caso'}),
                         AZ.MENSAJE_SIN_CASO)
        self.assertTrue(self.bien(self.agente_doble, 'prueba_za_cotizar', {'cliente': 'Marta Con Caso'})['cotizado'])

    def test_el_descuento_sobre_el_tope_se_rechaza_en_una_herramienta_de_la_zona(self):
        argumentos = {'cliente': 'Marta Con Caso', 'descuento': 12}
        self.assertEqual(self.mal(self.agente_zona, 'prueba_za_cotizar', argumentos), AZ.MENSAJE_DESCUENTO_SIN_TOPE)
        self.za.descuento_max_pct = 10.0
        self.assertIn('tope de la Zona (10 %)', self.mal(self.agente_zona, 'prueba_za_cotizar', argumentos))
        self.assertTrue(self.bien(self.agente_zona, 'prueba_za_cotizar',
                                  {'cliente': 'Marta Con Caso', 'descuento': 10})['cotizado'])

    def test_el_precio_a_mano_se_rechaza_en_una_herramienta_de_la_zona(self):
        argumentos = {'cliente': 'Marta Con Caso', 'producto': self.producto.name, 'precio': 99}
        self.assertEqual(self.mal(self.agente_zona, 'prueba_za_cotizar', argumentos), AZ.MENSAJE_PRECIO_A_MANO)
        self.assertTrue(self.bien(self.agente_zona, 'prueba_za_cotizar', {**argumentos, 'precio': 300})['cotizado'])

    def test_un_caso_que_no_existe_o_ya_se_cerro_tampoco_deja_cotizar(self):
        self.assertEqual(self.mal(self.agente_zona, 'prueba_za_cotizar', {'cliente': 'Marta Con Caso',
                                                                         'caso_id': 999999}), AZ.MENSAJE_SIN_CASO)
        self.assertEqual(self.mal(self.agente_zona, 'prueba_za_cotizar', {'cliente': 'Marta Con Caso',
                                                                         'caso_id': True}), AZ.MENSAJE_SIN_CASO)
        self.assertTrue(self.bien(self.agente_zona, 'prueba_za_cotizar',
                                  {'cliente': 'Marta Con Caso', 'caso_id': self.caso.id})['cotizado'])
        self.Caso.with_user(self.agente_zona).za_descartar(self.caso.id, 'otro')
        self.assertEqual(self.mal(self.agente_zona, 'prueba_za_cotizar', {'cliente': 'Marta Con Caso',
                                                                         'caso_id': self.caso.id}), AZ.MENSAJE_SIN_CASO)

    def test_las_herramientas_de_la_zona_piden_un_caso_abierto(self):
        for nombre in ('ver_caso', 'estado_de_contacto', 'atender', 'escribir_al_cliente', 'pasar_a_persona',
                       'sugerir_respuesta'):
            argumentos = {'caso_id': 999999, **({'texto': 'hola'} if nombre == 'escribir_al_cliente' else {}),
                          **({'nota': 'x'} if nombre == 'pasar_a_persona' else {})}
            self.assertIn('ya no existe', self.mal(self.agente_zona, nombre, argumentos), nombre)
        self.Caso.with_user(self.agente_zona).za_descartar(self.caso.id, 'no_le_interesa')
        for nombre in ('ver_caso', 'estado_de_contacto', 'atender', 'escribir_al_cliente'):
            argumentos = {'caso_id': self.caso.id, **({'texto': 'hola'} if nombre == 'escribir_al_cliente' else {})}
            self.assertIn('cerrado', self.mal(self.agente_zona, nombre, argumentos), nombre)
        # Gerencia (que no es agente) sí puede mirar uno cerrado.
        self.assertEqual(self.herramientas(self.gerente).ejecutar('ver_caso', {'caso_id': self.caso.id})['ok'], True)


@tagged('post_install', '-at_install')
class TestLaZonaPausada(AgenteZaCase):
    """El botón rojo corta a los agentes al instante: las consultas siguen, lo que escribe no."""

    def setUp(self):
        super().setUp()
        abrir_la_cotizacion_de_prueba(self)
        self.partner, _c, _l, self.caso = self.cliente_de_la_zona('Marta Pausa', '61008601')

    def test_pausada_la_zona_el_agente_de_la_zona_no_escribe_nada(self):
        self.za._pausar(self.persona)
        for nombre, argumentos in (('atender', {'caso_id': self.caso.id}),
                                   ('descartar_lead', {'caso_id': self.caso.id, 'motivo': 'otro'}),
                                   ('pasar_a_persona', {'caso_id': self.caso.id, 'nota': 'x'}),
                                   ('escribir_al_cliente', {'caso_id': self.caso.id, 'texto': TEXTO}),
                                   ('registrar_resultado', {'caso_id': self.caso.id, 'siguiente_paso': 'llamar'}),
                                   ('crear_tarea_de_llamada', {'caso_id': self.caso.id, 'cuando': '2099-01-01',
                                                               'guion': 'x'}),
                                   ('prueba_za_cotizar', {'cliente': 'Marta Pausa'})):
            self.assertEqual(self.mal(self.agente_zona, nombre, argumentos), AZ.MENSAJE_PAUSA_DE_LA_ZONA, nombre)
            self.assertEqual(self.acciones(nombre, self.agente_zona)[:1].estado, 'bloqueada', nombre)
        self.assertFalse(self.envios())
        self.assertEqual(self.caso.etapa, 'nuevo')

    def test_las_consultas_siguen(self):
        self.za._pausar(self.persona)
        for nombre, argumentos in (('cola_de_ataque', {}), ('ver_caso', {'caso_id': self.caso.id}),
                                   ('estado_de_contacto', {'caso_id': self.caso.id}), ('pausa_de_la_zona', {})):
            self.bien(self.agente_zona, nombre, argumentos)
        datos = self.bien(self.agente_zona, 'pausa_de_la_zona')
        self.assertTrue(datos['zona_pausada'])
        self.assertEqual(datos['pausada_por'], self.persona.name)

    def test_tambien_corta_al_agente_de_gerencia_en_las_herramientas_de_la_zona(self):
        self.za._pausar(self.persona)
        self.assertEqual(self.mal(self.agente_gerencia, 'atender', {'caso_id': self.caso.id}),
                         AZ.MENSAJE_PAUSA_DE_LA_ZONA)
        # Pero no en lo que no es de la Zona.
        self.assertTrue(self.correr(self.agente_gerencia, 'buscar_productos', {})['ok'])

    def test_el_boton_rojo_no_frena_al_agente_de_gerencia_fuera_de_la_zona_pero_si_en_un_chat_de_la_zona(self):
        _p, _c, _l, caso, chat = self.caso_con_chat('Chat Pausado', '61008611')
        ajena = self.cliente('Karen Ajena', '61008612', horas=1)[1]
        self.registrar('Hola, ¿tienen camas queen?', canal='whatsapp_cloud', id_externo='50761008612',
                       ts=fields.Datetime.now() - timedelta(minutes=20))
        self.za._pausar(self.persona)
        # Una conversación que no es de la Zona: el agente de gerencia sigue contestando como siempre.
        self.assertTrue(self.correr(self.agente_gerencia, 'responder_conversacion', {
            'conversacion_id': ajena.id, 'texto': 'Hola, sí tenemos la queen.'}).get('ok'))
        # Un chat de la Zona: con el botón rojo puesto, no.
        error = self.mal(self.agente_gerencia, 'responder_conversacion', {
            'conversacion_id': chat.id, 'texto': 'Hola, sí tenemos la queen.'})
        self.assertEqual(error, AZ.MENSAJE_PAUSA_DE_LA_ZONA)
        self.za._reanudar(self.gerente)
        self.assertTrue(self.correr(self.agente_gerencia, 'responder_conversacion', {
            'conversacion_id': chat.id, 'texto': 'Hola, sí tenemos la queen.'}).get('ok'))

    def test_reanudada_vuelve_a_trabajar(self):
        self.za._pausar(self.persona)
        self.za._reanudar(self.gerente)
        self.bien(self.agente_zona, 'atender', {'caso_id': self.caso.id})

    def test_pausar_a_los_agentes_tambien_los_corta(self):
        self.pausar_agentes()
        self.assertIn('pausados', self.mal(self.agente_zona, 'atender', {'caso_id': self.caso.id}))
        self.bien(self.agente_zona, 'cola_de_ataque')
        self.assertTrue(self.bien(self.agente_zona, 'pausa_de_la_zona')['agentes_pausados'])

    def test_con_la_zona_pausada_ni_siquiera_se_permite_lo_que_el_agente_dejo_por_confirmar(self):
        partner = self.Partner.create({'name': 'Esperaba Permiso', 'phone': '+507 6100-8602'})
        caso2 = self.Caso._abrir(partner, 'intencion', texto='x', persona=self.persona)
        self.bien(self.agente_zona, 'cola_de_ataque')   # leyó textos de clientes: lo que descarta pide el visto bueno
        resultado = self.correr(self.agente_zona, 'descartar_lead', {'caso_id': caso2.id, 'motivo': 'otro'})
        self.assertTrue(resultado.get('requiere_confirmacion'), resultado)
        self.za._pausar(self.persona)
        permitido = self.herramientas(self.persona).confirmar_de_agente(resultado['accion_id'])
        self.assertFalse(permitido['ok'])
        self.assertIn('pausada', permitido['error'])
        self.assertTrue(caso2.abierto)


@tagged('post_install', '-at_install')
class TestPuntoDeExtension(AgenteZaCase):

    def test_una_pieza_nueva_suma_su_comprobacion_sin_copiar_nada(self):
        """El cierre de ventas (y lo que venga) agrega su regla con ``_inherit`` y ``super()``."""
        clase = type(self.env['brian.agentes'])
        original = clase._za_bloqueos
        self.startPatcher(patch.object(clase, '_za_bloqueos', lambda s: (*original(s), '_za_bloqueo_de_prueba')))
        self.startPatcher(patch.object(clase, '_za_bloqueo_de_prueba', lambda s, spec, argumentos, usuario:
                                       'Prohibido por la regla de prueba.' if (argumentos or {}).get('x') else '',
                                       create=True))
        spec = self.env['brian.herramientas']._todas()['ayuda']
        agentes = self.env['brian.agentes'].with_user(self.agente_zona)
        self.assertEqual(agentes.motivo_bloqueo(spec, {'x': 1}), 'Prohibido por la regla de prueba.')
        self.assertEqual(agentes.motivo_bloqueo(spec, {}), '')
        self.assertEqual(agentes.motivo_bloqueo(spec), '')
        with self.assertRaises(BrianError):
            self.env['brian.politica'].with_user(self.agente_zona).verificar_agente(spec, {'x': 1})

